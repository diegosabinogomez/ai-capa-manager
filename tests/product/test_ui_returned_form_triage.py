"""Key tests: the copied problem/risk content and the triage S/O prefill (returned-section-form spec, P2, UI-3).

Under triage rules 0.14 the problem/risk form fills severity S and occurrence O from the signed triage
only where the content the form starts from has none. After a return, the form starts from the
earlier revision, so a value of that revision wins and only its empty S or O comes from the triage.
Read back as in test_ui_returned_form_source.py: the shown widgets, then an unchanged Save draft.
"""

from __future__ import annotations

import copy
import json
import socket
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from capa.model import CapaState, RiskClass, Section
from capa.triage import counted_severity
from ui.workflow import fire_signed, load, receive, save_draft

REPO = Path(__file__).resolve().parents[2]
APP = REPO / "ui" / "app.py"
S1 = json.loads((REPO / "demo" / "stories" / "S1.json").read_text(encoding="utf-8"))
FILLED = "Filled in from revision {number} ({status}). Not saved until you press Save draft."
COUNTED = counted_severity(4, "released")
OCCURRENCE = 2
TRIAGE_LINE = f"From the signed triage: S {COUNTED}, O {OCCURRENCE}. Change them only with a reason."


class Clock:
    def __init__(self, day: str = "2026-12-07") -> None:
        self.now = datetime.fromisoformat(day + "T09:00:00+00:00")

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


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "ui.sqlite3"
    monkeypatch.setenv("CAPA_UI_DB", str(path))
    return path


def problem(severity, occurrence, reason=None, mark: str = " [earlier]") -> dict:
    content = copy.deepcopy(S1["drafts"]["problem_risk"])
    content.update(statement=content["statement"] + mark, severity=severity, occurrence=occurrence,
                   risk_change_reason=reason)
    return content


def open_capa(db, clock, scored: bool = True) -> str:
    event = receive(db, clock, "U01", {"schema_version": "1", "source": "complaint", "received_on": "2026-12-01",
                                       "product": "Pump P", "lot": None, "description": "Free flow (no story)."})
    params = {"risk_class": RiskClass.HIGH, "rationale": "Signed by the QAM.", "owner_id": "U02"}
    if scored:
        params.update(potential_severity="4", exposure="released", occurrence=str(OCCURRENCE), direct_process=False,
                      repeat_finding=False)
    capa_id = fire_signed(db, clock, event.id, "triage_open_capa", "U01", ["U01"], params).capa_id
    assert load(db, clock).triage_scores[event.id].rules == ("0.14" if scored else "0.13")
    return capa_id


def return_problem(db, clock, content: dict, scored: bool = True) -> str:
    capa_id = open_capa(db, clock, scored)
    save_draft(db, clock, capa_id, "U02", content, "draft")
    fire_signed(db, clock, capa_id, "return_section", "U01", ["U01"], {"comment": "Rework."}, comment="Rework.")
    return capa_id


def current(db, capa_id: str):
    capa = load(db, Clock()).capas[capa_id]
    return max((item for item in capa.revisions if item.section == Section.PROBLEM_RISK), key=lambda item: item.number)


def app() -> AppTest:
    at = AppTest.from_file(str(APP), default_timeout=60)
    at.run()
    assert not at.exception
    return at


def show(at: AppTest, record: str, user: str = "U02") -> AppTest:
    at.selectbox(key="user").set_value(user).run()
    at.selectbox(key="page").set_value("Record").run()
    at.selectbox(key="record").set_value(record).run()
    assert not at.exception, record
    return at


def field(at: AppTest, kind: str, name: str):
    found = [element for element in at.get(kind) if element.key and element.key.startswith("field-") and element.key.endswith(f"-{name}")]
    assert len(found) == 1, (kind, name, len(found))
    return found[0]


def texts(at: AppTest) -> list[str]:
    return [str(element.value) for element in at.get("text")]


def saved_as_shown(db, capa_id: str, at: AppTest) -> dict:
    number = current(db, capa_id).number
    [reason] = [element for element in at.get("text_input") if element.label == "Reason"]
    reason.set_value("Kept as shown.").run()
    [button] = [element for element in at.get("button") if element.label == "Save draft"]
    button.click().run()
    assert not at.exception and [element.value for element in at.get("error")] == []
    after = current(db, capa_id)
    assert after.number == number
    return json.loads(after.content)


def scores(at: AppTest) -> tuple:
    return field(at, "selectbox", "severity").value, field(at, "selectbox", "occurrence").value


@pytest.mark.req("UI-3", "RISK-1", "CA-r")
@pytest.mark.parametrize("severity", [1, 5])
def test_the_copied_severity_wins_and_only_the_missing_occurrence_comes_from_the_triage(db, severity):
    assert severity != COUNTED
    clock = Clock()
    capa_id = return_problem(db, clock, problem(severity, None))
    at = show(app(), capa_id)
    assert FILLED.format(number=1, status="returned") in texts(at)
    assert TRIAGE_LINE in texts(at)
    assert scores(at) == (severity, OCCURRENCE)
    assert field(at, "text_area", "statement").value.endswith(" [earlier]")
    assert saved_as_shown(db, capa_id, at) == problem(severity, OCCURRENCE)


@pytest.mark.req("UI-3", "RISK-1", "CA-r")
@pytest.mark.parametrize("occurrence", [1, 5])
def test_the_copied_occurrence_wins_and_only_the_missing_severity_comes_from_the_triage(db, occurrence):
    assert occurrence != OCCURRENCE
    clock = Clock()
    capa_id = return_problem(db, clock, problem(None, occurrence))
    at = show(app(), capa_id)
    assert TRIAGE_LINE in texts(at)
    assert scores(at) == (COUNTED, occurrence)
    assert saved_as_shown(db, capa_id, at) == problem(COUNTED, occurrence)


@pytest.mark.req("UI-3", "RISK-1", "CA-r")
def test_both_copied_scores_win_over_the_triage_after_a_return_from_closure(db):
    clock = Clock()
    capa_id = open_capa(db, clock)
    signed = problem(3, 4, reason="Field data shows a lower severity.", mark=" [signed]")
    save_draft(db, clock, capa_id, "U02", signed, "draft")
    fire_signed(db, clock, capa_id, "approve_problem_risk", "U01", ["U02", "U01"], {})
    for section, transition, params in ((Section.CONTAINMENT, "approve_containment", {"containment_needed": True}),
                                        (Section.INVESTIGATION, "approve_investigation", {"cause_basis": "root_cause"}),
                                        (Section.ACTION_PLAN, "approve_action_plan", {}),
                                        (Section.IMPLEMENTATION, "approve_implementation", {})):
        save_draft(db, clock, capa_id, "U02", S1["drafts"][section.value], "draft")
        fire_signed(db, clock, capa_id, transition, "U01", ["U02", "U01"], params)
    fire_signed(db, clock, capa_id, "start_effectiveness_review", "U01", [], {"trigger": "window_elapsed"})
    save_draft(db, clock, capa_id, "U02", S1["drafts"]["effectiveness"], "draft")
    fire_signed(db, clock, capa_id, "approve_effectiveness_pass", "U01", ["U02", "U01"], {})
    fire_signed(db, clock, capa_id, "submit_for_closure_approval", "U01", [], {})
    fire_signed(db, clock, capa_id, "return_from_closure", "U01", ["U01"],
                {"target_section": Section.PROBLEM_RISK, "comment": "Restate."}, comment="Restate.")
    assert load(db, clock).capas[capa_id].state == CapaState.PROBLEM_RISK
    at = show(app(), capa_id)
    assert FILLED.format(number=1, status="signed") in texts(at)
    assert scores(at) == (3, 4)
    assert field(at, "text_area", "risk_change_reason").value == "Field data shows a lower severity."
    assert saved_as_shown(db, capa_id, at) == signed


@pytest.mark.req("UI-3", "RISK-1", "CA-r")
def test_with_neither_score_copied_both_come_from_the_triage(db):
    clock = Clock()
    capa_id = return_problem(db, clock, problem(None, None))
    at = show(app(), capa_id)
    assert scores(at) == (COUNTED, OCCURRENCE)
    assert saved_as_shown(db, capa_id, at) == problem(COUNTED, OCCURRENCE)


@pytest.mark.req("UI-3", "CA-r")
def test_under_triage_rules_0_13_the_copy_is_shown_as_it_is(db):
    clock = Clock("2026-12-04")  # signed before rules 0.14 (2026-12-06): triage without scores
    capa_id = return_problem(db, clock, problem(None, 4), scored=False)
    at = show(app(), capa_id)
    assert FILLED.format(number=1, status="returned") in texts(at)
    assert not [text for text in texts(at) if text.startswith("From the signed triage")]
    assert scores(at) == (None, 4)
    assert saved_as_shown(db, capa_id, at) == problem(None, 4)
