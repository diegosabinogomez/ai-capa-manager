"""Key tests: the CAPA file export package is complete and faithful (capa-export spec, Change step 1).

The expected package is rebuilt here from the machine's records field by field, without the
code under test, and compared with the export exactly.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone

import pytest

from capa.agent_config import AgentConfig
from capa.agent_runner import AgentInput, AgentRunError, AgentRunner
from capa.export import EXPORT_VERSION, CapaExport, ExportError, export_capa
from capa.fake_agent import FakeBackend
from capa.model import CapaState, EventState, RevisionStatus, RiskClass, Role, Section, User
from capa.signatures import SimulatedIdentity
from capa.state_machine import StateMachine
from capa.store import CapaStore
from tests.product.conftest import SECTION_CONTENT, event_details, investigation_content, make_signatures

EXPORTED_AT = datetime(2026, 12, 6, 8, 30, tzinfo=timezone.utc)

PLAIN = {
    "event_id": "QE-0001",
    "product": "Infusion pump X200",
    "lot": "L-4471",
    "description": "The occlusion alarm did not sound during an infusion — alarma silenciosa, señal débil.",
    "rationale": "Repeated alarm failure; CAPA needed.",
    "content": "Alarm silent at occlusion on two pumps.",
    "content_key": "statement_note",
    "comment": "Severity rationale missing.",
    "closure_comment": "Problem statement must name the lot.",
    "hypothesis": "Firmware build 4.2 masks the alarm",
    "agent_data": "Customer reports the alarm stayed silent.",
    "agent_out": "Repeated failure of a safety alarm.",
    "raw_output": "not json at all",
    "review_out": "Ready for closure.",
    "user_name": "Subject Expert (Renée Østergaard)",
    "user_id": "sme",
}


class Counter:
    """A UTC clock that moves one minute per call, so every entry has its own time."""

    def __init__(self) -> None:
        self.now = datetime(2026, 12, 5, 9, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        self.now += timedelta(minutes=1)
        return self.now


def make_users(user_name: str, user_id: str = "sme") -> dict[str, User]:
    return {
        "qam": User("qam", "QA Manager", frozenset({Role.QAM})),
        "hoq": User("hoq", "Head of Quality", frozenset({Role.HOQ})),
        "owner": User("owner", "CAPA Owner", frozenset()),
        user_id: User(user_id, user_name, frozenset()),
        "viewer": User("viewer", "Viewer", frozenset({Role.VIEWER})),
    }


def _prompt_config(name: str) -> AgentConfig:
    prompt = f"You are the {name} test agent.\n"
    return AgentConfig(
        name=name, model_id="claude-opus-5-5", prompt_version="1",
        prompt_sha256=hashlib.sha256(prompt.encode("utf-8")).hexdigest(), max_tokens=1024, prompt_text=prompt,
    )


def _validator(output):
    if set(output) != {"proposal", "rationale"}:
        raise ValueError("unexpected keys")


def _run_agent(machine, name, answer, record, data):
    runner = AgentRunner(
        {name: _prompt_config(name)}, FakeBackend({name: answer}), machine.trail, machine.clock,
        {name: _validator},
    )
    try:
        runner.run_agent(name, AgentInput(record, data))
    except AgentRunError:
        pass


def _fire(machine, identities, record_id, transition, actor_id="qam", **params):
    record = machine.events.get(record_id) or machine.capas[record_id]
    signatures = make_signatures(machine, record, transition, actor_id, identities, **params)
    return machine.fire(record_id, transition, identities[actor_id], signatures, **params)


def _save(machine, identities, capa_id, author_id, content, reason="documented"):
    return machine.save_section_content(capa_id, identities[author_id], content, reason)


def build_history(texts: dict[str, str] = PLAIN):
    """A full history: a closed CAPA with returned and superseded revisions, agent entries,
    a duplicate event linked to it, and records of another CAPA and events not linked to it."""
    users = make_users(texts["user_name"], texts["user_id"])
    identities = {uid: SimulatedIdentity(user) for uid, user in users.items()}
    machine = StateMachine(users, Counter())
    t = texts
    first = t["event_id"]

    machine.receive_event(identities["qam"], first, event_details(
        "complaint", received_on="2026-12-01", product=t["product"], lot=t["lot"], description=t["description"]))
    _run_agent(machine, "triage", json.dumps({"proposal": "capa", "rationale": t["agent_out"]}),
               machine.events[first], {"narrative": t["agent_data"]})
    _run_agent(machine, "triage", t["raw_output"], machine.events[first], {"narrative": t["agent_data"]})
    _fire(machine, identities, first, "triage_open_capa", risk_class=RiskClass.MEDIUM,
          rationale=t["rationale"], owner_id="owner")
    capa_id = machine.events[first].capa_id
    assert capa_id == "CAPA-0001"

    # An unrelated event received in between: never part of CAPA-0001's file.
    machine.receive_event(identities["qam"], "QE-0009", event_details("ncr", lot=None))
    _fire(machine, identities, "QE-0009", "triage_no_action", risk_class=RiskClass.LOW, rationale="Not a nonconformity.")

    _fire(machine, identities, capa_id, "assign_section_author", section=Section.INVESTIGATION, author_id=t["user_id"])

    # Problem and risk: revision 1 returned, revision 2 signed.
    _save(machine, identities, capa_id, "owner", {"statement": "first draft", t["content_key"]: t["content"]})
    _fire(machine, identities, capa_id, "return_section", comment=t["comment"])
    _save(machine, identities, capa_id, "owner", {"statement": "second draft", "severity": 3, "occurrence": 2, "risk_change_reason": None})
    _fire(machine, identities, capa_id, "approve_problem_risk")
    _save(machine, identities, capa_id, "owner", SECTION_CONTENT[Section.CONTAINMENT])
    _fire(machine, identities, capa_id, "approve_containment", containment_needed=True)

    investigation = investigation_content()
    investigation["hypotheses"][1]["text"] = t["hypothesis"]
    _save(machine, identities, capa_id, t["user_id"], investigation)
    _fire(machine, identities, capa_id, "approve_investigation", cause_basis="root_cause")
    _save(machine, identities, capa_id, "owner", {**SECTION_CONTENT[Section.ACTION_PLAN], "actions": [{
        "id": "A1", "type": "corrective", "description": "Update firmware", "owner": None, "due_on": None, "cause_ids": ["RC1"],
        "impact": None, "change_type": None, "change_request": None, "field_action": None, "check_ids": ["E1"]}]})
    _fire(machine, identities, capa_id, "approve_action_plan")
    _save(machine, identities, capa_id, "owner", SECTION_CONTENT[Section.IMPLEMENTATION])
    _fire(machine, identities, capa_id, "approve_implementation")
    _fire(machine, identities, capa_id, "start_effectiveness_review", "owner", trigger="window_elapsed")
    _save(machine, identities, capa_id, "owner", SECTION_CONTENT[Section.EFFECTIVENESS])
    _fire(machine, identities, capa_id, "approve_effectiveness_pass")
    assert machine.capas[capa_id].state == CapaState.CLOSURE_REVIEW

    _run_agent(machine, "review", json.dumps({"proposal": "ready", "rationale": t["review_out"]}),
               machine.capas[capa_id], {"capa_file": {"note": t["agent_data"]}})
    _run_agent(machine, "review", RuntimeError("backend down"), machine.capas[capa_id], {"capa_file": {}})
    _fire(machine, identities, capa_id, "submit_for_closure_approval")
    # Back from closure: problem and risk revision 3 supersedes the signed revision 2.
    _fire(machine, identities, capa_id, "return_from_closure", target_section=Section.PROBLEM_RISK,
          comment=t["closure_comment"])
    _save(machine, identities, capa_id, "owner", {"statement": "third draft names lot L-4471", "severity": 3, "occurrence": 2, "risk_change_reason": None})
    _fire(machine, identities, capa_id, "approve_problem_risk")
    _fire(machine, identities, capa_id, "submit_for_closure_approval")
    _fire(machine, identities, capa_id, "approve_closure")
    assert machine.capas[capa_id].state == CapaState.CLOSED

    # A later event triaged as a duplicate of CAPA-0001: part of its file.
    machine.receive_event(identities["qam"], "QE-0002", event_details("maude_report", lot=None))
    _fire(machine, identities, "QE-0002", "triage_duplicate", risk_class=RiskClass.MEDIUM,
          rationale="Same alarm failure.", duplicate_of=capa_id)

    # Another CAPA with its own entries: never part of CAPA-0001's file.
    machine.receive_event(identities["qam"], "QE-0003", event_details("audit_finding"))
    _fire(machine, identities, "QE-0003", "triage_open_capa", risk_class=RiskClass.LOW,
          rationale="Audit finding.", owner_id="owner")
    _save(machine, identities, "CAPA-0002", "owner", {"statement": "other CAPA"})
    _run_agent(machine, "triage", "not json", machine.events["QE-0003"], {"narrative": "other"})
    return machine, users, identities


# ---- the expected package, built from the records without the code under test --------------------

def _sig(signature):
    return {
        "signer_id": signature.signer_id, "role": signature.role.value, "meaning": signature.meaning.value,
        "timestamp": signature.timestamp.isoformat(), "comment": signature.comment,
        "record_hash": signature.record_hash,
    }


def _entry(entry):
    return {
        "seq": entry.seq, "timestamp": entry.timestamp, "actor_id": entry.actor_id,
        "actor_kind": entry.actor_kind, "record_kind": entry.record_kind, "record_id": entry.record_id,
        "action": entry.action, "before_state": entry.before_state, "after_state": entry.after_state,
        "reason": entry.reason, "params": [[key, value] for key, value in entry.params],
        "signatures": [_sig(s) for s in entry.signatures],
        "revisions_opened": [[section.value, number] for section, number in entry.revisions_opened],
        "model_id": entry.model_id, "prompt_version": entry.prompt_version,
        "prompt_sha256": entry.prompt_sha256, "prev_hash": entry.prev_hash, "hash": entry.hash,
    }


def expected_package(machine, capa_id, exported_at=EXPORTED_AT):
    capa = machine.capas[capa_id]
    linked = [event for event in machine.events.values() if event.capa_id == capa_id]
    linked_ids = {event.id for event in linked}
    sections = []
    for section in Section:
        revisions = sorted((r for r in capa.revisions if r.section == section), key=lambda r: r.number)
        current = revisions[-1].number
        sections.append({
            "section": section.value,
            "current_revision": current,
            "revisions": [{
                "number": r.number, "supersedes": r.supersedes, "status": r.status.value,
                "author_id": r.author_id, "current": r.number == current,
                "content": json.loads(r.content), "signatures": [_sig(s) for s in r.signatures],
            } for r in revisions],
        })
    trail = [
        _entry(entry) for entry in machine.trail.entries
        if (entry.record_kind == "capa" and entry.record_id == capa_id)
        or (entry.record_kind == "event" and entry.record_id in linked_ids)
    ]
    head = machine.trail.entries[-1]
    return {
        "export_version": "1",
        "exported_at": exported_at.isoformat(),
        "capa": {
            "id": capa.id, "state": capa.state.value, "risk_class": capa.risk_class.value,
            "qam_id": capa.qam_id, "owner_id": capa.owner_id, "event_ids": list(capa.event_ids),
            "section_authors": {section.value: user_id for section, user_id in capa.section_authors},
            "closure_rework": capa.closure_rework.value if capa.closure_rework is not None else None,
        },
        "people": [
            {"id": user.id, "name": user.name, "roles": sorted(role.value for role in user.roles)}
            for user in sorted(machine.users.values(), key=lambda user: user.id)
        ],
        "events": [{
            "id": event.id, "state": event.state.value,
            "risk_class": event.risk_class.value if event.risk_class is not None else None,
            "capa_id": event.capa_id, "details": json.loads(event.details),
        } for event in linked],
        "sections": sections,
        "trail": trail,
        "trail_head": {"seq": head.seq, "hash": head.hash},
    }


def export_at(machine, capa_id, when=EXPORTED_AT):
    machine.clock = lambda: when
    return export_capa(machine, capa_id)


@pytest.fixture(scope="module")
def history():
    return build_history()


# ---- completeness and fidelity --------------------------------------------------------------------

@pytest.mark.req("ISO-4.2.5", "CA-r", "FDA-insp")
def test_the_package_is_exactly_the_stored_records(history):
    machine, _, _ = history
    result = export_at(machine, "CAPA-0001")
    assert isinstance(result, CapaExport) and result.capa_id == "CAPA-0001"
    expected = expected_package(machine, "CAPA-0001")
    package = json.loads(result.json_text)
    # Part by part first, so a failure names the part; then the whole text, byte for byte.
    for key in ("export_version", "exported_at", "capa", "people", "events", "trail_head"):
        assert package[key] == expected[key], key
    for got, want in zip(package["sections"], expected["sections"], strict=True):
        assert got == want, want["section"]
    assert len(package["trail"]) == len(expected["trail"])
    for got, want in zip(package["trail"], expected["trail"], strict=True):
        assert got == want, want["seq"]
    assert set(package) == set(expected)
    assert result.json_text == json.dumps(expected, ensure_ascii=False, sort_keys=True, indent=2)
    assert "señal débil" in result.json_text and "\\u00" not in result.json_text
    assert EXPORT_VERSION == "1"


@pytest.mark.req("ISO-4.2.5", "CA-r")
def test_every_revision_is_there_and_only_the_latest_is_current(history):
    machine, _, _ = history
    package = json.loads(export_at(machine, "CAPA-0001").json_text)
    by_section = {item["section"]: item for item in package["sections"]}
    assert [item["section"] for item in package["sections"]] == [s.value for s in Section]
    problem = by_section["problem_risk"]
    assert problem["current_revision"] == 3
    assert [(r["number"], r["supersedes"], r["status"], r["current"]) for r in problem["revisions"]] == [
        (1, None, "returned", False), (2, 1, "signed", False), (3, 2, "signed", True)]
    # The superseded revisions keep their own content and signatures.
    assert problem["revisions"][0]["content"] == {"statement": "first draft", "statement_note": PLAIN["content"]}
    assert problem["revisions"][1]["content"] == {"statement": "second draft", "severity": 3, "occurrence": 2, "risk_change_reason": None}
    assert [s["meaning"] for s in problem["revisions"][0]["signatures"]] == ["rejected"]
    assert problem["revisions"][0]["signatures"][0]["comment"] == PLAIN["comment"]
    assert [s["meaning"] for s in problem["revisions"][1]["signatures"]] == ["authored", "approved"]
    for item in package["sections"]:
        currents = [r for r in item["revisions"] if r["current"]]
        assert len(currents) == 1 and currents[0]["number"] == item["current_revision"]
        assert currents[0]["number"] == max(r["number"] for r in item["revisions"])
    assert by_section["investigation"]["revisions"][0]["author_id"] == PLAIN["user_id"]
    assert by_section["investigation"]["revisions"][0]["content"]["hypotheses"][1]["text"] == PLAIN["hypothesis"]


@pytest.mark.req("CA-r", "FDA-11")
def test_every_signature_is_there(history):
    machine, _, _ = history
    package = json.loads(export_at(machine, "CAPA-0001").json_text)
    capa = machine.capas["CAPA-0001"]
    in_revisions = [s for item in package["sections"] for r in item["revisions"] for s in r["signatures"]]
    assert in_revisions == [_sig(s) for section in Section
                            for r in sorted((r for r in capa.revisions if r.section == section), key=lambda r: r.number)
                            for s in r.signatures]
    in_trail = [s for entry in package["trail"] for s in entry["signatures"]]
    linked = {"CAPA-0001", "QE-0001", "QE-0002"}
    stored = [_sig(s) for e in machine.trail.entries if e.record_id in linked for s in e.signatures]
    assert in_trail == stored
    meanings = {s["meaning"] for s in in_trail}
    assert meanings == {"authored", "approved", "rejected"}
    actions = {e["action"] for e in package["trail"] if e["signatures"]}
    assert {"triage_open_capa", "triage_duplicate", "return_section", "return_from_closure",
            "approve_closure"} <= actions


@pytest.mark.req("CA-r", "FDA-11", "ISO-4.2.5")
def test_the_trail_holds_every_entry_of_the_capa_and_its_events_and_nothing_else(history):
    machine, _, _ = history
    package = json.loads(export_at(machine, "CAPA-0001").json_text)
    seqs = [entry["seq"] for entry in package["trail"]]
    assert seqs == sorted(seqs)
    by_record = {(e["record_kind"], e["record_id"]) for e in package["trail"]}
    assert by_record == {("event", "QE-0001"), ("capa", "CAPA-0001"), ("event", "QE-0002")}
    agent = [(e["actor_id"], e["action"], e["reason"]) for e in package["trail"] if e["actor_kind"] == "agent"]
    assert agent == [
        ("triage", "agent_proposal", ""), ("triage", "agent_output_rejected", "invalid_output"),
        ("review", "agent_proposal", ""), ("review", "agent_run_failed", "backend_error"),
    ]
    # The agent's input and output are kept exactly, with their digests.
    proposal = dict(package["trail"][1]["params"])
    stored = dict(next(e for e in machine.trail.entries if e.seq == package["trail"][1]["seq"]).params)
    assert proposal == stored and PLAIN["agent_data"] in proposal["input"] and PLAIN["agent_out"] in proposal["output"]
    rejected = dict(package["trail"][2]["params"])
    assert rejected["raw_output"] == PLAIN["raw_output"]
    # Not linked: the other CAPA, its event and the closed event.
    assert not {"CAPA-0002", "QE-0003", "QE-0009"} & {e["record_id"] for e in package["trail"]}
    assert [e["id"] for e in package["events"]] == ["QE-0001", "QE-0002"]
    assert [e["state"] for e in package["events"]] == [EventState.CAPA_OPENED.value, EventState.LINKED_TO_CAPA.value]
    assert package["events"][0]["details"]["lot"] == PLAIN["lot"] and package["events"][1]["details"]["lot"] is None
    assert package["trail_head"] == {"seq": machine.trail.entries[-1].seq, "hash": machine.trail.entries[-1].hash}
    assert package["trail_head"]["seq"] > seqs[-1]


@pytest.mark.req("ISO-4.2.5", "CA-r")
def test_records_are_told_apart_by_kind_and_id():
    # An event whose id is another CAPA's id: its entries go with the event, never with that CAPA.
    users = make_users("Subject Expert")
    identities = {uid: SimulatedIdentity(user) for uid, user in users.items()}
    machine = StateMachine(users, Counter())
    machine.receive_event(identities["qam"], "CAPA-0002", event_details("complaint"))
    _fire(machine, identities, "CAPA-0002", "triage_open_capa", risk_class=RiskClass.LOW, rationale="r", owner_id="owner")
    machine.receive_event(identities["qam"], "QE-0005", event_details("ncr"))
    _fire(machine, identities, "QE-0005", "triage_open_capa", risk_class=RiskClass.HIGH, rationale="r2", owner_id="owner")
    assert set(machine.capas) == {"CAPA-0001", "CAPA-0002"}
    first = json.loads(export_at(machine, "CAPA-0001").json_text)
    assert first == expected_package(machine, "CAPA-0001")
    assert {(e["record_kind"], e["record_id"]) for e in first["trail"]} == {("event", "CAPA-0002"), ("capa", "CAPA-0001")}
    second = json.loads(export_at(machine, "CAPA-0002").json_text)
    assert second == expected_package(machine, "CAPA-0002")
    assert {(e["record_kind"], e["record_id"]) for e in second["trail"]} == {("event", "QE-0005"), ("capa", "CAPA-0002")}
    assert (first["capa"]["risk_class"], second["capa"]["risk_class"]) == ("low", "high")


@pytest.mark.req("ISO-4.2.5", "CA-r")
def test_a_just_opened_capa_exports_its_first_revisions():
    users = make_users("Subject Expert")
    identities = {uid: SimulatedIdentity(user) for uid, user in users.items()}
    machine = StateMachine(users, Counter())
    machine.receive_event(identities["qam"], "QE-0001", event_details("trend_signal"))
    _fire(machine, identities, "QE-0001", "triage_open_capa", risk_class=RiskClass.LOW, rationale="r", owner_id="owner")
    package = json.loads(export_at(machine, "CAPA-0001").json_text)
    assert package == expected_package(machine, "CAPA-0001")
    assert all(item["current_revision"] == 1 and len(item["revisions"]) == 1 for item in package["sections"])
    assert all(item["revisions"][0] == {"number": 1, "supersedes": None, "status": RevisionStatus.OPEN.value,
                                        "author_id": None, "current": True, "content": {}, "signatures": []}
               for item in package["sections"])
    assert package["capa"]["closure_rework"] is None and package["capa"]["section_authors"] == {}


# ---- read-only, round trip, refusals ---------------------------------------------------------------

@pytest.mark.req("ISO-4.2.5", "CA-r")
def test_exporting_changes_nothing():
    machine, _, _ = build_history()
    entries, events, capas = machine.trail.entries, dict(machine.events), dict(machine.capas)
    first = export_at(machine, "CAPA-0001")
    second = export_at(machine, "CAPA-0001")
    assert machine.trail.entries == entries and machine.events == events and machine.capas == capas
    assert (first.json_text, first.html) == (second.json_text, second.html)


@pytest.mark.req("ISO-4.2.5", "DATA-13")
def test_exporting_writes_no_file(tmp_path, monkeypatch):
    # The export returns two texts and touches no file or database: writing is the caller's job.
    import builtins
    import io
    import os
    import pathlib
    import sqlite3

    machine, _, _ = build_history()
    machine.clock = lambda: EXPORTED_AT
    monkeypatch.chdir(tmp_path)
    opened = []

    def refuse(*args, **kwargs):
        opened.append(args[:1])
        raise AssertionError("export_capa opened or wrote a file")

    with monkeypatch.context() as patch:
        for owner, name in ((builtins, "open"), (io, "open"), (os, "open"), (sqlite3, "connect"),
                            (pathlib.Path, "open"), (pathlib.Path, "write_text"), (pathlib.Path, "write_bytes"),
                            (pathlib.Path, "touch"), (pathlib.Path, "mkdir")):
            patch.setattr(owner, name, refuse)
        result = export_capa(machine, "CAPA-0001")
    assert opened == [] and list(tmp_path.iterdir()) == []
    assert result.json_text and result.html


@pytest.mark.req("ISO-4.2.5")
def test_a_reloaded_store_exports_the_same_file(tmp_path):
    machine, users, _ = build_history()
    path = tmp_path / "store.sqlite3"
    CapaStore(path).save(machine)
    loaded = CapaStore(path).load(users, lambda: EXPORTED_AT)
    before, after = export_at(machine, "CAPA-0001"), export_at(loaded, "CAPA-0001")
    assert (after.json_text, after.html) == (before.json_text, before.html)


@pytest.mark.req("ISO-4.2.5")
def test_the_export_time_is_the_machine_clock_read_once():
    machine, _, _ = build_history()
    calls = []

    def clock():
        calls.append(1)
        return datetime(2026, 12, 31, 23, 59, 59, tzinfo=timezone.utc)

    machine.clock = clock
    package = json.loads(export_capa(machine, "CAPA-0001").json_text)
    assert package["exported_at"] == "2026-12-31T23:59:59+00:00" and len(calls) == 1


@pytest.mark.req("ISO-4.2.5")
@pytest.mark.parametrize("capa_id", ["CAPA-0003", "QE-0001", "capa-0001", "CAPA-0001 ", "", None, 1, ["CAPA-0001"]])
def test_an_unknown_capa_is_refused(capa_id):
    machine, _, _ = build_history()
    entries = machine.trail.entries
    with pytest.raises(ExportError) as caught:
        export_at(machine, capa_id)
    assert caught.value.code == "unknown_record" and str(caught.value) == "unknown_record"
    assert isinstance(caught.value, ValueError)
    assert machine.trail.entries == entries
