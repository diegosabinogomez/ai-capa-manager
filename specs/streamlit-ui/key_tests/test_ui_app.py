"""Key tests: the running app acts only on a person's click, shows recorded answers inertly, offers the export
(streamlit-ui spec, Change step 6; Codex critique findings 4, 6, 8).

Every test blocks network connections: the app must work, and render, with none.
"""

from __future__ import annotations

import json
import socket
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from capa.model import RiskClass, Section
from ui.workflow import fire_signed, load, receive, save_draft

REPO = Path(__file__).resolve().parents[2]
APP = REPO / "ui" / "app.py"
STORIES = REPO / "demo" / "stories"
PANEL_LINE = "Recorded answer to this story's prepared input. A proposal: a person decides (SOP-CAPA-001 §13.3)."
USERS = ("U01", "U02", "U03", "U04", "U05")
PAGES = ("Records", "New event", "Record")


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


def json_values(at: AppTest) -> list[object]:
    return [json.loads(element.value) if isinstance(element.value, str) else element.value for element in at.get("json")]


@pytest.mark.req("CA-a", "CA-r")
def test_starting_a_story_takes_one_click_and_adds_only_its_event(db):
    at = app()
    show(at, "U01", "New event")
    assert not db.exists() or load(db, Counter()).events == {}
    at.button(key="start-S1").click().run()
    assert not at.exception
    machine = load(db, Counter())
    assert list(machine.events) == ["QE-0001"]
    assert json.loads(machine.events["QE-0001"].details) == story("S1")["event_details"]
    assert [e.action for e in machine.trail.entries] == ["event_received"]
    assert machine.capas == {}


@pytest.mark.req("CA-r", "FDA-11")
def test_a_refused_click_shows_its_code_and_saves_nothing(db):
    at = app()
    show(at, "U01", "New event")
    at.button(key="start-S2").click().run()
    before = db.read_bytes()
    show(at, "U02", "New event")
    at.button(key="start-S1").click().run()
    assert not at.exception
    assert db.read_bytes() == before
    assert any("wrong_role" in text for text in texts(at))


def walk_s1(db, clock, until: str) -> str:
    s1 = story("S1")
    event = receive(db, clock, "U01", s1["event_details"])
    if until == "event":
        return event.id
    capa_id = fire_signed(db, clock, event.id, "triage_open_capa", "U01", ["U01"],
                          {"risk_class": RiskClass.HIGH, "rationale": "Free flow.", "owner_id": "U02"}).capa_id
    if until == "problem":
        return capa_id
    steps = ((Section.PROBLEM_RISK, "approve_problem_risk", {}), (Section.CONTAINMENT, "approve_containment", {"containment_needed": True}))
    for section, transition, params in steps:
        save_draft(db, clock, capa_id, "U02", s1["drafts"][section.value], "draft")
        fire_signed(db, clock, capa_id, transition, "U01", ["U02", "U01"], params)
    if until == "investigation":
        return capa_id
    rest = ((Section.INVESTIGATION, "approve_investigation", {"cause_basis": "root_cause"}),
            (Section.ACTION_PLAN, "approve_action_plan", {}), (Section.IMPLEMENTATION, "approve_implementation", {}))
    for section, transition, params in rest:
        save_draft(db, clock, capa_id, "U02", s1["drafts"][section.value], "draft")
        fire_signed(db, clock, capa_id, transition, "U01", ["U02", "U01"], params)
    fire_signed(db, clock, capa_id, "start_effectiveness_review", "U01", [], {"trigger": "window_elapsed"})
    save_draft(db, clock, capa_id, "U02", s1["drafts"]["effectiveness"], "draft")
    fire_signed(db, clock, capa_id, "approve_effectiveness_pass", "U01", ["U02", "U01"], {})
    return capa_id


@pytest.mark.req("CA-a", "CA-r")
def test_rendering_every_page_for_every_user_changes_nothing(db):
    clock = Counter()
    capa_id = walk_s1(db, clock, "closure")
    open_capa = walk_s1(db, clock, "problem")  # a second S1 CAPA with an open section form
    s2_event = receive(db, clock, "U01", story("S2")["event_details"]).id
    plain = receive(db, clock, "U01", dict(story("S2")["event_details"], description="A plain event, no story.")).id
    before = db.read_bytes()
    at = app()
    for user in USERS:
        for page in PAGES:
            records = ("QE-0001", s2_event, plain, capa_id, open_capa) if page == "Record" else (None,)
            for record in records:
                show(at, user, page, record)
    assert db.read_bytes() == before
    assert load(db, Counter()).trail.verify().ok


@pytest.mark.req("CA-a", "RCA-1", "REV-1")
@pytest.mark.parametrize("until,agent", [("event", "triage"), ("investigation", "rca"), ("closure", "review")])
def test_the_recorded_answer_panel_shows_where_its_agent_works(db, until, agent):
    clock = Counter()
    record = walk_s1(db, clock, until)
    answer = story("S1")["answers"][agent]
    at = app()
    show(at, "U01", "Record", record)
    shown = texts(at)
    assert PANEL_LINE in shown
    provenance = [t for t in shown if answer["model_id"] in t and answer["recorded_at"] in t]
    assert provenance and agent in provenance[0] and answer["prompt_version"] in provenance[0]
    assert answer["output"] in json_values(at)


@pytest.mark.req("CA-a")
def test_no_panel_outside_its_state_or_outside_a_story(db):
    clock = Counter()
    capa_id = walk_s1(db, clock, "problem")
    plain = receive(db, clock, "U01", dict(story("S2")["event_details"], description="A plain event, no story.")).id
    s2_event = receive(db, clock, "U01", story("S2")["event_details"]).id
    at = app()
    show(at, "U01", "Record", capa_id)
    assert PANEL_LINE not in texts(at)
    show(at, "U01", "Record", plain)
    assert PANEL_LINE not in texts(at)
    show(at, "U01", "Record", s2_event)
    assert PANEL_LINE in texts(at)
    assert story("S2")["answers"]["triage"]["output"] in json_values(at)


@pytest.mark.req("ISO-4.2.5")
def test_the_capa_file_downloads_on_a_capa_only(db):
    clock = Counter()
    capa_id = walk_s1(db, clock, "problem")
    at = app()
    show(at, "U05", "Record", capa_id)
    buttons = {element.key: element.proto.label for element in at.get("download_button")}
    assert buttons == {"download-json": "Download JSON", "download-html": "Download HTML"}
    show(at, "U05", "Record", "QE-0001")
    assert at.get("download_button") == [] or len(at.get("download_button")) == 0
