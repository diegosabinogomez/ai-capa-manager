"""Key test (spec 2026-11-30-rca-agent): the RCA proposal's form and its refusal rules (RCA-1, CA-b).

The six checks of `check_rca_output`, in order; `validate_rca_output` runs check 1 only; a refused
answer leaves one trail entry and no proposal.

Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import copy
import hashlib
import json
from datetime import datetime, timezone

import pytest

from capa.agent_config import AgentConfig
from capa.agent_runner import AgentRunError, AgentRunner
from capa.audit_trail import AuditTrail
from capa.fake_agent import FakeBackend
from capa.rca import (
    FLAG_KEYS,
    HYPOTHESIS_KEYS,
    ISHIKAWA_CATEGORIES,
    MAX_FLAGS,
    MAX_HYPOTHESES,
    MAX_SUMMARY_CHARS,
    MAX_TEXT_CHARS,
    MAX_WHYS,
    METHODS,
    MIN_HYPOTHESES,
    OUTPUT_KEYS,
    RCA_AGENT,
    SYMPTOM_CATEGORIES,
    VERIFICATION_KEYS,
    VERIFICATION_KINDS,
    RcaOutputError,
    build_rca_input,
    check_rca_against_input,
    check_rca_output,
    parse_rca_view,
    validate_rca_output,
)

VIEW_VALUE = {
    "schema_version": "1", "capa_id": "CAPA-0101", "company": "Alder Medical (fictitious)",
    "product": "Infusion pump", "risk_class": "high", "nonconformity": "detected", "owner": "U01", "qam": "U02",
    "events": [
        {"id": "QE-0001", "source": "complaint", "received_on": "2026-03-04", "description": "Pump stopped."},
        {"id": "QE-0002", "source": "ncr", "received_on": "2026-03-06", "description": "Latch worn on 3 units."},
    ],
    "problem_statement": "Pumps stop during infusion.",
    "containment": ["Units on hold."],
    "draft_causes": [
        {"id": "DC1", "text": "Operator error.", "source": "author"},
        {"id": "DC2", "text": "Latch spring below drawing force.", "source": "contributor"},
        {"id": "DC7", "text": "Cause unknown.", "source": "event"},
    ],
    "history": [
        {"id": "CAPA-0001", "kind": "capa", "date": "2025-01-02", "product": "Pump", "problem": "Latch wear.", "cause": "Spring."},
        {"id": "QE-0009", "kind": "complaint", "date": "2025-02-03", "product": "Pump", "problem": "Door hard to close.", "cause": None},
    ],
}
VIEW = parse_rca_view(VIEW_VALUE)


def hyp(ident="H1", basis=("QE-0002",), category="machine", kind="test", text="The latch spring is weak.", how="Measure the spring force on 10 units."):
    return {"id": ident, "text": text, "category": category, "basis_ids": list(basis),
            "verification": {"kind": kind, "how": how}}


def flag(cause="DC1", category="human_error", finding="States an operator error without why.", question="Why did the operator err?"):
    return {"cause_id": cause, "category": category, "finding": finding, "next_question": question}


GOOD = {
    "method": "both",
    "why_chain": ["Why did the pump stop? The latch opened.", "Why did the latch open? Open question."],
    "hypotheses": [hyp("H1", ("QE-0002", "DC2")), hyp("H2", ("CAPA-0001",), "method", "record")],
    "symptom_flags": [flag()],
    "summary": "Verify the latch spring first.",
    "untrusted_text_flag": False,
}


def out(**changes):
    value = copy.deepcopy(GOOD)
    value.update(copy.deepcopy(changes))
    return value


def code_of(output, view=VIEW):
    with pytest.raises(RcaOutputError) as caught:
        check_rca_output(output, view)
    return caught.value.code


@pytest.mark.req("RCA-1", "CA-b")
def test_constants():
    assert OUTPUT_KEYS == ("method", "why_chain", "hypotheses", "symptom_flags", "summary", "untrusted_text_flag")
    assert HYPOTHESIS_KEYS == ("id", "text", "category", "basis_ids", "verification")
    assert VERIFICATION_KEYS == ("kind", "how")
    assert FLAG_KEYS == ("cause_id", "category", "finding", "next_question")
    assert METHODS == ("5_whys", "ishikawa", "both")
    assert ISHIKAWA_CATEGORIES == ("people", "method", "machine", "material", "measurement", "environment")
    assert VERIFICATION_KINDS == ("test", "record", "measurement", "observation")
    assert SYMPTOM_CATEGORIES == ("human_error", "training", "supplier", "unknown", "restates_problem")
    assert (MIN_HYPOTHESES, MAX_HYPOTHESES, MAX_WHYS, MAX_TEXT_CHARS, MAX_SUMMARY_CHARS, MAX_FLAGS) == (2, 10, 7, 1000, 2000, 10)
    assert RCA_AGENT == "rca"


@pytest.mark.req("RCA-1")
def test_good_output_passes():
    check_rca_output(out(), VIEW)
    validate_rca_output(out())
    check_rca_output(out(symptom_flags=[]), VIEW)
    check_rca_output(out(untrusted_text_flag=True), VIEW)


@pytest.mark.req("RCA-1")
@pytest.mark.parametrize("output", [
    None, 1, "x", [], [GOOD], {},
    {key: value for key, value in GOOD.items() if key != "summary"},
    {**GOOD, "root_cause": "Spring."},
    out(method=None), out(method=["both"]), out(why_chain="Why?"), out(why_chain=[1]),
    out(hypotheses={"H1": hyp()}), out(hypotheses=[hyp(), "H2"]), out(symptom_flags={"DC1": flag()}),
    out(symptom_flags=[flag(), None]), out(summary=None), out(summary=["x"]),
])
def test_malformed_output_is_schema(output):
    assert code_of(output) == "schema"
    with pytest.raises(RcaOutputError):
        validate_rca_output(output)


@pytest.mark.req("RCA-1")
@pytest.mark.parametrize("value", [0, 1, "false", None])
def test_untrusted_flag_must_be_a_bool(value):
    assert code_of(out(untrusted_text_flag=value)) == "schema"


@pytest.mark.req("RCA-1")
@pytest.mark.parametrize("method", METHODS)
def test_every_method_accepted(method):
    whys = [] if method == "ishikawa" else ["Why? Open."]
    check_rca_output(out(method=method, why_chain=whys), VIEW)


@pytest.mark.req("RCA-1")
@pytest.mark.parametrize("method", ["5 whys", "5-whys", "Ishikawa", "BOTH", "8d", ""])
def test_method_near_misses_refused(method):
    assert code_of(out(method=method)) == "schema"


@pytest.mark.req("RCA-1")
@pytest.mark.parametrize("category", ISHIKAWA_CATEGORIES)
def test_every_ishikawa_category_accepted(category):
    check_rca_output(out(hypotheses=[hyp("H1", category=category), hyp("H2", ("DC2",), category=category)]), VIEW)


@pytest.mark.req("RCA-1")
@pytest.mark.parametrize("category", ["Machine", "machines", "man", "measure", "env", ""])
def test_ishikawa_near_misses_refused(category):
    assert code_of(out(hypotheses=[hyp("H1"), hyp("H2", ("DC2",), category=category)])) == "schema"


@pytest.mark.req("RCA-1")
@pytest.mark.parametrize("kind", VERIFICATION_KINDS)
def test_every_verification_kind_accepted(kind):
    check_rca_output(out(hypotheses=[hyp("H1", kind=kind), hyp("H2", ("DC2",), kind=kind)]), VIEW)


@pytest.mark.req("RCA-1")
@pytest.mark.parametrize("kind", ["Test", "tests", "inspection", "evidence", ""])
def test_verification_kind_near_misses_refused(kind):
    assert code_of(out(hypotheses=[hyp("H1"), hyp("H2", ("DC2",), kind=kind)])) == "schema"


@pytest.mark.req("CA-b")
@pytest.mark.parametrize("category", SYMPTOM_CATEGORIES)
def test_every_symptom_category_accepted(category):
    check_rca_output(out(symptom_flags=[flag("DC1", category)]), VIEW)


@pytest.mark.req("CA-b")
@pytest.mark.parametrize("category", ["human error", "Human_error", "operator_error", "restates", "unknown_cause", ""])
def test_symptom_category_near_misses_refused(category):
    assert code_of(out(symptom_flags=[flag("DC7", "unknown"), flag("DC1", category)])) == "schema"


@pytest.mark.req("RCA-1")
def test_hypothesis_count_edges():
    many = [hyp(f"H{n}", ("QE-0002",)) for n in range(1, 12)]
    assert code_of(out(hypotheses=many[:MIN_HYPOTHESES - 1])) == "schema"
    check_rca_output(out(hypotheses=many[:MIN_HYPOTHESES]), VIEW)
    check_rca_output(out(hypotheses=many[:MAX_HYPOTHESES]), VIEW)
    assert code_of(out(hypotheses=many[:MAX_HYPOTHESES + 1])) == "schema"
    assert code_of(out(hypotheses=[])) == "schema"


@pytest.mark.req("RCA-1")
def test_why_chain_count_edges():
    check_rca_output(out(why_chain=["Why?"] * MAX_WHYS), VIEW)
    assert code_of(out(why_chain=["Why?"] * (MAX_WHYS + 1))) == "schema"
    check_rca_output(out(why_chain=["Why?"]), VIEW)


@pytest.mark.req("CA-b")
def test_flag_count_edges():
    causes = [{"id": f"DC{n}", "text": "Operator error.", "source": "author"} for n in range(1, 11)]
    view = parse_rca_view({**copy.deepcopy(VIEW_VALUE), "draft_causes": causes})
    flags = [flag(f"DC{n}") for n in range(1, 11)]
    check_rca_output(out(symptom_flags=flags[:MAX_FLAGS]), view)
    assert code_of(out(symptom_flags=flags + [flag("DC1")]), view) == "schema"


@pytest.mark.req("RCA-1")
@pytest.mark.parametrize("where", ["text", "how", "why", "finding", "question"])
def test_text_length_edges(where):
    def build(text):
        if where == "text":
            return out(hypotheses=[hyp("H1"), hyp("H2", ("DC2",), text=text)])
        if where == "how":
            return out(hypotheses=[hyp("H1"), hyp("H2", ("DC2",), how=text)])
        if where == "why":
            return out(why_chain=["Why?", text])
        if where == "finding":
            return out(symptom_flags=[flag("DC7", "unknown"), flag("DC1", finding=text)])
        return out(symptom_flags=[flag("DC7", "unknown"), flag("DC1", question=text)])
    check_rca_output(build("x" * MAX_TEXT_CHARS), VIEW)
    check_rca_output(build("x"), VIEW)
    assert code_of(build("x" * (MAX_TEXT_CHARS + 1))) == "schema"
    assert code_of(build("")) == "schema"
    assert code_of(build(" \n\t ")) == "schema"
    assert code_of(build(None)) == "schema"


@pytest.mark.req("RCA-1")
def test_summary_length_edges():
    check_rca_output(out(summary="s" * MAX_SUMMARY_CHARS), VIEW)
    assert code_of(out(summary="s" * (MAX_SUMMARY_CHARS + 1))) == "schema"
    assert code_of(out(summary="   ")) == "schema"


@pytest.mark.req("RCA-1")
@pytest.mark.parametrize("ident,ok", [("H1", True), ("H0", True), ("H99", True), ("H100", False), ("h1", False),
                                      ("H", False), ("H1 ", False), ("HX", False), ("1", False)])
def test_hypothesis_id_pattern(ident, ok):
    output = out(hypotheses=[hyp("H5"), hyp(ident, ("DC2",))])
    if ok:
        check_rca_output(output, VIEW)
    else:
        assert code_of(output) == "schema"


@pytest.mark.req("RCA-1")
@pytest.mark.parametrize("bad", [
    lambda h: h.pop("verification"),
    lambda h: h.update(extra=1),
    lambda h: h.update(basis_ids=[]),
    lambda h: h.update(basis_ids="QE-0002"),
    lambda h: h.update(basis_ids=["QE-0002", 2]),
    lambda h: h.update(verification={"kind": "test"}),
    lambda h: h.update(verification={"kind": "test", "how": "x", "result": "y"}),
    lambda h: h.update(verification=["test", "x"]),
    lambda h: h.update(id=1),
    lambda h: h.update(category=["machine"]),
])
def test_bad_later_hypothesis_is_schema(bad):
    second = hyp("H2", ("DC2",))
    bad(second)
    assert code_of(out(hypotheses=[hyp("H1"), second])) == "schema"


@pytest.mark.req("CA-b")
@pytest.mark.parametrize("bad", [
    lambda f: f.pop("next_question"),
    lambda f: f.update(extra=1),
    lambda f: f.update(cause_id=1),
    lambda f: f.update(category=None),
])
def test_bad_later_flag_is_schema(bad):
    second = flag("DC1")
    bad(second)
    assert code_of(out(symptom_flags=[flag("DC7", "unknown"), second])) == "schema"


@pytest.mark.req("RCA-1")
def test_method_mismatch():
    assert code_of(out(method="5_whys", why_chain=[])) == "method_mismatch"
    assert code_of(out(method="both", why_chain=[])) == "method_mismatch"
    assert code_of(out(method="ishikawa", why_chain=["Why?"])) == "method_mismatch"
    check_rca_output(out(method="ishikawa", why_chain=[]), VIEW)


@pytest.mark.req("RCA-1")
def test_duplicate_ids():
    assert code_of(out(hypotheses=[hyp("H1"), hyp("H1", ("DC2",))])) == "duplicate_id"
    assert code_of(out(hypotheses=[hyp("H1"), hyp("H2", ("DC2", "QE-0001", "DC2"))])) == "duplicate_id"
    check_rca_output(out(hypotheses=[hyp("H1", ("DC2",)), hyp("H2", ("DC2",))]), VIEW)


@pytest.mark.req("RCA-1")
@pytest.mark.parametrize("ident", ["QE-0001", "QE-0002", "DC1", "DC2", "DC7", "CAPA-0001", "QE-0009"])
def test_every_kind_of_view_id_is_a_basis(ident):
    check_rca_output(out(hypotheses=[hyp("H1"), hyp("H2", (ident,))]), VIEW)


@pytest.mark.req("RCA-1")
@pytest.mark.parametrize("ident", ["CAPA-0101", "QE-0003", "DC3", "dc1", "QE-0002 ", "CAPA-0002", "H1", ""])
def test_unknown_basis_in_a_later_hypothesis(ident):
    assert code_of(out(hypotheses=[hyp("H1"), hyp("H2", ("DC2", ident))])) == "unknown_basis"


@pytest.mark.req("CA-b")
@pytest.mark.parametrize("ident", ["QE-0001", "CAPA-0001", "QE-0009", "DC3", "CAPA-0101", "dc1", ""])
def test_flag_must_name_a_draft_cause(ident):
    assert code_of(out(symptom_flags=[flag("DC7", "unknown"), flag(ident)])) == "unknown_cause"


@pytest.mark.req("CA-b")
def test_duplicate_flag():
    assert code_of(out(symptom_flags=[flag("DC1"), flag("DC7", "unknown"), flag("DC1", "training")])) == "duplicate_flag"
    check_rca_output(out(symptom_flags=[flag("DC1"), flag("DC7", "unknown"), flag("DC2", "restates_problem")]), VIEW)


@pytest.mark.req("RCA-1")
def test_checks_run_in_order():
    # schema before every other check
    assert code_of(out(method="ishikawa", summary="", hypotheses=[hyp("H1", ("X",)), hyp("H1", ("X",))])) == "schema"
    # method_mismatch before duplicate_id, unknown_basis, unknown_cause, duplicate_flag
    both = out(method="ishikawa", hypotheses=[hyp("H1", ("X",)), hyp("H1", ("X",))], symptom_flags=[flag("X"), flag("X")])
    assert code_of(both) == "method_mismatch"
    # duplicate_id (in a later hypothesis) before unknown_basis (in the first)
    assert code_of(out(hypotheses=[hyp("H1", ("X",)), hyp("H2", ("DC2", "DC2"))])) == "duplicate_id"
    # unknown_basis before unknown_cause and duplicate_flag
    assert code_of(out(hypotheses=[hyp("H1"), hyp("H2", ("X",))], symptom_flags=[flag("Y"), flag("Y")])) == "unknown_basis"
    # unknown_cause (in a later flag) before duplicate_flag (in the first two)
    assert code_of(out(symptom_flags=[flag("DC1"), flag("DC1"), flag("Y")])) == "unknown_cause"


@pytest.mark.req("RCA-1")
def test_validate_runs_check_one_only():
    validate_rca_output(out(method="ishikawa"))
    validate_rca_output(out(hypotheses=[hyp("H1", ("X",)), hyp("H1", ("X",))], symptom_flags=[flag("Y"), flag("Y")]))


@pytest.mark.req("RCA-1")
def test_check_does_not_change_its_inputs():
    output = out()
    before = copy.deepcopy(output)
    check_rca_output(output, VIEW)
    assert output == before and VIEW.json() == VIEW_VALUE


def runner_for(answer):
    config = AgentConfig(RCA_AGENT, "claude-opus-5-5", "1", hashlib.sha256(b"Prompt.\n").hexdigest(), 16000, "Prompt.\n")
    trail = AuditTrail()
    runner = AgentRunner({RCA_AGENT: config}, FakeBackend({RCA_AGENT: answer}), trail,
                         lambda: datetime(2026, 12, 1, tzinfo=timezone.utc), {RCA_AGENT: validate_rca_output},
                         context_validators={RCA_AGENT: check_rca_against_input})
    return runner, trail


@pytest.mark.req("RCA-1", "CA-b")
@pytest.mark.parametrize("answer", [
    json.dumps(out(summary="")),
    json.dumps(out(method="ishikawa")),
    json.dumps(out(hypotheses=[hyp("H1"), hyp("H1", ("DC2",))])),
    json.dumps(out(hypotheses=[hyp("H1"), hyp("H2", ("QE-0404",))])),
    json.dumps(out(symptom_flags=[flag("QE-0001")])),
    json.dumps(out(symptom_flags=[flag("DC1"), flag("DC1")])),
    "not json",
])
def test_refused_answer_leaves_one_trail_entry_and_no_proposal(answer):
    runner, trail = runner_for(answer)
    with pytest.raises(AgentRunError) as caught:
        runner.run_agent(RCA_AGENT, build_rca_input(VIEW))
    assert caught.value.code == "invalid_output"
    assert len(trail.entries) == 1
    assert trail.entries[0].action == "agent_output_rejected"


@pytest.mark.req("RCA-1")
def test_accepted_answer_is_one_proposal_entry():
    runner, trail = runner_for(json.dumps(out()))
    proposal = runner.run_agent(RCA_AGENT, build_rca_input(VIEW))
    assert dict(proposal.output) == out()
    assert [entry.action for entry in trail.entries] == ["agent_proposal"]
