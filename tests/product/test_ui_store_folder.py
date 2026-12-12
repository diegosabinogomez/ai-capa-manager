"""Key tests: the UI's store works in a checkout without the store's folder (ui-acceptance-fixes spec, P1).

`ui.workflow` creates the store file's missing parent folders when, and only when, it saves; loading
creates nothing; a refused action creates nothing; a parent that is a file is not hidden. The store
(`capa/store.py`) is unchanged: on its own it still refuses a path whose folder is missing with
`schema_mismatch`, as its key tests require.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import json

import pytest

from capa.demo_users import DEMO_USERS
from capa.model import RiskClass
from capa.state_machine import StateMachine
from capa.store import CapaStore, StoreError
from ui import workflow
from ui.workflow import UiError, db_path, fire_signed, load, receive, save_draft


class Clock:
    def __init__(self, day: str = "2026-12-07") -> None:
        self.now = datetime.fromisoformat(day + "T09:00:00+00:00")

    def __call__(self) -> datetime:
        self.now += timedelta(minutes=1)
        return self.now


def details(description: str = "Free flow when the door opened.", received_on: str = "2026-12-01") -> dict:
    return {"schema_version": "1", "source": "complaint", "received_on": received_on, "product": "Pump P",
            "lot": None, "description": description}


def tree(root: Path) -> list[str]:
    return sorted(str(path.relative_to(root)) for path in root.rglob("*"))


@pytest.mark.req("CA-r")
@pytest.mark.parametrize("parts", [("data",), ("data", "deeper", "deepest")])
def test_receive_creates_the_missing_folders_and_keeps_the_event(tmp_path, parts):
    path = tmp_path.joinpath(*parts, "ui.sqlite3")
    event = receive(path, Clock(), "U01", details("First event."))
    assert path.is_file()
    stored = load(path, Clock())
    assert list(stored.events) == [event.id] == ["QE-0001"]
    assert json.loads(stored.events[event.id].details)["description"] == "First event."
    assert stored.trail.verify()


@pytest.mark.req("CA-r")
def test_the_default_path_works_from_a_checkout_without_a_data_folder(tmp_path, monkeypatch):
    monkeypatch.delenv("CAPA_UI_DB", raising=False)
    monkeypatch.chdir(tmp_path)
    assert workflow.DEFAULT_DB == Path("data/ui-demo.sqlite3")
    assert db_path() == workflow.DEFAULT_DB
    assert tree(tmp_path) == []
    event = receive(db_path(), Clock(), "U01", details())
    assert tree(tmp_path) == ["data", "data/ui-demo.sqlite3"]
    assert list(load(tmp_path / "data" / "ui-demo.sqlite3", Clock()).events) == [event.id]


@pytest.mark.req("CA-r")
def test_loading_and_showing_a_missing_store_creates_nothing(tmp_path):
    path = tmp_path / "data" / "deeper" / "ui.sqlite3"
    machine = load(path, Clock())
    assert machine.events == {} and machine.capas == {} and len(machine.trail.entries) == 0
    assert workflow.waiting_for(machine, "U01") == ()
    assert tree(tmp_path) == []


@pytest.mark.req("CA-r")
@pytest.mark.parametrize("user, values, code, detail", [
    ("U99", details(), "unknown_user", ""),
    ("U01", details(description=""), "invalid_params", "bad_description"),
    ("U01", details(received_on="2026-12-09"), "invalid_params", "future_date"),  # after the clock's day
])
def test_a_refused_receive_creates_no_folder(tmp_path, user, values, code, detail):
    path = tmp_path / "data" / "ui.sqlite3"
    with pytest.raises(UiError) as error:
        receive(path, Clock(), user, values)
    assert (error.value.code, error.value.detail) == (code, detail)
    assert tree(tmp_path) == []


@pytest.mark.req("CA-r")
def test_an_existing_folder_and_store_are_kept_and_appended_to(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    other = folder / "notes.txt"
    other.write_text("not the store", encoding="utf-8")
    path = folder / "ui.sqlite3"
    clock = Clock()
    first = receive(path, clock, "U01", details("First."))
    second = receive(path, clock, "U01", details("Second."))
    assert (first.id, second.id) == ("QE-0001", "QE-0002")
    assert other.read_text(encoding="utf-8") == "not the store"
    assert tree(tmp_path) == ["data", "data/notes.txt", "data/ui.sqlite3"]
    stored = load(path, Clock())
    assert [json.loads(stored.events[item].details)["description"] for item in stored.events] == ["First.", "Second."]


@pytest.mark.req("CA-r")
def test_the_later_saves_of_a_walk_go_on_in_the_created_folder(tmp_path):
    path = tmp_path / "data" / "ui.sqlite3"
    clock = Clock()
    event = receive(path, clock, "U01", details())
    params = {"potential_severity": "4", "exposure": "released", "occurrence": "3", "direct_process": False,
              "repeat_finding": False, "risk_class": RiskClass.HIGH, "rationale": "Opened.", "owner_id": "U02"}
    capa_id = fire_signed(path, clock, event.id, "triage_open_capa", "U01", ["U01"], params).capa_id
    save_draft(path, clock, capa_id, "U02", {"statement": "Free flow."}, "draft")
    stored = load(path, Clock())
    assert stored.events[event.id].state.value == "CAPA_OPENED"
    assert stored.capas[capa_id].state.value == "PROBLEM_RISK"
    assert [entry.action for entry in stored.trail.entries] == ["event_received", "triage_open_capa", "capa_created",
                                                                "section_content_saved"]
    assert tree(tmp_path) == ["data", "data/ui.sqlite3"]


@pytest.mark.req("CA-r")
def test_a_parent_that_is_a_file_is_not_hidden(tmp_path):
    blocker = tmp_path / "data"
    blocker.write_text("a file where the folder should be", encoding="utf-8")
    with pytest.raises(OSError):
        receive(blocker / "ui.sqlite3", Clock(), "U01", details())
    assert blocker.read_text(encoding="utf-8") == "a file where the folder should be"
    assert tree(tmp_path) == ["data"]


@pytest.mark.req("CA-r")
def test_the_store_itself_is_unchanged(tmp_path):
    path = tmp_path / "missing" / "ui.sqlite3"
    with pytest.raises(StoreError) as error:
        CapaStore(path).save(StateMachine(DEMO_USERS, Clock()))
    assert error.value.code == "schema_mismatch"
    assert tree(tmp_path) == []
