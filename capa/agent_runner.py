"""Single entry point for read-only agent proposals."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType
from typing import Protocol

from capa.agent_config import AgentConfig, AgentConfigError, validate_agent_config
from capa.audit_trail import AuditTrail
from capa.model import AgentActor, CapaRecord, QualityEventRecord
from capa.signatures import canonical_json


class AgentBackend(Protocol):
    def complete(self, config: AgentConfig, payload: str) -> str: ...


@dataclass(frozen=True)
class AgentInput:
    record: QualityEventRecord | CapaRecord
    data: Mapping[str, object]


@dataclass(frozen=True)
class Proposal:
    agent_name: str
    model_id: str
    prompt_version: str
    prompt_sha256: str
    record_kind: str
    record_id: str
    input_sha256: str
    output_sha256: str
    output: Mapping[str, object]
    trail_seq: int
    status: str = "agent_proposal"


class AgentRunError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class AgentRunner:
    def __init__(
        self,
        configs: Mapping[str, AgentConfig],
        backend: AgentBackend,
        trail: AuditTrail,
        clock: Callable[[], datetime],
        validators: Mapping[str, Callable[[Mapping[str, object]], None]],
        context_validators: Mapping[str, Callable[[Mapping[str, object], AgentInput], None]] | None = None,
    ) -> None:
        for name, config in configs.items():
            validate_agent_config(config)
            if name != config.name:
                raise AgentConfigError("configuration key does not match agent name")
        if set(configs) != set(validators):
            raise ValueError("each agent needs one validator")
        if context_validators is not None and not set(context_validators).issubset(configs):
            raise ValueError("context validator names an unknown agent")
        self.configs = dict(configs)
        self.backend = backend
        self.trail = trail
        self.clock = clock
        self.validators = dict(validators)
        self.context_validators = dict(context_validators or {})

    def run_agent(self, name: str, agent_input: AgentInput) -> Proposal:
        if name not in self.configs:
            raise AgentRunError("unknown_agent")
        if isinstance(agent_input.record, CapaRecord):
            record_kind = "capa"
        elif isinstance(agent_input.record, QualityEventRecord):
            record_kind = "event"
        else:
            raise TypeError("agent input record must be a CAPA or quality event")

        config = self.configs[name]
        agent = AgentActor(config.name, config.model_id, config.prompt_version)
        entry_values = {
            "agent": agent,
            "prompt_sha256": config.prompt_sha256,
            "record_kind": record_kind,
            "record_id": agent_input.record.id,
            "state": agent_input.record.state.value,
        }
        try:
            payload = canonical_json({"record": agent_input.record, "data": agent_input.data})
            input_sha256 = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        except Exception:
            self.trail.append_agent(
                timestamp=self.clock(), action="agent_run_failed", reason="invalid_input", params=(), **entry_values,
            )
            raise AgentRunError("invalid_input") from None

        try:
            answer = self.backend.complete(config, payload)
        except Exception:
            self.trail.append_agent(
                timestamp=self.clock(), action="agent_run_failed", reason="backend_error",
                params=(("input", payload), ("input_sha256", input_sha256)), **entry_values,
            )
            raise AgentRunError("backend_error") from None

        try:
            if not isinstance(answer, str):
                raise ValueError("agent answer is not text")
            output = json.loads(answer)
            if not isinstance(output, dict):
                raise ValueError("agent answer is not an object")
            self.validators[name](output)
            if name in self.context_validators:
                self.context_validators[name](output, agent_input)
        except Exception:
            self.trail.append_agent(
                timestamp=self.clock(), action="agent_output_rejected", reason="invalid_output",
                params=(("input", payload), ("input_sha256", input_sha256), ("raw_output", answer if isinstance(answer, str) else None)),
                **entry_values,
            )
            raise AgentRunError("invalid_output") from None

        output_json = canonical_json(output)
        output_sha256 = hashlib.sha256(output_json.encode("utf-8")).hexdigest()
        entry = self.trail.append_agent(
            timestamp=self.clock(), action="agent_proposal", reason="",
            params=(
                ("input", payload),
                ("input_sha256", input_sha256),
                ("output", output_json),
                ("output_sha256", output_sha256),
            ),
            **entry_values,
        )
        return Proposal(
            config.name, config.model_id, config.prompt_version, config.prompt_sha256,
            record_kind, agent_input.record.id, input_sha256, output_sha256,
            MappingProxyType(output), entry.seq,
        )
