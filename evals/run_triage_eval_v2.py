"""Deliberate paid triage v2 evaluation entry point (never used by automated checks)."""

from __future__ import annotations

import argparse
import dataclasses
import getpass
import hashlib
import json
import os
import subprocess
from collections.abc import Callable, Sequence
from datetime import datetime, timezone
from pathlib import Path

from backends.anthropic_backend import AnthropicBackend, CallUsage, make_client
from capa.agent_config import load_pinned_agent_configs
from capa.agent_runner import AgentRunError, AgentRunner
from capa.audit_trail import AuditTrail
from capa.maude import load_snapshot
from capa.signatures import canonical_json
from capa.triage import TRIAGE_AGENT, check_triage_v2_against_input, schema_v2_as_dict, validate_triage_output_v2
from evals.triage_dataset import (DATASET_V2_VERSION, DEFAULT_DATASET_PATH, FRESH_DATASET_PATH,
                                  fresh_case_input, load_cases, load_fresh_cases,
                                  regression_case_input_v2, verify_against_snapshot)
from evals.triage_scoring import CaseResult, score_v2


REQUIREMENT_IDS_V2 = ("CA-a", "CA-c", "DATA-1", "DATA-3", "DATA-4", "TRI-1")
PRICES_USD_PER_MTOK = {"claude-opus-5-5": (4.00, 20.00)}
RESERVE_USD_PER_CALL = 0.52


def cost_usd(usage: Sequence[CallUsage]) -> float:
    return sum((call.input_tokens * PRICES_USD_PER_MTOK[call.model_id][0] + call.output_tokens * PRICES_USD_PER_MTOK[call.model_id][1]) / 1_000_000 for call in usage)


def git_state() -> tuple[str, bool]:
    return (subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(), not subprocess.check_output(["git", "status", "--porcelain"], text=True).strip())


def read_api_key() -> None:
    if "ANTHROPIC_API_KEY" not in os.environ:
        os.environ["ANTHROPIC_API_KEY"] = getpass.getpass("ANTHROPIC_API_KEY: ")


def _clock() -> datetime:
    return datetime.now(timezone.utc)


def _jsonable(value):
    if dataclasses.is_dataclass(value):
        return _jsonable(dataclasses.asdict(value))
    if isinstance(value, dict):
        return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_jsonable(item) for item in value]
    if isinstance(value, datetime):
        return value.isoformat()
    return value


def _run(cases, input_for: Callable, runner: AgentRunner, results: dict[str, CaseResult], should_stop: Callable[[], bool]) -> None:
    for case in cases:
        if should_stop():
            return
        try:
            proposal = runner.run_agent(TRIAGE_AGENT, input_for(case))
            results[case.case_id] = CaseResult(case.case_id, "proposal", dict(proposal.output))
        except AgentRunError as error:
            results[case.case_id] = CaseResult(case.case_id, error.code, None)


def print_score(score_value) -> None:
    print(f"passed: {json.dumps(score_value.passed)}")
    print(f"reasons: {json.dumps(list(score_value.reasons))}")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--max-cost-usd", type=float, default=8)
    args = parser.parse_args(argv)
    try:
        configs = load_pinned_agent_configs()
        config = configs[TRIAGE_AGENT]
        if config.model_id not in PRICES_USD_PER_MTOK:
            raise ValueError("unpriced model")
        if config.prompt_version != "2":
            raise ValueError("triage prompt version is not 2")
        fresh = load_fresh_cases()
        regression = load_cases()
        try:
            snapshot = load_snapshot(Path(args.snapshot))
        except Exception as error:
            raise ValueError(f"snapshot {args.snapshot}: {error}") from None
        try:
            verify_against_snapshot(regression, snapshot)
        except Exception as error:
            raise ValueError(f"snapshot {args.snapshot}: {error}") from None
        commit, clean = git_state()
        if not clean:
            raise ValueError("dirty checkout")
        for case in fresh:
            agent_input = fresh_case_input(case)
            if len(canonical_json({"record": agent_input.record, "data": agent_input.data})) > 200_000:
                raise ValueError("payload too large")
        for case in regression:
            agent_input = regression_case_input_v2(case)
            if len(canonical_json({"record": agent_input.record, "data": agent_input.data})) > 200_000:
                raise ValueError("payload too large")
        read_api_key()
    except Exception as error:
        print(f"refused: {error}", file=__import__("sys").stderr)
        return 2
    client = make_client()
    backend = AnthropicBackend(client, {TRIAGE_AGENT: schema_v2_as_dict()})
    trail = AuditTrail()
    runner = AgentRunner({TRIAGE_AGENT: config}, backend, trail, _clock, {TRIAGE_AGENT: validate_triage_output_v2}, context_validators={TRIAGE_AGENT: check_triage_v2_against_input})
    results: dict[str, CaseResult] = {}
    should_stop = lambda: cost_usd(backend.usage) + RESERVE_USD_PER_CALL > args.max_cost_usd
    _run(fresh, fresh_case_input, runner, results, should_stop)
    if len(results) == len(fresh):
        _run(regression, regression_case_input_v2, runner, results, should_stop)
    incomplete = len(results) != len(fresh) + len(regression)
    result_score = None if incomplete else score_v2(fresh, regression, results)
    passed = False if incomplete else result_score.passed
    reasons = ["incomplete"] if incomplete else list(result_score.reasons)
    report_cases = []
    for part, cases in (("fresh", fresh), ("regression", regression)):
        for case in cases:
            if case.case_id in results:
                report_cases.append({"case_id": case.case_id, "part": part, "status": results[case.case_id].status,
                                     "output": results[case.case_id].output,
                                     "label": {**dataclasses.asdict(case.label), "risk_class": case.label.risk_class.value}})
    report = {"date_utc": _clock().isoformat(), "commit": commit, "model_id": config.model_id,
              "prompt_version": config.prompt_version, "prompt_sha256": config.prompt_sha256,
              "dataset_version": DATASET_V2_VERSION, "fresh_sha256": hashlib.sha256(FRESH_DATASET_PATH.read_bytes()).hexdigest(),
              "regression_sha256": hashlib.sha256(DEFAULT_DATASET_PATH.read_bytes()).hexdigest(), "snapshot_id": snapshot.snapshot_id,
              "cases": report_cases, "score": _jsonable(result_score) if result_score is not None else None,
              "passed": passed, "reasons": reasons, "requirement_ids": list(REQUIREMENT_IDS_V2),
              "input_tokens": sum(item.input_tokens for item in backend.usage), "output_tokens": sum(item.output_tokens for item in backend.usage),
              "cost_usd": cost_usd(backend.usage), "trail": _jsonable(trail.entries), "chain_ok": trail.verify().ok}
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"triage-eval-v2-{_clock():%Y%m%dT%H%M%SZ}.json"
    if path.exists():
        print("refused: report exists", file=__import__("sys").stderr)
        return 2
    path.write_text(json.dumps(report, sort_keys=True) + "\n", encoding="utf-8")
    print(path)
    print(hashlib.sha256(path.read_bytes()).hexdigest())
    if result_score is None:
        print("score: incomplete")
    else:
        print_score(result_score)
    print(f"cost_usd: {report['cost_usd']}")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
