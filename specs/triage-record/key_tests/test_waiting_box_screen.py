"""Key tests: the "Waiting for you" box on the Dashboard, in the running app (waiting-box spec,
Change step 2; UI-1, DATA-13).

Every test blocks network connections, as in test_ui_app.py.
"""

from __future__ import annotations

import json
import socket
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import ui.workflow
from capa.demo_users import DEMO_USERS
from capa.model import RiskClass
from ui.workflow import fire_signed, load, receive, save_draft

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


def dashboard(user: str) -> AppTest:
    at = AppTest.from_file(str(APP), default_timeout=60)
    at.run()
    assert not at.exception
    at.selectbox(key="user").set_value(user).run()
    at.selectbox(key="page").set_value("Records").run()  # the page's value; it is shown as "Dashboard"
    assert not at.exception, user
    return at


def box_lines(at: AppTest) -> list[str]:
    """The plain-text lines of the main area: on the Dashboard, only the box writes any."""
    return [element.value for element in at.main.text]


# triage-record spec (P5): a triage signed from 2026-12-06 on carries the QAM's scores; S1's are its
# prepared draft's own (potential 4, released, O 3: class high), so the walk passes problem and risk.
S1_SCORES = {"potential_severity": "4", "exposure": "released", "occurrence": "3", "direct_process": False, "repeat_finding": False}
LOW_SCORES = {"potential_severity": "1", "exposure": "released", "occurrence": "1", "direct_process": False, "repeat_finding": False}


def busy_store(db: Path, clock) -> None:
    """QE-0001 -> CAPA-0001 (owner U02, nothing written), QE-0002 at triage,
    QE-0003 -> CAPA-0002 (owner U01, the QAM, who saved problem and risk: the HoQ approves)."""
    s1 = story("S1")
    first = receive(db, clock, "U01", s1["event_details"])
    fire_signed(db, clock, first.id, "triage_open_capa", "U01", ["U01"],
                {"risk_class": RiskClass.HIGH, "rationale": "Free flow.", "owner_id": "U02", **S1_SCORES})
    receive(db, clock, "U01", story("S2")["event_details"])
    third = receive(db, clock, "U01", s1["event_details"])
    capa_two = fire_signed(db, clock, third.id, "triage_open_capa", "U01", ["U01"],
                           {"risk_class": RiskClass.LOW, "rationale": "Owned by the QAM.", "owner_id": "U01", **LOW_SCORES}).capa_id
    save_draft(db, clock, capa_two, "U01", s1["drafts"]["problem_risk"], "draft")
    assert set(load(db, clock).capas) == {"CAPA-0001", "CAPA-0002"}


@pytest.mark.req("UI-1", "DATA-13")
def test_each_user_sees_their_own_lines_in_plain_text(db):
    busy_store(db, Counter())
    expected = {
        "U01": [
            "QE-0002 — event — Triage review — you may: No action: close the event; Correction only, no CAPA; "
            "Duplicate of an existing CAPA; Open a CAPA",
            "CAPA-0001 — CAPA — Section 1 of 6: Problem and risk — you may: Approve this section; "
            "Return this section to its author, with a comment",
            "CAPA-0002 — CAPA — Section 1 of 6: Problem and risk — you may: Write and save this section",
        ],
        "U02": ["CAPA-0001 — CAPA — Section 1 of 6: Problem and risk — you may: Write and save this section"],
        "U03": ["CAPA-0002 — CAPA — Section 1 of 6: Problem and risk — you may: Approve this section; "
                "Return this section to its author, with a comment"],
        "U04": [NOTHING],
        "U05": [NOTHING],
    }
    for user_id in DEMO_USERS:
        at = dashboard(user_id)
        assert [element.value for element in at.subheader] == ["Dashboard", "Waiting for you", "All records"], user_id
        assert box_lines(at) == expected[user_id], user_id


@pytest.mark.req("UI-1")
def test_an_empty_store_says_nothing_is_waiting_once(db):
    for user_id in DEMO_USERS:
        assert box_lines(dashboard(user_id)) == [NOTHING], user_id


@pytest.mark.req("UI-1")
def test_the_box_shows_exactly_what_waiting_for_gives_for_the_chosen_user(db, monkeypatch):
    busy_store(db, Counter())
    asked = []

    def fake_waiting_for(machine, user_id):
        asked.append(user_id)
        # Real record ids in a new order, with actions the state machine would not give now.
        return (("CAPA-0002", ("approve_closure", "write_section")),
                ("QE-0001", ("correction_verified",)),
                ("CAPA-0001", ("start_effectiveness_review",)))

    monkeypatch.setattr(ui.workflow, "waiting_for", fake_waiting_for)
    at = dashboard("U04")
    asked.clear()
    at.run()
    assert not at.exception
    assert asked == ["U04"]
    assert box_lines(at) == [
        "CAPA-0002 — CAPA — Section 1 of 6: Problem and risk — you may: Approve closure; Write and save this section",
        "QE-0001 — event — CAPA opened — you may: Correction verified: close the event",
        "CAPA-0001 — CAPA — Section 1 of 6: Problem and risk — you may: Start the effectiveness review",
    ]


@pytest.mark.req("UI-1", "ISO-4.2.5")
def test_the_box_comes_before_the_record_list_which_stays_the_same(db):
    busy_store(db, Counter())
    at = dashboard("U02")
    kinds = [(type(child).__name__, getattr(child, "value", None)) for child in at.main.children.values()]
    names = [kind for kind, _ in kinds]
    assert names[:3] == ["Subheader", "Subheader", "Text"]
    assert kinds[1] == ("Subheader", "Waiting for you")
    assert names.index("Dataframe") > names.index("Text")
    assert names.count("Dataframe") == 1
    # No button and no other widget in the main area: the box only shows.
    assert set(names) == {"Subheader", "Text", "Dataframe"}, names
    assert not at.main.button and not at.main.selectbox and not at.main.text_input and not at.main.checkbox
    assert list(at.dataframe[0].value.columns) == ["Kind", "Id", "State", "Risk class"]
    assert at.dataframe[0].value["Id"].tolist() == ["QE-0001", "QE-0002", "QE-0003", "CAPA-0001", "CAPA-0002"]


@pytest.mark.req("UI-1")
def test_showing_the_box_to_every_user_changes_nothing(db):
    clock = Counter()
    busy_store(db, clock)
    before = db.read_bytes()
    entries = len(load(db, clock).trail.entries)
    for user_id in DEMO_USERS:
        dashboard(user_id)
    assert db.read_bytes() == before
    assert len(load(db, clock).trail.entries) == entries
