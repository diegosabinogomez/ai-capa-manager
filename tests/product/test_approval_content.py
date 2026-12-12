"""Key tests: a section approval is refused when the current revision of the section is empty,
blank or invalid (approval-content spec, Change steps 1 and 2; APR-1)."""

from __future__ import annotations

from dataclasses import replace

import pytest

from capa import capa_file
from capa.capa_file import CapaFileError, check_section, section_filled
from capa.guards import DEFAULT_GUARDS
from capa.model import CapaState, RevisionStatus, RiskClass, Section
from capa.state_machine import SECTION_APPROVALS, TRANSITIONS, StateMachine, TransitionRejected
from tests.product.conftest import SECTION_CONTENT, advance, investigation_content, make_signatures, open_capa
from ui.forms import SECTION_CHECKS, empty_content

APPROVAL_OF = {
    Section.PROBLEM_RISK: ("approve_problem_risk", {}),
    Section.CONTAINMENT: ("approve_containment", {"containment_needed": True}),
    Section.INVESTIGATION: ("approve_investigation", {"cause_basis": "root_cause"}),
    Section.ACTION_PLAN: ("approve_action_plan", {}),
    Section.IMPLEMENTATION: ("approve_implementation", {}),
    Section.EFFECTIVENESS: ("approve_effectiveness_pass", {}),
}
PERMISSIVE = {name: (lambda record, params: None) for name in DEFAULT_GUARDS}
EFFECTIVENESS_FAIL = ("approve_effectiveness_fail", {"result": "fail", "reason": "alarms went on"})
CASES = [(section, *APPROVAL_OF[section]) for section in Section] + [(Section.EFFECTIVENESS, *EFFECTIVENESS_FAIL)]
CASE_IDS = [transition for _, transition, _ in CASES]


def complete(section):
    return investigation_content() if section == Section.INVESTIGATION else SECTION_CONTENT[section]


def at_section(machine, identities, section, risk=RiskClass.LOW):
    return advance(machine, identities, open_capa(machine, identities, risk=risk), section.state)


def save(machine, identities, capa, content):
    capa = machine.capas[capa.id]
    section = next(item for item in Section if item.state == capa.state)
    author = dict(capa.section_authors).get(section, capa.owner_id)
    return machine.save_section_content(capa.id, identities[author], content, "written")


def approve(machine, identities, capa, transition, params, actor="qam"):
    capa = machine.capas[capa.id]
    signatures = make_signatures(machine, capa, transition, actor, identities, **params)
    return machine.fire(capa.id, transition, identities[actor], signatures, **params)


def refused(machine, identities, capa, transition, params):
    """Return (code, detail) of a refused approval; check that nothing changed."""
    before_capas, before_trail = dict(machine.capas), machine.trail.entries
    with pytest.raises(TransitionRejected) as error:
        approve(machine, identities, capa, transition, params)
    assert machine.capas == before_capas and machine.trail.entries == before_trail
    return error.value.code, error.value.detail


def current(capa, section):
    return max((revision for revision in capa.revisions if revision.section == section), key=lambda r: r.number)


# ---- the list of section approvals ------------------------------------------------------------

@pytest.mark.req("APR-1")
def test_section_approvals_are_exactly_the_seven_section_gates():
    assert SECTION_APPROVALS == (
        "approve_problem_risk", "approve_containment", "approve_investigation", "approve_action_plan",
        "approve_implementation", "approve_effectiveness_pass", "approve_effectiveness_fail",
    )
    named = {spec.name for spec in TRANSITIONS if spec.name.startswith("approve_")}
    assert set(SECTION_APPROVALS) == named - {"approve_closure"}


# ---- empty: never saved, saved as {}, or a blank form -------------------------------------------

@pytest.mark.req("APR-1")
@pytest.mark.parametrize("section,transition,params", CASES, ids=CASE_IDS)
def test_a_never_saved_section_is_refused_as_empty(section, transition, params, machine, identities):
    capa = at_section(machine, identities, section)
    assert current(capa, section).content == "{}"
    assert refused(machine, identities, capa, transition, params) == ("section_empty", "")


@pytest.mark.req("APR-1")
@pytest.mark.parametrize("section,transition,params", CASES, ids=CASE_IDS)
def test_a_section_saved_as_an_empty_object_or_a_blank_form_is_refused_as_empty(section, transition, params, machine, identities):
    for blank in ({}, empty_content(section)):
        capa = save(machine, identities, at_section(machine, identities, section), blank)
        assert refused(machine, identities, capa, transition, params) == ("section_empty", "")


@pytest.mark.req("APR-1")
@pytest.mark.parametrize("section,transition,params", CASES, ids=CASE_IDS)
def test_a_complete_section_is_approved_and_signed_with_its_content(section, transition, params, machine, identities):
    capa = save(machine, identities, at_section(machine, identities, section), complete(section))
    text = current(capa, section).content
    approved = approve(machine, identities, capa, transition, params)
    revision = next(r for r in approved.revisions if r.section == section and r.number == current(capa, section).number)
    assert revision.status == RevisionStatus.SIGNED and revision.content == text
    assert machine.trail.entries[-1].action == transition


# ---- invalid: filled in, but not the section's schema form ------------------------------------

def _problem(**changes):
    return dict(SECTION_CONTENT[Section.PROBLEM_RISK], **changes)


def _containment_action(**changes):
    return dict(SECTION_CONTENT[Section.CONTAINMENT]["actions"][0], **changes)


INVALID = [
    (Section.PROBLEM_RISK, {"statement": "only the statement"}, "bad_shape"),
    (Section.PROBLEM_RISK, _problem(extra="x"), "bad_shape"),
    (Section.PROBLEM_RISK, _problem(severity=6), "bad_value"),
    (Section.PROBLEM_RISK, _problem(occurrence=0), "bad_value"),
    (Section.PROBLEM_RISK, _problem(statement="  ", severity=3), "bad_value"),
    (Section.PROBLEM_RISK, _problem(severity="4"), "bad_shape"),
    (Section.CONTAINMENT, dict(SECTION_CONTENT[Section.CONTAINMENT], actions=[_containment_action(owner="nobody")]), "unknown_person"),
    (Section.CONTAINMENT, dict(SECTION_CONTENT[Section.CONTAINMENT], actions=[_containment_action(), _containment_action(id="C2", owner="nobody")]), "unknown_person"),
    (Section.CONTAINMENT, dict(SECTION_CONTENT[Section.CONTAINMENT], actions=[_containment_action(), _containment_action()]), "duplicate_id"),
    (Section.CONTAINMENT, dict(SECTION_CONTENT[Section.CONTAINMENT], evidence=["Hold record H-1", " "]), "bad_value"),
    (Section.INVESTIGATION, dict(investigation_content(), method="8d"), "bad_value"),
    (Section.INVESTIGATION, dict(investigation_content(), root_causes=[{"id": "X1", "text": "t", "evidence": []}]), "bad_value"),
    (Section.ACTION_PLAN, dict(SECTION_CONTENT[Section.ACTION_PLAN], risk_file_update=None), "bad_shape"),
    (Section.ACTION_PLAN, dict(SECTION_CONTENT[Section.ACTION_PLAN], cause_dispositions=[{"cause_id": "RC1", "disposition": "later", "reason": None}]), "bad_value"),
    (Section.IMPLEMENTATION, {"actions": [{"action_id": "A1", "status": "closed", "completed_on": None, "evidence": []}]}, "bad_value"),
    (Section.IMPLEMENTATION, {"actions": [{"action_id": "A1", "status": "done", "completed_on": "2026-02-30", "evidence": []}]}, "bad_value"),
    (Section.EFFECTIVENESS, {"checks": [dict(SECTION_CONTENT[Section.EFFECTIVENESS]["checks"][0], result="ok")]}, "bad_value"),
    (Section.EFFECTIVENESS, {"checks": [], "note": "x"}, "bad_shape"),
]


@pytest.mark.req("APR-1")
@pytest.mark.parametrize("section,content,code", INVALID, ids=[f"{s.value}-{c}-{i}" for i, (s, _, c) in enumerate(INVALID)])
def test_an_invalid_section_is_refused_with_its_schema_code(section, content, code, machine, identities):
    transition, params = APPROVAL_OF[section]
    capa = save(machine, identities, at_section(machine, identities, section), content)
    assert refused(machine, identities, capa, transition, params) == ("section_invalid", code)
    if section == Section.EFFECTIVENESS:
        assert refused(machine, identities, capa, *EFFECTIVENESS_FAIL) == ("section_invalid", code)


def _names_sme(section):
    if section == Section.CONTAINMENT:
        return Section.CONTAINMENT, dict(SECTION_CONTENT[Section.CONTAINMENT], actions=[_containment_action(owner="sme")]), ("approve_containment", {"containment_needed": True})
    if section == Section.INVESTIGATION:
        content = investigation_content("probable_cause")
        content["root_cause_not_found"] = dict(content["root_cause_not_found"], approved_by="sme")
        return Section.INVESTIGATION, content, ("approve_investigation", {"cause_basis": "probable_cause"})
    action = {"id": "A1", "type": "corrective", "description": "Requalify the seal supplier", "owner": "sme", "due_on": None,
              "cause_ids": ["RC1"], "impact": None, "change_type": None, "change_request": None, "field_action": None, "check_ids": []}
    return Section.ACTION_PLAN, dict(SECTION_CONTENT[Section.ACTION_PLAN], actions=[action]), ("approve_action_plan", {})


@pytest.mark.req("APR-1")
@pytest.mark.parametrize("section", [Section.CONTAINMENT, Section.INVESTIGATION, Section.ACTION_PLAN], ids=lambda s: s.value)
def test_people_are_the_machines_registered_users(section, users, clock, identities):
    # A person named in a section must be a registered user of this machine: "sme" is one, a
    # user of another machine is not. Every named guard passes here: only the content check counts.
    section, content, (transition, params) = _names_sme(section)
    for registered, expected in ((users, None), ({key: user for key, user in users.items() if key != "sme"}, ("section_invalid", "unknown_person"))):
        machine = StateMachine(registered, clock, PERMISSIVE)
        capa = save(machine, identities, at_section(machine, identities, section), content)
        if expected is None:
            assert approve(machine, identities, capa, transition, params).state != section.state
        else:
            assert refused(machine, identities, capa, transition, params) == expected


# ---- which revision is read, and the order of the checks ---------------------------------------

@pytest.mark.req("APR-1")
def test_only_the_current_revision_of_the_states_section_is_read(machine, identities):
    capa = at_section(machine, identities, Section.CONTAINMENT)
    # Problem and risk is signed and complete; containment is never saved: refused.
    assert current(capa, Section.PROBLEM_RISK).content != "{}"
    assert refused(machine, identities, capa, "approve_containment", {"containment_needed": True})[0] == "section_empty"
    # A complete returned revision 1 and an empty open revision 2: revision 2 is read.
    capa = save(machine, identities, capa, complete(Section.CONTAINMENT))
    params = {"comment": "add the lots"}
    capa = machine.fire(capa.id, "return_section", identities["qam"], make_signatures(machine, capa, "return_section", "qam", identities, **params), **params)
    assert [r.number for r in capa.revisions if r.section == Section.CONTAINMENT] == [1, 2]
    assert refused(machine, identities, capa, "approve_containment", {"containment_needed": True})[0] == "section_empty"
    # The highest number is read wherever it sits in the tuple.
    capa = save(machine, identities, capa, complete(Section.CONTAINMENT))
    reordered = replace(capa, revisions=tuple(sorted(capa.revisions, key=lambda r: -r.number)))
    machine.capas[capa.id] = reordered
    assert approve(machine, identities, reordered, "approve_containment", {"containment_needed": True}).state == CapaState.INVESTIGATION


@pytest.mark.req("APR-1")
def test_a_signature_check_comes_first_and_the_named_guards_come_after(users, clock, identities):
    armed = {name: (lambda record, params, name=name: name) for name in ("cause_evidence_documented",)}
    machine = StateMachine(users, clock, armed)
    capa = at_section(machine, identities, Section.INVESTIGATION)
    with pytest.raises(TransitionRejected) as error:
        machine.fire(capa.id, "approve_investigation", identities["qam"], (), cause_basis="root_cause")
    assert error.value.code == "missing_signature"
    assert refused(machine, identities, capa, "approve_investigation", {"cause_basis": "root_cause"}) == ("section_empty", "")
    capa = save(machine, identities, capa, dict(investigation_content(), method="8d"))
    assert refused(machine, identities, capa, "approve_investigation", {"cause_basis": "root_cause"}) == ("section_invalid", "bad_value")
    capa = save(machine, identities, capa, investigation_content())
    assert refused(machine, identities, capa, "approve_investigation", {"cause_basis": "root_cause"}) == ("guard_failed", "cause_evidence_documented")


@pytest.mark.req("APR-1")
def test_the_actor_and_parameter_checks_come_before_the_content_check(machine, identities):
    # Never-saved containment: a wrong actor and a bad parameter keep their own codes.
    capa = at_section(machine, identities, Section.CONTAINMENT)
    signatures = make_signatures(machine, capa, "approve_containment", "qam", identities, containment_needed=True)
    with pytest.raises(TransitionRejected) as error:
        machine.fire(capa.id, "approve_containment", identities["owner"], signatures, containment_needed=True)
    assert error.value.code == "wrong_role"
    for bad in ({"containment_needed": "yes"}, {}):
        with pytest.raises(TransitionRejected) as error:
            machine.fire(capa.id, "approve_containment", identities["qam"], signatures, **bad)
        assert error.value.code == "invalid_params"
    # An invalid saved content: the bad parameter still comes first.
    capa = save(machine, identities, capa, dict(SECTION_CONTENT[Section.CONTAINMENT], evidence=[" "]))
    with pytest.raises(TransitionRejected) as error:
        machine.fire(capa.id, "approve_containment", identities["qam"], signatures, containment_needed="yes")
    assert error.value.code == "invalid_params"
    assert refused(machine, identities, capa, "approve_containment", {"containment_needed": True}) == ("section_invalid", "bad_value")


@pytest.mark.req("APR-1")
def test_the_approver_of_a_qam_written_section_is_held_to_the_same_rule(machine, identities):
    capa = advance(machine, identities, open_capa(machine, identities, owner_id="qam"), CapaState.PROBLEM_RISK)
    signatures = make_signatures(machine, capa, "approve_problem_risk", "hoq", identities)
    with pytest.raises(TransitionRejected) as error:
        machine.fire(capa.id, "approve_problem_risk", identities["hoq"], signatures)
    assert (error.value.code, error.value.detail) == ("section_empty", "")


# ---- the two capa_file functions -------------------------------------------------------------

FILLED = [
    ("x", True), (" x ", True), ("", False), ("   ", False), ("\n\t", False),
    (0, True), (5, True), (-1, True), (True, True), (False, True), (None, False),
    ([], False), ([None, "", " "], False), ([None, "x"], True), (["", 0], True),
    ({}, False), ({"a": None, "b": ""}, False), ({"a": None, "b": "y"}, True),
    ({"a": {"b": {"c": None}}}, False), ({"a": {"b": {"c": False}}}, True),
    ({"a": [{"b": None}, {"b": [None, " "]}]}, False), ({"a": [{"b": None}, {"b": [None, "z"]}]}, True),
    ({"x": None, "y": [], "z": {}, "w": 7}, True),
]


@pytest.mark.req("APR-1")
@pytest.mark.parametrize("value,expected", FILLED, ids=[repr(v) for v, _ in FILLED])
def test_section_filled(value, expected):
    assert section_filled(value) is expected


@pytest.mark.req("APR-1")
@pytest.mark.parametrize("section", list(Section))
def test_blank_forms_and_complete_content_are_told_apart(section):
    assert section_filled(empty_content(section)) is False
    assert section_filled(complete(section)) is True


PEOPLE = {"U01", "U02"}
SAMPLES = {
    "problem_risk": [_problem(), {"statement": "x"}, _problem(severity=0), {}],
    "containment": [SECTION_CONTENT[Section.CONTAINMENT], dict(SECTION_CONTENT[Section.CONTAINMENT], actions=[_containment_action(owner="U01")]),
                    dict(SECTION_CONTENT[Section.CONTAINMENT], actions=[_containment_action(owner="U09")]), {}],
    "investigation": [investigation_content(), dict(investigation_content(), method="8d"), {}],
    "action_plan": [SECTION_CONTENT[Section.ACTION_PLAN], dict(SECTION_CONTENT[Section.ACTION_PLAN], risk_file_update=None), {}],
    "implementation": [SECTION_CONTENT[Section.IMPLEMENTATION], {"actions": "none"}, {}],
    "effectiveness": [SECTION_CONTENT[Section.EFFECTIVENESS], {"checks": [], "x": 1}, {}],
}


def _code(call):
    try:
        call()
    except CapaFileError as error:
        return error.code
    return None


@pytest.mark.req("APR-1")
@pytest.mark.parametrize("name", list(SAMPLES))
def test_check_section_is_the_capa_file_schema_the_forms_use(name):
    # Single source: check_section gives the same result as the schema parts that ui.forms
    # already uses (capa/capa_file.py), with the people passed in.
    form_check = SECTION_CHECKS[name]
    for value in SAMPLES[name]:
        if name in {"containment", "investigation", "action_plan"}:
            expected = _code(lambda: form_check(value, PEOPLE))
        else:
            expected = _code(lambda: form_check(value))
        assert _code(lambda: check_section(name, value, PEOPLE)) == expected
    assert capa_file.check_section is check_section and capa_file.section_filled is section_filled


@pytest.mark.req("APR-1")
@pytest.mark.parametrize("name", ["", "problem", "closure", "Problem_risk"])
def test_check_section_refuses_an_unknown_section_name(name):
    with pytest.raises(CapaFileError) as error:
        check_section(name, {}, PEOPLE)
    assert error.value.code == "bad_value"
