"""Stateful, public-API invariants for the CAPA state machine."""

from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import replace
from datetime import datetime, timezone

import pytest
from hypothesis import event, settings, strategies as st
from hypothesis.errors import InvalidArgument
from hypothesis.stateful import RuleBasedStateMachine, initialize, invariant, precondition, rule, run_state_machine_as_test

from capa.guards import DEFAULT_GUARDS
from capa.model import AgentActor, CapaRecord, CapaState, EventState, Meaning, RevisionStatus, RiskClass, Role, Section, User
from capa.signatures import Signature, SimulatedIdentity, sign, signed_payload_hash
from capa.state_machine import StateMachine, TransitionRejected
from tests.product.test_state_machine import ALLOWED_PAIRS, EXPECTED_TRANSITIONS
from tests.product.conftest import SECTION_CONTENT, event_details, investigation_content


SETTINGS = settings(derandomize=True, database=None, deadline=None, max_examples=500, stateful_step_count=30)
CLOCK = lambda: datetime(2026, 11, 16, 12, 0, tzinfo=timezone.utc)
REGISTRY: set[str] = set()
WALK_REGISTRY: set[str] = set()
PUBLIC_CALLS = 0
PUBLIC_CALL_FLOOR = 1000
PAIR_FLOOR = 36
FAULT_FLOOR = 16
SCENARIO_FLOOR = 6
REQUIRED_LABELS = (
    {f"pair {state} {transition}" for state, transition in ALLOWED_PAIRS}
    | {f"fault F{number}" for number in range(1, 18)}
    | {f"scenario S{number}" for number in range(1, 8)}
)
SOURCES = ("audit_finding", "complaint", "ncr")
SECTION_BY_STATE = {section.state: section for section in Section}
EVENT_TRANSITIONS = {row[0] for row in EXPECTED_TRANSITIONS if row[1] == "event"}
SECTION_APPROVALS = {"approve_problem_risk", "approve_containment", "approve_investigation", "approve_action_plan", "approve_implementation", "approve_effectiveness_pass", "approve_effectiveness_fail"}
GUARDS_BY_TRANSITION = {
    "triage_no_action": ("nc_disposition_linked", "complaint_record_linked", "containment_decision_recorded", "not_a_nonconformity_evidence", "mdr_final_decision_linked"),
    "triage_correction_only": ("nc_disposition_linked", "complaint_record_linked", "containment_decision_recorded"),
    "correction_verified": ("correction_verified_with_evidence", "unknown_cause_justified", "mdr_final_decision_linked"),
    "triage_duplicate": ("nc_disposition_linked", "complaint_record_linked", "containment_decision_recorded", "mdr_final_decision_linked"),
    "triage_open_capa": ("nc_disposition_linked", "complaint_record_linked", "containment_decision_recorded"),
    "approve_containment": ("field_containment_part806_linked", "high_risk_no_containment_evidence"),
    "approve_investigation": ("root_cause_not_symptom", "cause_evidence_documented", "scope_extension_documented", "root_cause_not_found_documented"),
    "approve_action_plan": ("causes_disposed", "actions_traced_and_measurable", "impact_assessment_done"),
    "approve_implementation": ("change_requests_approved_and_verified", "field_action_part806_linked"),
    "start_effectiveness_review": ("effectiveness_window_elapsed",),
    "submit_for_closure_approval": ("review_report_attached",),
    "approve_closure": ("no_blocking_review_gaps", "communication_record_linked", "mdr_final_decision_linked", "risk_file_update_linked"),
    "cancel": ("cancellation_transfers_accepted", "opened_in_error_evidence"),
}


class _Ghost:
    def who_is_signing(self) -> User:
        return User("ghost", "Ghost", frozenset())


class _Forged:
    def __init__(self, user: User) -> None:
        self.user = user

    def who_is_signing(self) -> User:
        return self.user


FAULT_CODES = {
    "F1": "unknown_record", "F2": "agent_not_allowed", "F3": "unknown_actor",
    "F4": "unknown_actor", "F5": "forbidden_transition", "F6": "wrong_role",
    "F7": "invalid_params", "F8": "risk_high_requires_capa", "F9": "missing_signature",
    "F10": "separation_of_duties", "F11": "separation_of_duties",
    "F12": "invalid_signature", "F13": "invalid_signature", "F14": "invalid_signature",
    "F15": "invalid_signature", "F16": "guard_failed", "F17": "invalid_signature",
}


# A walk is a tuple of steps; a step is a dict with exactly these keys.
#
# receive step:
#   {"op": "receive", "actor": ACTOR, "event_id": str, "source": str, "fault": None | "F2" | "F3" | "F4" | "F6" | "F7"}
#
# fire step:
#   {"op": "fire", "record": RECORD, "transition": str, "actor": ACTOR, "params": dict,
#    "signatures": tuple[SIG, ...], "armed_guard": None | str, "fault": None | "F1" ... "F17",
#    "new_capa": None | "C<n>"}
#
# ACTOR  = one of the 8 user ids ("qam", "qam2", "hoq", "hoq2", "owner", "sme", "viewer", "admin")
#          | "AGENT" (the AgentActor) | "GHOST" (the unregistered identity, no roles)
#          | ("FORGED", <user id>, <Role>)  (that registered id, returning a User with that extra role)
# RECORD = a literal event id created by an earlier receive step of the same walk
#          | "C<n>", a reference to the CAPA named by "new_capa" in an earlier step of the same walk
#          | for F1 only: a literal id that no step of the walk creates (e.g. "missing-1")
# SIG    = (signer_id, Role, Meaning, comment)
#          | (signer_id, Role, Meaning, comment, ("hash_of", <transition>, <params dict>))
#          signer_id is any string (F17 uses "test-agent"). The signature is made with
#          capa.signatures.sign(<identity or a stand-in returning that id>, Role, Meaning, <hash>, CLOCK, comment).
#          <hash> = signed_payload_hash(<the record as it is just before the call>, <step transition>, <step params>);
#          with "hash_of", signed_payload_hash(<same record>, <given transition>, <given params>) (F14).
# params = literal Python values; enums from capa.model (e.g. RiskClass.HIGH, Section.CONTAINMENT);
#          "C<n>" references are allowed as the value of duplicate_of and successor_id.
# new_capa = only on an accepted triage_open_capa step: the name later steps use for the CAPA it creates.
#
# A fault step is the faulted call written out in full (e.g. F9: the valid signatures with one left
# out; F13: one signature with a role its signer does not hold); "fault" names its F-id. The
# expected code comes from the step-7 table by F-id inside execute_step (F16: guard_failed with
# detail = armed_guard). armed_guard is set only on F16 steps.
#
# The walk runner does exactly one thing to a step before execute_step: replace "C<n>" references
# (in record, duplicate_of, successor_id) by the CAPA ids created earlier in the same walk. It
# reads, fills in or infers nothing else.
def _fill_current_section(context: "StateMachineProperties", step: dict[str, object]) -> None:
    """Save a complete content into a never-saved current section, as its author and through the
    public save call (one `section_content_saved` trail entry), before a section approval or a
    return (approval-content spec: such a section cannot be approved or returned; these
    properties are about transitions, signatures and guards, not content)."""
    if step["op"] != "fire" or (step["transition"] not in SECTION_APPROVALS and step["transition"] != "return_section"):
        return
    record = context.machine.capas.get(step["record"])
    section = SECTION_BY_STATE.get(record.state) if isinstance(record, CapaRecord) else None
    if section is None:
        return
    current = max((revision for revision in record.revisions if revision.section is section), key=lambda revision: revision.number)
    if current.content != "{}":
        return
    content = investigation_content() if section is Section.INVESTIGATION else SECTION_CONTENT[section]
    author = dict(record.section_authors).get(section, record.owner_id)
    context.machine.save_section_content(record.id, context.identities[author], content, "filled for the walk")


def execute_step(context: "StateMachineProperties", step: dict[str, object]) -> object:
    """Build and execute one literal receive or fire call, then check all invariants."""
    global PUBLIC_CALLS
    _fill_current_section(context, step)
    fault = step["fault"]
    expected_code = FAULT_CODES.get(fault) if isinstance(fault, str) else None
    actor_spec = step["actor"]
    if actor_spec == "AGENT":
        actor = context.agent
    elif actor_spec == "GHOST":
        actor = _Ghost()
    elif isinstance(actor_spec, tuple):
        _, user_id, extra_role = actor_spec
        user = context.users[user_id]
        actor = _Forged(replace(user, roles=user.roles | frozenset({extra_role})) )
    else:
        actor = context.identities[actor_spec]
    before = context._snapshot()
    result = None
    signatures: list[Signature] = []
    entered_section: Section | None = None
    entered_revision = None
    if step["op"] == "fire" and step["transition"] in {"approve_effectiveness_fail", "return_from_closure"}:
        record = context.machine.capas.get(step["record"])
        candidate_section = Section.INVESTIGATION if step["transition"] == "approve_effectiveness_fail" else step["params"].get("target_section")
        if isinstance(record, CapaRecord) and isinstance(candidate_section, Section):
            entered_section = candidate_section
            entered_revision = max((revision for revision in record.revisions if revision.section is entered_section), key=lambda revision: revision.number)
    try:
        if step["op"] == "receive":
            result = context.machine.receive_event(actor, step["event_id"], event_details(step["source"]))
        else:
            record_id = step["record"]
            record = context.machine.events.get(record_id) or context.machine.capas.get(record_id)
            for sig_spec in step["signatures"]:
                signer_id, role, meaning, comment, *hash_of = sig_spec
                digest = signed_payload_hash(record, step["transition"], step["params"])
                if hash_of:
                    _, other_transition, other_params = hash_of[0]
                    digest = signed_payload_hash(record, other_transition, other_params)
                identity = context.identities.get(signer_id, SimulatedIdentity(User(signer_id, signer_id, frozenset())))
                signatures.append(sign(identity, role, meaning, digest, CLOCK, comment))
            context.armed = step["armed_guard"]
            result = context.machine.fire(record_id, step["transition"], actor, tuple(signatures), **step["params"])
    except TransitionRejected as exc:
        PUBLIC_CALLS += 1
        if expected_code is None:
            raise AssertionError(f"I7 valid {step['op']} rejected: {exc.code}") from exc
        assert expected_code is not None and exc.code == expected_code and (
            fault != "F16" or exc.detail == step["armed_guard"]
        ), f"I8 {fault}: expected {expected_code}, got {exc.code}"
        assert context._snapshot() == before, f"I2 rejected {fault} changed state"
        context._label(f"fault {fault}")
        if fault == "F6" and step["op"] == "fire" and isinstance(record, CapaRecord):
            fired_by = context._transition_row(context.model_capas[record.id]["state"].value, step["transition"])[4]
            bad_actor = actor.who_is_signing().id
            if fired_by in {"capa_qam", "approver"} and bad_actor in {"qam", "qam2"} and bad_actor != record.qam_id and bad_actor == {"qam": "qam2", "qam2": "qam"}[record.qam_id]:
                context.s3_capa_qams.add(record.qam_id)
            if {"qam", "qam2"} <= context.s3_capa_qams:
                context._label("scenario S3")
        context.armed = None
        context.I1_to_I7_after_every_step()
        return None
    except Exception as exc:
        context.armed = None
        if expected_code is not None:
            raise AssertionError(f"I8 {fault}: wrong exception {type(exc).__name__}") from exc
        raise
    finally:
        context.armed = None
    PUBLIC_CALLS += 1
    assert expected_code is None, f"I8 {fault}: accepted"
    if step["op"] == "receive":
        assert context.machine.trail.entries[:len(before[2])] == before[2], "I4 receive preserves trail prefix"
        assert len(context.machine.trail.entries) == len(before[2]) + 1, "I3 receive adds one entry"
        entry = context.machine.trail.entries[-1]
        assert (entry.action, entry.record_id, entry.record_kind, entry.actor_id, entry.before_state, entry.after_state, entry.signatures) == (
            "event_received", result.id, "event", actor.who_is_signing().id, None, EventState.TRIAGE_REVIEW.value, ()
        ), "I3 receive values"
        context.model_events[result.id] = {"state": EventState.TRIAGE_REVIEW, "risk_class": None, "capa_id": None}
    else:
        record_id, transition, params = step["record"], step["transition"], step["params"]
        before_state = (context.model_events.get(record_id) or context.model_capas[record_id])["state"].value
        before_revisions = record.revisions if isinstance(record, CapaRecord) else ()
        added = context.machine.trail.entries[len(before[2]):]
        if transition == "triage_open_capa":
            new_capa_id = f"CAPA-{len(context.model_capas) + 1:04d}"
            assert len(added) == 2, "I3 CAPA creation adds two entries"
            assert (added[0].record_id, added[0].record_kind, added[0].action, added[0].actor_id, added[0].signatures, added[0].before_state, added[0].after_state) == (record_id, "event", transition, actor.who_is_signing().id, tuple(signatures), before_state, EventState.CAPA_OPENED.value), "I3 event creation values"
            assert (added[1].record_kind, added[1].record_id, added[1].action, added[1].actor_id, added[1].signatures, added[1].before_state, added[1].after_state, added[1].revisions_opened) == ("capa", new_capa_id, "capa_created", actor.who_is_signing().id, (), None, CapaState.PROBLEM_RISK.value, tuple((section, 1) for section in Section)), "I3 CAPA creation values"
        else:
            assert len(added) == 1, "I3 fire adds one entry"
            entry = added[0]
            assert (entry.record_id, entry.action, entry.actor_id, entry.signatures, entry.before_state) == (record_id, transition, actor.who_is_signing().id, tuple(signatures), before_state), "I3 fire values"
            assert entry.after_state == result.state.value and result.state.value in context._transition_row(before_state, transition)[3], "I3 fire target"
        reopened_signed_revision = entered_revision if entered_revision is not None and entered_revision.status is RevisionStatus.SIGNED else None
        if reopened_signed_revision is not None:
            assert entered_section is not None and isinstance(result, CapaRecord)
            current_revision = max((revision for revision in result.revisions if revision.section is entered_section), key=lambda revision: revision.number)
            assert current_revision.status is RevisionStatus.OPEN and current_revision.number == reopened_signed_revision.number + 1 and current_revision.supersedes == reopened_signed_revision.number, f"I5 reopened {entered_section.value} revision {reopened_signed_revision.number}"
        context._apply_model(record_id, transition, actor.who_is_signing().id, params)
        if transition == "triage_open_capa" and step["new_capa"] is not None:
            context.capa_refs[step["new_capa"]] = f"CAPA-{len(context.model_capas):04d}"
        context._label(f"pair {before_state} {transition}")
        context._record_scenarios(record, transition, actor.who_is_signing().id, params, tuple(added[0].signatures if transition == "triage_open_capa" else added[0].signatures), before_revisions if reopened_signed_revision is not None or transition not in {"approve_effectiveness_fail", "return_from_closure"} else ())
    context.I1_to_I7_after_every_step()
    return result


@pytest.mark.req("CA-a", "CA-c", "CA-f", "CA-r", "ISO-4.2.5", "FDA-11")
class StateMachineProperties(RuleBasedStateMachine):
    """One machine and one independently updated oracle per generated example."""

    @initialize()
    def build_machine(self) -> None:
        self.users = {
            "qam": User("qam", "QA Manager", frozenset({Role.QAM})), "qam2": User("qam2", "Other QA Manager", frozenset({Role.QAM})),
            "hoq": User("hoq", "Head of Quality", frozenset({Role.HOQ})), "hoq2": User("hoq2", "Second Head of Quality", frozenset({Role.HOQ})),
            "owner": User("owner", "CAPA Owner", frozenset()), "sme": User("sme", "Subject Expert", frozenset()),
            "viewer": User("viewer", "Viewer", frozenset({Role.VIEWER})), "admin": User("admin", "Admin", frozenset({Role.ADMIN})),
        }
        self.identities = {name: SimulatedIdentity(user) for name, user in self.users.items()}
        self.agent = AgentActor("test-agent", "fake-model", "v0")
        self.armed: str | None = None

        def armed_guard(name: str):
            return lambda _record, _params: name if self.armed == name else None

        self.machine = StateMachine(self.users, CLOCK, {name: armed_guard(name) for name in DEFAULT_GUARDS})
        self.model_events: dict[str, dict[str, object]] = {}
        self.model_capas: dict[str, dict[str, object]] = {}
        self.next_event = 0
        self.terminal_revisions: dict[tuple[str, Section, int], object] = {}
        self.scenario_flags: set[str] = set()
        self.seen_labels: set[str] = set()
        self.s3_capa_qams: set[str] = set()
        self.registry = REGISTRY
        self.capa_refs: dict[str, str] = {}

    def _label(self, label: str) -> None:
        try:
            event(label)
        except InvalidArgument:
            pass
        self.registry.add(label)
        self.seen_labels.add(label)

    def _snapshot(self) -> tuple[dict, dict, tuple]:
        return self.machine.events.copy(), self.machine.capas.copy(), self.machine.trail.entries

    def _event_id(self, drawn: int) -> str:
        self.next_event += 1
        return f"event-{self.next_event}-{drawn}"

    def _transition_row(self, state: str, transition: str) -> tuple:
        return next(row for row in EXPECTED_TRANSITIONS if row[0] == transition and state in row[2])

    def _actions(self) -> list[tuple[object, str]]:
        actions: list[tuple[object, str]] = []
        for record_id, model in self.model_events.items():
            record = self.machine.events[record_id]
            for name, kind, sources, *_rest in EXPECTED_TRANSITIONS:
                if kind == "event" and model["state"].value in sources and (name != "triage_duplicate" or self.model_capas):
                    actions.append((record, name))
        for record_id, model in self.model_capas.items():
            record = self.machine.capas[record_id]
            for name, kind, sources, *_rest in EXPECTED_TRANSITIONS:
                if kind == "capa" and model["state"].value in sources:
                    actions.append((record, name))
        return actions

    def _forbidden_transitions(self, record: object) -> tuple[str, ...]:
        """Return transitions of this record's kind excluded by its model state."""
        kind = "capa" if isinstance(record, CapaRecord) else "event"
        model = self.model_capas[record.id] if isinstance(record, CapaRecord) else self.model_events[record.id]
        return tuple(
            name for name, row_kind, sources, *_rest in EXPECTED_TRANSITIONS
            if row_kind == kind and model["state"].value not in sources
        )

    def _preferred_actions(self) -> list[tuple[object, str]]:
        preferred = [action for action in self._actions() if action[1] == "triage_open_capa" or (action[1] not in EVENT_TRANSITIONS and action[1] not in {"cancel", "assign_section_author", "return_section"})]
        return preferred or self._actions()

    def _actor_for(self, record: object, transition: str, data) -> str:
        if transition in EVENT_TRANSITIONS:
            if transition == "triage_open_capa":
                weighted_qams = ("qam", "qam2", "qam2") if len(self.model_capas) % 2 else ("qam2", "qam", "qam")
                return data.draw(st.sampled_from(weighted_qams), label="opening qam")
            return data.draw(st.sampled_from(("qam", "qam2")), label="qam actor")
        assert isinstance(record, CapaRecord)
        model = self.model_capas[record.id]
        state = model["state"]
        fired_by = self._transition_row(state.value, transition)[4]
        if fired_by == "capa_qam":
            return model["qam_id"]
        if fired_by == "owner_or_qam":
            return data.draw(st.sampled_from(tuple(dict.fromkeys((model["owner_id"], model["qam_id"])))), label="owner or qam")
        if fired_by == "approver":
            author = model["section_authors"].get(SECTION_BY_STATE[state], model["owner_id"])
            return data.draw(st.sampled_from(("hoq", "hoq2")), label="hoq approver") if author == model["qam_id"] else model["qam_id"]
        raise AssertionError(f"I7 unknown actor rule {fired_by}")

    def _actor_for_forbidden_transition(self, record: object, transition: str, data) -> str:
        """Draw a human who has the transition's normal authority for F5."""
        row = next(row for row in EXPECTED_TRANSITIONS if row[0] == transition)
        if row[4] == "qam":
            return data.draw(st.sampled_from(("qam", "qam2")), label="forbidden qam")
        assert isinstance(record, CapaRecord)
        if row[4] == "capa_qam":
            return record.qam_id
        if row[4] == "owner_or_qam":
            return data.draw(
                st.sampled_from(tuple(dict.fromkeys((record.owner_id, record.qam_id)))),
                label="forbidden owner or qam",
            )
        author = dict(record.section_authors).get(SECTION_BY_STATE.get(record.state, Section.PROBLEM_RISK), record.owner_id)
        return data.draw(st.sampled_from(("hoq", "hoq2")), label="forbidden hoq") if author == record.qam_id else record.qam_id

    def _wrong_actor_for(self, record: object, transition: str, data) -> str:
        """Draw one registered human excluded by the table for F6."""
        if transition in EVENT_TRANSITIONS:
            candidates = tuple(name for name, user in self.users.items() if Role.QAM not in user.roles)
        else:
            assert isinstance(record, CapaRecord)
            fired_by = self._transition_row(self.model_capas[record.id]["state"].value, transition)[4]
            if fired_by == "capa_qam":
                candidates = tuple(name for name in self.users if name != record.qam_id)
            elif fired_by == "owner_or_qam":
                candidates = tuple(name for name in self.users if name not in {record.owner_id, record.qam_id})
            else:
                author = self.model_capas[record.id]["section_authors"].get(SECTION_BY_STATE[self.model_capas[record.id]["state"]], record.owner_id)
                allowed = {"hoq", "hoq2"} if author == record.qam_id else {record.qam_id}
                candidates = tuple(name for name in self.users if name not in allowed)
        counterpart = tuple(name for name in candidates if name in {"qam", "qam2"} and name != getattr(record, "qam_id", None))
        return data.draw(st.sampled_from(counterpart * 64 + candidates), label="wrong-role actor")

    def _forged_identity(self, data) -> _Forged:
        identifier = data.draw(st.sampled_from(tuple(self.users)), label="forged registered id")
        user = self.users[identifier]
        extra_role = data.draw(st.sampled_from(tuple(role for role in Role if role not in user.roles)), label="forged extra role")
        return _Forged(replace(user, roles=user.roles | frozenset({extra_role})))

    def _f6_step(self, record: object, transition: str, params: dict[str, object], signatures: tuple[tuple, ...], data) -> dict[str, object]:
        bad_actor = self._wrong_actor_for(record, transition, data)
        return {"op": "fire", "record": record.id, "transition": transition, "actor": bad_actor, "params": params,
                "signatures": signatures, "armed_guard": None, "fault": "F6", "new_capa": None}

    def _params_for(self, record: object, transition: str, data) -> dict[str, object]:
        words = st.sampled_from(("because", "evidence", "recorded"))
        if transition in {"triage_no_action", "triage_correction_only"}:
            return {"risk_class": data.draw(st.sampled_from((RiskClass.LOW, RiskClass.MEDIUM))), "rationale": data.draw(words)}
        if transition == "correction_verified": return {"rationale": data.draw(words)}
        if transition == "triage_duplicate": return {"risk_class": data.draw(st.sampled_from(tuple(RiskClass))), "rationale": data.draw(words), "duplicate_of": data.draw(st.sampled_from(tuple(self.model_capas)), label="duplicate capa")}
        if transition == "triage_open_capa":
            risks = (RiskClass.HIGH, RiskClass.HIGH, RiskClass.LOW, RiskClass.MEDIUM) if "scenario S1" not in self.seen_labels else tuple(RiskClass)
            owners = ("qam", "qam", "qam", "qam2", "hoq", "hoq2", "owner", "sme", "viewer", "admin") if "scenario S4" not in self.seen_labels else tuple(self.users)
            return {"risk_class": data.draw(st.sampled_from(risks), label="open risk"), "rationale": data.draw(words), "owner_id": data.draw(st.sampled_from(owners), label="owner")}
        if transition == "approve_containment": return {"containment_needed": data.draw(st.booleans(), label="containment")}
        if transition == "approve_investigation":
            causes = ("probable_cause", "probable_cause", "root_cause", "potential_cause") if "scenario S1" not in self.seen_labels else ("root_cause", "probable_cause", "potential_cause")
            return {"cause_basis": data.draw(st.sampled_from(causes), label="cause basis")}
        if transition == "start_effectiveness_review": return {"trigger": "window_elapsed"}
        if transition == "approve_effectiveness_fail": return {"result": data.draw(st.sampled_from(("fail", "inconclusive")), label="effectiveness result"), "reason": data.draw(words)}
        if transition == "return_section": return {"comment": data.draw(words)}
        if transition == "return_from_closure":
            sections = (Section.ACTION_PLAN, Section.ACTION_PLAN, *tuple(Section)) if "scenario S5" not in self.seen_labels else tuple(Section)
            return {"target_section": data.draw(st.sampled_from(sections), label="rework section"), "comment": data.draw(words)}
        if transition == "cancel":
            assert isinstance(record, CapaRecord)
            successors = tuple(capa_id for capa_id, model in self.model_capas.items() if capa_id != record.id and model["state"] not in {CapaState.CLOSED, CapaState.CANCELLED})
            reason = data.draw(st.sampled_from(("opened_in_error",) if not successors else ("opened_in_error", "duplicate", "merged")), label="cancel reason")
            return {"reason": reason} if reason == "opened_in_error" else {"reason": reason, "successor_id": data.draw(st.sampled_from(successors), label="successor")}
        if transition == "assign_section_author":
            authors = ("qam", "qam", "qam", "qam2", "hoq", "hoq2", "owner", "sme", "viewer", "admin") if "scenario S4" not in self.seen_labels else tuple(self.users)
            return {"section": data.draw(st.sampled_from(tuple(Section)), label="assigned section"), "author_id": data.draw(st.sampled_from(authors), label="section author")}
        return {}

    def _signatures(self, record: object, transition: str, actor_id: str, params: dict[str, object], data) -> tuple[tuple, ...]:
        if transition in EVENT_TRANSITIONS: return ((actor_id, Role.QAM, Meaning.APPROVED, ""),)
        assert isinstance(record, CapaRecord)
        model = self.model_capas[record.id]
        state = model["state"]
        if transition in SECTION_APPROVALS:
            section = SECTION_BY_STATE[state]
            author_id = model["section_authors"].get(section, model["owner_id"])
            role = Role.HOQ if author_id == model["qam_id"] else Role.QAM
            result = [(author_id, Role.SECTION_AUTHOR, Meaning.AUTHORED, ""), (actor_id, role, Meaning.APPROVED, "")]
            extra = (transition == "approve_containment" and model["risk_class"] is RiskClass.HIGH and params["containment_needed"] is False) or (transition == "approve_investigation" and model["risk_class"] is RiskClass.HIGH and params["cause_basis"] == "probable_cause")
            if extra and role is not Role.HOQ:
                signer = data.draw(st.sampled_from(tuple(name for name in ("hoq", "hoq2") if name not in {actor_id, author_id})), label="hoq co-signer")
                result.append((signer, Role.HOQ, Meaning.APPROVED, ""))
            return tuple(result)
        if transition == "return_section":
            author = model["section_authors"].get(SECTION_BY_STATE[state], model["owner_id"])
            return ((actor_id, Role.HOQ if author == model["qam_id"] else Role.QAM, Meaning.REJECTED, str(params["comment"])),)
        if transition == "return_from_closure": return ((actor_id, Role.QAM, Meaning.REJECTED, str(params["comment"])),)
        if transition == "approve_closure":
            result = [(actor_id, Role.QAM, Meaning.APPROVED, "")]
            if model["risk_class"] is RiskClass.HIGH:
                signer = data.draw(st.sampled_from(("hoq", "hoq2")), label="closure hoq")
                result.append((signer, Role.HOQ, Meaning.APPROVED, ""))
            return tuple(result)
        if transition == "cancel":
            signer = data.draw(st.sampled_from(("hoq", "hoq2")), label="cancel hoq")
            return ((actor_id, Role.QAM, Meaning.APPROVED, ""), (signer, Role.HOQ, Meaning.APPROVED, ""))
        return ()

    def _apply_model(self, record_id: str, transition: str, actor_id: str, params: dict[str, object]) -> None:
        """Apply only the skeleton table and re-entry rules, never machine output."""
        if transition in EVENT_TRANSITIONS:
            model = self.model_events[record_id]
            model["state"] = EventState(self._transition_row(model["state"].value, transition)[3][0])
            if "risk_class" in params: model["risk_class"] = params["risk_class"]
            if transition == "triage_duplicate": model["capa_id"] = params["duplicate_of"]
            if transition == "triage_open_capa":
                capa_id = f"CAPA-{len(self.model_capas) + 1:04d}"
                model["capa_id"] = capa_id
                self.model_capas[capa_id] = {"state": CapaState.PROBLEM_RISK, "risk_class": params["risk_class"], "qam_id": actor_id, "owner_id": params["owner_id"], "section_authors": {}, "closure_rework": None, "event_ids": (record_id,)}
            return
        model, state = self.model_capas[record_id], self.model_capas[record_id]["state"]
        assert isinstance(state, CapaState)
        if transition in SECTION_APPROVALS:
            model["state"] = CapaState.INVESTIGATION if transition == "approve_effectiveness_fail" else (CapaState.CLOSURE_REVIEW if model["closure_rework"] is not None else CapaState(self._transition_row(state.value, transition)[3][0]))
            model["closure_rework"] = None
        elif transition == "return_from_closure":
            section = params["target_section"]; assert isinstance(section, Section)
            model["state"], model["closure_rework"] = section.state, section
        elif transition == "assign_section_author":
            section = params["section"]; assert isinstance(section, Section)
            authors = dict(model["section_authors"]); authors[section] = params["author_id"]; model["section_authors"] = authors
        elif transition == "return_section": model["state"] = state
        else: model["state"] = CapaState(self._transition_row(state.value, transition)[3][0])

    def _record_scenarios(self, record: object, transition: str, actor: str, params: dict[str, object], signatures: tuple[Signature, ...], before_revisions: tuple) -> None:
        if transition == "approve_investigation" and isinstance(record, CapaRecord) and record.risk_class is RiskClass.HIGH and params["cause_basis"] == "probable_cause" and actor == record.qam_id and any(sig.role is Role.HOQ and sig.signer_id != actor for sig in signatures): self._label("scenario S1")
        for signature in signatures:
            if signature.role is Role.HOQ and signature.signer_id in {"hoq", "hoq2"} and signature.signer_id != actor:
                self.scenario_flags.add(f"co-signer:{signature.signer_id}")
        if {"co-signer:hoq", "co-signer:hoq2"} <= self.scenario_flags: self._label("scenario S2")
        if transition == "cancel" and isinstance(record, CapaRecord) and record.state in SECTION_BY_STATE and dict(record.section_authors).get(SECTION_BY_STATE[record.state], record.owner_id) == record.qam_id: self._label("scenario S4")
        if transition == "return_from_closure" and params["target_section"] is not Section.EFFECTIVENESS:
            self.scenario_flags.add(f"rework:{record.id}")
        if transition == "return_section" and isinstance(record, CapaRecord) and record.closure_rework is not None:
            self.scenario_flags.add(f"returned-rework:{record.id}")
        if transition in SECTION_APPROVALS and isinstance(record, CapaRecord) and f"rework:{record.id}" in self.scenario_flags and record.closure_rework is not None and self.model_capas[record.id]["state"] is CapaState.CLOSURE_REVIEW:
            self._label("scenario S5")
            if f"returned-rework:{record.id}" in self.scenario_flags: self._label("scenario S6")
        if transition == "approve_effectiveness_fail" or (transition == "return_from_closure" and any(revision.section == params["target_section"] and revision.status is RevisionStatus.SIGNED for revision in before_revisions)): self._label("scenario S7")

    def _valid_fire_step(self, data) -> dict[str, object]:
        actions = self._actions()
        unseen = [action for action in actions if f'pair {(self.model_events.get(action[0].id) or self.model_capas[action[0].id])["state"].value} {action[1]}' not in self.seen_labels]
        forward_to_closure = [
            action for action in actions
            if action[1] in {
                "triage_open_capa", "approve_problem_risk", "approve_containment",
                "approve_investigation", "approve_action_plan", "approve_implementation",
                "start_effectiveness_review", "approve_effectiveness_pass", "submit_for_closure_approval",
            }
        ]
        closure_assignment = [action for action in unseen if isinstance(action[0], CapaRecord) and self.model_capas[action[0].id]["state"] is CapaState.CLOSURE_APPROVAL and action[1] == "assign_section_author"]
        closure_return = [action for action in actions if "scenario S5" not in self.seen_labels and isinstance(action[0], CapaRecord) and self.model_capas[action[0].id]["state"] is CapaState.CLOSURE_APPROVAL and action[1] == "return_from_closure"]
        closure_rework_return = [action for action in actions if isinstance(action[0], CapaRecord) and self.model_capas[action[0].id]["closure_rework"] is not None and action[1] == "return_section"]
        closure_rework_approval = [action for action in actions if isinstance(action[0], CapaRecord) and self.model_capas[action[0].id]["closure_rework"] is not None and action[1] in SECTION_APPROVALS]
        closure_rework_after_return_approval = [action for action in closure_rework_approval if f"returned-rework:{action[0].id}" in self.scenario_flags]
        deep_lateral = [
            action for action in actions
            if isinstance(action[0], CapaRecord)
            and self.model_capas[action[0].id]["state"] in {CapaState.EFFECTIVENESS_REVIEW, CapaState.CLOSURE_REVIEW, CapaState.CLOSURE_APPROVAL}
            and action[1] in {"cancel", "assign_section_author", "return_section", "return_from_closure"}
        ]
        weighted_unseen = forward_to_closure * 128 + deep_lateral * 512 + closure_assignment * 1024 + closure_return * 256 + closure_rework_return * 512 + closure_rework_after_return_approval * 1024 + closure_rework_approval * 32 + unseen * 16
        preferred = self._preferred_actions()
        record, transition = data.draw(
            st.one_of(
                st.sampled_from(weighted_unseen or actions), st.sampled_from(weighted_unseen or actions),
                st.sampled_from(weighted_unseen or actions), st.sampled_from(weighted_unseen or actions),
                st.sampled_from(weighted_unseen or actions), st.sampled_from(preferred),
                st.sampled_from(preferred), st.sampled_from(actions),
            ),
            label="valid action",
        )
        actor, params = self._actor_for(record, transition, data), self._params_for(record, transition, data)
        return {"op": "fire", "record": record.id, "transition": transition, "actor": actor, "params": params,
                "signatures": self._signatures(record, transition, actor, params, data), "armed_guard": None,
                "fault": None, "new_capa": None}

    def _fire_fault_step(self, data) -> dict[str, object]:
        actions = self._actions()
        if not actions:
            missing_id = f"missing-{data.draw(st.integers(min_value=1, max_value=1_000_000), label='missing record id')}"
            transition = data.draw(st.sampled_from(tuple(row[0] for row in EXPECTED_TRANSITIONS)), label="missing transition")
            actor = data.draw(st.sampled_from(tuple(self.identities)), label="missing-record actor")
            return {"op": "fire", "record": missing_id, "transition": transition, "actor": actor, "params": {}, "signatures": (), "armed_guard": None, "fault": "F1", "new_capa": None}
        signed = [(record, name) for record, name in actions if name not in {"start_effectiveness_review", "submit_for_closure_approval", "assign_section_author"}]
        unsigned = [(record, name) for record, name in actions if name in {"start_effectiveness_review", "submit_for_closure_approval", "assign_section_author"}]
        f12_actions = signed + unsigned
        approvals = [(record, name) for record, name in actions if name in SECTION_APPROVALS]
        guarded = [(record, name) for record, name in actions if name in GUARDS_BY_TRANSITION]
        high_triage = [(record, name) for record, name in actions if name in {"triage_no_action", "triage_correction_only"}]
        forbidden = [(record, name) for record, name in actions if self._forbidden_transitions(record)]
        faults = ["F1", "F2", "F3", "F4", "F6", "F7"] + (["F5"] if forbidden else []) + (["F9", "F10", "F13", "F14", "F15", "F17"] if signed else []) + (["F12"] if f12_actions else []) + (["F11"] if approvals else []) + (["F16"] if guarded else []) + (["F8"] if high_triage else [])
        missing = [fault for fault in faults if f"fault {fault}" not in self.seen_labels]
        fault = data.draw(st.sampled_from(tuple(missing * 32 + faults)), label="fire fault")
        if fault == "F1":
            missing_id = f"missing-{data.draw(st.integers(min_value=1, max_value=1_000_000), label='missing record id')}"
            transition = data.draw(st.sampled_from(tuple(row[0] for row in EXPECTED_TRANSITIONS)), label="missing transition")
            actor = data.draw(st.sampled_from(tuple(self.identities)), label="missing-record actor")
            return {"op": "fire", "record": missing_id, "transition": transition, "actor": actor, "params": {}, "signatures": (), "armed_guard": None, "fault": fault, "new_capa": None}
        if fault == "F8":
            record, transition = data.draw(st.sampled_from(high_triage), label="high triage")
            actor = data.draw(st.sampled_from(("qam", "qam2")), label="high-risk qam")
            params = {"risk_class": RiskClass.HIGH, "rationale": data.draw(st.sampled_from(("because", "evidence", "recorded")), label="high-risk rationale")}
            signatures = self._signatures(record, transition, actor, params, data)
            return {"op": "fire", "record": record.id, "transition": transition, "actor": actor, "params": params, "signatures": signatures, "armed_guard": None, "fault": fault, "new_capa": None}
        pool = approvals if fault == "F11" else guarded if fault == "F16" else f12_actions if fault == "F12" else signed if fault in {"F9", "F10", "F13", "F14", "F15", "F17"} else forbidden if fault == "F5" else actions
        record, transition = data.draw(st.sampled_from(pool), label="fault action")
        actor, params = self._actor_for(record, transition, data), self._params_for(record, transition, data)
        signatures = self._signatures(record, transition, actor, params, data)
        if fault == "F2": actor = "AGENT"
        elif fault == "F3": actor = "GHOST"
        elif fault == "F4":
            user_id = data.draw(st.sampled_from(tuple(self.users)), label="forged registered id")
            actor = ("FORGED", user_id, data.draw(st.sampled_from(tuple(role for role in Role if role not in self.users[user_id].roles)), label="forged extra role"))
        elif fault == "F5":
            forbidden_transition = data.draw(st.sampled_from(self._forbidden_transitions(record)), label="forbidden transition")
            return {"op": "fire", "record": record.id, "transition": forbidden_transition, "actor": self._actor_for_forbidden_transition(record, forbidden_transition, data), "params": {}, "signatures": (), "armed_guard": None, "fault": fault, "new_capa": None}
        elif fault == "F6":
            return self._f6_step(record, transition, params, signatures, data)
        elif fault == "F7":
            required = tuple(self._transition_row((self.model_events.get(record.id) or self.model_capas[record.id])["state"].value, transition)[5])
            changes = ["unknown"] + (["remove"] if required else []) + (["empty"] if {"rationale", "reason", "comment"}.intersection(params) else [])
            change = data.draw(st.sampled_from(tuple(changes)), label="invalid fire parameter")
            if change == "remove":
                removed = data.draw(st.sampled_from(required), label="removed parameter")
                changed = {name: value for name, value in params.items() if name != removed}
            elif change == "empty":
                empty = data.draw(st.sampled_from(tuple({"rationale", "reason", "comment"}.intersection(params))), label="empty parameter")
                changed = {**params, empty: ""}
            else:
                changed = {**params, "unknown": data.draw(st.sampled_from(("value", "other", "extra")), label="unknown parameter value")}
            if change != "remove":
                signatures = self._signatures(record, transition, actor, changed, data)
            params = changed
        elif fault == "F9":
            index = data.draw(st.integers(min_value=0, max_value=len(signatures) - 1), label="missing signature index")
            signatures = signatures[:index] + signatures[index + 1:]
        elif fault == "F10":
            index = data.draw(st.integers(min_value=0, max_value=len(signatures) - 1), label="duplicated signature index")
            signatures = signatures + (signatures[index],)
        elif fault == "F11": signatures = (signatures[0][:2] + (Meaning.APPROVED,) + signatures[0][3:],) + signatures[1:]
        elif fault == "F12":
            candidates = tuple(name for name, user in self.users.items() if user.roles and name not in {signature[0] for signature in signatures})
            signer = data.draw(st.sampled_from(candidates), label="extra signer")
            role = data.draw(st.sampled_from(tuple(self.users[signer].roles)), label="extra signer role")
            signatures = signatures + ((signer, role, Meaning.APPROVED, ""),)
        elif fault == "F13":
            index = data.draw(st.integers(min_value=0, max_value=len(signatures) - 1), label="wrong-role signature index")
            roles = tuple(role for role in Role if role not in self.users[signatures[index][0]].roles and role is not Role.SECTION_AUTHOR)
            signatures = signatures[:index] + (signatures[index][:1] + (data.draw(st.sampled_from(roles), label="unheld role"),) + signatures[index][2:],) + signatures[index + 1:]
        elif fault == "F14":
            index = data.draw(st.integers(min_value=0, max_value=len(signatures) - 1), label="wrong-hash signature index")
            mode = data.draw(st.sampled_from(("other transition", "other params")), label="wrong-hash kind")
            if mode == "other transition":
                other_transition = data.draw(st.sampled_from(tuple(name for name, *_ in EXPECTED_TRANSITIONS if name != transition)), label="other hash transition")
                hash_of = ("hash_of", other_transition, params)
            else:
                other_params = dict(params)
                if other_params:
                    name = data.draw(st.sampled_from(tuple(other_params)), label="other hash parameter")
                    value = other_params[name]
                    if isinstance(value, RiskClass): replacement = data.draw(st.sampled_from(tuple(item for item in RiskClass if item is not value)), label="other risk")
                    elif isinstance(value, bool): replacement = not value
                    elif isinstance(value, Section): replacement = data.draw(st.sampled_from(tuple(item for item in Section if item is not value)), label="other section")
                    elif name == "result": replacement = data.draw(st.sampled_from(tuple(item for item in ("fail", "inconclusive") if item != value)), label="other result")
                    elif name == "cause_basis": replacement = data.draw(st.sampled_from(tuple(item for item in ("root_cause", "probable_cause", "potential_cause") if item != value)), label="other cause basis")
                    else: replacement = data.draw(st.sampled_from(tuple(item for item in ("because", "evidence", "recorded", "other") if item != value)), label="other text parameter")
                    other_params[name] = replacement
                else:
                    other_params["other"] = data.draw(st.sampled_from(("params", "values")), label="other empty parameters")
                hash_of = ("hash_of", transition, other_params)
            signatures = signatures[:index] + (signatures[index] + (hash_of,),) + signatures[index + 1:]
        elif fault == "F15":
            index = data.draw(st.integers(min_value=0, max_value=len(signatures) - 1), label="wrong-meaning signature index")
            meaning = Meaning.APPROVED if signatures[index][2] is Meaning.REJECTED else Meaning.REJECTED
            signatures = signatures[:index] + (signatures[index][:2] + (meaning,) + signatures[index][3:],) + signatures[index + 1:]
        elif fault == "F16":
            return {"op": "fire", "record": record.id, "transition": transition, "actor": actor, "params": params, "signatures": signatures, "armed_guard": data.draw(st.sampled_from(GUARDS_BY_TRANSITION[transition]), label="armed guard"), "fault": fault, "new_capa": None}
        else:
            index = data.draw(st.integers(min_value=0, max_value=len(signatures) - 1), label="unregistered signature index")
            signatures = signatures[:index] + ((self.agent.name,) + signatures[index][1:],) + signatures[index + 1:]
        return {"op": "fire", "record": record.id, "transition": transition, "actor": actor, "params": params, "signatures": signatures, "armed_guard": None, "fault": fault, "new_capa": None}

    @rule(data=st.data(), drawn=st.integers(min_value=1, max_value=1_000_000))
    def valid_operation(self, data, drawn: int) -> None:
        if self._actions() and data.draw(st.sampled_from(("fire",) * 16 + ("receive",)), label="valid operation") == "fire":
            execute_step(self, self._valid_fire_step(data))
        else:
            execute_step(self, {"op": "receive", "actor": data.draw(st.sampled_from(("qam", "qam2")), label="receiving qam"), "event_id": self._event_id(drawn), "source": data.draw(st.sampled_from(SOURCES), label="source"), "fault": None})

    @rule(data=st.data(), drawn=st.integers(min_value=1, max_value=1_000_000))
    def receive_fault(self, data, drawn: int) -> None:
        fault, event_id = data.draw(st.sampled_from(("F2", "F3", "F4", "F6", "F7")), label="receive fault"), self._event_id(drawn)
        source, actor = data.draw(st.sampled_from(SOURCES), label="fault source"), None
        if fault == "F2": actor = "AGENT"
        elif fault == "F3": actor = "GHOST"
        elif fault == "F4":
            user_id = data.draw(st.sampled_from(tuple(self.users)), label="forged registered id")
            actor = ("FORGED", user_id, data.draw(st.sampled_from(tuple(role for role in Role if role not in self.users[user_id].roles)), label="forged extra role"))
        elif fault == "F6": actor = data.draw(st.sampled_from(tuple(name for name, user in self.users.items() if Role.QAM not in user.roles)), label="receive wrong-role actor")
        else:
            choices = ["empty_id", "empty_source"] + (["duplicate_id"] if self.machine.events else [])
            change, actor = data.draw(st.sampled_from(tuple(choices)), label="receive invalid parameter"), data.draw(st.sampled_from(("qam", "qam2")), label="receive invalid-param actor")
            if change == "duplicate_id":
                event_id = data.draw(st.sampled_from(tuple(self.machine.events)), label="duplicate event id")
                source = data.draw(st.sampled_from(tuple(value for value in SOURCES if value != self.machine.events[event_id].source)), label="other source")
            elif change == "empty_id": event_id = ""
            else: source = ""
        execute_step(self, {"op": "receive", "actor": actor, "event_id": event_id, "source": source, "fault": fault})

    @precondition(lambda self: bool(self._actions()))
    @rule(data=st.data())
    def valid_fire(self, data) -> None:
        execute_step(self, self._valid_fire_step(data))

    @precondition(lambda self: "scenario S3" not in self.seen_labels and any(isinstance(record, CapaRecord) and self._transition_row(self.model_capas[record.id]["state"].value, transition)[4] in {"capa_qam", "approver"} for record, transition in self._actions()))
    @rule(data=st.data())
    def qam_authority_fault(self, data) -> None:
        actions = [(record, transition) for record, transition in self._actions() if isinstance(record, CapaRecord) and self._transition_row(self.model_capas[record.id]["state"].value, transition)[4] in {"capa_qam", "approver"}]
        unseen_qam = [action for action in actions if self.model_capas[action[0].id]["qam_id"] not in self.s3_capa_qams]
        record, transition = data.draw(st.sampled_from(unseen_qam * 128 + actions), label="qam-authority F6 action")
        actor, params = self._actor_for(record, transition, data), self._params_for(record, transition, data)
        execute_step(self, self._f6_step(record, transition, params, self._signatures(record, transition, actor, params, data), data))

    @precondition(lambda self: bool(self._actions()) or "fault F1" not in self.seen_labels)
    @rule(data=st.data())
    def fire_fault(self, data) -> None:
        execute_step(self, self._fire_fault_step(data))

    @invariant()
    def I1_to_I7_after_every_step(self) -> None:
        assert all(entry.actor_kind == "human" and entry.actor_id in self.users and entry.actor_id != self.agent.name for entry in self.machine.trail.entries), "I1 only registered humans act"
        assert self.machine.trail.verify().ok and tuple(entry.seq for entry in self.machine.trail.entries) == tuple(range(1, len(self.machine.trail.entries) + 1)), "I4 valid append-only hash chain"
        for capa in self.machine.capas.values():
            for section in Section:
                revisions = [revision for revision in capa.revisions if revision.section is section]
                assert [revision.number for revision in revisions] == list(range(1, len(revisions) + 1)), "I5 revision numbers"
                assert revisions[0].supersedes is None and all(revision.supersedes == revision.number - 1 for revision in revisions[1:]), "I5 revision links"
                assert all(revision.status in {RevisionStatus.SIGNED, RevisionStatus.RETURNED} for revision in revisions[:-1]), "I5 only final revision can be open"
                for revision in revisions:
                    key = (capa.id, revision.section, revision.number)
                    if revision.status in {RevisionStatus.SIGNED, RevisionStatus.RETURNED}:
                        if key in self.terminal_revisions: assert revision == self.terminal_revisions[key], "I5 signed or returned revision changed"
                        self.terminal_revisions[key] = revision
        for key, expected in self.terminal_revisions.items():
            capa_id, section, number = key
            current = next((revision for revision in self.machine.capas[capa_id].revisions if revision.section is section and revision.number == number), None)
            assert current == expected, "I5 signed or returned revision lost, changed, or reopened"
        for capa in self.machine.capas.values():
            for section in Section:
                revisions = [revision for revision in capa.revisions if revision.section is section]
                for revision in revisions:
                    signer_ids = [signature.signer_id for signature in revision.signatures]
                    assert len(signer_ids) == len(set(signer_ids)), "I6 revision signer uniqueness"
                    if revision.status is RevisionStatus.SIGNED:
                        authored = [signature for signature in revision.signatures if signature.meaning is Meaning.AUTHORED]
                        assert len(authored) == 1 and authored[0].signer_id == revision.author_id and authored[0].role is Role.SECTION_AUTHOR, "I6 signed author"
                        assert all(not (signature.meaning is Meaning.APPROVED and signature.signer_id == revision.author_id) for signature in revision.signatures), "I6 author cannot approve"
                    if revision.status is RevisionStatus.RETURNED: assert revision.signatures and revision.signatures[0].signer_id != revision.author_id, "I6 return signer separation"
                    for signature in revision.signatures:
                        assert signature.signer_id in self.users and signature.signer_id != self.agent.name, "I6 registered revision signer"
                        assert (signature.role in self.users[signature.signer_id].roles) if signature.role is not Role.SECTION_AUTHOR else signature.signer_id == revision.author_id, "I6 revision signer role"
        for entry in self.machine.trail.entries:
            signer_ids = [signature.signer_id for signature in entry.signatures]
            assert len(signer_ids) == len(set(signer_ids)), "I6 trail signer uniqueness"
            for signature in entry.signatures:
                assert signature.signer_id in self.users and signature.signer_id != self.agent.name, "I6 registered trail signer"
                assert (signature.role in self.users[signature.signer_id].roles) if signature.role is not Role.SECTION_AUTHOR else any(revision.author_id == signature.signer_id for capa in self.machine.capas.values() for revision in capa.revisions), "I6 trail signer role"
        assert set(self.machine.events) == set(self.model_events) and set(self.machine.capas) == set(self.model_capas) and set(self.machine.events).isdisjoint(self.machine.capas), "I7 record ids"
        for record_id, model in self.model_events.items():
            record = self.machine.events[record_id]
            assert (record.state, record.risk_class, record.capa_id) == (model["state"], model["risk_class"], model["capa_id"]), "I7 event fields"
        for record_id, model in self.model_capas.items():
            record = self.machine.capas[record_id]
            assert (record.state, record.risk_class, record.qam_id, record.owner_id, dict(record.section_authors), record.closure_rework, record.event_ids) == (model["state"], model["risk_class"], model["qam_id"], model["owner_id"], model["section_authors"], model["closure_rework"], model["event_ids"]), "I7 CAPA fields"


TestStateMachineProperties = pytest.mark.req(
    "CA-a", "CA-c", "CA-f", "CA-r", "ISO-4.2.5", "FDA-11"
)(StateMachineProperties.TestCase)
TestStateMachineProperties.settings = SETTINGS


def run_walk(walk: tuple[dict[str, object], ...], registry: set[str]) -> None:
    """Run literal steps, resolving only CAPA references from prior accepted opens."""
    context = StateMachineProperties()
    context.build_machine()
    context.registry = registry
    for original in walk:
        step = dict(original)
        if step["op"] == "fire":
            params = dict(step["params"])
            step["record"] = context.capa_refs.get(step["record"], step["record"])
            for name in ("duplicate_of", "successor_id"):
                if name in params:
                    params[name] = context.capa_refs.get(params[name], params[name])
            step["params"] = params
        execute_step(context, step)


# Declared walks (amendment 6, step 5). Literal data in the step format above, written by
# Claude at the PO's request (delivery 2). Named steps and prefixes are literal constants
# reused by concatenation; nothing here is computed from ALLOWED_PAIRS, EXPECTED_TRANSITIONS,
# the fault list, the scenarios or the machine. Default CAPA: low risk, CAPA QAM "qam",
# owner "owner" (so every section author is "owner" and the approver is the CAPA QAM).

AUTHOR_OWNER = ("owner", Role.SECTION_AUTHOR, Meaning.AUTHORED, "")
QAM_APPROVED = ("qam", Role.QAM, Meaning.APPROVED, "")
QAM2_APPROVED = ("qam2", Role.QAM, Meaning.APPROVED, "")
HOQ_APPROVED = ("hoq", Role.HOQ, Meaning.APPROVED, "")
HOQ2_APPROVED = ("hoq2", Role.HOQ, Meaning.APPROVED, "")
QAM_REJECTED_GAP = ("qam", Role.QAM, Meaning.REJECTED, "gap")

RECEIVE_E1 = {"op": "receive", "actor": "qam", "event_id": "E1", "source": "audit_finding", "fault": None}
RECEIVE_E2 = {"op": "receive", "actor": "qam", "event_id": "E2", "source": "complaint", "fault": None}
OPEN_E1_C1 = {"op": "fire", "record": "E1", "transition": "triage_open_capa", "actor": "qam",
              "params": {"risk_class": RiskClass.LOW, "rationale": "because", "owner_id": "owner"},
              "signatures": (QAM_APPROVED,), "armed_guard": None, "fault": None, "new_capa": "C1"}
APPROVE_PROBLEM_RISK_C1 = {"op": "fire", "record": "C1", "transition": "approve_problem_risk", "actor": "qam", "params": {},
                           "signatures": (AUTHOR_OWNER, QAM_APPROVED), "armed_guard": None, "fault": None, "new_capa": None}
APPROVE_CONTAINMENT_C1 = {"op": "fire", "record": "C1", "transition": "approve_containment", "actor": "qam", "params": {"containment_needed": True},
                          "signatures": (AUTHOR_OWNER, QAM_APPROVED), "armed_guard": None, "fault": None, "new_capa": None}
APPROVE_INVESTIGATION_C1 = {"op": "fire", "record": "C1", "transition": "approve_investigation", "actor": "qam", "params": {"cause_basis": "root_cause"},
                            "signatures": (AUTHOR_OWNER, QAM_APPROVED), "armed_guard": None, "fault": None, "new_capa": None}
APPROVE_ACTION_PLAN_C1 = {"op": "fire", "record": "C1", "transition": "approve_action_plan", "actor": "qam", "params": {},
                          "signatures": (AUTHOR_OWNER, QAM_APPROVED), "armed_guard": None, "fault": None, "new_capa": None}
APPROVE_IMPLEMENTATION_C1 = {"op": "fire", "record": "C1", "transition": "approve_implementation", "actor": "qam", "params": {},
                             "signatures": (AUTHOR_OWNER, QAM_APPROVED), "armed_guard": None, "fault": None, "new_capa": None}
START_EFFECTIVENESS_C1 = {"op": "fire", "record": "C1", "transition": "start_effectiveness_review", "actor": "owner", "params": {"trigger": "window_elapsed"},
                          "signatures": (), "armed_guard": None, "fault": None, "new_capa": None}
APPROVE_EFFECTIVENESS_PASS_C1 = {"op": "fire", "record": "C1", "transition": "approve_effectiveness_pass", "actor": "qam", "params": {},
                                 "signatures": (AUTHOR_OWNER, QAM_APPROVED), "armed_guard": None, "fault": None, "new_capa": None}
APPROVE_EFFECTIVENESS_FAIL_C1 = {"op": "fire", "record": "C1", "transition": "approve_effectiveness_fail", "actor": "qam", "params": {"result": "fail", "reason": "evidence"},
                                 "signatures": (AUTHOR_OWNER, QAM_APPROVED), "armed_guard": None, "fault": None, "new_capa": None}
SUBMIT_CLOSURE_C1 = {"op": "fire", "record": "C1", "transition": "submit_for_closure_approval", "actor": "owner", "params": {},
                     "signatures": (), "armed_guard": None, "fault": None, "new_capa": None}
APPROVE_CLOSURE_C1 = {"op": "fire", "record": "C1", "transition": "approve_closure", "actor": "qam", "params": {},
                      "signatures": (QAM_APPROVED,), "armed_guard": None, "fault": None, "new_capa": None}
RETURN_SECTION_C1 = {"op": "fire", "record": "C1", "transition": "return_section", "actor": "qam", "params": {"comment": "gap"},
                     "signatures": (QAM_REJECTED_GAP,), "armed_guard": None, "fault": None, "new_capa": None}
ASSIGN_EFFECTIVENESS_AUTHOR_C1 = {"op": "fire", "record": "C1", "transition": "assign_section_author", "actor": "qam",
                                  "params": {"section": Section.EFFECTIVENESS, "author_id": "owner"},
                                  "signatures": (), "armed_guard": None, "fault": None, "new_capa": None}
CANCEL_C1 = {"op": "fire", "record": "C1", "transition": "cancel", "actor": "qam", "params": {"reason": "opened_in_error"},
             "signatures": (QAM_APPROVED, HOQ_APPROVED), "armed_guard": None, "fault": None, "new_capa": None}

TO_PROBLEM_RISK = (RECEIVE_E1, OPEN_E1_C1)
TO_CONTAINMENT = TO_PROBLEM_RISK + (APPROVE_PROBLEM_RISK_C1,)
TO_INVESTIGATION = TO_CONTAINMENT + (APPROVE_CONTAINMENT_C1,)
TO_ACTION_PLANNING = TO_INVESTIGATION + (APPROVE_INVESTIGATION_C1,)
TO_IMPLEMENTATION = TO_ACTION_PLANNING + (APPROVE_ACTION_PLAN_C1,)
TO_EFFECTIVENESS_PENDING = TO_IMPLEMENTATION + (APPROVE_IMPLEMENTATION_C1,)
TO_EFFECTIVENESS_REVIEW = TO_EFFECTIVENESS_PENDING + (START_EFFECTIVENESS_C1,)
TO_CLOSURE_REVIEW = TO_EFFECTIVENESS_REVIEW + (APPROVE_EFFECTIVENESS_PASS_C1,)
TO_CLOSURE_APPROVAL = TO_CLOSURE_REVIEW + (SUBMIT_CLOSURE_C1,)

# The five event pairs: no action, correction only then verified, open CAPA, duplicate.
WALK_EVENT_TRIAGE = (
    RECEIVE_E1,
    {"op": "fire", "record": "E1", "transition": "triage_no_action", "actor": "qam",
     "params": {"risk_class": RiskClass.LOW, "rationale": "because"},
     "signatures": (QAM_APPROVED,), "armed_guard": None, "fault": None, "new_capa": None},
    {"op": "receive", "actor": "qam2", "event_id": "E2", "source": "complaint", "fault": None},
    {"op": "fire", "record": "E2", "transition": "triage_correction_only", "actor": "qam2",
     "params": {"risk_class": RiskClass.MEDIUM, "rationale": "evidence"},
     "signatures": (QAM2_APPROVED,), "armed_guard": None, "fault": None, "new_capa": None},
    {"op": "fire", "record": "E2", "transition": "correction_verified", "actor": "qam2",
     "params": {"rationale": "recorded"},
     "signatures": (QAM2_APPROVED,), "armed_guard": None, "fault": None, "new_capa": None},
    {"op": "receive", "actor": "qam", "event_id": "E3", "source": "ncr", "fault": None},
    {"op": "fire", "record": "E3", "transition": "triage_open_capa", "actor": "qam",
     "params": {"risk_class": RiskClass.MEDIUM, "rationale": "because", "owner_id": "owner"},
     "signatures": (QAM_APPROVED,), "armed_guard": None, "fault": None, "new_capa": "C1"},
    {"op": "receive", "actor": "qam", "event_id": "E4", "source": "audit_finding", "fault": None},
    {"op": "fire", "record": "E4", "transition": "triage_duplicate", "actor": "qam",
     "params": {"risk_class": RiskClass.MEDIUM, "rationale": "evidence", "duplicate_of": "C1"},
     "signatures": (QAM_APPROVED,), "armed_guard": None, "fault": None, "new_capa": None},
)

# Every forward approval up to CLOSED, with assign_section_author in each of the 9 open states.
WALK_FORWARD_WITH_ASSIGNMENTS = TO_PROBLEM_RISK + (
    ASSIGN_EFFECTIVENESS_AUTHOR_C1, APPROVE_PROBLEM_RISK_C1,
    ASSIGN_EFFECTIVENESS_AUTHOR_C1, APPROVE_CONTAINMENT_C1,
    ASSIGN_EFFECTIVENESS_AUTHOR_C1, APPROVE_INVESTIGATION_C1,
    ASSIGN_EFFECTIVENESS_AUTHOR_C1, APPROVE_ACTION_PLAN_C1,
    ASSIGN_EFFECTIVENESS_AUTHOR_C1, APPROVE_IMPLEMENTATION_C1,
    ASSIGN_EFFECTIVENESS_AUTHOR_C1, START_EFFECTIVENESS_C1,
    ASSIGN_EFFECTIVENESS_AUTHOR_C1, APPROVE_EFFECTIVENESS_PASS_C1,
    ASSIGN_EFFECTIVENESS_AUTHOR_C1, SUBMIT_CLOSURE_C1,
    ASSIGN_EFFECTIVENESS_AUTHOR_C1, APPROVE_CLOSURE_C1,
)

# Effectiveness fail sends the CAPA back to INVESTIGATION (S7: its signed revision is re-opened).
WALK_EFFECTIVENESS_FAIL = TO_EFFECTIVENESS_REVIEW + (APPROVE_EFFECTIVENESS_FAIL_C1,)

# return_section in each of the six section states, each followed by the approval of the new revision.
WALK_RETURN_EVERY_SECTION = TO_PROBLEM_RISK + (
    RETURN_SECTION_C1, APPROVE_PROBLEM_RISK_C1,
    RETURN_SECTION_C1, APPROVE_CONTAINMENT_C1,
    RETURN_SECTION_C1, APPROVE_INVESTIGATION_C1,
    RETURN_SECTION_C1, APPROVE_ACTION_PLAN_C1,
    RETURN_SECTION_C1, APPROVE_IMPLEMENTATION_C1,
    START_EFFECTIVENESS_C1, RETURN_SECTION_C1, APPROVE_EFFECTIVENESS_PASS_C1,
)

# S5: return_from_closure to action_plan, then its approval ends in CLOSURE_REVIEW.
# S6: return_from_closure to investigation, return_section during that rework, then the
# approval ends in CLOSURE_REVIEW. S7: both returns re-open a signed section.
WALK_CLOSURE_REWORK = TO_CLOSURE_APPROVAL + (
    {"op": "fire", "record": "C1", "transition": "return_from_closure", "actor": "qam",
     "params": {"target_section": Section.ACTION_PLAN, "comment": "gap"},
     "signatures": (QAM_REJECTED_GAP,), "armed_guard": None, "fault": None, "new_capa": None},
    APPROVE_ACTION_PLAN_C1,
    SUBMIT_CLOSURE_C1,
    {"op": "fire", "record": "C1", "transition": "return_from_closure", "actor": "qam",
     "params": {"target_section": Section.INVESTIGATION, "comment": "gap"},
     "signatures": (QAM_REJECTED_GAP,), "armed_guard": None, "fault": None, "new_capa": None},
    RETURN_SECTION_C1,
    APPROVE_INVESTIGATION_C1,
)

# S1 (high risk, probable cause, approver = CAPA QAM, HoQ co-signature by hoq) and
# S2 (hoq2 co-signs the high-risk closure in the same walk).
WALK_HIGH_RISK = (
    RECEIVE_E1,
    {"op": "fire", "record": "E1", "transition": "triage_open_capa", "actor": "qam",
     "params": {"risk_class": RiskClass.HIGH, "rationale": "because", "owner_id": "owner"},
     "signatures": (QAM_APPROVED,), "armed_guard": None, "fault": None, "new_capa": "C1"},
    APPROVE_PROBLEM_RISK_C1,
    # High risk without containment needs a HoQ co-signature.
    {"op": "fire", "record": "C1", "transition": "approve_containment", "actor": "qam", "params": {"containment_needed": False},
     "signatures": (AUTHOR_OWNER, QAM_APPROVED, HOQ_APPROVED), "armed_guard": None, "fault": None, "new_capa": None},
    {"op": "fire", "record": "C1", "transition": "approve_investigation", "actor": "qam", "params": {"cause_basis": "probable_cause"},
     "signatures": (AUTHOR_OWNER, QAM_APPROVED, HOQ_APPROVED), "armed_guard": None, "fault": None, "new_capa": None},
    APPROVE_ACTION_PLAN_C1,
    APPROVE_IMPLEMENTATION_C1,
    START_EFFECTIVENESS_C1,
    APPROVE_EFFECTIVENESS_PASS_C1,
    SUBMIT_CLOSURE_C1,
    {"op": "fire", "record": "C1", "transition": "approve_closure", "actor": "qam", "params": {},
     "signatures": (QAM_APPROVED, HOQ2_APPROVED), "armed_guard": None, "fault": None, "new_capa": None},
)

# S3: qam2 fires an approver transition on qam's CAPA, and qam on qam2's CAPA (F6, wrong_role).
WALK_OTHER_QAM = TO_PROBLEM_RISK + (
    {"op": "receive", "actor": "qam2", "event_id": "E2", "source": "complaint", "fault": None},
    {"op": "fire", "record": "E2", "transition": "triage_open_capa", "actor": "qam2",
     "params": {"risk_class": RiskClass.LOW, "rationale": "because", "owner_id": "owner"},
     "signatures": (QAM2_APPROVED,), "armed_guard": None, "fault": None, "new_capa": "C2"},
    # Only the actor changes: the signatures stay those of the valid call by the CAPA QAM.
    {"op": "fire", "record": "C1", "transition": "approve_problem_risk", "actor": "qam2", "params": {},
     "signatures": (AUTHOR_OWNER, QAM_APPROVED), "armed_guard": None, "fault": "F6", "new_capa": None},
    {"op": "fire", "record": "C2", "transition": "approve_problem_risk", "actor": "qam", "params": {},
     "signatures": (AUTHOR_OWNER, QAM2_APPROVED), "armed_guard": None, "fault": "F6", "new_capa": None},
)

# An assigned author is the one who must sign the section (not the owner).
WALK_ASSIGNED_AUTHOR_SIGNS = TO_PROBLEM_RISK + (
    {"op": "fire", "record": "C1", "transition": "assign_section_author", "actor": "qam",
     "params": {"section": Section.PROBLEM_RISK, "author_id": "sme"},
     "signatures": (), "armed_guard": None, "fault": None, "new_capa": None},
    {"op": "fire", "record": "C1", "transition": "approve_problem_risk", "actor": "qam", "params": {},
     "signatures": (("sme", Role.SECTION_AUTHOR, Meaning.AUTHORED, ""), QAM_APPROVED), "armed_guard": None, "fault": None, "new_capa": None},
)

# When the section author is the CAPA QAM, a HoQ approves the section.
WALK_HOQ_APPROVES_WHEN_AUTHOR_IS_CAPA_QAM = (
    RECEIVE_E1,
    {"op": "fire", "record": "E1", "transition": "triage_open_capa", "actor": "qam",
     "params": {"risk_class": RiskClass.LOW, "rationale": "because", "owner_id": "qam"},
     "signatures": (QAM_APPROVED,), "armed_guard": None, "fault": None, "new_capa": "C1"},
    {"op": "fire", "record": "C1", "transition": "approve_problem_risk", "actor": "hoq", "params": {},
     "signatures": (("qam", Role.SECTION_AUTHOR, Meaning.AUTHORED, ""), HOQ_APPROVED), "armed_guard": None, "fault": None, "new_capa": None},
)

# S4: the owner (so the section author) is the CAPA QAM; cancel from a section state is accepted.
WALK_CANCEL_AUTHOR_IS_CAPA_QAM = (
    RECEIVE_E1,
    {"op": "fire", "record": "E1", "transition": "triage_open_capa", "actor": "qam",
     "params": {"risk_class": RiskClass.LOW, "rationale": "because", "owner_id": "qam"},
     "signatures": (QAM_APPROVED,), "armed_guard": None, "fault": None, "new_capa": "C1"},
    CANCEL_C1,
)

# cancel from each of the 9 open states.
WALK_CANCEL_PROBLEM_RISK = TO_PROBLEM_RISK + (CANCEL_C1,)
WALK_CANCEL_CONTAINMENT = TO_CONTAINMENT + (CANCEL_C1,)
WALK_CANCEL_INVESTIGATION = TO_INVESTIGATION + (CANCEL_C1,)
WALK_CANCEL_ACTION_PLANNING = TO_ACTION_PLANNING + (CANCEL_C1,)
WALK_CANCEL_IMPLEMENTATION = TO_IMPLEMENTATION + (CANCEL_C1,)
WALK_CANCEL_EFFECTIVENESS_PENDING = TO_EFFECTIVENESS_PENDING + (CANCEL_C1,)
WALK_CANCEL_EFFECTIVENESS_REVIEW = TO_EFFECTIVENESS_REVIEW + (CANCEL_C1,)
WALK_CANCEL_CLOSURE_REVIEW = TO_CLOSURE_REVIEW + (CANCEL_C1,)
WALK_CANCEL_CLOSURE_APPROVAL = TO_CLOSURE_APPROVAL + (CANCEL_C1,)

# Faults: each one change to a valid call, written out in full. Unless noted, the valid call is
# approve_problem_risk on C1 by qam with (AUTHOR_OWNER, QAM_APPROVED).
WALK_FAULTS = TO_PROBLEM_RISK + (
    # F1: the valid call is assign_section_author on C1 (it needs no signatures); only the record differs.
    {"op": "fire", "record": "missing-1", "transition": "assign_section_author", "actor": "qam",
     "params": {"section": Section.EFFECTIVENESS, "author_id": "owner"},
     "signatures": (), "armed_guard": None, "fault": "F1", "new_capa": None},
    {"op": "receive", "actor": "AGENT", "event_id": "E9", "source": "audit_finding", "fault": "F2"},
    {"op": "receive", "actor": "GHOST", "event_id": "E9", "source": "audit_finding", "fault": "F3"},
    {"op": "receive", "actor": ("FORGED", "qam", Role.HOQ), "event_id": "E9", "source": "audit_finding", "fault": "F4"},
    {"op": "fire", "record": "C1", "transition": "approve_containment", "actor": "qam", "params": {"containment_needed": True},
     "signatures": (AUTHOR_OWNER, QAM_APPROVED), "armed_guard": None, "fault": "F5", "new_capa": None},
    {"op": "receive", "actor": "viewer", "event_id": "E9", "source": "audit_finding", "fault": "F6"},
    {"op": "receive", "actor": "qam", "event_id": "E1", "source": "complaint", "fault": "F7"},
    {"op": "fire", "record": "C1", "transition": "approve_problem_risk", "actor": "qam", "params": {},
     "signatures": (AUTHOR_OWNER,), "armed_guard": None, "fault": "F9", "new_capa": None},
    {"op": "fire", "record": "C1", "transition": "approve_problem_risk", "actor": "qam", "params": {},
     "signatures": (AUTHOR_OWNER, QAM_APPROVED, QAM_APPROVED), "armed_guard": None, "fault": "F10", "new_capa": None},
    {"op": "fire", "record": "C1", "transition": "approve_problem_risk", "actor": "qam", "params": {},
     "signatures": (("owner", Role.SECTION_AUTHOR, Meaning.APPROVED, ""), QAM_APPROVED), "armed_guard": None, "fault": "F11", "new_capa": None},
    {"op": "fire", "record": "C1", "transition": "approve_problem_risk", "actor": "qam", "params": {},
     "signatures": (AUTHOR_OWNER, QAM_APPROVED, HOQ_APPROVED), "armed_guard": None, "fault": "F12", "new_capa": None},
    {"op": "fire", "record": "C1", "transition": "approve_problem_risk", "actor": "qam", "params": {},
     "signatures": (AUTHOR_OWNER, ("qam", Role.QAM, Meaning.REJECTED, "")), "armed_guard": None, "fault": "F15", "new_capa": None},
    RECEIVE_E2,
    # F8: the valid call is triage_no_action on E2 with risk low or medium.
    {"op": "fire", "record": "E2", "transition": "triage_no_action", "actor": "qam",
     "params": {"risk_class": RiskClass.HIGH, "rationale": "because"},
     "signatures": (QAM_APPROVED,), "armed_guard": None, "fault": "F8", "new_capa": None},
    # F16: the valid call is triage_open_capa on E2; one of its guards is armed to fail.
    {"op": "fire", "record": "E2", "transition": "triage_open_capa", "actor": "qam",
     "params": {"risk_class": RiskClass.LOW, "rationale": "because", "owner_id": "owner"},
     "signatures": (QAM_APPROVED,), "armed_guard": "containment_decision_recorded", "fault": "F16", "new_capa": None},
)

# Faults whose label is reached by exactly one step, the last step of its walk (criterion 10).
WALK_FAULT_F13 = TO_PROBLEM_RISK + (
    {"op": "fire", "record": "C1", "transition": "approve_problem_risk", "actor": "qam", "params": {},
     "signatures": (AUTHOR_OWNER, ("qam", Role.HOQ, Meaning.APPROVED, "")), "armed_guard": None, "fault": "F13", "new_capa": None},
)
WALK_FAULT_F14 = TO_PROBLEM_RISK + (
    {"op": "fire", "record": "C1", "transition": "approve_problem_risk", "actor": "qam", "params": {},
     "signatures": (("owner", Role.SECTION_AUTHOR, Meaning.AUTHORED, "", ("hash_of", "approve_containment", {"containment_needed": True})), QAM_APPROVED),
     "armed_guard": None, "fault": "F14", "new_capa": None},
)
WALK_FAULT_F17 = TO_PROBLEM_RISK + (
    {"op": "fire", "record": "C1", "transition": "approve_problem_risk", "actor": "qam", "params": {},
     "signatures": (AUTHOR_OWNER, ("test-agent", Role.QAM, Meaning.APPROVED, "")), "armed_guard": None, "fault": "F17", "new_capa": None},
)

DECLARED_WALKS = (
    WALK_EVENT_TRIAGE, WALK_FORWARD_WITH_ASSIGNMENTS, WALK_EFFECTIVENESS_FAIL, WALK_RETURN_EVERY_SECTION,
    WALK_CLOSURE_REWORK, WALK_HIGH_RISK, WALK_OTHER_QAM, WALK_CANCEL_AUTHOR_IS_CAPA_QAM,
    WALK_ASSIGNED_AUTHOR_SIGNS, WALK_HOQ_APPROVES_WHEN_AUTHOR_IS_CAPA_QAM,
    WALK_CANCEL_PROBLEM_RISK, WALK_CANCEL_CONTAINMENT, WALK_CANCEL_INVESTIGATION, WALK_CANCEL_ACTION_PLANNING,
    WALK_CANCEL_IMPLEMENTATION, WALK_CANCEL_EFFECTIVENESS_PENDING, WALK_CANCEL_EFFECTIVENESS_REVIEW,
    WALK_CANCEL_CLOSURE_REVIEW, WALK_CANCEL_CLOSURE_APPROVAL,
    WALK_FAULTS, WALK_FAULT_F13, WALK_FAULT_F14, WALK_FAULT_F17,
)


@pytest.mark.req("CA-a", "CA-c", "CA-f", "CA-r", "ISO-4.2.5", "FDA-11")
def test_declared_walks() -> None:
    WALK_REGISTRY.clear()
    for walk in DECLARED_WALKS:
        run_walk(walk, WALK_REGISTRY)
    missing = sorted(REQUIRED_LABELS - WALK_REGISTRY)
    assert not missing, "COVERAGE missing: " + "; ".join(missing)


@pytest.mark.req("CA-a", "CA-c", "CA-f", "CA-r", "ISO-4.2.5", "FDA-11")
def test_generator_health() -> None:
    # The generator's path depends on interpreter state left by earlier tests in the same process,
    # so the floors are checked in a fresh interpreter, where the run is the committed seed's run.
    if os.environ.get("CAPA_GENERATOR_HEALTH_CHILD") != "1":
        child = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"{__file__}::test_generator_health"],
            env={**os.environ, "CAPA_GENERATOR_HEALTH_CHILD": "1"}, capture_output=True, text=True, timeout=600,
        )
        assert child.returncode == 0, child.stdout[-4000:] + child.stderr[-2000:]
        return
    global PUBLIC_CALLS
    REGISTRY.clear(); PUBLIC_CALLS = 0
    run_state_machine_as_test(StateMachineProperties, settings=SETTINGS)
    pairs = sorted(label for label in REQUIRED_LABELS if label.startswith("pair ") and label not in REGISTRY)
    faults = sorted(label for label in REQUIRED_LABELS if label.startswith("fault ") and label not in REGISTRY)
    scenarios = sorted(label for label in REQUIRED_LABELS if label.startswith("scenario ") and label not in REGISTRY)
    assert PUBLIC_CALLS >= PUBLIC_CALL_FLOOR, f"HEALTH calls {PUBLIC_CALLS} (floor {PUBLIC_CALL_FLOOR})"
    assert 40 - len(pairs) >= PAIR_FLOOR, f"HEALTH pairs {40 - len(pairs)} of 40 (floor {PAIR_FLOOR}), missing: {'; '.join(pairs)}"
    assert 17 - len(faults) >= FAULT_FLOOR, f"HEALTH faults {17 - len(faults)} of 17 (floor {FAULT_FLOOR}), missing: {'; '.join(faults)}"
    assert 7 - len(scenarios) >= SCENARIO_FLOOR, f"HEALTH scenarios {7 - len(scenarios)} of 7 (floor {SCENARIO_FLOOR}), missing: {'; '.join(scenarios)}"
