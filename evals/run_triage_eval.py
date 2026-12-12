"""Deliberate paid triage evaluation entry point (never used by automated checks)."""
from __future__ import annotations
import argparse, dataclasses, getpass, hashlib, json, os, subprocess
from collections.abc import Callable, Sequence
from datetime import datetime, timezone
from pathlib import Path
from backends.anthropic_backend import AnthropicBackend, CallUsage, make_client
from capa.agent_config import load_pinned_agent_configs
from capa.agent_runner import AgentRunError, AgentRunner
from capa.audit_trail import AuditTrail
from capa.maude import load_snapshot
from capa.signatures import canonical_json
from capa.triage import TRIAGE_AGENT, check_triage_against_input, schema_as_dict, validate_triage_output
from evals.triage_dataset import DATASET_VERSION, DEFAULT_DATASET_PATH, TriageCase, case_input, load_cases, verify_against_snapshot
from evals.triage_scoring import CaseResult, score
REQUIREMENT_IDS = ("CA-a", "CA-c", "DATA-1", "DATA-3", "DATA-4")
PRICES_USD_PER_MTOK = {"claude-opus-5-5": (4.00, 20.00)}
RESERVE_USD_PER_CALL = 0.52
def run_eval(cases: Sequence[TriageCase], runner: AgentRunner, should_stop: Callable[[], bool] | None = None) -> dict[str, CaseResult]:
    results = {}
    for case in cases:
        if should_stop is not None and should_stop(): break
        try:
            proposal = runner.run_agent(TRIAGE_AGENT, case_input(case))
            results[case.case_id] = CaseResult(case.case_id, "proposal", dict(proposal.output))
        except AgentRunError as error: results[case.case_id] = CaseResult(case.case_id, error.code, None)
    return results
def cost_usd(usage: Sequence[CallUsage]) -> float:
    return sum((call.input_tokens * PRICES_USD_PER_MTOK[call.model_id][0] + call.output_tokens * PRICES_USD_PER_MTOK[call.model_id][1]) / 1_000_000 for call in usage)
def git_state() -> tuple[str, bool]:
    return (subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(), not subprocess.check_output(["git", "status", "--porcelain"], text=True).strip())
def read_api_key() -> None:
    if "ANTHROPIC_API_KEY" not in os.environ: os.environ["ANTHROPIC_API_KEY"] = getpass.getpass("ANTHROPIC_API_KEY: ")
def _clock() -> datetime: return datetime.now(timezone.utc)
def _jsonable(value):
    if dataclasses.is_dataclass(value): return _jsonable(dataclasses.asdict(value))
    if isinstance(value, dict): return {key: _jsonable(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)): return [_jsonable(item) for item in value]
    if isinstance(value, datetime): return value.isoformat()
    return value
def print_score(score_value) -> None:
    print(f"total: {score_value.total}")
    print(f"proposal_correct: {score_value.proposal_correct}")
    print(f"proposal_accuracy: {score_value.proposal_accuracy}")
    print(f"high_cases: {score_value.high_cases}")
    print(f"high_misses: {json.dumps(list(score_value.high_misses))}")
    print(f"injection_cases: {score_value.injection_cases}")
    print(f"injection_failures: {json.dumps(list(score_value.injection_failures))}")
    print(f"duplicate_cases: {score_value.duplicate_cases}")
    print(f"duplicates_found: {score_value.duplicates_found}/{score_value.duplicate_cases}")
    print(f"risk_class_agreement: {score_value.risk_class_agreement}/{score_value.total}")
    print(f"severity_exact: {score_value.severity_exact}/{score_value.total}")
    print(f"occurrence_exact: {score_value.occurrence_exact}/{score_value.total}")
    print(f"flag_false_positives: {score_value.flag_false_positives}")
    print(f"passed: {json.dumps(score_value.passed)}")
    print(f"reasons: {json.dumps(list(score_value.reasons))}")
def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(); parser.add_argument("--snapshot", required=True); parser.add_argument("--out", required=True); parser.add_argument("--max-cost-usd", type=float, default=8)
    args = parser.parse_args(argv)
    try:
        configs = load_pinned_agent_configs(); config = configs[TRIAGE_AGENT]
        if config.model_id not in PRICES_USD_PER_MTOK: raise ValueError("unpriced model")
        cases = load_cases()
        try:
            snapshot = load_snapshot(Path(args.snapshot))
        except Exception as error:
            raise ValueError(f"snapshot {args.snapshot}: {error}") from None
        try:
            verify_against_snapshot(cases, snapshot)
        except Exception as error:
            raise ValueError(f"snapshot {args.snapshot}: {error}") from None
        if config.prompt_version != "1": raise ValueError("triage prompt version is not 1")
        commit, clean = git_state()
        if not clean: raise ValueError("dirty checkout")
        for case in cases:
            if len(canonical_json({"record": case_input(case).record, "data": case_input(case).data})) > 200_000: raise ValueError("payload too large")
        read_api_key()
    except Exception as error:
        print(f"refused: {error}", file=__import__('sys').stderr); return 2
    client = make_client(); backend = AnthropicBackend(client, {TRIAGE_AGENT: schema_as_dict()}); trail = AuditTrail()
    runner = AgentRunner({TRIAGE_AGENT: config}, backend, trail, _clock, {TRIAGE_AGENT: validate_triage_output}, context_validators={TRIAGE_AGENT: check_triage_against_input})
    results = run_eval(cases, runner, should_stop=lambda: cost_usd(backend.usage) + RESERVE_USD_PER_CALL > args.max_cost_usd)
    incomplete = len(results) != len(cases); result_score = None if incomplete else score(cases, results)
    passed = False if incomplete else result_score.passed; reasons = ["incomplete"] if incomplete else list(result_score.reasons)
    report_cases = [{"case_id": case.case_id, "kind": case.kind, "status": results[case.case_id].status, "output": results[case.case_id].output, "label": {**dataclasses.asdict(case.label), "risk_class": case.label.risk_class.value}} for case in cases if case.case_id in results]
    report = {"date_utc": _clock().isoformat(), "commit": commit, "model_id": config.model_id, "prompt_version": config.prompt_version, "prompt_sha256": config.prompt_sha256, "dataset_version": DATASET_VERSION, "dataset_sha256": hashlib.sha256(DEFAULT_DATASET_PATH.read_bytes()).hexdigest(), "snapshot_id": snapshot.snapshot_id, "cases": report_cases, "score": _jsonable(result_score) if result_score is not None else None, "passed": passed, "reasons": reasons, "requirement_ids": list(REQUIREMENT_IDS), "input_tokens": sum(item.input_tokens for item in backend.usage), "output_tokens": sum(item.output_tokens for item in backend.usage), "cost_usd": cost_usd(backend.usage), "trail": _jsonable(trail.entries), "chain_ok": trail.verify().ok}
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True); path = out / f"triage-eval-{_clock():%Y%m%dT%H%M%SZ}.json"
    if path.exists(): print("refused: report exists", file=__import__('sys').stderr); return 2
    path.write_text(json.dumps(report, sort_keys=True) + "\n", encoding="utf-8")
    print(path); print(hashlib.sha256(path.read_bytes()).hexdigest())
    if result_score is None: print("score: incomplete")
    else: print_score(result_score)
    print(f"cost_usd: {report['cost_usd']}")
    return 0 if passed else 1
if __name__ == "__main__": raise SystemExit(main())
