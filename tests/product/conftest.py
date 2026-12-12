from __future__ import annotations

from datetime import datetime, timezone

import pytest

from capa.model import CapaState, Meaning, RiskClass, Role, Section, User
from capa.signatures import SimulatedIdentity, sign, signed_payload_hash
from capa.state_machine import SECTION_APPROVALS, StateMachine


@pytest.fixture
def clock():
    return lambda: datetime(2026, 11, 16, 12, 0, tzinfo=timezone.utc)


@pytest.fixture
def users():
    return {
        "qam": User("qam", "QA Manager", frozenset({Role.QAM})),
        "qam2": User("qam2", "Other QA Manager", frozenset({Role.QAM})),
        "hoq": User("hoq", "Head of Quality", frozenset({Role.HOQ})),
        "hoq2": User("hoq2", "Second Head of Quality", frozenset({Role.HOQ})),
        "owner": User("owner", "CAPA Owner", frozenset()),
        "sme": User("sme", "Subject Expert", frozenset()),
        "viewer": User("viewer", "Viewer", frozenset({Role.VIEWER})),
        "admin": User("admin", "Admin", frozenset({Role.ADMIN})),
    }


@pytest.fixture
def identities(users):
    return {user_id: SimulatedIdentity(user) for user_id, user in users.items()}


@pytest.fixture
def machine(users, clock):
    return StateMachine(users, clock)


def make_signatures(machine, record, transition, actor_id, identities, **params):
    """Make valid signatures for one operation; tests alter them where needed."""
    actor = identities[actor_id]
    digest = signed_payload_hash(record, transition, params)
    if transition.startswith("triage_") or transition == "correction_verified":
        return (sign(actor, Role.QAM, Meaning.APPROVED, digest, machine.clock),)
    if transition in {
        "approve_problem_risk", "approve_containment", "approve_investigation",
        "approve_action_plan", "approve_implementation", "approve_effectiveness_pass",
        "approve_effectiveness_fail",
    }:
        section = next(section for section in Section if section.state == record.state)
        author_id = dict(record.section_authors).get(section, record.owner_id)
        signatures = [
            sign(identities[author_id], Role.SECTION_AUTHOR, Meaning.AUTHORED, digest, machine.clock)
        ]
        approver_role = Role.HOQ if author_id == record.qam_id else Role.QAM
        signatures.append(sign(actor, approver_role, Meaning.APPROVED, digest, machine.clock))
        needs_hoq = (
            transition == "approve_containment"
            and record.risk_class == RiskClass.HIGH
            and not params["containment_needed"]
        ) or (
            transition == "approve_investigation"
            and record.risk_class == RiskClass.HIGH
            and params["cause_basis"] == "probable_cause"
        )
        if needs_hoq and approver_role != Role.HOQ:
            signatures.append(sign(identities["hoq"], Role.HOQ, Meaning.APPROVED, digest, machine.clock))
        return tuple(signatures)
    if transition == "return_section":
        section = next(section for section in Section if section.state == record.state)
        author_id = dict(record.section_authors).get(section, record.owner_id)
        role = Role.HOQ if author_id == record.qam_id else Role.QAM
        return (sign(actor, role, Meaning.REJECTED, digest, machine.clock, params["comment"]),)
    if transition == "return_from_closure":
        return (sign(actor, Role.QAM, Meaning.REJECTED, digest, machine.clock, params["comment"]),)
    if transition == "approve_closure":
        signatures = [sign(actor, Role.QAM, Meaning.APPROVED, digest, machine.clock)]
        if record.risk_class == RiskClass.HIGH:
            signatures.append(sign(identities["hoq"], Role.HOQ, Meaning.APPROVED, digest, machine.clock))
        return tuple(signatures)
    if transition == "cancel":
        return (
            sign(actor, Role.QAM, Meaning.APPROVED, digest, machine.clock),
            sign(identities["hoq"], Role.HOQ, Meaning.APPROVED, digest, machine.clock),
        )
    return ()


SECTION_CONTENT = {
    Section.PROBLEM_RISK: {"statement": "The occlusion alarm did not sound.", "severity": 4, "occurrence": 2, "risk_change_reason": None},
    Section.CONTAINMENT: {"actions": [{"id": "C1", "description": "Quarantine lot L-4471", "owner": None, "done_on": None, "result": None}], "none_needed_reason": None, "evidence": ["Hold record H-1"]},
    Section.ACTION_PLAN: {"actions": [], "cause_dispositions": [{"cause_id": "RC1", "disposition": "addressed", "reason": None}], "risk_file_update": {"needed": False, "reason": "No new hazard", "record": None}},
    Section.IMPLEMENTATION: {"actions": [{"action_id": "A1", "status": "done", "completed_on": "2026-11-10", "evidence": ["Work order W-1"]}]},
    Section.EFFECTIVENESS: {"checks": [{"id": "E1", "action_ids": ["A1"], "metric": "Alarm failures", "baseline": "3 a month", "target": "0", "data_source": "Complaints", "window_start": None, "window_end": None, "result": "pass", "data": None, "decided_on": None}]},
}


def save_section(machine, identities, capa, cause_basis="root_cause"):
    """Save a complete content for the CAPA's current section as its author; return the record."""
    capa = machine.capas[capa.id]
    section = next(section for section in Section if section.state == capa.state)
    if section == Section.INVESTIGATION:
        return save_investigation(machine, identities, capa, cause_basis)
    author_id = dict(capa.section_authors).get(section, capa.owner_id)
    return machine.save_section_content(capa.id, identities[author_id], SECTION_CONTENT[section], "section documented")


def investigation_content(cause_basis="root_cause"):
    """A stored investigation that passes every INVESTIGATION approval guard for this basis."""
    return {
        "method": "5_whys",
        "hypotheses": [
            {"id": "H1", "text": "Seal material degraded", "verification": "Tensile test of returned seals",
             "outcome": "open" if cause_basis == "probable_cause" else "confirmed", "evidence": ["Test report TR-12"]},
            {"id": "H2", "text": "Torque setting drifted", "verification": "Torque log review",
             "outcome": "ruled_out", "evidence": ["Torque log 2026-W40"]},
        ],
        "root_causes": [{"id": "RC1", "text": "Seal supplier changed the elastomer", "evidence": ["Supplier notice SN-3"]}] if cause_basis == "root_cause" else [],
        "potential_causes": [{"id": "PC1", "text": "Seal elastomer may age early", "evidence": ["Trend report T-4"]}] if cause_basis == "potential_cause" else [],
        "scope_extension": [{"item": "Lot 2026-118 of the same seal", "affected": False, "evidence": ["Inspection record IR-7"]}],
        "root_cause_not_found": {"steps": "Returned seals tested; torque logs reviewed.", "probable_cause_ids": ["H1"], "approved_by": None} if cause_basis == "probable_cause" else None,
    }



def event_details(source="audit_finding", **changes):
    """Valid details of a quality event (schema version 1); keyword arguments replace fields."""
    details = {
        "schema_version": "1", "source": source, "received_on": "2026-11-01",
        "product": "Infusion pump X200", "lot": "L-4471",
        "description": "The occlusion alarm did not sound during an infusion.",
    }
    details.update(changes)
    return details


def save_investigation(machine, identities, capa, cause_basis="root_cause"):
    """Save investigation_content(cause_basis) as the section author; return the updated record."""
    author_id = dict(capa.section_authors).get(Section.INVESTIGATION, capa.owner_id)
    return machine.save_section_content(capa.id, identities[author_id], investigation_content(cause_basis), "investigation documented")


def open_capa(machine, identities, *, risk=RiskClass.LOW, event_id="E-1", owner_id="owner"):
    if event_id in machine.events:
        event_id = f"E-{len(machine.events) + 1}"
    event = machine.receive_event(identities["qam"], event_id, event_details())
    params = {"risk_class": risk, "rationale": "documented rationale", "owner_id": owner_id}
    signatures = make_signatures(machine, event, "triage_open_capa", "qam", identities, **params)
    opened = machine.fire(event.id, "triage_open_capa", identities["qam"], signatures, **params)
    return machine.capas[opened.capa_id]


def advance(machine, identities, capa, target):
    """Advance a CAPA through the normal path to the requested state."""
    sequence = (
        (CapaState.PROBLEM_RISK, "approve_problem_risk", {}),
        (CapaState.CONTAINMENT, "approve_containment", {"containment_needed": True}),
        (CapaState.INVESTIGATION, "approve_investigation", {"cause_basis": "root_cause"}),
        (CapaState.ACTION_PLANNING, "approve_action_plan", {}),
        (CapaState.IMPLEMENTATION, "approve_implementation", {}),
        (CapaState.EFFECTIVENESS_PENDING, "start_effectiveness_review", {"trigger": "window_elapsed"}),
        (CapaState.EFFECTIVENESS_REVIEW, "approve_effectiveness_pass", {}),
        (CapaState.CLOSURE_REVIEW, "submit_for_closure_approval", {}),
    )
    for state, transition, params in sequence:
        capa = machine.capas[capa.id]
        if capa.state == target:
            return capa
        assert capa.state == state
        if transition.startswith("approve_"):
            capa = save_section(machine, identities, capa, params.get("cause_basis", "root_cause"))
        signatures = make_signatures(machine, capa, transition, "qam", identities, **params)
        machine.fire(capa.id, transition, identities["qam"], signatures, **params)
    return machine.capas[capa.id]


def params_for(transition, *, duplicate_of="CAPA-0001"):
    return {
        "triage_no_action": {"risk_class": RiskClass.LOW, "rationale": "rationale"},
        "triage_correction_only": {"risk_class": RiskClass.LOW, "rationale": "rationale"},
        "correction_verified": {"rationale": "verified"},
        "triage_duplicate": {
            "risk_class": RiskClass.LOW,
            "rationale": "rationale",
            "duplicate_of": duplicate_of,
        },
        "triage_open_capa": {
            "risk_class": RiskClass.LOW,
            "rationale": "rationale",
            "owner_id": "owner",
        },
        "approve_containment": {"containment_needed": True},
        "approve_investigation": {"cause_basis": "root_cause"},
        "start_effectiveness_review": {"trigger": "window_elapsed"},
        "approve_effectiveness_fail": {"result": "fail", "reason": "failure evidence"},
        "return_section": {"comment": "return comments"},
        "return_from_closure": {"target_section": Section.PROBLEM_RISK, "comment": "closure gap"},
        "cancel": {"reason": "opened_in_error"},
        "assign_section_author": {"section": Section.INVESTIGATION, "author_id": "sme"},
    }.get(transition, {})


def record_for_pair(machine, identities, transition, state):
    """Create a real record in an allowed source state and its valid operation values."""
    from capa.model import EventState

    if isinstance(state, EventState):
        if transition == "triage_duplicate":
            open_capa(machine, identities, event_id="supporting-event")
            event = machine.receive_event(identities["qam"], f"event-{len(machine.events) + 1}", event_details())
        else:
            event = machine.receive_event(identities["qam"], f"event-{len(machine.events) + 1}", event_details())
        if state == EventState.CORRECTION_OPEN:
            setup = params_for("triage_correction_only")
            signatures = make_signatures(machine, event, "triage_correction_only", "qam", identities, **setup)
            event = machine.fire(event.id, "triage_correction_only", identities["qam"], signatures, **setup)
        return event, params_for(transition)
    capa = advance(machine, identities, open_capa(machine, identities), state)
    if transition in SECTION_APPROVALS or transition == "return_section":
        capa = save_section(machine, identities, capa, params_for(transition).get("cause_basis", "root_cause"))
    return capa, params_for(transition)
