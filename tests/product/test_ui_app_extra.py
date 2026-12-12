"""Additional UI cases for explicit human transition choices and editable empty tables."""

from __future__ import annotations

import json
import socket
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from capa.model import RiskClass, Section
from ui.forms import content_to_form
from ui.workflow import fire_signed, load, receive, save_draft

REPO = Path(__file__).resolve().parents[2]
APP = REPO / "ui" / "app.py"
STORIES = REPO / "demo" / "stories"


class Counter:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 5, 9, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        self.now += timedelta(minutes=1)
        return self.now


def story(name: str) -> dict:
    return json.loads((STORIES / f"{name}.json").read_text(encoding="utf-8"))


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


def app() -> AppTest:
    at = AppTest.from_file(str(APP), default_timeout=60)
    at.run()
    assert not at.exception
    return at


def show(at: AppTest, record_id: str, user: str = "U01") -> AppTest:
    at.selectbox(key="user").set_value(user).run()
    at.selectbox(key="page").set_value("Record").run()
    at.selectbox(key="record").set_value(record_id).run()
    assert not at.exception
    return at


def keyed(at: AppTest, kind: str, prefix: str):
    matches = [element for element in at.get(kind) if element.key.startswith(prefix)]
    assert len(matches) == 1, (kind, prefix, [element.key for element in at.get(kind)])
    return matches[0]


def keyed_suffix(at: AppTest, kind: str, suffix: str):
    matches = [element for element in at.get(kind) if element.key.endswith(suffix)]
    assert len(matches) == 1, (kind, suffix, [element.key for element in at.get(kind)])
    return matches[0]


def open_capa(db, clock, risk: RiskClass = RiskClass.LOW) -> str:
    event = receive(db, clock, "U01", story("S1")["event_details"])
    return fire_signed(db, clock, event.id, "triage_open_capa", "U01", ["U01"],
                       {"risk_class": risk, "rationale": "Open for test.", "owner_id": "U02"}).capa_id


@pytest.mark.req("CA-r", "FDA-11")
def test_transition_parameters_are_chosen_and_reach_the_state_machine(db):
    clock = Counter()
    event = receive(db, clock, "U01", story("S1")["event_details"])
    at = show(app(), event.id)
    prefix = f"param-{event.id}-triage_open_capa"
    at.selectbox(key=f"action-{event.id}-TRIAGE_REVIEW").set_value("triage_open_capa").run()
    at.selectbox(key=f"{prefix}-potential_severity").set_value("1").run()
    at.selectbox(key=f"{prefix}-occurrence").set_value("1").run()
    at.text_input(key=f"{prefix}-rationale").set_value("Open at low risk.").run()
    at.selectbox(key=f"{prefix}-owner_id").set_value("U04").run()
    at.button(key=f"submit-{event.id}-triage_open_capa").click().run()
    opened = load(db, clock).capas["CAPA-0001"]
    assert (opened.risk_class, opened.owner_id) == (RiskClass.LOW, "U04")

    duplicate = receive(db, clock, "U01", dict(story("S1")["event_details"], description="Duplicate report."))
    show(at, duplicate.id)
    prefix = f"param-{duplicate.id}-triage_duplicate"
    at.selectbox(key=f"action-{duplicate.id}-TRIAGE_REVIEW").set_value("triage_duplicate").run()
    at.selectbox(key=f"{prefix}-potential_severity").set_value("1").run()
    at.selectbox(key=f"{prefix}-occurrence").set_value("1").run()
    at.text_input(key=f"{prefix}-rationale").set_value("Already tracked.").run()
    at.selectbox(key=f"{prefix}-duplicate_of").set_value(opened.id).run()
    at.button(key=f"submit-{duplicate.id}-triage_duplicate").click().run()
    assert load(db, clock).events[duplicate.id].state.value == "LINKED_TO_CAPA"

    unchosen = receive(db, clock, "U01", dict(story("S1")["event_details"], description="Needs a choice."))
    show(at, unchosen.id)
    at.selectbox(key=f"action-{unchosen.id}-TRIAGE_REVIEW").set_value("triage_open_capa").run()
    before = db.read_bytes()
    at.button(key=f"submit-{unchosen.id}-triage_open_capa").click().run()
    assert db.read_bytes() == before
    assert any("missing_input" in str(element.value) for element in at.get("code"))

    no_containment = open_capa(db, clock)
    save_draft(db, clock, no_containment, "U02", story("S1")["drafts"]["problem_risk"], "Prepared problem.")
    fire_signed(db, clock, no_containment, "approve_problem_risk", "U01", ["U02", "U01"], {})
    save_draft(db, clock, no_containment, "U02", story("S1")["drafts"]["containment"], "Prepared containment.")
    show(at, no_containment)
    at.selectbox(key=f"action-{no_containment}-CONTAINMENT").set_value("approve_containment").run()
    at.selectbox(key=f"param-{no_containment}-approve_containment-containment_needed").set_value(False).run()
    at.button(key=f"submit-{no_containment}-approve_containment").click().run()
    assert dict(load(db, clock).trail.entries[-1].params)["containment_needed"] is False

    potential_cause = open_capa(db, clock)
    save_draft(db, clock, potential_cause, "U02", story("S1")["drafts"]["problem_risk"], "Prepared problem.")
    fire_signed(db, clock, potential_cause, "approve_problem_risk", "U01", ["U02", "U01"], {})
    save_draft(db, clock, potential_cause, "U02", story("S1")["drafts"]["containment"], "Prepared containment.")
    fire_signed(db, clock, potential_cause, "approve_containment", "U01", ["U02", "U01"], {"containment_needed": True})
    save_draft(db, clock, potential_cause, "U02", story("S1")["drafts"]["investigation"], "Prepared investigation.")
    show(at, potential_cause)
    at.selectbox(key=f"action-{potential_cause}-INVESTIGATION").set_value("approve_investigation").run()
    at.selectbox(key=f"param-{potential_cause}-approve_investigation-cause_basis").set_value("potential_cause").run()
    at.button(key=f"submit-{potential_cause}-approve_investigation").click().run()
    assert dict(load(db, clock).trail.entries[-1].params)["cause_basis"] == "potential_cause"


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_prepared_draft_populates_widgets_but_saves_only_on_save_click(db):
    clock = Counter()
    capa_id = open_capa(db, clock)
    at = show(app(), capa_id, "U02")
    before = db.read_bytes()
    keyed(at, "button", "draft-CAPA-0001-problem_risk-").click().run()
    assert db.read_bytes() == before
    expected = content_to_form(Section.PROBLEM_RISK, story("S1")["drafts"]["problem_risk"])
    for name, value in expected.items():
        widget = keyed_suffix(at, "text_area" if name in {"statement", "risk_change_reason"} else "selectbox", f"-{name}")
        assert widget.value == value
    keyed(at, "text_input", "reason-CAPA-0001-problem_risk-").set_value("Use the prepared draft.").run()
    keyed(at, "button", "save-CAPA-0001-problem_risk-").click().run()
    capa = load(db, clock).capas[capa_id]
    current = max((revision for revision in capa.revisions if revision.section == Section.PROBLEM_RISK), key=lambda revision: revision.number)
    assert json.loads(current.content) == story("S1")["drafts"]["problem_risk"]


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_empty_table_has_schema_columns_and_saves_an_added_row(db):
    clock = Counter()
    capa_id = open_capa(db, clock)
    save_draft(db, clock, capa_id, "U02", story("S1")["drafts"]["problem_risk"], "Prepared problem.")
    fire_signed(db, clock, capa_id, "approve_problem_risk", "U01", ["U02", "U01"], {})
    at = show(app(), capa_id, "U02")
    editor = at.get("data_editor")[0]
    columns = ["id", "description", "owner", "done_on", "result"]
    assert list(editor.value.columns) == columns
    at.session_state[editor.key] = {
        "edited_rows": {},
        "added_rows": [{"id": "C1", "description": "Hold affected product.", "owner": "U04", "done_on": "2026-12-05", "result": "Held."}],
        "deleted_rows": [],
    }
    at.run()
    keyed(at, "text_input", "reason-CAPA-0001-containment-").set_value("Add containment action.").run()
    keyed(at, "button", "save-CAPA-0001-containment-").click().run()
    capa = load(db, clock).capas[capa_id]
    current = max((revision for revision in capa.revisions if revision.section == Section.CONTAINMENT), key=lambda revision: revision.number)
    assert json.loads(current.content)["actions"] == [{"id": "C1", "description": "Hold affected product.", "owner": "U04", "done_on": "2026-12-05", "result": "Held."}]
