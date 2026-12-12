"""SQLite persistence for an append-only CAPA audit trail."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Callable, Mapping

from capa.audit_trail import AGENT_ACTIONS, AuditTrailEntry
from capa.guards import Guard
from capa.model import AgentActor, Meaning, RiskClass, Role, Section, User
from capa.signatures import Signature, SimulatedIdentity, canonical_json
from capa.state_machine import TRANSITIONS, StateMachine


SCHEMA_VERSION = "1"
_EMPTY_HEAD = "0" * 64
_EXPECTED_OBJECTS = {
    ("table", "meta"),
    ("table", "trail"),
    ("trigger", "trail_no_update"),
    ("trigger", "trail_no_delete"),
}
_ENTRY_FIELDS = set(AuditTrailEntry.__dataclass_fields__)
_TRANSITION_NAMES = {transition.name for transition in TRANSITIONS}


class StoreError(Exception):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


class CapaStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    @staticmethod
    def _objects(connection: sqlite3.Connection) -> set[tuple[str, str]]:
        return set(connection.execute(
            "SELECT type, name FROM sqlite_master WHERE name NOT GLOB 'sqlite_*'"
        ).fetchall())

    @staticmethod
    def _schema_check(connection: sqlite3.Connection, objects: set[tuple[str, str]]) -> None:
        if objects != _EXPECTED_OBJECTS:
            raise StoreError("schema_mismatch")
        trail_columns = [row[1] for row in connection.execute("PRAGMA table_info(trail)")]
        meta_columns = [row[1] for row in connection.execute("PRAGMA table_info(meta)")]
        if trail_columns != ["seq", "hash", "entry"] or meta_columns != ["key", "value"]:
            raise StoreError("schema_mismatch")
        meta_rows = connection.execute("SELECT key, value FROM meta").fetchall()
        meta = dict(meta_rows)
        if (
            len(meta_rows) != 3
            or set(meta) != {"schema_version", "head_seq", "head_hash"}
            or meta["schema_version"] != SCHEMA_VERSION
        ):
            raise StoreError("schema_mismatch")

    @staticmethod
    def _row_check(connection: sqlite3.Connection) -> list[tuple[object, object, object]]:
        rows = connection.execute("SELECT seq, hash, entry FROM trail ORDER BY seq").fetchall()
        meta = dict(connection.execute("SELECT key, value FROM meta").fetchall())
        for expected_seq, (seq, row_hash, text) in enumerate(rows, 1):
            if type(seq) is not int or seq != expected_seq or type(row_hash) is not str or type(text) is not str:
                raise StoreError("trail_corrupt")
            try:
                entry = json.loads(text)
            except (RecursionError, TypeError, ValueError):
                raise StoreError("trail_corrupt") from None
            if (
                type(entry) is not dict
                or set(entry) != _ENTRY_FIELDS
                or type(entry["seq"]) is not int
                or entry["seq"] != expected_seq
                or entry["hash"] != row_hash
            ):
                raise StoreError("trail_corrupt")
        if meta["head_seq"] != str(len(rows)):
            raise StoreError("trail_corrupt")
        if meta["head_hash"] != (rows[-1][1] if rows else _EMPTY_HEAD):
            raise StoreError("trail_corrupt")
        return rows

    @staticmethod
    def _create_schema(connection: sqlite3.Connection) -> None:
        connection.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        connection.execute("CREATE TABLE trail (seq INTEGER PRIMARY KEY, hash TEXT NOT NULL, entry TEXT NOT NULL)")
        connection.execute("CREATE TRIGGER trail_no_update BEFORE UPDATE ON trail BEGIN SELECT RAISE(ABORT, 'append-only'); END")
        connection.execute("CREATE TRIGGER trail_no_delete BEFORE DELETE ON trail BEGIN SELECT RAISE(ABORT, 'append-only'); END")
        connection.executemany(
            "INSERT INTO meta (key, value) VALUES (?, ?)",
            (("schema_version", SCHEMA_VERSION), ("head_seq", "0"), ("head_hash", _EMPTY_HEAD)),
        )

    @staticmethod
    def _signatures(values: object) -> tuple[Signature, ...]:
        return tuple(
            Signature(
                item["signer_id"],
                Role(item["role"]),
                Meaning(item["meaning"]),
                datetime.fromisoformat(item["timestamp"]),
                item["comment"],
                item["record_hash"],
            )
            for item in values  # type: ignore[union-attr]
        )

    @staticmethod
    def _params(values: object) -> dict[str, object]:
        return {key: value for key, value in values}  # type: ignore[misc]

    def load(
        self,
        users: Mapping[str, User],
        clock: Callable[[], datetime],
        guards: Mapping[str, Guard] | None = None,
    ) -> StateMachine:
        if not self.path.exists():
            return StateMachine(users, clock, guards)
        try:
            connection = sqlite3.connect(self.path)
        except sqlite3.Error as error:
            raise StoreError("schema_mismatch", str(error)) from None
        try:
            try:
                objects = self._objects(connection)
            except sqlite3.Error as error:
                raise StoreError("schema_mismatch", str(error)) from None
            if not objects:
                return StateMachine(users, clock, guards)
            try:
                self._schema_check(connection, objects)
                rows = self._row_check(connection)
            except StoreError:
                raise
            except sqlite3.Error as error:
                raise StoreError("schema_mismatch", str(error)) from None

            replay_now: datetime | None = None

            def replay_clock() -> datetime:
                if replay_now is None:
                    raise ValueError("replay clock used before a row")
                return replay_now

            machine = StateMachine(users, replay_clock, guards)
            position = 0
            while position < len(rows):
                try:
                    text = rows[position][2]
                    assert isinstance(text, str)
                    entry = json.loads(text)
                    replay_now = datetime.fromisoformat(entry["timestamp"])
                    before = len(machine.trail.entries)
                    action = entry["action"]
                    params = self._params(entry["params"])
                    if action == "event_received":
                        machine.receive_event(
                            SimulatedIdentity(users[entry["actor_id"]]),
                            entry["record_id"],
                            json.loads(params["details"]),
                        )
                    elif action == "section_content_saved":
                        machine.save_section_content(
                            entry["record_id"],
                            SimulatedIdentity(users[entry["actor_id"]]),
                            json.loads(params["content"]),
                            entry["reason"],
                        )
                    elif action in _TRANSITION_NAMES:
                        if "risk_class" in params:
                            params["risk_class"] = RiskClass(params["risk_class"])
                        for name in ("section", "target_section"):
                            if name in params:
                                params[name] = Section(params[name])
                        machine.fire(
                            entry["record_id"],
                            action,
                            SimulatedIdentity(users[entry["actor_id"]]),
                            self._signatures(entry["signatures"]),
                            **params,
                        )
                    elif action in AGENT_ACTIONS:
                        machine.trail.append_agent(
                            timestamp=replay_now,
                            agent=AgentActor(entry["actor_id"], entry["model_id"], entry["prompt_version"]),
                            prompt_sha256=entry["prompt_sha256"],
                            record_kind=entry["record_kind"],
                            record_id=entry["record_id"],
                            action=action,
                            state=entry["before_state"],
                            reason=entry["reason"],
                            params=tuple(tuple(pair) for pair in entry["params"]),
                        )
                    else:
                        raise ValueError("unreplayable action")
                    produced = machine.trail.entries[before:]
                    if not produced or position + len(produced) > len(rows):
                        raise ValueError("wrong number of replayed entries")
                    expected = [row[2] for row in rows[position:position + len(produced)]
                    ]
                    if [canonical_json(item) for item in produced] != expected:
                        raise ValueError("replayed entry differs")
                    position += len(produced)
                except Exception:
                    raise StoreError("replay_failed") from None
            machine.clock = clock
            return machine
        finally:
            connection.close()

    def save(self, machine: StateMachine) -> int:
        try:
            connection = sqlite3.connect(self.path)
            objects = self._objects(connection)
        except sqlite3.Error as error:
            raise StoreError("schema_mismatch", str(error)) from None

        transaction = False
        try:
            try:
                connection.execute("BEGIN IMMEDIATE")
            except sqlite3.Error as error:
                raise StoreError("write_failed", str(error)) from None
            transaction = True
            try:
                if not objects:
                    self._create_schema(connection)
                    objects = self._objects(connection)
                self._schema_check(connection, objects)
                rows = self._row_check(connection)
            except StoreError:
                raise
            except sqlite3.Error as error:
                code = "write_failed" if not objects else "schema_mismatch"
                raise StoreError(code, str(error)) from None

            stored_texts = [row[2] for row in rows]
            machine_texts = [canonical_json(entry) for entry in machine.trail.entries]
            if len(stored_texts) > len(machine_texts) or stored_texts != machine_texts[:len(stored_texts)]:
                raise StoreError("diverged")
            appended = machine.trail.entries[len(stored_texts):]
            for entry in appended:
                connection.execute(
                    "INSERT INTO trail (seq, hash, entry) VALUES (?, ?, ?)",
                    (entry.seq, entry.hash, canonical_json(entry)),
                )
            head_hash = machine.trail.entries[-1].hash if machine.trail.entries else _EMPTY_HEAD
            connection.execute("UPDATE meta SET value = ? WHERE key = 'head_seq'", (str(len(machine.trail.entries)),))
            connection.execute("UPDATE meta SET value = ? WHERE key = 'head_hash'", (head_hash,))
            connection.commit()
            transaction = False
            return len(appended)
        except StoreError:
            if transaction:
                connection.rollback()
            raise
        except sqlite3.Error as error:
            if transaction:
                connection.rollback()
            raise StoreError("write_failed", str(error)) from None
        finally:
            connection.close()
