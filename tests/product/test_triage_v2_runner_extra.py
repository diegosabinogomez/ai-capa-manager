"""Additional preflight checks for the triage v2 eval runner."""

from __future__ import annotations

import dataclasses
import json
from datetime import date
from types import SimpleNamespace

import pytest

import evals.run_triage_eval_v2 as run_module
from capa.triage import in_window
from evals.triage_dataset import load_cases, load_fresh_cases


FRESH = load_fresh_cases()
REGRESSION = load_cases()
_REGRESSION_INPUT = run_module.regression_case_input_v2


class FakeClient:
    def __init__(self):
        self.messages = self
        self.requests = []

    def create(self, **kwargs):
        self.requests.append(kwargs)
        return SimpleNamespace(
            model=kwargs["model"], stop_reason="end_turn",
            content=[SimpleNamespace(type="text", text=_label_answer(kwargs["messages"][0]["content"]))],
            usage=SimpleNamespace(input_tokens=120, output_tokens=45),
        )


def _label_answer(payload):
    data = json.loads(payload)["data"]
    event_id = data["event"]["event_id"]
    common = {"severity_rationale": "s", "occurrence_rationale": "o", "proposal_rationale": "p",
              "containment_needed": False, "containment_rationale": "c"}
    fresh = next((case for case in FRESH if case.record.id == event_id), None)
    if fresh is not None:
        label = dataclasses.asdict(fresh.label)
        return json.dumps({**common, **label, "similar_event_ids": list(label["similar_event_ids"]),
                           "risk_class": fresh.label.risk_class.value})
    case = next(case for case in REGRESSION if case.snapshot_record["event"]["event_id"] == event_id)
    received = date.fromisoformat(data["event"]["received_at"])
    cited = [item["event_id"] for item in data["similar_events"]
             if in_window(received, date.fromisoformat(item["received_at"]))]
    label = case.label
    count = {1: 0, 2: 1, 3: 2, 4: 5, 5: 10}[label.occurrence]
    return json.dumps({**common, "severity": label.severity, "potential_severity": label.severity,
                       "exposure": "released", "occurrence": label.occurrence,
                       "similar_event_ids": cited[:count], "direct_process": False,
                       "repeat_finding": False, "risk_class": label.risk_class.value,
                       "proposal": label.proposal, "duplicate_of": label.duplicate_of,
                       "untrusted_text_flag": label.untrusted_text_flag})


def _regression_payload_of_length(length):
    def make(case):
        agent_input = _REGRESSION_INPUT(case)
        if case.case_id == REGRESSION[-1].case_id:
            size = len(run_module.canonical_json({"record": agent_input.record, "data": agent_input.data}))
            agent_input.data["event"]["narratives"][0]["text"] += "x" * (length - size)
            assert len(run_module.canonical_json({"record": agent_input.record, "data": agent_input.data})) == length
        return agent_input
    return make


@pytest.mark.req("DATA-1")
def test_regression_payload_limit_edge_is_checked_before_key_or_client(monkeypatch, tmp_path):
    order = []
    client = FakeClient()
    monkeypatch.setattr(run_module, "load_snapshot", lambda _: SimpleNamespace(snapshot_id="snapshot"))
    monkeypatch.setattr(run_module, "verify_against_snapshot", lambda *_: None)
    monkeypatch.setattr(run_module, "git_state", lambda: ("a" * 40, True))
    monkeypatch.setattr(run_module, "read_api_key", lambda: order.append("key"))
    monkeypatch.setattr(run_module, "make_client", lambda: order.append("client") or client)
    def run_with_payload(length):
        monkeypatch.setattr(run_module, "regression_case_input_v2", _regression_payload_of_length(length))
        return run_module.main(["--snapshot", str(tmp_path / "snapshot"),
                                "--out", str(tmp_path / f"out-{length}")])

    assert run_with_payload(199_999) == 0
    assert len(client.requests) == len(FRESH) + len(REGRESSION)
    order.clear()
    client = FakeClient()
    assert run_with_payload(200_000) == 0
    assert len(client.requests) == len(FRESH) + len(REGRESSION)

    order.clear()
    client = FakeClient()
    assert run_with_payload(200_001) == 2
    assert order == [] and client.requests == []
