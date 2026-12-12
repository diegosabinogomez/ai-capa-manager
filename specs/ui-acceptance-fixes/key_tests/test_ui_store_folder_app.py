"""Key tests: the running app from a checkout without `data/` (ui-acceptance-fixes spec, P1).

The PO's case of 2026-12-09: `scripts/run_ui` in an executor worktree, no `data/` folder, no
`CAPA_UI_DB`; "Receive event" failed with `StoreError: schema_mismatch`. The app runs in
streamlit.testing.v1.AppTest with the working directory set to an empty temporary folder and every
network connection refused.
"""

from __future__ import annotations

import json
import socket
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from ui.workflow import load, utc_now

REPO = Path(__file__).resolve().parents[2]
APP = REPO / "ui" / "app.py"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("network connection attempted")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


@pytest.fixture
def checkout(tmp_path, monkeypatch):
    monkeypatch.delenv("CAPA_UI_DB", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def tree(root: Path) -> list[str]:
    return sorted(str(path.relative_to(root)) for path in root.rglob("*"))


def texts(at: AppTest) -> list[str]:
    return [str(element.value) for kind in ("text", "code", "subheader", "error", "success") for element in at.get(kind)]


def labelled(at: AppTest, kind: str, label: str):
    found = [element for element in at.get(kind) if element.proto.label == label]
    assert len(found) == 1, (kind, label)
    return found[0]


def show(at: AppTest, page: str) -> AppTest:
    at.selectbox(key="user").set_value("U01").run()
    at.selectbox(key="page").set_value(page).run()
    assert not at.exception, page
    return at


@pytest.mark.req("CA-r")
def test_receive_event_works_without_a_data_folder(checkout):
    at = AppTest.from_file(str(APP), default_timeout=60)
    at.run()
    assert not at.exception
    show(at, "Records")
    show(at, "New event")
    assert tree(checkout) == []  # showing pages creates no folder and no file
    labelled(at, "text_input", "Received on").set_value("2026-12-01")
    labelled(at, "text_input", "Product").set_value("Pump P")
    labelled(at, "text_area", "Description").set_value("Free flow when the door opened.")
    labelled(at, "button", "Receive event").click().run()
    assert not at.exception, [item.value for item in at.exception]
    assert "Event received." in texts(at)
    assert "QE-0001" in texts(at)
    assert tree(checkout) == ["data", "data/ui-demo.sqlite3"]
    stored = load(checkout / "data" / "ui-demo.sqlite3", utc_now)
    assert list(stored.events) == ["QE-0001"]
    assert json.loads(stored.events["QE-0001"].details)["description"] == "Free flow when the door opened."
    show(at, "Records")
    assert not at.exception


@pytest.mark.req("CA-r")
def test_starting_a_story_works_without_a_data_folder(checkout):
    at = AppTest.from_file(str(APP), default_timeout=60)
    at.run()
    show(at, "New event")
    at.button(key="start-S1").click().run()
    assert not at.exception, [item.value for item in at.exception]
    assert "Event received." in texts(at)
    assert tree(checkout) == ["data", "data/ui-demo.sqlite3"]
    assert list(load(checkout / "data" / "ui-demo.sqlite3", utc_now).events) == ["QE-0001"]
