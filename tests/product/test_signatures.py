from __future__ import annotations

from dataclasses import replace

import pytest

from capa.model import CapaState, Meaning, RiskClass, Role, Section, User
from capa.signatures import Signature, SimulatedIdentity, sign, signed_payload_hash
from capa.state_machine import StateMachine, TransitionRejected
from tests.product.conftest import advance, event_details, make_signatures, open_capa, record_for_pair, save_investigation, save_section


SIGNATURE_OPERATIONS = (
    ("TRIAGE_REVIEW", "triage_no_action"), ("TRIAGE_REVIEW", "triage_correction_only"),
    ("CORRECTION_OPEN", "correction_verified"), ("TRIAGE_REVIEW", "triage_duplicate"),
    ("TRIAGE_REVIEW", "triage_open_capa"), ("PROBLEM_RISK", "approve_problem_risk"),
    ("CONTAINMENT", "approve_containment"), ("INVESTIGATION", "approve_investigation"),
    ("ACTION_PLANNING", "approve_action_plan"), ("IMPLEMENTATION", "approve_implementation"),
    ("EFFECTIVENESS_REVIEW", "approve_effectiveness_pass"),
    ("EFFECTIVENESS_REVIEW", "approve_effectiveness_fail"), ("PROBLEM_RISK", "return_section"),
    ("CLOSURE_APPROVAL", "approve_closure"), ("CLOSURE_APPROVAL", "return_from_closure"),
    ("PROBLEM_RISK", "cancel"),
)


def _state(name):
    return CapaState[name] if name in CapaState.__members__ else __import__("capa.model", fromlist=["EventState"]).EventState[name]


@pytest.mark.req("FDA-11")
def test_unknown_or_forged_actor_rejected(machine, identities, users):
    unknown = SimulatedIdentity(User("missing", "Missing", frozenset({Role.QAM})))
    forged = SimulatedIdentity(replace(users["owner"], id="qam", roles=frozenset({Role.QAM})))
    for identity in (unknown, forged):
        with pytest.raises(TransitionRejected, match="unknown_actor"):
            machine.receive_event(identity, f"receive-{id(identity)}", event_details())
        event = machine.receive_event(identities["qam"], f"open-{id(identity)}", event_details())
        params = {"risk_class": RiskClass.LOW, "rationale": "why", "owner_id": "owner"}
        with pytest.raises(TransitionRejected, match="unknown_actor"):
            machine.fire(event.id, "triage_open_capa", identity, make_signatures(machine, event, "triage_open_capa", "qam", identities, **params), **params)
        capa = advance(machine, identities, open_capa(machine, identities, event_id=f"capa-{id(identity)}"), CapaState.CLOSURE_APPROVAL)
        with pytest.raises(TransitionRejected, match="unknown_actor"):
            machine.fire(capa.id, "approve_closure", identity, make_signatures(machine, capa, "approve_closure", "qam", identities))
    event = machine.receive_event(identities["qam"], "signature", event_details())
    params = {"risk_class": RiskClass.LOW, "rationale": "why"}
    bad = Signature("missing", Role.QAM, Meaning.APPROVED, machine.clock(), "", signed_payload_hash(event, "triage_no_action", params))
    with pytest.raises(TransitionRejected, match="invalid_signature"):
        machine.fire(event.id, "triage_no_action", identities["qam"], (bad,), **params)


@pytest.mark.req("CA-r", "FDA-11")
def test_missing_signature_rejected(machine, identities):
    for state_name, transition in SIGNATURE_OPERATIONS:
        record, params = record_for_pair(machine, identities, transition, _state(state_name))
        signatures = make_signatures(machine, record, transition, "qam", identities, **params)
        for index in range(len(signatures)):
            with pytest.raises(TransitionRejected, match="missing_signature"):
                machine.fire(record.id, transition, identities["qam"], signatures[:index] + signatures[index + 1:], **params)
    for risk in (RiskClass.LOW, RiskClass.MEDIUM):
        capa = advance(machine, identities, open_capa(machine, identities, risk=risk), CapaState.CLOSURE_APPROVAL)
        machine.fire(capa.id, "approve_closure", identities["qam"], make_signatures(machine, capa, "approve_closure", "qam", identities))
        capa = advance(machine, identities, open_capa(machine, identities, risk=risk), CapaState.CONTAINMENT)
        capa = save_section(machine, identities, capa)
        values = {"containment_needed": False}
        machine.fire(capa.id, "approve_containment", identities["qam"], make_signatures(machine, capa, "approve_containment", "qam", identities, **values), **values)
        capa = advance(machine, identities, open_capa(machine, identities, risk=risk), CapaState.INVESTIGATION)
        values = {"cause_basis": "probable_cause"}
        capa = save_investigation(machine, identities, capa, "probable_cause")
        machine.fire(capa.id, "approve_investigation", identities["qam"], make_signatures(machine, capa, "approve_investigation", "qam", identities, **values), **values)
    high = advance(machine, identities, open_capa(machine, identities, risk=RiskClass.HIGH), CapaState.CLOSURE_APPROVAL)
    with pytest.raises(TransitionRejected, match="missing_signature"):
        machine.fire(high.id, "approve_closure", identities["qam"], make_signatures(machine, high, "approve_closure", "qam", identities)[:1])
    for transition, target, values in (
        ("approve_containment", CapaState.CONTAINMENT, {"containment_needed": False}),
        ("approve_investigation", CapaState.INVESTIGATION, {"cause_basis": "probable_cause"}),
    ):
        high = advance(machine, identities, open_capa(machine, identities, risk=RiskClass.HIGH), target)
        high = save_section(machine, identities, high, values.get("cause_basis", "root_cause"))
        signatures = make_signatures(machine, high, transition, "qam", identities, **values)
        with pytest.raises(TransitionRejected, match="missing_signature"):
            machine.fire(high.id, transition, identities["qam"], signatures[:-1], **values)
    for transition, values in (("approve_containment", {"containment_needed": True}), ("approve_investigation", {"cause_basis": "root_cause"}), ("approve_investigation", {"cause_basis": "potential_cause"})):
        target = CapaState.CONTAINMENT if transition == "approve_containment" else CapaState.INVESTIGATION
        capa = advance(machine, identities, open_capa(machine, identities, risk=RiskClass.HIGH), target)
        capa = save_section(machine, identities, capa, values.get("cause_basis", "root_cause"))
        machine.fire(capa.id, transition, identities["qam"], make_signatures(machine, capa, transition, "qam", identities, **values), **values)
    capa = advance(machine, identities, open_capa(machine, identities), CapaState.INVESTIGATION)
    for values in ({}, {"cause_basis": "other"}):
        with pytest.raises(TransitionRejected, match="invalid_params"):
            machine.fire(capa.id, "approve_investigation", identities["qam"], (), **values)


@pytest.mark.req("CA-r", "FDA-11")
def test_separation_of_duties(machine, identities):
    capa = save_section(machine, identities, open_capa(machine, identities, owner_id="qam"))
    digest = signed_payload_hash(capa, "approve_problem_risk", {})
    author_and_qam = (
        sign(identities["qam"], Role.SECTION_AUTHOR, Meaning.AUTHORED, digest, machine.clock),
        sign(identities["qam"], Role.QAM, Meaning.APPROVED, digest, machine.clock),
    )
    with pytest.raises(TransitionRejected, match="separation_of_duties"):
        machine.fire(capa.id, "approve_problem_risk", identities["hoq"], author_and_qam)
    hoq_approval = (
        sign(identities["qam"], Role.SECTION_AUTHOR, Meaning.AUTHORED, digest, machine.clock),
        sign(identities["hoq"], Role.HOQ, Meaning.APPROVED, digest, machine.clock),
    )
    assert machine.fire(capa.id, "approve_problem_risk", identities["hoq"], hoq_approval).state == CapaState.CONTAINMENT
    dual = User("dual", "Dual Role", frozenset({Role.QAM, Role.HOQ}))
    dual_identities = {**identities, "dual": SimulatedIdentity(dual)}
    dual_machine = StateMachine({**machine.users, "dual": dual}, machine.clock)
    event = dual_machine.receive_event(dual_identities["dual"], "dual-event", event_details())
    opening = {"risk_class": RiskClass.HIGH, "rationale": "why", "owner_id": "owner"}
    local = dual_machine.fire(event.id, "triage_open_capa", dual_identities["dual"], make_signatures(dual_machine, event, "triage_open_capa", "dual", dual_identities, **opening), **opening)
    initial = dual_machine.capas[local.capa_id]
    for transition, params in (("approve_closure", {}), ("cancel", {"reason": "opened_in_error"})):
        local = dual_machine.capas[initial.id]
        if transition == "approve_closure":
            for name, values in (("approve_problem_risk", {}), ("approve_containment", {"containment_needed": True}), ("approve_investigation", {"cause_basis": "root_cause"}), ("approve_action_plan", {}), ("approve_implementation", {}), ("start_effectiveness_review", {"trigger": "window_elapsed"}), ("approve_effectiveness_pass", {}), ("submit_for_closure_approval", {})):
                local = dual_machine.capas[local.id]
                if name.startswith("approve_"):
                    local = save_section(dual_machine, dual_identities, local, values.get("cause_basis", "root_cause"))
                local = dual_machine.fire(local.id, name, dual_identities["dual"], make_signatures(dual_machine, local, name, "dual", dual_identities, **values), **values)
        digest = signed_payload_hash(local, transition, params)
        duplicate = (sign(dual_identities["dual"], Role.QAM, Meaning.APPROVED, digest, dual_machine.clock), sign(dual_identities["dual"], Role.HOQ, Meaning.APPROVED, digest, dual_machine.clock))
        with pytest.raises(TransitionRejected, match="separation_of_duties"):
            dual_machine.fire(local.id, transition, dual_identities["dual"], duplicate, **params)
    for transition, target, params in (("approve_containment", CapaState.CONTAINMENT, {"containment_needed": False}), ("approve_investigation", CapaState.INVESTIGATION, {"cause_basis": "probable_cause"})):
        local = advance(machine, identities, open_capa(machine, identities, risk=RiskClass.HIGH), target)
        section = next(item for item in Section if item.state == target)
        local = machine.fire(local.id, "assign_section_author", identities["qam"], section=section, author_id="qam")
        local = save_section(machine, identities, local, params.get("cause_basis", "root_cause"))
        valid = make_signatures(machine, local, transition, "hoq", identities, **params)
        assert len(valid) == 2 and machine.fire(local.id, transition, identities["hoq"], valid, **params)
        local = advance(machine, identities, open_capa(machine, identities, risk=RiskClass.HIGH), target)
        local = machine.fire(local.id, "assign_section_author", identities["qam"], section=section, author_id="qam")
        local = save_section(machine, identities, local, params.get("cause_basis", "root_cause"))
        valid = make_signatures(machine, local, transition, "hoq", identities, **params)
        extra = valid + (sign(identities["hoq2"], Role.HOQ, Meaning.APPROVED, signed_payload_hash(local, transition, params), machine.clock),)
        with pytest.raises(TransitionRejected, match="invalid_signature"):
            machine.fire(local.id, transition, identities["hoq"], extra, **params)
    local = advance(machine, identities, open_capa(machine, identities, risk=RiskClass.HIGH), CapaState.CONTAINMENT)
    local = machine.fire(local.id, "assign_section_author", identities["qam"], section=Section.CONTAINMENT, author_id="hoq")
    local = save_section(machine, identities, local)
    values = {"containment_needed": False}
    digest = signed_payload_hash(local, "approve_containment", values)
    hoq2_cosigned = (
        sign(identities["hoq"], Role.SECTION_AUTHOR, Meaning.AUTHORED, digest, machine.clock),
        sign(identities["qam"], Role.QAM, Meaning.APPROVED, digest, machine.clock),
        sign(identities["hoq2"], Role.HOQ, Meaning.APPROVED, digest, machine.clock),
    )
    assert machine.fire(local.id, "approve_containment", identities["qam"], hoq2_cosigned, **values).state == CapaState.INVESTIGATION
    high = advance(machine, identities, open_capa(machine, identities, risk=RiskClass.HIGH), CapaState.CLOSURE_APPROVAL)
    signatures = (sign(identities["qam"], Role.QAM, Meaning.APPROVED, signed_payload_hash(high, "approve_closure", {}), machine.clock), sign(identities["hoq2"], Role.HOQ, Meaning.APPROVED, signed_payload_hash(high, "approve_closure", {}), machine.clock))
    assert machine.fire(high.id, "approve_closure", identities["qam"], signatures).state == CapaState.CLOSED


@pytest.mark.req("CA-c", "FDA-11")
def test_invalid_signature_rejected(machine, identities):
    event = machine.receive_event(identities["qam"], "event", event_details())
    params = {"risk_class": RiskClass.LOW, "rationale": "why"}
    digest = signed_payload_hash(event, "triage_no_action", params)
    cases = [
        (sign(identities["viewer"], Role.QAM, Meaning.APPROVED, digest, machine.clock),),
        (sign(identities["qam"], Role.QAM, Meaning.AUTHORED, digest, machine.clock),),
        (sign(identities["qam"], Role.QAM, Meaning.APPROVED, signed_payload_hash(event, "triage_correction_only", params), machine.clock),),
        (sign(identities["qam"], Role.QAM, Meaning.APPROVED, signed_payload_hash(event, "triage_no_action", {"risk_class": RiskClass.LOW, "rationale": "other"}), machine.clock),),
    ]
    for signatures in cases:
        with pytest.raises(TransitionRejected, match="invalid_signature"):
            machine.fire(event.id, "triage_no_action", identities["qam"], signatures, **params)
    capa = save_section(machine, identities, open_capa(machine, identities))
    digest = signed_payload_hash(capa, "approve_problem_risk", {})
    non_author = (sign(identities["sme"], Role.SECTION_AUTHOR, Meaning.AUTHORED, digest, machine.clock), sign(identities["qam"], Role.QAM, Meaning.APPROVED, digest, machine.clock))
    qam2 = (sign(identities["owner"], Role.SECTION_AUTHOR, Meaning.AUTHORED, digest, machine.clock), sign(identities["qam2"], Role.QAM, Meaning.APPROVED, digest, machine.clock))
    for signatures in (non_author, qam2):
        with pytest.raises(TransitionRejected, match="invalid_signature"):
            machine.fire(capa.id, "approve_problem_risk", identities["qam"], signatures)
    wrong_author_meaning = (
        sign(identities["owner"], Role.SECTION_AUTHOR, Meaning.REJECTED, digest, machine.clock),
        sign(identities["qam"], Role.QAM, Meaning.APPROVED, digest, machine.clock),
    )
    with pytest.raises(TransitionRejected, match="invalid_signature"):
        machine.fire(capa.id, "approve_problem_risk", identities["qam"], wrong_author_meaning)
    qam2_author = open_capa(machine, identities, event_id="qam2-author", owner_id="qam2")
    qam2_author_digest = signed_payload_hash(qam2_author, "approve_problem_risk", {})
    wrong_author_role = (
        sign(identities["qam2"], Role.QAM, Meaning.AUTHORED, qam2_author_digest, machine.clock),
        sign(identities["qam"], Role.QAM, Meaning.APPROVED, qam2_author_digest, machine.clock),
    )
    with pytest.raises(TransitionRejected, match="invalid_signature"):
        machine.fire(qam2_author.id, "approve_problem_risk", identities["qam"], wrong_author_role)
    other_actor = (sign(identities["owner"], Role.SECTION_AUTHOR, Meaning.AUTHORED, digest, machine.clock), sign(identities["qam2"], Role.QAM, Meaning.APPROVED, digest, machine.clock))
    with pytest.raises(TransitionRejected, match="invalid_signature"):
        machine.fire(capa.id, "approve_problem_risk", identities["qam"], other_actor)
    good = make_signatures(machine, capa, "approve_problem_risk", "qam", identities)
    extra = sign(identities["hoq"], Role.HOQ, Meaning.APPROVED, digest, machine.clock)
    with pytest.raises(TransitionRejected, match="invalid_signature"):
        machine.fire(capa.id, "approve_problem_risk", identities["qam"], good + (extra,))
    signed = machine.fire(capa.id, "approve_problem_risk", identities["qam"], good)
    with pytest.raises(TransitionRejected, match="invalid_signature"):
        machine.fire(signed.id, "approve_containment", identities["qam"], good, containment_needed=True)
