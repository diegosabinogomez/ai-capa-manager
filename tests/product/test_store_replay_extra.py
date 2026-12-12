"""Regression coverage for replay exceptions in CAPA stores."""

from __future__ import annotations

import json
import sqlite3

import pytest

from capa.state_machine import StateMachine
from capa.store import CapaStore, StoreError
from tests.product.test_store_roundtrip import build_history, ticking_clock


class ReplayGuardError(Exception):
    """Raised only to verify that replay maps arbitrary guard exceptions."""


@pytest.fixture
def saved(tmp_path, users, identities):
    path = tmp_path / "capa.sqlite3"
    machine = StateMachine(users, ticking_clock())
    build_history(machine, identities)
    CapaStore(path).save(machine)
    return path


def _edit(path, statements):
    """Edit a store with append-only triggers lifted, then restore them."""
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


@pytest.mark.req("CA-r", "ISO-4.2.5")
@pytest.mark.parametrize(
    "timestamp",
    ["0001-01-01T00:00:00+01:00", "9999-12-31T23:30:00-05:00"],
)
def test_load_maps_timestamp_utc_overflow_to_replay_failed(saved, users, timestamp):
    with sqlite3.connect(saved) as connection:
        entry = json.loads(
            connection.execute("SELECT entry FROM trail WHERE seq = 1").fetchone()[0]
        )
    entry["timestamp"] = timestamp
    _edit(saved, [("UPDATE trail SET entry = ? WHERE seq = 1", (json.dumps(entry),))])

    with pytest.raises(StoreError) as error:
        CapaStore(saved).load(users, ticking_clock())
    assert error.value.code == "replay_failed"


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_load_maps_custom_guard_exception_to_replay_failed(saved, users):
    def exploding_guard(record, params):
        raise ReplayGuardError

    with pytest.raises(StoreError) as error:
        CapaStore(saved).load(
            users,
            ticking_clock(),
            {"nc_disposition_linked": exploding_guard},
        )
    assert error.value.code == "replay_failed"
