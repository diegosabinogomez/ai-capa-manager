"""Key tests: the state machine stores and enforces the triage judgements (triage-record spec,
Change steps 1 and 3; RISK-1, RISK-2, CA-a, ISO-4.2.5).

Every case goes through `StateMachine.fire` with valid signatures over the parameters fired, so a
refusal comes from the triage rules and not from a signature.
"""

from __future__ import annotations

from dataclasses import fields
from datetime import datetime, timedelta, timezone

import pytest

from capa.model import CapaRecord, EventState, Meaning, QualityEventRecord, RiskClass, Role, TriageScores, User
from capa.signatures import SimulatedIdentity, sign, signed_payload_hash
from capa.state_machine import StateMachine, TransitionRejected
from capa.store import CapaStore

UTC = timezone.utc
LAST_OLD = datetime(2026, 12, 5, 23, 59, 59, tzinfo=UTC)
FIRST_NEW = datetime(2026, 12, 6, 0, 0, 0, tzinfo=UTC)
LOW, MEDIUM, HIGH = RiskClass.LOW, RiskClass.MEDIUM, RiskClass.HIGH
TRIAGES = ("triage_no_action", "triage_correction_only", "triage_duplicate", "triage_open_capa")
USERS = {
    "qam": User("qam", "QA Manager", frozenset({Role.QAM})),
    "hoq": User("hoq", "Head of Quality", frozenset({Role.HOQ})),
    "owner": User("owner", "CAPA Owner", frozenset()),
}
IDS = {user_id: SimulatedIdentity(user) for user_id, user in USERS.items()}


class Clock:
    def __init__(self, now: datetime) -> None:
        self.now = now
        self.calls = 0

    def __call__(self) -> datetime:
        self.calls += 1
        return self.now


def details(source):
    return {"schema_version": "1", "source": source, "received_on": "2026-11-01", "product": "Infusion pump X200",
            "lot": "L-4471", "description": "The occlusion alarm did not sound during an infusion."}


def old(transition, risk=LOW, duplicate_of="CAPA-0001"):
    params = {"risk_class": risk, "rationale": "documented rationale"}
    if transition == "triage_duplicate":
        params["duplicate_of"] = duplicate_of
    if transition == "triage_open_capa":
        params["owner_id"] = "owner"
    return params


def new(transition, risk=LOW, potential="1", exposure="released", occurrence="1", direct=False, repeat=False, **extra):
    params = old(transition, risk, **extra)
    params.update(potential_severity=potential, exposure=exposure, occurrence=occurrence,
                  direct_process=direct, repeat_finding=repeat)
    return params


def signatures(record, transition, params):
    digest = signed_payload_hash(record, transition, params)
    return (sign(IDS["qam"], Role.QAM, Meaning.APPROVED, digest, lambda: datetime(2026, 12, 1, tzinfo=UTC)),)


def fire(machine, record_id, transition, params, signed_params=None):
    record = machine.events.get(record_id) or machine.capas.get(record_id)
    return machine.fire(record_id, transition, IDS["qam"], signatures(record, transition, signed_params or params), **params)


def machine_at(now, source="complaint", with_capa=False):
    clock = Clock(now)
    machine = StateMachine(USERS, clock)
    if with_capa:
        # a CAPA to link duplicates to, opened under the rules in force at `now`
        support = machine.receive_event(IDS["qam"], "E-0", details("ncr"))
        params = new("triage_open_capa", LOW) if now >= FIRST_NEW else old("triage_open_capa")
        if params.get("exposure"):
            params["exposure"] = "unclear"
        fire(machine, support.id, "triage_open_capa", params)
    machine.receive_event(IDS["qam"], "E-1", details(source))
    return machine, clock


def snapshot(machine):
    return (dict(machine.events), dict(machine.capas), dict(machine.triage_scores), len(machine.trail.entries))


def rejected(machine, record_id, transition, params, signed_params=None):
    before = snapshot(machine)
    with pytest.raises(TransitionRejected) as caught:
        fire(machine, record_id, transition, params, signed_params)
    assert snapshot(machine) == before, "a refused triage changed the machine"
    assert caught.value.detail == ""
    return caught.value.code


# --- record shapes ---------------------------------------------------------------------------

@pytest.mark.req("RISK-1", "CA-a")
def test_record_shapes():
    # the scores live on the machine, not on the records: a record is part of every agent input
    assert [item.name for item in fields(QualityEventRecord)] == ["id", "source", "state", "risk_class", "capa_id", "details"]
    assert [item.name for item in fields(CapaRecord)] == ["id", "state", "risk_class", "qam_id", "owner_id", "event_ids", "section_authors", "revisions", "closure_rework"]
    machine, _ = machine_at(FIRST_NEW)
    assert machine.triage_scores == {}


# --- each refusal through fire changes nothing ------------------------------------------------

REFUSALS = (
    # code, source, transition, params, clock
    ("invalid_params", "complaint", "triage_open_capa", {k: v for k, v in new("triage_open_capa").items() if k != "occurrence"}, FIRST_NEW),
    ("rules_not_in_force", "complaint", "triage_open_capa", new("triage_open_capa"), LAST_OLD),
    ("risk_scores_required", "complaint", "triage_open_capa", old("triage_open_capa"), FIRST_NEW),
    ("exposure_must_be_released", "maude_report", "triage_open_capa", new("triage_open_capa", LOW, "1", "unclear"), FIRST_NEW),
    ("audit_answer_wrong_source", "trend_signal", "triage_open_capa", new("triage_open_capa", LOW, "1", "released", "1", False, True), FIRST_NEW),
    ("risk_class_mismatch", "ncr", "triage_open_capa", new("triage_open_capa", LOW, "4", "contained", "2"), FIRST_NEW),
    ("risk_class_mismatch", "audit_finding", "triage_open_capa", new("triage_open_capa", LOW, "2", "unclear", "2", True), FIRST_NEW),
    ("risk_high_requires_capa", "complaint", "triage_correction_only", new("triage_correction_only", HIGH, "4"), FIRST_NEW),
    ("risk_high_requires_capa", "complaint", "triage_no_action", old("triage_no_action", HIGH), LAST_OLD),
    ("direct_repeat_requires_capa", "audit_finding", "triage_no_action", new("triage_no_action", MEDIUM, "2", "unclear", "2", True, True), FIRST_NEW),
)


@pytest.mark.req("RISK-1", "RISK-2", "CA-c")
@pytest.mark.parametrize("code, source, transition, params, now", REFUSALS)
def test_each_refusal_through_fire_changes_nothing(code, source, transition, params, now):
    machine, _ = machine_at(now, source)
    assert rejected(machine, "E-1", transition, params) == code
    assert machine.events["E-1"].state == EventState.TRIAGE_REVIEW and "E-1" not in machine.triage_scores


@pytest.mark.req("RISK-1", "RISK-2")
@pytest.mark.parametrize("code, source, transition, params, now", REFUSALS)
def test_the_triage_rules_run_before_the_signatures(code, source, transition, params, now):
    # the same refusal with a signature over other parameters: the triage code comes first
    machine, _ = machine_at(now, source)
    signed = dict(params, rationale="another rationale")
    assert rejected(machine, "E-1", transition, params, signed) == code
    assert machine.events["E-1"].state == EventState.TRIAGE_REVIEW and "E-1" not in machine.triage_scores


@pytest.mark.req("RISK-1", "RISK-2")
@pytest.mark.parametrize("transition", TRIAGES)
def test_a_partial_or_extended_set_through_fire_is_invalid(transition):
    for shape, now in ((old, LAST_OLD), (new, FIRST_NEW)):
        for missing in shape(transition):
            machine, _ = machine_at(now, "complaint", with_capa=True)
            params = shape(transition)
            del params[missing]
            assert rejected(machine, "E-1", transition, params) == "invalid_params", (missing, now)
        machine, _ = machine_at(now, "complaint", with_capa=True)
        assert rejected(machine, "E-1", transition, dict(shape(transition), extra="x")) == "invalid_params"


@pytest.mark.req("RISK-1")
def test_the_machine_refuses_a_judgement_set_on_other_transitions():
    machine, _ = machine_at(FIRST_NEW, "ncr")
    fire(machine, "E-1", "triage_correction_only", new("triage_correction_only", LOW, "2", "unclear", "1"))
    params = {"rationale": "verified", "potential_severity": "1", "exposure": "released", "occurrence": "1",
              "direct_process": False, "repeat_finding": False}
    assert rejected(machine, "E-1", "correction_verified", params) == "invalid_params"


# --- what is stored ---------------------------------------------------------------------------

@pytest.mark.req("RISK-1", "CA-a", "ISO-4.2.5")
@pytest.mark.parametrize("transition", TRIAGES)
def test_the_judgements_are_stored_on_the_event_and_in_the_trail(transition):
    machine, _ = machine_at(FIRST_NEW, "audit_finding", with_capa=True)
    params = new(transition, MEDIUM, "4", "contained", "3", False, True)
    if transition == "triage_duplicate":
        params["duplicate_of"] = "CAPA-0001"
    entries = len(machine.trail.entries)
    fire(machine, "E-1", transition, params)
    event = machine.events["E-1"]
    assert machine.triage_scores["E-1"] == TriageScores("0.14", 4, "contained", 2, 3, False, True)
    assert event.risk_class is MEDIUM
    entry = machine.trail.entries[entries]
    assert entry.action == transition and entry.record_id == "E-1"
    stored = dict(entry.params)
    assert (stored["potential_severity"], stored["exposure"], stored["occurrence"], stored["direct_process"], stored["repeat_finding"]) \
        == ("4", "contained", "3", False, True)
    assert stored["risk_class"] == "medium"
    if transition == "triage_open_capa":
        capa = machine.capas[event.capa_id]
        assert capa.event_ids == ("E-1",) and capa.risk_class is MEDIUM
        assert machine.trail.entries[entries + 1].action == "capa_created"


@pytest.mark.req("RISK-1", "CA-a")
def test_the_scores_stay_with_the_event_after_a_later_transition():
    machine, _ = machine_at(FIRST_NEW, "ncr")
    fire(machine, "E-1", "triage_correction_only", new("triage_correction_only", MEDIUM, "5", "contained", "1"))
    fire(machine, "E-1", "correction_verified", {"rationale": "verified"})
    assert machine.events["E-1"].state == EventState.EVENT_CLOSED
    assert machine.triage_scores["E-1"] == TriageScores("0.14", 5, "contained", 2, 1, False, False)


# --- §6.5: the date edge, read once ------------------------------------------------------------

@pytest.mark.req("RISK-2")
@pytest.mark.parametrize("transition", TRIAGES)
def test_the_date_edge_for_both_sets(transition):
    for now, params, expected in (
        (LAST_OLD, old(transition), "0.13"),
        (FIRST_NEW, new(transition), "0.14"),
        (LAST_OLD + timedelta(days=-30), old(transition), "0.13"),
        (FIRST_NEW + timedelta(days=30), new(transition), "0.14"),
    ):
        machine, _ = machine_at(now, "complaint", with_capa=True)
        fire(machine, "E-1", transition, params)
        assert machine.triage_scores["E-1"].rules == expected
        if expected == "0.13":
            assert machine.triage_scores["E-1"] == TriageScores("0.13", None, None, None, None, None, None)


@pytest.mark.req("RISK-2")
def test_the_signing_date_is_the_trail_entrys_and_the_clock_is_read_once():
    machine, clock = machine_at(LAST_OLD, "complaint")
    calls = clock.calls

    def tick():
        clock.calls += 1
        return LAST_OLD if clock.calls == calls + 1 else FIRST_NEW

    machine.clock = tick
    entries = len(machine.trail.entries)
    fire(machine, "E-1", "triage_open_capa", old("triage_open_capa"))
    assert clock.calls == calls + 1
    assert machine.triage_scores["E-1"].rules == "0.13"
    assert {datetime.fromisoformat(entry.timestamp) for entry in machine.trail.entries[entries:]} == {LAST_OLD}


@pytest.mark.req("RISK-2")
def test_the_clock_is_read_once_for_a_refused_triage():
    machine, clock = machine_at(FIRST_NEW, "complaint")
    calls = clock.calls
    with pytest.raises(TransitionRejected):
        fire(machine, "E-1", "triage_open_capa", old("triage_open_capa"))
    assert clock.calls == calls + 1


# --- signatures cover the judgements ---------------------------------------------------------

@pytest.mark.req("RISK-1", "ISO-4.2.5")
@pytest.mark.parametrize("name, signed_value", (
    ("potential_severity", "5"), ("exposure", "unclear"), ("occurrence", "2"),
    ("direct_process", True), ("repeat_finding", True),
))
def test_a_signature_over_other_judgements_is_refused(name, signed_value):
    machine, _ = machine_at(FIRST_NEW, "audit_finding")
    fired = new("triage_open_capa", HIGH, "4", "released", "1")
    signed = dict(fired, **{name: signed_value})
    assert rejected(machine, "E-1", "triage_open_capa", fired, signed) == "invalid_signature"
    fire(machine, "E-1", "triage_open_capa", fired)
    assert machine.triage_scores["E-1"] == TriageScores("0.14", 4, "released", 4, 1, False, False)


# --- save and load ---------------------------------------------------------------------------

@pytest.mark.req("RISK-1", "RISK-2", "ISO-4.2.5")
def test_save_and_load_keep_the_scores_and_the_rules_across_the_cut(tmp_path):
    clock = Clock(LAST_OLD - timedelta(hours=1))
    machine = StateMachine(USERS, clock)
    for event_id, source in (("E-1", "complaint"), ("E-2", "audit_finding"), ("E-3", "ncr")):
        machine.receive_event(IDS["qam"], event_id, details(source))
    fire(machine, "E-1", "triage_open_capa", old("triage_open_capa", HIGH))
    clock.now = FIRST_NEW + timedelta(hours=1)
    fire(machine, "E-2", "triage_duplicate", new("triage_duplicate", MEDIUM, "2", "unclear", "2", True, True))
    fire(machine, "E-3", "triage_correction_only", new("triage_correction_only", MEDIUM, "4", "contained", "1"))
    store = CapaStore(tmp_path / "triage.sqlite3")
    store.save(machine)
    loaded = store.load(USERS, lambda: datetime(2027, 1, 1, tzinfo=UTC))
    assert loaded.events == machine.events
    assert loaded.triage_scores == machine.triage_scores
    assert loaded.triage_scores["E-1"] == TriageScores("0.13", None, None, None, None, None, None)
    assert loaded.triage_scores["E-2"] == TriageScores("0.14", 2, "unclear", 2, 2, True, True)
    assert loaded.triage_scores["E-3"] == TriageScores("0.14", 4, "contained", 2, 1, False, False)
    assert loaded.capas == machine.capas
    assert [entry.timestamp for entry in loaded.trail.entries] == [entry.timestamp for entry in machine.trail.entries]
