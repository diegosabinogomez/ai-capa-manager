"""Record each prepared story's agent answers with one real call per agent (spec streamlit-ui, D3).

Deliberate paid run (CLAUDE.md -> Hard limits -> Spending): run by the PO, once, after the PO's OK
in chat. Never used by automated checks. Run from the repo root:

    PYTHONPATH=. .venv/bin/python specs/streamlit-ui/capture_answers.py specs/streamlit-ui/stories

It records only the answers a story does not hold yet, so a rerun after a failure never pays twice
for the same answer. Each call
goes through AgentRunner with the agent's pinned config, its output validator and its context
validator, exactly as the eval runs; only an `agent_proposal` is recorded. Calls stop before the
cost could pass MAX_COST_USD.
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

from backends.anthropic_backend import AnthropicBackend, make_client
from capa.agent_config import load_pinned_agent_configs
from capa.agent_runner import AgentRunError, AgentRunner
from capa.audit_trail import AuditTrail
from capa.capa_file import parse_capa_file
from capa.model import RiskClass
from capa.rca import RCA_AGENT, build_rca_input, check_rca_against_input, parse_rca_view, rca_output_schema, validate_rca_output
from capa.review import REVIEW_AGENT, build_review_input, check_review_against_input, review_output_schema, validate_review_output
from capa.review_gaps import load_gap_catalogue
from capa.triage import (TRIAGE_AGENT, OpenCapa, SimilarEvent, TriageContext, build_triage_input,
                         check_triage_against_input, schema_as_dict, validate_triage_output)
from evals.run_triage_eval import cost_usd, read_api_key

MAX_COST_USD = 1.50
RESERVE_USD_PER_CALL = 0.80
ORDER = (TRIAGE_AGENT, RCA_AGENT, REVIEW_AGENT)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def agent_input(agent: str, prepared: dict):
    if agent == TRIAGE_AGENT:
        c = prepared["context"]
        context = TriageContext(
            tuple(SimilarEvent(x["event_id"], date.fromisoformat(x["received_at"]), x["summary"]) for x in c["similar_events"]),
            tuple(OpenCapa(x["capa_id"], date.fromisoformat(x["opened_at"]), RiskClass(x["risk_class"]), x["problem"]) for x in c["open_capas"]),
        )
        return build_triage_input(prepared["snapshot_record"], context)
    if agent == RCA_AGENT:
        return build_rca_input(parse_rca_view(prepared["rca_view"]))
    return build_review_input(parse_capa_file(prepared["capa_file"]))


def main(argv: list[str]) -> int:
    directory = Path(argv[0])
    paths = sorted(directory.glob("S*.json"))
    stories = {path: json.loads(path.read_text(encoding="utf-8")) for path in paths}
    jobs = [(path, agent) for path, story in stories.items() for agent in ORDER
            if agent in story["agent_inputs"] and agent not in story["answers"]]
    if not jobs:
        print("refused: no story, or every answer already recorded", file=sys.stderr)
        return 2
    inputs = {(path, agent): agent_input(agent, stories[path]["agent_inputs"][agent]) for path, agent in jobs}
    configs = load_pinned_agent_configs()
    catalogue = load_gap_catalogue()
    read_api_key()
    backend = AnthropicBackend(make_client(), {TRIAGE_AGENT: schema_as_dict(), RCA_AGENT: rca_output_schema(),
                                               REVIEW_AGENT: review_output_schema(catalogue)})
    trail = AuditTrail()
    runner = AgentRunner(
        {name: configs[name] for name in ORDER}, backend, trail, utc_now,
        {TRIAGE_AGENT: validate_triage_output, RCA_AGENT: validate_rca_output, REVIEW_AGENT: validate_review_output},
        context_validators={TRIAGE_AGENT: check_triage_against_input, RCA_AGENT: check_rca_against_input,
                            REVIEW_AGENT: check_review_against_input},
    )
    failed = False
    for path, agent in jobs:
        if cost_usd(backend.usage) + RESERVE_USD_PER_CALL > MAX_COST_USD:
            print(f"stopped before {path.name} {agent}: cost cap", file=sys.stderr)
            failed = True
            break
        try:
            proposal = runner.run_agent(agent, inputs[(path, agent)])
        except AgentRunError as error:
            print(f"{path.name} {agent}: {error.code}", file=sys.stderr)
            failed = True
            continue
        entry = next(e for e in trail.entries if e.seq == proposal.trail_seq)
        params = dict(entry.params)
        assert hashlib.sha256(params["input"].encode("utf-8")).hexdigest() == proposal.input_sha256
        stories[path]["answers"][agent] = {
            "agent": agent, "model_id": proposal.model_id, "prompt_version": proposal.prompt_version,
            "prompt_sha256": proposal.prompt_sha256, "recorded_at": entry.timestamp if isinstance(entry.timestamp, str) else entry.timestamp.isoformat(),
            "input": params["input"], "input_sha256": proposal.input_sha256,
            "output": dict(proposal.output), "output_sha256": proposal.output_sha256,
        }
        print(f"{path.name} {agent}: recorded")
        path.write_text(json.dumps(stories[path], ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    for path, story in stories.items():
        path.write_text(json.dumps(story, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"cost_usd: {cost_usd(backend.usage):.4f}")
    print(f"chain_ok: {trail.verify().ok}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
