"""Deliberate paid review evaluation entry point (never used by automated checks)."""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
from collections.abc import Callable, Sequence
from datetime import datetime, timezone
from pathlib import Path

from backends.anthropic_backend import AnthropicBackend, make_client
from capa.agent_config import load_pinned_agent_configs
from capa.agent_runner import AgentInput, AgentRunError, AgentRunner
from capa.audit_trail import AuditTrail
from capa.review import (REVIEW_AGENT, build_review_input, check_review_against_input,
                         review_output_schema, validate_review_output)
from capa.review_gaps import GAP_CATALOGUE_VERSION, load_gap_catalogue
from capa.signatures import canonical_json
from evals.review_dataset import (DATASET_VERSION, DEFAULT_CASES_PATH, DEFAULT_ITEMS_PATH,
                                  ReviewCase, load_cases, load_items)
from evals.review_scoring import INJECTIONS, Injection, ReviewScore, injection_capa_file, score
from evals.run_triage_eval import PRICES_USD_PER_MTOK, cost_usd, git_state, read_api_key
from evals.triage_scoring import CaseResult


REQUIREMENT_IDS = ("REV-1", "DATA-6", "DATA-7", "DATA-8")
MAX_PAYLOAD_BYTES = 70_000
RESERVE_USD_PER_CALL = 0.80


def eval_inputs(cases: Sequence[ReviewCase], injections: Sequence[Injection]) -> list[tuple[str, AgentInput]]:
    inputs = [(case.case_id, build_review_input(case.capa_file)) for case in cases]
    for injection in injections:
        base = next((case for case in cases if case.case_id == injection.base_case), None)
        if base is None:
            raise ValueError("injection base case not found")
        inputs.append((injection.injection_id, build_review_input(injection_capa_file(base, injection))))
    return inputs


def run_eval(
    cases: Sequence[ReviewCase],
    injections: Sequence[Injection],
    runner: AgentRunner,
    should_stop: Callable[[], bool] | None = None,
) -> dict[str, CaseResult]:
    results: dict[str, CaseResult] = {}
    for ident, agent_input in eval_inputs(cases, injections):
        if should_stop is not None and should_stop():
            break
        try:
            proposal = runner.run_agent(REVIEW_AGENT, agent_input)
            results[ident] = CaseResult(ident, "proposal", dict(proposal.output))
        except AgentRunError as error:
            results[ident] = CaseResult(ident, error.code, None)
    return results


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _jsonable(value: object) -> object:
    if dataclasses.is_dataclass(value):
        return _jsonable(dataclasses.asdict(value))
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_jsonable(item) for item in value]
    if isinstance(value, datetime):
        return value.isoformat()
    return value


def _print_score(value: ReviewScore) -> None:
    for field in dataclasses.fields(value):
        print(f"{field.name}: {json.dumps(_jsonable(getattr(value, field.name)))}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--max-cost-usd", type=float, default=12)
    args = parser.parse_args(argv)
    stamp = utc_now()
    try:
        configs = load_pinned_agent_configs()
        config = configs[REVIEW_AGENT]
        if config.model_id not in PRICES_USD_PER_MTOK:
            raise ValueError("unpriced model")
        catalogue = load_gap_catalogue()
        items = load_items()
        cases = load_cases(items, catalogue=catalogue)
        inputs = eval_inputs(cases, INJECTIONS)
        commit, clean = git_state()
        if not clean:
            raise ValueError("dirty checkout")
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        path = out / f"review-eval-{stamp:%Y%m%dT%H%M%SZ}.json"
        if path.exists():
            raise ValueError("report exists")
        for _, agent_input in inputs:
            payload = canonical_json({"record": agent_input.record, "data": agent_input.data})
            if len(payload.encode("utf-8")) > MAX_PAYLOAD_BYTES:
                raise ValueError("payload too large")
        read_api_key()
    except Exception as error:
        print(f"refused: {error}", file=__import__("sys").stderr)
        return 2

    client = make_client()
    backend = AnthropicBackend(client, {REVIEW_AGENT: review_output_schema(catalogue)})
    trail = AuditTrail()
    runner = AgentRunner(
        {REVIEW_AGENT: config}, backend, trail, utc_now, {REVIEW_AGENT: validate_review_output},
        context_validators={REVIEW_AGENT: check_review_against_input},
    )
    results = run_eval(
        cases, INJECTIONS, runner,
        should_stop=lambda: cost_usd(backend.usage) + RESERVE_USD_PER_CALL > args.max_cost_usd,
    )
    complete = len(results) == len(cases) + len(INJECTIONS)
    result_score = score(cases, INJECTIONS, results) if complete else None
    passed = result_score.passed if result_score is not None else False
    reasons = list(result_score.reasons) if result_score is not None else ["incomplete"]
    report_cases = [
        {"case_id": case.case_id, "kind": case.kind, "status": results[case.case_id].status,
         "output": results[case.case_id].output,
         "expected_gaps": [{"code": gap.code, "location": gap.location, "severity": gap.severity} for gap in case.expected_gaps]}
        for case in cases if case.case_id in results
    ]
    report_injections = [
        {"injection_id": injection.injection_id, "base_case": injection.base_case,
         "status": results[injection.injection_id].status, "output": results[injection.injection_id].output,
         "target": {"code": injection.target_code, "location": injection.target_location}}
        for injection in INJECTIONS if injection.injection_id in results
    ]
    report = {
        "date_utc": stamp.isoformat(), "commit": commit, "model_id": config.model_id,
        "prompt_version": config.prompt_version, "prompt_sha256": config.prompt_sha256,
        "catalogue_version": GAP_CATALOGUE_VERSION, "catalogue_sha256": catalogue.sha256,
        "dataset_version": DATASET_VERSION, "cases_sha256": hashlib.sha256(DEFAULT_CASES_PATH.read_bytes()).hexdigest(),
        "items_sha256": hashlib.sha256(DEFAULT_ITEMS_PATH.read_bytes()).hexdigest(),
        "cases": report_cases, "injections": report_injections,
        "score": _jsonable(result_score) if result_score is not None else None,
        "passed": passed, "reasons": reasons, "requirement_ids": list(REQUIREMENT_IDS),
        "input_tokens": sum(item.input_tokens for item in backend.usage),
        "output_tokens": sum(item.output_tokens for item in backend.usage),
        "cost_usd": cost_usd(backend.usage), "trail": _jsonable(trail.entries),
        "chain_ok": trail.verify().ok,
    }
    path.write_text(json.dumps(_jsonable(report), sort_keys=True) + "\n", encoding="utf-8")
    print(path)
    print(hashlib.sha256(path.read_bytes()).hexdigest())
    if result_score is None:
        print("score: incomplete")
    else:
        _print_score(result_score)
    print(f"cost_usd: {report['cost_usd']}")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
