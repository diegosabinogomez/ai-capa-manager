"""Key tests: pre-existing state machine rules the mutation sweep showed untested (capa-store spec).

Each test closes one gap in the spec-time sweep record (`logs/critique/capa-store/sweep-record.md`,
survivors S02, S15-S16, S18-S20, S22, S31-S34, S49-S50, S60). The rules are those the store replays.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from capa.model import CapaState, Meaning, RiskClass, Role, Section, User
from capa.signatures import SimulatedIdentity, sign, signed_payload_hash
from capa.state_machine import StateMachine, TransitionRejected
from capa.store import CapaStore
from tests.product.conftest import advance, event_details, make_signatures, open_capa


def _rejected(code, call, *args, **kwargs):
    with pytest.raises(TransitionRejected) as caught:
        call(*args, **kwargs)
    assert caught.value.code == code


def _machine_with(users, clock, *extra):
    everyone = dict(users)
    everyone.update({user.id: user for user in extra})
    machine = StateMachine(everyone, clock)
    identities = {user_id: SimulatedIdentity(user) for user_id, user in everyone.items()}
    return machine, identities


def _fire_with(machine, identities, capa, transition, **params):
    signatures = make_signatures(machine, capa, transition, "qam", identities, **params)
    return machine.fire(capa.id, transition, identities["qam"], signatures, **params)


# S02 -----------------------------------------------------------------------------------------
@pytest.mark.req("CA-r", "ISO-4.2.5", "FDA-11")
def test_naive_clock_refused(users, identities):
    machine = StateMachine(users, lambda: datetime(2026, 12, 2, 12, 0))
    with pytest.raises(ValueError):
        machine.receive_event(identities["qam"], "E-1", event_details())
    assert len(machine.trail.entries) == 0


# S15, S16 ------------------------------------------------------------------------------------
@pytest.mark.req("CA-r")
@pytest.mark.parametrize("extra", [{"reason": "x"}, {"reason": "duplicate", "successor_id": None}])
def test_cancel_only_params_refused_before_cancel_in_name_order(extra, machine, identities):
    capa = open_capa(machine, identities)
    _rejected("invalid_params", _fire_with, machine, identities, capa, "approve_problem_risk", **extra)
    assert machine.capas[capa.id].state == CapaState.PROBLEM_RISK


@pytest.mark.req("CA-r")
@pytest.mark.parametrize("extra", [{"reason": "x"}, {"reason": "duplicate", "successor_id": None}])
def test_cancel_only_params_refused_after_cancel_in_name_order(extra, machine, identities):
    capa = advance(machine, identities, open_capa(machine, identities), CapaState.CLOSURE_REVIEW)
    _rejected("invalid_params", _fire_with, machine, identities, capa, "submit_for_closure_approval", **extra)
    assert machine.capas[capa.id].state == CapaState.CLOSURE_REVIEW


# S18 -----------------------------------------------------------------------------------------
@pytest.mark.req("CA-r")
@pytest.mark.parametrize("value", ["no", 0, 1, None])
def test_containment_needed_must_be_a_bool(value, machine, identities):
    capa = advance(machine, identities, open_capa(machine, identities), CapaState.CONTAINMENT)
    _rejected("invalid_params", _fire_with, machine, identities, capa, "approve_containment", containment_needed=value)


# S19 -----------------------------------------------------------------------------------------
@pytest.mark.req("CA-f")
@pytest.mark.parametrize("trigger", ["aaa", "window_elapsed_", "zzz", ""])
def test_effectiveness_trigger_must_be_window_elapsed(trigger, machine, identities):
    capa = advance(machine, identities, open_capa(machine, identities), CapaState.EFFECTIVENESS_PENDING)
    _rejected("invalid_params", _fire_with, machine, identities, capa, "start_effectiveness_review", trigger=trigger)


# S20 -----------------------------------------------------------------------------------------
@pytest.mark.req("CA-r")
@pytest.mark.parametrize("target", ["problem_risk", Section.PROBLEM_RISK.value, None, 1])
def test_return_from_closure_target_must_be_a_section(target, machine, identities):
    capa = advance(machine, identities, open_capa(machine, identities), CapaState.CLOSURE_REVIEW)
    capa = _fire_with(machine, identities, capa, "submit_for_closure_approval")
    _rejected("invalid_params", _fire_with, machine, identities, capa, "return_from_closure", target_section=target, comment="gap")
    assert machine.capas[capa.id].state == CapaState.CLOSURE_APPROVAL


# S22 -----------------------------------------------------------------------------------------
@pytest.mark.req("FDA-11")
def test_signatures_must_be_a_tuple(machine, identities):
    capa = open_capa(machine, identities)
    signatures = make_signatures(machine, capa, "approve_problem_risk", "qam", identities)
    _rejected("invalid_signature", machine.fire, capa.id, "approve_problem_risk", identities["qam"], list(signatures))
    assert machine.capas[capa.id].state == CapaState.PROBLEM_RISK


# S31, S32 ------------------------------------------------------------------------------------
def _closure_approval(machine, identities, risk=RiskClass.LOW):
    capa = advance(machine, identities, open_capa(machine, identities, risk=risk), CapaState.CLOSURE_REVIEW)
    return _fire_with(machine, identities, capa, "submit_for_closure_approval")


@pytest.mark.req("FDA-11", "CA-r")
def test_approval_signed_by_another_qam_refused(users, clock):
    # "aqam" sorts before the acting QAM "qam": only the actor's own signature counts.
    machine, identities = _machine_with(users, clock, User("aqam", "Another QAM", frozenset({Role.QAM})))
    capa = _closure_approval(machine, identities)
    digest = signed_payload_hash(capa, "approve_closure", {})
    signatures = (sign(identities["aqam"], Role.QAM, Meaning.APPROVED, digest, machine.clock),)
    _rejected("invalid_signature", machine.fire, capa.id, "approve_closure", identities["qam"], signatures)
    assert machine.capas[capa.id].state == CapaState.CLOSURE_APPROVAL


@pytest.mark.req("FDA-11", "CA-r")
@pytest.mark.parametrize("role", [Role.VIEWER, Role.ADMIN])
def test_approval_signed_in_another_role_refused(role, users, clock):
    # The actor also holds the other role; the signature must still carry the QAM role.
    both = User("qam", "QA Manager", frozenset({Role.QAM, role}))
    machine, identities = _machine_with(users, clock, both)
    capa = _closure_approval(machine, identities)
    digest = signed_payload_hash(capa, "approve_closure", {})
    signatures = (sign(identities["qam"], role, Meaning.APPROVED, digest, machine.clock),)
    _rejected("invalid_signature", machine.fire, capa.id, "approve_closure", identities["qam"], signatures)


# S33, S34 ------------------------------------------------------------------------------------
@pytest.mark.req("FDA-11", "CA-r")
@pytest.mark.parametrize("signed_comment", ["a", "return comment", "return comments ", "zzz"])
def test_rejection_signature_must_carry_the_same_comment(signed_comment, machine, identities):
    capa = open_capa(machine, identities)
    digest = signed_payload_hash(capa, "return_section", {"comment": "return comments"})
    signatures = (sign(identities["qam"], Role.QAM, Meaning.REJECTED, digest, machine.clock, signed_comment),)
    _rejected("invalid_signature", machine.fire, capa.id, "return_section", identities["qam"], signatures, comment="return comments")


# S49, S50 ------------------------------------------------------------------------------------
@pytest.mark.req("FDA-11", "CA-r")
def test_hoq_cosigner_whose_id_sorts_after_the_actor_accepted(users, clock):
    machine, identities = _machine_with(users, clock, User("zhoq", "Late Head of Quality", frozenset({Role.HOQ})))
    capa = _closure_approval(machine, identities, risk=RiskClass.HIGH)
    digest = signed_payload_hash(capa, "approve_closure", {})
    signatures = (
        sign(identities["qam"], Role.QAM, Meaning.APPROVED, digest, machine.clock),
        sign(identities["zhoq"], Role.HOQ, Meaning.APPROVED, digest, machine.clock),
    )
    closed = machine.fire(capa.id, "approve_closure", identities["qam"], signatures)
    assert closed.state == CapaState.CLOSED


# S60 -----------------------------------------------------------------------------------------
@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_cancel_with_explicit_empty_successor_recorded_and_reloaded(users, identities, clock, tmp_path):
    machine = StateMachine(users, clock)
    capa = open_capa(machine, identities)
    params = {"reason": "opened_in_error", "successor_id": None}
    signatures = make_signatures(machine, capa, "cancel", "qam", identities, **params)
    cancelled = machine.fire(capa.id, "cancel", identities["qam"], signatures, **params)
    assert cancelled.state == CapaState.CANCELLED
    assert dict(machine.trail.entries[-1].params) == {"reason": "opened_in_error", "successor_id": None}
    store = CapaStore(tmp_path / "store.sqlite3")
    store.save(machine)
    loaded = store.load(users, clock)
    assert loaded.capas == machine.capas
    assert loaded.trail.entries == machine.trail.entries


@pytest.mark.req("CA-r")
def test_aware_utc_clock_accepted(users, identities):
    # Companion of the naive-clock test: the refusal is about the missing zone, not every clock.
    machine = StateMachine(users, lambda: datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc))
    event = machine.receive_event(identities["qam"], "E-1", event_details())
    assert machine.trail.entries[-1].record_id == event.id
