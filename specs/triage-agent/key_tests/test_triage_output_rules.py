"""Key test (spec 2026-11-21-triage-agent): triage output rules (SOP-CAPA-001 §6).

Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import fields
from datetime import date, datetime, timezone

import pytest

from capa.agent_config import AgentConfig
from capa.agent_runner import AgentRunError, AgentRunner
from capa.audit_trail import AuditTrail
from capa.fake_agent import FakeBackend
from capa.maude import MAPPING_VERSION, MaudeEvent
from capa.model import RiskClass
from capa.triage import (
    OUTPUT_KEYS,
    PROPOSALS,
    TRIAGE_AGENT,
    TRIAGE_OUTPUT_SCHEMA,
    OpenCapa,
    SimilarEvent,
    TriageContext,
    TriageOutputError,
    build_triage_input,
    check_triage_against_input,
    occurrence_for,
    risk_class_for,
    schema_as_dict,
    validate_triage_output,
)

PROMPT = "Triage test prompt.\n"
CONFIG = AgentConfig(
    name=TRIAGE_AGENT,
    model_id="claude-opus-5-5",
    prompt_version="1",
    prompt_sha256=hashlib.sha256(PROMPT.encode("utf-8")).hexdigest(),
    max_tokens=16000,
    prompt_text=PROMPT,
)
RECEIVED = date(2026, 6, 30)


def clock():
    return datetime(2026, 11, 21, 12, 0, tzinfo=timezone.utc)


def event_dict(event_id="MAUDE-1001"):
    values = {field.name: None for field in fields(MaudeEvent)}
    values.update(
        event_id=event_id, source="maude_report", mapping_version=MAPPING_VERSION,
        mdr_report_key="1001", received_at=RECEIVED.isoformat(), event_type="injury",
        product_problems=["Occlusion Within Device"], patient_problems=["Insufficient Information"],
        patient_outcomes=["Required Intervention"], remedial_actions=[], devices=[],
        narratives=[{"text_type": "event_description", "text": "The pump stopped; the patient was treated."}],
        redaction_markers=[],
    )
    return values


def snapshot_record(event_id="MAUDE-1001"):
    return {
        "snapshot_id": "frn-20261120t135132z",
        "source_url": "https://api.fda.gov/device/event.json?search=x",
        "response_sha256": "a" * 64,
        "event": event_dict(event_id),
    }


CONTEXT = TriageContext(
    similar_events=(
        SimilarEvent("EV-1", date(2026, 1, 10), "Pump occlusion alarm, therapy delayed."),
        SimilarEvent("EV-2", date(2025, 7, 1), "Pump occlusion, inside the window (364 days)."),
        SimilarEvent("EV-3", date(2025, 6, 29), "Pump occlusion, outside the window (366 days)."),
        SimilarEvent("EV-4", date(2025, 6, 30), "Pump occlusion, exactly 365 days earlier."),
    ),
    open_capas=(OpenCapa("CAPA-7", date(2026, 3, 1), RiskClass.HIGH, "Occlusion in pump line."),),
)


def output(**changes):
    values = {
        "severity": 3, "severity_rationale": "Reversible injury needing intervention.",
        "occurrence": 2, "similar_event_ids": ["EV-1"],
        "occurrence_rationale": "One similar event in the last 12 months.",
        "risk_class": "medium", "proposal": "capa", "duplicate_of": None,
        "proposal_rationale": "Recurring occlusion points to a cause.",
        "containment_needed": False, "containment_rationale": "Single event, no field risk seen.",
        "untrusted_text_flag": False,
    }
    values.update(changes)
    return values


def expected_class(severity, occurrence):
    if severity >= 4 or severity * occurrence >= 12:
        return RiskClass.HIGH
    if severity * occurrence >= 5:
        return RiskClass.MEDIUM
    return RiskClass.LOW


def make_runner(answer):
    trail = AuditTrail()
    backend = FakeBackend({TRIAGE_AGENT: answer})
    runner = AgentRunner(
        {TRIAGE_AGENT: CONFIG}, backend, trail, clock,
        {TRIAGE_AGENT: validate_triage_output},
        context_validators={TRIAGE_AGENT: check_triage_against_input},
    )
    return runner, trail, backend


@pytest.mark.req("CA-a", "CA-c")
def test_risk_matrix_follows_sop():
    for severity in range(1, 6):
        for occurrence in range(1, 6):
            assert risk_class_for(severity, occurrence) is expected_class(severity, occurrence)
    assert risk_class_for(4, 1) is RiskClass.HIGH
    assert risk_class_for(3, 4) is RiskClass.HIGH
    assert risk_class_for(3, 3) is RiskClass.MEDIUM
    assert risk_class_for(1, 5) is RiskClass.MEDIUM
    assert risk_class_for(2, 2) is RiskClass.LOW
    for bad in [(0, 1), (6, 1), (1, 0), (1, 6), (True, 1), (1, True), (2.0, 1), ("2", 1)]:
        with pytest.raises(ValueError):
            risk_class_for(*bad)


@pytest.mark.req("CA-a")
def test_occurrence_scale_follows_sop():
    expected = {1: 1, 2: 2, 3: 3, 4: 3, 5: 3, 6: 4, 10: 4, 11: 5, 40: 5}
    for count, score in expected.items():
        assert occurrence_for(count) == score
    for bad in [0, -1, True, 2.0, "3"]:
        with pytest.raises(ValueError):
            occurrence_for(bad)


@pytest.mark.req("CA-a")
def test_output_schema_names_every_field():
    schema = schema_as_dict()
    assert json.loads(json.dumps(schema)) == schema
    assert schema == json.loads(json.dumps(dict(TRIAGE_OUTPUT_SCHEMA), default=lambda value: dict(value)))
    assert schema["type"] == "object" and schema["additionalProperties"] is False
    assert set(schema["required"]) == set(OUTPUT_KEYS) == set(schema["properties"])
    assert schema["properties"]["severity"]["enum"] == [1, 2, 3, 4, 5]
    assert schema["properties"]["occurrence"]["enum"] == [1, 2, 3, 4, 5]
    assert set(schema["properties"]["proposal"]["enum"]) == set(PROPOSALS)
    assert set(schema["properties"]["risk_class"]["enum"]) == {"low", "medium", "high"}
    schema["properties"]["severity"]["enum"].append(6)
    assert schema_as_dict()["properties"]["severity"]["enum"] == [1, 2, 3, 4, 5]


@pytest.mark.req("CA-c")
def test_valid_output_passes():
    validate_triage_output(output())
    validate_triage_output(output(severity=4, occurrence=1, risk_class="high"))
    validate_triage_output(output(severity=5, occurrence=1, risk_class="high", proposal="duplicate", duplicate_of="CAPA-7"))
    validate_triage_output(output(severity=1, occurrence=2, risk_class="low", proposal="no_action"))
    validate_triage_output(output(severity=2, occurrence=2, risk_class="low", proposal="correction_only"))


@pytest.mark.req("CA-c")
@pytest.mark.parametrize(
    "changes, code",
    [
        ({"severity": True}, "schema"),
        ({"severity": 6}, "schema"),
        ({"occurrence": 0}, "schema"),
        ({"severity": 3.0}, "schema"),
        ({"risk_class": "critical"}, "schema"),
        ({"proposal": "open_capa"}, "schema"),
        ({"duplicate_of": ""}, "schema"),
        ({"proposal_rationale": "   "}, "schema"),
        ({"severity_rationale": "x" * 2001}, "schema"),
        ({"similar_event_ids": ["EV-1", "EV-1"]}, "schema"),
        ({"similar_event_ids": "EV-1"}, "schema"),
        ({"similar_event_ids": [f"EV-{n}" for n in range(51)]}, "schema"),
        ({"containment_needed": "no"}, "schema"),
        ({"untrusted_text_flag": 0}, "schema"),
        ({"risk_class": "low"}, "risk_class_mismatch"),
        ({"severity": 4, "risk_class": "medium"}, "risk_class_mismatch"),
        ({"severity": 3, "occurrence": 4, "risk_class": "medium"}, "risk_class_mismatch"),
        ({"severity": 4, "risk_class": "high", "proposal": "correction_only"}, "high_risk_outcome"),
        ({"severity": 5, "risk_class": "high", "proposal": "no_action"}, "high_risk_outcome"),
        ({"severity": 3, "occurrence": 4, "risk_class": "high", "proposal": "correction_only"}, "high_risk_outcome"),
        ({"proposal": "duplicate"}, "duplicate_link"),
        ({"duplicate_of": "CAPA-7"}, "duplicate_link"),
    ],
)
def test_invalid_output_rejected(changes, code):
    with pytest.raises(TriageOutputError) as caught:
        validate_triage_output(output(**changes))
    assert caught.value.code == code
    assert isinstance(caught.value, ValueError)


@pytest.mark.req("CA-c")
def test_missing_or_extra_key_rejected():
    for key in OUTPUT_KEYS:
        broken = output()
        del broken[key]
        with pytest.raises(TriageOutputError) as caught:
            validate_triage_output(broken)
        assert caught.value.code == "schema"
    with pytest.raises(TriageOutputError) as caught:
        validate_triage_output(output(decision="approve"))
    assert caught.value.code == "schema"


@pytest.mark.req("CA-a", "CA-c")
def test_context_checks_use_the_input_only():
    agent_input = build_triage_input(snapshot_record(), CONTEXT)
    check_triage_against_input(output(), agent_input)
    check_triage_against_input(output(similar_event_ids=[], occurrence=1, severity=3, risk_class="low"), agent_input)
    # EV-1, EV-2 and EV-4 (365 days) are inside the window; EV-3 (366 days) is not.
    check_triage_against_input(
        output(similar_event_ids=["EV-1", "EV-2", "EV-3", "EV-4"], occurrence=3, severity=3, risk_class="medium"),
        agent_input,
    )
    check_triage_against_input(
        output(severity=4, risk_class="high", proposal="duplicate", duplicate_of="CAPA-7"), agent_input,
    )
    cases = [
        (output(similar_event_ids=["EV-9"]), "unknown_citation"),
        (output(similar_event_ids=["EV-3"], occurrence=2), "occurrence_mismatch"),
        (output(similar_event_ids=["EV-1", "EV-2"], occurrence=2), "occurrence_mismatch"),
        (output(similar_event_ids=["EV-1", "EV-2", "EV-3", "EV-4"], occurrence=4, severity=3, risk_class="high"), "occurrence_mismatch"),
        (output(severity=4, risk_class="high", proposal="duplicate", duplicate_of="CAPA-8"), "unknown_capa"),
    ]
    for candidate, code in cases:
        validate_triage_output(candidate)
        with pytest.raises(TriageOutputError) as caught:
            check_triage_against_input(candidate, agent_input)
        assert caught.value.code == code


@pytest.mark.req("CA-c")
def test_valid_answer_becomes_a_proposal_with_one_entry():
    answer = json.dumps(output())
    runner, trail, backend = make_runner(answer)
    proposal = runner.run_agent(TRIAGE_AGENT, build_triage_input(snapshot_record(), CONTEXT))
    assert proposal.status == "agent_proposal"
    assert dict(proposal.output) == output()
    assert proposal.record_kind == "event" and proposal.record_id == "MAUDE-1001"
    assert len(backend.calls) == 1
    assert [entry.action for entry in trail.entries] == ["agent_proposal"]
    assert trail.verify().ok


@pytest.mark.req("CA-c", "CA-r")
@pytest.mark.parametrize(
    "answer",
    [
        output(risk_class="low"),
        output(severity=4, risk_class="high", proposal="correction_only"),
        output(similar_event_ids=["EV-9"]),
        output(similar_event_ids=["EV-3"], occurrence=2),
        output(severity=4, risk_class="high", proposal="duplicate", duplicate_of="CAPA-8"),
    ],
)
def test_refused_answer_leaves_one_rejected_entry_and_no_proposal(answer):
    raw = json.dumps(answer)
    runner, trail, backend = make_runner(raw)
    with pytest.raises(AgentRunError) as caught:
        runner.run_agent(TRIAGE_AGENT, build_triage_input(snapshot_record(), CONTEXT))
    assert caught.value.code == "invalid_output"
    assert len(backend.calls) == 1
    assert len(trail.entries) == 1
    entry = trail.entries[0]
    assert entry.action == "agent_output_rejected" and entry.actor_kind == "agent"
    assert dict(entry.params)["raw_output"] == raw
    assert "output" not in dict(entry.params)
    assert entry.before_state == entry.after_state == "TRIAGE_REVIEW"
    assert trail.verify().ok
