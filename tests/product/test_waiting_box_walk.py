"""Key tests: the "Waiting for you" box follows the record through a whole CAPA (waiting-box spec,
Change step 2; UI-1).

Story S1 is walked by ui.workflow, one signed step or saved draft at a time; after each, the
Dashboard of every demo user shows exactly the lines who_may_act gives for that user. Until the
co-signature from the co-signer's own screen exists, a step that needs the HoQ's co-signature is a
task of the QAM only.
"""

from __future__ import annotations

import json
import socket
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from capa.demo_users import DEMO_USERS
from capa.model import CapaRecord, RiskClass
from ui.labels import ACTION_NAMES, STATE_NAMES
from ui.workflow import fire_signed, load, receive, save_draft, who_may_act

REPO = Path(__file__).resolve().parents[2]
APP = REPO / "ui" / "app.py"
STORIES = REPO / "demo" / "stories"
NOTHING = "Nothing is waiting for you."


class Counter:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 6, 9, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        self.now += timedelta(minutes=1)
        return self.now


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("network connection attempted")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


def expected_lines(machine, user_id: str) -> list[str]:
    lines = []
    for record_id in tuple(machine.events) + tuple(machine.capas):
        actions = [action for who, action in who_may_act(machine, record_id) if who == user_id]
        if actions:
            record = machine.events.get(record_id) or machine.capas.get(record_id)
            kind = "CAPA" if isinstance(record, CapaRecord) else "event"
            lines.append(f"{record_id} — {kind} — {STATE_NAMES[record.state.value]} — you may: "
                         + "; ".join(ACTION_NAMES[action] for action in actions))
    return lines or [NOTHING]


def boxes(db: Path, clock) -> dict[str, list[str]]:
    """Every demo user's box lines, checked against who_may_act; returned for spot checks."""
    machine = load(db, clock)
    at = AppTest.from_file(str(APP), default_timeout=60)
    at.run()
    assert not at.exception
    at.selectbox(key="page").set_value("Records").run()
    shown = {}
    for user_id in DEMO_USERS:
        at.selectbox(key="user").set_value(user_id).run()
        assert not at.exception, user_id
        shown[user_id] = [element.value for element in at.main.text]
        assert shown[user_id] == expected_lines(machine, user_id), (user_id, machine.capas or machine.events)
    return shown


# triage-record spec (P5): a triage signed from 2026-12-06 on carries the QAM's scores; S1's are its
# prepared draft's own (potential 4, released, O 3: class high), so the walk passes problem and risk.
S1_SCORES = {"potential_severity": "4", "exposure": "released", "occurrence": "3", "direct_process": False, "repeat_finding": False}
LOW_SCORES = {"potential_severity": "1", "exposure": "released", "occurrence": "1", "direct_process": False, "repeat_finding": False}


SECTIONS = (
    ("problem_risk", "approve_problem_risk", {}),
    ("containment", "approve_containment", {"containment_needed": True}),
    ("investigation", "approve_investigation", {"cause_basis": "root_cause"}),
    ("action_plan", "approve_action_plan", {}),
    ("implementation", "approve_implementation", {}),
)


@pytest.mark.req("UI-1")
def test_the_box_follows_a_whole_capa_for_every_user(tmp_path, monkeypatch):
    db = tmp_path / "ui.sqlite3"
    monkeypatch.setenv("CAPA_UI_DB", str(db))
    clock = Counter()
    s1 = json.loads((STORIES / "S1.json").read_text(encoding="utf-8"))
    assert boxes(db, clock) == {user_id: [NOTHING] for user_id in DEMO_USERS}
    event = receive(db, clock, "U01", s1["event_details"])
    shown = boxes(db, clock)
    assert shown["U01"][0].startswith(f"{event.id} — event — Triage review — you may: No action: close the event; ")
    assert [shown[user_id] for user_id in ("U02", "U03", "U04", "U05")] == [[NOTHING]] * 4
    capa_id = fire_signed(db, clock, event.id, "triage_open_capa", "U01", ["U01"],
                          {"risk_class": RiskClass.HIGH, "rationale": "Free flow.", "owner_id": "U02", **S1_SCORES}).capa_id
    for section, transition, params in SECTIONS:
        shown = boxes(db, clock)
        assert shown["U02"] == [line for line in shown["U02"] if line.endswith("you may: Write and save this section")]
        save_draft(db, clock, capa_id, "U02", s1["drafts"][section], "draft")
        boxes(db, clock)
        fire_signed(db, clock, capa_id, transition, "U01", ["U02", "U01"], params)
    shown = boxes(db, clock)
    assert shown["U02"] == [f"{capa_id} — CAPA — Effectiveness review pending — you may: Start the effectiveness review"]
    fire_signed(db, clock, capa_id, "start_effectiveness_review", "U01", [], {"trigger": "window_elapsed"})
    boxes(db, clock)
    save_draft(db, clock, capa_id, "U02", s1["drafts"]["effectiveness"], "draft")
    boxes(db, clock)
    fire_signed(db, clock, capa_id, "approve_effectiveness_pass", "U01", ["U02", "U01"], {})
    boxes(db, clock)
    fire_signed(db, clock, capa_id, "submit_for_closure_approval", "U01", [], {})
    shown = boxes(db, clock)
    # Closure of a high-risk CAPA needs the HoQ's co-signature: until it is signed from the HoQ's own
    # screen (a later spec), the step is the QAM's task only.
    assert shown["U01"] == [f"{capa_id} — CAPA — Closure approval — you may: Approve closure; "
                            "Return to a section, with a comment"]
    assert shown["U03"] == [NOTHING]
    fire_signed(db, clock, capa_id, "approve_closure", "U01", ["U01", "U03"], {})
    assert boxes(db, clock) == {user_id: [NOTHING] for user_id in DEMO_USERS}
