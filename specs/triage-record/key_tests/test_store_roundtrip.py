"""Key tests: the SQLite store keeps the whole trail, appends only, and loading rebuilds the records (capa-store spec)."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

import capa.signatures
import capa.store
from capa.audit_trail import AGENT_ACTIONS
from capa.guards import DEFAULT_GUARDS
from capa.model import AgentActor, CapaState, RiskClass, Section
from capa.state_machine import TRANSITIONS, StateMachine
from capa.store import CapaStore, StoreError
from tests.product.conftest import SECTION_CONTENT, event_details, make_signatures

PROMPT_SHA = "a" * 64

# Investigation contents in the CAPA file form (capa/capa_file.py), each passing every
# INVESTIGATION approval guard for the basis it is approved with in build_history.
INV_PROBABLE = {
    "method": "5_whys",
    "hypotheses": [
        {"id": "H1", "text": "worn die", "verification": "measure the die", "outcome": "open", "evidence": ["test T-1"]},
        {"id": "H2", "text": "press over-pressure", "verification": "read press logs", "outcome": "ruled_out", "evidence": ["press log P-4"]},
    ],
    "root_causes": [],
    "potential_causes": [],
    "scope_extension": [{"item": "die D-2 on line 3", "affected": True, "evidence": ["inspection I-9"]}],
    "root_cause_not_found": {"steps": "dies measured; press logs read", "probable_cause_ids": ["H1"], "approved_by": None},
}
INV_ROOT = {
    "method": "both",
    "hypotheses": [{"id": "H1", "text": "die and press setting", "verification": "trial run", "outcome": "confirmed", "evidence": ["T-1"]}],
    "root_causes": [{"id": "RC1", "text": "die and press setting", "evidence": ["T-1"]}],
    "potential_causes": [],
    "scope_extension": [{"item": "line 4 presses", "affected": False, "evidence": ["press audit A-2"]}],
    "root_cause_not_found": None,
}
INV_ROOT_REWORKED = {
    **INV_ROOT,
    "root_causes": [{"id": "RC1", "text": "die and press setting", "evidence": ["T-1", "T-2"]}],
    "potential_causes": [{"id": "PC1", "text": "die wear on other lines", "evidence": ["trend report R-5"]}],
}


PROBLEM = {"statement": "Seal leak — ünïcode", "severity": 4, "occurrence": 3, "risk_change_reason": None}
CONTAINMENT_1 = {"actions": [{"id": "C1", "description": "quarantine", "owner": "sme", "done_on": None, "result": None}], "none_needed_reason": None, "evidence": []}
CONTAINMENT_2 = {"actions": [{"id": "C1", "description": "quarantine lots 1-2", "owner": "sme", "done_on": "2026-12-01", "result": "held"}], "none_needed_reason": None, "evidence": ["hold record H-2"]}
EFFECTIVENESS_FAIL = {"checks": [{"id": "E1", "action_ids": ["A1"], "metric": "leaks", "baseline": "4", "target": "0", "data_source": "complaints", "window_start": None, "window_end": None, "result": "fail", "data": "leak recurred", "decided_on": None}]}


def text_of(content):
    return json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def ticking_clock(start=datetime(2026, 12, 2, 8, 0, tzinfo=timezone.utc)):
    now = [start]

    def clock():
        now[0] += timedelta(seconds=61, microseconds=1234)
        return now[0]

    return clock


def _fire(machine, identities, record_id, transition, actor="qam", **params):
    record = machine.events.get(record_id) or machine.capas[record_id]
    signatures = make_signatures(machine, record, transition, actor, identities, **params)
    return machine.fire(record_id, transition, identities[actor], signatures, **params)


_PATH = {
    CapaState.PROBLEM_RISK: ("approve_problem_risk", {}),
    CapaState.CONTAINMENT: ("approve_containment", {"containment_needed": True}),
    CapaState.INVESTIGATION: ("approve_investigation", {"cause_basis": "root_cause"}),
    CapaState.ACTION_PLANNING: ("approve_action_plan", {}),
    CapaState.IMPLEMENTATION: ("approve_implementation", {}),
    CapaState.EFFECTIVENESS_PENDING: ("start_effectiveness_review", {"trigger": "window_elapsed"}),
    CapaState.EFFECTIVENESS_REVIEW: ("approve_effectiveness_pass", {}),
    CapaState.CLOSURE_REVIEW: ("submit_for_closure_approval", {}),
}


def build_history(machine, identities, after=None):
    """A history that uses every action the store replays. Returns the operation boundaries:
    the trail lengths after each public call (a stored trail may end only at one of them).
    `after`, if given, is called after each public call."""
    bounds = [0]

    def mark():
        bounds.append(len(machine.trail.entries))
        if after is not None:
            after()

    def save(capa_id, actor, content):
        machine.save_section_content(capa_id, identities[actor], content, "draft")
        mark()

    def fire(record_id, transition, actor="qam", **params):
        _fire(machine, identities, record_id, transition, actor, **params)
        mark()

    def receive(event_id, source):
        machine.receive_event(identities["qam"], event_id, event_details(source, description=f"Event {event_id}: seal ü leak."))
        mark()

    def agent(action, capa_id, params):
        state = machine.capas[capa_id].state.value
        machine.trail.append_agent(
            timestamp=machine.clock(), agent=AgentActor("rca", "claude-opus-5-5", "1"), prompt_sha256=PROMPT_SHA,
            record_kind="capa", record_id=capa_id, action=action, state=state,
            reason="" if action == "agent_proposal" else "invalid_output", params=params)
        mark()

    def walk(capa_id, target):
        while machine.capas[capa_id].state != target:
            capa = machine.capas[capa_id]
            transition, params = _PATH[capa.state]
            section = next((item for item in Section if item.state == capa.state), None)
            if section is not None:
                current = max((item for item in capa.revisions if item.section == section), key=lambda item: item.number)
                if current.content == "{}":
                    save(capa_id, "owner", SECTION_CONTENT[section])
            fire(capa_id, transition, **params)

    receive("E-1", "complaint")
    fire("E-1", "triage_open_capa", risk_class=RiskClass.HIGH, rationale="seal leak", owner_id="owner")
    receive("E-2", "audit_finding")
    fire("E-2", "triage_no_action", risk_class=RiskClass.LOW, rationale="not a nonconformity")
    receive("E-3", "ncr")
    fire("E-3", "triage_correction_only", risk_class=RiskClass.MEDIUM, rationale="rework only")
    fire("E-3", "correction_verified", rationale="verified by inspection")
    receive("E-4", "complaint")
    fire("E-4", "triage_duplicate", risk_class=RiskClass.MEDIUM, rationale="same leak", duplicate_of="CAPA-0001")
    c1 = "CAPA-0001"
    save(c1, "owner", PROBLEM)
    fire(c1, "approve_problem_risk")
    fire(c1, "assign_section_author", section=Section.CONTAINMENT, author_id="sme")
    save(c1, "sme", CONTAINMENT_1)
    fire(c1, "return_section", comment="add lot list")
    save(c1, "sme", CONTAINMENT_2)
    fire(c1, "approve_containment", containment_needed=True)
    agent("agent_proposal", c1, (("input_sha256", "b" * 64), ("output", '{"h":1}'), ("output_sha256", "c" * 64)))
    agent("agent_output_rejected", c1, (("input_sha256", "b" * 64), ("raw_output", "not json")))
    agent("agent_run_failed", c1, (("input_sha256", "d" * 64),))
    save(c1, "owner", INV_PROBABLE)
    fire(c1, "approve_investigation", cause_basis="probable_cause")
    walk(c1, CapaState.EFFECTIVENESS_REVIEW)
    save(c1, "owner", EFFECTIVENESS_FAIL)
    fire(c1, "approve_effectiveness_fail", result="fail", reason="leak recurred")
    save(c1, "owner", INV_ROOT)
    walk(c1, CapaState.CLOSURE_APPROVAL)
    fire(c1, "return_from_closure", target_section=Section.INVESTIGATION, comment="evidence gap")
    save(c1, "owner", INV_ROOT_REWORKED)
    fire(c1, "approve_investigation", cause_basis="root_cause")
    walk(c1, CapaState.CLOSURE_APPROVAL)
    fire(c1, "approve_closure")
    receive("E-5", "audit_finding")
    fire("E-5", "triage_open_capa", risk_class=RiskClass.LOW, rationale="audit finding", owner_id="owner")
    receive("E-6", "audit_finding")
    fire("E-6", "triage_open_capa", risk_class=RiskClass.MEDIUM, rationale="same finding", owner_id="sme")
    fire("CAPA-0002", "cancel", reason="duplicate", successor_id="CAPA-0003")
    receive("E-7", "trend_signal")
    fire("E-7", "triage_open_capa", risk_class=RiskClass.LOW, rationale="opened in error", owner_id="owner")
    fire("CAPA-0004", "cancel", reason="opened_in_error")
    return bounds


@pytest.fixture
def history(users, identities):
    machine = StateMachine(users, ticking_clock())
    bounds = build_history(machine, identities)
    return machine, bounds


def stored_rows(path):
    with sqlite3.connect(path) as conn:
        return conn.execute("SELECT seq, hash, entry FROM trail ORDER BY seq").fetchall()


def stored_meta(path):
    with sqlite3.connect(path) as conn:
        return dict(conn.execute("SELECT key, value FROM meta").fetchall())


# ---- the history really uses every replayed action ---------------------------------------------

@pytest.mark.req("CA-r")
def test_history_covers_every_action(history):
    machine, _ = history
    actions = {entry.action for entry in machine.trail.entries}
    expected = {spec.name for spec in TRANSITIONS} | set(AGENT_ACTIONS) | {
        "event_received", "capa_created", "section_content_saved"}
    assert actions == expected


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_store_uses_the_signature_canonical_json():
    assert capa.store.canonical_json is capa.signatures.canonical_json
    assert capa.store.SCHEMA_VERSION == "1"


# ---- round trip ---------------------------------------------------------------------------------

@pytest.mark.req("CA-r", "ISO-4.2.5", "FDA-11")
def test_save_then_load_rebuilds_every_record(history, tmp_path, users):
    machine, _ = history
    path = tmp_path / "capa.sqlite3"
    assert CapaStore(path).save(machine) == len(machine.trail.entries)
    live_clock = ticking_clock(datetime(2027, 1, 1, tzinfo=timezone.utc))
    loaded = CapaStore(path).load(users, live_clock)
    assert loaded.events == machine.events
    assert loaded.capas == machine.capas
    assert loaded.trail.entries == machine.trail.entries
    assert loaded.trail.verify().ok
    assert loaded.clock is live_clock and loaded.users == users
    assert loaded.guards == DEFAULT_GUARDS
    rows = stored_rows(path)
    assert [row[0] for row in rows] == list(range(1, len(machine.trail.entries) + 1))
    assert [row[1] for row in rows] == [entry.hash for entry in machine.trail.entries]
    assert [row[2] for row in rows] == [capa.signatures.canonical_json(entry) for entry in machine.trail.entries]
    meta = stored_meta(path)
    assert meta == {"schema_version": "1", "head_seq": str(len(rows)), "head_hash": rows[-1][1]}


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_loaded_signed_content_is_the_saved_content(history, tmp_path, users):
    machine, _ = history
    path = tmp_path / "capa.sqlite3"
    CapaStore(path).save(machine)
    loaded = CapaStore(path).load(users, ticking_clock())
    investigation = sorted((r for r in loaded.capas["CAPA-0001"].revisions if r.section == Section.INVESTIGATION), key=lambda r: r.number)
    assert [(r.number, r.status.value, r.content) for r in investigation] == [
        (1, "signed", text_of(INV_PROBABLE)),
        (2, "signed", text_of(INV_ROOT)),
        (3, "signed", text_of(INV_ROOT_REWORKED)),
    ]
    assert loaded.capas["CAPA-0001"].state == CapaState.CLOSED


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_loaded_machine_continues_and_saves_only_new_entries(history, tmp_path, users, identities):
    machine, _ = history
    path = tmp_path / "capa.sqlite3"
    store = CapaStore(path)
    store.save(machine)
    assert store.save(machine) == 0
    loaded = store.load(users, ticking_clock(datetime(2027, 1, 1, tzinfo=timezone.utc)))
    count = len(loaded.trail.entries)
    loaded.save_section_content("CAPA-0003", identities["sme"], {"statement": "next", "severity": None, "occurrence": None, "risk_change_reason": None}, "draft")
    _fire(loaded, identities, "CAPA-0003", "approve_problem_risk")
    assert store.save(loaded) == 2
    rows = stored_rows(path)
    assert len(rows) == count + 2 and rows[-1][1] == loaded.trail.entries[-1].hash
    assert stored_meta(path)["head_seq"] == str(count + 2)
    again = store.load(users, ticking_clock())
    assert again.capas == loaded.capas and again.trail.entries == loaded.trail.entries


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_every_operation_boundary_saves_and_loads(users, identities, tmp_path):
    machine = StateMachine(users, ticking_clock())
    store = CapaStore(tmp_path / "step.sqlite3")
    appended = []
    # Saving after each operation, as a UI would, appends exactly that operation's entries.
    bounds = build_history(machine, identities, after=lambda: appended.append(store.save(machine)))
    assert appended == [current - previous for previous, current in zip(bounds, bounds[1:])]
    assert 2 in appended and all(count >= 1 for count in appended)
    loaded = store.load(users, ticking_clock())
    assert loaded.trail.entries == machine.trail.entries and loaded.capas == machine.capas


@pytest.mark.req("CA-r")
def test_missing_file_loads_empty_and_creates_nothing(tmp_path, users, clock):
    path = tmp_path / "absent.sqlite3"
    machine = CapaStore(path).load(users, clock)
    assert machine.events == {} and machine.capas == {} and machine.trail.entries == ()
    assert machine.clock is clock
    assert not path.exists()


@pytest.mark.req("CA-r")
def test_empty_file_loads_empty_and_save_creates_the_schema(tmp_path, users, clock, identities):
    path = tmp_path / "empty.sqlite3"
    path.write_bytes(b"")
    assert CapaStore(path).load(users, clock).trail.entries == ()
    machine = StateMachine(users, clock)
    machine.receive_event(identities["qam"], "E-1", event_details())
    assert CapaStore(path).save(machine) == 1
    with sqlite3.connect(path) as conn:
        objects = set(conn.execute("SELECT type, name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchall())
    assert objects == {("table", "meta"), ("table", "trail"), ("trigger", "trail_no_update"), ("trigger", "trail_no_delete")}


@pytest.mark.req("CA-r")
def test_saving_an_empty_machine_creates_an_empty_store(tmp_path, users, clock):
    path = tmp_path / "new.sqlite3"
    assert CapaStore(path).save(StateMachine(users, clock)) == 0
    assert stored_meta(path) == {"schema_version": "1", "head_seq": "0", "head_hash": "0" * 64}
    assert CapaStore(path).load(users, clock).trail.entries == ()


@pytest.mark.req("CA-r")
def test_load_passes_the_guards_to_the_machine(history, tmp_path, users):
    machine, _ = history
    path = tmp_path / "capa.sqlite3"
    CapaStore(path).save(machine)
    allow = lambda record, params: None  # noqa: E731
    loaded = CapaStore(path).load(users, ticking_clock(), {"scope_extension_documented": allow})
    assert loaded.guards["scope_extension_documented"] is allow
    with pytest.raises(ValueError):
        CapaStore(path).load(users, ticking_clock(), {"no_such_guard": allow})


# ---- append-only ------------------------------------------------------------------------------------

@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_database_refuses_update_and_delete_of_trail_rows(history, tmp_path):
    machine, _ = history
    path = tmp_path / "capa.sqlite3"
    CapaStore(path).save(machine)
    with sqlite3.connect(path) as conn:
        for statement in ("UPDATE trail SET entry = 'x' WHERE seq = 2", "DELETE FROM trail WHERE seq = 5", "DELETE FROM trail"):
            with pytest.raises(sqlite3.DatabaseError, match="append-only"):
                conn.execute(statement)
    assert len(stored_rows(path)) == len(machine.trail.entries)


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_save_refuses_a_machine_that_does_not_extend_the_stored_trail(history, tmp_path, users, identities):
    machine, _ = history
    path = tmp_path / "capa.sqlite3"
    store = CapaStore(path)
    store.save(machine)
    first = store.load(users, ticking_clock(datetime(2027, 1, 1, tzinfo=timezone.utc)))
    second = store.load(users, ticking_clock(datetime(2027, 2, 1, tzinfo=timezone.utc)))
    first.receive_event(identities["qam"], "E-20", event_details())
    second.receive_event(identities["qam"], "E-21", event_details())
    assert store.save(first) == 1
    rows = stored_rows(path)
    with pytest.raises(StoreError) as error:
        store.save(second)
    assert error.value.code == "diverged"
    assert stored_rows(path) == rows
    shorter = StateMachine(users, ticking_clock())
    with pytest.raises(StoreError) as error:
        store.save(shorter)
    assert error.value.code == "diverged"
    assert stored_rows(path) == rows and stored_meta(path)["head_seq"] == str(len(rows))


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_save_refuses_a_changed_earlier_entry_even_with_more_entries(history, tmp_path, users, identities):
    machine, _ = history
    path = tmp_path / "capa.sqlite3"
    store = CapaStore(path)
    store.save(machine)
    # another clock before 2026-12-06 (triage-record spec, P3: the history signs old-form triages)
    other = StateMachine(users, ticking_clock(datetime(2026, 11, 25, tzinfo=timezone.utc)))
    build_history(other, identities)
    other.receive_event(identities["qam"], "E-99", event_details())
    rows = stored_rows(path)
    with pytest.raises(StoreError) as error:
        store.save(other)
    assert error.value.code == "diverged" and stored_rows(path) == rows
