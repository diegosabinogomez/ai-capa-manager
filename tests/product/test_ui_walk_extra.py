"""Click-driven regressions for CAPA section forms and the complete S1 walk."""

from __future__ import annotations

import json
import socket
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from capa.model import RiskClass, Section
from ui.forms import FIELDS, content_to_form
from ui.workflow import load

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
    clean(at)
    return at


def clean(at: AppTest) -> None:
    assert not at.exception
    assert not at.get("error")


def one(at: AppTest, kind: str, predicate):
    matches = [element for element in at.get(kind) if predicate(element)]
    assert len(matches) == 1, (kind, [element.key for element in matches])
    return matches[0]


def key_prefix(at: AppTest, kind: str, prefix: str):
    return one(at, kind, lambda element: element.key.startswith(prefix))


def key_suffix(at: AppTest, kind: str, suffix: str):
    return one(at, kind, lambda element: element.key.endswith(suffix))


def label(at: AppTest, kind: str, text: str):
    return one(at, kind, lambda element: element.proto.label == text)


def show(at: AppTest, user: str, record_id: str) -> None:
    at.selectbox(key="user").set_value(user).run()
    at.selectbox(key="page").set_value("Record").run()
    at.selectbox(key="record").set_value(record_id).run()
    clean(at)


def start_s1(at: AppTest) -> str:
    at.selectbox(key="user").set_value("U01").run()
    at.selectbox(key="page").set_value("New event").run()
    at.button(key="start-S1").click().run()
    clean(at)
    return "QE-0001"


def receive_typed_event(at: AppTest, event_id: str) -> str:
    at.selectbox(key="user").set_value("U01").run()
    at.selectbox(key="page").set_value("New event").run()
    label(at, "selectbox", "Source").set_value("complaint")
    label(at, "text_input", "Received on").set_value("2026-12-05")
    label(at, "text_input", "Product").set_value("Typed infusion set")
    label(at, "text_input", "Lot").set_value("LOT-TYPED")
    label(at, "text_area", "Description").set_value("A user entered this event.")
    label(at, "button", "Receive event").click().run()
    clean(at)
    return event_id


def open_capa(at: AppTest, event_id: str, risk: RiskClass) -> str:
    show(at, "U01", event_id)
    prefix = f"param-{event_id}-triage_open_capa"
    at.selectbox(key=f"action-{event_id}-TRIAGE_REVIEW").set_value("triage_open_capa").run()
    # triage-record spec: the QAM gives the scores and the form derives the class
    potential, occurrence = {RiskClass.HIGH: ("4", "3"), RiskClass.LOW: ("1", "1")}[risk]
    at.selectbox(key=f"{prefix}-potential_severity").set_value(potential).run()
    at.selectbox(key=f"{prefix}-occurrence").set_value(occurrence).run()
    at.text_input(key=f"{prefix}-rationale").set_value("A person opened this CAPA.").run()
    at.selectbox(key=f"{prefix}-owner_id").set_value("U02").run()
    at.button(key=f"submit-{event_id}-triage_open_capa").click().run()
    clean(at)
    return "CAPA-0001" if event_id == "QE-0001" else "CAPA-0002"


def transition(at: AppTest, record_id: str, name: str, params: dict | None = None, signer: str | None = None) -> None:
    state = next(element.key.rsplit("-", 1)[1] for element in at.get("selectbox") if element.key.startswith(f"action-{record_id}-"))
    at.selectbox(key=f"action-{record_id}-{state}").set_value(name).run()
    for field, value in (params or {}).items():
        key = f"param-{record_id}-{name}-{field}"
        widget = at.selectbox(key=key) if field in {"risk_class", "owner_id", "containment_needed", "cause_basis", "trigger", "result", "target_section"} else at.text_input(key=key)
        widget.set_value(value).run()
    if signer is not None:
        key_prefix(at, "selectbox", f"signer-{record_id}-{name}-").set_value(signer).run()
    at.button(key=f"submit-{record_id}-{name}").click().run()
    clean(at)


def save_prepared(at: AppTest, db, record_id: str, section: Section) -> None:
    show(at, "U02", record_id)
    before = db.read_bytes()
    label(at, "button", "Use the prepared draft").click().run()
    clean(at)
    assert db.read_bytes() == before
    label(at, "text_input", "Reason").set_value(f"Prepared {section.value}.").run()
    label(at, "button", "Save draft").click().run()
    clean(at)
    capa = load(db, Counter()).capas[record_id]
    current = max((revision for revision in capa.revisions if revision.section == section), key=lambda revision: revision.number)
    assert json.loads(current.content) == story("S1")["drafts"][section.value]


def widget_kind(kind: object) -> str:
    if isinstance(kind, str):
        if kind in {"text", "ntext", "texts"}:
            return "text_area"
        if kind == "date":
            return "text_input"
        return "selectbox"
    return "selectbox"


def fill_form_from_content(at: AppTest, section: Section, content: dict) -> None:
    form = content_to_form(section, content)
    for name, kind in FIELDS[section.value].items():
        if isinstance(kind, tuple) and kind[0] == "table":
            editor = key_suffix(at, "data_editor", f"-{name}")
            at.session_state[editor.key] = {"edited_rows": {}, "added_rows": form[name], "deleted_rows": []}
            at.run()
            clean(at)
        elif isinstance(kind, tuple) and kind[0] == "object":
            for child, child_kind in kind[1].items():
                field = f"{name}.{child}"
                key_suffix(at, widget_kind(child_kind), f"-{field}").set_value(form[field]).run()
                clean(at)
        else:
            key_suffix(at, widget_kind(kind), f"-{name}").set_value(form[name]).run()
            clean(at)


def save_typed(at: AppTest, db, record_id: str, section: Section, content: dict) -> None:
    show(at, "U02", record_id)
    fill_form_from_content(at, section, content)
    label(at, "text_input", "Reason").set_value(f"Typed {section.value}.").run()
    label(at, "button", "Save draft").click().run()
    clean(at)
    capa = load(db, Counter()).capas[record_id]
    current = max((revision for revision in capa.revisions if revision.section == section), key=lambda revision: revision.number)
    assert json.loads(current.content) == content


@pytest.mark.req("CA-r", "FDA-11", "ISO-4.2.5")
def test_s1_walks_all_sections_by_clicks_and_closes_without_render_errors(db):
    at = app()
    event_id = start_s1(at)
    capa_id = open_capa(at, event_id, RiskClass.HIGH)

    save_prepared(at, db, capa_id, Section.PROBLEM_RISK)
    show(at, "U01", capa_id)
    transition(at, capa_id, "return_section", {"comment": "Please clarify the impact."})
    save_prepared(at, db, capa_id, Section.PROBLEM_RISK)
    show(at, "U01", capa_id)
    transition(at, capa_id, "approve_problem_risk")

    for section, action, params in (
        (Section.CONTAINMENT, "approve_containment", {"containment_needed": True}),
        (Section.INVESTIGATION, "approve_investigation", {"cause_basis": "root_cause"}),
        (Section.ACTION_PLAN, "approve_action_plan", {}),
        (Section.IMPLEMENTATION, "approve_implementation", {}),
    ):
        save_prepared(at, db, capa_id, section)
        show(at, "U01", capa_id)
        transition(at, capa_id, action, params)

    transition(at, capa_id, "start_effectiveness_review", {"trigger": "window_elapsed"})
    save_prepared(at, db, capa_id, Section.EFFECTIVENESS)
    show(at, "U01", capa_id)
    transition(at, capa_id, "approve_effectiveness_pass")
    transition(at, capa_id, "submit_for_closure_approval")
    transition(at, capa_id, "approve_closure", signer="U03")
    assert load(db, Counter()).capas[capa_id].state.value == "CLOSED"


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_typed_event_uses_typed_yes_no_table_columns_and_reaches_action_plan(db):
    at = app()
    event_id = receive_typed_event(at, "QE-0001")
    capa_id = open_capa(at, event_id, RiskClass.LOW)
    drafts = story("S1")["drafts"]

    # triage-record spec (SOP §7.3.2): the draft's S 4, O 3 revise the triage's S 1, O 1, with a reason
    save_typed(at, db, capa_id, Section.PROBLEM_RISK, dict(drafts["problem_risk"], risk_change_reason="Typed scores revised."))
    show(at, "U01", capa_id)
    transition(at, capa_id, "approve_problem_risk")
    save_typed(at, db, capa_id, Section.CONTAINMENT, drafts["containment"])
    show(at, "U01", capa_id)
    transition(at, capa_id, "approve_containment", {"containment_needed": True})
    save_typed(at, db, capa_id, Section.INVESTIGATION, drafts["investigation"])
    stored = load(db, Counter()).capas[capa_id]
    investigation = max((revision for revision in stored.revisions if revision.section == Section.INVESTIGATION), key=lambda revision: revision.number)
    assert isinstance(json.loads(investigation.content)["scope_extension"][0]["affected"], bool)
    show(at, "U01", capa_id)
    transition(at, capa_id, "approve_investigation", {"cause_basis": "root_cause"})
    save_typed(at, db, capa_id, Section.ACTION_PLAN, drafts["action_plan"])
    stored = load(db, Counter()).capas[capa_id]
    plan = max((revision for revision in stored.revisions if revision.section == Section.ACTION_PLAN), key=lambda revision: revision.number)
    assert isinstance(json.loads(plan.content)["actions"][0]["impact"]["adverse"], bool)
    show(at, "U01", capa_id)
    transition(at, capa_id, "approve_action_plan")
    assert load(db, Counter()).capas[capa_id].state.value == "IMPLEMENTATION"


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_section_widgets_are_isolated_by_record_and_refresh_after_saved_content_changes(db):
    at = app()
    first_event = start_s1(at)
    first = open_capa(at, first_event, RiskClass.LOW)
    save_prepared(at, db, first, Section.PROBLEM_RISK)

    second_event = receive_typed_event(at, "QE-0002")
    second = open_capa(at, second_event, RiskClass.LOW)
    second_content = {"statement": "Second CAPA has its own problem.", "severity": 2, "occurrence": 1, "risk_change_reason": None}
    save_typed(at, db, second, Section.PROBLEM_RISK, second_content)

    first_statement = story("S1")["drafts"]["problem_risk"]["statement"]
    show(at, "U02", first)
    assert key_suffix(at, "text_area", "-statement").value == first_statement
    show(at, "U02", second)
    assert key_suffix(at, "text_area", "-statement").value == second_content["statement"]
    assert json.loads(max((revision for revision in load(db, Counter()).capas[second].revisions if revision.section == Section.PROBLEM_RISK), key=lambda revision: revision.number).content) == second_content

    other = app()
    show(other, "U02", second)
    key_suffix(other, "text_area", "-statement").set_value("Second CAPA changed in another session.").run()
    label(other, "text_input", "Reason").set_value("External correction.").run()
    label(other, "button", "Save draft").click().run()
    clean(other)

    at.run()
    clean(at)
    assert key_suffix(at, "text_area", "-statement").value == "Second CAPA changed in another session."
