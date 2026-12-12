"""Key tests: every agent run that reached the backend keeps its exact input (event-details spec, Change step 6)."""

from __future__ import annotations

import hashlib
from dataclasses import replace
from datetime import datetime, timezone

import pytest

from capa.agent_config import AgentConfig
from capa.agent_runner import AgentInput, AgentRunError, AgentRunner, Proposal
from capa.audit_trail import AuditTrail, verify_chain
from capa.fake_agent import FakeBackend
from capa.signatures import canonical_json
from capa.state_machine import StateMachine
from capa.store import CapaStore
from tests.product.conftest import event_details, open_capa

PROMPT = "You are the input test agent.\n"
CONFIG = AgentConfig(
    name="triage", model_id="claude-opus-5-5", prompt_version="1",
    prompt_sha256=hashlib.sha256(PROMPT.encode("utf-8")).hexdigest(), max_tokens=1024, prompt_text=PROMPT,
)
VALID = '{"proposal": "capa", "rationale": "repeated failure"}'


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _validator(output):
    if set(output) != {"proposal", "rationale"}:
        raise ValueError("unexpected keys")


def _run(machine, answer, record, data):
    backend = FakeBackend({"triage": answer})
    runner = AgentRunner({"triage": CONFIG}, backend, machine.trail, machine.clock, {"triage": _validator})
    before = len(machine.trail.entries)
    try:
        result = runner.run_agent("triage", AgentInput(record, data))
    except AgentRunError as error:
        result = error
    assert len(machine.trail.entries) == before + 1
    return result, backend, machine.trail.entries[-1]


@pytest.fixture
def received(users, identities):
    machine = StateMachine(users, lambda: datetime(2026, 12, 3, 10, 0, tzinfo=timezone.utc))
    event = machine.receive_event(identities["qam"], "E-1", event_details("complaint"))
    return machine, event


DATA = {"narrative": "Seal ü leak; \"quoted\".", "similar": [{"id": "E-0", "n": 2}], "flag": None}


# ---- each entry kind ------------------------------------------------------------------------------

@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_a_proposal_keeps_its_input_first(received):
    machine, event = received
    proposal, backend, entry = _run(machine, VALID, event, DATA)
    assert isinstance(proposal, Proposal)
    ((_, payload),) = backend.calls
    assert payload == canonical_json({"record": event, "data": DATA})
    output = canonical_json({"proposal": "capa", "rationale": "repeated failure"})
    assert entry.action == "agent_proposal"
    assert entry.params == (("input", payload), ("input_sha256", _sha(payload)), ("output", output), ("output_sha256", _sha(output)))
    assert proposal.input_sha256 == _sha(payload) and proposal.trail_seq == entry.seq


@pytest.mark.req("CA-r", "ISO-4.2.5")
@pytest.mark.parametrize("answer", ["not json", "[1, 2]", '{"proposal": "capa"}', ""])
def test_a_rejected_output_keeps_its_input_first(received, answer):
    machine, event = received
    error, backend, entry = _run(machine, answer, event, DATA)
    assert isinstance(error, AgentRunError) and error.code == "invalid_output"
    ((_, payload),) = backend.calls
    assert (entry.action, entry.reason) == ("agent_output_rejected", "invalid_output")
    assert entry.params == (("input", payload), ("input_sha256", _sha(payload)), ("raw_output", answer))


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_a_backend_failure_keeps_its_input(received):
    machine, event = received
    error, backend, entry = _run(machine, RuntimeError("backend down"), event, DATA)
    assert isinstance(error, AgentRunError) and error.code == "backend_error"
    ((_, payload),) = backend.calls
    assert (entry.action, entry.reason) == ("agent_run_failed", "backend_error")
    assert entry.params == (("input", payload), ("input_sha256", _sha(payload)))


@pytest.mark.req("CA-r")
def test_an_input_that_cannot_be_serialized_keeps_nothing(received):
    machine, event = received
    error, backend, entry = _run(machine, VALID, event, {"value": object()})
    assert isinstance(error, AgentRunError) and error.code == "invalid_input"
    assert backend.calls == []
    assert (entry.action, entry.reason, entry.params) == ("agent_run_failed", "invalid_input", ())


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_each_run_keeps_its_own_input(received, identities):
    # Two runs on different records and data: each entry keeps the input of its own run.
    machine, event = received
    capa = open_capa(machine, identities, event_id="E-2")
    _, first_backend, first = _run(machine, VALID, event, {"n": 1})
    _, second_backend, second = _run(machine, "not json", capa, {"n": 2})
    assert dict(first.params)["input"] == first_backend.calls[0][1]
    assert dict(second.params)["input"] == second_backend.calls[0][1]
    assert dict(first.params)["input"] != dict(second.params)["input"]
    assert (first.record_kind, second.record_kind) == ("event", "capa")
    assert '"n":2' in dict(second.params)["input"] and capa.id in dict(second.params)["input"]


# ---- protection and storage ----------------------------------------------------------------------

@pytest.mark.req("FDA-11", "CA-r")
def test_the_input_is_covered_by_the_entry_hash(received):
    machine, event = received
    _, _, entry = _run(machine, VALID, event, DATA)
    entries = machine.trail.entries
    altered = replace(entry, params=tuple((k, v + " " if k == "input" else v) for k, v in entry.params))
    check = verify_chain(entries[:-1] + (altered,))
    assert not check.ok and check.first_bad_seq == entry.seq
    assert machine.trail.verify().ok


@pytest.mark.req("ISO-4.2.5", "CA-r")
def test_inputs_survive_a_store_round_trip(received, users, tmp_path):
    machine, event = received
    _run(machine, VALID, event, DATA)
    _run(machine, "not json", event, {"n": 1})
    _run(machine, RuntimeError("down"), event, {"n": 2})
    path = tmp_path / "store.sqlite3"
    CapaStore(path).save(machine)
    loaded = CapaStore(path).load(users, lambda: datetime(2027, 1, 1, tzinfo=timezone.utc))
    assert loaded.trail.entries == machine.trail.entries
    inputs = [dict(e.params)["input"] for e in loaded.trail.entries if e.actor_kind == "agent"]
    assert len(inputs) == 3 and all(_sha(text) == dict(e.params)["input_sha256"] for text, e in zip(inputs, [e for e in loaded.trail.entries if e.actor_kind == "agent"]))


# ---- runner rules the spec-time sweep found untested (agent entry point rules, unchanged) ----------

@pytest.mark.req("CA-r", "ISO-4.2.5")
@pytest.mark.parametrize("answer", [VALID.encode("utf-8"), None, 7, ["x"]])
def test_an_answer_that_is_not_text_is_rejected_with_its_input(received, answer):
    # Valid JSON as bytes is still not text: never a proposal; no raw output is kept.
    machine, event = received
    error, backend, entry = _run(machine, answer, event, DATA)
    assert isinstance(error, AgentRunError) and error.code == "invalid_output"
    ((_, payload),) = backend.calls
    assert (entry.action, entry.reason) == ("agent_output_rejected", "invalid_output")
    assert entry.params == (("input", payload), ("input_sha256", _sha(payload)), ("raw_output", None))


@pytest.mark.req("ISO-4.1.6")
@pytest.mark.parametrize("key", ["alpha", "zeta", "Triage", "triage "])
def test_a_config_key_other_than_its_agent_name_is_refused(key):
    from capa.agent_config import AgentConfigError

    with pytest.raises(AgentConfigError):
        AgentRunner({key: CONFIG}, FakeBackend({}), AuditTrail(), lambda: None, {key: _validator})
