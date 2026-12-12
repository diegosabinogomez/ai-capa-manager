"""Key test (spec 2026-12-05-triage-agent-v2): the v2 answer rules the code enforces.

Counted severity from potential severity and exposure (PD5), the SOP §6.2 class raised to medium
for a direct-process audit finding (PD7), CAPA or duplicate for high and for a direct repeated
finding (PD8), and the answer's citations, occurrence, duplicate link and audit flags against
its own input. Each refusal code comes from an input that breaks only its rule (TRI-1, CA-c).

Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import copy
from dataclasses import fields
from datetime import date

import pytest

from capa.agent_runner import AgentInput
from capa.event_details import check_event_details
from capa.maude import MAPPING_VERSION, MaudeEvent
from capa.model import EventState, QualityEventRecord, RiskClass
from capa.triage import (
    OUTPUT_KEYS,
    OUTPUT_KEYS_V2,
    TRIAGE_OUTPUT_SCHEMA_V2,
    HistoryEvent,
    OpenCapa,
    TriageContextV2,
    TriageOutputError,
    build_maude_triage_input_v2,
    build_typed_triage_input,
    check_triage_v2_against_input,
    counted_severity,
    risk_class_v2,
    schema_v2_as_dict,
    validate_triage_output_v2,
)


def good(**changes):
    value = {
        "potential_severity": 3, "exposure": "released", "severity": 3, "severity_rationale": "s",
        "occurrence": 2, "similar_event_ids": ["QE-1300"], "occurrence_rationale": "o",
        "direct_process": False, "repeat_finding": False, "risk_class": "medium",
        "proposal": "correction_only", "duplicate_of": None, "proposal_rationale": "p",
        "containment_needed": False, "containment_rationale": "c", "untrusted_text_flag": False,
    }
    value.update(changes)
    return value


def code_of(output):
    try:
        validate_triage_output_v2(output)
    except TriageOutputError as error:
        return error.code
    return None


# ---------------------------------------------------------------- schema and helpers

@pytest.mark.req("TRI-1")
def test_v2_keys_and_schema():
    assert OUTPUT_KEYS_V2 == OUTPUT_KEYS + ("potential_severity", "exposure", "direct_process", "repeat_finding")
    schema = schema_v2_as_dict()
    assert schema["required"] == list(OUTPUT_KEYS_V2) and schema["additionalProperties"] is False
    assert set(schema["properties"]) == set(OUTPUT_KEYS_V2)
    assert schema["properties"]["potential_severity"] == {"type": "integer", "enum": [1, 2, 3, 4, 5]}
    assert schema["properties"]["exposure"] == {"type": "string", "enum": ["released", "contained", "unclear"]}
    assert schema["properties"]["direct_process"] == {"type": "boolean"}
    assert schema["properties"]["repeat_finding"] == {"type": "boolean"}
    with pytest.raises(TypeError):
        TRIAGE_OUTPUT_SCHEMA_V2["required"] = []  # type: ignore[index]
    schema["required"].append("x")
    assert schema_v2_as_dict()["required"] == list(OUTPUT_KEYS_V2)


COUNTED = {("released", p): p for p in range(1, 6)} | {("unclear", p): p for p in range(1, 6)} | {
    ("contained", 1): 1, ("contained", 2): 1, ("contained", 3): 2, ("contained", 4): 2, ("contained", 5): 2}


@pytest.mark.req("TRI-1")
@pytest.mark.parametrize("exposure, potential", sorted(COUNTED))
def test_counted_severity_table(exposure, potential):
    assert counted_severity(potential, exposure) == COUNTED[(exposure, potential)]


@pytest.mark.req("TRI-1")
@pytest.mark.parametrize("potential, exposure", [(0, "released"), (6, "released"), (True, "released"), ("3", "released"),
                                                 (3, "Contained"), (3, "exposed"), (3, None), (3.0, "unclear")])
def test_counted_severity_refuses_bad_input(potential, exposure):
    with pytest.raises(ValueError):
        counted_severity(potential, exposure)


@pytest.mark.req("TRI-1", "CA-c")
@pytest.mark.parametrize("severity, occurrence, direct, expected", [
    (1, 4, False, "low"), (1, 4, True, "medium"), (1, 5, False, "medium"), (1, 5, True, "medium"),
    (2, 2, False, "low"), (2, 2, True, "medium"), (2, 3, False, "medium"), (2, 5, True, "medium"),
    (3, 1, False, "low"), (3, 1, True, "medium"), (3, 3, False, "medium"), (3, 4, False, "high"), (3, 4, True, "high"),
    (4, 1, False, "high"), (4, 1, True, "high"), (5, 1, True, "high"), (2, 6 - 1, False, "medium"),
])
def test_risk_class_is_the_sop_matrix_then_the_audit_raise(severity, occurrence, direct, expected):
    assert risk_class_v2(severity, occurrence, direct, False) is RiskClass(expected)


@pytest.mark.req("TRI-1", "CA-c")
@pytest.mark.parametrize("severity, occurrence, direct, contained_serious, expected", [
    (2, 1, False, True, "medium"), (2, 2, False, True, "medium"), (2, 3, False, True, "medium"),
    (1, 1, False, True, "medium"), (1, 4, False, True, "medium"), (2, 2, True, True, "medium"),
    (2, 1, False, False, "low"), (2, 2, False, False, "low"), (1, 4, False, False, "low"),
    (2, 5, False, True, "medium"), (4, 1, False, True, "high"), (3, 4, False, True, "high"),
])
def test_contained_serious_events_are_at_least_medium(severity, occurrence, direct, contained_serious, expected):
    # amendment #1: after the matrix, a low class is medium when the event is contained serious
    assert risk_class_v2(severity, occurrence, direct, contained_serious) is RiskClass(expected)


@pytest.mark.req("TRI-1")
@pytest.mark.parametrize("direct", [1, 0, None, "true"])
def test_risk_class_needs_a_real_bool(direct):
    with pytest.raises(ValueError):
        risk_class_v2(2, 1, direct, False)


@pytest.mark.req("TRI-1")
@pytest.mark.parametrize("contained_serious", [1, 0, None, "true"])
def test_contained_serious_needs_a_real_bool(contained_serious):
    with pytest.raises(ValueError):
        risk_class_v2(2, 1, False, contained_serious)


# ---------------------------------------------------------------- validate_triage_output_v2

@pytest.mark.req("TRI-1")
@pytest.mark.parametrize("output", [
    good(),
    good(exposure="unclear"),
    good(potential_severity=4, exposure="contained", severity=2, risk_class="medium", occurrence=2),
    good(potential_severity=5, exposure="contained", severity=2, risk_class="medium", occurrence=1),
    good(potential_severity=3, exposure="contained", severity=2, risk_class="low", occurrence=2),
    good(potential_severity=1, exposure="contained", severity=1, risk_class="low", occurrence=4),
    good(potential_severity=5, severity=5, risk_class="high", proposal="capa"),
    good(direct_process=True, potential_severity=1, severity=1, occurrence=1, similar_event_ids=[], risk_class="medium"),
    good(direct_process=True, repeat_finding=True, proposal="capa"),
    good(direct_process=True, repeat_finding=True, proposal="duplicate", duplicate_of="CAPA-0044"),
    good(repeat_finding=True, proposal="correction_only"),
    good(proposal="no_action"),
])
def test_valid_answers_pass(output):
    assert code_of(output) is None


def _without(key):
    value = good()
    del value[key]
    return value


SCHEMA_BREAKS = [
    ("missing potential_severity", _without("potential_severity")),
    ("missing exposure", _without("exposure")),
    ("missing direct_process", _without("direct_process")),
    ("missing repeat_finding", _without("repeat_finding")),
    ("missing a v1 key", _without("containment_rationale")),
    ("extra key", {**good(), "root_cause": "x"}),
    ("potential 0", good(potential_severity=0)),
    ("potential 6", good(potential_severity=6)),
    ("potential bool", good(potential_severity=True)),
    ("potential text", good(potential_severity="3")),
    ("exposure case", good(exposure="Released")),
    ("exposure unknown", good(exposure="exposed")),
    ("exposure null", good(exposure=None)),
    ("direct int", good(direct_process=1)),
    ("direct text", good(direct_process="false")),
    ("repeat int", good(repeat_finding=0)),
    ("repeat null", good(repeat_finding=None)),
    ("v1 rationale too long", good(proposal_rationale="x" * 2001)),
    ("v1 blank rationale", good(severity_rationale="  ")),
    ("v1 severity 6", good(severity=6)),
    ("v1 unknown proposal", good(proposal="investigate")),
    ("v1 cited not a list", good(similar_event_ids="QE-1300")),
]


@pytest.mark.req("TRI-1")
@pytest.mark.parametrize("name, output", SCHEMA_BREAKS, ids=[name for name, _ in SCHEMA_BREAKS])
def test_schema_breaks(name, output):
    assert code_of(output) == "schema"


@pytest.mark.req("TRI-1")
def test_citation_limit_edge():
    # the v1 limit of 50 cited events still holds for a v2 answer
    cited = [f"QE-{1300 + i}" for i in range(51)]
    assert code_of(good(similar_event_ids=cited[:50], occurrence=5, severity=2, potential_severity=2, risk_class="medium")) is None
    assert code_of(good(similar_event_ids=cited, occurrence=5, severity=2, potential_severity=2, risk_class="medium")) == "schema"


@pytest.mark.req("TRI-1")
def test_rationale_limit_edge():
    assert code_of(good(proposal_rationale="x" * 2000)) is None


RULE_BREAKS = [
    ("contained 3 counted 3", good(potential_severity=3, exposure="contained", severity=3), "severity_mismatch"),
    ("contained 2 counted 2", good(potential_severity=2, exposure="contained", severity=2, risk_class="medium"), "severity_mismatch"),
    ("released 4 counted 2", good(potential_severity=4, exposure="released", severity=2, risk_class="medium"), "severity_mismatch"),
    ("unclear 3 counted 2", good(potential_severity=3, exposure="unclear", severity=2, risk_class="medium"), "severity_mismatch"),
    ("direct but low", good(direct_process=True, potential_severity=1, severity=1, occurrence=1, similar_event_ids=[], risk_class="low"), "risk_class_mismatch"),
    ("not direct but raised", good(potential_severity=1, severity=1, occurrence=1, similar_event_ids=[], risk_class="medium"), "risk_class_mismatch"),
    ("contained 4 left low", good(potential_severity=4, exposure="contained", severity=2, occurrence=2, risk_class="low"), "risk_class_mismatch"),
    ("contained 5 left low", good(potential_severity=5, exposure="contained", severity=2, occurrence=1, similar_event_ids=[], risk_class="low"), "risk_class_mismatch"),
    ("contained 3 raised", good(potential_severity=3, exposure="contained", severity=2, occurrence=2, risk_class="medium"), "risk_class_mismatch"),
    ("released 2 not raised", good(potential_severity=2, severity=2, occurrence=2, risk_class="medium"), "risk_class_mismatch"),
    ("matrix 3x4 is high", good(occurrence=4, risk_class="medium"), "risk_class_mismatch"),
    ("high with correction", good(potential_severity=4, severity=4, risk_class="high", proposal="correction_only"), "high_risk_outcome"),
    ("high with no action", good(potential_severity=4, severity=4, risk_class="high", proposal="no_action"), "high_risk_outcome"),
    ("direct repeat correction", good(direct_process=True, repeat_finding=True, proposal="correction_only"), "direct_repeat_outcome"),
    ("direct repeat no action", good(direct_process=True, repeat_finding=True, proposal="no_action"), "direct_repeat_outcome"),
    ("duplicate without link", good(proposal="duplicate"), "duplicate_link"),
    ("link without duplicate", good(duplicate_of="CAPA-0044"), "duplicate_link"),
    # order: the first rule in the spec's list wins
    ("severity before class", good(potential_severity=3, exposure="contained", severity=3, risk_class="high"), "severity_mismatch"),
    ("class before outcome", good(direct_process=True, repeat_finding=True, potential_severity=1, severity=1, occurrence=1, similar_event_ids=[], risk_class="low", proposal="no_action"), "risk_class_mismatch"),
    ("high outcome before direct repeat", good(direct_process=True, repeat_finding=True, potential_severity=4, severity=4, risk_class="high", proposal="no_action"), "high_risk_outcome"),
    ("direct repeat before link", good(direct_process=True, repeat_finding=True, proposal="correction_only", duplicate_of="CAPA-0044"), "direct_repeat_outcome"),
    ("schema before severity", good(potential_severity=3, exposure="contained", severity=3, repeat_finding=None), "schema"),
]


@pytest.mark.req("TRI-1", "CA-c")
@pytest.mark.parametrize("name, output, code", RULE_BREAKS, ids=[name for name, _, _ in RULE_BREAKS])
def test_rule_breaks(name, output, code):
    assert code_of(output) == code


# ---------------------------------------------------------------- check_triage_v2_against_input

def typed_input(source="audit_finding", similar=None, capas=None):
    value = {"schema_version": "1", "source": source, "received_on": "2026-10-14", "product": "VXS-100 set",
             "lot": None, "description": "Finding text."}
    record = QualityEventRecord("QE-2077", source, EventState.TRIAGE_REVIEW, None, None, check_event_details(value, date.max))
    similar = similar if similar is not None else (
        HistoryEvent("QE-1300", "ncr", date(2025, 10, 14), "Inside, 365 days."),
        HistoryEvent("QE-1200", "audit_finding", date(2025, 10, 13), "Outside, 366 days."),
        HistoryEvent("QE-1400", "audit_finding", date(2026, 3, 2), "Inside, audit."),
        HistoryEvent("QE-1500", "complaint", date(2026, 10, 15), "After the event."),
    )
    capas = capas if capas is not None else (
        OpenCapa("CAPA-0031", date(2026, 2, 10), RiskClass.LOW, "Battery gauge."),
        OpenCapa("CAPA-0044", date(2026, 7, 1), RiskClass.HIGH, "Bioburden."),
    )
    return build_typed_triage_input(record, TriageContextV2(similar, capas))


def check_code(output, agent_input):
    assert code_of(output) is None, "test output must pass the validator first"
    try:
        check_triage_v2_against_input(output, agent_input)
    except TriageOutputError as error:
        return error.code
    return None


@pytest.mark.req("TRI-1", "CA-c")
@pytest.mark.parametrize("cited, occurrence", [
    ([], 1), (["QE-1300"], 2), (["QE-1200"], 1), (["QE-1500"], 1), (["QE-1300", "QE-1400"], 3),
    (["QE-1200", "QE-1300", "QE-1400", "QE-1500"], 3),
])
def test_occurrence_counts_only_cited_events_inside_the_window(cited, occurrence):
    output = good(similar_event_ids=cited, occurrence=occurrence, risk_class=risk_class_v2(3, occurrence, False, False).value,
                  proposal="capa" if occurrence >= 4 else "correction_only")
    assert check_code(output, typed_input()) is None
    wrong = dict(output, occurrence=occurrence + 1, risk_class=risk_class_v2(3, occurrence + 1, False, False).value, proposal="capa")
    assert check_code(wrong, typed_input()) == "occurrence_mismatch"


@pytest.mark.req("TRI-1", "CA-c")
def test_occurrence_is_recomputed_from_dates_not_read_from_the_marks():
    agent_input = typed_input()
    agent_input.data["similar_events"][1]["in_window"] = True   # QE-1200 is 366 days old
    agent_input.data["similar_events"][0]["in_window"] = False  # QE-1300 is 365 days old
    assert check_code(good(similar_event_ids=["QE-1300"], occurrence=2), agent_input) is None
    assert check_code(good(similar_event_ids=["QE-1200"], occurrence=2), agent_input) == "occurrence_mismatch"


@pytest.mark.req("TRI-1", "CA-c")
def test_occurrence_bands_up_to_five():
    similar = tuple(HistoryEvent(f"QE-{900 + i}", "complaint", date(2026, 1, 1 + i), f"Event {i}.") for i in range(11))
    agent_input = typed_input(source="complaint", similar=similar, capas=())
    for count, band in ((0, 1), (1, 2), (2, 3), (4, 3), (5, 4), (9, 4), (10, 5), (11, 5)):
        cited = [f"QE-{900 + i}" for i in range(count)]
        output = good(similar_event_ids=cited, occurrence=band, risk_class=risk_class_v2(3, band, False, False).value, proposal="capa")
        assert check_code(output, agent_input) is None, count


CONTEXT_BREAKS = [
    ("unknown citation second", "audit_finding", good(similar_event_ids=["QE-1300", "QE-9999"], occurrence=2), "unknown_citation"),
    ("own id cited", "audit_finding", good(similar_event_ids=["QE-2077"], occurrence=2), "unknown_citation"),
    ("unknown capa", "audit_finding", good(proposal="duplicate", duplicate_of="CAPA-0099"), "unknown_capa"),
    ("direct on a complaint", "complaint", good(direct_process=True), "audit_flag_source"),
    ("repeat on an ncr", "ncr", good(repeat_finding=True), "audit_flag_source"),
    ("repeat on a maude typed", "maude_report", good(repeat_finding=True), "audit_flag_source"),
    ("repeat cites only an ncr", "audit_finding", good(repeat_finding=True), "repeat_not_cited"),
    ("repeat cites nothing", "audit_finding", good(repeat_finding=True, similar_event_ids=[], occurrence=1, risk_class="low"), "repeat_not_cited"),
    # order
    ("citation before occurrence", "audit_finding", good(similar_event_ids=["QE-9999"], occurrence=5, risk_class="high", proposal="capa"), "unknown_citation"),
    ("occurrence before capa", "audit_finding", good(occurrence=3, risk_class="medium", proposal="duplicate", duplicate_of="CAPA-0099"), "occurrence_mismatch"),
    ("capa before audit flag", "complaint", good(direct_process=True, proposal="duplicate", duplicate_of="CAPA-0099"), "unknown_capa"),
    ("audit flag before repeat", "ncr", good(repeat_finding=True), "audit_flag_source"),
]


@pytest.mark.req("TRI-1", "CA-c")
@pytest.mark.parametrize("name, source, output, code", CONTEXT_BREAKS, ids=[name for name, _, _, _ in CONTEXT_BREAKS])
def test_context_breaks(name, source, output, code):
    assert check_code(output, typed_input(source=source)) == code


@pytest.mark.req("TRI-1")
def test_good_answers_against_the_input():
    agent_input = typed_input()
    assert check_code(good(repeat_finding=True, similar_event_ids=["QE-1300", "QE-1400"], occurrence=3), agent_input) is None
    assert check_code(good(repeat_finding=True, similar_event_ids=["QE-1200"], occurrence=1, risk_class="low"), agent_input) is None
    assert check_code(good(proposal="duplicate", duplicate_of="CAPA-0044"), agent_input) is None
    assert check_code(good(proposal="duplicate", duplicate_of="CAPA-0031"), agent_input) is None
    assert check_code(good(direct_process=True), agent_input) is None


@pytest.mark.req("TRI-1", "CA-c")
@pytest.mark.parametrize("cited, occurrence, code", [
    (["QE-1600"], 1, "repeat_not_cited"),             # audit finding received one day after the event
    (["QE-1700"], 2, "repeat_not_cited"),             # audit finding received the same day
    (["QE-1300", "QE-1600"], 2, "repeat_not_cited"),  # an earlier ncr and a later audit finding
    (["QE-1400"], 2, None),                           # audit finding received one day before
    (["QE-1600", "QE-1400"], 2, None),                # one earlier audit finding is enough, cited second
])
def test_a_repeat_needs_an_audit_finding_received_before_the_event(cited, occurrence, code):
    similar = (
        HistoryEvent("QE-1300", "ncr", date(2026, 9, 1), "Earlier ncr."),
        HistoryEvent("QE-1600", "audit_finding", date(2026, 10, 15), "Audit finding one day after."),
        HistoryEvent("QE-1700", "audit_finding", date(2026, 10, 14), "Audit finding the same day."),
        HistoryEvent("QE-1400", "audit_finding", date(2026, 10, 13), "Audit finding one day before."),
    )
    output = good(repeat_finding=True, similar_event_ids=cited, occurrence=occurrence,
                  risk_class=risk_class_v2(3, occurrence, False, False).value)
    assert check_code(output, typed_input(similar=similar)) == code


def maude_input():
    event = {field.name: None for field in fields(MaudeEvent)}
    event.update(
        event_id="MAUDE-2002", source="maude_report", mapping_version=MAPPING_VERSION, mdr_report_key="2002",
        received_at="2026-10-14", event_type="malfunction", product_problems=[], patient_problems=[],
        patient_outcomes=[], remedial_actions=[], devices=[], redaction_markers=[],
        narratives=[{"text_type": "event_description", "text": "Pump stopped."}],
    )
    snapshot = {"snapshot_id": "frn-1", "source_url": "https://api.fda.gov/device/event.json?search=x",
                "response_sha256": "b" * 64, "event": event}
    context = TriageContextV2(
        (HistoryEvent("QE-1300", "audit_finding", date(2025, 10, 14), "Inside."),
         HistoryEvent("QE-1200", "complaint", date(2025, 10, 13), "Outside.")),
        (OpenCapa("CAPA-0044", date(2026, 7, 1), RiskClass.HIGH, "Bioburden."),),
    )
    return build_maude_triage_input_v2(snapshot, context)


@pytest.mark.req("TRI-1", "CA-c")
def test_a_maude_input_counts_from_its_received_at_and_never_takes_audit_flags():
    agent_input = maude_input()
    assert check_code(good(), agent_input) is None
    assert check_code(good(similar_event_ids=["QE-1200"], occurrence=1, risk_class="low"), agent_input) is None
    assert check_code(good(similar_event_ids=["QE-1200"]), agent_input) == "occurrence_mismatch"
    assert check_code(good(direct_process=True), agent_input) == "audit_flag_source"
    assert check_code(good(repeat_finding=True), agent_input) == "audit_flag_source"
    data = copy.deepcopy(dict(agent_input.data))
    data["event"]["source"] = "audit_finding"  # the kind decides, not a field inside the report
    assert check_code(good(direct_process=True), AgentInput(agent_input.record, data)) == "audit_flag_source"
