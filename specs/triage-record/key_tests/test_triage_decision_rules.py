"""Key tests: the rules of a signed triage decision (triage-record spec, Change step 2; RISK-1,
RISK-2, CA-c).

`check_triage_decision` is called directly with parameter sets that already passed the machine's
checks of the old set; each refusal is reached from an input that gives only that code. The
expected classes are written out by hand from SOP §6.1.1-§6.3 (rev 0.14), not computed.
"""

from __future__ import annotations

import re
from dataclasses import fields
from datetime import date
from pathlib import Path

import pytest

import capa.triage
import capa.triage_decision as td
from capa.model import RiskClass, TriageScores
from capa.triage_decision import (
    JUDGEMENT_PARAMS, RULES_0_14_FROM, SCORE_VALUES, TriageDecisionError, check_triage_decision,
)

REPO = Path(__file__).resolve().parents[2]
NEW = date(2026, 12, 6)
OLD = date(2026, 12, 5)
LOW, MEDIUM, HIGH = RiskClass.LOW, RiskClass.MEDIUM, RiskClass.HIGH
TRIAGES = ("triage_no_action", "triage_correction_only", "triage_duplicate", "triage_open_capa")
SOURCES = ("complaint", "ncr", "audit_finding", "maude_report", "trend_signal")


def old(transition="triage_open_capa", risk=LOW):
    params = {"risk_class": risk, "rationale": "documented rationale"}
    if transition == "triage_duplicate":
        params["duplicate_of"] = "CAPA-0007"
    if transition == "triage_open_capa":
        params["owner_id"] = "owner"
    return params


def new(transition="triage_open_capa", risk=LOW, potential="1", exposure="released", occurrence="1",
        direct=False, repeat=False):
    params = old(transition, risk)
    params.update(potential_severity=potential, exposure=exposure, occurrence=occurrence,
                  direct_process=direct, repeat_finding=repeat)
    return params


def refused(source, transition, params, signed_on=NEW):
    with pytest.raises(TriageDecisionError) as caught:
        check_triage_decision(source, transition, params, signed_on)
    return caught.value.code


# --- names, single source of truth, the cut date ----------------------------------------------

@pytest.mark.req("RISK-1")
def test_scoring_functions_are_the_triage_agents_own():
    assert td.counted_severity is capa.triage.counted_severity
    assert td.risk_class_v2 is capa.triage.risk_class_v2
    assert td.EXPOSURES is capa.triage.EXPOSURES
    assert SCORE_VALUES == ("1", "2", "3", "4", "5")
    assert JUDGEMENT_PARAMS == ("potential_severity", "exposure", "occurrence", "direct_process", "repeat_finding")
    assert issubclass(TriageDecisionError, ValueError)
    assert TriageDecisionError("risk_class_mismatch").code == "risk_class_mismatch"


@pytest.mark.req("RISK-2")
def test_the_cut_date_is_the_date_of_the_0_14_row_in_sop_section_15():
    text = (REPO / "sop" / "SOP-CAPA-001.md").read_text(encoding="utf-8")
    history = text[text.index("## 15. Revision history"):]
    rows = re.findall(r"^\| 0\.14 \| (\d{4}-\d{2}-\d{2}) \|", history, re.MULTILINE)
    assert len(rows) == 1
    assert type(RULES_0_14_FROM) is date
    assert RULES_0_14_FROM == date.fromisoformat(rows[0]) == date(2026, 12, 6)


@pytest.mark.req("RISK-1")
def test_triage_scores_record_shape():
    assert [item.name for item in fields(TriageScores)] == [
        "rules", "potential_severity", "exposure", "counted_severity", "occurrence",
        "direct_process", "repeat_finding",
    ]
    scores = TriageScores("0.14", 5, "unclear", 5, 2, True, False)
    with pytest.raises(Exception):
        scores.rules = "0.13"  # type: ignore[misc]


# --- the derivation: matrix edges, floors, counted severity -----------------------------------

MATRIX = (
    # source, potential, exposure, occurrence, direct, expected class
    ("complaint", "1", "released", "4", False, LOW),       # S x O = 4, the last low
    ("complaint", "1", "released", "5", False, MEDIUM),    # S x O = 5, the first medium
    ("complaint", "2", "released", "2", False, LOW),       # 4
    ("complaint", "2", "released", "3", False, MEDIUM),    # 6
    ("complaint", "2", "released", "5", False, MEDIUM),    # 10, the largest medium below 12
    ("complaint", "3", "released", "3", False, MEDIUM),    # 9
    ("complaint", "3", "released", "4", False, HIGH),      # 12, the first high
    ("complaint", "3", "released", "5", False, HIGH),      # 15
    ("complaint", "3", "released", "1", False, LOW),       # S 3 at O 1: 3
    ("complaint", "4", "released", "1", False, HIGH),      # S 4 at O 1: high whatever O
    ("complaint", "5", "released", "1", False, HIGH),
    ("ncr", "4", "unclear", "1", False, HIGH),             # unclear counts the potential: no floor needed
    ("maude_report", "4", "released", "1", False, HIGH),
    # contained floor
    ("ncr", "4", "contained", "2", False, MEDIUM),         # counted 2, S x O 4 low, the floor lifts it
    ("ncr", "3", "contained", "2", False, LOW),            # counted 2, S x O 4, potential 3: no floor
    ("ncr", "5", "contained", "1", False, MEDIUM),         # counted 2, S x O 2, floor
    ("ncr", "4", "contained", "3", False, MEDIUM),         # counted 2, S x O 6, matrix
    ("ncr", "5", "contained", "5", False, MEDIUM),         # counted 2, S x O 10: contained is never high
    ("trend_signal", "4", "contained", "1", False, MEDIUM),
    ("audit_finding", "4", "contained", "2", False, MEDIUM),
    ("ncr", "4", "unclear", "1", False, HIGH),
    # direct-process floor
    ("audit_finding", "2", "unclear", "2", True, MEDIUM),  # S x O 4 low, the floor lifts it
    ("audit_finding", "2", "unclear", "2", False, LOW),
    ("audit_finding", "1", "released", "1", True, MEDIUM),
    ("audit_finding", "1", "released", "1", False, LOW),
    ("audit_finding", "4", "unclear", "1", True, HIGH),    # the floor never lowers a high
    ("audit_finding", "3", "unclear", "4", True, HIGH),
    ("audit_finding", "2", "unclear", "3", True, MEDIUM),
)


@pytest.mark.req("RISK-1", "CA-c")
@pytest.mark.parametrize("source, potential, exposure, occurrence, direct, expected", MATRIX)
def test_the_derived_class_is_accepted_and_every_other_class_refused(source, potential, exposure, occurrence, direct, expected):
    params = new("triage_open_capa", expected, potential, exposure, occurrence, direct)
    result = check_triage_decision(source, "triage_open_capa", params, NEW)
    assert result.rules == "0.14"
    for other in (LOW, MEDIUM, HIGH):
        if other is not expected:
            wrong = new("triage_open_capa", other, potential, exposure, occurrence, direct)
            assert refused(source, "triage_open_capa", wrong) == "risk_class_mismatch", other


COUNTED = {
    # (potential, exposure): (counted severity, class at occurrence 1)
    ("1", "released"): (1, LOW), ("2", "released"): (2, LOW), ("3", "released"): (3, LOW),
    ("4", "released"): (4, HIGH), ("5", "released"): (5, HIGH),
    ("1", "unclear"): (1, LOW), ("2", "unclear"): (2, LOW), ("3", "unclear"): (3, LOW),
    ("4", "unclear"): (4, HIGH), ("5", "unclear"): (5, HIGH),
    ("1", "contained"): (1, LOW), ("2", "contained"): (1, LOW), ("3", "contained"): (2, LOW),
    ("4", "contained"): (2, MEDIUM), ("5", "contained"): (2, MEDIUM),
}


@pytest.mark.req("RISK-1")
@pytest.mark.parametrize("potential, exposure", sorted(COUNTED))
def test_counted_severity_for_each_potential_and_exposure(potential, exposure):
    counted, risk = COUNTED[(potential, exposure)]
    result = check_triage_decision("ncr", "triage_open_capa", new("triage_open_capa", risk, potential, exposure, "1"), NEW)
    assert result == TriageScores("0.14", int(potential), exposure, counted, 1, False, False)
    assert type(result.potential_severity) is int and type(result.counted_severity) is int and type(result.occurrence) is int


@pytest.mark.req("RISK-1")
def test_returned_fields_are_not_swapped():
    assert check_triage_decision("audit_finding", "triage_open_capa", new("triage_open_capa", HIGH, "5", "unclear", "2", True, False), NEW) \
        == TriageScores("0.14", 5, "unclear", 5, 2, True, False)
    assert check_triage_decision("audit_finding", "triage_duplicate", new("triage_duplicate", MEDIUM, "4", "contained", "3", False, True), NEW) \
        == TriageScores("0.14", 4, "contained", 2, 3, False, True)
    assert check_triage_decision("ncr", "triage_correction_only", new("triage_correction_only", LOW, "3", "released", "1"), NEW) \
        == TriageScores("0.14", 3, "released", 3, 1, False, False)
    assert check_triage_decision("trend_signal", "triage_no_action", new("triage_no_action", MEDIUM, "1", "unclear", "5"), NEW) \
        == TriageScores("0.14", 1, "unclear", 1, 5, False, False)


# --- the outcome rules (SOP §6.3) ------------------------------------------------------------

@pytest.mark.req("RISK-1", "CA-c")
@pytest.mark.parametrize("transition", ("triage_no_action", "triage_correction_only"))
def test_high_class_refuses_no_action_and_correction_only(transition):
    assert refused("complaint", transition, new(transition, HIGH, "4", "released", "1")) == "risk_high_requires_capa"
    assert refused("ncr", transition, new(transition, HIGH, "3", "unclear", "4")) == "risk_high_requires_capa"
    # one step below high is accepted
    assert check_triage_decision("complaint", transition, new(transition, MEDIUM, "3", "released", "3"), NEW).rules == "0.14"


@pytest.mark.req("RISK-1", "CA-c")
@pytest.mark.parametrize("transition", ("triage_duplicate", "triage_open_capa"))
def test_high_class_and_direct_repeat_accept_duplicate_and_capa(transition):
    assert check_triage_decision("complaint", transition, new(transition, HIGH, "5", "released", "1"), NEW).counted_severity == 5
    result = check_triage_decision("audit_finding", transition, new(transition, MEDIUM, "2", "unclear", "2", True, True), NEW)
    assert (result.direct_process, result.repeat_finding) == (True, True)


@pytest.mark.req("RISK-1", "CA-c")
@pytest.mark.parametrize("transition", ("triage_no_action", "triage_correction_only"))
def test_direct_and_repeated_audit_finding_refuses_no_action_and_correction_only(transition):
    assert refused("audit_finding", transition, new(transition, MEDIUM, "2", "unclear", "2", True, True)) == "direct_repeat_requires_capa"
    assert refused("audit_finding", transition, new(transition, MEDIUM, "1", "released", "1", True, True)) == "direct_repeat_requires_capa"
    # each answer alone is accepted
    assert check_triage_decision("audit_finding", transition, new(transition, MEDIUM, "2", "unclear", "2", True, False), NEW).direct_process is True
    assert check_triage_decision("audit_finding", transition, new(transition, LOW, "2", "unclear", "2", False, True), NEW).repeat_finding is True
    # a high direct-and-repeated finding is refused as high (the high rule comes first)
    assert refused("audit_finding", transition, new(transition, HIGH, "4", "unclear", "1", True, True)) == "risk_high_requires_capa"


# --- sources: exposure and audit answers -----------------------------------------------------

@pytest.mark.req("RISK-1")
@pytest.mark.parametrize("source", ("complaint", "maude_report"))
@pytest.mark.parametrize("exposure", ("contained", "unclear"))
def test_complaint_and_maude_report_must_be_released(source, exposure):
    assert refused(source, "triage_open_capa", new("triage_open_capa", LOW, "1", exposure, "1")) == "exposure_must_be_released"
    assert check_triage_decision(source, "triage_open_capa", new("triage_open_capa", LOW, "1", "released", "1"), NEW).exposure == "released"


@pytest.mark.req("RISK-1")
@pytest.mark.parametrize("source", ("ncr", "audit_finding", "trend_signal"))
@pytest.mark.parametrize("exposure", ("released", "contained", "unclear"))
def test_other_sources_take_any_exposure(source, exposure):
    assert check_triage_decision(source, "triage_correction_only", new("triage_correction_only", LOW, "2", exposure, "1"), NEW).exposure == exposure


@pytest.mark.req("RISK-1")
@pytest.mark.parametrize("source", ("complaint", "ncr", "maude_report", "trend_signal"))
@pytest.mark.parametrize("direct, repeat", ((True, False), (False, True), (True, True)))
def test_audit_answers_are_refused_for_every_other_source(source, direct, repeat):
    risk = MEDIUM if direct else LOW
    assert refused(source, "triage_open_capa", new("triage_open_capa", risk, "1", "released", "1", direct, repeat)) == "audit_answer_wrong_source"


@pytest.mark.req("RISK-1")
@pytest.mark.parametrize("source", SOURCES)
def test_no_no_is_accepted_for_every_source(source):
    result = check_triage_decision(source, "triage_open_capa", new("triage_open_capa", LOW, "1", "released", "1"), NEW)
    assert (result.direct_process, result.repeat_finding) == (False, False)


# --- the parameter set and its values --------------------------------------------------------

@pytest.mark.req("RISK-1")
@pytest.mark.parametrize("transition", TRIAGES)
@pytest.mark.parametrize("missing", JUDGEMENT_PARAMS)
def test_a_partial_judgement_set_is_invalid(transition, missing):
    params = new(transition, LOW)
    del params[missing]
    assert refused("audit_finding", transition, params) == "invalid_params"
    assert refused("audit_finding", transition, params, OLD) == "invalid_params"


@pytest.mark.req("RISK-1", "RISK-2")
@pytest.mark.parametrize("transition", TRIAGES)
def test_a_partial_old_set_is_invalid(transition):
    for missing in old(transition):
        for params in (old(transition), new(transition)):
            del params[missing]
            for signed_on in (OLD, NEW):
                assert refused("ncr", transition, params, signed_on) == "invalid_params", (missing, signed_on)
    for signed_on in (OLD, NEW):
        assert refused("ncr", transition, {}, signed_on) == "invalid_params"


@pytest.mark.req("RISK-1")
def test_wrong_sets_and_transitions_are_invalid():
    params = new("triage_open_capa", LOW)
    params["extra"] = "x"
    assert refused("ncr", "triage_open_capa", params) == "invalid_params"
    # the old set of another triage transition
    assert refused("ncr", "triage_duplicate", new("triage_open_capa", LOW)) == "invalid_params"
    assert refused("ncr", "triage_open_capa", new("triage_duplicate", LOW)) == "invalid_params"
    assert refused("ncr", "triage_no_action", new("triage_open_capa", LOW)) == "invalid_params"
    assert refused("ncr", "triage_open_capa", new("triage_no_action", LOW)) == "invalid_params"
    # not a triage transition
    for transition in ("approve_problem_risk", "correction_verified", "triage", ""):
        assert refused("ncr", transition, new("triage_no_action", LOW)) == "invalid_params", transition
        assert refused("ncr", transition, old("triage_no_action"), OLD) == "invalid_params", transition


BAD_VALUES = (
    ("potential_severity", "0"), ("potential_severity", "6"), ("potential_severity", 3),
    ("potential_severity", " 3"), ("potential_severity", "3.0"), ("potential_severity", None),
    ("potential_severity", True),
    ("occurrence", "0"), ("occurrence", "6"), ("occurrence", 1), ("occurrence", "1 "),
    ("occurrence", None), ("occurrence", ""),
    ("exposure", "Released"), ("exposure", "released "), ("exposure", ""), ("exposure", None),
    ("exposure", "contain"),
    ("direct_process", 0), ("direct_process", 1), ("direct_process", "False"), ("direct_process", None),
    ("repeat_finding", 0), ("repeat_finding", 1), ("repeat_finding", "no"), ("repeat_finding", None),
)


@pytest.mark.req("RISK-1")
@pytest.mark.parametrize("name, value", BAD_VALUES)
def test_each_bad_judgement_value_is_invalid(name, value):
    params = new("triage_open_capa", LOW, "1", "released", "1")
    params[name] = value
    assert refused("ncr", "triage_open_capa", params) == "invalid_params"


@pytest.mark.req("RISK-1")
@pytest.mark.parametrize("value", SCORE_VALUES)
def test_every_score_value_is_accepted(value):
    # potential at value, occurrence 1; then occurrence at value, potential 1
    risk = HIGH if value in ("4", "5") else LOW
    assert check_triage_decision("ncr", "triage_open_capa", new("triage_open_capa", risk, value, "unclear", "1"), NEW).potential_severity == int(value)
    risk = MEDIUM if value == "5" else LOW
    assert check_triage_decision("ncr", "triage_open_capa", new("triage_open_capa", risk, "1", "unclear", value), NEW).occurrence == int(value)


# --- the §6.5 transition by signing date (RISK-2) ---------------------------------------------

@pytest.mark.req("RISK-2")
@pytest.mark.parametrize("transition", TRIAGES)
def test_old_set_before_the_cut_and_new_set_from_it(transition):
    for signed_on in (OLD, date(2026, 11, 1), date(2025, 12, 31)):
        assert check_triage_decision("complaint", transition, old(transition, LOW), signed_on) \
            == TriageScores("0.13", None, None, None, None, None, None)
        assert refused("complaint", transition, new(transition, LOW), signed_on) == "rules_not_in_force"
    for signed_on in (NEW, date(2026, 12, 7), date(2027, 1, 1)):
        assert refused("complaint", transition, old(transition, LOW), signed_on) == "risk_scores_required"
        assert check_triage_decision("complaint", transition, new(transition, LOW), signed_on).rules == "0.14"


@pytest.mark.req("RISK-2", "CA-c")
def test_old_set_keeps_only_the_old_high_rule():
    for transition in ("triage_no_action", "triage_correction_only"):
        assert refused("complaint", transition, old(transition, HIGH), OLD) == "risk_high_requires_capa"
        assert check_triage_decision("complaint", transition, old(transition, MEDIUM), OLD).rules == "0.13"
    for transition in ("triage_duplicate", "triage_open_capa"):
        assert check_triage_decision("complaint", transition, old(transition, HIGH), OLD).rules == "0.13"
    # no 0.14 rule is applied to the old set (any class, any source)
    for source in SOURCES:
        for risk in (LOW, MEDIUM):
            assert check_triage_decision(source, "triage_correction_only", old("triage_correction_only", risk), OLD).rules == "0.13"


# --- order of the refusals: the first failing check wins ------------------------------------

@pytest.mark.req("RISK-1", "RISK-2")
def test_order_of_the_refusals():
    partial = new("triage_no_action", HIGH)
    del partial["exposure"]
    assert refused("complaint", "triage_no_action", partial) == "invalid_params"                      # 1 before 2, 7
    assert refused("complaint", "triage_no_action", old("triage_no_action", HIGH), NEW) == "risk_scores_required"  # 2 before the old high rule
    assert refused("complaint", "triage_open_capa", new("triage_open_capa", LOW, "9"), OLD) == "rules_not_in_force"  # 2 before 3
    assert refused("complaint", "triage_open_capa", new("triage_open_capa", LOW, "9", "contained")) == "invalid_params"  # 3 before 4
    assert refused("complaint", "triage_open_capa", new("triage_open_capa", MEDIUM, "1", "contained", "1", True)) == "exposure_must_be_released"  # 4 before 5
    assert refused("ncr", "triage_open_capa", new("triage_open_capa", HIGH, "1", "released", "1", True)) == "audit_answer_wrong_source"  # 5 before 6
    assert refused("complaint", "triage_no_action", new("triage_no_action", LOW, "5", "released", "1")) == "risk_class_mismatch"  # 6 before 7
    assert refused("audit_finding", "triage_no_action", new("triage_no_action", LOW, "2", "unclear", "2", True, True)) == "risk_class_mismatch"  # 6 before 7
