"""Key tests: the "Waiting for you" list of one user (waiting-box spec, Change step 1; UI-1).

`ui.workflow.waiting_for(machine, user_id)` is `ui.workflow.who_may_act` filtered to one user,
record by record in record-list order, with no rule of its own.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import ui.workflow
from capa.demo_users import DEMO_USERS
from capa.model import RiskClass
from ui.workflow import fire_signed, load, receive, save_draft, waiting_for, who_may_act

REPO = Path(__file__).resolve().parents[2]
STORIES = REPO / "demo" / "stories"
TRIAGE = ("triage_no_action", "triage_correction_only", "triage_duplicate", "triage_open_capa")


class Counter:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 6, 9, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        self.now += timedelta(minutes=1)
        return self.now


def story(name: str) -> dict:
    return json.loads((STORIES / f"{name}.json").read_text(encoding="utf-8"))


# triage-record spec (P5): a triage signed from 2026-12-06 on carries the QAM's scores; S1's are its
# prepared draft's own (potential 4, released, O 3: class high), so the walk passes problem and risk.
S1_SCORES = {"potential_severity": "4", "exposure": "released", "occurrence": "3", "direct_process": False, "repeat_finding": False}
LOW_SCORES = {"potential_severity": "1", "exposure": "released", "occurrence": "1", "direct_process": False, "repeat_finding": False}


def busy_store(db: Path, clock) -> dict[str, str]:
    """Five records: QE-0001 -> CAPA-0001 (owner U02, nothing written), QE-0002 at triage,
    QE-0003 -> CAPA-0002 (owner U01, the QAM, who saved problem and risk: the HoQ approves)."""
    s1 = story("S1")
    first = receive(db, clock, "U01", s1["event_details"])
    capa_one = fire_signed(db, clock, first.id, "triage_open_capa", "U01", ["U01"],
                           {"risk_class": RiskClass.HIGH, "rationale": "Free flow.", "owner_id": "U02", **S1_SCORES}).capa_id
    triage = receive(db, clock, "U01", story("S2")["event_details"])
    third = receive(db, clock, "U01", s1["event_details"])
    capa_two = fire_signed(db, clock, third.id, "triage_open_capa", "U01", ["U01"],
                           {"risk_class": RiskClass.LOW, "rationale": "Owned by the QAM.", "owner_id": "U01", **LOW_SCORES}).capa_id
    save_draft(db, clock, capa_two, "U01", s1["drafts"]["problem_risk"], "draft")
    ids = {"first": first.id, "capa_one": capa_one, "triage": triage.id, "third": third.id, "capa_two": capa_two}
    assert ids == {"first": "QE-0001", "capa_one": "CAPA-0001", "triage": "QE-0002", "third": "QE-0003",
                   "capa_two": "CAPA-0002"}
    return ids


@pytest.mark.req("UI-1")
def test_the_list_is_who_may_act_filtered_to_one_user_and_nothing_else(tmp_path, monkeypatch):
    db = tmp_path / "ui.sqlite3"
    clock = Counter()
    busy_store(db, clock)
    machine = load(db, clock)
    # Pairs the state machine would never give: the list must copy them, not judge them.
    fake = {
        "QE-0001": (("U03", "approve_closure"), ("U01", "write_section"), ("U03", "triage_duplicate")),
        "QE-0002": (),
        "QE-0003": (("U04", "return_from_closure"),),
        "CAPA-0001": (("U01", "return_section"), ("U05", "start_effectiveness_review"), ("U01", "approve_closure")),
        "CAPA-0002": (("U02", "write_section"),),
    }
    calls = []

    def fake_who_may_act(given, record_id):
        calls.append((given, record_id))
        return fake[record_id]

    monkeypatch.setattr(ui.workflow, "who_may_act", fake_who_may_act)
    assert waiting_for(machine, "U01") == (("QE-0001", ("write_section",)),
                                           ("CAPA-0001", ("return_section", "approve_closure")))
    assert waiting_for(machine, "U02") == (("CAPA-0002", ("write_section",)),)
    assert waiting_for(machine, "U03") == (("QE-0001", ("approve_closure", "triage_duplicate")),)
    assert waiting_for(machine, "U04") == (("QE-0003", ("return_from_closure",)),)
    assert waiting_for(machine, "U05") == (("CAPA-0001", ("start_effectiveness_review",)),)
    for unknown in ("U06", "u01", "U0", "", "U01 "):
        calls.clear()
        assert waiting_for(machine, unknown) == ()
        # No user check of its own: even for an unknown id it asks who_may_act about every record,
        # once, in the record list's order, with the machine it was given.
        assert [record_id for _, record_id in calls] == ["QE-0001", "QE-0002", "QE-0003", "CAPA-0001", "CAPA-0002"]
        assert all(given is machine for given, _ in calls)


@pytest.mark.req("UI-1")
def test_with_the_real_state_machine_each_user_gets_their_own_records(tmp_path):
    db = tmp_path / "ui.sqlite3"
    clock = Counter()
    busy_store(db, clock)
    machine = load(db, clock)
    assert waiting_for(machine, "U01") == (
        ("QE-0002", TRIAGE),
        ("CAPA-0001", ("approve_problem_risk", "return_section")),
        ("CAPA-0002", ("write_section",)),
    )
    assert waiting_for(machine, "U02") == (("CAPA-0001", ("write_section",)),)
    assert waiting_for(machine, "U03") == (("CAPA-0002", ("approve_problem_risk", "return_section")),)
    assert waiting_for(machine, "U04") == ()
    assert waiting_for(machine, "U05") == ()
    # The same rule, written out: every record, every demo user.
    records = tuple(machine.events) + tuple(machine.capas)
    for user_id in DEMO_USERS:
        expected = tuple(
            (record_id, actions) for record_id in records
            if (actions := tuple(action for who, action in who_may_act(machine, record_id) if who == user_id)))
        assert waiting_for(machine, user_id) == expected, user_id


@pytest.mark.req("UI-1")
def test_the_list_reads_only(tmp_path):
    db = tmp_path / "ui.sqlite3"
    clock = Counter()
    busy_store(db, clock)
    before = db.read_bytes()
    machine = load(db, clock)
    entries = len(machine.trail.entries)
    states = {record_id: record.state for record_id, record in {**machine.events, **machine.capas}.items()}
    for user_id in (*DEMO_USERS, "U06"):
        waiting_for(machine, user_id)
    assert len(machine.trail.entries) == entries
    assert {record_id: record.state for record_id, record in {**machine.events, **machine.capas}.items()} == states
    assert db.read_bytes() == before


@pytest.mark.req("UI-1")
def test_an_empty_store_has_nothing_waiting_for_anyone(tmp_path):
    db = tmp_path / "ui.sqlite3"
    machine = load(db, Counter())
    for user_id in DEMO_USERS:
        assert waiting_for(machine, user_id) == ()
