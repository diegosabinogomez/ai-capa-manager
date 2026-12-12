"""Extra mutation-sweep coverage for store loading."""

from __future__ import annotations

import sqlite3

import pytest

from capa.state_machine import StateMachine
from capa.store import CapaStore, StoreError
from tests.product.test_store_roundtrip import (
    build_history,
    stored_meta,
    stored_rows,
    ticking_clock,
)


def _edit(path, statements):
    """Run SQL with the append-only triggers temporarily lifted, then restore them."""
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


def _save_history(path, users, identities):
    machine = StateMachine(users, ticking_clock())
    build_history(machine, identities)
    CapaStore(path).save(machine)


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_load_refuses_first_row_sequence_below_its_position(
    tmp_path, users, identities
):
    path = tmp_path / "capa.sqlite3"
    _save_history(path, users, identities)
    rows, meta = stored_rows(path), stored_meta(path)

    _edit(path, [("UPDATE trail SET seq = ? WHERE seq = ?", (0, 1))])

    assert stored_rows(path) == [(0, rows[0][1], rows[0][2]), *rows[1:]]
    assert stored_meta(path) == meta
    with pytest.raises(StoreError) as error:
        CapaStore(path).load(users, ticking_clock())
    assert error.value.code == "trail_corrupt"


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_load_refuses_last_row_sequence_above_its_position(tmp_path, users, identities):
    path = tmp_path / "capa.sqlite3"
    _save_history(path, users, identities)
    rows, meta = stored_rows(path), stored_meta(path)
    last = len(rows)

    _edit(path, [("UPDATE trail SET seq = ? WHERE seq = ?", (last + 1, last))])

    assert stored_rows(path) == [*rows[:-1], (last + 1, rows[-1][1], rows[-1][2])]
    assert stored_meta(path) == meta
    with pytest.raises(StoreError) as error:
        CapaStore(path).load(users, ticking_clock())
    assert error.value.code == "trail_corrupt"


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_load_maps_later_database_page_errors_to_schema_mismatch(
    tmp_path, users, identities
):
    path = tmp_path / "capa.sqlite3"
    _save_history(path, users, identities)
    size_before = path.stat().st_size
    with sqlite3.connect(path) as connection:
        page_size = connection.execute("PRAGMA page_size").fetchone()[0]
        page_count = connection.execute("PRAGMA page_count").fetchone()[0]
        meta_root = connection.execute(
            "SELECT rootpage FROM sqlite_master WHERE type = 'table' AND name = 'meta'"
        ).fetchone()[0]
    assert page_count > 2 and meta_root > 1

    with path.open("r+b") as database:
        database.seek((meta_root - 1) * page_size)
        database.write(b"\xff" * page_size)
    assert path.stat().st_size == size_before

    with sqlite3.connect(path) as connection:
        assert connection.execute("SELECT name FROM sqlite_master").fetchall()
        with pytest.raises(sqlite3.Error):
            connection.execute("SELECT key, value FROM meta").fetchall()
    with pytest.raises(StoreError) as error:
        CapaStore(path).load(users, ticking_clock())
    assert error.value.code == "schema_mismatch"
