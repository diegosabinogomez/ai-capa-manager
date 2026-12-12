"""The deterministic state machine; only registered human identities may fire it."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timezone
import json
from typing import Callable, Mapping

from capa.audit_trail import AuditTrail
from capa.capa_file import CapaFileError, check_section, section_filled
from capa.event_details import EventDetailsError, check_event_details
from capa.guards import DEFAULT_GUARDS, Guard
from capa.model import (
    AgentActor, CapaRecord, CapaState, EventState, Meaning, QualityEventRecord,
    RevisionStatus, RiskClass, Role, SECTION_STATES, Section, SectionRevision, TriageScores, User,
)
from capa.signatures import Identity, Signature, signed_payload_hash
from capa.triage_decision import JUDGEMENT_PARAMS, TriageDecisionError, check_problem_risk_scores, check_triage_decision


CONTENT_MAX_BYTES = 65536
CONTENT_MAX_DEPTH = 8


def canonical_content(content: object) -> str:
    """Validate and serialize the controlled JSON content of a section revision."""
    allowed = (str, int, bool, type(None), list, dict)

    def valid(value: object, depth: int) -> bool:
        if type(value) not in allowed:
            return False
        if type(value) is dict:
            if depth > CONTENT_MAX_DEPTH:
                return False
            for key, item in value.items():
                if type(key) is not str or not valid(item, depth + 1):
                    return False
        elif type(value) is list:
            if depth > CONTENT_MAX_DEPTH:
                return False
            for item in value:
                if not valid(item, depth + 1):
                    return False
        return True

    if type(content) is not dict or not valid(content, 1):
        raise TransitionRejected("invalid_params")
    try:
        text = json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        if len(text.encode("utf-8", "strict")) > CONTENT_MAX_BYTES:
            raise ValueError("content is too large")
    except (TypeError, UnicodeEncodeError, ValueError):
        raise TransitionRejected("invalid_params") from None
    return text


@dataclass(frozen=True)
class TransitionSpec:
    name: str
    record_kind: str
    from_states: tuple[EventState | CapaState, ...]
    targets: tuple[EventState | CapaState, ...]
    fired_by: str
    params: tuple[str, ...]
    required_signatures: tuple[str, ...]
    guards: tuple[str, ...] = ()


TRIAGE_GUARDS = ("nc_disposition_linked", "complaint_record_linked", "containment_decision_recorded")
TRIAGE_TRANSITIONS = {"triage_no_action", "triage_correction_only", "triage_duplicate", "triage_open_capa"}
TRANSITIONS: tuple[TransitionSpec, ...] = (
    TransitionSpec("triage_no_action", "event", (EventState.TRIAGE_REVIEW,), (EventState.EVENT_CLOSED,), "qam", ("risk_class", "rationale"), ("qam_approved",), TRIAGE_GUARDS + ("not_a_nonconformity_evidence", "mdr_final_decision_linked")),
    TransitionSpec("triage_correction_only", "event", (EventState.TRIAGE_REVIEW,), (EventState.CORRECTION_OPEN,), "qam", ("risk_class", "rationale"), ("qam_approved",), TRIAGE_GUARDS),
    TransitionSpec("correction_verified", "event", (EventState.CORRECTION_OPEN,), (EventState.EVENT_CLOSED,), "qam", ("rationale",), ("qam_approved",), ("correction_verified_with_evidence", "unknown_cause_justified", "mdr_final_decision_linked")),
    TransitionSpec("triage_duplicate", "event", (EventState.TRIAGE_REVIEW,), (EventState.LINKED_TO_CAPA,), "qam", ("risk_class", "rationale", "duplicate_of"), ("qam_approved",), TRIAGE_GUARDS + ("mdr_final_decision_linked",)),
    TransitionSpec("triage_open_capa", "event", (EventState.TRIAGE_REVIEW,), (EventState.CAPA_OPENED,), "qam", ("risk_class", "rationale", "owner_id"), ("qam_approved",), TRIAGE_GUARDS),
    TransitionSpec("approve_problem_risk", "capa", (CapaState.PROBLEM_RISK,), (CapaState.CONTAINMENT, CapaState.CLOSURE_REVIEW), "approver", (), ("author", "approver")),
    TransitionSpec("approve_containment", "capa", (CapaState.CONTAINMENT,), (CapaState.INVESTIGATION, CapaState.CLOSURE_REVIEW), "approver", ("containment_needed",), ("author", "approver", "hoq_if_high_no_containment"), ("field_containment_part806_linked", "high_risk_no_containment_evidence")),
    TransitionSpec("approve_investigation", "capa", (CapaState.INVESTIGATION,), (CapaState.ACTION_PLANNING, CapaState.CLOSURE_REVIEW), "approver", ("cause_basis",), ("author", "approver", "hoq_if_high_probable"), ("root_cause_not_symptom", "cause_evidence_documented", "scope_extension_documented", "root_cause_not_found_documented")),
    TransitionSpec("approve_action_plan", "capa", (CapaState.ACTION_PLANNING,), (CapaState.IMPLEMENTATION, CapaState.CLOSURE_REVIEW), "approver", (), ("author", "approver"), ("causes_disposed", "actions_traced_and_measurable", "impact_assessment_done")),
    TransitionSpec("approve_implementation", "capa", (CapaState.IMPLEMENTATION,), (CapaState.EFFECTIVENESS_PENDING, CapaState.CLOSURE_REVIEW), "approver", (), ("author", "approver"), ("change_requests_approved_and_verified", "field_action_part806_linked")),
    TransitionSpec("start_effectiveness_review", "capa", (CapaState.EFFECTIVENESS_PENDING,), (CapaState.EFFECTIVENESS_REVIEW,), "owner_or_qam", ("trigger",), (), ("effectiveness_window_elapsed",)),
    TransitionSpec("approve_effectiveness_pass", "capa", (CapaState.EFFECTIVENESS_REVIEW,), (CapaState.CLOSURE_REVIEW,), "approver", (), ("author", "approver")),
    TransitionSpec("approve_effectiveness_fail", "capa", (CapaState.EFFECTIVENESS_REVIEW,), (CapaState.INVESTIGATION,), "approver", ("result", "reason"), ("author", "approver")),
    TransitionSpec("return_section", "capa", tuple(SECTION_STATES.values()), tuple(SECTION_STATES.values()), "approver", ("comment",), ("approver_rejected",)),
    TransitionSpec("submit_for_closure_approval", "capa", (CapaState.CLOSURE_REVIEW,), (CapaState.CLOSURE_APPROVAL,), "owner_or_qam", (), (), ("review_report_attached",)),
    TransitionSpec("approve_closure", "capa", (CapaState.CLOSURE_APPROVAL,), (CapaState.CLOSED,), "capa_qam", (), ("qam_approved", "hoq_if_high"), ("no_blocking_review_gaps", "communication_record_linked", "mdr_final_decision_linked", "risk_file_update_linked")),
    TransitionSpec("return_from_closure", "capa", (CapaState.CLOSURE_APPROVAL,), tuple(SECTION_STATES.values()), "capa_qam", ("target_section", "comment"), ("qam_rejected",)),
    TransitionSpec("cancel", "capa", tuple(state for state in CapaState if state not in {CapaState.CLOSED, CapaState.CANCELLED}), (CapaState.CANCELLED,), "capa_qam", ("reason",), ("qam_approved", "hoq_approved"), ("cancellation_transfers_accepted", "opened_in_error_evidence")),
    TransitionSpec("assign_section_author", "capa", tuple(state for state in CapaState if state not in {CapaState.CLOSED, CapaState.CANCELLED}), tuple(state for state in CapaState if state not in {CapaState.CLOSED, CapaState.CANCELLED}), "capa_qam", ("section", "author_id"), ()),
)

_BY_NAME = {spec.name: spec for spec in TRANSITIONS}
SECTION_APPROVALS = (
    "approve_problem_risk", "approve_containment", "approve_investigation",
    "approve_action_plan", "approve_implementation", "approve_effectiveness_pass",
    "approve_effectiveness_fail",
)


class TransitionRejected(Exception):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


class StateMachine:
    def __init__(self, users: Mapping[str, User], clock: Callable[[], datetime], guards: Mapping[str, Guard] | None = None) -> None:
        self.users = dict(users)
        self.clock = clock
        self.events: dict[str, QualityEventRecord] = {}
        self.capas: dict[str, CapaRecord] = {}
        self.triage_scores: dict[str, TriageScores] = {}
        self.trail = AuditTrail()
        self.guards = dict(DEFAULT_GUARDS)
        if guards:
            unknown = set(guards).difference(self.guards)
            if unknown:
                raise ValueError(f"unknown guard: {sorted(unknown)[0]}")
            self.guards.update(guards)

    def _actor(self, actor: Identity | AgentActor) -> User:
        if isinstance(actor, AgentActor):
            raise TransitionRejected("agent_not_allowed")
        user = actor.who_is_signing()
        registered = self.users.get(user.id)
        if registered is None or registered != user:
            raise TransitionRejected("unknown_actor")
        return registered

    def _now(self) -> datetime:
        now = self.clock()
        if now.tzinfo is None or now.utcoffset() is None or now.astimezone(timezone.utc) != now:
            raise ValueError("clock must return an aware UTC datetime")
        return now

    def receive_event(self, actor: Identity | AgentActor, event_id: str, details: Mapping[str, object]) -> QualityEventRecord:
        user = self._actor(actor)
        if Role.QAM not in user.roles:
            raise TransitionRejected("wrong_role")
        if not isinstance(event_id, str) or not event_id or event_id in self.events:
            raise TransitionRejected("invalid_params")
        now = self._now()
        try:
            text = check_event_details(details, now.date())
        except EventDetailsError as error:
            raise TransitionRejected("invalid_params", error.code) from None
        event = QualityEventRecord(event_id, details["source"], EventState.TRIAGE_REVIEW, None, None, text)
        self.events[event_id] = event
        self.trail.append(timestamp=now, actor_id=user.id, record_kind="event", record_id=event_id, action="event_received", before_state=None, after_state=event.state.value, reason="", params=(("details", text),), signatures=(), revisions_opened=())
        return event

    def save_section_content(
        self,
        capa_id: str,
        actor: Identity | AgentActor,
        content: Mapping[str, object],
        reason: str,
    ) -> CapaRecord:
        if type(capa_id) is not str or capa_id not in self.capas:
            raise TransitionRejected("unknown_record")
        user = self._actor(actor)
        capa = self.capas[capa_id]
        if capa.state not in SECTION_STATES.values():
            raise TransitionRejected("forbidden_transition")
        section = self._section_for_state(capa.state)
        if user.id != self._section_author(capa, section):
            raise TransitionRejected("wrong_role")
        current = self._current_revision(capa, section)
        if current.status != RevisionStatus.OPEN:
            raise TransitionRejected("revision_locked")
        text = canonical_content(content)
        if type(reason) is not str or not reason.strip():
            raise TransitionRejected("invalid_params")
        now = self._now()
        updated_current = replace(current, content=text)
        updated = replace(capa, revisions=tuple(updated_current if revision is current else revision for revision in capa.revisions))
        self.capas[capa_id] = updated
        self._append(
            updated,
            user,
            "section_content_saved",
            capa.state.value,
            {"content": text, "revision": str(current.number), "section": section},
            (),
            (),
            now,
            reason,
        )
        return updated

    def fire(self, record_id: str, transition: str, actor: Identity | AgentActor, signatures: tuple[Signature, ...] = (), **params: object) -> QualityEventRecord | CapaRecord:
        record = self.events.get(record_id) or self.capas.get(record_id)
        if record is None:
            raise TransitionRejected("unknown_record")
        user = self._actor(actor)
        spec = _BY_NAME.get(transition)
        if spec is None or (spec.record_kind == "event") != isinstance(record, QualityEventRecord) or record.state not in spec.from_states:
            raise TransitionRejected("forbidden_transition")
        if not self._may_fire(spec, record, user):
            raise TransitionRejected("wrong_role")
        self._validate_params(record, transition, params)
        now = self._now()
        triage_scores = None
        if transition in TRIAGE_TRANSITIONS:
            assert isinstance(record, QualityEventRecord)
            try:
                triage_scores = check_triage_decision(record.source, transition, params, now.date())
            except TriageDecisionError as error:
                raise TransitionRejected(error.code) from None
        self._validate_signatures(record, transition, user, signatures, params)
        if transition in SECTION_APPROVALS:
            assert isinstance(record, CapaRecord)
            section = self._section_for_state(record.state)
            revision = self._current_revision(record, section)
            value = json.loads(revision.content)
            if not section_filled(value):
                raise TransitionRejected("section_empty")
            try:
                check_section(section.value, value, set(self.users))
            except CapaFileError as error:
                raise TransitionRejected("section_invalid", error.code) from None
            if transition == "approve_problem_risk":
                try:
                    check_problem_risk_scores(self.triage_scores.get(record.event_ids[0]), value)
                except TriageDecisionError as error:
                    raise TransitionRejected(error.code) from None
        if transition == "return_section":
            assert isinstance(record, CapaRecord)
            section = self._section_for_state(record.state)
            revision = self._current_revision(record, section)
            if revision.content == "{}":
                raise TransitionRejected("nothing_to_return")
        for guard_name in spec.guards:
            if self.guards[guard_name](record, params) is not None:
                raise TransitionRejected("guard_failed", guard_name)
        return self._apply(record, transition, user, signatures, params, now, triage_scores)

    def _may_fire(self, spec: TransitionSpec, record: QualityEventRecord | CapaRecord, user: User) -> bool:
        if spec.fired_by == "qam":
            return Role.QAM in user.roles
        assert isinstance(record, CapaRecord)
        if spec.fired_by == "capa_qam":
            return user.id == record.qam_id
        if spec.fired_by == "owner_or_qam":
            return user.id in {record.owner_id, record.qam_id}
        if spec.fired_by == "approver":
            author = self._section_author(record, self._section_for_state(record.state))
            return Role.HOQ in user.roles if author == record.qam_id else user.id == record.qam_id
        return False

    def _validate_params(self, record: QualityEventRecord | CapaRecord, transition: str, params: dict[str, object]) -> None:
        spec = _BY_NAME[transition]
        allowed = [set(spec.params)]
        if transition in TRIAGE_TRANSITIONS:
            allowed.append(set(spec.params) | set(JUDGEMENT_PARAMS))
        if set(params) not in allowed and not (transition == "cancel" and set(params) in ({"reason"}, {"reason", "successor_id"})):
            raise TransitionRejected("invalid_params")
        rationale = {"rationale", "reason", "comment"}
        for name in rationale.intersection(params):
            if not isinstance(params[name], str) or not params[name]:
                raise TransitionRejected("invalid_params")
        if "risk_class" in params and not isinstance(params["risk_class"], RiskClass):
            raise TransitionRejected("invalid_params")
        if transition == "triage_duplicate" and (not isinstance(params["duplicate_of"], str) or params["duplicate_of"] not in self.capas):
            raise TransitionRejected("invalid_params")
        if transition == "triage_open_capa" and (not isinstance(params["owner_id"], str) or params["owner_id"] not in self.users):
            raise TransitionRejected("invalid_params")
        if transition == "approve_containment" and type(params["containment_needed"]) is not bool:
            raise TransitionRejected("invalid_params")
        if transition == "approve_investigation" and params["cause_basis"] not in {"root_cause", "probable_cause", "potential_cause"}:
            raise TransitionRejected("invalid_params")
        if transition == "start_effectiveness_review" and params["trigger"] != "window_elapsed":
            raise TransitionRejected("invalid_params")
        if transition == "approve_effectiveness_fail" and params["result"] not in {"fail", "inconclusive"}:
            raise TransitionRejected("invalid_params")
        if transition == "return_from_closure" and not isinstance(params["target_section"], Section):
            raise TransitionRejected("invalid_params")
        if transition == "assign_section_author" and (not isinstance(params["section"], Section) or not isinstance(params["author_id"], str) or params["author_id"] not in self.users):
            raise TransitionRejected("invalid_params")
        if transition == "cancel":
            reason = params["reason"]
            successor = params.get("successor_id")
            if reason not in {"opened_in_error", "duplicate", "merged"}:
                raise TransitionRejected("invalid_params")
            if reason == "opened_in_error" and successor is not None:
                raise TransitionRejected("invalid_params")
            if reason in {"duplicate", "merged"}:
                if not isinstance(successor, str) or successor == record.id or successor not in self.capas or self.capas[successor].state in {CapaState.CLOSED, CapaState.CANCELLED}:
                    raise TransitionRejected("invalid_params")

    def _validate_signatures(self, record: QualityEventRecord | CapaRecord, transition: str, actor: User, signatures: tuple[Signature, ...], params: dict[str, object]) -> None:
        required = _BY_NAME[transition].required_signatures
        if not required:
            if signatures:
                raise TransitionRejected("invalid_signature")
            return
        if not isinstance(signatures, tuple):
            raise TransitionRejected("invalid_signature")
        section_author = None
        if isinstance(record, CapaRecord) and record.state in SECTION_STATES.values():
            section_author = self._section_author(record, self._section_for_state(record.state))
        for signature in signatures:
            signer = self.users.get(signature.signer_id)
            role_held = signature.role in signer.roles if signer is not None else False
            if signature.role == Role.SECTION_AUTHOR:
                role_held = signer is not None and signer.id == section_author
            if signer is None or not role_held or signature.record_hash != signed_payload_hash(record, transition, params):
                raise TransitionRejected("invalid_signature")
        if len({signature.signer_id for signature in signatures}) != len(signatures):
            raise TransitionRejected("separation_of_duties")
        if transition in {
            "approve_problem_risk",
            "approve_containment",
            "approve_investigation",
            "approve_action_plan",
            "approve_implementation",
            "approve_effectiveness_pass",
            "approve_effectiveness_fail",
        } and section_author is not None and any(
            signature.signer_id == section_author and signature.meaning == Meaning.APPROVED
            for signature in signatures
        ):
            raise TransitionRejected("separation_of_duties")
        expected = self._expected_signatures(record, transition, actor, signatures, params)
        if len(signatures) < len(expected):
            raise TransitionRejected("missing_signature")
        if len(signatures) > len(expected):
            raise TransitionRejected("invalid_signature")
        unmatched = list(signatures)
        for signer_id, role, meaning, comment in expected:
            match = next((s for s in unmatched if s.signer_id == signer_id and s.role == role and s.meaning == meaning and (comment is None or s.comment == comment)), None)
            if match is None:
                raise TransitionRejected("invalid_signature")
            unmatched.remove(match)
        if unmatched:
            raise TransitionRejected("invalid_signature")

    def _expected_signatures(self, record: QualityEventRecord | CapaRecord, transition: str, actor: User, signatures: tuple[Signature, ...], params: dict[str, object]) -> list[tuple[str, Role, Meaning, str | None]]:
        if isinstance(record, QualityEventRecord):
            return [(actor.id, Role.QAM, Meaning.APPROVED, None)]
        if transition in {"approve_problem_risk", "approve_containment", "approve_investigation", "approve_action_plan", "approve_implementation", "approve_effectiveness_pass", "approve_effectiveness_fail"}:
            author = self._section_author(record, self._section_for_state(record.state))
            approver_role = Role.HOQ if author == record.qam_id else Role.QAM
            result = [(author, Role.SECTION_AUTHOR, Meaning.AUTHORED, None), (actor.id, approver_role, Meaning.APPROVED, None)]
            needs_hoq = (transition == "approve_containment" and record.risk_class == RiskClass.HIGH and params["containment_needed"] is False) or (transition == "approve_investigation" and record.risk_class == RiskClass.HIGH and params["cause_basis"] == "probable_cause")
            if needs_hoq and approver_role != Role.HOQ:
                result.append((self._hoq_signer(record, actor, signatures), Role.HOQ, Meaning.APPROVED, None))
            return result
        if transition == "return_section":
            return [(actor.id, Role.HOQ if self._section_author(record, self._section_for_state(record.state)) == record.qam_id else Role.QAM, Meaning.REJECTED, params["comment"])]
        if transition == "return_from_closure":
            return [(actor.id, Role.QAM, Meaning.REJECTED, params["comment"])]
        if transition == "approve_closure":
            result = [(actor.id, Role.QAM, Meaning.APPROVED, None)]
            if record.risk_class == RiskClass.HIGH:
                result.append((self._hoq_signer(record, actor, signatures), Role.HOQ, Meaning.APPROVED, None))
            return result
        if transition == "cancel":
            return [(actor.id, Role.QAM, Meaning.APPROVED, None), (self._hoq_signer(record, actor, signatures), Role.HOQ, Meaning.APPROVED, None)]
        raise AssertionError(transition)

    def _hoq_signer(self, record: CapaRecord, actor: User, signatures: tuple[Signature, ...]) -> str:
        """Return the HoQ co-signer supplied for this transition, if it is eligible."""
        for signature in signatures:
            signer = self.users.get(signature.signer_id)
            if (
                signature.role == Role.HOQ
                and signature.meaning == Meaning.APPROVED
                and signer is not None
                and Role.HOQ in signer.roles
                and signer.id != actor.id
            ):
                return signer.id
        return "__missing_hoq__"

    @staticmethod
    def _section_for_state(state: CapaState) -> Section:
        return next(section for section, section_state in SECTION_STATES.items() if section_state == state)

    @staticmethod
    def _section_author(record: CapaRecord, section: Section) -> str:
        return dict(record.section_authors).get(section, record.owner_id)

    def _current_revision(self, record: CapaRecord, section: Section) -> SectionRevision:
        return max((revision for revision in record.revisions if revision.section == section), key=lambda revision: revision.number)

    def _open_revision(self, record: CapaRecord, section: Section) -> tuple[CapaRecord, tuple[tuple[Section, int], ...]]:
        current = self._current_revision(record, section)
        if current.status == RevisionStatus.OPEN:
            return record, ()
        revision = SectionRevision(section, current.number + 1, current.number, RevisionStatus.OPEN, None, ())
        return replace(record, revisions=record.revisions + (revision,)), ((section, revision.number),)

    def _apply(self, record: QualityEventRecord | CapaRecord, transition: str, actor: User, signatures: tuple[Signature, ...], params: dict[str, object], now: datetime, triage_scores: TriageScores | None = None) -> QualityEventRecord | CapaRecord:
        if isinstance(record, QualityEventRecord):
            risk = params.get("risk_class", record.risk_class)
            capa_id = params.get("duplicate_of") if transition == "triage_duplicate" else record.capa_id
            state = _BY_NAME[transition].targets[0]
            assert isinstance(state, EventState)
            event = replace(record, state=state, risk_class=risk, capa_id=capa_id)
            if transition in TRIAGE_TRANSITIONS:
                assert triage_scores is not None
                self.triage_scores[event.id] = triage_scores
            if transition == "triage_open_capa":
                capa_id = f"CAPA-{len(self.capas) + 1:04d}"
                revisions = tuple(SectionRevision(section, 1, None, RevisionStatus.OPEN, None, ()) for section in Section)
                capa = CapaRecord(capa_id, CapaState.PROBLEM_RISK, risk, actor.id, params["owner_id"], (record.id,), (), revisions, None)
                event = replace(event, capa_id=capa_id)
                self.events[event.id] = event
                self.capas[capa_id] = capa
                self._append(event, actor, transition, record.state.value, params, signatures, (), now)
                self._append(capa, actor, "capa_created", None, {}, (), tuple((section, 1) for section in Section), now)
                return event
            self.events[event.id] = event
            self._append(event, actor, transition, record.state.value, params, signatures, (), now)
            return event
        capa = record
        opened: tuple[tuple[Section, int], ...] = ()
        state = capa.state
        closure_rework = capa.closure_rework
        revisions = capa.revisions
        authors = capa.section_authors
        if transition.startswith("approve_") and transition not in {"approve_closure"}:
            section = self._section_for_state(capa.state)
            current = self._current_revision(capa, section)
            signed = replace(current, status=RevisionStatus.SIGNED, author_id=self._section_author(capa, section), signatures=signatures)
            revisions = tuple(signed if revision == current else revision for revision in revisions)
            if transition == "approve_effectiveness_fail":
                state = CapaState.INVESTIGATION
            elif closure_rework is not None:
                state = CapaState.CLOSURE_REVIEW
            else:
                state = _BY_NAME[transition].targets[0]
            closure_rework = None
        elif transition == "return_section":
            section = self._section_for_state(capa.state)
            current = self._current_revision(capa, section)
            returned = replace(current, status=RevisionStatus.RETURNED, author_id=self._section_author(capa, section), signatures=signatures)
            next_revision = SectionRevision(section, current.number + 1, current.number, RevisionStatus.OPEN, None, ())
            revisions = tuple(returned if revision == current else revision for revision in revisions) + (next_revision,)
            opened = ((section, next_revision.number),)
        elif transition == "return_from_closure":
            section = params["target_section"]
            assert isinstance(section, Section)
            state = section.state
            closure_rework = section
        elif transition == "cancel":
            state = CapaState.CANCELLED
        elif transition == "assign_section_author":
            section = params["section"]
            assert isinstance(section, Section)
            mapping = dict(authors)
            mapping[section] = params["author_id"]  # type: ignore[assignment]
            authors = tuple((item, mapping[item]) for item in Section if item in mapping)
        else:
            state = _BY_NAME[transition].targets[0]
        updated = replace(capa, state=state, revisions=revisions, section_authors=authors, closure_rework=closure_rework)
        if state in SECTION_STATES.values() and transition not in {"return_section"}:
            updated, added = self._open_revision(updated, self._section_for_state(state))
            opened += added
        self.capas[updated.id] = updated
        reason = str(params.get("rationale", params.get("comment", params.get("reason", ""))))
        self._append(updated, actor, transition, capa.state.value, params, signatures, opened, now, reason)
        return updated

    def _append(self, record: QualityEventRecord | CapaRecord, actor: User, action: str, before: str | None, params: dict[str, object], signatures: tuple[Signature, ...], opened: tuple[tuple[Section, int], ...], now: datetime, reason: str | None = None) -> None:
        values: list[tuple[str, str | bool | None]] = []
        for key, value in params.items():
            if isinstance(value, (RiskClass, Section)):
                values.append((key, value.value))
            elif isinstance(value, (str, bool)) or value is None:
                values.append((key, value))
            else:
                raise AssertionError(f"unserializable parameter: {key}")
        self.trail.append(timestamp=now, actor_id=actor.id, record_kind="event" if isinstance(record, QualityEventRecord) else "capa", record_id=record.id, action=action, before_state=before, after_state=record.state.value, reason=reason if reason is not None else str(params.get("rationale", "")), params=tuple(sorted(values)), signatures=signatures, revisions_opened=opened)
