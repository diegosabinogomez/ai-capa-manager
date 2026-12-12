"""The one-use confirmation gate for live agent proposals."""

from __future__ import annotations

import hashlib
import os
import secrets
import threading
from dataclasses import dataclass
from types import MappingProxyType

from capa.agent_config import load_pinned_agent_configs
from capa.agent_runner import AgentRunError, AgentRunner, Proposal
from capa.demo_users import DEMO_USERS
from capa.rca import check_rca_against_input, rca_output_schema, validate_rca_output
from capa.review import check_review_against_input, review_output_schema, validate_review_output
from capa.review_gaps import load_gap_catalogue
from capa.signatures import canonical_json
from capa.store import CapaStore
from capa.triage import check_triage_v2_against_input, schema_v2_as_dict, validate_triage_output_v2
from capa import agent_inputs


AGENT_STATES = MappingProxyType({"triage": "TRIAGE_REVIEW", "rca": "INVESTIGATION", "review": "CLOSURE_REVIEW"})
BUILDERS = MappingProxyType({"triage": agent_inputs.triage_input, "rca": agent_inputs.rca_input, "review": agent_inputs.review_input})
VALIDATORS = MappingProxyType({
    "triage": (validate_triage_output_v2, check_triage_v2_against_input),
    "rca": (validate_rca_output, check_rca_against_input),
    "review": (validate_review_output, check_review_against_input),
})
COST_ESTIMATE_USD = MappingProxyType({"triage": "0.05", "rca": "0.15", "review": "0.13"})

_open_tokens: set[str] = set()
_token_lock = threading.Lock()


class LiveCallError(Exception):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class Confirmation:
    agent: str
    record_id: str
    state: str
    input_sha256: str
    input_chars: int
    token: str


def key_present() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def _payload(agent_input) -> str:
    return canonical_json({"record": agent_input.record, "data": agent_input.data})


def prepare(machine, agent: str, record_id: str) -> Confirmation:
    if not key_present():
        raise LiveCallError("no_api_key")
    if agent not in AGENT_STATES:
        raise LiveCallError("unknown_agent")
    try:
        agent_input = BUILDERS[agent](machine, record_id)
    except agent_inputs.AgentInputError as error:
        raise LiveCallError(error.code, error.detail) from None
    payload = _payload(agent_input)
    token = secrets.token_urlsafe()
    with _token_lock:
        _open_tokens.add(token)
    return Confirmation(agent, record_id, agent_input.record.state.value,
                        hashlib.sha256(payload.encode("utf-8")).hexdigest(), len(payload), token)


def call(path, clock, confirmation: Confirmation) -> Proposal:
    if not key_present():
        raise LiveCallError("no_api_key")
    with _token_lock:
        if confirmation.token not in _open_tokens:
            raise LiveCallError("confirmation_used")
        _open_tokens.remove(confirmation.token)
    if confirmation.agent not in AGENT_STATES:
        raise LiveCallError("confirmation_stale")
    machine = CapaStore(path).load(DEMO_USERS, clock)
    try:
        agent_input = BUILDERS[confirmation.agent](machine, confirmation.record_id)
    except agent_inputs.AgentInputError:
        raise LiveCallError("confirmation_stale") from None
    payload = _payload(agent_input)
    if (agent_input.record.state.value != confirmation.state
            or hashlib.sha256(payload.encode("utf-8")).hexdigest() != confirmation.input_sha256):
        raise LiveCallError("confirmation_stale")
    config = load_pinned_agent_configs()[confirmation.agent]
    validator, context_validator = VALIDATORS[confirmation.agent]
    runner = AgentRunner({confirmation.agent: config}, make_backend(), machine.trail, clock,
                         {confirmation.agent: validator},
                         context_validators={confirmation.agent: context_validator})
    try:
        proposal = runner.run_agent(confirmation.agent, agent_input)
    except AgentRunError as error:
        CapaStore(path).save(machine)
        raise LiveCallError(error.code) from None
    CapaStore(path).save(machine)
    return proposal


def make_backend():
    from backends.anthropic_backend import AnthropicBackend, make_client
    return AnthropicBackend(make_client(), {
        "triage": schema_v2_as_dict(), "rca": rca_output_schema(),
        "review": review_output_schema(load_gap_catalogue()),
    })
