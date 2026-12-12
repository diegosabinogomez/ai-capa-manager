"""Append-only, hash-chained audit trail."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import datetime

from capa.agent_config import check_pinned
from capa.model import AgentActor, Section
from capa.signatures import Signature, canonical_json


@dataclass(frozen=True)
class AuditTrailEntry:
    seq: int
    timestamp: str
    actor_id: str
    actor_kind: str
    record_kind: str
    record_id: str
    action: str
    before_state: str | None
    after_state: str
    reason: str
    params: tuple[tuple[str, str | bool | None], ...]
    signatures: tuple[Signature, ...]
    revisions_opened: tuple[tuple[Section, int], ...]
    model_id: str | None
    prompt_version: str | None
    prompt_sha256: str | None
    prev_hash: str
    hash: str


@dataclass(frozen=True)
class ChainCheck:
    ok: bool
    first_bad_seq: int | None


AGENT_ACTIONS = ("agent_proposal", "agent_output_rejected", "agent_run_failed")
_AGENT_NAME = re.compile(r"^[a-z][a-z0-9_]*$")


def _entry_hash(entry: AuditTrailEntry) -> str:
    fields = {name: getattr(entry, name) for name in entry.__dataclass_fields__ if name != "hash"}
    return hashlib.sha256(canonical_json(fields).encode()).hexdigest()


class AuditTrail:
    def __init__(self) -> None:
        self._entries: tuple[AuditTrailEntry, ...] = ()

    @property
    def entries(self) -> tuple[AuditTrailEntry, ...]:
        return self._entries

    def append(
        self,
        *,
        timestamp: datetime,
        actor_id: str,
        record_kind: str,
        record_id: str,
        action: str,
        before_state: str | None,
        after_state: str,
        reason: str,
        params: tuple[tuple[str, str | bool | None], ...],
        signatures: tuple[Signature, ...],
        revisions_opened: tuple[tuple[Section, int], ...],
    ) -> AuditTrailEntry:
        prev_hash = self._entries[-1].hash if self._entries else "0" * 64
        bare = AuditTrailEntry(
            seq=len(self._entries) + 1, timestamp=timestamp.isoformat(), actor_id=actor_id,
            actor_kind="human", record_kind=record_kind, record_id=record_id, action=action,
            before_state=before_state, after_state=after_state, reason=reason, params=params,
            signatures=signatures, revisions_opened=revisions_opened, model_id=None,
            prompt_version=None, prompt_sha256=None, prev_hash=prev_hash, hash="",
        )
        entry = AuditTrailEntry(
            *tuple(getattr(bare, field) for field in bare.__dataclass_fields__ if field != "hash"),
            _entry_hash(bare),
        )
        self._entries += (entry,)
        return entry

    def append_agent(
        self,
        *,
        timestamp: datetime,
        agent: AgentActor,
        prompt_sha256: str,
        record_kind: str,
        record_id: str,
        action: str,
        state: str,
        reason: str,
        params: tuple[tuple[str, str | bool | None], ...],
    ) -> AuditTrailEntry:
        if action not in AGENT_ACTIONS or not isinstance(agent.name, str) or _AGENT_NAME.fullmatch(agent.name) is None:
            raise ValueError("invalid agent audit entry")
        check_pinned(agent.model_id, agent.prompt_version, prompt_sha256)
        prev_hash = self._entries[-1].hash if self._entries else "0" * 64
        bare = AuditTrailEntry(
            seq=len(self._entries) + 1, timestamp=timestamp.isoformat(), actor_id=agent.name,
            actor_kind="agent", record_kind=record_kind, record_id=record_id, action=action,
            before_state=state, after_state=state, reason=reason, params=params,
            signatures=(), revisions_opened=(), model_id=agent.model_id,
            prompt_version=agent.prompt_version, prompt_sha256=prompt_sha256,
            prev_hash=prev_hash, hash="",
        )
        entry = AuditTrailEntry(
            *tuple(getattr(bare, field) for field in bare.__dataclass_fields__ if field != "hash"),
            _entry_hash(bare),
        )
        self._entries += (entry,)
        return entry

    def verify(self) -> ChainCheck:
        return verify_chain(self._entries)


def verify_chain(entries: tuple[AuditTrailEntry, ...]) -> ChainCheck:
    previous = "0" * 64
    for expected_seq, entry in enumerate(entries, 1):
        if entry.seq != expected_seq or entry.prev_hash != previous or entry.hash != _entry_hash(entry):
            return ChainCheck(False, entry.seq)
        previous = entry.hash
    return ChainCheck(True, None)
