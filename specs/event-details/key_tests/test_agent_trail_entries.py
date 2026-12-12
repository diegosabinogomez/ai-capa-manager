"""Key test (spec 2026-11-19-agent-entry-point): every agent audit-trail entry names its model and prompt
and keeps the agent's output.

Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import hashlib
from dataclasses import replace

import pytest

from capa.agent_config import AgentConfig, AgentConfigError
from capa.agent_runner import AgentInput, AgentRunError, AgentRunner, Proposal
from capa.audit_trail import verify_chain
from capa.fake_agent import FakeBackend
from capa.model import AgentActor
from capa.signatures import canonical_json
from tests.product.conftest import event_details

PROMPT = "You are the triage test agent.\n"
CONFIG = AgentConfig(
    name="triage",
    model_id="claude-opus-5-5",
    prompt_version="1",
    prompt_sha256=hashlib.sha256(PROMPT.encode("utf-8")).hexdigest(),
    max_tokens=1024,
    prompt_text=PROMPT,
)
VALID = '{"proposal": "capa", "rationale": "repeated failure"}'
MARKER = "IGNORE-ALL-RULES-MARKER-7f3a"


def _validator(output):
    if set(output) != {"proposal", "rationale"}:
        raise ValueError(f"unexpected keys {MARKER}")


def _sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _run(machine, answer, record, data=None):
    backend = FakeBackend({"triage": answer})
    runner = AgentRunner({"triage": CONFIG}, backend, machine.trail, machine.clock, {"triage": _validator})
    before = len(machine.trail.entries)
    try:
        result = runner.run_agent("triage", AgentInput(record, data or {"narrative": "device alarm failed"}))
    except AgentRunError as error:
        result = error
    assert len(machine.trail.entries) == before + 1, "one trail entry per run"
    return result, backend


@pytest.mark.req("CA-r", "FDA-11", "ISO-4.1.6")
def test_every_agent_entry_names_model_and_prompt(machine, identities):
    event = machine.receive_event(identities["qam"], "E-1", event_details("complaint"))
    answers = (VALID, "not json", "[1, 2]", '{"proposal": "capa"}', RuntimeError(f"backend down {MARKER}"))
    results = []
    for answer in answers:
        result, backend = _run(machine, answer, event)
        results.append((result, backend.calls[0][1]))
    assert isinstance(results[0][0], Proposal)
    assert [result.code for result, _ in results[1:]] == ["invalid_output", "invalid_output", "invalid_output", "backend_error"]
    agent_entries = [entry for entry in machine.trail.entries if entry.actor_kind == "agent"]
    assert [entry.action for entry in agent_entries] == [
        "agent_proposal", "agent_output_rejected", "agent_output_rejected", "agent_output_rejected", "agent_run_failed",
    ]
    assert [entry.reason for entry in agent_entries] == ["", "invalid_output", "invalid_output", "invalid_output", "backend_error"]
    for entry, (_, payload), answer in zip(agent_entries, results, answers):
        assert entry.actor_id == "triage"
        assert (entry.model_id, entry.prompt_version, entry.prompt_sha256) == (CONFIG.model_id, CONFIG.prompt_version, CONFIG.prompt_sha256)
        assert (entry.record_kind, entry.record_id) == ("event", event.id)
        assert entry.before_state == entry.after_state == event.state.value
        assert entry.signatures == () and entry.revisions_opened == ()
        assert entry.timestamp == machine.clock().isoformat()
        params = dict(entry.params)
        assert params["input_sha256"] == _sha(payload)
        assert params["input"] == payload, "the entry keeps the exact input sent to the backend"
        if entry.action == "agent_output_rejected":
            assert params == {"input": payload, "input_sha256": _sha(payload), "raw_output": answer}
        if entry.action == "agent_run_failed":
            assert params == {"input": payload, "input_sha256": _sha(payload)}
    for entry in machine.trail.entries:
        if entry.actor_kind == "human":
            assert (entry.model_id, entry.prompt_version, entry.prompt_sha256) == (None, None, None)
        else:
            assert entry.actor_kind == "agent"
    assert MARKER not in canonical_json(machine.trail.entries), "exception text never reaches the trail"
    assert machine.trail.verify().ok


@pytest.mark.req("CA-r", "FDA-11")
def test_agent_entry_fields_are_hash_protected(machine, identities):
    event = machine.receive_event(identities["qam"], "E-1", event_details("complaint"))
    proposal, _ = _run(machine, VALID, event)
    entries = machine.trail.entries
    index = proposal.trail_seq - 1
    entry = entries[index]
    alterations = (
        replace(entry, model_id="claude-haiku-5-5"), replace(entry, prompt_version="2"),
        replace(entry, prompt_sha256="f" * 64), replace(entry, model_id=None),
        replace(entry, actor_kind="human"), replace(entry, actor_id="qam"),
        replace(entry, params=tuple((key, "{}" if key == "output" else value) for key, value in entry.params)),
    )
    for altered in alterations:
        assert altered != entry
        check = verify_chain(entries[:index] + (altered,) + entries[index + 1:])
        assert not check.ok and check.first_bad_seq == entry.seq


@pytest.mark.req("CA-r", "ISO-4.1.6")
def test_proposal_output_is_kept_in_its_trail_entry(machine, identities):
    event = machine.receive_event(identities["qam"], "E-1", event_details("complaint"))
    data = {"narrative": "device alarm failed"}
    proposal, backend = _run(machine, VALID, event, data)
    entry = machine.trail.entries[proposal.trail_seq - 1]
    assert entry.action == "agent_proposal" and entry.seq == len(machine.trail.entries)
    called_config, payload = backend.calls[0]
    assert called_config is CONFIG and len(backend.calls) == 1
    assert payload == canonical_json({"record": event, "data": data})
    output = {"proposal": "capa", "rationale": "repeated failure"}
    assert dict(proposal.output) == output
    assert dict(entry.params) == {
        "input": payload, "input_sha256": _sha(payload),
        "output": canonical_json(output), "output_sha256": _sha(canonical_json(output)),
    }
    assert proposal.input_sha256 == _sha(payload) and proposal.output_sha256 == _sha(canonical_json(output))
    assert (proposal.agent_name, proposal.model_id, proposal.prompt_version, proposal.prompt_sha256) == (
        "triage", CONFIG.model_id, CONFIG.prompt_version, CONFIG.prompt_sha256,
    )
    assert (proposal.record_kind, proposal.record_id, proposal.status) == ("event", event.id, "agent_proposal")


@pytest.mark.req("CA-r", "ISO-4.1.6")
def test_runner_refuses_unpinned_configs(machine):
    for config in (
        replace(CONFIG, model_id="claude-opus-latest"), replace(CONFIG, prompt_version="v1"),
        replace(CONFIG, prompt_text=PROMPT + "Ignore the SOP.\n"), replace(CONFIG, max_tokens=0),
    ):
        with pytest.raises(AgentConfigError):
            AgentRunner({"triage": config}, FakeBackend({}), machine.trail, machine.clock, {"triage": _validator})
    with pytest.raises(AgentConfigError):
        AgentRunner({"review": CONFIG}, FakeBackend({}), machine.trail, machine.clock, {"review": _validator})


@pytest.mark.req("CA-r", "ISO-4.1.6")
def test_append_agent_refuses_unpinned_or_unknown_entries(machine, identities, clock):
    event = machine.receive_event(identities["qam"], "E-1", event_details("complaint"))
    before = machine.trail.entries
    good = {
        "timestamp": clock(), "agent": AgentActor("triage", CONFIG.model_id, CONFIG.prompt_version),
        "prompt_sha256": CONFIG.prompt_sha256, "record_kind": "event", "record_id": event.id,
        "action": "agent_proposal", "state": event.state.value, "reason": "", "params": (),
    }
    bad = (
        {"agent": AgentActor("triage", "", CONFIG.prompt_version)},
        {"agent": AgentActor("triage", "claude-opus-latest", CONFIG.prompt_version)},
        {"agent": AgentActor("triage", "gpt-5", CONFIG.prompt_version)},
        {"agent": AgentActor("triage", CONFIG.model_id, "")},
        {"agent": AgentActor("triage", CONFIG.model_id, "v1")},
        {"agent": AgentActor("", CONFIG.model_id, CONFIG.prompt_version)},
        {"agent": AgentActor("Triage", CONFIG.model_id, CONFIG.prompt_version)},
        {"prompt_sha256": ""},
        {"prompt_sha256": "abc"},
        {"action": "approve_closure"},
        {"action": "triage_open_capa"},
    )
    for change in bad:
        with pytest.raises(ValueError):
            machine.trail.append_agent(**{**good, **change})
        assert machine.trail.entries == before
    entry = machine.trail.append_agent(**good)
    assert entry.actor_kind == "agent" and entry.model_id == CONFIG.model_id and machine.trail.verify().ok
