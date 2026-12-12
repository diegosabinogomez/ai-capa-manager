"""Key tests (agents-in-ui spec, Change 3-4, P1-P4, P6, P7, P9, C3, C4): live agent calls in the running app.

The app runs in streamlit.testing.v1.AppTest with every network connection refused and
ui.live_calls.make_backend replaced by a counting fake (capa.fake_agent.FakeBackend). The API key
is a dummy value set only inside the tests that need it. No real call, no network.

Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import copy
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
from ui.labels import CODE_WORDS, answer_report, refusal_words
from ui.workflow import fire_signed, load, receive, save_draft

REPO = Path(__file__).resolve().parents[2]
APP = REPO / "ui" / "app.py"
S1 = json.loads((REPO / "demo" / "stories" / "S1.json").read_text(encoding="utf-8"))
HOSTILE = "HOSTILE-A <b>bold</b> <script>alert(1)</script> **star** [x](javascript:alert(1))"
TRIAGE_ANSWER = dict(S1["answers"]["triage"]["output"], similar_event_ids=[], occurrence=1,
                     severity_rationale=HOSTILE + " Severity 5.")
RCA_KNOWN = {"QE-0001", "DC1", "DC2", "DC3", "DC4", "DC5"}
RCA_ANSWER = dict(S1["answers"]["rca"]["output"], hypotheses=[
    dict(item, basis_ids=[basis for basis in item["basis_ids"] if basis in RCA_KNOWN] or ["QE-0001"])
    for item in S1["answers"]["rca"]["output"]["hypotheses"]])
REVIEW_ANSWER = S1["answers"]["review"]["output"]
NOT_AVAILABLE = "Live agents not available: no API key"
SIDEBAR_LIVE = "Agent calls cost money: each one asks for confirmation."
DECIDES = "Agent proposal: a person decides (SOP-CAPA-001 §13.3)."
NO_RECORDS = "The CAPA file sent to the agent has no complaint, MDR or NC record numbers: the system does not store them yet."
NOT_EVALUATED = "This agent was not evaluated on CAPAs opened from a MAUDE report."
NO_TREND = "The triage agent does not assess trend signals."
NEW_CODES = ("wrong_state", "source_not_triaged", "no_triage_scores", "bad_view", "bad_capa_file", "missing_record",
             "unknown_agent", "no_api_key", "confirmation_used", "confirmation_stale", "invalid_input",
             "backend_error", "invalid_output")
MARKUP = ("markdown", "title", "header", "subheader", "caption", "info", "warning", "error", "success", "toast",
          "latex", "exception")


class Clock:
    def __init__(self, day: str = "2026-12-07") -> None:
        self.now = datetime.fromisoformat(day + "T09:00:00+00:00")

    def __call__(self) -> datetime:
        self.now += timedelta(minutes=1)
        return self.now


class Factory:
    def __init__(self, answers: dict) -> None:
        self.answers = answers
        self.made: list[FakeBackend] = []

    def __call__(self) -> FakeBackend:
        self.made.append(FakeBackend(self.answers))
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
def fresh(monkeypatch):
    """ui.live_calls imported anew, with the network modules unloaded: what the app imports is seen."""
    for name in ("ui.live_calls", "backends.anthropic_backend", "anthropic"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    monkeypatch.delattr(ui, "live_calls", raising=False)
    from ui import live_calls

    assert "backends.anthropic_backend" not in sys.modules and "anthropic" not in sys.modules
    return live_calls


def with_key(monkeypatch, live_calls, answers: dict) -> Factory:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-dummy-not-a-key")
    made = Factory(answers)
    monkeypatch.setattr(live_calls, "make_backend", made)
    return made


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


def click(at: AppTest, key: str) -> None:
    at.button(key=key).click().run()
    assert not at.exception, key


def texts(at: AppTest) -> list[str]:
    return [str(element.value) for kind in ("text", "code", "caption", "subheader", "error") for element in at.get(kind)]


def keys(at: AppTest, kind: str) -> list[str]:
    return [element.key for element in at.get(kind) if element.key]


def agent_entries(db, record_id: str):
    return [entry for entry in load(db, Clock()).trail.entries if entry.record_id == record_id and entry.actor_kind == "agent"]


def details(source: str = "complaint", description: str = "Free flow when the door opened.") -> dict:
    return {"schema_version": "1", "source": source, "received_on": "2026-12-01", "product": "Pump P", "lot": None,
            "description": description}


def s1_capa(db, clock, until: str, source: str = "complaint", causes: int | None = None) -> str:
    event = receive(db, clock, "U01", dict(S1["event_details"], source=source))
    params = {"potential_severity": "4", "exposure": "released", "occurrence": "3", "direct_process": False,
              "repeat_finding": False, "risk_class": RiskClass.HIGH, "rationale": "S1.", "owner_id": "U02"}
    capa_id = fire_signed(db, clock, event.id, "triage_open_capa", "U01", ["U01"], params).capa_id
    steps = [(Section.PROBLEM_RISK, "approve_problem_risk", {}), (Section.CONTAINMENT, "approve_containment", {"containment_needed": True})]
    if until == "closure":
        steps += [(Section.INVESTIGATION, "approve_investigation", {"cause_basis": "root_cause"}),
                  (Section.ACTION_PLAN, "approve_action_plan", {}), (Section.IMPLEMENTATION, "approve_implementation", {})]
    for section, transition, values in steps:
        save_draft(db, clock, capa_id, "U02", S1["drafts"][section.value], "draft")
        fire_signed(db, clock, capa_id, transition, "U01", ["U02", "U01"], values)
    if until == "closure":
        fire_signed(db, clock, capa_id, "start_effectiveness_review", "U01", [], {"trigger": "window_elapsed"})
        save_draft(db, clock, capa_id, "U02", S1["drafts"]["effectiveness"], "draft")
        fire_signed(db, clock, capa_id, "approve_effectiveness_pass", "U01", ["U02", "U01"], {})
    elif causes is not None:
        draft = copy.deepcopy(S1["drafts"]["investigation"])
        draft["hypotheses"] = [{"id": f"H{n}", "text": f"Hypothesis {n}.", "verification": None, "outcome": None, "evidence": []}
                               for n in range(1, causes - 1)]
        save_draft(db, clock, capa_id, "U02", draft, "draft")  # one root cause, one potential cause, the rest hypotheses
    return capa_id


# --- without an API key ----------------------------------------------------------------------


@pytest.mark.req("LIVE-1")
def test_without_a_key_nothing_can_be_asked_anywhere(db, fresh, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    made = Factory({})
    monkeypatch.setattr(fresh, "make_backend", made)
    clock = Clock()
    event_id = receive(db, clock, "U01", details()).id
    rca = s1_capa(db, clock, "investigation")
    review = s1_capa(db, clock, "closure")
    before = db.read_bytes()
    at = app()
    for user in ("U01", "U02", "U05"):
        for page, record in (("Records", None), ("New event", None), ("Record", event_id), ("Record", rca), ("Record", review)):
            show(at, user, page, record)
            assert NOT_AVAILABLE in texts(at)
            assert not [key for key in keys(at, "button") if key.startswith(("ask-", "confirm-"))]
            assert not at.get("toggle")
            assert SIDEBAR_LIVE not in texts(at)
    assert (made.made, db.read_bytes()) == ([], before)
    assert "backends.anthropic_backend" not in sys.modules and "anthropic" not in sys.modules


# --- with a key ------------------------------------------------------------------------------


@pytest.mark.req("LIVE-1", "LIVE-2", "CA-a", "CA-r", "DATA-13")
def test_ask_then_cancel_calls_nothing_and_confirm_calls_once(db, fresh, monkeypatch):
    made = with_key(monkeypatch, fresh, {"triage": json.dumps(TRIAGE_ANSWER)})
    event_id = receive(db, Clock(), "U01", details()).id
    at = app()
    show(at, "U01", "Record", event_id)
    assert SIDEBAR_LIVE in texts(at) and NOT_AVAILABLE not in texts(at)
    assert not at.get("toggle")
    assert [key for key in keys(at, "button") if key.startswith(("ask-", "confirm-", "cancel-"))] == [f"ask-{event_id}-triage"]
    before = db.read_bytes()
    click(at, f"ask-{event_id}-triage")
    sized = [text for text in texts(at) if text.startswith("Input: ") and "about 0.05 USD" in text]
    assert len(sized) == 1 and " characters. Estimated cost of one call: about 0.05 USD." in sized[0]
    assert {f"confirm-{event_id}-triage", f"cancel-{event_id}-triage"} <= set(keys(at, "button"))
    assert (made.made, db.read_bytes()) == ([], before)
    click(at, f"cancel-{event_id}-triage")
    assert not [key for key in keys(at, "button") if key.startswith(("confirm-", "cancel-"))]
    assert (made.made, db.read_bytes()) == ([], before)
    click(at, f"ask-{event_id}-triage")
    click(at, f"confirm-{event_id}-triage")
    assert made.calls == 1
    entries = agent_entries(db, event_id)
    assert [entry.action for entry in entries] == ["agent_proposal"]
    shown = texts(at)
    assert "Live agent proposal" in shown and DECIDES in shown
    assert any(entries[0].model_id in text and entries[0].prompt_version in text and entries[0].timestamp in text
               and text.startswith("triage ") for text in shown)
    assert "Potential severity: 5" in shown and "Exposure: released" in shown and "Occurrence: 1" in shown
    received = [element for element in at.get("expander") if element.label == "What the agent received"]
    assert len(received) == 1
    assert dict(entries[0].params)["input"] in [str(element.value) for element in at.get("code")]
    # Hostile model text is shown as text, never as markup.
    assert any(HOSTILE in text for text in shown)
    assert not [element for kind in MARKUP for element in at.get(kind) if "HOSTILE-A" in str(element.proto)]
    # Rendering again, or another page, makes no further call; the confirmation is gone.
    show(at, "U01", "Records")
    show(at, "U01", "Record", event_id)
    assert made.calls == 1
    assert not [key for key in keys(at, "button") if key.startswith("confirm-")]


@pytest.mark.req("LIVE-1", "LIVE-2", "CA-a", "CA-r", "RCA-1", "REV-1")
@pytest.mark.parametrize("agent", ["rca", "review"])
def test_confirming_the_rca_or_review_agent_shows_its_proposal_and_input(db, fresh, monkeypatch, agent):
    answer = {"rca": RCA_ANSWER, "review": REVIEW_ANSWER}[agent]
    made = with_key(monkeypatch, fresh, {agent: json.dumps(answer)})
    capa_id = s1_capa(db, Clock(), "investigation" if agent == "rca" else "closure")
    if agent == "rca":
        save_draft(db, Clock("2026-12-08"), capa_id, "U02", S1["drafts"]["investigation"], "draft")
    at = app()
    show(at, "U01", "Record", capa_id)
    click(at, f"ask-{capa_id}-{agent}")
    assert made.made == []
    click(at, f"confirm-{capa_id}-{agent}")
    assert made.calls == 1
    entries = agent_entries(db, capa_id)
    assert [entry.action for entry in entries] == ["agent_proposal"]
    shown = texts(at)
    assert "Live agent proposal" in shown and DECIDES in shown
    assert any(entries[0].model_id in text and entries[0].prompt_version in text and entries[0].timestamp in text
               and text.startswith(agent + " ") for text in shown)
    lines = [block for kind, block in answer_report(answer) if kind == "line"]
    assert lines and all(line in shown for line in lines)
    assert dict(entries[0].params)["input"] in [str(element.value) for element in at.get("code")]
    show(at, "U01", "Records")
    show(at, "U01", "Record", capa_id)
    assert made.calls == 1


@pytest.mark.req("LIVE-1", "CA-r")
def test_a_refused_ask_shows_its_words_and_offers_no_confirm(db, fresh, monkeypatch):
    made = with_key(monkeypatch, fresh, {})
    clock = Clock("2026-12-05")  # opened under rev 0.13: no stored triage scores
    event = receive(db, clock, "U01", S1["event_details"])
    capa_id = fire_signed(db, clock, event.id, "triage_open_capa", "U01", ["U01"],
                          {"risk_class": RiskClass.HIGH, "rationale": "Old form.", "owner_id": "U02"}).capa_id
    for section, transition, values in ((Section.PROBLEM_RISK, "approve_problem_risk", {}),
                                        (Section.CONTAINMENT, "approve_containment", {"containment_needed": True}),
                                        (Section.INVESTIGATION, "approve_investigation", {"cause_basis": "root_cause"}),
                                        (Section.ACTION_PLAN, "approve_action_plan", {}),
                                        (Section.IMPLEMENTATION, "approve_implementation", {})):
        save_draft(db, clock, capa_id, "U02", S1["drafts"][section.value], "draft")
        fire_signed(db, clock, capa_id, transition, "U01", ["U02", "U01"], values)
    fire_signed(db, clock, capa_id, "start_effectiveness_review", "U01", [], {"trigger": "window_elapsed"})
    save_draft(db, clock, capa_id, "U02", S1["drafts"]["effectiveness"], "draft")
    fire_signed(db, clock, capa_id, "approve_effectiveness_pass", "U01", ["U02", "U01"], {})
    at = app()
    show(at, "U01", "Record", capa_id)
    click(at, f"ask-{capa_id}-review")
    assert CODE_WORDS["no_triage_scores"] in texts(at)
    assert not [key for key in keys(at, "button") if key.startswith("confirm-")]
    assert made.made == []


@pytest.mark.req("LIVE-1", "TRI-1")
def test_a_trend_signal_offers_no_triage_agent(db, fresh, monkeypatch):
    with_key(monkeypatch, fresh, {})
    event_id = receive(db, Clock(), "U01", details("trend_signal")).id
    at = app()
    show(at, "U01", "Record", event_id)
    assert NO_TREND in texts(at)
    assert not [key for key in keys(at, "button") if key.startswith("ask-")]


@pytest.mark.req("LIVE-2", "RCA-1")
@pytest.mark.parametrize("causes, line", [(10, None), (11, "10 of 11 causes were sent to the agent")])
def test_the_rca_confirmation_says_when_causes_were_cut(db, fresh, monkeypatch, causes, line):
    with_key(monkeypatch, fresh, {})
    capa_id = s1_capa(db, Clock(), "investigation", causes=causes)
    at = app()
    show(at, "U01", "Record", capa_id)
    click(at, f"ask-{capa_id}-rca")
    shown = texts(at)
    assert any(text.startswith("Input: ") and "about 0.15 USD" in text for text in shown)
    cut = [text for text in shown if "causes were sent to the agent" in text]
    assert cut == ([] if line is None else [line])


@pytest.mark.req("LIVE-2", "RCA-1", "REV-1")
@pytest.mark.parametrize("source", ["complaint", "maude_report"])
def test_the_fixed_notices_of_the_rca_and_review_panels(db, fresh, monkeypatch, source):
    with_key(monkeypatch, fresh, {})
    clock = Clock()
    rca = s1_capa(db, clock, "investigation", source=source)
    review = s1_capa(db, clock, "closure", source=source)
    at = app()
    show(at, "U01", "Record", rca)
    assert (NOT_EVALUATED in texts(at)) is (source == "maude_report")
    assert NO_RECORDS not in texts(at)
    show(at, "U01", "Record", review)
    assert (NOT_EVALUATED in texts(at)) is (source == "maude_report")
    assert NO_RECORDS in texts(at)
    click(at, f"ask-{review}-review")
    assert any(text.startswith("Input: ") and "about 0.13 USD" in text for text in texts(at))


@pytest.mark.req("LIVE-1", "CA-r")
def test_every_new_refusal_code_has_its_own_words():
    for code in NEW_CODES:
        assert code in CODE_WORDS, code
        words = refusal_words(code)
        assert words == CODE_WORDS[code] and words and "_" not in words and words != "The action was refused.", code
