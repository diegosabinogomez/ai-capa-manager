"""Store-backed operations used by the offline demonstration UI."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Mapping, Sequence

from capa.demo_users import DEMO_USERS
from capa.model import CapaRecord, Meaning, QualityEventRecord, RevisionStatus, Role, SECTION_STATES
from capa.signatures import SimulatedIdentity, sign, signed_payload_hash
from capa.state_machine import TRANSITIONS, StateMachine, TransitionRejected
from capa.store import CapaStore


DEFAULT_DB = Path("data/ui-demo.sqlite3")


def db_path() -> Path:
    return Path(os.environ["CAPA_UI_DB"]) if "CAPA_UI_DB" in os.environ else DEFAULT_DB


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class UiError(Exception):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


def load(path: Path, clock) -> StateMachine:
    return CapaStore(path).load(DEMO_USERS, clock)


def _save(path: Path, machine) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    CapaStore(path).save(machine)


def next_event_id(machine) -> str:
    values = [int(record_id[3:]) for record_id in machine.events if re.fullmatch(r"QE-[0-9]{4}", record_id)]
    return f"QE-{(max(values) + 1 if values else 1):04d}"


def _user(user_id: str) -> None:
    if user_id not in DEMO_USERS:
        raise UiError("unknown_user")


def receive(path: Path, clock, user_id: str, details: Mapping) -> QualityEventRecord:
    _user(user_id)
    machine = load(path, clock)
    try:
        record = machine.receive_event(SimulatedIdentity(DEMO_USERS[user_id]), next_event_id(machine), details)
    except TransitionRejected as error:
        raise UiError(error.code, error.detail) from None
    _save(path, machine)
    return record


def save_draft(path: Path, clock, capa_id: str, user_id: str, content: Mapping, reason: str) -> CapaRecord:
    _user(user_id)
    machine = load(path, clock)
    try:
        record = machine.save_section_content(capa_id, SimulatedIdentity(DEMO_USERS[user_id]), content, reason)
    except TransitionRejected as error:
        raise UiError(error.code, error.detail) from None
    _save(path, machine)
    return record


@dataclass(frozen=True)
class SignatureSlot:
    role: Role
    meaning: Meaning
    signer_id: str | None
    comment_required: bool


def _record(machine: StateMachine, record_id: str):
    return machine.events.get(record_id) or machine.capas.get(record_id)


def signature_slots(path: Path, clock, record_id: str, transition: str, actor_id: str, params: Mapping) -> tuple[SignatureSlot, ...]:
    _user(actor_id)
    machine = load(path, clock)
    record = _record(machine, record_id)
    if record is None:
        raise UiError("missing_record")
    spec = next((item for item in TRANSITIONS if item.name == transition), None)
    if spec is None or record.state not in spec.from_states:
        raise UiError("forbidden_transition")
    if not spec.required_signatures:
        return ()
    try:
        expected = machine._expected_signatures(record, transition, DEMO_USERS[actor_id], (), dict(params))
    except (KeyError, AssertionError, StopIteration) as error:
        raise UiError("forbidden_transition") from error
    return tuple(SignatureSlot(role, meaning, None if signer == "__missing_hoq__" else signer, comment is not None)
                 for signer, role, meaning, comment in expected)


def fire_signed(path: Path, clock, record_id: str, transition: str, actor_id: str, signer_ids: Sequence[str], params: Mapping, comment: str = "") -> QualityEventRecord | CapaRecord:
    _user(actor_id)
    for signer_id in signer_ids:
        _user(signer_id)
    machine = load(path, clock)
    record = _record(machine, record_id)
    if record is None:
        try:
            machine.fire(record_id, transition, SimulatedIdentity(DEMO_USERS[actor_id]), (), **dict(params))
        except TransitionRejected as error:
            raise UiError(error.code, error.detail) from None
        raise AssertionError("unreachable")
    slots = signature_slots(path, clock, record_id, transition, actor_id, params)
    if len(signer_ids) != len(slots) or any(slot.signer_id is not None and slot.signer_id != signer_id for slot, signer_id in zip(slots, signer_ids)):
        raise UiError("signers_mismatch")
    signatures = tuple(sign(SimulatedIdentity(DEMO_USERS[signer_id]), slot.role, slot.meaning,
                            signed_payload_hash(record, transition, dict(params)), clock,
                            comment if slot.comment_required else "") for slot, signer_id in zip(slots, signer_ids))
    try:
        result = machine.fire(record_id, transition, SimulatedIdentity(DEMO_USERS[actor_id]), signatures, **dict(params))
    except TransitionRejected as error:
        raise UiError(error.code, error.detail) from None
    _save(path, machine)
    return result


def available_transitions(machine, record_id: str, user_id: str) -> tuple[str, ...]:
    if user_id not in DEMO_USERS:
        return ()
    record = _record(machine, record_id)
    if record is None:
        return ()
    user = DEMO_USERS[user_id]
    return tuple(spec.name for spec in TRANSITIONS if spec.name not in {"cancel", "assign_section_author"}
                 and record.state in spec.from_states and machine._may_fire(spec, record, user))


def who_may_act(machine, record_id: str) -> tuple[tuple[str, str], ...]:
    """List demo users and the actions the state machine currently permits."""
    record = _record(machine, record_id)
    if record is None:
        return ()
    pairs: list[tuple[str, str]] = []
    for user_id in DEMO_USERS:
        if isinstance(record, CapaRecord) and record.state in SECTION_STATES.values():
            section = next(item for item, state in SECTION_STATES.items() if state == record.state)
            current = max((item for item in record.revisions if item.section == section), key=lambda item: item.number)
            author = dict(record.section_authors).get(section, record.owner_id)
            if current.status == RevisionStatus.OPEN and user_id == author:
                pairs.append((user_id, "write_section"))
        pairs.extend((user_id, transition) for transition in available_transitions(machine, record_id, user_id))
    return tuple(pairs)


def waiting_for(machine, user_id: str) -> tuple[tuple[str, tuple[str, ...]], ...]:
    """List each record and the actions its current list gives to one user."""
    waiting = []
    for record_id in tuple(machine.events) + tuple(machine.capas):
        actions = tuple(action for user, action in who_may_act(machine, record_id) if user == user_id)
        if actions:
            waiting.append((record_id, actions))
    return tuple(waiting)
