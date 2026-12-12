"""Key tests: the INVESTIGATION approval guards read the stored investigation (investigation-guards spec).

Each guard is called directly with a real record (a CAPA at INVESTIGATION whose investigation was
saved through `save_section_content`) and the approval's params.
"""

from __future__ import annotations

import copy
from dataclasses import replace

import pytest

import capa.capa_file
import capa.guards
from capa.guards import (
    DEFAULT_GUARDS,
    cause_evidence_documented,
    investigation_content,
    root_cause_not_found_documented,
    root_cause_not_symptom,
    scope_extension_documented,
)
from capa.model import CapaState, RiskClass, Section
from capa.state_machine import canonical_content
from tests.product.conftest import advance, event_details, make_signatures, open_capa

BASES = ("root_cause", "probable_cause", "potential_cause")
GUARDS = (cause_evidence_documented, scope_extension_documented, root_cause_not_found_documented)


def hypothesis(hid, outcome="confirmed", evidence=("lab report L-1",), text=None):
    return {"id": hid, "text": text or f"hypothesis {hid}", "verification": "bench test", "outcome": outcome,
            "evidence": list(evidence)}


def cause(cid, evidence=("lab report L-1",)):
    return {"id": cid, "text": f"cause {cid}", "evidence": list(evidence)}


def scope_item(item, affected=False, evidence=("inspection I-1",)):
    return {"item": item, "affected": affected, "evidence": list(evidence)}


def valid(basis):
    """An investigation that passes all three guards for `basis`."""
    return {
        "method": "5_whys",
        "hypotheses": [hypothesis("H3", "open" if basis == "probable_cause" else "confirmed"),
                       hypothesis("H7", "ruled_out", ("torque log T-4",))],
        "root_causes": [cause("RC2")] if basis == "root_cause" else [],
        "potential_causes": [cause("PC4")] if basis == "potential_cause" else [],
        "scope_extension": [scope_item("lot 118")],
        "root_cause_not_found": (
            {"steps": "seals tested; logs read", "probable_cause_ids": ["H3"], "approved_by": None}
            if basis == "probable_cause" else None),
    }


def stored(machine, identities, content, risk=RiskClass.LOW):
    """A CAPA at INVESTIGATION whose open investigation revision holds `content`."""
    capa = advance(machine, identities, open_capa(machine, identities, risk=risk), CapaState.INVESTIGATION)
    return machine.save_section_content(capa.id, identities["owner"], content, "investigation written")


def codes(machine, identities, content, basis):
    record = stored(machine, identities, content)
    return tuple(guard(record, {"cause_basis": basis}) for guard in GUARDS)


# ---- wiring and single source of truth --------------------------------------------------------

@pytest.mark.req("CA-b")
def test_guards_use_the_capa_file_investigation_parser():
    assert capa.guards.parse_investigation is capa.capa_file.parse_investigation


@pytest.mark.req("CA-b", "PA-a")
def test_default_guards_hold_the_real_guards_and_the_new_name():
    assert DEFAULT_GUARDS["cause_evidence_documented"] is cause_evidence_documented
    assert DEFAULT_GUARDS["scope_extension_documented"] is scope_extension_documented
    assert DEFAULT_GUARDS["root_cause_not_found_documented"] is root_cause_not_found_documented
    assert DEFAULT_GUARDS["root_cause_not_symptom"] is root_cause_not_symptom
    assert len(DEFAULT_GUARDS) == 25
    names = list(DEFAULT_GUARDS)
    assert names.index("cause_evidence_documented") == names.index("root_cause_not_symptom") + 1


@pytest.mark.req("CA-b")
def test_the_other_stubs_are_unchanged(machine, identities):
    real = {"cause_evidence_documented", "scope_extension_documented", "root_cause_not_found_documented"}
    record = stored(machine, identities, {})
    stubs = {name: guard for name, guard in DEFAULT_GUARDS.items() if name not in real}
    assert len(stubs) == 22 and "root_cause_not_symptom" in stubs
    for name, guard in stubs.items():
        assert guard.__name__ == name
        assert guard.__doc__.startswith("Placeholder for the SOP §") and guard.__doc__.endswith("; content is deferred.")
        assert guard(record, {"cause_basis": "root_cause"}) is None
        assert guard(object(), {}) is None


@pytest.mark.req("CA-b", "PA-a")
@pytest.mark.parametrize("basis", BASES)
def test_a_valid_investigation_passes_every_guard(basis, machine, identities):
    assert codes(machine, identities, valid(basis), basis) == (None, None, None)


@pytest.mark.req("CA-b")
@pytest.mark.parametrize("basis", BASES)
def test_root_cause_not_symptom_is_still_a_stub(basis, machine, identities):
    record = stored(machine, identities, {})
    assert root_cause_not_symptom(record, {"cause_basis": basis}) is None


# ---- form: the CAPA file investigation, read from the current revision -------------------------

def _malformed_cases():
    def change(mutate):
        content = valid("root_cause")
        mutate(content)
        return content

    return {
        "never_saved": {},
        "missing_key": change(lambda c: c.pop("method")),
        "extra_key": change(lambda c: c.update(notes="x")),
        "method_not_listed": change(lambda c: c.update(method="8d")),
        "method_not_text": change(lambda c: c.update(method=5)),
        "later_hypothesis_bad_id": change(lambda c: c["hypotheses"][1].update(id="RC7")),
        "duplicate_hypothesis_id": change(lambda c: c["hypotheses"][1].update(id="H3")),
        "blank_cause_text": change(lambda c: c["root_causes"][0].update(text="  ")),
        "blank_later_evidence": change(lambda c: c["hypotheses"][1].update(evidence=["T-4", " "])),
        "outcome_not_listed": change(lambda c: c["hypotheses"][0].update(outcome="likely")),
        "affected_not_bool": change(lambda c: c["scope_extension"][0].update(affected="no")),
        "scope_not_a_list": change(lambda c: c.update(scope_extension={"item": "lot"})),
        "evidence_not_a_list": change(lambda c: c["root_causes"][0].update(evidence="L-1")),
        "over_fifty_items": change(lambda c: c.update(scope_extension=[scope_item(f"lot {i}") for i in range(51)])),
        "text_over_4000": change(lambda c: c["root_causes"][0].update(text="x" * 4001)),
        "approved_by_named": change(lambda c: c.update(root_cause_not_found={
            "steps": "s", "probable_cause_ids": ["H3"], "approved_by": "qam"})),
        "not_found_block_missing_key": change(lambda c: c.update(root_cause_not_found={"steps": "s", "probable_cause_ids": ["H3"]})),
    }


@pytest.mark.req("CA-b", "PA-a")
@pytest.mark.parametrize("name", sorted(_malformed_cases()))
@pytest.mark.parametrize("basis", BASES)
def test_malformed_investigation_fails_every_guard(name, basis, machine, identities):
    content = _malformed_cases()[name]
    record = stored(machine, identities, content)
    assert investigation_content(record) is None
    assert codes(machine, identities, content, basis) == ("investigation_malformed",) * 3


@pytest.mark.req("CA-b")
def test_form_limits_last_accepted_values(machine, identities):
    content = valid("root_cause")
    content["scope_extension"] = [scope_item(f"lot {i}") for i in range(50)]
    content["root_causes"][0]["text"] = "x" * 4000
    content["method"] = None
    content["hypotheses"][0]["outcome"] = None
    content["hypotheses"][0]["verification"] = None
    assert codes(machine, identities, content, "root_cause") == (None, None, None)
    for method in ("5_whys", "ishikawa", "both"):
        content["method"] = method
        assert codes(machine, identities, content, "root_cause") == (None, None, None)


@pytest.mark.req("CA-b")
def test_investigation_content_returns_the_parsed_current_revision(machine, identities):
    content = valid("probable_cause")
    record = stored(machine, identities, content)
    assert investigation_content(record) == content


@pytest.mark.req("CA-b")
def test_only_the_current_investigation_revision_is_read(machine, identities):
    record = stored(machine, identities, valid("root_cause"))
    params = {"comment": "add the lot list"}
    returned = machine.fire(record.id, "return_section", identities["qam"],
                            make_signatures(machine, record, "return_section", "qam", identities, **params), **params)
    revisions = sorted((r for r in returned.revisions if r.section == Section.INVESTIGATION), key=lambda r: r.number)
    assert [r.status.value for r in revisions] == ["returned", "open"]
    assert investigation_content(returned) is None  # the new revision starts empty
    for guard in GUARDS:
        assert guard(returned, {"cause_basis": "root_cause"}) == "investigation_malformed"
    fixed = machine.save_section_content(returned.id, identities["owner"], valid("probable_cause"), "rework")
    assert investigation_content(fixed) == valid("probable_cause")
    # The highest number decides, not the position in the tuple: put the current revision first.
    reordered = replace(fixed, revisions=tuple(sorted(fixed.revisions, key=lambda r: -r.number)))
    assert investigation_content(reordered) == valid("probable_cause")
    old_first = replace(fixed, revisions=tuple(r for r in fixed.revisions if not (r.section == Section.INVESTIGATION and r.number == 2)))
    assert investigation_content(old_first) == valid("root_cause")


@pytest.mark.req("CA-b")
def test_another_sections_content_is_not_read(machine, identities):
    record = advance(machine, identities, open_capa(machine, identities), CapaState.INVESTIGATION)
    text = canonical_content(valid("root_cause"))
    for section in Section:
        if section == Section.INVESTIGATION:
            continue
        other = replace(record, revisions=tuple(
            replace(r, content=text) if r.section == section else r for r in record.revisions))
        assert investigation_content(other) is None
    own = replace(record, revisions=tuple(
        replace(r, content=text) if r.section == Section.INVESTIGATION else r for r in record.revisions))
    assert investigation_content(own) == valid("root_cause")


@pytest.mark.req("CA-b")
def test_a_capa_without_an_investigation_revision_is_malformed(machine, identities):
    record = stored(machine, identities, valid("root_cause"))
    bare = replace(record, revisions=tuple(r for r in record.revisions if r.section != Section.INVESTIGATION))
    assert investigation_content(bare) is None
    for guard in GUARDS:
        assert guard(bare, {"cause_basis": "root_cause"}) == "investigation_malformed"


@pytest.mark.req("CA-b")
def test_a_record_that_is_not_a_capa_is_malformed(machine, identities):
    event = machine.receive_event(identities["qam"], "E-guard", event_details())
    assert investigation_content(event) is None
    for guard in GUARDS:
        assert guard(event, {"cause_basis": "root_cause"}) == "investigation_malformed"


# ---- cause_evidence_documented (SOP §7.5.3, §7.5.6) ---------------------------------------------

@pytest.mark.req("CA-b")
def test_root_cause_basis_needs_a_root_cause(machine, identities):
    content = valid("root_cause")
    content["root_causes"] = []
    content["potential_causes"] = [cause("PC4")]
    assert codes(machine, identities, content, "root_cause")[0] == "no_root_cause"
    content["root_causes"] = [cause("RC2")]
    assert codes(machine, identities, content, "root_cause")[0] is None


@pytest.mark.req("PA-a")
def test_potential_cause_basis_needs_a_potential_cause(machine, identities):
    content = valid("potential_cause")
    content["potential_causes"] = []
    content["root_causes"] = [cause("RC2")]
    assert codes(machine, identities, content, "potential_cause")[0] == "no_potential_cause"
    content["potential_causes"] = [cause("PC4")]
    assert codes(machine, identities, content, "potential_cause")[0] is None


@pytest.mark.req("CA-b")
def test_probable_cause_basis_needs_no_listed_cause(machine, identities):
    content = valid("probable_cause")
    assert content["root_causes"] == [] and content["potential_causes"] == []
    assert codes(machine, identities, content, "probable_cause")[0] is None


@pytest.mark.req("CA-b", "PA-a")
@pytest.mark.parametrize("basis", BASES)
@pytest.mark.parametrize("where", ["root_first", "root_later", "potential_first", "potential_later"])
def test_every_listed_cause_needs_evidence(basis, where, machine, identities):
    content = valid(basis)
    content["root_causes"] = [cause("RC2"), cause("RC5", ("trial run R-2",))]
    content["potential_causes"] = [cause("PC4"), cause("PC9", ("trend T-9",))]
    field = "root_causes" if where.startswith("root") else "potential_causes"
    content[field][0 if where.endswith("first") else 1]["evidence"] = []
    assert codes(machine, identities, content, basis)[0] == "cause_without_evidence"
    content[field][0 if where.endswith("first") else 1]["evidence"] = ["one record"]
    assert codes(machine, identities, content, basis)[0] is None


@pytest.mark.req("CA-b", "PA-a")
def test_missing_cause_is_reported_before_missing_evidence(machine, identities):
    content = valid("root_cause")
    content["root_causes"] = []
    content["potential_causes"] = [cause("PC4", ())]
    assert codes(machine, identities, content, "root_cause")[0] == "no_root_cause"
    content = valid("potential_cause")
    content["potential_causes"] = []
    content["root_causes"] = [cause("RC2", ())]
    assert codes(machine, identities, content, "potential_cause")[0] == "no_potential_cause"


# ---- scope_extension_documented (SOP §7.5.5) ----------------------------------------------------

@pytest.mark.req("CA-b")
@pytest.mark.parametrize("basis", BASES)
def test_scope_extension_needs_an_item(basis, machine, identities):
    content = valid(basis)
    content["scope_extension"] = []
    assert codes(machine, identities, content, basis)[1] == "no_scope_extension"


@pytest.mark.req("CA-b")
@pytest.mark.parametrize("basis", BASES)
@pytest.mark.parametrize("affected", [True, False])
def test_scope_item_marked_either_way_is_accepted(basis, affected, machine, identities):
    content = valid(basis)
    content["scope_extension"] = [scope_item("lot 118", affected), scope_item("line 2", not affected)]
    assert codes(machine, identities, content, basis)[1] is None


@pytest.mark.req("CA-b")
@pytest.mark.parametrize("position", [0, 1])
def test_scope_item_not_marked_is_refused(position, machine, identities):
    content = valid("root_cause")
    content["scope_extension"] = [scope_item("lot 118"), scope_item("line 2", True)]
    content["scope_extension"][position]["affected"] = None
    assert codes(machine, identities, content, "root_cause")[1] == "scope_item_undecided"


@pytest.mark.req("CA-b")
@pytest.mark.parametrize("position", [0, 1])
def test_scope_item_without_evidence_is_refused(position, machine, identities):
    content = valid("root_cause")
    content["scope_extension"] = [scope_item("lot 118"), scope_item("line 2", True, ("audit A-1",))]
    content["scope_extension"][position]["evidence"] = []
    assert codes(machine, identities, content, "root_cause")[1] == "scope_item_without_evidence"


@pytest.mark.req("CA-b")
def test_undecided_is_reported_before_missing_evidence(machine, identities):
    content = valid("root_cause")
    content["scope_extension"] = [scope_item("lot 118", False, ()), scope_item("line 2", None)]
    assert codes(machine, identities, content, "root_cause")[1] == "scope_item_undecided"


# ---- root_cause_not_found_documented (SOP §7.5.7) -----------------------------------------------

@pytest.mark.req("CA-b", "PA-a")
@pytest.mark.parametrize("basis", ["root_cause", "potential_cause"])
def test_found_cause_has_no_not_found_block(basis, machine, identities):
    content = valid(basis)
    assert codes(machine, identities, content, basis)[2] is None
    content["root_cause_not_found"] = {"steps": "s", "probable_cause_ids": ["H3"], "approved_by": None}
    assert codes(machine, identities, content, basis)[2] == "not_found_unexpected"


@pytest.mark.req("CA-b")
def test_probable_cause_basis_needs_the_block(machine, identities):
    content = valid("probable_cause")
    content["root_cause_not_found"] = None
    assert codes(machine, identities, content, "probable_cause")[2] == "not_found_missing"


@pytest.mark.req("CA-b")
def test_probable_cause_ids_rules(machine, identities):
    def code(ids, hypotheses=None):
        content = valid("probable_cause")
        if hypotheses is not None:
            content["hypotheses"] = hypotheses
        content["root_cause_not_found"]["probable_cause_ids"] = ids
        return codes(machine, identities, content, "probable_cause")[2]

    many = [hypothesis("H10", "open"), hypothesis("H2", "confirmed"), hypothesis("H7", "ruled_out"),
            hypothesis("H1", None)]
    assert code([]) == "no_probable_cause"
    assert code(["H3"]) is None
    assert code(["H3", "H3"]) == "probable_cause_duplicate"
    assert code(["H9", "H9"]) == "probable_cause_duplicate"
    assert code(["H9"]) == "probable_cause_unknown"
    assert code(["H3", "H9"]) == "probable_cause_unknown"
    assert code(["RC2"]) == "probable_cause_unknown"  # a root cause id is not a hypothesis id
    assert code(["H7"]) == "probable_cause_ruled_out"
    assert code(["H3", "H7"]) == "probable_cause_ruled_out"
    assert code(["H7", "H9"]) == "probable_cause_unknown"  # unknown is checked before ruled out
    # Ids are matched by value, not by position: open, confirmed and no-outcome hypotheses count.
    assert code(["H10", "H2", "H1"], many) is None
    assert code(["H1"], many) is None
    assert code(["H2", "H7"], many) == "probable_cause_ruled_out"
    assert code(["H10", "H11"], many) == "probable_cause_unknown"


@pytest.mark.req("CA-b")
@pytest.mark.parametrize("position", [0, 1])
def test_every_ruled_out_hypothesis_needs_evidence(position, machine, identities):
    content = valid("probable_cause")
    content["hypotheses"] = [hypothesis("H3", "open"), hypothesis("H7", "ruled_out"), hypothesis("H8", "ruled_out", ("log L-8",))]
    content["hypotheses"][1 + position]["evidence"] = []
    assert codes(machine, identities, content, "probable_cause")[2] == "ruled_out_without_evidence"


@pytest.mark.req("CA-b")
def test_only_ruled_out_hypotheses_need_evidence(machine, identities):
    content = valid("probable_cause")
    content["hypotheses"] = [hypothesis("H3", "open", ()), hypothesis("H4", "confirmed", ()), hypothesis("H5", None, ()),
                             hypothesis("H7", "ruled_out", ("log L-7",))]
    assert codes(machine, identities, content, "probable_cause")[2] is None


@pytest.mark.req("CA-b")
def test_ruled_out_evidence_is_checked_only_for_a_probable_basis(machine, identities):
    content = valid("root_cause")
    content["hypotheses"][1]["evidence"] = []
    assert content["hypotheses"][1]["outcome"] == "ruled_out"
    assert codes(machine, identities, content, "root_cause") == (None, None, None)


@pytest.mark.req("CA-b")
def test_probable_checks_run_in_order(machine, identities):
    content = valid("probable_cause")
    content["hypotheses"] = [hypothesis("H3", "open"), hypothesis("H7", "ruled_out", ())]
    content["root_cause_not_found"]["probable_cause_ids"] = ["H7"]
    assert codes(machine, identities, content, "probable_cause")[2] == "probable_cause_ruled_out"
    content["root_cause_not_found"]["probable_cause_ids"] = ["H3"]
    assert codes(machine, identities, content, "probable_cause")[2] == "ruled_out_without_evidence"


@pytest.mark.req("CA-b", "PA-a")
def test_guards_do_not_change_the_record(machine, identities):
    record = stored(machine, identities, valid("probable_cause"))
    snapshot = copy.deepcopy(record)
    params = {"cause_basis": "probable_cause"}
    for guard in GUARDS:
        guard(record, params)
    assert record == snapshot and params == {"cause_basis": "probable_cause"}
