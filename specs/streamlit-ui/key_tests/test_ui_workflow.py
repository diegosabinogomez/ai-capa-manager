"""Key tests: every UI action is one state-machine call, saved to the store (streamlit-ui spec, Change steps 2 and 4).

The walks go only through ui.workflow; the machine is reloaded from the SQLite store between
steps, so each check reads what was saved, not what is in memory.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from capa.demo_users import DEMO_USERS
from capa.model import CapaState, EventState, Meaning, RiskClass, Role, Section
from capa.state_machine import StateMachine
from capa.store import CapaStore
from ui.workflow import (DEFAULT_DB, SignatureSlot, UiError, available_transitions, db_path, fire_signed, load,
                         next_event_id, receive, save_draft, signature_slots)

STORIES = Path(__file__).resolve().parents[2] / "demo" / "stories"


class Counter:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 5, 9, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        self.now += timedelta(minutes=1)
        return self.now


def story(name: str) -> dict:
    return json.loads((STORIES / f"{name}.json").read_text(encoding="utf-8"))


@pytest.fixture
def db(tmp_path):
    return tmp_path / "ui.sqlite3"


def state(db, clock, record_id):
    machine = load(db, clock)
    record = machine.events.get(record_id) or machine.capas.get(record_id)
    return record.state


def unchanged(db, call, code, detail=None):
    before = db.read_bytes() if db.exists() else None
    with pytest.raises(UiError) as caught:
        call()
    assert caught.value.code == code
    if detail is not None:
        assert caught.value.detail == detail
    assert (db.read_bytes() if db.exists() else None) == before


def open_s1(db, clock):
    s1 = story("S1")
    event = receive(db, clock, "U01", s1["event_details"])
    params = {"risk_class": RiskClass.HIGH, "rationale": "Free flow of an infusion; similar event in March.", "owner_id": "U02"}
    opened = fire_signed(db, clock, event.id, "triage_open_capa", "U01", ["U01"], params)
    return s1, event, opened.capa_id


APPROVALS = (
    (Section.PROBLEM_RISK, "approve_problem_risk", {}, CapaState.CONTAINMENT),
    (Section.CONTAINMENT, "approve_containment", {"containment_needed": True}, CapaState.INVESTIGATION),
    (Section.INVESTIGATION, "approve_investigation", {"cause_basis": "root_cause"}, CapaState.ACTION_PLANNING),
    (Section.ACTION_PLAN, "approve_action_plan", {}, CapaState.IMPLEMENTATION),
    (Section.IMPLEMENTATION, "approve_implementation", {}, CapaState.EFFECTIVENESS_PENDING),
)


@pytest.mark.req("CA-r", "FDA-11", "CA-a")
def test_story_s1_walks_to_closed_through_the_ui_functions(db):
    clock = Counter()
    s1, event, capa_id = open_s1(db, clock)
    assert event.id == "QE-0001"
    assert state(db, clock, event.id) == EventState.CAPA_OPENED
    assert state(db, clock, capa_id) == CapaState.PROBLEM_RISK
    # One return with a comment before the problem section is approved.
    save_draft(db, clock, capa_id, "U02", {"statement": "first draft"}, "draft")
    comment = "Name the lot and the similar event."
    slots = signature_slots(db, clock, capa_id, "return_section", "U01", {"comment": comment})
    assert slots == (SignatureSlot(Role.QAM, Meaning.REJECTED, "U01", True),)
    fire_signed(db, clock, capa_id, "return_section", "U01", ["U01"], {"comment": comment}, comment)
    returned = load(db, clock).capas[capa_id]
    problem = [r for r in returned.revisions if r.section == Section.PROBLEM_RISK]
    assert [r.number for r in problem] == [1, 2] and problem[0].signatures[0].comment == comment
    for section, transition, params, after in APPROVALS:
        save_draft(db, clock, capa_id, "U02", s1["drafts"][section.value], "prepared draft")
        slots = signature_slots(db, clock, capa_id, transition, "U01", params)
        assert slots == (SignatureSlot(Role.SECTION_AUTHOR, Meaning.AUTHORED, "U02", False),
                         SignatureSlot(Role.QAM, Meaning.APPROVED, "U01", False))
        fire_signed(db, clock, capa_id, transition, "U01", ["U02", "U01"], params)
        assert state(db, clock, capa_id) == after
    assert signature_slots(db, clock, capa_id, "start_effectiveness_review", "U01", {"trigger": "window_elapsed"}) == ()
    fire_signed(db, clock, capa_id, "start_effectiveness_review", "U01", [], {"trigger": "window_elapsed"})
    save_draft(db, clock, capa_id, "U02", s1["drafts"]["effectiveness"], "prepared draft")
    fire_signed(db, clock, capa_id, "approve_effectiveness_pass", "U01", ["U02", "U01"], {})
    assert state(db, clock, capa_id) == CapaState.CLOSURE_REVIEW
    fire_signed(db, clock, capa_id, "submit_for_closure_approval", "U02", [], {})
    slots = signature_slots(db, clock, capa_id, "approve_closure", "U01", {})
    assert slots == (SignatureSlot(Role.QAM, Meaning.APPROVED, "U01", False),
                     SignatureSlot(Role.HOQ, Meaning.APPROVED, None, False))
    fire_signed(db, clock, capa_id, "approve_closure", "U01", ["U01", "U03"], {})
    machine = load(db, clock)
    capa = machine.capas[capa_id]
    assert capa.state == CapaState.CLOSED
    for section in Section:
        current = max((r for r in capa.revisions if r.section == section), key=lambda r: r.number)
        assert json.loads(current.content) == s1["drafts"][section.value]
    assert machine.trail.verify().ok
    assert {e.actor_kind for e in machine.trail.entries} == {"human"}
    assert all(e.actor_id in DEMO_USERS for e in machine.trail.entries)
    closure = [e for e in machine.trail.entries if e.action == "approve_closure"][0]
    assert [(s.signer_id, s.role, s.meaning) for s in closure.signatures] == [
        ("U01", Role.QAM, Meaning.APPROVED), ("U03", Role.HOQ, Meaning.APPROVED)]


@pytest.mark.req("CA-r", "FDA-11", "CA-a")
def test_story_s2_correction_only_walks_to_event_closed(db):
    clock = Counter()
    event = receive(db, clock, "U01", story("S2")["event_details"])
    params = {"risk_class": RiskClass.LOW, "rationale": "Display fault, no infusion, no patient."}
    fire_signed(db, clock, event.id, "triage_correction_only", "U01", ["U01"], params)
    assert state(db, clock, event.id) == EventState.CORRECTION_OPEN
    fire_signed(db, clock, event.id, "correction_verified", "U01", ["U01"], {"rationale": "Display board replaced; pump tested."})
    machine = load(db, clock)
    assert machine.events[event.id].state == EventState.EVENT_CLOSED
    assert [e.action for e in machine.trail.entries] == ["event_received", "triage_correction_only", "correction_verified"]


@pytest.mark.req("CA-r", "FDA-11")
def test_refused_actions_give_the_machine_code_and_save_nothing(db):
    clock = Counter()
    s1, event, capa_id = open_s1(db, clock)
    details = story("S2")["event_details"]
    unchanged(db, lambda: receive(db, clock, "U99", details), "unknown_user")
    unchanged(db, lambda: receive(db, clock, "U02", details), "wrong_role")
    unchanged(db, lambda: receive(db, clock, "U01", dict(details, received_on="2099-01-01")), "invalid_params", "future_date")
    unchanged(db, lambda: save_draft(db, clock, capa_id, "U04", {"statement": "x"}, "draft"), "wrong_role")
    unchanged(db, lambda: save_draft(db, clock, capa_id, "U02", {"statement": "x"}, " "), "invalid_params")
    save_draft(db, clock, capa_id, "U02", s1["drafts"]["problem_risk"], "draft")
    # Too few signers, too many, and a fixed slot given another signer: refused before the machine.
    unchanged(db, lambda: fire_signed(db, clock, capa_id, "approve_problem_risk", "U01", ["U02"], {}), "signers_mismatch")
    unchanged(db, lambda: fire_signed(db, clock, capa_id, "approve_problem_risk", "U01", ["U02", "U01", "U03"], {}), "signers_mismatch")
    unchanged(db, lambda: fire_signed(db, clock, capa_id, "approve_problem_risk", "U01", ["U04", "U01"], {}), "signers_mismatch")
    unchanged(db, lambda: fire_signed(db, clock, capa_id, "approve_problem_risk", "U01", ["U02", "U03"], {}), "signers_mismatch")
    # The author may not fire the approval.
    unchanged(db, lambda: fire_signed(db, clock, capa_id, "approve_problem_risk", "U02", ["U02", "U02"], {}), "wrong_role")
    # A transition from another state.
    unchanged(db, lambda: fire_signed(db, clock, capa_id, "approve_action_plan", "U01", ["U02", "U01"], {}), "forbidden_transition")
    # The HoQ co-signer must hold the HoQ role and differ from the QAM.
    walk_to_closure_approval(db, clock, s1, capa_id)
    unchanged(db, lambda: fire_signed(db, clock, capa_id, "approve_closure", "U01", ["U01", "U02"], {}), "invalid_signature")
    unchanged(db, lambda: fire_signed(db, clock, capa_id, "approve_closure", "U01", ["U01", "U01"], {}), "invalid_signature")
    unchanged(db, lambda: fire_signed(db, clock, capa_id, "approve_closure", "U01", ["U01", "U99"], {}), "unknown_user")
    assert state(db, clock, capa_id) == CapaState.CLOSURE_APPROVAL


def walk_to_closure_approval(db, clock, s1, capa_id):
    for section, transition, params, _ in APPROVALS:
        if section != Section.PROBLEM_RISK:
            save_draft(db, clock, capa_id, "U02", s1["drafts"][section.value], "draft")
        fire_signed(db, clock, capa_id, transition, "U01", ["U02", "U01"], params)
    fire_signed(db, clock, capa_id, "start_effectiveness_review", "U01", [], {"trigger": "window_elapsed"})
    save_draft(db, clock, capa_id, "U02", s1["drafts"]["effectiveness"], "draft")
    fire_signed(db, clock, capa_id, "approve_effectiveness_pass", "U01", ["U02", "U01"], {})
    fire_signed(db, clock, capa_id, "submit_for_closure_approval", "U02", [], {})


@pytest.mark.req("CA-b", "CA-r")
def test_a_failing_guard_is_refused_with_its_name(db):
    clock = Counter()
    s1, event, capa_id = open_s1(db, clock)
    for section, transition, params, _ in APPROVALS[:2]:
        save_draft(db, clock, capa_id, "U02", s1["drafts"][section.value], "draft")
        fire_signed(db, clock, capa_id, transition, "U01", ["U02", "U01"], params)
    no_scope = dict(s1["drafts"]["investigation"], scope_extension=[])
    save_draft(db, clock, capa_id, "U02", no_scope, "draft")
    unchanged(db, lambda: fire_signed(db, clock, capa_id, "approve_investigation", "U01", ["U02", "U01"],
                                      {"cause_basis": "root_cause"}), "guard_failed", "scope_extension_documented")


@pytest.mark.req("FDA-11")
def test_hoq_co_signs_high_risk_without_containment(db):
    clock = Counter()
    s1, event, capa_id = open_s1(db, clock)
    save_draft(db, clock, capa_id, "U02", s1["drafts"]["problem_risk"], "draft")
    fire_signed(db, clock, capa_id, "approve_problem_risk", "U01", ["U02", "U01"], {})
    params = {"containment_needed": False}
    assert signature_slots(db, clock, capa_id, "approve_containment", "U01", params) == (
        SignatureSlot(Role.SECTION_AUTHOR, Meaning.AUTHORED, "U02", False),
        SignatureSlot(Role.QAM, Meaning.APPROVED, "U01", False),
        SignatureSlot(Role.HOQ, Meaning.APPROVED, None, False))
    assert signature_slots(db, clock, capa_id, "approve_containment", "U01", {"containment_needed": True}) == (
        SignatureSlot(Role.SECTION_AUTHOR, Meaning.AUTHORED, "U02", False),
        SignatureSlot(Role.QAM, Meaning.APPROVED, "U01", False))


@pytest.mark.req("CA-r")
def test_available_transitions_follow_state_and_user(db):
    clock = Counter()
    s1, event, capa_id = open_s1(db, clock)
    other = receive(db, clock, "U01", story("S2")["event_details"])
    machine = load(db, clock)
    assert available_transitions(machine, other.id, "U01") == (
        "triage_no_action", "triage_correction_only", "triage_duplicate", "triage_open_capa")
    assert available_transitions(machine, other.id, "U02") == ()
    assert available_transitions(machine, capa_id, "U01") == ("approve_problem_risk", "return_section")
    assert available_transitions(machine, capa_id, "U02") == ()
    assert available_transitions(machine, capa_id, "U05") == ()
    assert available_transitions(machine, "QE-9999", "U01") == ()


@pytest.mark.req("CA-r")
def test_event_ids_and_store_location(db, monkeypatch):
    clock = Counter()
    machine = load(db, clock)
    assert isinstance(machine, StateMachine) and next_event_id(machine) == "QE-0001"
    qam = __import__("capa.signatures", fromlist=["SimulatedIdentity"]).SimulatedIdentity(DEMO_USERS["U01"])
    details = story("S2")["event_details"]
    machine.receive_event(qam, "QE-0009", details)
    machine.receive_event(qam, "QE-12345", details)
    machine.receive_event(qam, "X-0042", details)
    assert next_event_id(machine) == "QE-0010"
    CapaStore(db).save(machine)
    assert receive(db, clock, "U01", details).id == "QE-0010"
    monkeypatch.delenv("CAPA_UI_DB", raising=False)
    assert db_path() == DEFAULT_DB == Path("data/ui-demo.sqlite3")
    monkeypatch.setenv("CAPA_UI_DB", str(db))
    assert db_path() == db


@pytest.mark.req("FDA-11")
def test_demo_users_are_the_fixed_list():
    assert [(u.id, u.name, sorted(r.value for r in u.roles)) for u in DEMO_USERS.values()] == [
        ("U01", "Ana Ruiz", ["QAM"]), ("U02", "Ben Okafor", ["SECTION_AUTHOR"]), ("U03", "Carmen Vidal", ["HOQ"]),
        ("U04", "David Chen", ["SECTION_AUTHOR"]), ("U05", "Elena Rossi", ["VIEWER"])]
    assert all(key == user.id for key, user in DEMO_USERS.items())
    with pytest.raises(TypeError):
        DEMO_USERS["U06"] = DEMO_USERS["U01"]  # type: ignore[index]
