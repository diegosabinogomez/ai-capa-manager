"""Key test (spec 2026-11-21-triage-agent): Loop 8 gaps 2-4 and context validators.

Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from capa.agent_config import AgentConfig, AgentConfigError, load_agent_configs
from capa.agent_runner import AgentInput, AgentRunError, AgentRunner
from capa.audit_trail import AuditTrail
from capa.fake_agent import FakeBackend
from capa.model import AgentActor, EventState, QualityEventRecord

PROMPT = "Entry point test prompt.\n"
CONFIG = AgentConfig(
    name="triage",
    model_id="claude-opus-5-5",
    prompt_version="1",
    prompt_sha256=hashlib.sha256(PROMPT.encode("utf-8")).hexdigest(),
    max_tokens=1000,
    prompt_text=PROMPT,
)
EVENT = QualityEventRecord("EV-100", "maude_report", EventState.TRIAGE_REVIEW, None, None)
ANSWER = json.dumps({"proposal": "capa"})


def clock():
    return datetime(2026, 11, 21, 12, 0, tzinfo=timezone.utc)


def accept(output):
    return None


def make_runner(context_validators=None, answer=ANSWER):
    trail = AuditTrail()
    backend = FakeBackend({"triage": answer})
    runner = AgentRunner(
        {"triage": CONFIG}, backend, trail, clock, {"triage": accept},
        context_validators=context_validators,
    )
    return runner, trail, backend


@pytest.mark.req("CA-r")
def test_invalid_input_leaves_one_failed_entry_and_no_call():
    runner, trail, backend = make_runner()
    with pytest.raises(AgentRunError) as caught:
        runner.run_agent("triage", AgentInput(EVENT, {"value": object()}))
    assert caught.value.code == "invalid_input"
    assert caught.value.__cause__ is None
    assert backend.calls == []
    assert len(trail.entries) == 1
    entry = trail.entries[0]
    assert (entry.action, entry.reason, entry.params) == ("agent_run_failed", "invalid_input", ())
    assert entry.actor_kind == "agent" and entry.record_id == "EV-100"
    assert entry.before_state == entry.after_state == "TRIAGE_REVIEW"
    assert trail.verify().ok


@pytest.mark.req("CA-c", "CA-r")
def test_context_validator_gets_the_output_and_the_input():
    seen = []

    def context_check(output, agent_input):
        seen.append((dict(output), agent_input))

    runner, trail, _ = make_runner({"triage": context_check})
    agent_input = AgentInput(EVENT, {"value": 1})
    proposal = runner.run_agent("triage", agent_input)
    assert seen == [({"proposal": "capa"}, agent_input)]
    assert proposal.status == "agent_proposal"
    assert [entry.action for entry in trail.entries] == ["agent_proposal"]


@pytest.mark.req("CA-c", "CA-r")
@pytest.mark.parametrize("error", [ValueError("no"), KeyError("x"), RuntimeError("boom")])
def test_context_rejection_leaves_one_rejected_entry(error):
    def context_check(output, agent_input):
        raise error

    runner, trail, backend = make_runner({"triage": context_check})
    with pytest.raises(AgentRunError) as caught:
        runner.run_agent("triage", AgentInput(EVENT, {"value": 1}))
    assert caught.value.code == "invalid_output"
    assert caught.value.__cause__ is None
    assert len(backend.calls) == 1
    assert len(trail.entries) == 1
    entry = trail.entries[0]
    assert entry.action == "agent_output_rejected" and entry.reason == "invalid_output"
    assert dict(entry.params)["raw_output"] == ANSWER
    assert "boom" not in json.dumps([list(p) for p in entry.params])
    assert trail.verify().ok


@pytest.mark.req("CA-c")
def test_context_validator_is_not_called_when_the_output_is_invalid():
    calls = []
    runner, trail, _ = make_runner({"triage": lambda output, agent_input: calls.append(1)}, answer="not json")
    with pytest.raises(AgentRunError) as caught:
        runner.run_agent("triage", AgentInput(EVENT, {}))
    assert caught.value.code == "invalid_output"
    assert calls == []
    assert len(trail.entries) == 1


@pytest.mark.req("CA-c")
def test_context_validators_must_name_configured_agents():
    with pytest.raises(ValueError):
        AgentRunner({"triage": CONFIG}, FakeBackend({}), AuditTrail(), clock, {"triage": accept},
                    context_validators={"review": lambda output, agent_input: None})
    runner = AgentRunner({"triage": CONFIG}, FakeBackend({"triage": ANSWER}), AuditTrail(), clock, {"triage": accept})
    assert runner.run_agent("triage", AgentInput(EVENT, {})).status == "agent_proposal"


@pytest.mark.req("ISO-4.1.6")
@pytest.mark.parametrize(
    "table, version",
    [('"../outside"', '"1"'), ('"Triage"', '"1"'), ("triage", '"v1"'), ("triage", '"../1"'), ("triage", "1")],
)
def test_names_and_versions_are_checked_before_any_prompt_is_read(tmp_path, monkeypatch, table, version):
    prompts = tmp_path / "prompts"
    prompts.mkdir()
    config_path = tmp_path / "agents.toml"
    config_path.write_text(
        f"schema_version = 1\n[agents.{table}]\n"
        f'model_id = "claude-opus-5-5"\nprompt_version = {version}\nprompt_sha256 = "{"a" * 64}"\nmax_tokens = 1000\n',
        encoding="utf-8",
    )
    reads = []
    original = Path.read_bytes

    def recording(self):
        reads.append(self)
        return original(self)

    monkeypatch.setattr(Path, "read_bytes", recording)
    with pytest.raises(AgentConfigError):
        load_agent_configs(config_path, prompts)
    assert [path for path in reads if path != config_path] == []


@pytest.mark.req("FDA-11")
@pytest.mark.parametrize("name", [123, None, b"triage", ["triage"]])
def test_agent_name_that_is_not_text_is_a_value_error(name):
    trail = AuditTrail()
    with pytest.raises(ValueError) as caught:
        trail.append_agent(
            timestamp=clock(), agent=AgentActor(name, "claude-opus-5-5", "1"), prompt_sha256="a" * 64,
            record_kind="event", record_id="EV-100", action="agent_proposal", state="TRIAGE_REVIEW",
            reason="", params=(),
        )
    assert not isinstance(caught.value, TypeError)
    assert trail.entries == ()
