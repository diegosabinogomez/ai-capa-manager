"""Key tests: oracles for specs/2026-12-02-capa-store.md (HARNESS.md -> Test strength -> Oracle).

The oracle code below, from the line "CONTENT_MAX_BYTES = 65536" to the end of
oracle_load_accepts_prefix, was written by a subagent given only the spec text and the existing
type definitions, never the reference implementation
(logs/critique/capa-store/oracles-from-subagent.py, git-ignored). It is copied unchanged; only
this header, the imports and the property tests after it were added by Claude. The oracle never
imports or calls the code under test.
"""

from __future__ import annotations

import dataclasses
import enum
import hashlib
import json
import sqlite3
import tempfile
from collections import OrderedDict
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from capa.audit_trail import AuditTrailEntry
from capa.model import AgentActor, CapaRecord, CapaState, QualityEventRecord, RevisionStatus, SECTION_STATES, Section
from capa.signatures import SimulatedIdentity, canonical_json, signed_payload_hash
from capa.state_machine import StateMachine, TransitionRejected, canonical_content
from capa.store import CapaStore, StoreError
from tests.product.conftest import SECTION_CONTENT, event_details, make_signatures, open_capa
from tests.product.test_store_roundtrip import build_history, stored_rows, ticking_clock


class _Str(str):
    pass


class _Int(enum.IntEnum):
    ONE = 1


CONTENT_MAX_BYTES = 65536
CONTENT_MAX_DEPTH = 8
_ALLOWED = (str, int, bool, type(None), list, dict)
ENTRY_FIELDS = [f.name for f in dataclasses.fields(AuditTrailEntry)]


# 1 -------------------------------------------------------------------------------------------
def _value_ok(value, depth):
    if type(value) not in _ALLOWED:
        return False
    if type(value) is dict:
        if depth > CONTENT_MAX_DEPTH:
            return False
        for key, item in value.items():
            if type(key) is not str:
                return False
            if not _value_ok(item, depth + 1):
                return False
    if type(value) is list:
        if depth > CONTENT_MAX_DEPTH:
            return False
        for item in value:
            if not _value_ok(item, depth + 1):
                return False
    return True


def oracle_canonical_content(content):
    if type(content) is not dict:
        return None
    if not _value_ok(content, 1):
        return None
    try:
        text = json.dumps(content, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        size = len(text.encode("utf-8"))
    except (ValueError, UnicodeEncodeError):
        return None
    if size > CONTENT_MAX_BYTES:
        return None
    return text


# 2 -------------------------------------------------------------------------------------------
def _section_of_state(state):
    for section, section_state in SECTION_STATES.items():
        if section_state == state:
            return section
    return None


def _current_revision(capa, section):
    revisions = [r for r in capa.revisions if r.section == section]
    return max(revisions, key=lambda r: r.number)


def oracle_save_code(capas, users, capa_id, actor, content):
    try:
        known = type(capa_id) is str and capa_id in capas
    except TypeError:
        known = False
    if not known:
        return "unknown_record"
    if isinstance(actor, AgentActor):
        return "agent_not_allowed"
    user = actor.who_is_signing()
    registered = users.get(user.id)
    if registered is None or registered != user:
        return "unknown_actor"
    capa = capas[capa_id]
    section = _section_of_state(capa.state)
    if section is None:
        return "forbidden_transition"
    author = dict(capa.section_authors).get(section, capa.owner_id)
    if user.id != author:
        return "wrong_role"
    if _current_revision(capa, section).status != RevisionStatus.OPEN:
        return "revision_locked"
    if oracle_canonical_content(content) is None:
        return "invalid_params"
    return None


# 3 -------------------------------------------------------------------------------------------
def oracle_saved_record(capa, content):
    text = oracle_canonical_content(content)
    section = _section_of_state(capa.state)
    current = _current_revision(capa, section)
    new_revision = dataclasses.replace(current, content=text)
    revisions = tuple(new_revision if r is current else r for r in capa.revisions)
    return dataclasses.replace(capa, revisions=revisions)


def oracle_saved_entry_params(capa, content):
    text = oracle_canonical_content(content)
    section = _section_of_state(capa.state)
    current = _current_revision(capa, section)
    return (("content", text), ("revision", str(current.number)), ("section", section.value))


# 4 -------------------------------------------------------------------------------------------
def oracle_payload_hash(record, transition, params):
    if isinstance(record, CapaRecord):
        current = []
        for section in Section:
            revision = _current_revision(record, section)
            current.append({
                "section": section.value,
                "number": revision.number,
                "status": revision.status.value,
                "content_sha256": hashlib.sha256(revision.content.encode("utf-8")).hexdigest(),
            })
        payload = {
            "record_kind": "capa",
            "record_id": record.id,
            "state": record.state.value,
            "risk_class": record.risk_class.value,
            "owner_id": record.owner_id,
            "section_authors": [[s.value, a] for s, a in record.section_authors],
            "current_revisions": current,
            "event_details_sha256": None,
            "transition": transition,
            "params": params,
        }
    else:
        assert isinstance(record, QualityEventRecord)
        payload = {
            "record_kind": "event",
            "record_id": record.id,
            "state": record.state.value,
            "risk_class": record.risk_class.value if record.risk_class is not None else None,
            "owner_id": None,
            "section_authors": [],
            "current_revisions": [],
            "event_details_sha256": hashlib.sha256(record.details.encode("utf-8")).hexdigest(),
            "transition": transition,
            "params": params,
        }
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


# 5 -------------------------------------------------------------------------------------------
_EXPECTED_OBJECTS = {("table", "meta"), ("table", "trail"), ("trigger", "trail_no_update"), ("trigger", "trail_no_delete")}


def oracle_row_check(objects, trail_columns, meta_columns, meta, rows):
    # Schema check
    if set(objects) != _EXPECTED_OBJECTS:
        return "schema_mismatch"
    if list(trail_columns) != ["seq", "hash", "entry"] or list(meta_columns) != ["key", "value"]:
        return "schema_mismatch"
    if set(meta) != {"schema_version", "head_seq", "head_hash"} or meta["schema_version"] != "1":
        return "schema_mismatch"
    # Row check
    for i, (seq, row_hash, text) in enumerate(rows, 1):
        if type(seq) is not int or seq != i:
            return "trail_corrupt"
        if type(text) is not str:
            return "trail_corrupt"
        try:
            entry = json.loads(text)
        except ValueError:
            return "trail_corrupt"
        if type(entry) is not dict or set(entry) != set(ENTRY_FIELDS):
            return "trail_corrupt"
        if type(entry["seq"]) is not int or entry["seq"] != i:
            return "trail_corrupt"
        if entry["hash"] != row_hash:
            return "trail_corrupt"
    if meta["head_seq"] != str(len(rows)):
        return "trail_corrupt"
    expected_head = rows[-1][1] if rows else "0" * 64
    if meta["head_hash"] != expected_head:
        return "trail_corrupt"
    return None


# 6 -------------------------------------------------------------------------------------------
def oracle_load_accepts_prefix(row_texts_saved, boundaries, kept):
    if kept < 0 or kept > len(row_texts_saved):
        return False
    return kept in boundaries


# ==== property tests: the real code against the oracles above ===================================

_SETTINGS = settings(max_examples=250, derandomize=True, deadline=None, database=None,
                     suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow])

_KEYS = st.sampled_from(["", "a", "b", "z", "é", "k1", "a\ud800"]) | st.text(max_size=4)
_SCALARS = st.one_of(
    st.none(), st.booleans(), st.integers(-3, 3), st.sampled_from([10**4000, 10**5000, -(10**5000)]),
    st.text(max_size=6), st.sampled_from(["é" * 32760, "a" * 65520, "x\udfff"]),
    st.sampled_from([1.5, float("nan"), (1,), frozenset({1}), b"x", _Str("s"), _Int.ONE]),
)
_NON_STR_KEYS = st.sampled_from([1, True, None, ("t",), _Str("k")])


def _values(depth_left):
    if depth_left == 0:
        return _SCALARS
    inner = _values(depth_left - 1)
    keys = _KEYS | _NON_STR_KEYS
    return st.one_of(
        _SCALARS,
        st.lists(inner, max_size=3),
        st.dictionaries(keys, inner, max_size=3),
        st.builds(OrderedDict, st.dictionaries(_KEYS, inner, max_size=2)),
    )


def _chain(levels, leaf):
    value = leaf
    for level in range(levels - 1):
        value = [value] if level % 2 == 0 else {"k": value}
    return {"top": value}


_CONTENT = st.one_of(
    st.dictionaries(_KEYS | _NON_STR_KEYS, _values(3), max_size=4),
    st.builds(_chain, st.integers(6, 10), st.sampled_from([1, [], {}, 1.5])),
    st.builds(lambda n, c: {"t": c * n}, st.integers(32760, 32770), st.sampled_from(["é"])),
    st.builds(lambda n: {"t": "a" * n}, st.integers(65525, 65535)),
    st.sampled_from([[], "text", None, 1, (("k", 1),), OrderedDict(k=1)]),
)


@pytest.mark.req("CA-r", "ISO-4.2.5")
@_SETTINGS
@given(content=_CONTENT)
def test_canonical_content_matches_oracle(content):
    expected = oracle_canonical_content(content)
    if expected is None:
        with pytest.raises(TransitionRejected) as error:
            canonical_content(content)
        assert error.value.code == "invalid_params"
    else:
        assert canonical_content(content) == expected


_STATES = [CapaState.PROBLEM_RISK, CapaState.CONTAINMENT, CapaState.INVESTIGATION, CapaState.ACTION_PLANNING,
           CapaState.IMPLEMENTATION, CapaState.EFFECTIVENESS_PENDING, CapaState.EFFECTIVENESS_REVIEW,
           CapaState.CLOSURE_REVIEW, CapaState.CLOSURE_APPROVAL, "CLOSED", "CANCELLED", "REWORK"]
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

# An investigation in the CAPA file form that passes every INVESTIGATION approval guard for the
# basis "root_cause" (investigation-guards spec); saved before each investigation approval.
_INVESTIGATION = {
    "method": "ishikawa",
    "hypotheses": [{"id": "H1", "text": "fixture wear", "verification": "gauge check", "outcome": "confirmed", "evidence": ["gauge record G-1"]}],
    "root_causes": [{"id": "RC1", "text": "fixture wear", "evidence": ["gauge record G-1"]}],
    "potential_causes": [],
    "scope_extension": [{"item": "fixture F-2", "affected": False, "evidence": ["gauge record G-2"]}],
    "root_cause_not_found": None,
}


def _fire(machine, identities, record_id, transition, **params):
    record = machine.events.get(record_id) or machine.capas[record_id]
    actor = "qam"
    if transition.startswith("approve_") and transition != "approve_closure":
        section = next(s for s in Section if s.state == record.state)
        if dict(record.section_authors).get(section, record.owner_id) == record.qam_id:
            actor = "hoq"  # the HoQ approves a section the QAM wrote
    signatures = make_signatures(machine, record, transition, actor, identities, **params)
    return machine.fire(record_id, transition, identities[actor], signatures, **params)


def _capa_in(machine, identities, target, owner):
    capa = open_capa(machine, identities, owner_id=owner)
    walk_to = CapaState.CLOSURE_APPROVAL if target in ("CLOSED", "REWORK") else (
        CapaState.PROBLEM_RISK if target == "CANCELLED" else target)
    while machine.capas[capa.id].state != walk_to:
        transition, params = _PATH[machine.capas[capa.id].state]
        if transition.startswith("approve_"):
            record = machine.capas[capa.id]
            section = next(s for s in Section if s.state == record.state)
            author = dict(record.section_authors).get(section, record.owner_id)
            content = _INVESTIGATION if section == Section.INVESTIGATION else SECTION_CONTENT[section]
            machine.save_section_content(capa.id, identities[author], content, "section documented")
        _fire(machine, identities, capa.id, transition, **params)
    if target == "CLOSED":
        _fire(machine, identities, capa.id, "approve_closure")
    elif target == "CANCELLED":
        _fire(machine, identities, capa.id, "cancel", reason="opened_in_error")
    elif target == "REWORK":
        _fire(machine, identities, capa.id, "return_from_closure", target_section=Section.INVESTIGATION, comment="gap")
    return machine.capas[capa.id]


@pytest.mark.req("CA-r", "CA-c", "FDA-11")
@_SETTINGS
@given(
    owner=st.sampled_from(["owner", "qam", "sme"]),
    assign=st.sampled_from([None, "sme", "hoq", "owner"]), assign_section=st.sampled_from(list(Section)),
    actor=st.sampled_from(["author"] * 8 + ["owner", "qam", "sme", "hoq", "viewer", "agent", "forged", "stranger"]),
    which_id=st.sampled_from(["capa"] * 10 + ["event", "unknown", "none", "int", "list"]),
    lock=st.sampled_from([None] * 6 + [RevisionStatus.SIGNED, RevisionStatus.RETURNED]),
    target=st.sampled_from(_STATES + [CapaState.INVESTIGATION, CapaState.PROBLEM_RISK, CapaState.EFFECTIVENESS_REVIEW, "REWORK"]),
    content=st.one_of(st.dictionaries(_KEYS, _values(1), max_size=3), st.sampled_from([{"v": 1.5}, [], {"k": 10**5000}])),
)
def test_save_section_content_matches_oracle(target, owner, assign, assign_section, actor, which_id, lock, content, users, identities):
    machine = StateMachine(users, lambda: datetime(2026, 12, 2, 9, 30, tzinfo=timezone.utc))
    capa = _capa_in(machine, identities, target, owner)
    if assign is not None and capa.state not in (CapaState.CLOSED, CapaState.CANCELLED):
        capa = machine.fire(capa.id, "assign_section_author", identities["qam"], (), section=assign_section, author_id=assign)
    section = next((s for s in Section if s.state == capa.state), None)
    if lock is not None and section is not None:
        current = max((r for r in capa.revisions if r.section == section), key=lambda r: r.number)
        capa = replace(capa, revisions=tuple(replace(r, status=lock) if r == current else r for r in capa.revisions))
        machine.capas[capa.id] = capa
    capa_id = {"capa": capa.id, "event": capa.event_ids[0], "unknown": "CAPA-9999", "none": None, "int": 1, "list": [capa.id]}[which_id]
    if actor == "author":
        actor = dict(capa.section_authors).get(section, capa.owner_id) if section is not None else capa.owner_id
    who = {"agent": AgentActor("rca", "claude-x", "1"),
           "forged": SimulatedIdentity(replace(users["owner"], name="Forged")),
           "stranger": SimulatedIdentity(replace(users["owner"], id="stranger"))}.get(actor) or identities[actor]
    before_capas, before_entries = dict(machine.capas), machine.trail.entries
    expected = oracle_save_code(dict(machine.capas), dict(machine.users), capa_id, who, content)
    if expected is not None:
        with pytest.raises(TransitionRejected) as error:
            machine.save_section_content(capa_id, who, content, "draft")
        assert error.value.code == expected
        assert machine.capas == before_capas and machine.trail.entries == before_entries
        return
    result = machine.save_section_content(capa_id, who, content, "draft")
    assert result == oracle_saved_record(before_capas[capa_id], content) == machine.capas[capa_id]
    assert len(machine.trail.entries) == len(before_entries) + 1
    entry = machine.trail.entries[-1]
    assert entry.params == oracle_saved_entry_params(before_capas[capa_id], content)
    assert (entry.action, entry.actor_id, entry.record_id) == ("section_content_saved", who.who_is_signing().id, capa_id)


@pytest.mark.req("FDA-11")
@_SETTINGS
@given(
    target=st.sampled_from(_STATES), owner=st.sampled_from(["owner", "qam"]),
    contents=st.lists(st.tuples(st.sampled_from(list(Section)), st.sampled_from(["{}", '{"a":1}', '{"é":"x"}', '{"a":2}'])), max_size=6),
    authors=st.lists(st.tuples(st.sampled_from(list(Section)), st.sampled_from(["sme", "hoq"])), max_size=3, unique_by=lambda t: t[0]),
    transition=st.sampled_from(["approve_problem_risk", "cancel", "x"]),
    params=st.dictionaries(st.sampled_from(["reason", "comment", "containment_needed"]), st.one_of(st.text(max_size=4), st.booleans()), max_size=2),
    event=st.booleans(),
)
def test_payload_hash_matches_oracle(target, owner, contents, authors, transition, params, event, users, identities):
    machine = StateMachine(users, lambda: datetime(2026, 12, 2, 9, 30, tzinfo=timezone.utc))
    capa = _capa_in(machine, identities, target, owner)
    if event:
        record = machine.events[capa.event_ids[0]]
    else:
        revisions = list(capa.revisions)
        for section, text in contents:
            current = max((r for r in revisions if r.section == section), key=lambda r: r.number)
            revisions[revisions.index(current)] = replace(current, content=text)
        record = replace(capa, revisions=tuple(revisions), section_authors=tuple(sorted(authors, key=lambda t: list(Section).index(t[0]))))
    assert signed_payload_hash(record, transition, params) == oracle_payload_hash(record, transition, params)



@pytest.mark.req("FDA-11")
@pytest.mark.parametrize("description", ["Alarm silent.", "Siegel \u00fc undicht; \"Ger\u00e4t\"", "\u8b66\u62a5 \U0001f514", "tab\tand\nnew line"])
def test_payload_hash_of_an_event_binds_its_details_as_utf8(description, users, identities):
    # C1: the details text is hashed as UTF-8, also when it is not ASCII.
    machine = StateMachine(users, lambda: datetime(2026, 12, 2, 9, 30, tzinfo=timezone.utc))
    event = machine.receive_event(identities["qam"], "E-9", event_details(description=description))
    params = {"risk_class": "low", "rationale": "r", "owner_id": "owner"}
    assert signed_payload_hash(event, "triage_open_capa", params) == oracle_payload_hash(event, "triage_open_capa", params)

# ---- the store: row check and prefixes ---------------------------------------------------------

def _saved_store(users, identities, folder):
    machine = StateMachine(users, ticking_clock())
    bounds = build_history(machine, identities)
    path = Path(folder) / "store.sqlite3"
    CapaStore(path).save(machine)
    return path, machine, bounds


def _read(path):
    with sqlite3.connect(path) as conn:
        objects = set(conn.execute("SELECT type, name FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchall())
        trail_columns = [row[1] for row in conn.execute("PRAGMA table_info(trail)")]
        meta_columns = [row[1] for row in conn.execute("PRAGMA table_info(meta)")]
        meta = dict(conn.execute("SELECT key, value FROM meta").fetchall()) if ("table", "meta") in objects and meta_columns[:2] == ["key", "value"] else {}
        rows = conn.execute("SELECT seq, hash, entry FROM trail ORDER BY seq").fetchall() if trail_columns[:3] == ["seq", "hash", "entry"] else []
    return objects, trail_columns, meta_columns, meta, rows


_ENTRY_VALUES = st.one_of(st.integers(0, 70), st.booleans(), st.none(), st.text(max_size=3), st.floats(1, 3),
                          st.sampled_from(["0" * 64, "f" * 64]), st.lists(st.integers(0, 2), max_size=2))


@st.composite
def _edits(draw):
    kind = draw(st.sampled_from(["field", "drop_key", "add_key", "text", "seq_col", "hash_col", "head_seq", "head_hash",
                                 "delete", "schema", "meta"]))
    row = draw(st.sampled_from([1, 2, 5, 17, -1]))
    if kind == "field":
        return kind, row, draw(st.sampled_from(["seq", "hash", "prev_hash", "reason", "params", "timestamp"])), draw(_ENTRY_VALUES)
    if kind in ("drop_key", "add_key"):
        return kind, row, draw(st.sampled_from(["seq", "hash", "reason", "note"])), None
    if kind == "text":
        return kind, row, draw(st.sampled_from(["not json", "[]", "null", "{}", '{"seq":1}', " "])), None
    if kind in ("seq_col", "head_seq"):
        return kind, row, None, draw(st.sampled_from([-1, 0, 1, 2, 999, "03"]))
    if kind in ("hash_col", "head_hash"):
        return kind, row, None, draw(st.sampled_from(["0" * 64, "f" * 64, "row-1", "row-2"]))
    if kind == "schema":
        return kind, row, draw(st.sampled_from([
            "DROP TRIGGER trail_no_update", "CREATE TABLE extra (x)", "CREATE INDEX i1 ON trail (hash)",
            "ALTER TABLE trail ADD COLUMN note TEXT", "CREATE VIEW v1 AS SELECT 1"])), None
    if kind == "meta":
        return kind, row, draw(st.sampled_from([
            "UPDATE meta SET value = '2' WHERE key = 'schema_version'", "INSERT INTO meta VALUES ('x', 'y')",
            "DELETE FROM meta WHERE key = 'head_seq'"])), None
    return kind, row, None, None


def _apply(path, edits):
    rows = stored_rows(path)
    count = len(rows)
    with sqlite3.connect(path) as conn:
        triggers = conn.execute("SELECT name, sql FROM sqlite_master WHERE type = 'trigger'").fetchall()
        for name, _ in triggers:
            conn.execute(f"DROP TRIGGER {name}")
        restore = [sql for _, sql in triggers]
        for kind, row, key, value in edits:
            seq = count if row == -1 else row
            current = conn.execute("SELECT entry FROM trail WHERE seq = ?", (seq,)).fetchone()
            if kind in ("field", "drop_key", "add_key") and current is not None:
                try:
                    data = json.loads(current[0])
                except ValueError:
                    continue
                if type(data) is not dict:
                    continue
                if kind == "field":
                    data[key] = value
                elif kind == "drop_key":
                    data.pop(key, None)
                else:
                    data[key] = "x"
                conn.execute("UPDATE trail SET entry = ? WHERE seq = ?", (canonical_json(data), seq))
            elif kind == "text":
                conn.execute("UPDATE trail SET entry = ? WHERE seq = ?", (key, seq))
            elif kind == "seq_col":
                conn.execute("UPDATE OR IGNORE trail SET seq = ? WHERE seq = ?", (value, seq))
            elif kind == "hash_col":
                value = {"row-1": rows[0][1], "row-2": rows[1][1]}.get(value, value)
                conn.execute("UPDATE trail SET hash = ? WHERE seq = ?", (value, seq))
            elif kind == "head_seq":
                conn.execute("UPDATE meta SET value = ? WHERE key = 'head_seq'", (str(value),))
            elif kind == "head_hash":
                value = {"row-1": rows[0][1], "row-2": rows[1][1]}.get(value, value)
                conn.execute("UPDATE meta SET value = ? WHERE key = 'head_hash'", (value,))
            elif kind == "delete":
                conn.execute("DELETE FROM trail WHERE seq = ?", (seq,))
            elif kind == "schema":
                if key.startswith("DROP TRIGGER"):
                    restore = [sql for sql in restore if "trail_no_update" not in sql]
                else:
                    try:
                        conn.execute(key)
                    except sqlite3.OperationalError:  # the same statement drawn twice
                        pass
            elif kind == "meta":
                try:
                    conn.execute(key)
                except sqlite3.IntegrityError:  # the same row inserted twice
                    pass
        for sql in restore:
            conn.execute(sql)


@pytest.mark.req("CA-r", "ISO-4.2.5")
@settings(max_examples=150, derandomize=True, deadline=None, database=None,
          suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow])
@given(edits=st.lists(_edits(), min_size=0, max_size=3))
def test_row_check_matches_oracle(edits, users, identities):
    with tempfile.TemporaryDirectory() as folder:
        path, machine, _ = _saved_store(users, identities, folder)
        saved = stored_rows(path)
        _apply(path, edits)
        expected = oracle_row_check(*_read(path))
        try:
            loaded = CapaStore(path).load(users, ticking_clock())
        except StoreError as error:
            if expected is not None:
                assert error.code == expected
            else:
                # The oracle models the schema and row checks only; past them, only the replay may refuse.
                assert error.code == "replay_failed"
                assert stored_rows(path) != saved
            return
        assert expected is None
        rows = stored_rows(path)
        assert [row[2] for row in rows] == [row[2] for row in saved[:len(rows)]]
        assert loaded.trail.entries == machine.trail.entries[:len(rows)]


@pytest.mark.req("CA-r", "ISO-4.2.5")
@settings(max_examples=60, derandomize=True, deadline=None, database=None,
          suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow])
@given(fraction=st.floats(0, 1))
def test_truncated_store_loads_only_at_a_boundary(fraction, users, identities):
    with tempfile.TemporaryDirectory() as folder:
        path, machine, bounds = _saved_store(users, identities, folder)
        rows = stored_rows(path)
        kept = round(fraction * len(rows))
        with sqlite3.connect(path) as conn:
            conn.execute("DROP TRIGGER trail_no_delete")
            conn.execute("DELETE FROM trail WHERE seq > ?", (kept,))
            conn.execute("UPDATE meta SET value = ? WHERE key = 'head_seq'", (str(kept),))
            conn.execute("UPDATE meta SET value = ? WHERE key = 'head_hash'", (rows[kept - 1][1] if kept else "0" * 64,))
            conn.execute("CREATE TRIGGER trail_no_delete BEFORE DELETE ON trail BEGIN SELECT RAISE(ABORT, 'append-only'); END")
        if oracle_load_accepts_prefix([row[2] for row in rows], bounds, kept):
            assert CapaStore(path).load(users, ticking_clock()).trail.entries == machine.trail.entries[:kept]
        else:
            with pytest.raises(StoreError) as error:
                CapaStore(path).load(users, ticking_clock())
            assert error.value.code == "replay_failed"
