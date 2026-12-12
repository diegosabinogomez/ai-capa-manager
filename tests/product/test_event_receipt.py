"""Key tests: a quality event is received with its details (event-details spec, Change steps 2-5)."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timezone

import pytest

from capa.model import AgentActor, EventState, Meaning, QualityEventRecord, RiskClass, Role
from capa.signatures import SimulatedIdentity, sign, signed_payload_hash
from capa.state_machine import StateMachine, TransitionRejected
from capa.store import CapaStore
from tests.product.conftest import event_details, make_signatures


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def at(*parts):
    return lambda: datetime(*parts, tzinfo=timezone.utc)


def snapshot(machine):
    return dict(machine.events), dict(machine.capas), machine.trail.entries


def refused(machine, actor, event_id, details):
    before = snapshot(machine)
    with pytest.raises(TransitionRejected) as caught:
        machine.receive_event(actor, event_id, details)
    assert snapshot(machine) == before, "a refusal changes no record and writes no entry"
    return caught.value.code, caught.value.detail


# ---- the record and its entry -------------------------------------------------------------------

@pytest.mark.req("FDA-820.35", "CA-r")
@pytest.mark.parametrize("source", ["complaint", "ncr", "audit_finding", "maude_report", "trend_signal"])
def test_received_event_keeps_its_details(source, users, identities):
    machine = StateMachine(users, at(2026, 12, 3, 9, 0))
    value = event_details(source, lot=None, description="Seal ü leak.")
    event = machine.receive_event(identities["qam"], "QE-0042", value)
    text = canonical(value)
    assert event == QualityEventRecord("QE-0042", source, EventState.TRIAGE_REVIEW, None, None, text)
    assert machine.events == {"QE-0042": event}
    (entry,) = machine.trail.entries
    assert (entry.action, entry.record_kind, entry.record_id, entry.actor_id) == ("event_received", "event", "QE-0042", "qam")
    assert (entry.before_state, entry.after_state, entry.reason) == (None, "TRIAGE_REVIEW", "")
    assert entry.params == (("details", text),)
    assert entry.signatures == () and entry.revisions_opened == ()
    assert entry.timestamp == "2026-12-03T09:00:00+00:00"


@pytest.mark.req("FDA-820.35", "CA-r")
def test_two_events_keep_their_own_details(users, identities):
    machine = StateMachine(users, at(2026, 12, 3, 9, 0))
    first = event_details("complaint", product="Pump A", lot="L-1", description="First.")
    second = event_details("ncr", product="Pump B", lot="L-2", received_on="2026-10-02", description="Second.")
    machine.receive_event(identities["qam"], "E-1", first)
    machine.receive_event(identities["qam2"], "E-2", second)
    assert (machine.events["E-1"].details, machine.events["E-2"].details) == (canonical(first), canonical(second))
    assert (machine.events["E-1"].source, machine.events["E-2"].source) == ("complaint", "ncr")
    assert [dict(e.params)["details"] for e in machine.trail.entries] == [canonical(first), canonical(second)]
    assert [e.actor_id for e in machine.trail.entries] == ["qam", "qam2"]


@pytest.mark.req("ISO-4.2.5")
def test_the_record_does_not_follow_later_changes_to_the_input(users, identities):
    machine = StateMachine(users, at(2026, 12, 3))
    value = event_details()
    machine.receive_event(identities["qam"], "E-1", value)
    value["description"] = "changed after receipt"
    value["source"] = "ncr"
    assert json.loads(machine.events["E-1"].details)["description"] != "changed after receipt"
    assert machine.events["E-1"].source == "audit_finding"


@pytest.mark.req("FDA-820.35")
def test_a_record_built_without_details_has_an_empty_block():
    # Records built outside the machine (e.g. an agent's routing record) keep the default.
    assert QualityEventRecord("E-1", "maude_report", EventState.TRIAGE_REVIEW, None, None).details == "{}"


# ---- refusals ---------------------------------------------------------------------------------------

BREAKS = {
    "bad_shape": "not a dict",
    "bad_version": {"schema_version": "2"},
    "bad_source": {"source": "audit"},
    "bad_date": {"received_on": "2026-02-30"},
    "future_date": {"received_on": "2026-12-04"},
    "bad_product": {"product": " "},
    "bad_lot": {"lot": ""},
    "bad_description": {"description": "x" * 4001},
}


def broken(code):
    change = BREAKS[code]
    return change if isinstance(change, str) else event_details(**change)


@pytest.mark.req("FDA-820.35", "CA-r")
@pytest.mark.parametrize("code", list(BREAKS))
def test_bad_details_are_refused_with_their_code(code, users, identities):
    machine = StateMachine(users, at(2026, 12, 3, 23, 59, 59))
    machine.receive_event(identities["qam"], "E-0", event_details())
    assert refused(machine, identities["qam"], "E-1", broken(code)) == ("invalid_params", code)
    assert refused(machine, identities["qam"], "E-1", {**event_details(), "company": "x"}) == ("invalid_params", "bad_shape")


@pytest.mark.req("FDA-820.35")
def test_the_event_id_is_checked_before_the_details(users, identities):
    machine = StateMachine(users, at(2026, 12, 3))
    machine.receive_event(identities["qam"], "E-1", event_details())
    for event_id in ("", None, 7, "E-1"):
        assert refused(machine, identities["qam"], event_id, broken("bad_source")) == ("invalid_params", "")
    assert refused(machine, identities["qam"], "E-1", event_details()) == ("invalid_params", "")


@pytest.mark.req("FDA-820.35", "FDA-11")
def test_actor_and_role_are_checked_before_the_details(users, identities):
    machine = StateMachine(users, at(2026, 12, 3))
    assert refused(machine, AgentActor("triage", "model", "1"), "E-1", broken("bad_shape"))[0] == "agent_not_allowed"
    ghost = SimulatedIdentity(replace(users["qam"], id="ghost"))
    assert refused(machine, ghost, "E-1", broken("bad_shape"))[0] == "unknown_actor"
    for user_id in ("owner", "hoq", "viewer", "admin"):
        assert refused(machine, identities[user_id], "E-1", broken("bad_shape"))[0] == "wrong_role"


# ---- the date against the machine clock -------------------------------------------------------------

@pytest.mark.req("FDA-820.35")
@pytest.mark.parametrize(("clock", "received", "accepted"), [
    (at(2026, 12, 3, 0, 0, 0), "2026-12-03", True),
    (at(2026, 12, 3, 23, 59, 59), "2026-12-03", True),
    (at(2026, 12, 3, 23, 59, 59), "2026-12-04", False),
    (at(2026, 12, 4, 0, 0, 0), "2026-12-04", True),
    (at(2026, 12, 31, 12, 0), "2027-01-01", False),
    (at(2027, 1, 1, 0, 0), "2027-01-01", True),
])
def test_received_date_is_not_after_the_clock_date(users, identities, clock, received, accepted):
    machine = StateMachine(users, clock)
    if accepted:
        event = machine.receive_event(identities["qam"], "E-1", event_details(received_on=received))
        assert json.loads(event.details)["received_on"] == received
    else:
        assert refused(machine, identities["qam"], "E-1", event_details(received_on=received)) == ("invalid_params", "future_date")


@pytest.mark.req("FDA-820.35")
def test_the_clock_is_read_once_per_receipt(users, identities):
    reads = []

    def clock():
        reads.append(1)
        return datetime(2026, 12, 3, 10, 0, tzinfo=timezone.utc)

    machine = StateMachine(users, clock)
    machine.receive_event(identities["qam"], "E-1", event_details())
    assert len(reads) == 1


# ---- the triage signature binds the details (C1) -----------------------------------------------------

@pytest.mark.req("FDA-11")
def test_the_event_payload_covers_its_details(users, identities):
    machine = StateMachine(users, at(2026, 12, 3))
    event = machine.receive_event(identities["qam"], "E-1", event_details())
    params = {"risk_class": RiskClass.LOW, "rationale": "r", "owner_id": "owner"}
    other = replace(event, details=canonical(event_details(description="Another text.")))
    assert signed_payload_hash(other, "triage_open_capa", params) != signed_payload_hash(event, "triage_open_capa", params)
    same = replace(event, details=str(event.details))
    assert signed_payload_hash(same, "triage_open_capa", params) == signed_payload_hash(event, "triage_open_capa", params)


@pytest.mark.req("FDA-11", "CA-r")
def test_a_triage_signature_over_other_details_is_refused(users, identities):
    clock = at(2026, 12, 3)
    machine = StateMachine(users, clock)
    event = machine.receive_event(identities["qam"], "E-1", event_details())
    params = {"risk_class": RiskClass.LOW, "rationale": "r", "owner_id": "owner"}
    other = replace(event, details=canonical(event_details(lot="L-9999")))
    stale = (sign(identities["qam"], Role.QAM, Meaning.APPROVED, signed_payload_hash(other, "triage_open_capa", params), clock),)
    before = snapshot(machine)
    with pytest.raises(TransitionRejected) as caught:
        machine.fire("E-1", "triage_open_capa", identities["qam"], stale, **params)
    assert caught.value.code == "invalid_signature" and snapshot(machine) == before
    good = make_signatures(machine, event, "triage_open_capa", "qam", identities, **params)
    assert machine.fire("E-1", "triage_open_capa", identities["qam"], good, **params).state == EventState.CAPA_OPENED


# ---- the store keeps the details -------------------------------------------------------------------

@pytest.mark.req("ISO-4.2.5", "CA-r", "FDA-11")
def test_details_survive_a_store_round_trip(users, identities, tmp_path):
    clock = at(2026, 12, 3, 8, 0)
    machine = StateMachine(users, clock)
    first = event_details("complaint", description="Seal ü leak.\nSecond line.")
    second = event_details("trend_signal", lot=None, received_on="2025-06-30")
    machine.receive_event(identities["qam"], "E-1", first)
    machine.receive_event(identities["qam"], "E-2", second)
    params = {"risk_class": RiskClass.LOW, "rationale": "r", "owner_id": "owner"}
    event = machine.events["E-1"]
    machine.fire("E-1", "triage_open_capa", identities["qam"], make_signatures(machine, event, "triage_open_capa", "qam", identities, **params), **params)
    path = tmp_path / "store.sqlite3"
    assert CapaStore(path).save(machine) == len(machine.trail.entries)
    loaded = CapaStore(path).load(users, at(2027, 1, 1))
    assert loaded.events == machine.events
    assert loaded.trail.entries == machine.trail.entries
    assert (loaded.events["E-1"].details, loaded.events["E-2"].details) == (canonical(first), canonical(second))
    loaded.receive_event(identities["qam"], "E-3", event_details(received_on="2026-12-31"))
    assert CapaStore(path).save(loaded) == 1
