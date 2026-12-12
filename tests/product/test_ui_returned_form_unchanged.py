"""Key tests: the copy is only what the form shows first (returned-section-form spec, P1, C2, UI-3).

Showing the copied form stores nothing; the section is signed only after a person saves it as a draft,
with a reason, as before; signatures, guards and stored data are unchanged; "Use the prepared draft"
of a demo story still replaces the form, copied or not.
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
from ui.workflow import UiError, fire_signed, load, receive, save_draft

REPO = Path(__file__).resolve().parents[2]
APP = REPO / "ui" / "app.py"
S1 = json.loads((REPO / "demo" / "stories" / "S1.json").read_text(encoding="utf-8"))
FILLED = "Filled in from revision {number} ({status}). Not saved until you press Save draft."
APPROVALS = {
    Section.PROBLEM_RISK: ("approve_problem_risk", {}),
    Section.CONTAINMENT: ("approve_containment", {"containment_needed": True}),
    Section.INVESTIGATION: ("approve_investigation", {"cause_basis": "root_cause"}),
    Section.ACTION_PLAN: ("approve_action_plan", {}),
    Section.IMPLEMENTATION: ("approve_implementation", {}),
}


class Clock:
    def __init__(self) -> None:
        self.now = datetime.fromisoformat("2026-12-07T09:00:00+00:00")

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


def marked(section: Section, mark: str) -> dict:
    content = copy.deepcopy(S1["drafts"][section.value])
    if section is Section.PROBLEM_RISK:
        content["statement"] += mark
    else:
        content["actions"][-1]["result"] += mark
    return content


def triage_params() -> dict:
    return {"potential_severity": "4", "exposure": "released", "occurrence": "3", "direct_process": False,
            "repeat_finding": False, "risk_class": RiskClass.HIGH, "rationale": "Signed by the QAM.", "owner_id": "U02"}


def returned_from_closure(db, clock, section: Section, story: bool) -> str:
    """A CAPA at closure approval, every section signed with marked content, returned to `section`."""
    details = S1["event_details"] if story else dict(S1["event_details"], description="Free flow (no story).")
    event = receive(db, clock, "U01", details)
    capa_id = fire_signed(db, clock, event.id, "triage_open_capa", "U01", ["U01"], triage_params()).capa_id
    for item, (transition, params) in APPROVALS.items():
        content = marked(item, " [signed]") if item in (Section.PROBLEM_RISK, Section.CONTAINMENT) else S1["drafts"][item.value]
        save_draft(db, clock, capa_id, "U02", content, "draft")
        fire_signed(db, clock, capa_id, transition, "U01", ["U02", "U01"], params)
    fire_signed(db, clock, capa_id, "start_effectiveness_review", "U01", [], {"trigger": "window_elapsed"})
    save_draft(db, clock, capa_id, "U02", S1["drafts"]["effectiveness"], "draft")
    fire_signed(db, clock, capa_id, "approve_effectiveness_pass", "U01", ["U02", "U01"], {})
    fire_signed(db, clock, capa_id, "submit_for_closure_approval", "U01", [], {})
    fire_signed(db, clock, capa_id, "return_from_closure", "U01", ["U01"],
                {"target_section": section, "comment": "Review gap."}, comment="Review gap.")
    assert load(db, clock).capas[capa_id].state == section.state
    return capa_id


def revisions(db, capa_id: str, section: Section):
    capa = load(db, Clock()).capas[capa_id]
    return sorted((item for item in capa.revisions if item.section == section), key=lambda item: item.number)


def trail(db) -> list:
    return [(entry.seq, entry.action, entry.record_id) for entry in load(db, Clock()).trail.entries]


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


def labelled(at: AppTest, kind: str, label: str):
    found = [element for element in at.get(kind) if element.label == label]
    assert len(found) == 1, (kind, label, len(found))
    return found[0]


def statement(at: AppTest) -> str:
    found = [element for element in at.get("text_area") if element.key and element.key.startswith("field-") and element.key.endswith("-statement")]
    assert len(found) == 1
    return found[0].value


def texts(at: AppTest) -> list[str]:
    return [str(element.value) for element in at.get("text")]


@pytest.mark.req("UI-3", "CA-r", "FDA-11")
@pytest.mark.parametrize("section", [Section.PROBLEM_RISK, Section.CONTAINMENT])
def test_showing_the_copied_form_stores_nothing_and_the_empty_revision_cannot_be_signed(db, section):
    clock = Clock()
    capa_id = returned_from_closure(db, clock, section, story=False)
    before_bytes, before_trail = db.read_bytes(), trail(db)
    at = show(app(), capa_id)
    assert FILLED.format(number=1, status="signed") in texts(at)
    show(at, capa_id, user="U01")
    show(at, capa_id, user="U02")
    assert db.read_bytes() == before_bytes and trail(db) == before_trail
    assert revisions(db, capa_id, section)[-1].content == "{}"
    transition, params = APPROVALS[section]
    with pytest.raises(UiError) as refused:
        fire_signed(db, clock, capa_id, transition, "U01", ["U02", "U01"], params)
    assert refused.value.code == "section_empty"
    assert db.read_bytes() == before_bytes


@pytest.mark.req("UI-3", "CA-r", "FDA-11")
def test_saving_the_copy_needs_a_reason_and_is_then_signed_as_any_draft(db):
    clock = Clock()
    capa_id = returned_from_closure(db, clock, Section.CONTAINMENT, story=False)
    before = db.read_bytes()
    at = show(app(), capa_id)
    labelled(at, "button", "Save draft").click().run()
    assert "Refused" in [element.value for element in at.get("error")]
    assert db.read_bytes() == before
    labelled(at, "text_input", "Reason").set_value("Unchanged: the gap is in another record.").run()
    labelled(at, "button", "Save draft").click().run()
    assert not at.exception and [element.value for element in at.get("error")] == []
    entries = [entry for entry in load(db, clock).trail.entries if entry.record_id == capa_id]
    assert entries[-1].action == "section_content_saved" and entries[-1].reason == "Unchanged: the gap is in another record."
    assert entries[-1].actor_id == "U02"
    fire_signed(db, clock, capa_id, "approve_containment", "U01", ["U02", "U01"], {"containment_needed": True})
    first, second = revisions(db, capa_id, Section.CONTAINMENT)
    assert (first.status.value, second.status.value) == ("signed", "signed")
    assert json.loads(second.content) == json.loads(first.content) == marked(Section.CONTAINMENT, " [signed]")
    assert [(item.signer_id, item.meaning) for item in second.signatures] == [(item.signer_id, item.meaning) for item in first.signatures]
    assert second.supersedes == first.number and second.signatures[0].timestamp > first.signatures[-1].timestamp
    assert load(db, clock).capas[capa_id].state == CapaState.CLOSURE_REVIEW


@pytest.mark.req("UI-3", "CA-r")
@pytest.mark.parametrize("section", [Section.PROBLEM_RISK, Section.CONTAINMENT])
def test_use_the_prepared_draft_still_replaces_the_copied_form(db, section):
    clock = Clock()
    capa_id = returned_from_closure(db, clock, section, story=True)
    at = show(app(), capa_id)
    assert FILLED.format(number=1, status="signed") in texts(at)
    if section is Section.PROBLEM_RISK:
        assert statement(at) == marked(section, " [signed]")["statement"]
    labelled(at, "button", "Use the prepared draft").click().run()
    assert not at.exception
    assert not [text for text in texts(at) if text.startswith("Filled in from revision")]
    if section is Section.PROBLEM_RISK:
        assert statement(at) == S1["drafts"]["problem_risk"]["statement"]
    labelled(at, "text_input", "Reason").set_value("Prepared draft.").run()
    labelled(at, "button", "Save draft").click().run()
    assert not at.exception and [element.value for element in at.get("error")] == []
    assert json.loads(revisions(db, capa_id, section)[-1].content) == S1["drafts"][section.value]
