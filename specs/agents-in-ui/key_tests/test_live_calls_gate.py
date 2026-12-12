"""Key tests (agents-in-ui spec, Change 2, P1-P4, C1): the gate between a click and a paid call.

ui.live_calls is the only path from the UI to a real agent call. Here its backend factory
make_backend is replaced by a counting fake (capa.fake_agent.FakeBackend): no test builds a real
client or reaches the network. The API key is a dummy value set only inside each test.

Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import hashlib
import json
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

import backends.anthropic_backend as anthropic_backend
from capa.agent_config import load_pinned_agent_configs
from capa.fake_agent import FakeBackend
from capa.model import RiskClass, Section
from capa.rca import check_rca_against_input, rca_output_schema, validate_rca_output
from capa.review import check_review_against_input, review_output_schema, validate_review_output
from capa.review_gaps import load_gap_catalogue
from capa.signatures import canonical_json
from capa.triage import check_triage_v2_against_input, schema_v2_as_dict, validate_triage_output_v2
from ui import live_calls
from ui.live_calls import Confirmation, LiveCallError
from ui.workflow import fire_signed, load, receive, save_draft

STORIES = Path(__file__).resolve().parents[2] / "demo" / "stories"
S1 = json.loads((STORIES / "S1.json").read_text(encoding="utf-8"))
TRIAGE_ANSWER = dict(S1["answers"]["triage"]["output"], similar_event_ids=[], occurrence=1)
REVIEW_ANSWER = S1["answers"]["review"]["output"]
# S1's recorded RCA answer, its citations of S1's invented history replaced: only ids of the built view.
RCA_KNOWN = {"QE-0001", "DC1", "DC2", "DC3", "DC4", "DC5"}
RCA_ANSWER = dict(S1["answers"]["rca"]["output"], hypotheses=[
    dict(item, basis_ids=[basis for basis in item["basis_ids"] if basis in RCA_KNOWN] or ["QE-0001"])
    for item in S1["answers"]["rca"]["output"]["hypotheses"]])


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 7, 9, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        self.now += timedelta(minutes=1)
        return self.now


class Factory:
    """Stands in for make_backend: counts the backends made and the calls they receive."""

    def __init__(self, answers: dict, delay: float = 0.0) -> None:
        self.answers = answers
        self.delay = delay
        self.made: list[FakeBackend] = []

    def __call__(self) -> FakeBackend:
        backend = FakeBackend(self.answers)
        if self.delay:
            complete = backend.complete

            def slow(config, payload):
                threading.Event().wait(self.delay)
                return complete(config, payload)

            backend.complete = slow  # type: ignore[method-assign]
        self.made.append(backend)
        return backend

    @property
    def calls(self) -> int:
        return sum(len(backend.calls) for backend in self.made)


@pytest.fixture
def key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-dummy-not-a-key")


def factory(monkeypatch, answers: dict, delay: float = 0.0) -> Factory:
    made = Factory(answers, delay)
    monkeypatch.setattr(live_calls, "make_backend", made)
    return made


def event_store(tmp_path):
    db, clock = tmp_path / "ui.sqlite3", Clock()
    event = receive(db, clock, "U01", {"schema_version": "1", "source": "complaint", "received_on": "2026-12-01",
                                       "product": "Pump P", "lot": None, "description": "Free flow when the door opened."})
    return db, clock, event.id


def s1_at_investigation(tmp_path):
    db, clock = tmp_path / "ui.sqlite3", Clock()
    event = receive(db, clock, "U01", S1["event_details"])
    params = {"potential_severity": "4", "exposure": "released", "occurrence": "3", "direct_process": False,
              "repeat_finding": False, "risk_class": RiskClass.HIGH, "rationale": "S1.", "owner_id": "U02"}
    capa_id = fire_signed(db, clock, event.id, "triage_open_capa", "U01", ["U01"], params).capa_id
    for section, transition, values in ((Section.PROBLEM_RISK, "approve_problem_risk", {}),
                                        (Section.CONTAINMENT, "approve_containment", {"containment_needed": True})):
        save_draft(db, clock, capa_id, "U02", S1["drafts"][section.value], "draft")
        fire_signed(db, clock, capa_id, transition, "U01", ["U02", "U01"], values)
    save_draft(db, clock, capa_id, "U02", S1["drafts"]["investigation"], "draft")
    return db, clock, capa_id


def s1_at_closure_review(tmp_path):
    db, clock = tmp_path / "ui.sqlite3", Clock()
    event = receive(db, clock, "U01", S1["event_details"])
    params = {"potential_severity": "4", "exposure": "released", "occurrence": "3", "direct_process": False,
              "repeat_finding": False, "risk_class": RiskClass.HIGH, "rationale": "S1.", "owner_id": "U02"}
    capa_id = fire_signed(db, clock, event.id, "triage_open_capa", "U01", ["U01"], params).capa_id
    approvals = ((Section.PROBLEM_RISK, "approve_problem_risk", {}), (Section.CONTAINMENT, "approve_containment", {"containment_needed": True}),
                 (Section.INVESTIGATION, "approve_investigation", {"cause_basis": "root_cause"}),
                 (Section.ACTION_PLAN, "approve_action_plan", {}), (Section.IMPLEMENTATION, "approve_implementation", {}))
    for section, transition, values in approvals:
        save_draft(db, clock, capa_id, "U02", S1["drafts"][section.value], "draft")
        fire_signed(db, clock, capa_id, transition, "U01", ["U02", "U01"], values)
    fire_signed(db, clock, capa_id, "start_effectiveness_review", "U01", [], {"trigger": "window_elapsed"})
    save_draft(db, clock, capa_id, "U02", S1["drafts"]["effectiveness"], "draft")
    fire_signed(db, clock, capa_id, "approve_effectiveness_pass", "U01", ["U02", "U01"], {})
    return db, clock, capa_id


def agent_entries(db, clock, record_id: str):
    return [entry for entry in load(db, clock).trail.entries if entry.record_id == record_id and entry.actor_kind == "agent"]


SETUPS = {"triage": event_store, "rca": s1_at_investigation, "review": s1_at_closure_review}
ANSWERS = {"triage": TRIAGE_ANSWER, "rca": RCA_ANSWER, "review": REVIEW_ANSWER}
STATES = {"triage": "TRIAGE_REVIEW", "rca": "INVESTIGATION", "review": "CLOSURE_REVIEW"}


def payload_of(db, clock, agent: str, record_id: str) -> str:
    agent_input = live_calls.BUILDERS[agent](load(db, clock), record_id)
    return canonical_json({"record": agent_input.record, "data": agent_input.data})


def refused(call, code: str) -> None:
    with pytest.raises(LiveCallError) as caught:
        call()
    assert caught.value.code == code


# --- what the gate is made of ----------------------------------------------------------------


@pytest.mark.req("LIVE-1", "LIVE-2")
def test_each_agent_uses_its_own_evaluated_validators_and_cost_estimate():
    assert live_calls.VALIDATORS["triage"][0] is validate_triage_output_v2
    assert live_calls.VALIDATORS["triage"][1] is check_triage_v2_against_input
    assert live_calls.VALIDATORS["rca"][0] is validate_rca_output
    assert live_calls.VALIDATORS["rca"][1] is check_rca_against_input
    assert live_calls.VALIDATORS["review"][0] is validate_review_output
    assert live_calls.VALIDATORS["review"][1] is check_review_against_input
    assert set(live_calls.VALIDATORS) == {"triage", "rca", "review"}
    assert dict(live_calls.COST_ESTIMATE_USD) == {"triage": "0.05", "rca": "0.15", "review": "0.13"}
    assert dict(live_calls.AGENT_STATES) == {"triage": "TRIAGE_REVIEW", "rca": "INVESTIGATION", "review": "CLOSURE_REVIEW"}


@pytest.mark.req("LIVE-1")
def test_make_backend_builds_the_real_backend_with_the_three_schemas_only_when_called(monkeypatch):
    sentinel = object()
    monkeypatch.setattr(anthropic_backend, "make_client", lambda: sentinel)
    backend = live_calls.make_backend()
    assert isinstance(backend, anthropic_backend.AnthropicBackend)
    assert backend.client is sentinel
    assert backend.output_schemas == {"triage": schema_v2_as_dict(), "rca": rca_output_schema(),
                                      "review": review_output_schema(load_gap_catalogue())}


@pytest.mark.req("LIVE-1")
@pytest.mark.parametrize("value, present", [(None, False), ("", False), ("x", True)])
def test_key_present_checks_the_environment_only(monkeypatch, value, present):
    if value is None:
        monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    else:
        monkeypatch.setenv("ANTHROPIC_API_KEY", value)
    assert live_calls.key_present() is present


# --- prepare ---------------------------------------------------------------------------------


@pytest.mark.req("LIVE-1", "LIVE-2")
def test_prepare_builds_the_input_and_a_one_use_confirmation_and_calls_nothing(tmp_path, monkeypatch, key):
    made = factory(monkeypatch, {"triage": json.dumps(TRIAGE_ANSWER)})
    db, clock, event_id = event_store(tmp_path)
    stored = db.read_bytes()
    machine = load(db, clock)
    first = live_calls.prepare(machine, "triage", event_id)
    second = live_calls.prepare(machine, "triage", event_id)
    agent_input = live_calls.BUILDERS["triage"](machine, event_id)
    payload = canonical_json({"record": agent_input.record, "data": agent_input.data})
    assert (first.agent, first.record_id, first.state) == ("triage", event_id, "TRIAGE_REVIEW")
    assert first.input_sha256 == hashlib.sha256(payload.encode("utf-8")).hexdigest()
    assert first.input_chars == len(payload)
    assert first.token and second.token and first.token != second.token
    assert (made.made, db.read_bytes()) == ([], stored)


@pytest.mark.req("LIVE-1")
def test_prepare_refusals_each_with_its_own_code(tmp_path, monkeypatch):
    made = factory(monkeypatch, {})
    db, clock, event_id = event_store(tmp_path)
    machine = load(db, clock)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    refused(lambda: live_calls.prepare(machine, "triage", event_id), "no_api_key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-dummy-not-a-key")
    refused(lambda: live_calls.prepare(machine, "summary", event_id), "unknown_agent")
    refused(lambda: live_calls.prepare(machine, "rca", event_id), "missing_record")
    refused(lambda: live_calls.prepare(machine, "triage", "QE-0099"), "missing_record")
    assert made.made == []


# --- call ------------------------------------------------------------------------------------


@pytest.mark.req("LIVE-1", "LIVE-2", "CA-r", "FDA-11")
@pytest.mark.parametrize("agent", ["triage", "rca", "review"])
def test_one_confirmation_makes_exactly_one_call_and_the_store_keeps_it(tmp_path, monkeypatch, key, agent):
    made = factory(monkeypatch, {agent: json.dumps(ANSWERS[agent])})
    db, clock, record_id = SETUPS[agent](tmp_path)
    payload = payload_of(db, clock, agent, record_id)
    confirmation = live_calls.prepare(load(db, clock), agent, record_id)
    proposal = live_calls.call(db, clock, confirmation)
    assert made.calls == 1
    assert made.made[0].calls[0][1] == payload
    assert (proposal.agent_name, proposal.record_id, proposal.input_sha256) == (agent, record_id, confirmation.input_sha256)
    assert dict(proposal.output) == ANSWERS[agent]
    # A double click, a page rerun or a second browser tab hands the same confirmation back.
    refused(lambda: live_calls.call(db, clock, confirmation), "confirmation_used")
    assert made.calls == 1
    entries = agent_entries(db, clock, record_id)
    assert [entry.action for entry in entries] == ["agent_proposal"]
    config = load_pinned_agent_configs()[agent]
    params = dict(entries[0].params)
    assert (entries[0].actor_id, entries[0].model_id, entries[0].prompt_version, entries[0].prompt_sha256) == (
        agent, config.model_id, config.prompt_version, config.prompt_sha256)
    assert entries[0].before_state == STATES[agent]
    assert params["input_sha256"] == confirmation.input_sha256 == hashlib.sha256(payload.encode("utf-8")).hexdigest()
    assert params["input"] == payload
    assert json.loads(params["output"]) == ANSWERS[agent]
    assert load(db, clock).trail.verify().ok


@pytest.mark.req("LIVE-1")
def test_using_one_confirmation_leaves_another_usable(tmp_path, monkeypatch, key):
    made = factory(monkeypatch, {"triage": json.dumps(TRIAGE_ANSWER)})
    db, clock, event_id = event_store(tmp_path)
    first = live_calls.prepare(load(db, clock), "triage", event_id)
    second = live_calls.prepare(load(db, clock), "triage", event_id)
    live_calls.call(db, clock, second)
    live_calls.call(db, clock, first)
    assert made.calls == 2
    refused(lambda: live_calls.call(db, clock, first), "confirmation_used")
    refused(lambda: live_calls.call(db, clock, second), "confirmation_used")
    assert made.calls == 2
    assert [entry.action for entry in agent_entries(db, clock, event_id)] == ["agent_proposal", "agent_proposal"]


@pytest.mark.req("LIVE-1")
def test_the_app_sets_no_ceiling_on_the_number_of_calls(tmp_path, monkeypatch, key):
    made = factory(monkeypatch, {"triage": json.dumps(TRIAGE_ANSWER)})
    db, clock, event_id = event_store(tmp_path)
    for _ in range(25):
        live_calls.call(db, clock, live_calls.prepare(load(db, clock), "triage", event_id))
    assert made.calls == 25
    assert len(agent_entries(db, clock, event_id)) == 25


@pytest.mark.req("LIVE-1")
def test_a_confirmation_not_made_by_prepare_is_refused(tmp_path, monkeypatch, key):
    made = factory(monkeypatch, {"triage": json.dumps(TRIAGE_ANSWER)})
    db, clock, event_id = event_store(tmp_path)
    real = live_calls.prepare(load(db, clock), "triage", event_id)
    forged = Confirmation(real.agent, real.record_id, real.state, real.input_sha256, real.input_chars, real.token + "0")
    refused(lambda: live_calls.call(db, clock, forged), "confirmation_used")
    assert made.made == [] and agent_entries(db, clock, event_id) == []


@pytest.mark.req("LIVE-1")
def test_no_api_key_at_call_time_makes_no_call(tmp_path, monkeypatch, key):
    made = factory(monkeypatch, {"triage": json.dumps(TRIAGE_ANSWER)})
    db, clock, event_id = event_store(tmp_path)
    confirmation = live_calls.prepare(load(db, clock), "triage", event_id)
    stored = db.read_bytes()
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    refused(lambda: live_calls.call(db, clock, confirmation), "no_api_key")
    assert (made.made, db.read_bytes()) == ([], stored)


@pytest.mark.req("LIVE-1", "LIVE-2")
def test_a_stale_confirmation_makes_no_call(tmp_path, monkeypatch, key):
    made = factory(monkeypatch, {"triage": json.dumps(TRIAGE_ANSWER)})
    db, clock, event_id = event_store(tmp_path)
    # The input changed: a new event enters this event's similar events.
    changed = live_calls.prepare(load(db, clock), "triage", event_id)
    receive(db, clock, "U01", {"schema_version": "1", "source": "ncr", "received_on": "2026-11-30", "product": "Pump P",
                               "lot": None, "description": "Another event."})
    refused(lambda: live_calls.call(db, clock, changed), "confirmation_stale")
    # The state changed: the event was triaged after the confirmation was made.
    moved = live_calls.prepare(load(db, clock), "triage", event_id)
    params = {"potential_severity": "2", "exposure": "released", "occurrence": "1", "direct_process": False,
              "repeat_finding": False, "risk_class": RiskClass.LOW, "rationale": "Triaged.", "owner_id": "U02"}
    fire_signed(db, clock, event_id, "triage_open_capa", "U01", ["U01"], params)
    stored = db.read_bytes()
    refused(lambda: live_calls.call(db, clock, moved), "confirmation_stale")
    assert made.made == [] and agent_entries(db, clock, event_id) == [] and db.read_bytes() == stored


@pytest.mark.req("LIVE-1", "LIVE-2")
def test_a_stale_rca_or_review_confirmation_makes_no_call(tmp_path, monkeypatch, key):
    made = factory(monkeypatch, {"rca": json.dumps(RCA_ANSWER), "review": json.dumps(REVIEW_ANSWER)})
    (tmp_path / "rca").mkdir()
    db, clock, rca_id = s1_at_investigation(tmp_path / "rca")
    # The RCA input changed: the investigation draft was saved again with one more hypothesis.
    changed = live_calls.prepare(load(db, clock), "rca", rca_id)
    draft = dict(S1["drafts"]["investigation"])
    draft["hypotheses"] = list(draft["hypotheses"]) + [{"id": "H9", "text": "One more.", "verification": None,
                                                        "outcome": None, "evidence": []}]
    save_draft(db, clock, rca_id, "U02", draft, "draft")
    refused(lambda: live_calls.call(db, clock, changed), "confirmation_stale")
    # The review state changed: the CAPA was cancelled after the confirmation was made.
    (tmp_path / "review").mkdir()
    db, clock, review_id = s1_at_closure_review(tmp_path / "review")
    moved = live_calls.prepare(load(db, clock), "review", review_id)
    fire_signed(db, clock, review_id, "cancel", "U01", ["U01", "U03"], {"reason": "opened_in_error"})
    refused(lambda: live_calls.call(db, clock, moved), "confirmation_stale")
    assert made.made == [] and agent_entries(db, clock, review_id) == []


@pytest.mark.req("LIVE-1", "CA-r")
def test_a_failed_run_is_kept_and_never_retried(tmp_path, monkeypatch, key):
    made = factory(monkeypatch, {"triage": RuntimeError("backend down")})
    db, clock, event_id = event_store(tmp_path)
    confirmation = live_calls.prepare(load(db, clock), "triage", event_id)
    refused(lambda: live_calls.call(db, clock, confirmation), "backend_error")
    refused(lambda: live_calls.call(db, clock, confirmation), "confirmation_used")
    assert made.calls == 1
    entries = agent_entries(db, clock, event_id)
    assert [(entry.action, entry.reason) for entry in entries] == [("agent_run_failed", "backend_error")]
    assert dict(entries[0].params)["input_sha256"] == confirmation.input_sha256
    assert dict(entries[0].params)["input"] == payload_of(db, clock, "triage", event_id)


@pytest.mark.req("LIVE-1", "LIVE-2", "CA-r")
@pytest.mark.parametrize("answer", ["not json", json.dumps(dict(TRIAGE_ANSWER, similar_event_ids=["QE-0099"]))])
def test_an_answer_the_validators_refuse_is_kept_as_rejected(tmp_path, monkeypatch, key, answer):
    made = factory(monkeypatch, {"triage": answer})
    db, clock, event_id = event_store(tmp_path)
    confirmation = live_calls.prepare(load(db, clock), "triage", event_id)
    refused(lambda: live_calls.call(db, clock, confirmation), "invalid_output")
    # A rejected answer uses the confirmation up too: never retried.
    refused(lambda: live_calls.call(db, clock, confirmation), "confirmation_used")
    assert made.calls == 1
    entries = agent_entries(db, clock, event_id)
    assert [entry.action for entry in entries] == ["agent_output_rejected"]
    assert dict(entries[0].params)["raw_output"] == answer
    assert dict(entries[0].params)["input"] == payload_of(db, clock, "triage", event_id)


@pytest.mark.req("LIVE-1")
def test_two_simultaneous_calls_with_one_confirmation_make_one_call(tmp_path, monkeypatch, key):
    made = factory(monkeypatch, {"triage": json.dumps(TRIAGE_ANSWER)}, delay=0.2)
    db, clock, event_id = event_store(tmp_path)
    confirmation = live_calls.prepare(load(db, clock), "triage", event_id)
    codes: list[str] = []

    def press() -> None:
        try:
            live_calls.call(db, clock, confirmation)
            codes.append("called")
        except LiveCallError as error:
            codes.append(error.code)

    threads = [threading.Thread(target=press) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(codes) == ["called", "confirmation_used"]
    assert made.calls == 1
    assert [entry.action for entry in agent_entries(db, clock, event_id)] == ["agent_proposal"]
