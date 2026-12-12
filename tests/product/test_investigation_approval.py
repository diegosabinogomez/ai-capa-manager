"""Key tests: the INVESTIGATION approval runs the real guards on the stored, signed section
(investigation-guards spec), through `fire` and through a store reload."""

from __future__ import annotations

import pytest

from capa.guards import DEFAULT_GUARDS
from capa.model import CapaState, RevisionStatus, RiskClass, Section
from capa.state_machine import TRANSITIONS, StateMachine, TransitionRejected
from capa.store import CapaStore, StoreError
from tests.product.conftest import advance, make_signatures, open_capa, save_section

INVESTIGATION_GUARDS = ("root_cause_not_symptom", "cause_evidence_documented", "scope_extension_documented",
                        "root_cause_not_found_documented")


def valid(basis):
    return {
        "method": "ishikawa",
        "hypotheses": [
            {"id": "H4", "text": "mould temperature drift", "verification": "thermocouple log",
             "outcome": "open" if basis == "probable_cause" else "confirmed", "evidence": ["log TC-4"]},
            {"id": "H6", "text": "resin lot moisture", "verification": "moisture test", "outcome": "ruled_out",
             "evidence": ["moisture test M-6"]},
        ],
        "root_causes": [{"id": "RC1", "text": "mould heater failed", "evidence": ["log TC-4"]}] if basis == "root_cause" else [],
        "potential_causes": [{"id": "PC2", "text": "heater ageing", "evidence": ["trend TR-2"]}] if basis == "potential_cause" else [],
        "scope_extension": [{"item": "mould M-2", "affected": False, "evidence": ["log TC-9"]}],
        "root_cause_not_found": (
            {"steps": "logs read; resin tested", "probable_cause_ids": ["H4"], "approved_by": None}
            if basis == "probable_cause" else None),
    }


def at_investigation(machine, identities, risk=RiskClass.LOW):
    return advance(machine, identities, open_capa(machine, identities, risk=risk), CapaState.INVESTIGATION)


def approve(machine, identities, record, basis):
    params = {"cause_basis": basis}
    record = machine.capas[record.id]
    return machine.fire(record.id, "approve_investigation", identities["qam"],
                        make_signatures(machine, record, "approve_investigation", "qam", identities, **params), **params)


def refused_by(machine, identities, record, basis, code="guard_failed"):
    before_record, before_trail = machine.capas[record.id], machine.trail.entries
    with pytest.raises(TransitionRejected) as error:
        approve(machine, identities, record, basis)
    assert error.value.code == code
    assert machine.capas[record.id] == before_record and machine.trail.entries == before_trail
    return error.value.detail


def refused_as_empty(machine, identities, record, basis):
    # approval-content spec: a never-written section is refused before the guards run
    return refused_by(machine, identities, record, basis, "section_empty") == ""


def save(machine, identities, record, content, author="owner"):
    return machine.save_section_content(record.id, identities[author], content, "investigation written")


@pytest.mark.req("CA-b")
def test_approval_runs_the_investigation_guards_in_order():
    spec = next(t for t in TRANSITIONS if t.name == "approve_investigation")
    assert spec.guards == INVESTIGATION_GUARDS
    assert all(name in DEFAULT_GUARDS for name in INVESTIGATION_GUARDS)
    others = [name for t in TRANSITIONS if t.name != "approve_investigation" for name in t.guards]
    assert "cause_evidence_documented" not in others


@pytest.mark.req("CA-b", "PA-a")
@pytest.mark.parametrize("basis", ["root_cause", "probable_cause", "potential_cause"])
def test_an_empty_investigation_cannot_be_approved(basis, machine, identities):
    record = at_investigation(machine, identities)
    assert refused_as_empty(machine, identities, record, basis)


@pytest.mark.req("CA-b", "PA-a")
@pytest.mark.parametrize("basis", ["root_cause", "probable_cause", "potential_cause"])
@pytest.mark.parametrize("risk", [RiskClass.LOW, RiskClass.HIGH])
def test_a_documented_investigation_is_approved_and_signed(basis, risk, machine, identities):
    record = save(machine, identities, at_investigation(machine, identities, risk), valid(basis))
    approved = approve(machine, identities, record, basis)
    assert approved.state == CapaState.ACTION_PLANNING
    signed = max((r for r in approved.revisions if r.section == Section.INVESTIGATION), key=lambda r: r.number)
    assert signed.status == RevisionStatus.SIGNED
    assert signed.content == machine.trail.entries[-2].params[0][1]  # the text the last content save stored
    assert machine.trail.entries[-1].action == "approve_investigation"


@pytest.mark.req("CA-b", "PA-a")
def test_each_guard_names_itself_when_it_alone_fails(machine, identities):
    cases = []
    content = valid("root_cause")
    content["root_causes"][0]["evidence"] = []
    cases.append(("root_cause", content, "cause_evidence_documented"))
    content = valid("potential_cause")
    content["potential_causes"] = []
    cases.append(("potential_cause", content, "cause_evidence_documented"))
    content = valid("root_cause")
    content["scope_extension"][0]["affected"] = None
    cases.append(("root_cause", content, "scope_extension_documented"))
    content = valid("probable_cause")
    content["root_cause_not_found"]["probable_cause_ids"] = ["H6"]
    cases.append(("probable_cause", content, "root_cause_not_found_documented"))
    content = valid("root_cause")
    cases.append(("probable_cause", content, "root_cause_not_found_documented"))  # the basis comes from the approval
    content = valid("probable_cause")
    cases.append(("root_cause", content, "cause_evidence_documented"))
    for basis, content, guard_name in cases:
        record = save(machine, identities, at_investigation(machine, identities), content)
        assert refused_by(machine, identities, record, basis) == guard_name


@pytest.mark.req("CA-b")
def test_the_first_failing_guard_is_reported(machine, identities):
    content = valid("probable_cause")
    content["scope_extension"] = []
    content["root_cause_not_found"] = None
    record = save(machine, identities, at_investigation(machine, identities), content)
    assert refused_by(machine, identities, record, "probable_cause") == "scope_extension_documented"
    content = valid("root_cause")
    content["root_causes"] = []
    content["scope_extension"] = []
    record = save(machine, identities, at_investigation(machine, identities), content)
    assert refused_by(machine, identities, record, "root_cause") == "cause_evidence_documented"


@pytest.mark.req("CA-b")
def test_a_fixed_investigation_is_then_approved(machine, identities):
    content = valid("root_cause")
    content["scope_extension"] = []
    record = save(machine, identities, at_investigation(machine, identities), content)
    assert refused_by(machine, identities, record, "root_cause") == "scope_extension_documented"
    record = save(machine, identities, record, valid("root_cause"))
    assert approve(machine, identities, record, "root_cause").state == CapaState.ACTION_PLANNING


@pytest.mark.req("CA-b")
def test_the_assigned_section_author_writes_the_investigation(machine, identities):
    record = at_investigation(machine, identities)
    record = machine.fire(record.id, "assign_section_author", identities["qam"], section=Section.INVESTIGATION,
                          author_id="sme")
    record = save(machine, identities, record, valid("root_cause"), author="sme")
    assert approve(machine, identities, record, "root_cause").state == CapaState.ACTION_PLANNING


@pytest.mark.req("CA-b", "CA-f")
def test_a_reopened_investigation_starts_empty_and_must_be_documented_again(machine, identities):
    record = save_section(machine, identities, advance(machine, identities, open_capa(machine, identities), CapaState.EFFECTIVENESS_REVIEW))
    params = {"result": "fail", "reason": "recurred"}
    reopened = machine.fire(record.id, "approve_effectiveness_fail", identities["qam"],
                            make_signatures(machine, record, "approve_effectiveness_fail", "qam", identities, **params), **params)
    assert reopened.state == CapaState.INVESTIGATION
    assert refused_as_empty(machine, identities, reopened, "root_cause")
    reopened = save(machine, identities, reopened, valid("probable_cause"))
    assert approve(machine, identities, reopened, "probable_cause").state == CapaState.ACTION_PLANNING


@pytest.mark.req("CA-b")
def test_a_section_returned_from_closure_must_be_documented_again(machine, identities):
    record = advance(machine, identities, open_capa(machine, identities), CapaState.CLOSURE_APPROVAL)
    params = {"target_section": Section.INVESTIGATION, "comment": "scope gap"}
    returned = machine.fire(record.id, "return_from_closure", identities["qam"],
                            make_signatures(machine, record, "return_from_closure", "qam", identities, **params), **params)
    assert refused_as_empty(machine, identities, returned, "root_cause")
    returned = save(machine, identities, returned, valid("root_cause"))
    assert approve(machine, identities, returned, "root_cause").state == CapaState.CLOSURE_REVIEW


@pytest.mark.req("CA-b", "CA-r")
def test_a_reloaded_store_approves_from_the_stored_investigation(tmp_path, users, clock, machine, identities):
    record = save(machine, identities, at_investigation(machine, identities), valid("potential_cause"))
    path = tmp_path / "capa.sqlite3"
    CapaStore(path).save(machine)
    loaded = CapaStore(path).load(users, clock)
    assert refused_by(loaded, identities, record, "root_cause") == "cause_evidence_documented"
    assert approve(loaded, identities, record, "potential_cause").state == CapaState.ACTION_PLANNING
    CapaStore(path).save(loaded)
    assert CapaStore(path).load(users, clock).capas[record.id].state == CapaState.ACTION_PLANNING


@pytest.mark.req("CA-b", "CA-r", "ISO-4.2.5")
def test_a_store_approved_without_the_guards_does_not_replay(tmp_path, users, clock, identities):
    permissive = {name: (lambda record, params: None) for name in INVESTIGATION_GUARDS}
    machine = StateMachine(users, clock, permissive)
    no_scope = dict(valid("root_cause"), scope_extension=[])  # complete form, fails scope_extension_documented
    record = save(machine, identities, at_investigation(machine, identities), no_scope)
    approve(machine, identities, record, "root_cause")
    path = tmp_path / "capa.sqlite3"
    CapaStore(path).save(machine)
    with pytest.raises(StoreError) as error:
        CapaStore(path).load(users, clock)
    assert error.value.code == "replay_failed"
    assert CapaStore(path).load(users, clock, permissive).capas[record.id].state == CapaState.ACTION_PLANNING
