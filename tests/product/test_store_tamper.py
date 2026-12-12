"""Key tests: loading refuses a changed, broken or unreplayable store with the right code (capa-store spec)."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from capa.audit_trail import AuditTrailEntry
from capa.model import Role
from capa.signatures import canonical_json
from capa.state_machine import StateMachine
from capa.store import CapaStore, StoreError
from tests.product.test_store_roundtrip import build_history, stored_meta, stored_rows, ticking_clock
from tests.product.conftest import event_details

CODES = {"schema_mismatch", "trail_corrupt", "replay_failed", "diverged"}
FIELDS = tuple(AuditTrailEntry.__dataclass_fields__)


@pytest.fixture
def saved(users, identities, tmp_path):
    machine = StateMachine(users, ticking_clock())
    bounds = build_history(machine, identities)
    path = tmp_path / "capa.sqlite3"
    CapaStore(path).save(machine)
    return path, machine, bounds


def _refused(path, users, code, guards=None):
    with pytest.raises(StoreError) as error:
        CapaStore(path).load(users, ticking_clock(), guards)
    assert error.value.code == code
    assert error.value.code in CODES


def _accepted(path, users):
    return CapaStore(path).load(users, ticking_clock())


def _edit(path, statements):
    """Run SQL on the store with the append-only triggers lifted, then restore them unchanged."""
    with sqlite3.connect(path) as conn:
        triggers = conn.execute("SELECT name, sql FROM sqlite_master WHERE type = 'trigger' ORDER BY name").fetchall()
        for name, _ in triggers:
            conn.execute(f"DROP TRIGGER {name}")
        for statement, args in statements:
            conn.execute(statement, args)
        for _, sql in triggers:
            conn.execute(sql)


def _set_entry(path, seq, text, digest=None):
    statements = [("UPDATE trail SET entry = ? WHERE seq = ?", (text, seq))]
    if digest is not None:
        statements.append(("UPDATE trail SET hash = ? WHERE seq = ?", (digest, seq)))
    _edit(path, statements)


def _set_head(path, head_seq, head_hash):
    _edit(path, [("UPDATE meta SET value = ? WHERE key = 'head_seq'", (str(head_seq),)),
                 ("UPDATE meta SET value = ? WHERE key = 'head_hash'", (head_hash,))])


def _hash(data):
    return hashlib.sha256(canonical_json({k: v for k, v in data.items() if k != "hash"}).encode()).hexdigest()


def _rewrite_from(path, seq, change):
    """Change entry `seq` with `change(data)`, then recompute hash and prev_hash of it and every
    later entry and the head, as a forger who knows the chain rule would."""
    rows = stored_rows(path)
    previous = rows[seq - 2][1] if seq > 1 else "0" * 64
    statements = []
    for row_seq, _, text in rows[seq - 1:]:
        data = json.loads(text)
        if row_seq == seq:
            change(data)
        data["prev_hash"] = previous
        data["hash"] = _hash(data)
        previous = data["hash"]
        statements.append(("UPDATE trail SET entry = ?, hash = ? WHERE seq = ?", (canonical_json(data), data["hash"], row_seq)))
    statements.append(("UPDATE meta SET value = ? WHERE key = 'head_hash'", (previous,)))
    _edit(path, statements)


def _seq_of(machine, action, nth=0):
    return [e.seq for e in machine.trail.entries if e.action == action][nth]


_CHANGES = {
    "seq": lambda v: v + 1,
    "timestamp": lambda v: (datetime.fromisoformat(v) + timedelta(microseconds=1)).isoformat(),
    "actor_id": lambda v: "qam2" if v != "qam2" else "qam",
    "actor_kind": lambda v: "agent" if v == "human" else "human",
    "record_kind": lambda v: "event" if v == "capa" else "capa",
    "record_id": lambda v: v + "X",
    "action": lambda v: "triage_no_action" if v != "triage_no_action" else "triage_correction_only",
    "before_state": lambda v: "CLOSED" if v != "CLOSED" else "CANCELLED",
    "after_state": lambda v: "CLOSED" if v != "CLOSED" else "CANCELLED",
    "reason": lambda v: v + " changed",
    "params": lambda v: v + [["extra", "x"]],
    "signatures": lambda v: v[:-1] if v else [{"signer_id": "qam"}],
    "revisions_opened": lambda v: v + [["investigation", 9]],
    "model_id": lambda v: "claude-other" if v else "claude-x",
    "prompt_version": lambda v: "2" if v else "1",
    "prompt_sha256": lambda v: "e" * 64,
    "prev_hash": lambda v: "f" * 64,
    "hash": lambda v: "f" * 64,
}


@pytest.mark.req("CA-r", "ISO-4.2.5", "FDA-11")
def test_every_field_is_in_the_change_table():
    assert set(_CHANGES) == set(FIELDS)


@pytest.mark.req("CA-r", "ISO-4.2.5", "FDA-11")
@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize("which", ["first", "signed_later", "agent_later", "content_later", "capa_created"])
def test_any_changed_field_is_refused(field, which, saved, users):
    path, machine, _ = saved
    seq = {"first": 1, "signed_later": _seq_of(machine, "approve_investigation"),
           "agent_later": _seq_of(machine, "agent_proposal"),
           "content_later": _seq_of(machine, "section_content_saved", 3),
           "capa_created": _seq_of(machine, "capa_created", 1)}[which]  # the second entry of one call
    data = json.loads(stored_rows(path)[seq - 1][2])
    data[field] = _CHANGES[field](data[field])
    _set_entry(path, seq, canonical_json(data))
    _refused(path, users, "trail_corrupt" if field in {"seq", "hash"} else "replay_failed")


@pytest.mark.req("CA-r", "ISO-4.2.5", "FDA-11")
@pytest.mark.parametrize("target,change", [
    ("section_content_saved", lambda d: d["params"].__setitem__(0, ["content", '{"root_cause":"forged"}'])),
    ("triage_open_capa", lambda d: d["params"].__setitem__(1, ["rationale", "forged rationale"])),
    ("approve_investigation", lambda d: d["signatures"][1].__setitem__("signer_id", "qam2")),
    ("approve_closure", lambda d: d["signatures"].pop()),
    ("cancel", lambda d: d.__setitem__("reason", "forged")),
])
def test_rechained_change_is_still_refused_by_the_replay(target, change, saved, users):
    path, machine, _ = saved
    nth = 4 if target == "section_content_saved" else 0  # the content signed by the first investigation approval
    _rewrite_from(path, _seq_of(machine, target, nth), change)
    _refused(path, users, "replay_failed")


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_rechained_unsigned_agent_output_is_a_known_limit(saved, users):
    # Spec, Out of scope: a forger who rewrites the chain consistently is detected only where a
    # signature or a rule covers the changed data; an agent entry carries no signature.
    path, machine, _ = saved
    _rewrite_from(path, _seq_of(machine, "agent_proposal"), lambda d: d["params"].__setitem__(1, ["output", '{"h":2}']))
    loaded = _accepted(path, users)
    assert dict(loaded.trail.entries[_seq_of(machine, "agent_proposal") - 1].params)["output"] == '{"h":2}'


@pytest.mark.req("CA-r", "ISO-4.2.5")
@pytest.mark.parametrize("which", ["first", "middle", "last"])
def test_deleted_row_refused(which, saved, users):
    path, machine, _ = saved
    count = len(machine.trail.entries)
    seq = {"first": 1, "middle": count // 2, "last": count}[which]
    _edit(path, [("DELETE FROM trail WHERE seq = ?", (seq,))])
    _refused(path, users, "trail_corrupt")


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_truncation_with_head_update_at_an_operation_boundary_is_a_known_limit(saved, users):
    path, machine, bounds = saved
    keep = bounds[-3]
    rows = stored_rows(path)
    _edit(path, [("DELETE FROM trail WHERE seq > ?", (keep,))])
    _set_head(path, keep, rows[keep - 1][1])
    loaded = _accepted(path, users)
    assert loaded.trail.entries == machine.trail.entries[:keep]


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_truncation_inside_an_operation_refused(saved, users):
    path, machine, _ = saved
    keep = _seq_of(machine, "triage_open_capa")  # drops its capa_created entry
    rows = stored_rows(path)
    _edit(path, [("DELETE FROM trail WHERE seq > ?", (keep,))])
    _set_head(path, keep, rows[keep - 1][1])
    _refused(path, users, "replay_failed")


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_lone_capa_created_row_refused(saved, users):
    path, machine, _ = saved
    seq = _seq_of(machine, "capa_created")
    data = json.loads(stored_rows(path)[seq - 1][2])
    data.update(seq=1, prev_hash="0" * 64)
    data["hash"] = _hash(data)
    _edit(path, [("DELETE FROM trail", ()), ("INSERT INTO trail VALUES (1, ?, ?)", (data["hash"], canonical_json(data)))])
    _set_head(path, 1, data["hash"])
    _refused(path, users, "replay_failed")


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_unknown_action_refused(saved, users):
    path, machine, _ = saved
    _rewrite_from(path, _seq_of(machine, "approve_problem_risk"), lambda d: d.__setitem__("action", "approve_everything"))
    _refused(path, users, "replay_failed")


@pytest.mark.req("CA-r", "ISO-4.2.5", "FDA-11")
def test_forged_extra_row_refused(saved, users):
    path, machine, _ = saved
    rows = stored_rows(path)
    data = json.loads(rows[_seq_of(machine, "approve_closure") - 1][2])
    data.update(seq=len(rows) + 1, prev_hash=rows[-1][1])
    data["hash"] = _hash(data)
    _edit(path, [("INSERT INTO trail VALUES (?, ?, ?)", (data["seq"], data["hash"], canonical_json(data)))])
    _set_head(path, data["seq"], data["hash"])
    _refused(path, users, "replay_failed")


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_swapped_rows_refused(saved, users):
    path, _, _ = saved
    rows = stored_rows(path)
    _edit(path, [("UPDATE trail SET hash = ?, entry = ? WHERE seq = 2", (rows[2][1], rows[2][2])),
                 ("UPDATE trail SET hash = ?, entry = ? WHERE seq = 3", (rows[1][1], rows[1][2]))])
    _refused(path, users, "trail_corrupt")


@pytest.mark.req("CA-r", "ISO-4.2.5")
@pytest.mark.parametrize("seq_shift,hash_ok", [(1, True), (-1, True), (0, False)])
def test_head_must_match_the_last_row(seq_shift, hash_ok, saved, users):
    path, _, _ = saved
    rows = stored_rows(path)
    _set_head(path, len(rows) + seq_shift, rows[-1][1] if hash_ok else rows[-2][1])
    _refused(path, users, "trail_corrupt")


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_hash_column_must_match_the_entry(saved, users):
    path, _, _ = saved
    _edit(path, [("UPDATE trail SET hash = ? WHERE seq = 4", ("f" * 64,))])
    _refused(path, users, "trail_corrupt")


@pytest.mark.req("CA-r", "ISO-4.2.5")
@pytest.mark.parametrize("text", ["not json", "[]", "null", '{"seq":2}'])
def test_entry_text_must_be_an_object_with_the_entry_fields(text, saved, users):
    path, _, _ = saved
    _set_entry(path, 2, text)
    _refused(path, users, "trail_corrupt")


@pytest.mark.req("CA-r", "ISO-4.2.5")
@pytest.mark.parametrize("seq,value", [(1, True), (1, 1.0), (1, "1"), (5, 5.0), (5, "5")])
def test_entry_seq_must_be_a_json_integer(seq, value, saved, users):
    path, _, _ = saved
    data = json.loads(stored_rows(path)[seq - 1][2])
    data["seq"] = value
    _set_entry(path, seq, canonical_json(data))
    _refused(path, users, "trail_corrupt")


@pytest.mark.req("CA-r", "ISO-4.2.5")
@pytest.mark.parametrize("which", ["missing", "extra"])
def test_entry_keys_must_be_exactly_the_fields(which, saved, users):
    path, _, _ = saved
    data = json.loads(stored_rows(path)[4][2])
    if which == "missing":
        del data["reason"]
    else:
        data["note"] = "x"
    _set_entry(path, 5, canonical_json(data))
    _refused(path, users, "trail_corrupt")


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_non_canonical_text_of_the_same_entry_refused(saved, users):
    path, _, _ = saved
    data = json.loads(stored_rows(path)[4][2])
    _set_entry(path, 5, json.dumps(data, sort_keys=True, ensure_ascii=False))
    _refused(path, users, "replay_failed")


@pytest.mark.req("CA-r")
@pytest.mark.parametrize("statement", [
    "DROP TRIGGER trail_no_update",
    "DROP TRIGGER trail_no_delete",
    "CREATE TABLE extra (x)",
    "CREATE INDEX trail_hash ON trail (hash)",
    "ALTER TABLE trail ADD COLUMN note TEXT",
    "ALTER TABLE meta ADD COLUMN note TEXT",
    "UPDATE meta SET value = '2' WHERE key = 'schema_version'",
    "INSERT INTO meta VALUES ('extra', 'x')",
    "DELETE FROM meta WHERE key = 'head_hash'",
])
def test_schema_must_be_exactly_version_1(statement, saved, users):
    path, _, _ = saved
    with sqlite3.connect(path) as conn:
        conn.execute(statement)
    _refused(path, users, "schema_mismatch")


@pytest.mark.req("CA-r")
def test_not_a_database_refused(tmp_path, users):
    path = tmp_path / "text.sqlite3"
    path.write_text("this is not a database file, only text " * 20)
    _refused(path, users, "schema_mismatch")


@pytest.mark.req("CA-r", "FDA-11")
def test_actor_missing_from_users_refused(saved, users):
    path, _, _ = saved
    _refused(path, {k: v for k, v in users.items() if k != "sme"}, "replay_failed")


@pytest.mark.req("CA-r", "FDA-11")
def test_actor_with_changed_roles_refused(saved, users):
    path, _, _ = saved
    changed = dict(users, hoq=replace(users["hoq"], roles=frozenset({Role.QAM})))
    _refused(path, changed, "replay_failed")


@pytest.mark.req("CA-r")
def test_a_rule_that_now_refuses_a_stored_step_refuses_the_load(saved, users):
    # PO decision (spec, option 1): stored data is replayed under the current rules.
    path, _, _ = saved
    _refused(path, users, "replay_failed", {"scope_extension_documented": lambda record, params: "missing"})


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_save_on_a_corrupt_store_refuses_and_writes_nothing(saved, users, identities):
    path, machine, _ = saved
    _edit(path, [("UPDATE trail SET hash = ? WHERE seq = 4", ("f" * 64,))])
    rows, meta = stored_rows(path), stored_meta(path)
    machine.receive_event(identities["qam"], "E-50", event_details())
    with pytest.raises(StoreError) as error:
        CapaStore(path).save(machine)
    assert error.value.code == "trail_corrupt"
    assert stored_rows(path) == rows and stored_meta(path) == meta
    with sqlite3.connect(path) as conn:
        conn.execute("UPDATE meta SET value = '2' WHERE key = 'schema_version'")
    with pytest.raises(StoreError) as error:
        CapaStore(path).save(machine)
    assert error.value.code == "schema_mismatch" and stored_rows(path) == rows


# ---- cases added after the spec-time mutation sweep (sweep-ref-1) --------------------------------

@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_gap_in_seq_with_a_matching_head_refused(saved, users):
    path, machine, _ = saved
    rows = stored_rows(path)
    _edit(path, [("DELETE FROM trail WHERE seq = 3", ())])
    _set_head(path, len(rows) - 1, rows[-1][1])
    _refused(path, users, "trail_corrupt")


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_first_row_renumbered_to_zero_refused(saved, users):
    path, _, _ = saved
    rows = stored_rows(path)
    data = json.loads(rows[0][2])
    data["seq"] = 0
    _edit(path, [("DELETE FROM trail WHERE seq = 1", ()),
                 ("INSERT INTO trail VALUES (0, ?, ?)", (rows[0][1], canonical_json(data)))])
    _refused(path, users, "trail_corrupt")


@pytest.mark.req("CA-r", "ISO-4.2.5")
@pytest.mark.parametrize("column", ["entry", "hash"])
def test_blob_columns_refused(column, saved, users):
    path, _, _ = saved
    rows = stored_rows(path)
    value = rows[1][2] if column == "entry" else rows[1][1]
    _edit(path, [(f"UPDATE trail SET {column} = ? WHERE seq = 2", (value.encode("utf-8"),))])
    if column == "hash":
        _edit(path, [("UPDATE meta SET value = ? WHERE key = 'head_hash'", (stored_meta(path)["head_hash"],))])
    _refused(path, users, "trail_corrupt")


@pytest.mark.req("CA-r")
@pytest.mark.parametrize("version", ["0", "", "1.0", " 1"])
def test_other_schema_versions_refused(version, saved, users):
    path, _, _ = saved
    with sqlite3.connect(path) as conn:
        conn.execute("UPDATE meta SET value = ? WHERE key = 'schema_version'", (version,))
    _refused(path, users, "schema_mismatch")


def _rebuild(path, table, columns):
    """Recreate `table` with `columns` (SQL list), keeping its rows and the store's triggers."""
    with sqlite3.connect(path) as conn:
        triggers = [sql for (sql,) in conn.execute("SELECT sql FROM sqlite_master WHERE type = 'trigger'")]
        names = [row[1] for row in conn.execute(f"PRAGMA table_info({table})")]
        conn.execute(f"CREATE TABLE {table}_new ({columns})")
        conn.execute(f"INSERT INTO {table}_new ({', '.join(names)}) SELECT {', '.join(names)} FROM {table}")
        conn.execute(f"DROP TABLE {table}")
        conn.execute(f"ALTER TABLE {table}_new RENAME TO {table}")
        for sql in triggers:
            try:
                conn.execute(sql)
            except sqlite3.OperationalError:
                pass  # the trigger is still there: only `meta` was rebuilt


@pytest.mark.req("CA-r")
@pytest.mark.parametrize("table,columns", [
    ("meta", "aaa TEXT, key TEXT PRIMARY KEY, value TEXT NOT NULL"),
    ("meta", "value TEXT NOT NULL, key TEXT PRIMARY KEY"),
    ("trail", "aaa TEXT, seq INTEGER PRIMARY KEY, hash TEXT NOT NULL, entry TEXT NOT NULL"),
    ("trail", "seq INTEGER PRIMARY KEY, entry TEXT NOT NULL, hash TEXT NOT NULL"),
])
def test_columns_must_be_exactly_the_schema_columns(table, columns, saved, users):
    path, _, _ = saved
    _rebuild(path, table, columns)
    _refused(path, users, "schema_mismatch")


@pytest.mark.req("CA-r")
def test_unopenable_path_and_non_database_refused_on_load_and_save(tmp_path, users, clock):
    folder = tmp_path / "a-folder.sqlite3"
    folder.mkdir()
    text = tmp_path / "text.sqlite3"
    text.write_text("this is not a database file, only text " * 20)
    for path in (folder, text):
        _refused(path, users, "schema_mismatch")
        with pytest.raises(StoreError) as error:
            CapaStore(path).save(StateMachine(users, clock))
        assert error.value.code == "schema_mismatch"
    assert text.read_text().startswith("this is not a database")


@pytest.mark.req("CA-r", "ISO-4.2.5")
@pytest.mark.parametrize("first,second", [("E-20", "E-21"), ("E-21", "E-20"), ("E-30", "E-3"), ("E-3", "E-30")])
def test_diverged_in_either_text_order(first, second, users, identities, tmp_path):
    path = tmp_path / "d.sqlite3"
    store = CapaStore(path)
    clock = lambda: datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)  # noqa: E731 - same timestamps: only the id differs
    a, b = StateMachine(users, clock), StateMachine(users, clock)
    a.receive_event(identities["qam"], first, event_details())
    b.receive_event(identities["qam"], second, event_details())
    assert store.save(a) == 1
    with pytest.raises(StoreError) as error:
        store.save(b)
    assert error.value.code == "diverged" and len(stored_rows(path)) == 1


# ---- cases added after the Codex critique (logs/critique/sc-capa-store.md) ----------------------

@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_trigger_rewritten_under_the_same_name_still_loads_and_saves(saved, users, identities):
    # The schema check compares object names, not trigger bodies; the replay still checks every row.
    path, machine, _ = saved
    with sqlite3.connect(path) as conn:
        conn.execute("DROP TRIGGER trail_no_update")
        conn.execute("CREATE TRIGGER trail_no_update BEFORE UPDATE ON trail BEGIN SELECT RAISE(FAIL, 'other text'); END")
    loaded = _accepted(path, users)
    assert loaded.trail.entries == machine.trail.entries and loaded.capas == machine.capas
    loaded.receive_event(identities["qam"], "E-70", event_details())
    assert CapaStore(path).save(loaded) == 1
    assert len(stored_rows(path)) == len(machine.trail.entries) + 1


@pytest.mark.req("CA-r", "ISO-4.2.5")
@pytest.mark.parametrize("trigger_sql", [
    # a trigger under an expected name, so the schema check passes and the failure comes mid-write
    "CREATE TRIGGER trail_no_delete BEFORE INSERT ON trail WHEN NEW.seq = {first} BEGIN SELECT RAISE(ABORT, 'injected'); END",
    "CREATE TRIGGER trail_no_delete BEFORE INSERT ON trail WHEN NEW.seq = {second} BEGIN SELECT RAISE(ABORT, 'injected'); END",
    "CREATE TRIGGER trail_no_delete BEFORE UPDATE ON meta WHEN NEW.key = 'head_hash' BEGIN SELECT RAISE(ABORT, 'injected'); END",
], ids=["first-insert", "second-insert", "head-update"])
def test_write_failure_mid_save_writes_nothing(trigger_sql, saved, users, identities):
    path, machine, _ = saved
    count = len(stored_rows(path))
    with sqlite3.connect(path) as conn:
        conn.execute("DROP TRIGGER trail_no_delete")
        conn.execute(trigger_sql.format(first=count + 1, second=count + 2))
    rows, meta = stored_rows(path), stored_meta(path)
    machine.receive_event(identities["qam"], "E-60", event_details())
    machine.receive_event(identities["qam"], "E-61", event_details())
    with pytest.raises(StoreError) as error:
        CapaStore(path).save(machine)
    assert error.value.code == "write_failed"
    assert stored_rows(path) == rows and stored_meta(path) == meta


@pytest.mark.req("CA-r", "ISO-4.2.5", "FDA-11")
def test_consistent_alternative_history_with_new_signatures_is_a_known_limit(users, identities, tmp_path):
    # Spec, Out of scope (1): signatures are simulated, so whoever rebuilds the whole history with
    # fresh signatures writes a store that loads. Only a seal outside the database detects it.
    from tests.product.conftest import make_signatures, open_capa

    def history(text):
        machine = StateMachine(users, ticking_clock())
        capa = open_capa(machine, identities)
        machine.save_section_content(capa.id, identities["owner"], {"statement": text, "severity": None, "occurrence": None, "risk_change_reason": None}, "draft")
        capa = machine.capas[capa.id]
        machine.fire(capa.id, "approve_problem_risk", identities["qam"],
                     make_signatures(machine, capa, "approve_problem_risk", "qam", identities))
        return machine

    path = tmp_path / "s.sqlite3"
    CapaStore(path).save(history("genuine"))
    path.unlink()
    CapaStore(path).save(history("forged"))
    loaded = _accepted(path, users)
    signed = [r for r in loaded.capas["CAPA-0001"].revisions if r.section.value == "problem_risk"][0]
    assert signed.content == '{"occurrence":null,"risk_change_reason":null,"severity":null,"statement":"forged"}' and signed.signatures


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_rechained_content_save_reason_is_a_known_limit(saved, users):
    # Spec, Out of scope (1): the reason of a content save is covered by no signature or rule.
    path, machine, _ = saved
    seq = _seq_of(machine, "section_content_saved", 3)
    _rewrite_from(path, seq, lambda d: d.__setitem__("reason", "rewritten"))
    assert _accepted(path, users).trail.entries[seq - 1].reason == "rewritten"



# ---- cases added after round 2 of the Codex critique (logs/critique/sc-capa-store-r2.md) ----------

@pytest.mark.req("CA-r", "ISO-4.2.5")
@pytest.mark.parametrize("reason", ["", "   ", "\t"])
def test_rechained_blank_content_save_reason_refused_by_the_replay(reason, saved, users):
    # The replay calls save_section_content with the stored reason, which refuses a blank one.
    path, machine, _ = saved
    _rewrite_from(path, _seq_of(machine, "section_content_saved", 3), lambda d: d.__setitem__("reason", reason))
    _refused(path, users, "replay_failed")


def _rewritten_details(entry):
    details = json.loads(dict(entry["params"])["details"])
    details["description"] = "rewritten description"
    entry["params"] = [["details", json.dumps(details, sort_keys=True, separators=(",", ":"), ensure_ascii=False)]]


@pytest.mark.req("CA-r", "ISO-4.2.5", "FDA-11")
def test_rechained_details_of_a_triaged_event_are_refused(saved, users):
    # The triage signature binds the event details (signed payload), so the replay refuses them.
    path, machine, _ = saved
    seq = _seq_of(machine, "event_received")
    assert machine.events[machine.trail.entries[seq - 1].record_id].state.value != "TRIAGE_REVIEW"
    _rewrite_from(path, seq, _rewritten_details)
    _refused(path, users, "replay_failed")


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_rechained_details_of_an_untriaged_event_are_a_known_limit(users, identities, tmp_path):
    # Out of scope: details of an event no signature covers yet can be rewritten with the chain.
    machine = StateMachine(users, ticking_clock())
    machine.receive_event(identities["qam"], "E-90", event_details())
    path = tmp_path / "untriaged.sqlite3"
    CapaStore(path).save(machine)
    _rewrite_from(path, 1, _rewritten_details)
    loaded = _accepted(path, users)
    assert json.loads(loaded.events["E-90"].details)["description"] == "rewritten description"


def test_the_history_reaches_every_guard(users, identities):
    from capa.guards import DEFAULT_GUARDS

    seen = set()

    def recording(name):
        def guard(record, params):
            seen.add(name)
            return DEFAULT_GUARDS[name](record, params)
        return guard

    build_history(StateMachine(users, ticking_clock(), {name: recording(name) for name in DEFAULT_GUARDS}), identities)
    assert seen == set(DEFAULT_GUARDS)


test_the_history_reaches_every_guard = pytest.mark.req("CA-r")(test_the_history_reaches_every_guard)


def _guard_names():
    from capa.guards import DEFAULT_GUARDS
    return sorted(DEFAULT_GUARDS)


@pytest.mark.req("CA-r", "ISO-4.2.5")
@pytest.mark.parametrize("name", _guard_names())
def test_every_guard_passed_to_load_is_used_by_the_replay(name, saved, users):
    path, _, _ = saved
    _refused(path, users, "replay_failed", {name: lambda record, params: "missing"})


def _deny(monkeypatch, action, arg):
    """Make every connection opened with sqlite3.connect refuse one SQL operation."""
    real = sqlite3.connect

    def connect(*args, **kwargs):
        conn = real(*args, **kwargs)
        conn.set_authorizer(lambda code, first, *rest: sqlite3.SQLITE_DENY if (code, first) == (action, arg) else sqlite3.SQLITE_OK)
        return conn

    monkeypatch.setattr(sqlite3, "connect", connect)


_NEW_STORE_FAILURES = {
    "create-trail": (sqlite3.SQLITE_CREATE_TABLE, "trail"),
    "create-trigger": (sqlite3.SQLITE_CREATE_TRIGGER, "trail_no_delete"),
    "insert-meta": (sqlite3.SQLITE_INSERT, "meta"),
    "begin": (sqlite3.SQLITE_TRANSACTION, "BEGIN"),
    "commit": (sqlite3.SQLITE_TRANSACTION, "COMMIT"),
}


@pytest.mark.req("CA-r", "ISO-4.2.5")
@pytest.mark.parametrize("point", sorted(_NEW_STORE_FAILURES))
def test_write_failure_while_creating_a_store_leaves_no_object(point, users, identities, tmp_path, monkeypatch):
    path = tmp_path / "new.sqlite3"
    machine = StateMachine(users, ticking_clock())
    machine.receive_event(identities["qam"], "E-1", event_details())
    with monkeypatch.context() as patch:
        _deny(patch, *_NEW_STORE_FAILURES[point])
        with pytest.raises(StoreError) as error:
            CapaStore(path).save(machine)
    assert error.value.code == "write_failed"
    if path.exists():
        with sqlite3.connect(path) as conn:
            assert conn.execute("SELECT count(*) FROM sqlite_master").fetchone() == (0,)
    assert CapaStore(path).save(machine) == 1  # nothing half-made blocks a later save


@pytest.mark.req("CA-r", "ISO-4.2.5")
@pytest.mark.parametrize("point", [(sqlite3.SQLITE_TRANSACTION, "BEGIN"), (sqlite3.SQLITE_TRANSACTION, "COMMIT"),
                                   (sqlite3.SQLITE_INSERT, "trail"), (sqlite3.SQLITE_UPDATE, "meta")],
                         ids=["begin", "commit", "insert-trail", "update-meta"])
def test_write_failure_on_an_existing_store_changes_nothing(point, saved, users, identities, monkeypatch):
    path, machine, _ = saved
    rows, meta = stored_rows(path), stored_meta(path)
    machine.receive_event(identities["qam"], "E-80", event_details())
    with monkeypatch.context() as patch:
        _deny(patch, *point)
        with pytest.raises(StoreError) as error:
            CapaStore(path).save(machine)
    assert error.value.code == "write_failed"
    assert stored_rows(path) == rows and stored_meta(path) == meta
