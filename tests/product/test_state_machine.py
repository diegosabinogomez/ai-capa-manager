from __future__ import annotations

from dataclasses import replace

import pytest

from capa.model import AgentActor, CapaState, EventState, Meaning, RiskClass, Role, Section
from capa.signatures import sign, signed_payload_hash
from capa.state_machine import TRANSITIONS, StateMachine, TransitionRejected
from tests.product.conftest import advance, event_details, make_signatures, open_capa, params_for, record_for_pair, save_investigation, save_section


EVENT_STATE_NAMES = (
    "TRIAGE_REVIEW", "CORRECTION_OPEN", "EVENT_CLOSED", "LINKED_TO_CAPA", "CAPA_OPENED",
)
CAPA_STATE_NAMES = (
    "PROBLEM_RISK", "CONTAINMENT", "INVESTIGATION", "ACTION_PLANNING", "IMPLEMENTATION",
    "EFFECTIVENESS_PENDING", "EFFECTIVENESS_REVIEW", "CLOSURE_REVIEW", "CLOSURE_APPROVAL",
    "CLOSED", "CANCELLED",
)
EVENT_TERMINALS = ("EVENT_CLOSED", "LINKED_TO_CAPA", "CAPA_OPENED")
CAPA_TERMINALS = ("CLOSED", "CANCELLED")
OPEN_CAPA_STATES = (
    "PROBLEM_RISK", "CONTAINMENT", "INVESTIGATION", "ACTION_PLANNING", "IMPLEMENTATION",
    "EFFECTIVENESS_PENDING", "EFFECTIVENESS_REVIEW", "CLOSURE_REVIEW", "CLOSURE_APPROVAL",
)
SECTION_STATES = (
    "PROBLEM_RISK", "CONTAINMENT", "INVESTIGATION", "ACTION_PLANNING", "IMPLEMENTATION",
    "EFFECTIVENESS_REVIEW",
)

# This is the transition table in spec step 4, deliberately independent of capa.state_machine.
EXPECTED_TRANSITIONS = (
    ("triage_no_action", "event", ("TRIAGE_REVIEW",), ("EVENT_CLOSED",), "qam", ("risk_class", "rationale"), ("qam_approved",)),
    ("triage_correction_only", "event", ("TRIAGE_REVIEW",), ("CORRECTION_OPEN",), "qam", ("risk_class", "rationale"), ("qam_approved",)),
    ("correction_verified", "event", ("CORRECTION_OPEN",), ("EVENT_CLOSED",), "qam", ("rationale",), ("qam_approved",)),
    ("triage_duplicate", "event", ("TRIAGE_REVIEW",), ("LINKED_TO_CAPA",), "qam", ("risk_class", "rationale", "duplicate_of"), ("qam_approved",)),
    ("triage_open_capa", "event", ("TRIAGE_REVIEW",), ("CAPA_OPENED",), "qam", ("risk_class", "rationale", "owner_id"), ("qam_approved",)),
    ("approve_problem_risk", "capa", ("PROBLEM_RISK",), ("CONTAINMENT", "CLOSURE_REVIEW"), "approver", (), ("author", "approver")),
    ("approve_containment", "capa", ("CONTAINMENT",), ("INVESTIGATION", "CLOSURE_REVIEW"), "approver", ("containment_needed",), ("author", "approver", "hoq_if_high_no_containment")),
    ("approve_investigation", "capa", ("INVESTIGATION",), ("ACTION_PLANNING", "CLOSURE_REVIEW"), "approver", ("cause_basis",), ("author", "approver", "hoq_if_high_probable")),
    ("approve_action_plan", "capa", ("ACTION_PLANNING",), ("IMPLEMENTATION", "CLOSURE_REVIEW"), "approver", (), ("author", "approver")),
    ("approve_implementation", "capa", ("IMPLEMENTATION",), ("EFFECTIVENESS_PENDING", "CLOSURE_REVIEW"), "approver", (), ("author", "approver")),
    ("start_effectiveness_review", "capa", ("EFFECTIVENESS_PENDING",), ("EFFECTIVENESS_REVIEW",), "owner_or_qam", ("trigger",), ()),
    ("approve_effectiveness_pass", "capa", ("EFFECTIVENESS_REVIEW",), ("CLOSURE_REVIEW",), "approver", (), ("author", "approver")),
    ("approve_effectiveness_fail", "capa", ("EFFECTIVENESS_REVIEW",), ("INVESTIGATION",), "approver", ("result", "reason"), ("author", "approver")),
    ("return_section", "capa", SECTION_STATES, SECTION_STATES, "approver", ("comment",), ("approver_rejected",)),
    ("submit_for_closure_approval", "capa", ("CLOSURE_REVIEW",), ("CLOSURE_APPROVAL",), "owner_or_qam", (), ()),
    ("approve_closure", "capa", ("CLOSURE_APPROVAL",), ("CLOSED",), "capa_qam", (), ("qam_approved", "hoq_if_high")),
    ("return_from_closure", "capa", ("CLOSURE_APPROVAL",), SECTION_STATES, "capa_qam", ("target_section", "comment"), ("qam_rejected",)),
    ("cancel", "capa", OPEN_CAPA_STATES, ("CANCELLED",), "capa_qam", ("reason",), ("qam_approved", "hoq_approved")),
    ("assign_section_author", "capa", OPEN_CAPA_STATES, OPEN_CAPA_STATES, "capa_qam", ("section", "author_id"), ()),
)

ALLOWED_PAIRS = (
    ("TRIAGE_REVIEW", "triage_no_action"), ("TRIAGE_REVIEW", "triage_correction_only"),
    ("CORRECTION_OPEN", "correction_verified"), ("TRIAGE_REVIEW", "triage_duplicate"),
    ("TRIAGE_REVIEW", "triage_open_capa"), ("PROBLEM_RISK", "approve_problem_risk"),
    ("CONTAINMENT", "approve_containment"), ("INVESTIGATION", "approve_investigation"),
    ("ACTION_PLANNING", "approve_action_plan"), ("IMPLEMENTATION", "approve_implementation"),
    ("EFFECTIVENESS_PENDING", "start_effectiveness_review"),
    ("EFFECTIVENESS_REVIEW", "approve_effectiveness_pass"),
    ("EFFECTIVENESS_REVIEW", "approve_effectiveness_fail"),
    ("PROBLEM_RISK", "return_section"), ("CONTAINMENT", "return_section"),
    ("INVESTIGATION", "return_section"), ("ACTION_PLANNING", "return_section"),
    ("IMPLEMENTATION", "return_section"), ("EFFECTIVENESS_REVIEW", "return_section"),
    ("CLOSURE_REVIEW", "submit_for_closure_approval"), ("CLOSURE_APPROVAL", "approve_closure"),
    ("CLOSURE_APPROVAL", "return_from_closure"),
    ("PROBLEM_RISK", "cancel"), ("CONTAINMENT", "cancel"), ("INVESTIGATION", "cancel"),
    ("ACTION_PLANNING", "cancel"), ("IMPLEMENTATION", "cancel"),
    ("EFFECTIVENESS_PENDING", "cancel"), ("EFFECTIVENESS_REVIEW", "cancel"),
    ("CLOSURE_REVIEW", "cancel"), ("CLOSURE_APPROVAL", "cancel"),
    ("PROBLEM_RISK", "assign_section_author"), ("CONTAINMENT", "assign_section_author"),
    ("INVESTIGATION", "assign_section_author"), ("ACTION_PLANNING", "assign_section_author"),
    ("IMPLEMENTATION", "assign_section_author"), ("EFFECTIVENESS_PENDING", "assign_section_author"),
    ("EFFECTIVENESS_REVIEW", "assign_section_author"), ("CLOSURE_REVIEW", "assign_section_author"),
    ("CLOSURE_APPROVAL", "assign_section_author"),
)

FIRED_TARGETS = {
    ("TRIAGE_REVIEW", "triage_no_action"): "EVENT_CLOSED",
    ("TRIAGE_REVIEW", "triage_correction_only"): "CORRECTION_OPEN",
    ("CORRECTION_OPEN", "correction_verified"): "EVENT_CLOSED",
    ("TRIAGE_REVIEW", "triage_duplicate"): "LINKED_TO_CAPA",
    ("TRIAGE_REVIEW", "triage_open_capa"): "CAPA_OPENED",
    ("PROBLEM_RISK", "approve_problem_risk"): "CONTAINMENT",
    ("CONTAINMENT", "approve_containment"): "INVESTIGATION",
    ("INVESTIGATION", "approve_investigation"): "ACTION_PLANNING",
    ("ACTION_PLANNING", "approve_action_plan"): "IMPLEMENTATION",
    ("IMPLEMENTATION", "approve_implementation"): "EFFECTIVENESS_PENDING",
    ("EFFECTIVENESS_PENDING", "start_effectiveness_review"): "EFFECTIVENESS_REVIEW",
    ("EFFECTIVENESS_REVIEW", "approve_effectiveness_pass"): "CLOSURE_REVIEW",
    ("EFFECTIVENESS_REVIEW", "approve_effectiveness_fail"): "INVESTIGATION",
    ("PROBLEM_RISK", "return_section"): "PROBLEM_RISK",
    ("CONTAINMENT", "return_section"): "CONTAINMENT",
    ("INVESTIGATION", "return_section"): "INVESTIGATION",
    ("ACTION_PLANNING", "return_section"): "ACTION_PLANNING",
    ("IMPLEMENTATION", "return_section"): "IMPLEMENTATION",
    ("EFFECTIVENESS_REVIEW", "return_section"): "EFFECTIVENESS_REVIEW",
    ("CLOSURE_REVIEW", "submit_for_closure_approval"): "CLOSURE_APPROVAL",
    ("CLOSURE_APPROVAL", "approve_closure"): "CLOSED",
    ("CLOSURE_APPROVAL", "return_from_closure"): "PROBLEM_RISK",
    ("PROBLEM_RISK", "cancel"): "CANCELLED", ("CONTAINMENT", "cancel"): "CANCELLED",
    ("INVESTIGATION", "cancel"): "CANCELLED", ("ACTION_PLANNING", "cancel"): "CANCELLED",
    ("IMPLEMENTATION", "cancel"): "CANCELLED", ("EFFECTIVENESS_PENDING", "cancel"): "CANCELLED",
    ("EFFECTIVENESS_REVIEW", "cancel"): "CANCELLED", ("CLOSURE_REVIEW", "cancel"): "CANCELLED",
    ("CLOSURE_APPROVAL", "cancel"): "CANCELLED",
    ("PROBLEM_RISK", "assign_section_author"): "PROBLEM_RISK",
    ("CONTAINMENT", "assign_section_author"): "CONTAINMENT",
    ("INVESTIGATION", "assign_section_author"): "INVESTIGATION",
    ("ACTION_PLANNING", "assign_section_author"): "ACTION_PLANNING",
    ("IMPLEMENTATION", "assign_section_author"): "IMPLEMENTATION",
    ("EFFECTIVENESS_PENDING", "assign_section_author"): "EFFECTIVENESS_PENDING",
    ("EFFECTIVENESS_REVIEW", "assign_section_author"): "EFFECTIVENESS_REVIEW",
    ("CLOSURE_REVIEW", "assign_section_author"): "CLOSURE_REVIEW",
    ("CLOSURE_APPROVAL", "assign_section_author"): "CLOSURE_APPROVAL",
}


def _state(name):
    return EventState[name] if name in EVENT_STATE_NAMES else CapaState[name]


def _record_in_state(machine, identities, state_name):
    state = _state(state_name)
    if isinstance(state, EventState):
        event = machine.receive_event(identities["qam"], "event", event_details())
        if state == EventState.TRIAGE_REVIEW:
            return event
        if state == EventState.CORRECTION_OPEN:
            params = params_for("triage_correction_only")
            return machine.fire(event.id, "triage_correction_only", identities["qam"], make_signatures(machine, event, "triage_correction_only", "qam", identities, **params), **params)
        if state == EventState.EVENT_CLOSED:
            params = params_for("triage_no_action")
            return machine.fire(event.id, "triage_no_action", identities["qam"], make_signatures(machine, event, "triage_no_action", "qam", identities, **params), **params)
        if state == EventState.LINKED_TO_CAPA:
            open_capa(machine, identities, event_id="other")
            params = params_for("triage_duplicate")
            return machine.fire(event.id, "triage_duplicate", identities["qam"], make_signatures(machine, event, "triage_duplicate", "qam", identities, **params), **params)
        return machine.fire(event.id, "triage_open_capa", identities["qam"], make_signatures(machine, event, "triage_open_capa", "qam", identities, **params_for("triage_open_capa")), **params_for("triage_open_capa"))
    capa = advance(machine, identities, open_capa(machine, identities), state)
    if state == CapaState.CLOSED:
        params = {}
        return machine.fire(capa.id, "approve_closure", identities["qam"], make_signatures(machine, capa, "approve_closure", "qam", identities, **params), **params)
    if state == CapaState.CANCELLED:
        params = {"reason": "opened_in_error"}
        return machine.fire(capa.id, "cancel", identities["qam"], make_signatures(machine, capa, "cancel", "qam", identities, **params), **params)
    return capa


@pytest.mark.req("CA-a", "CA-c", "CA-f")
def test_states_and_transitions_match_spec():
    actual = tuple(
        (
            spec.name, spec.record_kind, tuple(state.value for state in spec.from_states),
            tuple(state.value for state in spec.targets), spec.fired_by, spec.params,
            spec.required_signatures,
        )
        for spec in TRANSITIONS
    )
    assert tuple(state.value for state in EventState) == EVENT_STATE_NAMES
    assert tuple(state.value for state in CapaState) == CAPA_STATE_NAMES
    assert {state.value for state in EventState if state in {EventState.EVENT_CLOSED, EventState.LINKED_TO_CAPA, EventState.CAPA_OPENED}} == set(EVENT_TERMINALS)
    assert {state.value for state in CapaState if state in {CapaState.CLOSED, CapaState.CANCELLED}} == set(CAPA_TERMINALS)
    assert actual == EXPECTED_TRANSITIONS
    assert tuple((state.value, spec.name) for spec in TRANSITIONS for state in spec.from_states) == ALLOWED_PAIRS


@pytest.mark.req("CA-a", "CA-c", "CA-f", "CA-r")
@pytest.mark.parametrize("state_name,transition", ALLOWED_PAIRS)
def test_allowed_transition_fires(state_name, transition, machine, identities):
    record, params = record_for_pair(machine, identities, transition, _state(state_name))
    if transition == "return_from_closure":
        params = {"target_section": Section.PROBLEM_RISK, "comment": "closure gap"}
    before_entries = len(machine.trail.entries)
    before_revision_count = len(record.revisions) if hasattr(record, "revisions") else 0
    signatures = make_signatures(machine, record, transition, "qam", identities, **params)
    result = machine.fire(record.id, transition, identities["qam"], signatures, **params)
    assert result.state.value == FIRED_TARGETS[(state_name, transition)]
    assert len(machine.trail.entries) == before_entries + (2 if transition == "triage_open_capa" else 1)
    if transition == "triage_duplicate":
        assert result.capa_id == params["duplicate_of"]
    if transition == "triage_open_capa":
        capa = machine.capas[result.capa_id]
        assert capa.event_ids == (result.id,) and result.capa_id == capa.id
    if transition == "return_section":
        revisions = [item for item in result.revisions if item.section.state == _state(state_name)]
        assert revisions[-2].status.value == "returned" and revisions[-1].number == revisions[-2].number + 1
        assert revisions[-1].status.value == "open" and revisions[-1].supersedes == revisions[-2].number
    if transition == "return_from_closure":
        revisions = [item for item in result.revisions if item.section == Section.PROBLEM_RISK]
        assert result.closure_rework == Section.PROBLEM_RISK and len(result.revisions) == before_revision_count + 1
        assert revisions[-1].status.value == "open" and revisions[-1].supersedes == revisions[-2].number
    if transition == "approve_effectiveness_fail":
        revisions = [item for item in result.revisions if item.section == Section.INVESTIGATION]
        assert revisions[-1].status.value == "open" and revisions[-1].supersedes == revisions[-2].number
    if transition == "assign_section_author":
        assert dict(result.section_authors)[Section.INVESTIGATION] == "sme"


FORBIDDEN = tuple(
    (state_name, transition)
    for state_name in EVENT_STATE_NAMES + CAPA_STATE_NAMES
    for transition, *_ in EXPECTED_TRANSITIONS
    if (state_name, transition) not in ALLOWED_PAIRS
)


@pytest.mark.req("CA-c", "CA-r")
@pytest.mark.parametrize("state_name,transition", FORBIDDEN)
def test_forbidden_transition_rejected(state_name, transition, machine, identities):
    record = _record_in_state(machine, identities, state_name)
    before_record, before_trail = record, machine.trail.entries
    with pytest.raises(TransitionRejected, match="forbidden_transition"):
        machine.fire(record.id, transition, identities["qam"])
    current = machine.events.get(record.id) or machine.capas.get(record.id)
    assert current == before_record and machine.trail.entries == before_trail


@pytest.mark.req("CA-c", "FDA-11")
@pytest.mark.parametrize("state_name,transition", ALLOWED_PAIRS + ((None, None),))
def test_agent_actor_rejected(state_name, transition, machine, identities):
    if state_name is None:
        with pytest.raises(TransitionRejected, match="agent_not_allowed"):
            machine.receive_event(AgentActor("agent", "model", "v1"), "event", event_details())
        return
    record, params = record_for_pair(machine, identities, transition, _state(state_name))
    signatures = make_signatures(machine, record, transition, "qam", identities, **params)
    before_record, before_trail = record, machine.trail.entries
    with pytest.raises(TransitionRejected, match="agent_not_allowed"):
        machine.fire(record.id, transition, AgentActor("agent", "model", "v1"), signatures, **params)
    assert (machine.events.get(record.id) or machine.capas.get(record.id)) == before_record
    assert machine.trail.entries == before_trail


@pytest.mark.req("CA-a", "CA-c", "FDA-11")
@pytest.mark.parametrize("state_name,transition", ALLOWED_PAIRS + ((None, None),))
def test_wrong_role_rejected(state_name, transition, machine, identities):
    if state_name is None:
        with pytest.raises(TransitionRejected, match="wrong_role"):
            machine.receive_event(identities["admin"], "event", event_details())
        return
    record, params = record_for_pair(machine, identities, transition, _state(state_name))
    wrong_actor = "qam2" if transition in {
        "approve_problem_risk", "approve_containment", "approve_investigation",
        "approve_action_plan", "approve_implementation", "start_effectiveness_review",
        "approve_effectiveness_pass", "approve_effectiveness_fail", "return_section",
        "approve_closure", "return_from_closure", "cancel", "assign_section_author",
    } else "viewer"
    with pytest.raises(TransitionRejected, match="wrong_role"):
        machine.fire(record.id, transition, identities[wrong_actor], (), **params)


@pytest.mark.req("CA-a", "CA-c")
def test_triage_rules(machine, identities):
    for transition in ("triage_no_action", "triage_correction_only"):
        event = machine.receive_event(identities["qam"], transition, event_details())
        params = {"risk_class": RiskClass.HIGH, "rationale": "why"}
        with pytest.raises(TransitionRejected, match="risk_high_requires_capa"):
            machine.fire(event.id, transition, identities["qam"], make_signatures(machine, event, transition, "qam", identities, **params), **params)
    seed = open_capa(machine, identities, event_id="seed")
    event = machine.receive_event(identities["qam"], "duplicate", event_details())
    duplicate = {"risk_class": RiskClass.HIGH, "rationale": "why", "duplicate_of": seed.id}
    assert machine.fire(event.id, "triage_duplicate", identities["qam"], make_signatures(machine, event, "triage_duplicate", "qam", identities, **duplicate), **duplicate).state == EventState.LINKED_TO_CAPA
    fresh = StateMachine(machine.users, machine.clock)
    event = fresh.receive_event(identities["qam"], "open", event_details())
    opening = {"risk_class": RiskClass.HIGH, "rationale": "why", "owner_id": "owner"}
    opened = fresh.fire(event.id, "triage_open_capa", identities["qam"], make_signatures(fresh, event, "triage_open_capa", "qam", identities, **opening), **opening)
    capa = fresh.capas[opened.capa_id]
    assert capa.id == "CAPA-0001" and capa.state == CapaState.PROBLEM_RISK and capa.qam_id == "qam"
    assert capa.event_ids == (event.id,) and opened.capa_id == capa.id
    assert len(capa.revisions) == 6 and all(item.number == 1 and item.supersedes is None and item.status.value == "open" for item in capa.revisions)
    for transition in ("triage_no_action", "triage_correction_only", "triage_duplicate", "triage_open_capa"):
        for bad_params in (
            {"risk_class": RiskClass.LOW, "rationale": ""}, {"risk_class": RiskClass.LOW},
            {"rationale": "why"}, {"risk_class": "low", "rationale": "why"},
        ):
            event = machine.receive_event(identities["qam"], f"{transition}-{len(machine.events)}", event_details())
            values = dict(bad_params)
            if transition == "triage_duplicate":
                values["duplicate_of"] = seed.id
            if transition == "triage_open_capa":
                values["owner_id"] = "owner"
            with pytest.raises(TransitionRejected, match="invalid_params"):
                machine.fire(event.id, transition, identities["qam"], (), **values)
    for transition, params in (("triage_duplicate", {"risk_class": RiskClass.LOW, "rationale": "why", "duplicate_of": "missing"}), ("triage_open_capa", {"risk_class": RiskClass.LOW, "rationale": "why", "owner_id": "missing"})):
        event = machine.receive_event(identities["qam"], f"bad-{transition}", event_details())
        with pytest.raises(TransitionRejected, match="invalid_params"):
            machine.fire(event.id, transition, identities["qam"], (), **params)


@pytest.mark.req("CA-c")
def test_cancel_rules(machine, identities):
    def qam_owned_capa_in_state(target):
        capa = open_capa(machine, identities, owner_id="qam")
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
        for state, transition, values in sequence:
            if capa.state == target:
                return capa
            assert capa.state == state
            actor_id = "hoq" if transition.startswith("approve_") else "qam"
            if transition.startswith("approve_"):
                capa = save_section(machine, identities, capa, values.get("cause_basis", "root_cause"))
            capa = machine.fire(capa.id, transition, identities[actor_id], make_signatures(machine, capa, transition, actor_id, identities, **values), **values)
        assert capa.state == target
        return capa

    for state_name in OPEN_CAPA_STATES:
        capa = advance(machine, identities, open_capa(machine, identities), CapaState[state_name])
        params = {"reason": "opened_in_error"}
        result = machine.fire(capa.id, "cancel", identities["qam"], make_signatures(machine, capa, "cancel", "qam", identities, **params), **params)
        assert result.state == CapaState.CANCELLED
    for state_name in OPEN_CAPA_STATES:
        capa = qam_owned_capa_in_state(CapaState[state_name])
        params = {"reason": "opened_in_error"}
        result = machine.fire(capa.id, "cancel", identities["qam"], make_signatures(machine, capa, "cancel", "qam", identities, **params), **params)
        assert result.state == CapaState.CANCELLED
    for state_name in OPEN_CAPA_STATES:
        capa = advance(machine, identities, open_capa(machine, identities), CapaState[state_name])
        section = next((item for item in Section if item.state == capa.state), Section.PROBLEM_RISK)
        capa = machine.fire(capa.id, "assign_section_author", identities["qam"], section=section, author_id="hoq")
        params = {"reason": "opened_in_error"}
        result = machine.fire(capa.id, "cancel", identities["qam"], make_signatures(machine, capa, "cancel", "qam", identities, **params), **params)
        assert result.state == CapaState.CANCELLED
    capa = open_capa(machine, identities)
    invalid = (
        {"reason": "duplicate"}, {"reason": "merged", "successor_id": "missing"},
        {"reason": "duplicate", "successor_id": capa.id}, {"reason": "opened_in_error", "successor_id": "CAPA-0002"},
        {"reason": "other"},
    )
    for params in invalid:
        with pytest.raises(TransitionRejected, match="invalid_params"):
            machine.fire(capa.id, "cancel", identities["qam"], (), **params)
    for terminal_state in (CapaState.CLOSED, CapaState.CANCELLED):
        successor = open_capa(machine, identities)
        machine.capas[successor.id] = replace(successor, state=terminal_state)
        with pytest.raises(TransitionRejected, match="invalid_params"):
            machine.fire(capa.id, "cancel", identities["qam"], (), reason="duplicate", successor_id=successor.id)
    params = {"reason": "opened_in_error"}
    with pytest.raises(TransitionRejected, match="missing_signature"):
        machine.fire(capa.id, "cancel", identities["qam"], make_signatures(machine, capa, "cancel", "qam", identities, **params)[:1], **params)
    for terminal in ("CLOSED", "CANCELLED"):
        record = _record_in_state(machine, identities, terminal)
        with pytest.raises(TransitionRejected, match="forbidden_transition"):
            machine.fire(record.id, "cancel", identities["qam"])


@pytest.mark.req("CA-f")
def test_effectiveness_rules(machine, identities):
    for result_value in ("fail", "inconclusive"):
        capa = save_section(machine, identities, advance(machine, identities, open_capa(machine, identities), CapaState.EFFECTIVENESS_REVIEW))
        params = {"result": result_value, "reason": "data evidence"}
        result = machine.fire(capa.id, "approve_effectiveness_fail", identities["qam"], make_signatures(machine, capa, "approve_effectiveness_fail", "qam", identities, **params), **params)
        revisions = [item for item in result.revisions if item.section == Section.INVESTIGATION]
        assert result.state == CapaState.INVESTIGATION and revisions[-1].status.value == "open" and revisions[-1].supersedes == revisions[-2].number
        assert machine.trail.entries[-1].reason == "data evidence"
    capa = advance(machine, identities, open_capa(machine, identities), CapaState.EFFECTIVENESS_REVIEW)
    for params in ({"result": "fail", "reason": ""}, {"result": "pass", "reason": "evidence"}):
        with pytest.raises(TransitionRejected, match="invalid_params"):
            machine.fire(capa.id, "approve_effectiveness_fail", identities["qam"], (), **params)
    capa = advance(machine, identities, open_capa(machine, identities), CapaState.EFFECTIVENESS_PENDING)
    for trigger in ("early_fail_signal", "another"):
        with pytest.raises(TransitionRejected, match="invalid_params"):
            machine.fire(capa.id, "start_effectiveness_review", identities["qam"], trigger=trigger)


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_rework_opens_new_revision(machine, identities):
    capa = save_section(machine, identities, open_capa(machine, identities))
    params = {"comment": "fix evidence"}
    signatures = make_signatures(machine, capa, "return_section", "qam", identities, **params)
    returned = machine.fire(capa.id, "return_section", identities["qam"], signatures, **params)
    revisions = [item for item in returned.revisions if item.section == Section.PROBLEM_RISK]
    assert revisions[-2].status.value == "returned" and revisions[-2].signatures == signatures
    assert revisions[-1].number == 2 and revisions[-1].supersedes == 1 and revisions[-1].status.value == "open"
    old_hash = signed_payload_hash(capa, "approve_problem_risk", {})
    old_signatures = make_signatures(machine, capa, "approve_problem_risk", "qam", identities)
    with pytest.raises(TransitionRejected, match="invalid_signature"):
        machine.fire(returned.id, "approve_problem_risk", identities["qam"], old_signatures)
    assert old_hash != signed_payload_hash(returned, "approve_problem_risk", {})
    for section in Section:
        local = advance(machine, identities, open_capa(machine, identities), CapaState.CLOSURE_APPROVAL)
        old = max((item for item in local.revisions if item.section == section), key=lambda item: item.number)
        params = {"target_section": section, "comment": "closure gap"}
        reworked = machine.fire(local.id, "return_from_closure", identities["qam"], make_signatures(machine, local, "return_from_closure", "qam", identities, **params), **params)
        revisions = [item for item in reworked.revisions if item.section == section]
        assert reworked.state == section.state and revisions[-2] == old and revisions[-1].supersedes == old.number
        transition = {
            Section.PROBLEM_RISK: "approve_problem_risk", Section.CONTAINMENT: "approve_containment",
            Section.INVESTIGATION: "approve_investigation", Section.ACTION_PLAN: "approve_action_plan",
            Section.IMPLEMENTATION: "approve_implementation", Section.EFFECTIVENESS: "approve_effectiveness_pass",
        }[section]
        values = params_for(transition)
        if section == Section.EFFECTIVENESS:
            transition = "approve_effectiveness_fail"
            values = {"result": "fail", "reason": "failed effectiveness"}
        reworked = save_section(machine, identities, reworked, values.get("cause_basis", "root_cause"))
        approved = machine.fire(reworked.id, transition, identities["qam"], make_signatures(machine, reworked, transition, "qam", identities, **values), **values)
        expected_state = CapaState.INVESTIGATION if section == Section.EFFECTIVENESS else CapaState.CLOSURE_REVIEW
        assert approved.state == expected_state
    failed = save_section(machine, identities, advance(machine, identities, open_capa(machine, identities), CapaState.EFFECTIVENESS_REVIEW))
    values = {"result": "fail", "reason": "failed effectiveness"}
    failed = machine.fire(failed.id, "approve_effectiveness_fail", identities["qam"], make_signatures(machine, failed, "approve_effectiveness_fail", "qam", identities, **values), **values)
    failed = save_investigation(machine, identities, failed, "root_cause")
    failed = machine.fire(failed.id, "approve_investigation", identities["qam"], make_signatures(machine, failed, "approve_investigation", "qam", identities, cause_basis="root_cause"), cause_basis="root_cause")
    current = max((item for item in failed.revisions if item.section == Section.ACTION_PLAN), key=lambda item: item.number)
    assert current.number == 2 and current.status.value == "open" and current.supersedes == 1
    failed = save_section(machine, identities, failed)
    failed = machine.fire(failed.id, "approve_action_plan", identities["qam"], make_signatures(machine, failed, "approve_action_plan", "qam", identities))
    current = max((item for item in failed.revisions if item.section == Section.IMPLEMENTATION), key=lambda item: item.number)
    assert current.number == 2 and current.status.value == "open" and current.supersedes == 1
    failed = save_section(machine, identities, failed)
    failed = machine.fire(failed.id, "approve_implementation", identities["qam"], make_signatures(machine, failed, "approve_implementation", "qam", identities))
    failed = machine.fire(failed.id, "start_effectiveness_review", identities["qam"], trigger="window_elapsed")
    current = max((item for item in failed.revisions if item.section == Section.EFFECTIVENESS), key=lambda item: item.number)
    assert current.number == 2 and current.status.value == "open" and current.supersedes == 1
    failed = save_section(machine, identities, failed)
    failed = machine.fire(failed.id, "approve_effectiveness_pass", identities["qam"], make_signatures(machine, failed, "approve_effectiveness_pass", "qam", identities))
    assert max(item.number for item in failed.revisions if item.section == Section.EFFECTIVENESS) == current.number
    preserved = {}

    def snapshot(record):
        preserved.update({
            (revision.section, revision.number): revision
            for revision in record.revisions
            if revision.status.value in {"signed", "returned"}
        })

    full_run = open_capa(machine, identities)
    snapshot(full_run)
    for transition, values in (
        ("return_section", {"comment": "revise problem statement"}),
        ("approve_problem_risk", {}),
        ("approve_containment", {"containment_needed": True}),
        ("approve_investigation", {"cause_basis": "root_cause"}),
        ("approve_action_plan", {}),
        ("approve_implementation", {}),
        ("start_effectiveness_review", {"trigger": "window_elapsed"}),
        ("approve_effectiveness_pass", {}),
        ("submit_for_closure_approval", {}),
        ("approve_closure", {}),
    ):
        if transition.startswith("approve_") and transition != "approve_closure" or transition == "return_section":
            full_run = save_section(machine, identities, full_run, values.get("cause_basis", "root_cause"))
        full_run = machine.fire(full_run.id, transition, identities["qam"], make_signatures(machine, full_run, transition, "qam", identities, **values), **values)
        snapshot(full_run)
    assert full_run.state == CapaState.CLOSED
    assert all(revision in full_run.revisions for revision in preserved.values())


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_assign_section_author(machine, identities):
    capa = open_capa(machine, identities)
    params = {"section": Section.PROBLEM_RISK, "author_id": "sme"}
    assigned = machine.fire(capa.id, "assign_section_author", identities["qam"], **params)
    assignment_entry = machine.trail.entries[-1]
    assigned = save_section(machine, identities, assigned)
    digest = signed_payload_hash(assigned, "approve_problem_risk", {})
    owner_signature = sign(identities["owner"], Role.SECTION_AUTHOR, Meaning.AUTHORED, digest, machine.clock)
    approval = sign(identities["qam"], Role.QAM, Meaning.APPROVED, digest, machine.clock)
    with pytest.raises(TransitionRejected, match="invalid_signature"):
        machine.fire(assigned.id, "approve_problem_risk", identities["qam"], (owner_signature, approval))
    signed = machine.fire(assigned.id, "approve_problem_risk", identities["qam"], make_signatures(machine, assigned, "approve_problem_risk", "qam", identities))
    assert next(item for item in signed.revisions if item.section == Section.PROBLEM_RISK).author_id == "sme"
    reassigned = machine.fire(signed.id, "assign_section_author", identities["qam"], section=Section.PROBLEM_RISK, author_id="owner")
    assert next(item for item in reassigned.revisions if item.section == Section.PROBLEM_RISK).author_id == "sme"
    assert assignment_entry.params == (("author_id", "sme"), ("section", "problem_risk"))
    for values in ({"section": Section.CONTAINMENT, "author_id": "missing"}, {"section": "not-a-section", "author_id": "sme"}):
        with pytest.raises(TransitionRejected, match="invalid_params"):
            machine.fire(signed.id, "assign_section_author", identities["qam"], **values)


@pytest.mark.req("CA-r")
def test_rejected_attempt_changes_nothing(machine, identities, users, clock):
    event = machine.receive_event(identities["qam"], "event", event_details())
    cases = (
        (lambda: machine.fire("missing", "triage_no_action", identities["qam"]), "unknown_record"),
        (lambda: machine.fire(event.id, "triage_no_action", AgentActor("agent", "m", "v")), "agent_not_allowed"),
        (lambda: machine.fire(event.id, "triage_no_action", type(identities["qam"])(replace(users["qam"], roles=frozenset()))), "unknown_actor"),
        (lambda: machine.fire(event.id, "approve_closure", identities["qam"]), "forbidden_transition"),
        (lambda: machine.fire(event.id, "triage_no_action", identities["viewer"]), "wrong_role"),
        (lambda: machine.fire(event.id, "triage_no_action", identities["qam"], risk_class=RiskClass.LOW), "invalid_params"),
        (lambda: machine.fire(event.id, "triage_no_action", identities["qam"], make_signatures(machine, event, "triage_no_action", "qam", identities, risk_class=RiskClass.HIGH, rationale="why"), risk_class=RiskClass.HIGH, rationale="why"), "risk_high_requires_capa"),
        (lambda: machine.fire(event.id, "triage_no_action", identities["qam"], (), risk_class=RiskClass.LOW, rationale="why"), "missing_signature"),
        (lambda: machine.fire(event.id, "triage_no_action", identities["qam"], (sign(identities["viewer"], Role.QAM, Meaning.APPROVED, signed_payload_hash(event, "triage_no_action", {"risk_class": RiskClass.LOW, "rationale": "why"}), clock),), risk_class=RiskClass.LOW, rationale="why"), "invalid_signature"),
    )
    for call, code in cases:
        before = (machine.events[event.id], machine.trail.entries)
        with pytest.raises(TransitionRejected, match=code):
            call()
        assert (machine.events[event.id], machine.trail.entries) == before
    capa = open_capa(machine, identities, event_id="capa", owner_id="qam")
    digest = signed_payload_hash(capa, "approve_problem_risk", {})
    duplicate = (sign(identities["qam"], Role.SECTION_AUTHOR, Meaning.AUTHORED, digest, clock), sign(identities["qam"], Role.QAM, Meaning.APPROVED, digest, clock))
    before = (machine.capas[capa.id], machine.trail.entries)
    with pytest.raises(TransitionRejected, match="separation_of_duties"):
        machine.fire(capa.id, "approve_problem_risk", identities["hoq"], duplicate)
    assert (machine.capas[capa.id], machine.trail.entries) == before
    blocked = StateMachine(users, clock, {"nc_disposition_linked": lambda record, params: "blocked"})
    blocked_event = blocked.receive_event(identities["qam"], "blocked", event_details())
    values = {"risk_class": RiskClass.LOW, "rationale": "why"}
    before = (blocked.events[blocked_event.id], blocked.trail.entries)
    with pytest.raises(TransitionRejected, match="guard_failed"):
        blocked.fire(blocked_event.id, "triage_no_action", identities["qam"], make_signatures(blocked, blocked_event, "triage_no_action", "qam", identities, **values), **values)
    assert (blocked.events[blocked_event.id], blocked.trail.entries) == before
