"""Regression coverage for store review findings."""

from __future__ import annotations

import hashlib
import json
import sqlite3

import pytest

from capa.signatures import canonical_json
from capa.state_machine import StateMachine
from capa.store import CapaStore, StoreError
from tests.product.conftest import event_details
from tests.product.test_store_roundtrip import (
    build_history,
    stored_meta,
    stored_rows,
    ticking_clock,
)


@pytest.fixture
def saved(tmp_path, users, identities):
    path = tmp_path / "capa.sqlite3"
    machine = StateMachine(users, ticking_clock())
    build_history(machine, identities)
    CapaStore(path).save(machine)
    return path, machine


def _edit(path, statements):
    """Edit a store with its append-only triggers temporarily removed."""
    with sqlite3.connect(path) as connection:
        triggers = connection.execute(
            "SELECT name, sql FROM sqlite_master WHERE type = 'trigger' ORDER BY name"
        ).fetchall()
        for name, _ in triggers:
            connection.execute(f"DROP TRIGGER {name}")
        for statement, arguments in statements:
            connection.execute(statement, arguments)
        for _, sql in triggers:
            connection.execute(sql)


def _deep_entry(path):
    _edit(path, [("UPDATE trail SET entry = ? WHERE seq = 1", ("[" * 200000,))])


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_load_refuses_case_sensitive_sqlite_prefix_lookalike(saved, users):
    path, _ = saved
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE sqlitez (value TEXT)")

    with pytest.raises(StoreError) as error:
        CapaStore(path).load(users, ticking_clock())
    assert error.value.code == "schema_mismatch"


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_save_refuses_case_sensitive_sqlite_prefix_lookalike_without_writing(
    saved, users, identities
):
    path, machine = saved
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE sqlitez (value TEXT)")
    rows, meta = stored_rows(path), stored_meta(path)
    machine.receive_event(identities["qam"], "E-review", event_details())

    with pytest.raises(StoreError) as error:
        CapaStore(path).save(machine)
    assert error.value.code == "schema_mismatch"
    assert stored_rows(path) == rows and stored_meta(path) == meta


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_load_refuses_a_recursion_error_while_checking_row_json(saved, users):
    path, _ = saved
    _deep_entry(path)

    with pytest.raises(StoreError) as error:
        CapaStore(path).load(users, ticking_clock())
    assert error.value.code == "trail_corrupt"


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_save_refuses_a_recursion_error_while_checking_row_json_without_writing(
    saved, users, identities
):
    path, machine = saved
    _deep_entry(path)
    rows, meta = stored_rows(path), stored_meta(path)
    machine.receive_event(identities["qam"], "E-review", event_details())

    with pytest.raises(StoreError) as error:
        CapaStore(path).save(machine)
    assert error.value.code == "trail_corrupt"
    assert stored_rows(path) == rows and stored_meta(path) == meta


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_load_maps_deep_content_json_recursion_error_to_replay_failed(saved, users):
    path, _ = saved
    rows = stored_rows(path)
    seq, _, text = next(row for row in rows if json.loads(row[2])["action"] == "section_content_saved")
    entry = json.loads(text)
    params = dict(entry["params"])
    params["content"] = "[" * 200000
    entry["params"] = list(params.items())
    entry["hash"] = hashlib.sha256(
        canonical_json({key: value for key, value in entry.items() if key != "hash"}).encode()
    ).hexdigest()
    _edit(
        path,
        [("UPDATE trail SET hash = ?, entry = ? WHERE seq = ?", (entry["hash"], canonical_json(entry), seq))],
    )

    with pytest.raises(StoreError) as error:
        CapaStore(path).load(users, ticking_clock())
    assert error.value.code == "replay_failed"
