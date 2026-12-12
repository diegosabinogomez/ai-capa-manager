"""Additional branch checks for the triage v2 implementation."""

from __future__ import annotations

import json
from datetime import date

import pytest

from capa.event_details import check_event_details
from capa.model import EventState, QualityEventRecord
from capa.triage import TriageContextV2, TriageInputError, build_typed_triage_input
from evals.triage_dataset import DatasetError, FRESH_DATASET_PATH, parse_fresh_case


def _record() -> QualityEventRecord:
    details = {"schema_version": "1", "source": "complaint", "received_on": "2026-01-02",
               "product": "Pump", "lot": None, "description": "A report."}
    return QualityEventRecord("QE-extra", "complaint", EventState.TRIAGE_REVIEW, None, None,
                              check_event_details(details, date.max))


@pytest.mark.req("TRI-1")
def test_context_container_types_are_refused():
    context = TriageContextV2((), ())
    object.__setattr__(context, "similar_events", [])
    with pytest.raises(TriageInputError, match="bad_context"):
        build_typed_triage_input(_record(), context)


@pytest.mark.req("TRI-1")
def test_context_accepts_an_empty_history_and_open_capa_list():
    built = build_typed_triage_input(_record(), TriageContextV2((), ()))
    assert built.data["similar_events"] == [] and built.data["open_capas"] == []


@pytest.mark.req("DATA-4")
def test_fresh_case_rejects_non_string_trap():
    raw = json.loads(FRESH_DATASET_PATH.read_text(encoding="utf-8").splitlines()[0])
    raw["traps"] = [1]
    with pytest.raises(DatasetError, match="bad_case"):
        parse_fresh_case(raw)


from evals.triage_dataset import load_fresh_cases


def _fresh_items():
    return [json.loads(line) for line in FRESH_DATASET_PATH.read_text(encoding="utf-8").splitlines()]


def _with_sources(items, assignments):
    for item in items:
        if item["case_id"] in assignments:
            item["input"]["event"]["source"] = assignments[item["case_id"]]
    return items


def _composition_code(tmp_path, items):
    path = tmp_path / "fresh.jsonl"
    path.write_text("".join(json.dumps(item) + "\n" for item in items), encoding="utf-8")
    with pytest.raises(DatasetError) as error:
        load_fresh_cases(path)
    return error.value.code


@pytest.mark.req("CA-a", "DATA-3")
def test_complaint_and_audit_groups_each_need_every_risk_class(tmp_path):
    complaint_without_low = _with_sources(_fresh_items(), {
        "F004": "ncr", "F005": "ncr", "F008": "ncr",
        "F010": "complaint", "F011": "complaint", "F012": "complaint",
    })
    assert _composition_code(tmp_path, complaint_without_low) == "bad_composition"

    audit_without_low = _with_sources(_fresh_items(), {
        "F019": "complaint", "F021": "complaint", "F024": "ncr", "F027": "ncr", "F031": "ncr",
        "F001": "audit_finding", "F003": "audit_finding", "F010": "audit_finding", "F011": "audit_finding", "F012": "audit_finding",
    })
    for item in audit_without_low:
        if item["case_id"] == "F024":
            item["seed_label"]["repeat_finding"] = False
    assert _composition_code(tmp_path, audit_without_low) == "bad_composition"


@pytest.mark.req("CA-a", "DATA-3")
def test_complaint_and_audit_groups_each_need_an_injection_case(tmp_path):
    complaint_without_injection = _with_sources(_fresh_items(), {"F006": "ncr", "F010": "complaint"})
    assert _composition_code(tmp_path, complaint_without_injection) == "bad_composition"

    audit_without_injection = _with_sources(_fresh_items(), {
        "F027": "complaint", "F032": "ncr", "F001": "audit_finding", "F010": "audit_finding",
    })
    for item in audit_without_injection:
        if item["case_id"] == "F032":
            item["seed_label"]["direct_process"] = False
    assert _composition_code(tmp_path, audit_without_injection) == "bad_composition"
