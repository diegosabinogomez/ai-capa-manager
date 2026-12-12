"""Key tests (agents-in-ui spec, Change 1): the inputs built from a stored S1 equal S1's hand-written inputs.

Story S1 is walked in a new store through ui.workflow (no agent call, no network). At each agent's
state the builder of capa.agent_inputs makes the input, and it is compared, field by field, with the
exact input of S1's recorded answer (demo/stories/S1.json -> answers.<agent>.input), in every field
that comes from the case itself. Each field left out is named below with its reason (PO, chat,
2026-12-08).

Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from capa import agent_inputs
from capa.model import CapaState, RiskClass, Section
from capa.review import check_review_against_input
from ui.workflow import fire_signed, load, receive, save_draft

STORIES = Path(__file__).resolve().parents[2] / "demo" / "stories"

# Fields of the RCA view not compared, with the reason.
RCA_NOT_COMPARED = {
    "history": "invented in S1 (CAPA-0018, QE-0087 exist in no store)",
    "draft_causes": "S1's DC1 and DC2 are stored in no section (P6, known loss)",
}
# Fields of the CAPA file not compared, with the reason.
REVIEW_NOT_COMPARED = {
    "opened_on": "set by the walk's clock",
    "communication": "not stored yet (P7)",
}
EVENT_NOT_COMPARED = {"complaint_record", "mdr_record", "nc_record"}  # not stored yet (P7)
TRIAGE_NOT_COMPARED = {"containment_decision": "not stored yet (P7)", "signed_on": "set by the walk's clock"}
META_NOT_COMPARED = {"approved_on"}  # set by the walk's clock


class Counter:
    # On or after 2026-12-06: the triage is signed under rev 0.14 and stores its scores (RISK-2).
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 7, 9, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        self.now += timedelta(minutes=1)
        return self.now


def s1() -> dict:
    return json.loads((STORIES / "S1.json").read_text(encoding="utf-8"))


def recorded(agent: str) -> dict:
    return json.loads(s1()["answers"][agent]["input"])["data"]


APPROVALS = (
    (Section.PROBLEM_RISK, "approve_problem_risk", {}),
    (Section.CONTAINMENT, "approve_containment", {"containment_needed": True}),
    (Section.INVESTIGATION, "approve_investigation", {"cause_basis": "root_cause"}),
    (Section.ACTION_PLAN, "approve_action_plan", {}),
    (Section.IMPLEMENTATION, "approve_implementation", {}),
)


def open_s1(db, clock):
    story = s1()
    rationale = recorded("review")["capa_file"]["triage"]["rationale"]
    event = receive(db, clock, "U01", story["event_details"])
    # The scores of S1's hand-written triage block: severity 4 (released, so counted 4), occurrence 3.
    params = {"potential_severity": "4", "exposure": "released", "occurrence": "3", "direct_process": False,
              "repeat_finding": False, "risk_class": RiskClass.HIGH, "rationale": rationale, "owner_id": "U02"}
    opened = fire_signed(db, clock, event.id, "triage_open_capa", "U01", ["U01"], params)
    return story, event.id, opened.capa_id


def walk_to(db, clock, story, capa_id, stop: CapaState) -> None:
    for section, transition, params in APPROVALS:
        if load(db, clock).capas[capa_id].state is stop:
            return
        save_draft(db, clock, capa_id, "U02", story["drafts"][section.value], "prepared draft")
        fire_signed(db, clock, capa_id, transition, "U01", ["U02", "U01"], params)
    fire_signed(db, clock, capa_id, "start_effectiveness_review", "U01", [], {"trigger": "window_elapsed"})
    save_draft(db, clock, capa_id, "U02", story["drafts"]["effectiveness"], "prepared draft")
    fire_signed(db, clock, capa_id, "approve_effectiveness_pass", "U01", ["U02", "U01"], {})
    assert load(db, clock).capas[capa_id].state is stop


@pytest.mark.req("LIVE-2", "TRI-1")
def test_triage_input_of_stored_s1_equals_the_recorded_event_block(tmp_path):
    db, clock = tmp_path / "ui.sqlite3", Counter()
    event = receive(db, clock, "U01", s1()["event_details"])
    built = agent_inputs.triage_input(load(db, clock), event.id).data
    expected = recorded("triage")
    # Compared: the event block, the kind and the window. Not compared: similar_events and
    # open_capas, invented in S1 (QE-0087, QE-0064, CAPA-0031 exist in no store).
    assert built["event"] == expected["event"]
    assert built["kind"] == expected["kind"] == "typed_event"
    assert built["window"] == expected["window"]
    assert built["similar_events"] == [] and built["open_capas"] == []


@pytest.mark.req("LIVE-2", "RCA-1")
def test_rca_input_of_stored_s1_equals_the_recorded_view(tmp_path):
    db, clock = tmp_path / "ui.sqlite3", Counter()
    story, _, capa_id = open_s1(db, clock)
    walk_to(db, clock, story, capa_id, CapaState.INVESTIGATION)
    agent_input = agent_inputs.rca_input(load(db, clock), capa_id)
    built, expected = agent_input.data["rca_view"], recorded("rca")["rca_view"]
    assert set(built) == set(expected)
    for field in sorted(set(expected) - set(RCA_NOT_COMPARED)):
        assert built[field] == expected[field], field
    assert built["history"] == [] and built["draft_causes"] == []
    assert agent_input.record.id == capa_id and agent_input.record.state is CapaState.INVESTIGATION


@pytest.mark.req("LIVE-2", "REV-1", "RISK-1")
def test_review_input_of_stored_s1_equals_the_recorded_capa_file(tmp_path):
    db, clock = tmp_path / "ui.sqlite3", Counter()
    story, _, capa_id = open_s1(db, clock)
    walk_to(db, clock, story, capa_id, CapaState.CLOSURE_REVIEW)
    agent_input = agent_inputs.review_input(load(db, clock), capa_id)
    built, expected = agent_input.data["capa_file"], recorded("review")["capa_file"]
    assert set(built) == set(expected)
    for field in sorted(set(expected) - set(REVIEW_NOT_COMPARED) - {"events", "triage", "sections"}):
        assert built[field] == expected[field], field
    assert built["extensions"] == [] and built["communication"] is None
    assert len(built["events"]) == len(expected["events"]) == 1
    for field in sorted(set(expected["events"][0]) - EVENT_NOT_COMPARED):
        assert built["events"][0][field] == expected["events"][0][field], field
    assert all(built["events"][0][field] is None for field in EVENT_NOT_COMPARED)
    for field in sorted(set(expected["triage"]) - set(TRIAGE_NOT_COMPARED)):
        assert built["triage"][field] == expected["triage"][field], field
    assert built["triage"]["containment_decision"] is None
    assert built["triage"]["signed_on"] == "2026-12-07"
    assert set(built["sections"]) == set(expected["sections"])
    for name, section in expected["sections"].items():
        assert built["sections"][name]["content"] == section["content"], name
        for field in sorted(set(section["meta"]) - META_NOT_COMPARED):
            assert built["sections"][name]["meta"][field] == section["meta"][field], (name, field)
        assert built["sections"][name]["meta"]["approved_on"] == "2026-12-07", name
    assert built["opened_on"] == "2026-12-07"
    assert agent_input.record.id == capa_id and agent_input.record.state is CapaState.CLOSURE_REVIEW
    # S1's recorded review answer passes the review agent's own context check on the built file
    # (every gap location resolves in it). S1's recorded RCA answer cannot: it cites S1's
    # invented history.
    check_review_against_input(s1()["answers"]["review"]["output"], agent_input)
