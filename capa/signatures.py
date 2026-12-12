"""Identity boundary and transition-bound electronic signatures."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, is_dataclass
from datetime import datetime
from typing import Protocol

from capa.model import CapaRecord, Meaning, QualityEventRecord, Role, User


@dataclass(frozen=True)
class Signature:
    signer_id: str
    role: Role
    meaning: Meaning
    timestamp: datetime
    comment: str
    record_hash: str


class Identity(Protocol):
    def who_is_signing(self) -> User: ...


@dataclass(frozen=True)
class SimulatedIdentity:
    user: User

    def who_is_signing(self) -> User:
        return self.user


def sign(
    identity: Identity,
    role: Role,
    meaning: Meaning,
    record_hash: str,
    clock: callable,
    comment: str = "",
) -> Signature:
    return Signature(identity.who_is_signing().id, role, meaning, clock(), comment, record_hash)


def _primitive(value: object) -> object:
    if isinstance(value, datetime):
        return value.isoformat()
    if hasattr(value, "value"):
        return value.value  # type: ignore[union-attr]
    if isinstance(value, dict):
        return {str(key): _primitive(item) for key, item in value.items()}
    if is_dataclass(value):
        return {key: _primitive(item) for key, item in asdict(value).items()}
    if isinstance(value, tuple):
        return [_primitive(item) for item in value]
    if isinstance(value, frozenset):
        return sorted(_primitive(item) for item in value)
    return value


def canonical_json(value: object) -> str:
    return json.dumps(_primitive(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _current_revisions(record: CapaRecord) -> tuple[dict[str, object], ...]:
    current = []
    for section in record_section_order(record):
        revision = max((r for r in record.revisions if r.section == section), key=lambda r: r.number)
        current.append({
            "section": section.value,
            "number": revision.number,
            "status": revision.status.value,
            "content_sha256": hashlib.sha256(revision.content.encode("utf-8")).hexdigest(),
        })
    return tuple(current)


def record_section_order(record: CapaRecord) -> tuple:
    from capa.model import Section

    return tuple(Section)


def signed_payload_hash(record: object, transition: str, params: dict[str, object]) -> str:
    data: dict[str, object] = {
        "record_kind": "capa" if isinstance(record, CapaRecord) else "event",
        "record_id": record.id,  # type: ignore[attr-defined]
        "state": record.state.value,  # type: ignore[attr-defined]
        "risk_class": record.risk_class.value if record.risk_class is not None else None,  # type: ignore[attr-defined]
        "owner_id": record.owner_id if isinstance(record, CapaRecord) else None,
        "section_authors": record.section_authors if isinstance(record, CapaRecord) else (),
        "current_revisions": _current_revisions(record) if isinstance(record, CapaRecord) else (),
        "event_details_sha256": hashlib.sha256(record.details.encode("utf-8")).hexdigest() if isinstance(record, QualityEventRecord) else None,
        "transition": transition,
        "params": params,
    }
    return hashlib.sha256(canonical_json(data).encode()).hexdigest()
