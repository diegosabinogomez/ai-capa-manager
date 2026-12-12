"""Immutable records used by the CAPA state machine."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from capa.signatures import Signature


class EventState(str, Enum):
    TRIAGE_REVIEW = "TRIAGE_REVIEW"
    CORRECTION_OPEN = "CORRECTION_OPEN"
    EVENT_CLOSED = "EVENT_CLOSED"
    LINKED_TO_CAPA = "LINKED_TO_CAPA"
    CAPA_OPENED = "CAPA_OPENED"


class CapaState(str, Enum):
    PROBLEM_RISK = "PROBLEM_RISK"
    CONTAINMENT = "CONTAINMENT"
    INVESTIGATION = "INVESTIGATION"
    ACTION_PLANNING = "ACTION_PLANNING"
    IMPLEMENTATION = "IMPLEMENTATION"
    EFFECTIVENESS_PENDING = "EFFECTIVENESS_PENDING"
    EFFECTIVENESS_REVIEW = "EFFECTIVENESS_REVIEW"
    CLOSURE_REVIEW = "CLOSURE_REVIEW"
    CLOSURE_APPROVAL = "CLOSURE_APPROVAL"
    CLOSED = "CLOSED"
    CANCELLED = "CANCELLED"


class Section(str, Enum):
    PROBLEM_RISK = "problem_risk"
    CONTAINMENT = "containment"
    INVESTIGATION = "investigation"
    ACTION_PLAN = "action_plan"
    IMPLEMENTATION = "implementation"
    EFFECTIVENESS = "effectiveness"

    @property
    def state(self) -> CapaState:
        return SECTION_STATES[self]


SECTION_STATES: dict[Section, CapaState] = {
    Section.PROBLEM_RISK: CapaState.PROBLEM_RISK,
    Section.CONTAINMENT: CapaState.CONTAINMENT,
    Section.INVESTIGATION: CapaState.INVESTIGATION,
    Section.ACTION_PLAN: CapaState.ACTION_PLANNING,
    Section.IMPLEMENTATION: CapaState.IMPLEMENTATION,
    Section.EFFECTIVENESS: CapaState.EFFECTIVENESS_REVIEW,
}


class RiskClass(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


@dataclass(frozen=True)
class TriageScores:
    rules: str
    potential_severity: int | None
    exposure: str | None
    counted_severity: int | None
    occurrence: int | None
    direct_process: bool | None
    repeat_finding: bool | None


class Role(str, Enum):
    QAM = "QAM"
    HOQ = "HOQ"
    ADMIN = "ADMIN"
    VIEWER = "VIEWER"
    SECTION_AUTHOR = "SECTION_AUTHOR"


class Meaning(str, Enum):
    AUTHORED = "authored"
    APPROVED = "approved"
    REJECTED = "rejected"


class RevisionStatus(str, Enum):
    OPEN = "open"
    SIGNED = "signed"
    RETURNED = "returned"


@dataclass(frozen=True)
class User:
    id: str
    name: str
    roles: frozenset[Role]


@dataclass(frozen=True)
class AgentActor:
    name: str
    model_id: str
    prompt_version: str


@dataclass(frozen=True)
class QualityEventRecord:
    id: str
    source: str
    state: EventState
    risk_class: RiskClass | None
    capa_id: str | None
    details: str = "{}"


@dataclass(frozen=True)
class SectionRevision:
    section: Section
    number: int
    supersedes: int | None
    status: RevisionStatus
    author_id: str | None
    signatures: tuple[Signature, ...]
    content: str = "{}"


@dataclass(frozen=True)
class CapaRecord:
    id: str
    state: CapaState
    risk_class: RiskClass
    qam_id: str
    owner_id: str
    event_ids: tuple[str, ...]
    section_authors: tuple[tuple[Section, str], ...]
    revisions: tuple[SectionRevision, ...]
    closure_rework: Section | None
