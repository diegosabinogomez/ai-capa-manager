"""Key tests: section content, its lock after signature and its binding to signatures (capa-store spec)."""

from __future__ import annotations

import enum
from dataclasses import replace

import json

import pytest

from capa.model import AgentActor, CapaState, RevisionStatus, Section
from capa.signatures import SimulatedIdentity, canonical_json, signed_payload_hash
from capa.state_machine import (
    CONTENT_MAX_BYTES, CONTENT_MAX_DEPTH, TransitionRejected, canonical_content,
)
from tests.product.conftest import SECTION_CONTENT, advance, event_details, make_signatures, open_capa


def _rejected(code, call, *args, **kwargs):
    with pytest.raises(TransitionRejected) as error:
        call(*args, **kwargs)
    assert error.value.code == code


def _current(capa, section):
    return max((r for r in capa.revisions if r.section == section), key=lambda r: r.number)


def _nested(levels, inner=1):
    """A top-level dict holding `levels` containers in total (the top dict counts as 1)."""
    value = inner
    for level in range(levels - 1):
        value = [value] if level % 2 == 0 else {"k": value}
    return {"top": value}


def _sized(size):
    """A content whose canonical UTF-8 text is exactly `size` bytes; 'é' is 2 bytes."""
    base = len('{"t":""}')
    body = size - base
    return {"t": "é" * (body // 2) + "a" * (body % 2)}


_PATH = (
    (CapaState.PROBLEM_RISK, "approve_problem_risk", {}),
    (CapaState.CONTAINMENT, "approve_containment", {"containment_needed": True}),
    (CapaState.INVESTIGATION, "approve_investigation", {"cause_basis": "root_cause"}),
    (CapaState.ACTION_PLANNING, "approve_action_plan", {}),
    (CapaState.IMPLEMENTATION, "approve_implementation", {}),
    (CapaState.EFFECTIVENESS_PENDING, "start_effectiveness_review", {"trigger": "window_elapsed"}),
    (CapaState.EFFECTIVENESS_REVIEW, "approve_effectiveness_pass", {}),
    (CapaState.CLOSURE_REVIEW, "submit_for_closure_approval", {}),
)


# An investigation in the CAPA file form that passes every INVESTIGATION approval guard for the
# basis "root_cause" (investigation-guards spec); saved before each investigation approval.
def _investigation(cause_text):
    return {
        "method": "5_whys",
        "hypotheses": [{"id": "H1", "text": cause_text, "verification": "bench test", "outcome": "confirmed", "evidence": ["bench test B-1"]}],
        "root_causes": [{"id": "RC1", "text": cause_text, "evidence": ["bench test B-1"]}],
        "potential_causes": [],
        "scope_extension": [{"item": "sister product P-2", "affected": False, "evidence": ["review R-3"]}],
        "root_cause_not_found": None,
    }


def _walk(machine, identities, capa, target):
    """Advance a CAPA from its current state along the normal path to `target`."""
    steps = {state: (transition, params) for state, transition, params in _PATH}
    capa = machine.capas[capa.id]
    while capa.state != target:
        transition, params = steps[capa.state]
        section = next((item for item in Section if item.state == capa.state), None)
        if transition.startswith("approve_") and _current(capa, section).content == "{}":
            capa = machine.save_section_content(capa.id, identities["owner"], SECTION_CONTENT[section], "draft")
        signatures = make_signatures(machine, capa, transition, "qam", identities, **params)
        capa = machine.fire(capa.id, transition, identities["qam"], signatures, **params)
    return capa


class _Str(str):
    pass


class _Int(enum.IntEnum):
    ONE = 1


# ---- constants and canonical form -------------------------------------------------------------

@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_limits_are_the_spec_values():
    assert CONTENT_MAX_BYTES == 65536 and CONTENT_MAX_DEPTH == 8


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_canonical_text_is_sorted_compact_and_unescaped():
    assert canonical_content({"b": [1, True, None, "ü"], "a": {"z": "x", "y": -2}}) == (
        '{"a":{"y":-2,"z":"x"},"b":[1,true,null,"ü"]}'
    )
    assert canonical_content({}) == "{}"


@pytest.mark.req("CA-r", "ISO-4.2.5")
@pytest.mark.parametrize("size,ok", [(CONTENT_MAX_BYTES, True), (CONTENT_MAX_BYTES + 1, False)])
def test_size_limit_in_utf8_bytes(size, ok):
    content = _sized(size)
    if ok:
        assert len(canonical_content(content).encode("utf-8")) == size
    else:
        _rejected("invalid_params", canonical_content, content)


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_size_counts_bytes_not_characters():
    # 40000 two-byte characters: 40000 characters but more than 65536 bytes.
    _rejected("invalid_params", canonical_content, {"t": "é" * 40000})


@pytest.mark.req("CA-r", "ISO-4.2.5")
@pytest.mark.parametrize("levels,ok", [(CONTENT_MAX_DEPTH, True), (CONTENT_MAX_DEPTH + 1, False)])
@pytest.mark.parametrize("inner", [1, [], {}])
def test_depth_limit(levels, ok, inner):
    content = _nested(levels - (0 if inner == 1 else 1), inner)
    if ok:
        canonical_content(content)
    else:
        _rejected("invalid_params", canonical_content, content)


@pytest.mark.req("CA-r", "ISO-4.2.5")
@pytest.mark.parametrize("value", ["", "text", 0, -7, 10**30, True, False, None, [], {}, [1, "a", None], {"x": [True]}])
def test_every_allowed_value_kind_accepted(value):
    assert canonical_content({"k": value}).startswith('{"k":')


@pytest.mark.req("CA-r", "ISO-4.2.5")
@pytest.mark.parametrize("value", [1.5, float("nan"), (1,), {1}, b"x", _Str("x"), _Int.ONE, object()])
def test_near_miss_values_refused_first_and_later(value):
    _rejected("invalid_params", canonical_content, {"k": value})
    _rejected("invalid_params", canonical_content, {"a": 1, "k": [1, "ok", value]})
    _rejected("invalid_params", canonical_content, {"a": "ok", "z": {"b": 2, "c": value}})


@pytest.mark.req("CA-r", "ISO-4.2.5")
@pytest.mark.parametrize("key", [1, True, None, ("t",), _Str("k")])
def test_non_string_keys_refused_first_and_later(key):
    _rejected("invalid_params", canonical_content, {key: 1})
    _rejected("invalid_params", canonical_content, {"a": 1, "b": {"c": 2, key: 3}})


@pytest.mark.req("CA-r", "ISO-4.2.5")
@pytest.mark.parametrize("content", [[], "text", None, 1, (("k", 1),)])
def test_top_level_must_be_a_dict(content):
    _rejected("invalid_params", canonical_content, content)


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_dict_subclass_refused():
    from collections import OrderedDict

    _rejected("invalid_params", canonical_content, OrderedDict(k=1))
    _rejected("invalid_params", canonical_content, {"a": 1, "k": OrderedDict(x=1)})


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_int_too_long_to_serialize_refused():
    canonical_content({"k": 10**4000})
    _rejected("invalid_params", canonical_content, {"k": 10**5000})
    _rejected("invalid_params", canonical_content, {"a": 1, "k": [0, -(10**5000)]})


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_text_that_is_not_utf8_encodable_refused():
    _rejected("invalid_params", canonical_content, {"k": "a\ud800"})
    _rejected("invalid_params", canonical_content, {"a": 1, "k\udfff": "x"})


# ---- who may save, when, and the check order ---------------------------------------------------

@pytest.mark.req("CA-r", "FDA-11")
def test_section_author_saves_into_the_open_current_revision(machine, identities):
    capa = open_capa(machine, identities)
    before_entries = len(machine.trail.entries)
    updated = machine.save_section_content(capa.id, identities["owner"], {"b": "é", "a": [1]}, "first draft: leak found at audit")
    assert updated is machine.capas[capa.id]
    assert updated.state == capa.state == CapaState.PROBLEM_RISK
    current = _current(updated, Section.PROBLEM_RISK)
    assert current.content == '{"a":[1],"b":"é"}' and current.status == RevisionStatus.OPEN
    assert current.number == 1 and current.signatures == () and current.author_id is None
    others = [r for r in updated.revisions if r.section != Section.PROBLEM_RISK]
    assert others == [r for r in capa.revisions if r.section != Section.PROBLEM_RISK]
    assert all(r.content == "{}" for r in others)
    assert len(machine.trail.entries) == before_entries + 1
    entry = machine.trail.entries[-1]
    assert (entry.actor_id, entry.actor_kind, entry.record_kind, entry.record_id) == ("owner", "human", "capa", capa.id)
    assert (entry.action, entry.before_state, entry.after_state, entry.reason) == (
        "section_content_saved", "PROBLEM_RISK", "PROBLEM_RISK", "first draft: leak found at audit")
    assert entry.params == (("content", '{"a":[1],"b":"é"}'), ("revision", "1"), ("section", "problem_risk"))
    assert entry.signatures == () and entry.revisions_opened == ()
    assert entry.timestamp == machine.clock().isoformat()
    assert machine.trail.verify().ok


@pytest.mark.req("CA-r", "FDA-11")
def test_save_replaces_earlier_content_of_the_same_open_revision(machine, identities):
    capa = open_capa(machine, identities)
    machine.save_section_content(capa.id, identities["owner"], {"v": 1}, "draft")
    updated = machine.save_section_content(capa.id, identities["owner"], {"v": 2}, "draft")
    assert _current(updated, Section.PROBLEM_RISK).content == '{"v":2}'
    assert [e.params[0][1] for e in machine.trail.entries if e.action == "section_content_saved"] == ['{"v":1}', '{"v":2}']


@pytest.mark.req("CA-r", "FDA-11")
@pytest.mark.parametrize("target,section", [
    (CapaState.CONTAINMENT, Section.CONTAINMENT), (CapaState.INVESTIGATION, Section.INVESTIGATION),
    (CapaState.ACTION_PLANNING, Section.ACTION_PLAN), (CapaState.IMPLEMENTATION, Section.IMPLEMENTATION),
    (CapaState.EFFECTIVENESS_REVIEW, Section.EFFECTIVENESS),
])
def test_every_section_state_writes_its_own_section(target, section, machine, identities):
    capa = advance(machine, identities, open_capa(machine, identities), target)
    updated = machine.save_section_content(capa.id, identities["owner"], {"s": section.value}, "draft")
    current = _current(updated, section)
    assert current.content == '{"s":"%s"}' % section.value
    assert machine.trail.entries[-1].params == (
        ("content", current.content), ("revision", str(current.number)), ("section", section.value))
    # Only the state's own section changes; the sections saved before their approval on the way
    # here keep their content, and every later section is still empty.
    assert [r for r in updated.revisions if r.section != section] == [r for r in capa.revisions if r.section != section]
    order = list(Section)
    assert all(r.content == "{}" for r in updated.revisions if order.index(r.section) > order.index(section))


@pytest.mark.req("CA-r", "FDA-11")
@pytest.mark.parametrize("target", [
    CapaState.EFFECTIVENESS_PENDING, CapaState.CLOSURE_REVIEW, CapaState.CLOSURE_APPROVAL,
])
def test_no_section_state_refused(target, machine, identities):
    capa = advance(machine, identities, open_capa(machine, identities), target)
    count = len(machine.trail.entries)
    _rejected("forbidden_transition", machine.save_section_content, capa.id, identities["owner"], {}, "draft")
    _rejected("forbidden_transition", machine.save_section_content, capa.id, identities["qam"], {}, "draft")
    assert len(machine.trail.entries) == count and machine.capas[capa.id] == capa


@pytest.mark.req("CA-r", "FDA-11")
@pytest.mark.parametrize("closing", ["approve_closure", "cancel"])
def test_closed_and_cancelled_refused(closing, machine, identities):
    capa = open_capa(machine, identities)
    if closing == "approve_closure":
        capa = advance(machine, identities, capa, CapaState.CLOSURE_APPROVAL)
        machine.fire(capa.id, "approve_closure", identities["qam"], make_signatures(machine, capa, "approve_closure", "qam", identities))
    else:
        params = {"reason": "opened_in_error"}
        machine.fire(capa.id, "cancel", identities["qam"], make_signatures(machine, capa, "cancel", "qam", identities, **params), **params)
    _rejected("forbidden_transition", machine.save_section_content, capa.id, identities["owner"], {}, "draft")


@pytest.mark.req("CA-r", "FDA-11")
def test_only_the_current_section_author_may_save(machine, identities):
    capa = open_capa(machine, identities)
    for other in ("qam", "hoq", "sme", "admin", "viewer"):
        _rejected("wrong_role", machine.save_section_content, capa.id, identities[other], {}, "draft")
    params = {"section": Section.PROBLEM_RISK, "author_id": "sme"}
    machine.fire(capa.id, "assign_section_author", identities["qam"], (), **params)
    _rejected("wrong_role", machine.save_section_content, capa.id, identities["owner"], {}, "draft")
    updated = machine.save_section_content(capa.id, identities["sme"], {"by": "sme"}, "draft")
    assert _current(updated, Section.PROBLEM_RISK).content == '{"by":"sme"}'
    # An author assigned to another section does not author this one.
    params = {"section": Section.INVESTIGATION, "author_id": "hoq"}
    machine.fire(capa.id, "assign_section_author", identities["qam"], (), **params)
    _rejected("wrong_role", machine.save_section_content, capa.id, identities["hoq"], {}, "draft")


@pytest.mark.req("CA-c", "FDA-11")
def test_qam_saves_when_assigned_as_author(machine, identities):
    capa = open_capa(machine, identities, owner_id="qam")
    updated = machine.save_section_content(capa.id, identities["qam"], {"k": 1}, "draft")
    assert _current(updated, Section.PROBLEM_RISK).content == '{"k":1}'


@pytest.mark.req("CA-c", "FDA-11")
def test_agents_and_unknown_actors_refused(machine, identities, users):
    capa = open_capa(machine, identities)
    count = len(machine.trail.entries)
    _rejected("agent_not_allowed", machine.save_section_content, capa.id, AgentActor("rca", "claude-x", "1"), {}, "draft")
    forged = SimulatedIdentity(replace(users["owner"], name="Someone else"))
    _rejected("unknown_actor", machine.save_section_content, capa.id, forged, {}, "draft")
    stranger = SimulatedIdentity(replace(users["owner"], id="stranger"))
    _rejected("unknown_actor", machine.save_section_content, capa.id, stranger, {}, "draft")
    assert len(machine.trail.entries) == count


@pytest.mark.req("CA-r")
def test_unknown_records_refused(machine, identities):
    capa = open_capa(machine, identities)
    event_id = capa.event_ids[0]
    for record_id in (event_id, "CAPA-9999", "", None, 1):
        _rejected("unknown_record", machine.save_section_content, record_id, identities["owner"], {}, "draft")


@pytest.mark.req("CA-r", "ISO-4.2.5")
@pytest.mark.parametrize("status", [RevisionStatus.SIGNED, RevisionStatus.RETURNED])
def test_locked_current_revision_refused(status, machine, identities):
    capa = open_capa(machine, identities)
    current = _current(capa, Section.PROBLEM_RISK)
    locked = replace(current, status=status, content='{"signed":true}')
    machine.capas[capa.id] = replace(capa, revisions=tuple(locked if r == current else r for r in capa.revisions))
    count = len(machine.trail.entries)
    _rejected("revision_locked", machine.save_section_content, capa.id, identities["owner"], {"new": 1}, "draft")
    assert _current(machine.capas[capa.id], Section.PROBLEM_RISK).content == '{"signed":true}'
    assert len(machine.trail.entries) == count


@pytest.mark.req("CA-r", "FDA-11")
def test_check_order(machine, identities):
    capa = open_capa(machine, identities)
    agent = AgentActor("rca", "claude-x", "1")
    # unknown record before actor; actor before state; state before role; role before lock; lock before content; content and reason last (same code).
    _rejected("unknown_record", machine.save_section_content, "CAPA-9999", agent, 1.5, "")
    _rejected("agent_not_allowed", machine.save_section_content, capa.id, agent, 1.5, "")
    current = _current(capa, Section.PROBLEM_RISK)
    locked = replace(current, status=RevisionStatus.SIGNED)
    machine.capas[capa.id] = replace(capa, revisions=tuple(locked if r == current else r for r in capa.revisions))
    _rejected("wrong_role", machine.save_section_content, capa.id, identities["qam"], 1.5, "")
    _rejected("revision_locked", machine.save_section_content, capa.id, identities["owner"], 1.5, "")
    machine.capas[capa.id] = capa
    _rejected("invalid_params", machine.save_section_content, capa.id, identities["owner"], 1.5, "")
    pending = advance(machine, identities, open_capa(machine, identities), CapaState.EFFECTIVENESS_PENDING)
    _rejected("forbidden_transition", machine.save_section_content, pending.id, identities["qam"], 1.5, "")


@pytest.mark.req("CA-r")
def test_refused_content_changes_nothing(machine, identities):
    capa = open_capa(machine, identities)
    machine.save_section_content(capa.id, identities["owner"], {"v": 1}, "draft")
    before = (machine.capas[capa.id], machine.trail.entries)
    for content in ({"v": 1.0}, _sized(CONTENT_MAX_BYTES + 1), _nested(CONTENT_MAX_DEPTH + 1)):
        _rejected("invalid_params", machine.save_section_content, capa.id, identities["owner"], content, "draft")
    assert (machine.capas[capa.id], machine.trail.entries) == before


class _Text(str):
    pass


@pytest.mark.req("CA-r", "ISO-4.2.5")
@pytest.mark.parametrize("reason", ["", " ", "\n\t ", None, 1, b"why", _Text("why")])
def test_reason_required_and_plain_text(reason, machine, identities):
    # SOP section 14.1: every change records why; a blank or non-str reason changes nothing.
    capa = open_capa(machine, identities)
    machine.save_section_content(capa.id, identities["owner"], {"v": 1}, "draft")
    before = (machine.capas[capa.id], machine.trail.entries)
    _rejected("invalid_params", machine.save_section_content, capa.id, identities["owner"], {"v": 2}, reason)
    assert (machine.capas[capa.id], machine.trail.entries) == before


@pytest.mark.req("CA-r", "ISO-4.2.5")
@pytest.mark.parametrize("reason", ["x", " typo fixed ", "añadida la causa"])
def test_reason_recorded_verbatim(reason, machine, identities):
    capa = open_capa(machine, identities)
    machine.save_section_content(capa.id, identities["owner"], {"v": 1}, reason)
    assert machine.trail.entries[-1].reason == reason


@pytest.mark.req("CA-r")
def test_reason_is_required_positionally(machine, identities):
    capa = open_capa(machine, identities)
    with pytest.raises(TypeError):
        machine.save_section_content(capa.id, identities["owner"], {"v": 1})


# ---- revisions: a new revision starts empty, the signed one keeps its content -----------------

@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_return_keeps_returned_content_and_opens_an_empty_revision(machine, identities):
    capa = open_capa(machine, identities)
    machine.save_section_content(capa.id, identities["owner"], {"draft": 1}, "draft")
    params = {"comment": "needs evidence"}
    capa = machine.capas[capa.id]
    machine.fire(capa.id, "return_section", identities["qam"], make_signatures(machine, capa, "return_section", "qam", identities, **params), **params)
    capa = machine.capas[capa.id]
    revisions = sorted((r for r in capa.revisions if r.section == Section.PROBLEM_RISK), key=lambda r: r.number)
    assert [(r.number, r.status, r.content) for r in revisions] == [
        (1, RevisionStatus.RETURNED, '{"draft":1}'), (2, RevisionStatus.OPEN, "{}")]
    machine.save_section_content(capa.id, identities["owner"], {"draft": 2}, "draft")
    capa = machine.capas[capa.id]
    revisions = sorted((r for r in capa.revisions if r.section == Section.PROBLEM_RISK), key=lambda r: r.number)
    assert [(r.number, r.content) for r in revisions] == [(1, '{"draft":1}'), (2, '{"draft":2}')]
    assert machine.trail.entries[-1].params[1] == ("revision", "2")


@pytest.mark.req("CA-r", "ISO-4.2.5")
def test_signed_content_survives_a_later_revision(machine, identities):
    capa = open_capa(machine, identities)
    capa = advance(machine, identities, capa, CapaState.INVESTIGATION)
    first, second = _investigation("first"), _investigation("second")
    machine.save_section_content(capa.id, identities["owner"], first, "draft")
    capa = _walk(machine, identities, capa, CapaState.EFFECTIVENESS_REVIEW)
    capa = machine.save_section_content(capa.id, identities["owner"], SECTION_CONTENT[Section.EFFECTIVENESS], "draft")
    params = {"result": "fail", "reason": "recurred"}
    machine.fire(capa.id, "approve_effectiveness_fail", identities["qam"], make_signatures(machine, capa, "approve_effectiveness_fail", "qam", identities, **params), **params)
    capa = machine.capas[capa.id]
    revisions = sorted((r for r in capa.revisions if r.section == Section.INVESTIGATION), key=lambda r: r.number)
    assert [(r.number, r.status, r.content) for r in revisions] == [
        (1, RevisionStatus.SIGNED, canonical_content(first)), (2, RevisionStatus.OPEN, "{}")]
    machine.save_section_content(capa.id, identities["owner"], second, "draft")
    revisions = sorted((r for r in machine.capas[capa.id].revisions if r.section == Section.INVESTIGATION), key=lambda r: r.number)
    assert revisions[0].content == canonical_content(first) and revisions[1].content == canonical_content(second)


# ---- signatures bind the content -----------------------------------------------------------------

@pytest.mark.req("FDA-11", "CA-r")
@pytest.mark.parametrize("section", list(Section))
def test_payload_hash_covers_the_current_content_of_every_section(section, machine, identities):
    capa = open_capa(machine, identities)
    current = _current(capa, section)
    changed = replace(capa, revisions=tuple(replace(r, content='{"x":1}') if r == current else r for r in capa.revisions))
    assert signed_payload_hash(changed, "approve_problem_risk", {}) != signed_payload_hash(capa, "approve_problem_risk", {})
    # An older, non-current revision is not part of the payload.
    old = replace(current, number=0, content='{"old":1}')
    with_old = replace(capa, revisions=capa.revisions + (old,))
    assert signed_payload_hash(with_old, "approve_problem_risk", {}) == signed_payload_hash(capa, "approve_problem_risk", {})


@pytest.mark.req("FDA-11", "CA-r")
def test_signature_made_before_a_content_change_is_refused(machine, identities):
    capa = open_capa(machine, identities)
    problem = {"statement": "signed text", "severity": None, "occurrence": None, "risk_change_reason": None}
    machine.save_section_content(capa.id, identities["owner"], problem, "draft")
    capa = machine.capas[capa.id]
    stale = make_signatures(machine, capa, "approve_problem_risk", "qam", identities)
    machine.save_section_content(capa.id, identities["owner"], dict(problem, statement="changed after signing"), "draft")
    count = len(machine.trail.entries)
    _rejected("invalid_signature", machine.fire, capa.id, "approve_problem_risk", identities["qam"], stale)
    assert len(machine.trail.entries) == count
    capa = machine.capas[capa.id]
    fresh = make_signatures(machine, capa, "approve_problem_risk", "qam", identities)
    machine.fire(capa.id, "approve_problem_risk", identities["qam"], fresh)
    signed = _current(machine.capas[capa.id], Section.PROBLEM_RISK)
    assert signed.status == RevisionStatus.SIGNED and signed.content == canonical_content(dict(problem, statement="changed after signing"))
    assert signed.signatures == fresh
    assert {s.record_hash for s in fresh} == {signed_payload_hash(capa, "approve_problem_risk", {})}


@pytest.mark.req("FDA-11")
def test_signature_of_another_sections_content_change_is_refused(machine, identities):
    capa = advance(machine, identities, open_capa(machine, identities), CapaState.CONTAINMENT)
    stale = make_signatures(machine, capa, "approve_containment", "qam", identities, containment_needed=True)
    machine.save_section_content(capa.id, identities["owner"], {"containment": "done"}, "draft")
    _rejected("invalid_signature", machine.fire, capa.id, "approve_containment", identities["qam"], stale, containment_needed=True)


# ---- the event details are in the trail -------------------------------------------------------------

@pytest.mark.req("CA-r", "ISO-4.2.5")
@pytest.mark.parametrize("source", ["audit_finding", "complaint", "trend_signal"])
def test_event_received_entry_records_the_details(source, machine, identities):
    details = event_details(source, description="Seal ü leak.")
    machine.receive_event(identities["qam"], "E-7", details)
    entry = machine.trail.entries[-1]
    text = json.dumps(details, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    assert entry.action == "event_received" and entry.params == (("details", text),)
    assert machine.events["E-7"].source == source and machine.events["E-7"].details == text


# ---- canonical_json unchanged for the branches no payload reaches today (Codex critique) ---------

class _Plain(enum.Enum):
    ONE = "one"
    TWO = 2


@pytest.mark.req("FDA-11", "ISO-4.2.5")
def test_canonical_json_still_sorts_frozensets():
    assert canonical_json(frozenset({"b", "a", "c"})) == '["a","b","c"]'
    assert canonical_json({"k": frozenset({2, 1})}) == '{"k":[1,2]}'


@pytest.mark.req("FDA-11", "ISO-4.2.5")
def test_canonical_json_still_writes_the_value_of_any_enum():
    assert canonical_json(_Plain.ONE) == '"one"'
    assert canonical_json({"k": (_Plain.TWO, _Plain.ONE)}) == '{"k":[2,"one"]}'
