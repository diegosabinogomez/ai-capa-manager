"""Key tests: an agent's proposal stays visible after the person's decision (ui-acceptance-fixes spec, P2, UI-2).

The running app (streamlit.testing.v1.AppTest) with every network connection refused. Proposals are
made through `ui.live_calls` with `make_backend` replaced by a fake (no API call); the page is then
shown with and without an API key, after the record has left the agent's step.
"""

from __future__ import annotations

import json
import socket
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import ui
from capa.fake_agent import FakeBackend
from capa.model import RiskClass, Section
from ui.labels import STATE_NAMES, answer_report
from ui.workflow import fire_signed, load, receive, save_draft

REPO = Path(__file__).resolve().parents[2]
APP = REPO / "ui" / "app.py"
S1 = json.loads((REPO / "demo" / "stories" / "S1.json").read_text(encoding="utf-8"))
HOSTILE = "HOSTILE-E <b>bold</b> <script>alert(1)</script> **star** [x](javascript:alert(1))"
RCA_KNOWN = {"QE-0001", "DC1", "DC2", "DC3", "DC4", "DC5"}
RCA_ANSWER = dict(S1["answers"]["rca"]["output"], hypotheses=[
    dict(item, basis_ids=[basis for basis in item["basis_ids"] if basis in RCA_KNOWN] or ["QE-0001"])
    for item in S1["answers"]["rca"]["output"]["hypotheses"]])
REVIEW_ANSWER = S1["answers"]["review"]["output"]
DECIDES = "Agent proposal: a person decides (SOP-CAPA-001 §13.3)."
EARLIER = "Earlier agent proposals"
RECEIVED = "What the agent received"
MARKUP = ("markdown", "title", "header", "subheader", "caption", "info", "warning", "error", "success", "toast",
          "latex", "exception")


def triage_answer(occurrence: int, note: str = "") -> dict:
    return dict(S1["answers"]["triage"]["output"], similar_event_ids=[], occurrence=occurrence,
                severity_rationale=f"{note}Severity 5.")


class Clock:
    def __init__(self, day: str = "2026-12-07", step: int = 1) -> None:
        self.now = datetime.fromisoformat(day + "T09:00:00+00:00")
        self.step = step

    def __call__(self) -> datetime:
        self.now += timedelta(minutes=self.step)
        return self.now


class Factory:
    def __init__(self) -> None:
        self.answers: dict = {}
        self.made: list[FakeBackend] = []

    def __call__(self) -> FakeBackend:
        self.made.append(FakeBackend(dict(self.answers)))
        return self.made[-1]

    @property
    def calls(self) -> int:
        return sum(len(backend.calls) for backend in self.made)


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


@pytest.fixture
def live(monkeypatch):
    """ui.live_calls imported anew with a key and a counting fake backend."""
    for name in ("ui.live_calls", "backends.anthropic_backend", "anthropic"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    monkeypatch.delattr(ui, "live_calls", raising=False)
    from ui import live_calls

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-dummy-not-a-key")
    factory = Factory()
    monkeypatch.setattr(live_calls, "make_backend", factory)
    live_calls.factory = factory
    return live_calls


def propose(live, db, clock, agent: str, record_id: str, answer: dict | str) -> None:
    live.factory.answers = {agent: answer if isinstance(answer, str) else json.dumps(answer)}
    live.call(db, clock, live.prepare(load(db, clock), agent, record_id))


def app() -> AppTest:
    at = AppTest.from_file(str(APP), default_timeout=60)
    at.run()
    assert not at.exception
    return at


def show(at: AppTest, record: str, user: str = "U01") -> AppTest:
    at.selectbox(key="user").set_value(user).run()
    at.selectbox(key="page").set_value("Record").run()
    at.selectbox(key="record").set_value(record).run()
    assert not at.exception, record
    return at


def values(block, kinds=("text", "code", "caption", "subheader", "error")) -> list[str]:
    return [str(element.value) for kind in kinds for element in block.get(kind)]


def earlier(at: AppTest):
    found = [element for element in at.get("expander") if element.label == EARLIER]
    assert len(found) <= 1
    return found[0] if found else None


def proposals(db, record_id: str):
    """The record's agent_proposal entries, newest first."""
    return [entry for entry in reversed(load(db, Clock()).trail.entries)
            if entry.record_id == record_id and entry.action == "agent_proposal"]


def triage_params(occurrence: str) -> dict:
    return {"potential_severity": "4", "exposure": "released", "occurrence": occurrence, "direct_process": False,
            "repeat_finding": False, "risk_class": RiskClass.HIGH, "rationale": "Signed by the QAM.", "owner_id": "U02"}


def details(description: str = "Free flow when the door opened.") -> dict:
    return {"schema_version": "1", "source": "complaint", "received_on": "2026-12-01", "product": "Pump P",
            "lot": None, "description": description}


def provenance(entry, agent: str) -> str:
    return f"{agent} {entry.model_id} {entry.prompt_version} {entry.timestamp}"


def check_shown(block, entry, agent: str, answer: dict) -> None:
    """One proposal shown in full: the line that a person decides, provenance, step, every line in words, exact input."""
    shown = values(block)
    assert DECIDES in shown
    assert provenance(entry, agent) in shown
    assert f"Asked at: {STATE_NAMES[entry.before_state]}" in shown
    lines = [item.strip() for kind, item in answer_report(answer) if kind == "line"]  # st.text drops end spaces
    assert lines and [line for line in lines if line not in {text.strip() for text in shown}] == []
    assert dict(entry.params)["input"] in values(block, ("code",))


def walk_capa(db, clock, until: str) -> str:
    event = receive(db, clock, "U01", S1["event_details"])
    capa_id = fire_signed(db, clock, event.id, "triage_open_capa", "U01", ["U01"], triage_params("3")).capa_id
    steps = [(Section.PROBLEM_RISK, "approve_problem_risk", {}), (Section.CONTAINMENT, "approve_containment", {"containment_needed": True})]
    if until == "closure":
        steps += [(Section.INVESTIGATION, "approve_investigation", {"cause_basis": "root_cause"}),
                  (Section.ACTION_PLAN, "approve_action_plan", {}), (Section.IMPLEMENTATION, "approve_implementation", {})]
    for section, transition, params in steps:
        save_draft(db, clock, capa_id, "U02", S1["drafts"][section.value], "draft")
        fire_signed(db, clock, capa_id, transition, "U01", ["U02", "U01"], params)
    if until == "closure":
        fire_signed(db, clock, capa_id, "start_effectiveness_review", "U01", [], {"trigger": "window_elapsed"})
        save_draft(db, clock, capa_id, "U02", S1["drafts"]["effectiveness"], "draft")
        fire_signed(db, clock, capa_id, "approve_effectiveness_pass", "U01", ["U02", "U01"], {})
    else:
        save_draft(db, clock, capa_id, "U02", S1["drafts"]["investigation"], "draft")
    return capa_id


# --- triage: the PO's case of 2026-12-09 -----------------------------------------------------


@pytest.mark.req("UI-2", "CA-a", "CA-r", "LIVE-2", "RISK-1")
def test_the_triage_proposal_stays_next_to_the_signed_triage(db, live, monkeypatch):
    clock = Clock()
    event_id = receive(db, clock, "U01", details()).id
    answer = triage_answer(1)
    propose(live, db, clock, "triage", event_id, answer)
    fire_signed(db, clock, event_id, "triage_open_capa", "U01", ["U01"], triage_params("2"))
    calls = live.factory.calls
    assert calls == 1
    for key in ("test-dummy-not-a-key", None):  # with and without an API key
        if key is None:
            monkeypatch.delenv("ANTHROPIC_API_KEY")
        at = show(app(), event_id)
        shown = values(at)
        assert "Live agent proposal" not in shown  # the record has left the agent's step
        assert any(text.startswith("Triaged under rev 0.14: ") and "occurrence 2," in text for text in shown)
        block = earlier(at)
        assert block is not None and not block.proto.expanded  # collapsed until opened
        (entry,) = proposals(db, event_id)
        check_shown(block, entry, "triage", answer)
        assert "Occurrence: 1" in values(block)
        assert [element.label for element in block.get("expander")] == [RECEIVED]
        assert not [key for key in (element.key for element in at.get("button")) if key and key.startswith(("ask-", "confirm-"))]
    assert live.factory.calls == calls and len(live.factory.made) == calls  # showing the page made no backend, no call
    assert "anthropic" not in sys.modules


@pytest.mark.req("UI-2", "CA-a", "CA-r")
def test_every_earlier_proposal_is_listed_newest_first(db, live):
    clock = Clock()
    event_id = receive(db, clock, "U01", details()).id
    backwards = Clock("2026-12-08", step=-1)  # later entries get earlier times: the order is the trail's (seq), not the time's
    for ask in ("A", "B", "C"):
        propose(live, db, backwards, "triage", event_id, triage_answer(1, f"Ask {ask}. "))
    newest, middle, oldest = proposals(db, event_id)
    assert newest.seq > middle.seq > oldest.seq and newest.timestamp < middle.timestamp < oldest.timestamp
    # In the agent's step, the live panel shows the latest; the two before it are earlier proposals.
    at = show(app(), event_id)
    block = earlier(at)
    assert block is not None
    lines = values(block)
    assert provenance(newest, "triage") not in lines
    assert [provenance(item, "triage") for item in (middle, oldest)] == [line for line in lines if line.startswith("triage ")]
    assert lines.index("Severity rationale: Ask B. Severity 5.") < lines.index("Severity rationale: Ask A. Severity 5.")
    assert [element.label for element in block.get("expander")] == [RECEIVED, RECEIVED]
    assert sum(1 for line in lines if line == DECIDES) == 2
    outside = [text for text in values(at) if text not in lines]
    assert provenance(newest, "triage") in outside and "Severity rationale: Ask C. Severity 5." in outside
    # After the decision, all three are earlier proposals, newest first.
    fire_signed(db, clock, event_id, "triage_open_capa", "U01", ["U01"], triage_params("2"))
    block = earlier(show(app(), event_id))
    lines = values(block)
    assert [provenance(item, "triage") for item in (newest, middle, oldest)] == [line for line in lines if line.startswith("triage ")]
    assert [dict(item.params)["input"] for item in (newest, middle, oldest)] == values(block, ("code",))


@pytest.mark.req("UI-2", "LIVE-2")
def test_in_the_agents_step_without_a_key_the_latest_proposal_is_still_shown(db, live, monkeypatch):
    clock = Clock()
    event_id = receive(db, clock, "U01", details()).id
    answer = triage_answer(1)
    propose(live, db, clock, "triage", event_id, answer)
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    at = show(app(), event_id)
    shown = values(at)
    assert "Live agent proposal" in shown and "Live agents not available: no API key" in shown
    (entry,) = proposals(db, event_id)
    check_shown(at, entry, "triage", answer)
    assert earlier(at) is None  # the only proposal is the live panel's
    assert not [key for key in (element.key for element in at.get("button")) if key and key.startswith("ask-")]


# --- RCA and review ---------------------------------------------------------------------------


@pytest.mark.req("UI-2", "CA-a", "CA-r", "RCA-1", "REV-1")
@pytest.mark.parametrize("agent", ["rca", "review"])
def test_the_rca_and_review_proposals_stay_after_the_step_is_signed(db, live, agent):
    clock = Clock()
    capa_id = walk_capa(db, clock, "investigation" if agent == "rca" else "closure")
    answer = RCA_ANSWER if agent == "rca" else REVIEW_ANSWER
    propose(live, db, clock, agent, capa_id, answer)
    if agent == "rca":
        fire_signed(db, clock, capa_id, "approve_investigation", "U01", ["U02", "U01"], {"cause_basis": "root_cause"})
        assert load(db, clock).capas[capa_id].state.value == "ACTION_PLANNING"
    else:
        fire_signed(db, clock, capa_id, "submit_for_closure_approval", "U01", [], {})
        assert load(db, clock).capas[capa_id].state.value == "CLOSURE_APPROVAL"
    at = show(app(), capa_id)
    assert "Live agent proposal" not in values(at)
    block = earlier(at)
    assert block is not None
    (entry,) = proposals(db, capa_id)
    check_shown(block, entry, agent, answer)
    assert live.factory.calls == 1


@pytest.mark.req("UI-2", "CA-r")
def test_the_triage_proposal_of_the_opening_event_is_not_on_the_capa_page(db, live):
    clock = Clock()
    event_id = receive(db, clock, "U01", details()).id
    propose(live, db, clock, "triage", event_id, triage_answer(1))
    capa_id = fire_signed(db, clock, event_id, "triage_open_capa", "U01", ["U01"], triage_params("2")).capa_id
    at = show(app(), capa_id)
    assert earlier(at) is None
    assert not [text for text in values(at) if text.startswith("triage ")]


# --- only this record's proposals, never rejected or failed runs --------------------------------


@pytest.mark.req("UI-2", "CA-r")
def test_only_this_records_proposals_are_listed(db, live):
    clock = Clock()
    first = receive(db, clock, "U01", details("First event.")).id
    second = receive(db, clock, "U01", details("Second event.")).id
    propose(live, db, clock, "triage", first, triage_answer(1, "First. "))
    for answer in ("not json", json.dumps(dict(triage_answer(1), similar_event_ids=["QE-9999"]))):
        with pytest.raises(live.LiveCallError):
            propose(live, db, clock, "triage", first, answer)  # rejected answers: no proposal
    live.factory.answers = {}
    with pytest.raises(live.LiveCallError):
        live.call(db, clock, live.prepare(load(db, clock), "triage", first))  # failed run: no answer
    propose(live, db, clock, "triage", second, triage_answer(1, "Second. "))
    actions = [entry.action for entry in load(db, clock).trail.entries if entry.actor_kind == "agent"]
    assert sorted(set(actions)) == ["agent_output_rejected", "agent_proposal", "agent_run_failed"]
    fire_signed(db, clock, first, "triage_open_capa", "U01", ["U01"], triage_params("2"))
    block = earlier(show(app(), first))
    lines = values(block)
    (entry,) = proposals(db, first)
    assert [line for line in lines if line.startswith("triage ")] == [provenance(entry, "triage")]
    assert "Severity rationale: First. Severity 5." in lines
    assert not [line for line in lines if "Second." in line]
    assert len(values(block, ("code",))) == 1


# --- the text rule ------------------------------------------------------------------------------


@pytest.mark.req("UI-2", "DATA-13")
def test_hostile_text_in_an_earlier_proposal_is_shown_as_text(db, live):
    clock = Clock()
    event_id = receive(db, clock, "U01", details(HOSTILE)).id
    propose(live, db, clock, "triage", event_id, triage_answer(1, HOSTILE + " "))
    fire_signed(db, clock, event_id, "triage_open_capa", "U01", ["U01"], triage_params("2"))
    at = show(app(), event_id)
    block = earlier(at)
    assert any(HOSTILE in text for text in values(block, ("text",)))
    assert any(HOSTILE in text for text in values(block, ("code",)))  # the input carries the description
    assert not [element for kind in MARKUP for element in at.get(kind) if "HOSTILE-E" in str(element.proto)]
    assert block.label == EARLIER
