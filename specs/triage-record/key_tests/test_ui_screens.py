"""Key tests: the screen fixes from the PO acceptance of 3b-1, in the running app (ui-screen-fixes spec, Change step 3).

Every test blocks network connections, as in test_ui_app.py.
"""

from __future__ import annotations

import json
import socket
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import streamlit
from streamlit.testing.v1 import AppTest

from capa.model import CapaState, RiskClass, Section
from ui.forms import FIELDS
from ui.labels import CODE_WORDS, STATE_NAMES, TRANSITION_NAMES, field_label
from ui.workflow import fire_signed, load, receive, save_draft

REPO = Path(__file__).resolve().parents[2]
APP = REPO / "ui" / "app.py"
STORIES = REPO / "demo" / "stories"
COSIGN_NOTE = ("Co-signature simulated in the demo: here the co-signer is picked from a list; "
               "in real use each person signs from their own screen.")
BUTTON_LABELS = {
    "approve_problem_risk": "Approve section", "approve_containment": "Approve section",
    "approve_investigation": "Approve section", "approve_action_plan": "Approve section",
    "approve_implementation": "Approve section", "approve_effectiveness_pass": "Approve section",
    "approve_effectiveness_fail": "Record as not effective", "return_section": "Return with comment",
    "return_from_closure": "Return with comment", "approve_closure": "Approve closure",
    "start_effectiveness_review": "Start effectiveness review",
    "submit_for_closure_approval": "Submit for closure approval", "correction_verified": "Sign: correction verified",
    "triage_no_action": "Sign triage decision", "triage_correction_only": "Sign triage decision",
    "triage_duplicate": "Sign triage decision", "triage_open_capa": "Sign triage decision",
}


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


def show(at: AppTest, user: str, page: str, record: str | None = None) -> AppTest:
    at.selectbox(key="user").set_value(user).run()
    at.selectbox(key="page").set_value(page).run()
    if record is not None:
        at.selectbox(key="record").set_value(record).run()
    assert not at.exception, (user, page, record)
    return at


def texts(at: AppTest) -> list[str]:
    found = []
    for kind in ("text", "code", "caption", "markdown", "error", "info", "warning", "success"):
        found.extend(str(element.value) for element in at.get(kind))
    return found


def buttons(at: AppTest) -> dict[str, str]:
    return {element.key: element.proto.label for element in at.get("button")}


def submit_buttons(at: AppTest) -> dict[str, str]:
    return {key: label for key, label in buttons(at).items() if key and key.startswith("submit-")}


def labelled(at: AppTest, kind: str, label: str):
    found = [element for element in at.get(kind) if element.proto.label == label]
    assert len(found) == 1, (kind, label)
    return found[0]


def choose(at: AppTest, record_id: str, state: str, transition: str | None) -> AppTest:
    at.selectbox(key=f"action-{record_id}-{state}").set_value(transition).run()
    assert not at.exception
    return at


SECTION_STEPS = (
    (Section.PROBLEM_RISK, "approve_problem_risk", {}),
    (Section.CONTAINMENT, "approve_containment", {"containment_needed": True}),
    (Section.INVESTIGATION, "approve_investigation", {"cause_basis": "root_cause"}),
    (Section.ACTION_PLAN, "approve_action_plan", {}),
    (Section.IMPLEMENTATION, "approve_implementation", {}),
)


def walk_s1(db, clock, until: CapaState) -> tuple[str, str]:
    """S1 opened at high risk with U02 as owner, walked by ui.workflow until the CAPA is in `until`."""
    s1 = story("S1")
    event = receive(db, clock, "U01", s1["event_details"])
    capa_id = fire_signed(db, clock, event.id, "triage_open_capa", "U01", ["U01"],
                          {"risk_class": RiskClass.HIGH, "rationale": "Free flow.", "owner_id": "U02"}).capa_id
    for section, transition, params in SECTION_STEPS:
        if until == section.state:
            return event.id, capa_id
        save_draft(db, clock, capa_id, "U02", s1["drafts"][section.value], "draft")
        fire_signed(db, clock, capa_id, transition, "U01", ["U02", "U01"], params)
    if until == CapaState.EFFECTIVENESS_PENDING:
        return event.id, capa_id
    fire_signed(db, clock, capa_id, "start_effectiveness_review", "U01", [], {"trigger": "window_elapsed"})
    if until == CapaState.EFFECTIVENESS_REVIEW:
        return event.id, capa_id
    save_draft(db, clock, capa_id, "U02", s1["drafts"]["effectiveness"], "draft")
    fire_signed(db, clock, capa_id, "approve_effectiveness_pass", "U01", ["U02", "U01"], {})
    if until == CapaState.CLOSURE_REVIEW:
        return event.id, capa_id
    fire_signed(db, clock, capa_id, "submit_for_closure_approval", "U01", [], {})
    if until == CapaState.CLOSURE_APPROVAL:
        return event.id, capa_id
    fire_signed(db, clock, capa_id, "approve_closure", "U01", ["U01", "U03"], {})
    assert until == CapaState.CLOSED
    return event.id, capa_id


# (B) every form field named
@pytest.mark.req("ISO-4.2.5")
@pytest.mark.parametrize("section", list(Section))
def test_every_field_of_the_section_form_is_named(db, section):
    _, capa_id = walk_s1(db, Counter(), section.state)
    at = show(app(), "U02", "Record", capa_id)
    shown = texts(at)
    for name, kind in FIELDS[section.value].items():
        names = [f"{name}.{child}" for child in kind[1]] if isinstance(kind, tuple) and kind[0] == "object" else [name]
        for item in names:
            assert field_label(item) in shown, (section, item)
    for kind in ("text_area", "text_input", "selectbox"):
        for element in at.get(kind):
            if element.proto.label == "Value":
                assert element.proto.label_visibility.value == element.proto.label_visibility.COLLAPSED, element.key


# (C) one decision at a time, each with its own named button
@pytest.mark.req("CA-r", "FDA-11")
def test_no_submit_button_until_one_decision_is_chosen(db):
    _, capa_id = walk_s1(db, Counter(), CapaState.PROBLEM_RISK)
    at = show(app(), "U01", "Record", capa_id)
    chooser = at.selectbox(key=f"action-{capa_id}-PROBLEM_RISK")
    assert chooser.options == ["— choose one —", TRANSITION_NAMES["approve_problem_risk"], TRANSITION_NAMES["return_section"]]
    assert chooser.value is None
    assert submit_buttons(at) == {}
    choose(at, capa_id, "PROBLEM_RISK", "return_section")
    assert submit_buttons(at) == {f"submit-{capa_id}-return_section": "Return with comment"}
    choose(at, capa_id, "PROBLEM_RISK", "approve_problem_risk")
    assert submit_buttons(at) == {f"submit-{capa_id}-approve_problem_risk": "Approve section"}
    assert "Approve section" not in [label for key, label in buttons(at).items() if key and not key.startswith("submit-")]


@pytest.mark.req("CA-r", "FDA-11")
def test_return_with_comment_returns_and_never_approves(db):
    clock = Counter()
    _, capa_id = walk_s1(db, clock, CapaState.PROBLEM_RISK)
    save_draft(db, clock, capa_id, "U02", story("S1")["drafts"]["problem_risk"], "draft")
    at = show(app(), "U01", "Record", capa_id)
    choose(at, capa_id, "PROBLEM_RISK", "return_section")
    before = db.read_bytes()
    at.button(key=f"submit-{capa_id}-return_section").click().run()  # blank comment
    assert not at.exception
    assert db.read_bytes() == before
    assert "Fill in first: Comment" in texts(at)
    at.text_input(key=f"param-{capa_id}-return_section-comment").set_value("Add the occurrence basis.").run()
    at.button(key=f"submit-{capa_id}-return_section").click().run()
    assert not at.exception
    machine = load(db, Counter())
    capa = machine.capas[capa_id]
    assert capa.state == CapaState.PROBLEM_RISK
    assert [entry.action for entry in machine.trail.entries][-1] == "return_section"
    assert "approve_problem_risk" not in [entry.action for entry in machine.trail.entries]
    assert max(r.number for r in capa.revisions if r.section == Section.PROBLEM_RISK) == 2


@pytest.mark.req("CA-r", "FDA-11")
def test_approve_section_approves_and_moves_on(db):
    clock = Counter()
    _, capa_id = walk_s1(db, clock, CapaState.PROBLEM_RISK)
    save_draft(db, clock, capa_id, "U02", story("S1")["drafts"]["problem_risk"], "draft")
    at = show(app(), "U01", "Record", capa_id)
    choose(at, capa_id, "PROBLEM_RISK", "approve_problem_risk")
    at.button(key=f"submit-{capa_id}-approve_problem_risk").click().run()
    assert not at.exception
    machine = load(db, Counter())
    assert machine.capas[capa_id].state == CapaState.CONTAINMENT
    assert [entry.action for entry in machine.trail.entries][-1] == "approve_problem_risk"
    assert "Signed and recorded." in texts(at)
    assert f"{capa_id}: {TRANSITION_NAMES['approve_problem_risk']}. Now: {STATE_NAMES['CONTAINMENT']}" in texts(at)


@pytest.mark.req("CA-r", "FDA-11")
@pytest.mark.parametrize("until,user,expected", [
    (CapaState.CONTAINMENT, "U01", {"approve_containment", "return_section"}),
    (CapaState.EFFECTIVENESS_PENDING, "U01", {"start_effectiveness_review"}),
    (CapaState.EFFECTIVENESS_REVIEW, "U01", {"approve_effectiveness_pass", "approve_effectiveness_fail", "return_section"}),
    (CapaState.CLOSURE_REVIEW, "U01", {"submit_for_closure_approval"}),
    (CapaState.CLOSURE_APPROVAL, "U01", {"approve_closure", "return_from_closure"}),
])
def test_each_chosen_action_shows_only_its_own_named_button(db, until, user, expected):
    _, capa_id = walk_s1(db, Counter(), until)
    at = show(app(), user, "Record", capa_id)
    options = at.selectbox(key=f"action-{capa_id}-{until.value}").options
    assert set(options[1:]) == {TRANSITION_NAMES[name] for name in expected}
    for transition in sorted(expected):
        choose(at, capa_id, until.value, transition)
        assert submit_buttons(at) == {f"submit-{capa_id}-{transition}": BUTTON_LABELS[transition]}, transition


@pytest.mark.req("CA-r")
def test_triage_and_correction_buttons_are_named(db):
    clock = Counter()
    event = receive(db, clock, "U01", story("S2")["event_details"])
    at = show(app(), "U01", "Record", event.id)
    for transition in ("triage_no_action", "triage_correction_only", "triage_duplicate", "triage_open_capa"):
        choose(at, event.id, "TRIAGE_REVIEW", transition)
        assert submit_buttons(at) == {f"submit-{event.id}-{transition}": "Sign triage decision"}
    fire_signed(db, clock, event.id, "triage_correction_only", "U01", ["U01"], {"risk_class": RiskClass.LOW, "rationale": "Display only."})
    at = show(app(), "U01", "Record", event.id)
    choose(at, event.id, "CORRECTION_OPEN", "correction_verified")
    assert submit_buttons(at) == {f"submit-{event.id}-correction_verified": "Sign: correction verified"}


# (E) a visible confirmation after the page reloads
@pytest.mark.req("CA-r")
def test_saving_a_draft_says_so_after_the_reload_and_only_once(db):
    _, capa_id = walk_s1(db, Counter(), CapaState.PROBLEM_RISK)
    at = show(app(), "U02", "Record", capa_id)
    at.button(key=next(key for key in buttons(at) if key.startswith("draft-"))).click().run()
    at.text_input(key=next(e.key for e in at.get("text_input") if e.proto.label == "Reason")).set_value("First draft.").run()
    at.button(key=next(key for key in buttons(at) if key.startswith("save-"))).click().run()
    assert not at.exception
    assert len(load(db, Counter()).capas[capa_id].revisions) == 6
    assert "Draft saved." in texts(at)
    assert f"{capa_id}: Problem and risk, revision 1" in texts(at)
    at.selectbox(key="user").set_value("U01").run()
    assert "Draft saved." not in texts(at)


@pytest.mark.req("CA-r")
def test_a_draft_without_a_reason_is_refused_in_words_and_saves_nothing(db):
    _, capa_id = walk_s1(db, Counter(), CapaState.PROBLEM_RISK)
    before = db.read_bytes()
    at = show(app(), "U02", "Record", capa_id)
    at.button(key=next(key for key in buttons(at) if key.startswith("save-"))).click().run()
    assert not at.exception
    assert db.read_bytes() == before
    assert "Refused" in texts(at) and "Fill in first: Reason" in texts(at)
    assert "Draft saved." not in texts(at)


@pytest.mark.req("CA-r")
def test_a_refusal_from_the_state_machine_is_shown_in_words(db):
    at = show(app(), "U02", "New event")
    at.button(key="start-S1").click().run()
    assert not at.exception
    assert CODE_WORDS["wrong_role"] in texts(at)
    at = show(app(), "U01", "New event")
    tomorrow = (datetime.now(timezone.utc).date() + timedelta(days=2)).isoformat()
    labelled(at, "text_input", "Received on").set_value(tomorrow)
    labelled(at, "text_input", "Product").set_value("Pump")
    labelled(at, "text_area", "Description").set_value("Alarm.")
    labelled(at, "button", "Receive event").click().run()
    assert not at.exception
    assert CODE_WORDS["future_date"] in texts(at)
    assert not db.exists() or load(db, Counter()).events == {}


# "Where am I": header and section navigator
@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_the_header_names_the_record_the_step_and_who_acts(db):
    clock = Counter()
    event_id, capa_id = walk_s1(db, clock, CapaState.CONTAINMENT)
    at = show(app(), "U01", "Record", capa_id)
    shown = texts(at)
    assert f"{capa_id} — CAPA, high risk" in shown
    assert "Section 2 of 6: Containment" in shown
    assert f"You may: {TRANSITION_NAMES['approve_containment']}; {TRANSITION_NAMES['return_section']}" in shown
    show(at, "U02", "Record", capa_id)
    assert "You may: Write and save this section" in texts(at)
    show(at, "U05", "Record", capa_id)
    waiting = [text for text in texts(at) if text.startswith("Nothing for you to do here. Waiting for: ")]
    assert len(waiting) == 1 and "U01" in waiting[0] and "U02" in waiting[0] and "Write and save this section" in waiting[0]
    show(at, "U05", "Record", event_id)
    assert f"{event_id} — quality event" in texts(at)
    assert STATE_NAMES["CAPA_OPENED"] in texts(at)
    assert "Nothing left to do on this record." in texts(at)


@pytest.mark.req("CA-r")
def test_the_section_navigator_shows_past_sections_read_only(db):
    _, capa_id = walk_s1(db, Counter(), CapaState.INVESTIGATION)
    at = show(app(), "U02", "Record", capa_id)
    assert at.sidebar.selectbox(key=f"view-{capa_id}").options == [
        "Current step", "1 of 6 Problem and risk (approved)", "2 of 6 Containment (approved)",
        "3 of 6 Investigation (now)", "4 of 6 Action plan (not reached)", "5 of 6 Implementation (not reached)",
        "6 of 6 Effectiveness (not reached)"]
    before = db.read_bytes()
    at.sidebar.selectbox(key=f"view-{capa_id}").set_value(Section.PROBLEM_RISK).run()
    assert not at.exception
    assert "Viewing a section (read only)" in [element.value for element in at.get("subheader")]
    assert submit_buttons(at) == {}
    assert not [key for key in buttons(at) if key.startswith(("save-", "draft-"))]
    assert at.get("data_editor") == [] or len(at.get("data_editor")) == 0
    statement = story("S1")["drafts"]["problem_risk"]["statement"]
    assert any(statement in str(frame.value.to_dict()) for frame in at.dataframe)
    assert db.read_bytes() == before
    at.sidebar.selectbox(key=f"view-{capa_id}").set_value(None).run()
    assert not at.exception
    assert [key for key in buttons(at) if key.startswith("save-")]


# Signatures and pending checks grouped; co-signature note
@pytest.mark.req("FDA-11")
def test_signatures_needed_are_grouped_with_the_cosignature_note_only_where_picked(db):
    _, capa_id = walk_s1(db, Counter(), CapaState.CLOSURE_APPROVAL)
    at = show(app(), "U01", "Record", capa_id)
    choose(at, capa_id, "CLOSURE_APPROVAL", "approve_closure")
    shown = texts(at)
    assert "**Signatures needed**" in shown
    assert COSIGN_NOTE in shown
    assert [element.label for element in at.get("expander")].count("Checks not yet automated: check them by hand") == 1
    assert "4 check(s) pending" in shown
    choose(at, capa_id, "CLOSURE_APPROVAL", "return_from_closure")
    assert COSIGN_NOTE not in texts(at)


@pytest.mark.req("FDA-11")
def test_no_cosignature_note_on_a_two_signature_section_approval(db):
    _, capa_id = walk_s1(db, Counter(), CapaState.ACTION_PLANNING)
    at = show(app(), "U01", "Record", capa_id)
    choose(at, capa_id, "ACTION_PLANNING", "approve_action_plan")
    assert "**Signatures needed**" in texts(at)
    assert COSIGN_NOTE not in texts(at)
    assert "3 check(s) pending" in texts(at)


# Recorded agent answers as a readable report
@pytest.mark.req("CA-a", "REV-1")
def test_the_review_answer_reads_as_a_report(db):
    _, capa_id = walk_s1(db, Counter(), CapaState.CLOSURE_REVIEW)
    output = story("S1")["answers"]["review"]["output"]
    at = show(app(), "U01", "Record", capa_id)
    assert f"Summary: {output['summary']}" in texts(at)
    assert f"Readiness: {output['readiness']}" in texts(at)
    frames = [frame.value for frame in at.dataframe if "Code" in frame.value.columns]
    assert len(frames) == 1 and list(frames[0]["Code"]) == [gap["code"] for gap in output["gaps"]]
    assert "Full answer (JSON)" in [element.label for element in at.get("expander")]


# CAPA id in the download file names
@pytest.mark.req("ISO-4.2.5")
def test_the_downloads_carry_the_capa_id(db, monkeypatch):
    names = []
    original = streamlit.download_button

    def record(*args, **kwargs):
        names.append(kwargs.get("file_name"))
        return original(*args, **kwargs)

    monkeypatch.setattr(streamlit, "download_button", record)
    _, capa_id = walk_s1(db, Counter(), CapaState.CONTAINMENT)
    show(app(), "U05", "Record", capa_id)
    assert names[-2:] == [f"{capa_id}.json", f"{capa_id}.html"]


# A warning before a story is started a second time
@pytest.mark.req("CA-r")
def test_a_second_start_of_a_story_needs_a_tick_first(db):
    at = show(app(), "U01", "New event")
    at.button(key="start-S1").click().run()
    assert "Event received." in texts(at) and "QE-0001" in texts(at)
    assert "This story has already been started." in texts(at)
    assert "Started as: QE-0001" in texts(at)
    before = db.read_bytes()
    at.button(key="start-S1").click().run()
    assert not at.exception
    assert db.read_bytes() == before
    at.button(key="start-S2").click().run()
    assert list(load(db, Counter()).events) == ["QE-0001", "QE-0002"]
    at.checkbox(key="again-S1").check().run()
    at.button(key="start-S1").click().run()
    assert list(load(db, Counter()).events) == ["QE-0001", "QE-0002", "QE-0003"]
    assert "Started as: QE-0001, QE-0003" in texts(at)


# The record list says event or CAPA and its state; "Dashboard"
@pytest.mark.req("ISO-4.2.5")
def test_the_dashboard_and_record_list_say_kind_and_state(db):
    at = app()
    assert at.selectbox(key="page").options == ["Dashboard", "New event", "Record"]
    assert list(at.dataframe[0].value.columns) == ["Kind", "Id", "State", "Risk class"]
    clock = Counter()
    event_id, capa_id = walk_s1(db, clock, CapaState.CONTAINMENT)
    plain = receive(db, clock, "U01", story("S2")["event_details"]).id
    at = show(app(), "U01", "Records")  # the page's value; it is shown as "Dashboard"
    frame = at.dataframe[0].value
    assert frame.to_dict("records") == [
        {"Kind": "Event", "Id": event_id, "State": "CAPA_OPENED", "Risk class": "high"},
        {"Kind": "Event", "Id": plain, "State": "TRIAGE_REVIEW", "Risk class": "—"},
        {"Kind": "CAPA", "Id": capa_id, "State": "CONTAINMENT", "Risk class": "high"},
    ]
    show(at, "U01", "Record", capa_id)
    assert at.selectbox(key="record").options == [
        f"{event_id} — event — CAPA_OPENED", f"{plain} — event — TRIAGE_REVIEW", f"{capa_id} — CAPA — CONTAINMENT"]


# PO reinforcement (side chat, 2026-12-05): each named button fires exactly its own transition.
CAPA_CLICKS = [
    # (walk until, transition, parameter values, picked signers, state after)
    (CapaState.CONTAINMENT, "approve_containment", {"containment_needed": True}, {}, CapaState.INVESTIGATION),
    (CapaState.CONTAINMENT, "return_section", {"comment": "Name the held lots."}, {}, CapaState.CONTAINMENT),
    (CapaState.PROBLEM_RISK, "approve_problem_risk", {}, {}, CapaState.CONTAINMENT),
    (CapaState.PROBLEM_RISK, "return_section", {"comment": "Add the occurrence basis."}, {}, CapaState.PROBLEM_RISK),
    (CapaState.INVESTIGATION, "approve_investigation", {"cause_basis": "root_cause"}, {}, CapaState.ACTION_PLANNING),
    (CapaState.INVESTIGATION, "return_section", {"comment": "Verify H2."}, {}, CapaState.INVESTIGATION),
    (CapaState.ACTION_PLANNING, "approve_action_plan", {}, {}, CapaState.IMPLEMENTATION),
    (CapaState.ACTION_PLANNING, "return_section", {"comment": "Trace A3 to a cause."}, {}, CapaState.ACTION_PLANNING),
    (CapaState.IMPLEMENTATION, "approve_implementation", {}, {}, CapaState.EFFECTIVENESS_PENDING),
    (CapaState.IMPLEMENTATION, "return_section", {"comment": "Attach the CHG record."}, {}, CapaState.IMPLEMENTATION),
    (CapaState.EFFECTIVENESS_PENDING, "start_effectiveness_review", {"trigger": "window_elapsed"}, {}, CapaState.EFFECTIVENESS_REVIEW),
    (CapaState.EFFECTIVENESS_REVIEW, "approve_effectiveness_pass", {}, {}, CapaState.CLOSURE_REVIEW),
    (CapaState.EFFECTIVENESS_REVIEW, "approve_effectiveness_fail", {"result": "fail", "reason": "Alarms went on."}, {}, CapaState.INVESTIGATION),
    (CapaState.EFFECTIVENESS_REVIEW, "return_section", {"comment": "Add the data source."}, {}, CapaState.EFFECTIVENESS_REVIEW),
    (CapaState.CLOSURE_REVIEW, "submit_for_closure_approval", {}, {}, CapaState.CLOSURE_APPROVAL),
    (CapaState.CLOSURE_APPROVAL, "approve_closure", {}, {1: "U03"}, CapaState.CLOSED),
    (CapaState.CLOSURE_APPROVAL, "return_from_closure", {"target_section": Section.CONTAINMENT, "comment": "Field notice missing."}, {}, CapaState.CONTAINMENT),
]


def fill_and_click(at: AppTest, record_id: str, state: str, transition: str, values: dict, signers: dict) -> None:
    choose(at, record_id, state, transition)
    for name, value in values.items():
        key = f"param-{record_id}-{transition}-{name}"
        widget = at.text_input(key=key) if isinstance(value, str) and name in {"rationale", "reason", "comment"} else at.selectbox(key=key)
        widget.set_value(value).run()
    for number, signer in signers.items():
        at.selectbox(key=f"signer-{record_id}-{transition}-{number}").set_value(signer).run()
    assert not at.exception
    assert submit_buttons(at) == {f"submit-{record_id}-{transition}": BUTTON_LABELS[transition]}
    at.button(key=f"submit-{record_id}-{transition}").click().run()
    assert not at.exception


@pytest.mark.req("CA-r", "FDA-11")
@pytest.mark.parametrize("until,transition,values,signers,after", CAPA_CLICKS, ids=[f"{c[0].value}-{c[1]}" for c in CAPA_CLICKS])
def test_each_named_capa_button_fires_exactly_its_own_transition(db, until, transition, values, signers, after):
    clock = Counter()
    _, capa_id = walk_s1(db, clock, until)
    section = next((item for item in Section if item.state == until), None)
    if section is not None:
        save_draft(db, clock, capa_id, "U02", story("S1")["drafts"][section.value], "draft")
    before = load(db, Counter()).capas[capa_id]
    entries = len(load(db, Counter()).trail.entries)
    at = show(app(), "U01", "Record", capa_id)
    fill_and_click(at, capa_id, until.value, transition, values, signers)
    machine = load(db, Counter())
    assert [entry.action for entry in machine.trail.entries[entries:]] == [transition]
    assert machine.capas[capa_id].state == after
    assert "Signed and recorded." in texts(at)
    if transition == "return_section":
        # a return opens a new revision of the same section and signs nothing of it
        current = max((r for r in machine.capas[capa_id].revisions if r.section == section), key=lambda r: r.number)
        assert current.number == max(r.number for r in before.revisions if r.section == section) + 1
        assert current.status.value == "open"
    elif section is not None:
        signed = max((r for r in machine.capas[capa_id].revisions if r.section == section), key=lambda r: r.number)
        assert signed.status.value == "signed"


EVENT_CLICKS = [
    # triage-record spec: the QAM gives the scores (S2 is a complaint: exposure fixed at released) and
    # the form derives the class (no action: low 2x1; correction only: low 3x1; duplicate: low 1x1;
    # CAPA: medium 3x2)
    ("triage_no_action", {"potential_severity": "2", "occurrence": "1", "rationale": "Not a nonconformity."}, "EVENT_CLOSED"),
    ("triage_correction_only", {"potential_severity": "3", "occurrence": "1", "rationale": "Display only."}, "CORRECTION_OPEN"),
    ("triage_duplicate", {"potential_severity": "1", "occurrence": "1", "rationale": "Already tracked.", "duplicate_of": "CAPA-0001"}, "LINKED_TO_CAPA"),
    ("triage_open_capa", {"potential_severity": "3", "occurrence": "2", "rationale": "Open it.", "owner_id": "U04"}, "CAPA_OPENED"),
]


@pytest.mark.req("CA-r", "FDA-11")
@pytest.mark.parametrize("transition,values,after", EVENT_CLICKS, ids=[c[0] for c in EVENT_CLICKS])
def test_each_triage_button_fires_exactly_the_chosen_decision(db, transition, values, after):
    clock = Counter()
    walk_s1(db, clock, CapaState.PROBLEM_RISK)  # CAPA-0001 exists, for the duplicate
    event = receive(db, clock, "U01", story("S2")["event_details"])
    entries = len(load(db, Counter()).trail.entries)
    at = show(app(), "U01", "Record", event.id)
    fill_and_click(at, event.id, "TRIAGE_REVIEW", transition, values, {})
    machine = load(db, Counter())
    opened = ["capa_created"] if transition == "triage_open_capa" else []
    assert [entry.action for entry in machine.trail.entries[entries:]] == [transition] + opened
    assert machine.events[event.id].state.value == after


@pytest.mark.req("CA-r", "FDA-11")
def test_the_correction_button_fires_correction_verified(db):
    clock = Counter()
    event = receive(db, clock, "U01", story("S2")["event_details"])
    fire_signed(db, clock, event.id, "triage_correction_only", "U01", ["U01"], {"risk_class": RiskClass.LOW, "rationale": "Display only."})
    entries = len(load(db, Counter()).trail.entries)
    at = show(app(), "U01", "Record", event.id)
    fill_and_click(at, event.id, "CORRECTION_OPEN", "correction_verified", {"rationale": "Display replaced."}, {})
    machine = load(db, Counter())
    assert [entry.action for entry in machine.trail.entries[entries:]] == ["correction_verified"]
    assert machine.events[event.id].state.value == "EVENT_CLOSED"


# C4: every value of a chosen action checked before the call, each named in words
MISSING = [
    # (walk until or event, transition, the filled values, the value left empty)
    # triage-record spec: the risk class is derived from the scores, so the scores are the values to give
    ("event", "triage_open_capa", {"potential_severity": "1", "occurrence": "1", "rationale": "Open.", "owner_id": "U02"}, "potential_severity"),
    ("event", "triage_open_capa", {"potential_severity": "1", "occurrence": "1", "rationale": "Open.", "owner_id": "U02"}, "occurrence"),
    ("event", "triage_open_capa", {"potential_severity": "1", "occurrence": "1", "rationale": "Open.", "owner_id": "U02"}, "rationale"),
    ("event", "triage_open_capa", {"potential_severity": "1", "occurrence": "1", "rationale": "Open.", "owner_id": "U02"}, "owner_id"),
    ("event", "triage_duplicate", {"potential_severity": "1", "occurrence": "1", "rationale": "Dup.", "duplicate_of": "CAPA-0001"}, "duplicate_of"),
    ("event", "triage_no_action", {"potential_severity": "1", "occurrence": "1", "rationale": "None."}, "rationale"),
    (CapaState.CONTAINMENT, "approve_containment", {"containment_needed": True}, "containment_needed"),
    (CapaState.INVESTIGATION, "approve_investigation", {"cause_basis": "root_cause"}, "cause_basis"),
    (CapaState.EFFECTIVENESS_PENDING, "start_effectiveness_review", {"trigger": "window_elapsed"}, "trigger"),
    (CapaState.EFFECTIVENESS_REVIEW, "approve_effectiveness_fail", {"result": "fail", "reason": "Alarms."}, "result"),
    (CapaState.EFFECTIVENESS_REVIEW, "approve_effectiveness_fail", {"result": "fail", "reason": "Alarms."}, "reason"),
    (CapaState.INVESTIGATION, "return_section", {"comment": "Verify H2."}, "comment"),
    (CapaState.CLOSURE_APPROVAL, "return_from_closure", {"target_section": Section.CONTAINMENT, "comment": "Notice."}, "target_section"),
    (CapaState.CLOSURE_APPROVAL, "return_from_closure", {"target_section": Section.CONTAINMENT, "comment": "Notice."}, "comment"),
]
PARAM_WORDS = {"potential_severity": "Potential severity (1-5)", "occurrence": "Occurrence O (1-5)", "risk_class": "Risk class", "rationale": "Rationale", "owner_id": "Owner", "duplicate_of": "Duplicate of",
               "containment_needed": "Containment needed", "cause_basis": "Cause basis", "trigger": "Trigger",
               "result": "Result", "reason": "Reason", "comment": "Comment", "target_section": "Target section"}


@pytest.mark.req("CA-r")
@pytest.mark.parametrize("until,transition,values,empty", MISSING, ids=[f"{c[1]}-{c[3]}" for c in MISSING])
def test_each_missing_value_is_refused_in_words_before_any_call(db, until, transition, values, empty):
    clock = Counter()
    _, capa_id = walk_s1(db, clock, CapaState.PROBLEM_RISK if until == "event" else until)
    if until == "event":
        record_id, state = receive(db, clock, "U01", story("S2")["event_details"]).id, "TRIAGE_REVIEW"
    else:
        record_id, state = capa_id, until.value
    before = db.read_bytes()
    at = show(app(), "U01", "Record", record_id)
    choose(at, record_id, state, transition)
    for name, value in values.items():
        if name == empty:
            continue
        key = f"param-{record_id}-{transition}-{name}"
        widget = at.text_input(key=key) if name in {"rationale", "reason", "comment"} else at.selectbox(key=key)
        widget.set_value(value).run()
    signer_keys = [element.key for element in at.get("selectbox") if element.key and element.key.startswith(f"signer-{record_id}-")]
    for key in signer_keys:
        at.selectbox(key=key).set_value("U03").run()
    at.button(key=f"submit-{record_id}-{transition}").click().run()
    assert not at.exception
    assert db.read_bytes() == before
    assert f"Fill in first: {PARAM_WORDS[empty]}" in texts(at)
    assert "Refused" in texts(at)


@pytest.mark.req("FDA-11")
@pytest.mark.parametrize("until,transition", [(CapaState.CLOSURE_APPROVAL, "approve_closure"), (CapaState.ACTION_PLANNING, "approve_action_plan"),
                                              (CapaState.INVESTIGATION, "return_section")])
def test_each_signature_line_and_pending_check_comes_from_the_state_machine(db, until, transition):
    from capa.demo_users import DEMO_USERS
    from capa.state_machine import TRANSITIONS
    from ui.workflow import signature_slots

    _, capa_id = walk_s1(db, Counter(), until)
    at = show(app(), "U01", "Record", capa_id)
    choose(at, capa_id, until.value, transition)
    params = {"comment": ""} if transition == "return_section" else {}
    slots = signature_slots(db, Counter(), capa_id, transition, "U01", params)
    shown = texts(at)
    for number, slot in enumerate(slots, start=1):
        if slot.signer_id is None:
            line = f"{number}. {slot.role.value} ({slot.meaning.value}): pick the signer"
        else:
            user = DEMO_USERS[slot.signer_id]
            line = f"{number}. {slot.role.value} ({slot.meaning.value}): {user.id} — {user.name} ({', '.join(sorted(r.value for r in user.roles))})"
        assert line in shown, line
    assert ("**Signatures needed**" in shown) == bool(slots)
    machine = load(db, Counter())
    guards = next(spec.guards for spec in TRANSITIONS if spec.name == transition)
    stubs = [g for g in guards if (machine.guards[g].__doc__ or "").startswith("Placeholder")]
    for guard in stubs:
        assert guard in shown, guard
    assert (f"{len(stubs)} check(s) pending" in shown) == bool(stubs)
