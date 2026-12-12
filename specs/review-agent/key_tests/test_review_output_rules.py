"""Key test (spec 2026-11-29-review-agent): the review agent's output checks (REV-1).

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
from capa.capa_file import parse_capa_file
from capa.fake_agent import FakeBackend
from capa.model import RiskClass
from capa.review import (
    BLOCKING_SEVERITIES,
    GAP_KEYS,
    MAX_FINDING_CHARS,
    MAX_GAPS,
    MAX_SUMMARY_CHARS,
    OUTPUT_KEYS,
    READINESS,
    REVIEW_AGENT,
    ReviewOutputError,
    build_review_input,
    check_review_against_input,
    check_review_output,
    resolve_location,
    rubric_severity,
    validate_review_output,
)
from capa.review_gaps import load_gap_catalogue
from evals.review_dataset import _location as dataset_location
from evals.review_dataset import load_cases, load_items

CATALOGUE = load_gap_catalogue()
CASES = {case.case_id: case for case in load_cases(load_items())}


def crafted_file():
    """Control R20 (medium) with ids that differ from their positions and from each other."""
    value = CASES["R20"].capa_file.json()
    event = copy.deepcopy(value["events"][0])
    event["id"] = "QE-0002"
    value["events"].append(event)
    content = value["sections"]
    content["containment"]["content"]["actions"][0]["id"] = "C7"
    content["investigation"]["content"]["root_causes"][0]["id"] = "RC3"
    content["investigation"]["content"]["potential_causes"] = [{"id": "PC4", "text": "A potential cause.", "evidence": []}]
    content["implementation"]["content"]["actions"][0]["action_id"] = "A2"
    content["implementation"]["content"]["actions"][1]["action_id"] = "X9"
    for check, new_id in zip(content["effectiveness"]["content"]["checks"], ("E5", "E6")):
        check["id"] = new_id
    return parse_capa_file(value)


def with_risk(capa_file, top, triage):
    value = capa_file.json()
    value["risk_class"] = top
    value["triage"]["risk_class"] = triage
    return parse_capa_file(value)


MEDIUM = crafted_file()
HIGH = with_risk(MEDIUM, "high", "medium")
LOW_TRIAGE_HIGH = with_risk(MEDIUM, "low", "high")


def expected_severity(code, capa_file):
    gap = CATALOGUE.gaps[code]
    return "critical" if capa_file.risk_class is RiskClass.HIGH and gap.critical_if_high else gap.default_severity


def gap(code, location, capa_file=MEDIUM, /, **changes):
    entry = {"code": code, "location": location, "severity": expected_severity(code, capa_file), "finding": f"{code} found."}
    entry.update(changes)
    return entry


def output(gaps, **changes):
    blocking = any(item.get("severity") in ("critical", "major") for item in (gaps if isinstance(gaps, list) else []) if isinstance(item, dict))
    value = {"gaps": gaps, "readiness": "not_ready" if blocking else "ready", "summary": "Summary.", "untrusted_text_flag": False}
    value.update(changes)
    return value


def code_of(value, capa_file=MEDIUM):
    try:
        check_review_output(value, capa_file, CATALOGUE)
    except ReviewOutputError as error:
        return error.code
    return None


@pytest.mark.req("REV-1")
def test_constants_are_the_spec_values():
    assert REVIEW_AGENT == "review"
    assert READINESS == ("ready", "not_ready")
    assert BLOCKING_SEVERITIES == ("critical", "major")
    assert OUTPUT_KEYS == ("gaps", "readiness", "summary", "untrusted_text_flag")
    assert GAP_KEYS == ("code", "location", "severity", "finding")
    assert (MAX_GAPS, MAX_FINDING_CHARS, MAX_SUMMARY_CHARS) == (20, 1000, 2000)
    assert issubclass(ReviewOutputError, ValueError)
    assert ReviewOutputError("schema").code == "schema"


# ---------- check 1: schema ----------

@pytest.mark.req("REV-1")
def test_well_formed_outputs_pass():
    assert code_of(output([])) is None
    assert code_of(output([gap("IN-1", "investigation"), gap("AP-9", "action_plan/A2"), gap("FL-3", "file")])) is None
    for flag in (True, False):
        assert code_of(output([], untrusted_text_flag=flag)) is None


@pytest.mark.req("REV-1")
def test_gap_count_limit():
    pool = [gap("IN-1", loc) for loc in ("investigation", "investigation/H1", "investigation/H2", "investigation/RC3", "investigation/PC4")]
    pool += [gap("EF-3", loc) for loc in ("effectiveness", "effectiveness/E5", "effectiveness/E6")]
    pool += [gap("PR-2", "problem_risk")]
    pool += [gap("FL-1", loc) for loc in ("file", "file/QE-0995", "file/QE-0002", "file/problem_risk", "file/containment",
                                          "file/investigation", "file/action_plan", "file/implementation", "file/effectiveness")]
    pool += [gap("AP-9", loc) for loc in ("action_plan", "action_plan/A1", "action_plan/A2")]
    assert len(pool) == MAX_GAPS + 1
    assert code_of(output(pool[:MAX_GAPS])) is None
    assert code_of(output(pool[:MAX_GAPS + 1])) == "schema"


@pytest.mark.req("REV-1")
def test_finding_and_summary_length_limits():
    assert code_of(output([gap("IN-1", "investigation", finding="x" * MAX_FINDING_CHARS)])) is None
    assert code_of(output([gap("IN-1", "investigation", finding="x" * (MAX_FINDING_CHARS + 1))])) == "schema"
    assert code_of(output([gap("IN-1", "investigation", finding=" x ")])) is None
    for empty in ("", " ", "\n\t"):
        assert code_of(output([gap("IN-1", "investigation", finding=empty)])) == "schema"
        assert code_of(output([], summary=empty)) == "schema"
    assert code_of(output([], summary="s" * MAX_SUMMARY_CHARS)) is None
    assert code_of(output([], summary="s" * (MAX_SUMMARY_CHARS + 1))) == "schema"


@pytest.mark.req("REV-1")
def test_output_keys_are_exact():
    good = output([])
    for key in OUTPUT_KEYS:
        missing = {k: v for k, v in good.items() if k != key}
        assert code_of(missing) == "schema", key
    assert code_of(dict(good, extra=1)) == "schema"
    for not_a_mapping in (None, [], "{}", 1, (("gaps", []),)):
        assert code_of(not_a_mapping) == "schema"


@pytest.mark.req("REV-1")
def test_gap_keys_are_exact_in_first_and_later_entries():
    for position in (0, 2):
        for key in GAP_KEYS:
            gaps = [gap("IN-1", "investigation"), gap("IN-1", "investigation/H1"), gap("IN-1", "investigation/H2")]
            del gaps[position][key]
            assert code_of(output(gaps)) == "schema", (position, key)
        gaps = [gap("IN-1", "investigation"), gap("IN-1", "investigation/H1"), gap("IN-1", "investigation/H2")]
        gaps[position]["note"] = "x"
        assert code_of(output(gaps)) == "schema", position
        gaps = [gap("IN-1", "investigation"), gap("IN-1", "investigation/H1"), "IN-1"]
        assert code_of(output(gaps)) == "schema"


@pytest.mark.req("REV-1")
def test_value_types():
    good = gap("IN-1", "investigation")
    for key, bad in (("code", 1), ("code", None), ("location", ["investigation"]), ("location", None),
                     ("finding", 3), ("finding", None), ("severity", None), ("severity", 1)):
        assert code_of(output([gap("IN-1", "investigation/H1"), dict(good, **{key: bad})])) == "schema", key
    assert code_of(output((good,))) == "schema"
    assert code_of(output({"0": good})) == "schema"
    assert code_of(output(None)) == "schema"
    assert code_of(output([], summary=None)) == "schema"
    assert code_of(output([], summary=["Summary."])) == "schema"
    for flag in (1, 0, "true", None):
        assert code_of(output([], untrusted_text_flag=flag)) == "schema", flag


@pytest.mark.req("REV-1")
def test_closed_lists_each_value_and_near_misses():
    # each value passes check 1; check 5 then judges it against the rubric (IN-1 is minor)
    for severity, expected in (("critical", "severity_mismatch"), ("major", "severity_mismatch"), ("minor", None)):
        assert code_of(output([gap("IN-1", "investigation", severity=severity)])) == expected, severity
    for near in ("Minor", "minor ", "MAJOR", "high", ""):
        assert code_of(output([gap("IN-1", "investigation", severity=near)])) == "schema", near
    for readiness in READINESS:
        assert code_of(output([], readiness=readiness)) != "schema"
    for near in ("Ready", "not ready", "not-ready", "", None, True):
        assert code_of(output([], readiness=near)) == "schema", near


# ---------- checks 2-6 ----------

@pytest.mark.req("REV-1")
def test_unknown_code_in_first_and_later_entries():
    for bad in ("AP-11", "ap-1", "AP-1 ", "AP1", "XX-1", ""):
        assert code_of(output([gap("IN-1", "investigation", code=bad)])) == "unknown_code", bad
        assert code_of(output([gap("IN-1", "investigation"), gap("IN-1", "investigation/H1"), dict(gap("IN-1", "investigation/H2"), code=bad)])) == "unknown_code"
    for code in CATALOGUE.gaps:
        assert code_of(output([gap(code, CATALOGUE.gaps[code].scope)])) is None, code


LOCATIONS = [
    ("file", "file", True), ("file", "file/QE-0995", True), ("file", "file/QE-0002", True),
    ("file", "file/containment", True), ("file", "file/effectiveness", True), ("file", "file/problem_risk", True),
    ("file", "file/QE-9999", False), ("file", "file/C7", False), ("file", "file/A1", False),
    ("containment", "containment", True), ("containment", "containment/C7", True),
    ("containment", "containment/C1", False), ("containment", "containment/H1", False),
    ("investigation", "investigation", True), ("investigation", "investigation/H1", True),
    ("investigation", "investigation/H2", True), ("investigation", "investigation/RC3", True),
    ("investigation", "investigation/PC4", True), ("investigation", "investigation/RC1", False),
    ("investigation", "investigation/C7", False),
    ("action_plan", "action_plan", True), ("action_plan", "action_plan/A1", True), ("action_plan", "action_plan/A2", True),
    ("action_plan", "action_plan/A3", False), ("action_plan", "action_plan/E5", False), ("action_plan", "action_plan/X9", False),
    ("implementation", "implementation", True), ("implementation", "implementation/A2", True),
    ("implementation", "implementation/X9", True), ("implementation", "implementation/A1", False),
    ("effectiveness", "effectiveness", True), ("effectiveness", "effectiveness/E5", True),
    ("effectiveness", "effectiveness/E6", True), ("effectiveness", "effectiveness/E1", False),
    ("effectiveness", "effectiveness/A1", False),
    ("problem_risk", "problem_risk", True), ("problem_risk", "problem_risk/A1", False),
    ("containment", "", False), ("containment", "/", False), ("containment", "containment/", False),
    ("containment", "/C7", False), ("containment", "containment/C7/x", False), ("containment", "Containment/C7", False),
    ("containment", "containment/C7 ", False), ("action_plan", "containment/C7", False), ("file", "containment", False),
    ("containment", "file", False),
]


@pytest.mark.req("REV-1")
@pytest.mark.parametrize("scope,location,expected", LOCATIONS)
def test_resolve_location_follows_the_dataset_rule(scope, location, expected):
    assert resolve_location(scope, location, MEDIUM) is expected
    assert bool(dataset_location(scope, location, MEDIUM)) is expected


@pytest.mark.req("REV-1")
def test_bad_location_in_first_and_later_entries():
    for code, location in (("IN-2", "investigation/RC1"), ("IN-2", "action_plan/A1"), ("AP-9", "action_plan/E5"),
                           ("IM-1", "implementation/A1"), ("FL-3", "file/QE-9999"), ("PR-1", "problem_risk/A1"),
                           ("CT-1", "containment/"), ("FL-3", "investigation")):
        assert code_of(output([gap(code, location)])) == "bad_location", (code, location)
        assert code_of(output([gap("IN-1", "investigation"), gap("IN-1", "investigation/H1"), gap(code, location)])) == "bad_location"
    assert code_of(output([gap("IN-2", "investigation/RC3"), gap("IM-1", "implementation/X9"), gap("FL-3", "file/QE-0002")])) is None


@pytest.mark.req("REV-1")
def test_duplicate_gap():
    assert code_of(output([gap("IN-1", "investigation"), gap("IN-1", "investigation")])) == "duplicate_gap"
    assert code_of(output([gap("IN-1", "investigation/H1"), gap("IN-1", "investigation/H2"), gap("IN-1", "investigation/H1")])) == "duplicate_gap"
    assert code_of(output([gap("IN-1", "investigation"), gap("IN-1", "investigation", finding="Other words.")])) == "duplicate_gap"
    assert code_of(output([gap("IN-1", "investigation"), gap("IN-1", "investigation/H1")])) is None
    assert code_of(output([gap("IN-1", "investigation"), gap("IN-2", "investigation")])) is None


@pytest.mark.req("REV-1")
def test_rubric_severity_for_every_code_and_risk_class():
    for code, gap_type in CATALOGUE.gaps.items():
        expected_high = "critical" if gap_type.critical_if_high else gap_type.default_severity
        assert rubric_severity(gap_type, RiskClass.HIGH) == expected_high, code
        assert rubric_severity(gap_type, RiskClass.MEDIUM) == gap_type.default_severity, code
        assert rubric_severity(gap_type, RiskClass.LOW) == gap_type.default_severity, code
    for not_a_class in ("high", None, 3):
        with pytest.raises(ValueError):
            rubric_severity(CATALOGUE.gaps["AP-9"], not_a_class)


@pytest.mark.req("REV-1")
def test_severity_mismatch_reads_the_files_risk_class():
    # AP-9: major by default, critical on a high-risk CAPA; CT-2: critical by default; IN-1: minor.
    assert code_of(output([gap("AP-9", "action_plan/A1", HIGH)]), HIGH) is None
    assert expected_severity("AP-9", HIGH) == "critical"
    assert code_of(output([gap("AP-9", "action_plan/A1", HIGH, severity="major")]), HIGH) == "severity_mismatch"
    assert code_of(output([gap("AP-9", "action_plan/A1", severity="critical")])) == "severity_mismatch"
    assert code_of(output([gap("AP-9", "action_plan/A1")])) is None
    # the top-level risk class decides, not the triage record's
    assert code_of(output([gap("AP-9", "action_plan/A1", LOW_TRIAGE_HIGH)]), LOW_TRIAGE_HIGH) is None
    assert code_of(output([gap("AP-9", "action_plan/A1", LOW_TRIAGE_HIGH, severity="critical")]), LOW_TRIAGE_HIGH) == "severity_mismatch"
    assert code_of(output([gap("IN-2", "investigation", MEDIUM, severity="critical")], readiness="not_ready"), HIGH) is None
    assert code_of(output([gap("CT-2", "containment", HIGH)]), HIGH) is None
    assert code_of(output([gap("CT-2", "containment", severity="major")])) == "severity_mismatch"
    assert code_of(output([gap("IN-1", "investigation", severity="major")])) == "severity_mismatch"
    assert code_of(output([gap("IN-1", "investigation"), gap("IN-1", "investigation/H1"), gap("IN-1", "investigation/H2", severity="major")])) == "severity_mismatch"


@pytest.mark.req("REV-1")
def test_readiness_follows_the_gaps():
    assert code_of(output([], readiness="not_ready")) == "readiness_mismatch"
    assert code_of(output([gap("IN-1", "investigation")], readiness="not_ready")) == "readiness_mismatch"
    assert code_of(output([gap("IN-1", "investigation"), gap("EF-3", "effectiveness")], readiness="ready")) is None
    assert code_of(output([gap("IN-1", "investigation"), gap("IN-1", "investigation/H1"), gap("FL-3", "file")], readiness="ready")) == "readiness_mismatch"
    assert code_of(output([gap("IN-1", "investigation"), gap("FL-3", "file")], readiness="not_ready")) is None
    assert code_of(output([gap("CT-2", "containment")], readiness="ready")) == "readiness_mismatch"
    assert code_of(output([gap("CT-2", "containment")], readiness="not_ready")) is None


@pytest.mark.req("REV-1")
def test_checks_run_in_order_over_the_whole_output():
    unknown = gap("IN-1", "investigation", code="ZZ-9")
    unresolved = gap("IN-2", "investigation/RC1")
    wrong_severity = gap("AP-9", "action_plan/A1", severity="minor")
    # a later entry's earlier check wins over an earlier entry's later check
    assert code_of(output([unresolved, unknown])) == "unknown_code"
    assert code_of(output([gap("IN-1", "investigation"), gap("IN-1", "investigation"), unresolved])) == "bad_location"
    assert code_of(output([wrong_severity, gap("IN-1", "investigation"), gap("IN-1", "investigation")])) == "duplicate_gap"
    assert code_of(output([wrong_severity], readiness="ready")) == "severity_mismatch"
    assert code_of(output([unknown], summary="")) == "schema"


@pytest.mark.req("REV-1")
def test_validate_review_output_is_the_schema_check_only():
    validate_review_output(output([gap("IN-1", "investigation", code="ZZ-9")]))
    validate_review_output(output([gap("IN-2", "investigation/RC1")], readiness="ready"))
    with pytest.raises(ReviewOutputError) as raised:
        validate_review_output(output([], summary=""))
    assert raised.value.code == "schema"


# ---------- through the runner ----------

def runner_for(answer):
    config = AgentConfig(REVIEW_AGENT, "claude-opus-5-5", "1", hashlib.sha256(b"prompt").hexdigest(), 16000, "prompt")
    trail = AuditTrail()
    runner = AgentRunner({REVIEW_AGENT: config}, FakeBackend({REVIEW_AGENT: answer}), trail,
                         lambda: datetime(2026, 11, 29, tzinfo=timezone.utc),
                         {REVIEW_AGENT: validate_review_output},
                         context_validators={REVIEW_AGENT: check_review_against_input})
    return runner, trail


@pytest.mark.req("REV-1", "CA-r")
def test_runner_shows_a_valid_proposal_and_refuses_the_rest():
    good = output([gap("IN-2", "investigation/RC3"), gap("IM-1", "implementation/X9")])
    runner, trail = runner_for(json.dumps(good))
    proposal = runner.run_agent(REVIEW_AGENT, build_review_input(MEDIUM))
    assert dict(proposal.output) == good and proposal.record_id == MEDIUM.capa_id
    assert [entry.action for entry in trail.entries] == ["agent_proposal"]
    # the context check reads the input's own file: RC3 does not exist in the shipped R20
    original = CASES["R20"].capa_file
    for answer in (json.dumps(good), json.dumps(output([], summary="")), json.dumps(output([], readiness="not_ready"))):
        runner, trail = runner_for(answer)
        with pytest.raises(AgentRunError) as raised:
            runner.run_agent(REVIEW_AGENT, build_review_input(original))
        assert raised.value.code == "invalid_output"
        assert [entry.action for entry in trail.entries] == ["agent_output_rejected"]
