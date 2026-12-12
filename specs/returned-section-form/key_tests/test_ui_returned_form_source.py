"""Key tests: a returned section's form starts from the revision before it (returned-section-form spec, P1, UI-3).

The running app (streamlit.testing.v1.AppTest) with every network connection refused. Records are
walked through `ui.workflow` (no story: the event details match none, so "Use the prepared draft" is
absent); each section's content carries a mark of its own, so a copy from the wrong revision, the
wrong section or a story draft is seen. The form a person is shown is read back by pressing
"Save draft" without changing anything: the stored draft is then exactly what the form started with.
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
from ui.workflow import fire_signed, load, receive, save_draft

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
MARKUP = ("markdown", "title", "header", "subheader", "caption", "info", "warning", "error", "success", "toast",
          "latex", "exception")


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
    """S1's draft of the section with one free-text field of its own ending in `mark`."""
    content = copy.deepcopy(S1["drafts"][section.value])
    if section is Section.PROBLEM_RISK:
        content["statement"] += mark
    elif section is Section.CONTAINMENT:
        content["actions"][-1]["result"] += mark
    elif section is Section.INVESTIGATION:
        content["hypotheses"][-1]["verification"] += mark
    elif section is Section.ACTION_PLAN:
        content["actions"][-1]["description"] += mark
    elif section is Section.IMPLEMENTATION:
        content["actions"][-1]["evidence"][-1] += mark
    else:
        content["checks"][-1]["data"] += mark
    return content


def details() -> dict:
    return {"schema_version": "1", "source": "complaint", "received_on": "2026-12-01", "product": "Pump P",
            "lot": None, "description": "Free flow when the door opened (no story)."}


def triage_params() -> dict:
    return {"potential_severity": "4", "exposure": "released", "occurrence": "3", "direct_process": False,
            "repeat_finding": False, "risk_class": RiskClass.HIGH, "rationale": "Signed by the QAM.", "owner_id": "U02"}


def walk(db, clock, until: CapaState) -> str:
    """A CAPA walked with marked content (mark ' [signed <section>]') up to `until`."""
    event = receive(db, clock, "U01", details())
    capa_id = fire_signed(db, clock, event.id, "triage_open_capa", "U01", ["U01"], triage_params()).capa_id
    for section, (transition, params) in APPROVALS.items():
        if until == section.state:
            return capa_id
        save_draft(db, clock, capa_id, "U02", marked(section, f" [signed {section.value}]"), "draft")
        fire_signed(db, clock, capa_id, transition, "U01", ["U02", "U01"], params)
    fire_signed(db, clock, capa_id, "start_effectiveness_review", "U01", [], {"trigger": "window_elapsed"})
    if until == CapaState.EFFECTIVENESS_REVIEW:
        return capa_id
    save_draft(db, clock, capa_id, "U02", marked(Section.EFFECTIVENESS, " [signed effectiveness]"), "draft")
    fire_signed(db, clock, capa_id, "approve_effectiveness_pass", "U01", ["U02", "U01"], {})
    fire_signed(db, clock, capa_id, "submit_for_closure_approval", "U01", [], {})
    assert until == CapaState.CLOSURE_APPROVAL
    return capa_id


def revisions(db, capa_id: str, section: Section):
    capa = load(db, Clock()).capas[capa_id]
    return sorted((item for item in capa.revisions if item.section == section), key=lambda item: item.number)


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


def texts(at: AppTest) -> list[str]:
    return [str(element.value) for element in at.get("text")]


def save_as_shown(at: AppTest, reason: str = "Kept as shown.") -> None:
    labelled(at, "text_input", "Reason").set_value(reason).run()
    labelled(at, "button", "Save draft").click().run()
    assert not at.exception
    assert [element.value for element in at.get("error")] == []


def started_from(db, capa_id: str, section: Section) -> dict:
    """The form the section's author is shown, read back through an unchanged Save draft."""
    current = revisions(db, capa_id, section)[-1]
    at = show(app(), capa_id)
    save_as_shown(at)
    after = revisions(db, capa_id, section)[-1]
    assert after.number == current.number
    return json.loads(after.content)


# --- return_from_closure: the earlier revision is signed (the PO's case: containment) -----------


@pytest.mark.req("UI-3", "CA-r", "ISO-4.2.5")
@pytest.mark.parametrize("section", list(Section))
def test_a_section_returned_from_closure_starts_from_its_signed_revision(db, section):
    clock = Clock()
    capa_id = walk(db, clock, CapaState.CLOSURE_APPROVAL)
    fire_signed(db, clock, capa_id, "return_from_closure", "U01", ["U01"],
                {"target_section": section, "comment": "Review gap: rework this section."}, comment="Review gap: rework this section.")
    before = revisions(db, capa_id, section)
    assert [item.status.value for item in before] == ["signed", "open"] and before[-1].content == "{}"
    at = show(app(), capa_id)
    assert FILLED.format(number=1, status="signed") in texts(at)
    assert started_from(db, capa_id, section) == marked(section, f" [signed {section.value}]")


# --- return_section: the earlier revision is returned, not signed ---------------------------------


@pytest.mark.req("UI-3", "CA-r", "ISO-4.2.5")
@pytest.mark.parametrize("section", list(Section))
def test_a_section_returned_by_its_approver_starts_from_the_returned_revision(db, section):
    clock = Clock()
    capa_id = walk(db, clock, section.state)
    save_draft(db, clock, capa_id, "U02", marked(section, " [returned]"), "draft")
    fire_signed(db, clock, capa_id, "return_section", "U01", ["U01"], {"comment": "Please rework."}, comment="Please rework.")
    before = revisions(db, capa_id, section)
    assert [item.status.value for item in before] == ["returned", "open"] and before[-1].content == "{}"
    at = show(app(), capa_id)
    assert FILLED.format(number=1, status="returned") in texts(at)
    assert started_from(db, capa_id, section) == marked(section, " [returned]")


@pytest.mark.req("UI-3", "CA-r")
def test_after_a_second_return_the_form_starts_from_the_latest_revision_not_the_first(db):
    clock = Clock()
    capa_id = walk(db, clock, CapaState.CONTAINMENT)
    save_draft(db, clock, capa_id, "U02", marked(Section.CONTAINMENT, " [first]"), "draft")
    fire_signed(db, clock, capa_id, "return_section", "U01", ["U01"], {"comment": "First return."}, comment="First return.")
    save_draft(db, clock, capa_id, "U02", marked(Section.CONTAINMENT, " [second]"), "draft")
    fire_signed(db, clock, capa_id, "return_section", "U01", ["U01"], {"comment": "Second return."}, comment="Second return.")
    assert [item.status.value for item in revisions(db, capa_id, Section.CONTAINMENT)] == ["returned", "returned", "open"]
    at = show(app(), capa_id)
    assert FILLED.format(number=2, status="returned") in texts(at)
    assert FILLED.format(number=1, status="returned") not in texts(at)
    assert started_from(db, capa_id, Section.CONTAINMENT) == marked(Section.CONTAINMENT, " [second]")


@pytest.mark.req("UI-3", "CA-r")
def test_a_section_reopened_by_a_failed_effectiveness_check_starts_from_its_signed_revision(db):
    clock = Clock()
    capa_id = walk(db, clock, CapaState.EFFECTIVENESS_REVIEW)
    save_draft(db, clock, capa_id, "U02", marked(Section.EFFECTIVENESS, " [failed check]"), "draft")
    fire_signed(db, clock, capa_id, "approve_effectiveness_fail", "U01", ["U02", "U01"],
                {"result": "fail", "reason": "Complaints went on."})
    assert [item.status.value for item in revisions(db, capa_id, Section.INVESTIGATION)] == ["signed", "open"]
    at = show(app(), capa_id)
    assert FILLED.format(number=1, status="signed") in texts(at)
    assert started_from(db, capa_id, Section.INVESTIGATION) == marked(Section.INVESTIGATION, " [signed investigation]")


# --- what the copy never does -------------------------------------------------------------------


@pytest.mark.req("UI-3", "CA-r")
def test_a_saved_draft_of_the_new_revision_is_shown_not_the_earlier_revision(db):
    clock = Clock()
    capa_id = walk(db, clock, CapaState.CLOSURE_APPROVAL)
    fire_signed(db, clock, capa_id, "return_from_closure", "U01", ["U01"],
                {"target_section": Section.CONTAINMENT, "comment": "Field notice missing."}, comment="Field notice missing.")
    save_draft(db, clock, capa_id, "U02", marked(Section.CONTAINMENT, " [new draft]"), "draft")
    at = show(app(), capa_id)
    assert not [text for text in texts(at) if text.startswith("Filled in from revision")]
    assert started_from(db, capa_id, Section.CONTAINMENT) == marked(Section.CONTAINMENT, " [new draft]")


@pytest.mark.req("UI-3", "CA-r")
def test_a_section_with_no_earlier_revision_starts_empty(db):
    clock = Clock()
    capa_id = walk(db, clock, CapaState.PROBLEM_RISK)
    at = show(app(), capa_id)
    assert not [text for text in texts(at) if text.startswith("Filled in from revision")]
    statement = [element for element in at.get("text_area") if element.key.endswith("-statement")]
    assert len(statement) == 1 and statement[0].value == ""


@pytest.mark.req("UI-3", "CA-r")
def test_only_the_same_sections_revision_is_copied_and_only_for_its_author(db):
    clock = Clock()
    capa_id = walk(db, clock, CapaState.CLOSURE_APPROVAL)
    fire_signed(db, clock, capa_id, "return_from_closure", "U01", ["U01"],
                {"target_section": Section.INVESTIGATION, "comment": "Root cause evidence missing."}, comment="Root cause evidence missing.")
    approver = show(app(), capa_id, user="U01")
    assert not [text for text in approver.get("text") if str(text.value).startswith("Filled in from revision")]
    assert approver.get("text_area") == [] or not [element for element in approver.get("text_area") if element.key.startswith("field-")]
    shown = started_from(db, capa_id, Section.INVESTIGATION)
    assert shown == marked(Section.INVESTIGATION, " [signed investigation]")
    others = [marked(section, f" [signed {section.value}]") for section in Section if section is not Section.INVESTIGATION]
    assert shown not in others


@pytest.mark.req("UI-3", "DATA-13")
def test_hostile_text_in_the_earlier_revision_is_shown_only_inside_the_form(db):
    hostile = " HOSTILE-R <b>bold</b> <script>alert(1)</script> **star** [x](javascript:alert(1))"
    clock = Clock()
    capa_id = walk(db, clock, CapaState.PROBLEM_RISK)
    save_draft(db, clock, capa_id, "U02", marked(Section.PROBLEM_RISK, hostile), "draft")
    fire_signed(db, clock, capa_id, "return_section", "U01", ["U01"], {"comment": "Rework."}, comment="Rework.")
    at = show(app(), capa_id)
    statement = [element for element in at.get("text_area") if element.key.endswith("-statement")]
    assert len(statement) == 1 and statement[0].value.endswith(hostile)
    for kind in MARKUP:
        assert not [element for element in at.get(kind) if "HOSTILE-R" in str(getattr(element, "value", ""))], kind


@pytest.mark.req("UI-3", "CA-r")
def test_a_revision_of_another_capa_is_never_copied(db):
    """Two CAPAs, each with containment returned once (revision 1 returned, revision 2 open) and its own mark.

    Both candidates have the same number, so a rule that looked across records would show one CAPA's
    content on the other's form, whichever of the two it picks.
    """
    clock = Clock()
    capas = []
    for mark in (" [capa one]", " [capa two]"):
        event = receive(db, clock, "U01", dict(details(), description=f"Free flow, {mark.strip()} (no story)."))
        capa_id = fire_signed(db, clock, event.id, "triage_open_capa", "U01", ["U01"], triage_params()).capa_id
        save_draft(db, clock, capa_id, "U02", marked(Section.PROBLEM_RISK, mark), "draft")
        fire_signed(db, clock, capa_id, "approve_problem_risk", "U01", ["U02", "U01"], {})
        save_draft(db, clock, capa_id, "U02", marked(Section.CONTAINMENT, mark), "draft")
        fire_signed(db, clock, capa_id, "return_section", "U01", ["U01"], {"comment": "Rework."}, comment="Rework.")
        capas.append((capa_id, mark))
    assert capas[0][0] != capas[1][0]
    for capa_id, mark in capas:
        assert [item.status.value for item in revisions(db, capa_id, Section.CONTAINMENT)] == ["returned", "open"]
        assert started_from(db, capa_id, Section.CONTAINMENT) == marked(Section.CONTAINMENT, mark)
