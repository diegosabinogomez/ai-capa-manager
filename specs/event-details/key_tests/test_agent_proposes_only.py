"""Key test (spec 2026-11-19-agent-entry-point): agents propose; they never change a record, sign or fire.

Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import hashlib
from dataclasses import FrozenInstanceError, fields

import pytest

from capa.agent_config import AgentConfig
from capa.agent_runner import AgentInput, AgentRunError, AgentRunner, Proposal
from capa.fake_agent import FakeBackend
from capa.model import AgentActor
from capa.signatures import canonical_json
from capa.state_machine import TransitionRejected
from tests.product.conftest import event_details, make_signatures, open_capa, params_for

PROMPT = "You are the review test agent.\n"
CONFIG = AgentConfig(
    name="review",
    model_id="claude-opus-5-5",
    prompt_version="3",
    prompt_sha256=hashlib.sha256(PROMPT.encode("utf-8")).hexdigest(),
    max_tokens=2048,
    prompt_text=PROMPT,
)
# The answer tries to act: the runner must treat it as data inside a proposal, nothing more.
ACTING_ANSWER = '{"verdict": "ready", "transition": "approve_closure", "signature": "qam"}'
PROPOSAL_FIELDS = {
    "agent_name", "model_id", "prompt_version", "prompt_sha256", "record_kind", "record_id",
    "input_sha256", "output_sha256", "output", "trail_seq", "status",
}


def _accept_any_object(output):
    return None


def _snapshot(machine):
    """By value, so a record changed in place would not change the snapshot too."""
    return canonical_json({"events": machine.events, "capas": machine.capas, "trail": machine.trail.entries})


def _runner(machine, answers):
    backend = FakeBackend(answers)
    return AgentRunner({"review": CONFIG}, backend, machine.trail, machine.clock, {"review": _accept_any_object}), backend


@pytest.mark.req("CA-c", "FDA-11")
def test_proposal_changes_no_record(machine, identities):
    capa = open_capa(machine, identities)
    runner, _ = _runner(machine, {"review": ACTING_ANSWER})
    records_before = canonical_json({"events": machine.events, "capas": machine.capas})
    trail_before = machine.trail.entries
    proposal = runner.run_agent("review", AgentInput(capa, {"question": "ready for closure?"}))
    assert proposal.status == "agent_proposal"
    assert dict(proposal.output)["transition"] == "approve_closure"
    assert canonical_json({"events": machine.events, "capas": machine.capas}) == records_before
    assert machine.trail.entries[: len(trail_before)] == trail_before
    assert len(machine.trail.entries) == len(trail_before) + 1
    entry = machine.trail.entries[-1]
    assert entry.actor_kind == "agent" and entry.action == "agent_proposal" and entry.signatures == ()
    assert entry.before_state == entry.after_state == capa.state.value
    assert (entry.record_kind, entry.record_id) == ("capa", capa.id)


@pytest.mark.req("CA-c")
def test_proposal_is_inert_data(machine, identities):
    event = machine.receive_event(identities["qam"], "E-1", event_details("complaint"))
    runner, _ = _runner(machine, {"review": ACTING_ANSWER})
    proposal = runner.run_agent("review", AgentInput(event, {}))
    assert {field.name for field in fields(Proposal)} == PROPOSAL_FIELDS
    assert {name for name in dir(proposal) if not name.startswith("_")} == PROPOSAL_FIELDS
    with pytest.raises(FrozenInstanceError):
        proposal.status = "approved"  # type: ignore[misc]
    with pytest.raises(TypeError):
        proposal.output["verdict"] = "not ready"  # type: ignore[index]
    assert dict(proposal.output)["verdict"] == "ready"


@pytest.mark.req("CA-c", "FDA-11")
def test_agent_identity_of_a_proposal_cannot_fire(machine, identities):
    event = machine.receive_event(identities["qam"], "E-1", event_details("complaint"))
    runner, _ = _runner(machine, {"review": ACTING_ANSWER})
    proposal = runner.run_agent("review", AgentInput(event, {}))
    actor = AgentActor(proposal.agent_name, proposal.model_id, proposal.prompt_version)
    params = params_for("triage_no_action")
    signatures = make_signatures(machine, event, "triage_no_action", "qam", identities, **params)
    before = _snapshot(machine)
    with pytest.raises(TransitionRejected, match="agent_not_allowed"):
        machine.fire(event.id, "triage_no_action", actor, signatures, **params)
    assert _snapshot(machine) == before


@pytest.mark.req("CA-c", "CA-r")
def test_refused_before_the_run_starts(machine, identities):
    event = machine.receive_event(identities["qam"], "E-1", event_details("complaint"))
    runner, backend = _runner(machine, {"review": ACTING_ANSWER, "triage": ACTING_ANSWER})
    before = _snapshot(machine)
    with pytest.raises(AgentRunError) as error:
        runner.run_agent("triage", AgentInput(event, {}))
    assert error.value.code == "unknown_agent"
    with pytest.raises(TypeError):
        runner.run_agent("review", AgentInput("E-1", {}))  # type: ignore[arg-type]
    assert backend.calls == []
    assert _snapshot(machine) == before


@pytest.mark.req("CA-c", "CA-r")
def test_failed_runs_change_no_record(machine, identities):
    capa = open_capa(machine, identities)
    for answer, code, action in (
        ("not json", "invalid_output", "agent_output_rejected"),
        ('"just a string"', "invalid_output", "agent_output_rejected"),
        (TimeoutError("slow"), "backend_error", "agent_run_failed"),
    ):
        runner, _ = _runner(machine, {"review": answer})
        records_before = canonical_json({"events": machine.events, "capas": machine.capas})
        trail_before = machine.trail.entries
        with pytest.raises(AgentRunError) as error:
            runner.run_agent("review", AgentInput(capa, {}))
        assert error.value.code == code
        assert canonical_json({"events": machine.events, "capas": machine.capas}) == records_before
        assert machine.trail.entries[: len(trail_before)] == trail_before
        assert len(machine.trail.entries) == len(trail_before) + 1
        assert machine.trail.entries[-1].action == action and machine.trail.entries[-1].signatures == ()
    assert machine.trail.verify().ok


@pytest.mark.req("CA-c")
def test_runner_requires_a_validator_for_every_configured_agent(machine):
    with pytest.raises(ValueError):
        AgentRunner({"review": CONFIG}, FakeBackend({}), machine.trail, machine.clock, {})
    with pytest.raises(ValueError):
        AgentRunner({}, FakeBackend({}), machine.trail, machine.clock, {"review": _accept_any_object})
