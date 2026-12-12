"""Executor checks for the signed-triage form (triage-record spec, Change 6)."""

from __future__ import annotations

import socket
from datetime import datetime, timezone
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from capa.model import RiskClass
from ui.workflow import load, receive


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
def db(tmp_path, monkeypatch):
    path = tmp_path / "ui.sqlite3"
    monkeypatch.setenv("CAPA_UI_DB", str(path))
    return path


def clock():
    return datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)


def event_details(source):
    return {
        "schema_version": "1", "source": source, "received_on": "2026-12-01",
        "product": "Infusion pump X200", "lot": "L-4471", "description": "The occlusion alarm did not sound.",
    }


def app_for(record_id):
    at = AppTest.from_file(str(APP), default_timeout=60)
    at.run()
    at.selectbox(key="user").set_value("U01").run()
    at.selectbox(key="page").set_value("Record").run()
    at.selectbox(key="record").set_value(record_id).run()
    assert not at.exception
    return at


@pytest.mark.req("RISK-1", "RISK-3", "CA-c")
@pytest.mark.parametrize("source, exposure, direct, repeat, expected", (
    ("complaint", "released", False, False, RiskClass.LOW),
    ("ncr", "contained", False, False, RiskClass.LOW),
    ("audit_finding", "unclear", True, False, RiskClass.MEDIUM),
    ("maude_report", "released", False, False, RiskClass.LOW),
    ("trend_signal", "unclear", False, False, RiskClass.LOW),
))
def test_triage_form_signs_each_sources_entered_judgements(db, source, exposure, direct, repeat, expected):
    event = receive(db, clock, "U01", event_details(source))
    at = app_for(event.id)
    transition = "triage_open_capa"
    prefix = f"param-{event.id}-{transition}"
    at.selectbox(key=f"action-{event.id}-TRIAGE_REVIEW").set_value(transition).run()
    at.selectbox(key=f"{prefix}-potential_severity").set_value("2").run()
    if source not in {"complaint", "maude_report"}:
        at.selectbox(key=f"{prefix}-exposure").set_value(exposure).run()
    else:
        assert not [item for item in at.get("selectbox") if item.key == f"{prefix}-exposure"]
    at.selectbox(key=f"{prefix}-occurrence").set_value("2").run()
    if source == "audit_finding":
        at.selectbox(key=f"{prefix}-direct_process").set_value(direct).run()
        at.selectbox(key=f"{prefix}-repeat_finding").set_value(repeat).run()
    else:
        assert not [item for item in at.get("selectbox") if item.key in {f"{prefix}-direct_process", f"{prefix}-repeat_finding"}]
    assert any(f"risk class: {expected.value} (from your scores)" in str(item.value) for item in at.get("text"))
    at.text_input(key=f"{prefix}-rationale").set_value("Documented decision.").run()
    at.selectbox(key=f"{prefix}-owner_id").set_value("U02").run()
    at.button(key=f"submit-{event.id}-{transition}").click().run()
    machine = load(db, clock)
    entry = next(item for item in machine.trail.entries if item.record_id == event.id and item.action == transition)
    params = dict(entry.params)
    assert params == {
        "direct_process": direct, "exposure": exposure, "occurrence": "2", "owner_id": "U02",
        "potential_severity": "2", "rationale": "Documented decision.", "repeat_finding": repeat,
        "risk_class": expected.value,
    }
    assert machine.triage_scores[event.id].rules == "0.14"


@pytest.mark.req("RISK-1", "RISK-3")
def test_event_scores_and_problem_risk_start_from_the_signed_triage(db):
    event = receive(db, clock, "U01", event_details("complaint"))
    at = app_for(event.id)
    prefix = f"param-{event.id}-triage_open_capa"
    at.selectbox(key=f"action-{event.id}-TRIAGE_REVIEW").set_value("triage_open_capa").run()
    at.selectbox(key=f"{prefix}-potential_severity").set_value("3").run()
    at.selectbox(key=f"{prefix}-occurrence").set_value("2").run()
    at.text_input(key=f"{prefix}-rationale").set_value("Documented decision.").run()
    at.selectbox(key=f"{prefix}-owner_id").set_value("U02").run()
    at.button(key=f"submit-{event.id}-triage_open_capa").click().run()
    capa_id = load(db, clock).events[event.id].capa_id
    assert capa_id is not None

    at = app_for(event.id)
    assert any("Triaged under rev 0.14: potential severity 3" in str(item.value) for item in at.get("text"))
    at.selectbox(key="user").set_value("U02").run()
    at.selectbox(key="record").set_value(capa_id).run()
    assert any("From the signed triage: S 3, O 2. Change them only with a reason." in str(item.value) for item in at.get("text"))
    fields = [item for item in at.get("selectbox") if item.key and item.key.endswith(("-severity", "-occurrence"))]
    assert {item.key.rsplit("-", 1)[-1]: item.value for item in fields} == {"severity": 3, "occurrence": 2}
