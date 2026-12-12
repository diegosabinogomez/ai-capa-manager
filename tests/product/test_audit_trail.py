from __future__ import annotations

from dataclasses import FrozenInstanceError, replace

import pytest

from capa.audit_trail import verify_chain
from capa.model import CapaState, EventState, Section
from tests.product.conftest import advance, event_details, make_signatures, params_for, record_for_pair


AUDITED_OPERATIONS = (
    (EventState.TRIAGE_REVIEW, "triage_no_action"), (EventState.TRIAGE_REVIEW, "triage_correction_only"),
    (EventState.CORRECTION_OPEN, "correction_verified"), (EventState.TRIAGE_REVIEW, "triage_duplicate"),
    (EventState.TRIAGE_REVIEW, "triage_open_capa"), (CapaState.PROBLEM_RISK, "approve_problem_risk"),
    (CapaState.CONTAINMENT, "approve_containment"), (CapaState.INVESTIGATION, "approve_investigation"),
    (CapaState.ACTION_PLANNING, "approve_action_plan"), (CapaState.IMPLEMENTATION, "approve_implementation"),
    (CapaState.EFFECTIVENESS_PENDING, "start_effectiveness_review"), (CapaState.EFFECTIVENESS_REVIEW, "approve_effectiveness_pass"),
    (CapaState.EFFECTIVENESS_REVIEW, "approve_effectiveness_fail"), (CapaState.PROBLEM_RISK, "return_section"),
    (CapaState.CLOSURE_REVIEW, "submit_for_closure_approval"), (CapaState.CLOSURE_APPROVAL, "approve_closure"),
    (CapaState.CLOSURE_APPROVAL, "return_from_closure"), (CapaState.PROBLEM_RISK, "cancel"),
    (CapaState.PROBLEM_RISK, "assign_section_author"),
)


def _trail_params(params):
    values = []
    for key, value in params.items():
        values.append((key, value.value if hasattr(value, "value") else value))
    return tuple(sorted(values))


@pytest.mark.req("CA-r", "ISO-4.2.5", "FDA-11")
@pytest.mark.parametrize("state,transition", AUDITED_OPERATIONS)
def test_audit_entry_has_call_values(state, transition, machine, identities):
    record, params = record_for_pair(machine, identities, transition, state)
    before = record.state.value
    signatures = make_signatures(machine, record, transition, "qam", identities, **params)
    result = machine.fire(record.id, transition, identities["qam"], signatures, **params)
    entry = machine.trail.entries[-1 if transition != "triage_open_capa" else -2]
    reason = str(params.get("rationale", params.get("comment", params.get("reason", ""))))
    assert entry.actor_id == "qam" and entry.record_kind == ("event" if isinstance(record, type(result)) and isinstance(record.state, EventState) else "capa")
    assert entry.record_id == record.id and entry.action == transition
    assert entry.before_state == before and entry.after_state == result.state.value and entry.reason == reason
    assert entry.params == _trail_params(params) and entry.signatures == signatures
    expected_opened = {
        "approve_effectiveness_fail": ((Section.INVESTIGATION, 2),),
        "return_section": ((Section.PROBLEM_RISK, 2),),
        "return_from_closure": ((Section.PROBLEM_RISK, 2),),
    }.get(transition, ())
    assert entry.revisions_opened == expected_opened
    if transition == "triage_open_capa":
        created = machine.trail.entries[-1]
        assert created.action == "capa_created" and created.record_kind == "capa"
        assert created.revisions_opened == tuple((section, 1) for section in Section)


@pytest.mark.req("CA-r", "ISO-4.2.5", "FDA-11")
def test_audit_trail_is_chained_and_immutable(machine, identities):
    event = machine.receive_event(identities["qam"], "event", event_details())
    opening = params_for("triage_open_capa")
    machine.fire(event.id, "triage_open_capa", identities["qam"], make_signatures(machine, event, "triage_open_capa", "qam", identities, **opening), **opening)
    capa = advance(machine, identities, machine.capas["CAPA-0001"], CapaState.CLOSURE_APPROVAL)
    machine.fire(capa.id, "approve_closure", identities["qam"], make_signatures(machine, capa, "approve_closure", "qam", identities))
    assert [entry.action for entry in machine.trail.entries] == [
        "event_received", "triage_open_capa", "capa_created", "section_content_saved", "approve_problem_risk",
        "section_content_saved", "approve_containment", "section_content_saved", "approve_investigation",
        "section_content_saved", "approve_action_plan", "section_content_saved", "approve_implementation",
        "start_effectiveness_review", "section_content_saved", "approve_effectiveness_pass", "submit_for_closure_approval",
        "approve_closure",
    ]
    assert machine.trail.verify().ok
    entry = machine.trail.entries[1]
    alterations = (
        replace(entry, timestamp="changed"), replace(entry, actor_id="other"), replace(entry, actor_kind="agent"),
        replace(entry, record_kind="capa"), replace(entry, record_id="other"), replace(entry, action="other"),
        replace(entry, before_state="changed"), replace(entry, after_state="changed"), replace(entry, reason="changed"),
        replace(entry, params=(("x", "y"),)), replace(entry, signatures=()), replace(entry, revisions_opened=((Section.PROBLEM_RISK, 9),)),
        replace(entry, prev_hash="f" * 64), replace(entry, hash="f" * 64),
    )
    for altered in alterations:
        changed = machine.trail.entries[:1] + (altered,) + machine.trail.entries[2:]
        assert verify_chain(changed).ok is False
        assert verify_chain(changed).first_bad_seq == 2
    changed_seq = machine.trail.entries[:1] + (replace(entry, seq=99),) + machine.trail.entries[2:]
    assert verify_chain(changed_seq).ok is False and verify_chain(changed_seq).first_bad_seq == 99
    assert verify_chain(machine.trail.entries[1:]).first_bad_seq == 2
    assert verify_chain((machine.trail.entries[0],) + machine.trail.entries).first_bad_seq == 1
    assert verify_chain((machine.trail.entries[1], machine.trail.entries[0]) + machine.trail.entries[2:]).first_bad_seq == 2
    changed_prev = (machine.trail.entries[0], replace(machine.trail.entries[1], prev_hash="0" * 64)) + machine.trail.entries[2:]
    assert verify_chain(changed_prev).first_bad_seq == 2
    with pytest.raises(FrozenInstanceError):
        entry.action = "changed"
    assert isinstance(machine.trail.entries, tuple)
    for item in machine.trail.entries:
        assert isinstance(item.params, tuple) and isinstance(item.signatures, tuple) and isinstance(item.revisions_opened, tuple)
