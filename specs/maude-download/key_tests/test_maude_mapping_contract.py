"""Key test (spec 2026-11-20-maude-download): the MAUDE -> QualityEvent mapping contract, version 1.

Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import copy
import json
from dataclasses import FrozenInstanceError, fields
from datetime import date

import pytest

from capa.maude import (
    MAPPING_VERSION,
    SOURCE,
    MaudeDevice,
    MaudeEvent,
    MaudeNarrative,
    event_to_dict,
    map_report,
)

EVENT_FIELDS = (
    "event_id", "source", "mapping_version", "mdr_report_key", "report_number", "received_at",
    "date_of_event", "event_type", "report_source", "adverse_event_flag", "product_problem_flag",
    "product_problems", "patient_problems", "patient_outcomes", "remedial_actions", "devices",
    "narratives", "redaction_markers",
)
DEVICE_FIELDS = (
    "brand_name", "generic_name", "product_code", "model_number", "catalog_number", "lot_number",
    "udi_di", "manufacturer_name", "device_operator", "device_class", "device_name",
)
NARRATIVE_FIELDS = ("text_type", "text")

FULL_REPORT = {
    "mdr_report_key": "20250001",
    "report_number": "3012345678-2025-00001",
    "date_received": "20250114",
    "date_of_event": "20241230",
    "event_type": "Injury",
    "report_source_code": "Manufacturer report",
    "adverse_event_flag": "Y",
    "product_problem_flag": "N",
    "product_problems": ["Occlusion Within Device", "Alarm, Audible", "Occlusion Within Device"],
    "remedial_action": ["Repair", "Notification"],
    "device": [
        {
            "brand_name": "EXAMPLE PUMP 100",
            "generic_name": "PUMP, INFUSION",
            "device_report_product_code": "FRN",
            "model_number": "EP-100",
            "catalog_number": "",
            "lot_number": "L123",
            "udi_di": "00812345678901",
            "manufacturer_d_name": "EXAMPLE MEDICAL INC.",
            "device_operator": "NURSE",
            "openfda": {"device_class": "2", "device_name": "Pump, Infusion"},
        },
        {
            "brand_name": "EXAMPLE SET 7",
            "generic_name": "SET, ADMINISTRATION, INTRAVASCULAR",
            "device_report_product_code": "FPA",
            "manufacturer_d_name": "EXAMPLE MEDICAL INC.",
        },
    ],
    "patient": [
        {
            "patient_sequence_number": "1",
            "patient_problems": ["Underdose", "Hypotension"],
            "sequence_number_outcome": ["Required Intervention"],
        },
        {
            "patient_sequence_number": "2",
            "patient_problems": ["Hypotension", "No Known Impact Or Consequence To Patient"],
            "sequence_number_outcome": ["Hospitalization", "Required Intervention"],
        },
    ],
    "mdr_text": [
        {
            "mdr_text_key": "1",
            "text_type_code": "Description of Event or Problem",
            "text": "IT WAS REPORTED THAT THE PUMP ALARMED FOR OCCLUSION DURING AN INFUSION.",
            "patient_sequence_number": "1",
            "date_report": "20250114",
        },
        {
            "mdr_text_key": "2",
            "text_type_code": "Manufacturer Evaluation Summary",
            "text": "THE DEVICE WAS RETURNED AND EVALUATED. (B)(4).",
        },
        {
            "mdr_text_key": "3",
            "text_type_code": "Additional Manufacturer Narrative",
            "text": "NO FURTHER INFORMATION.",
        },
    ],
}

EXPECTED = {
    "event_id": "MAUDE-20250001",
    "source": "maude_report",
    "mapping_version": "1",
    "mdr_report_key": "20250001",
    "report_number": "3012345678-2025-00001",
    "received_at": "2025-01-14",
    "date_of_event": "2024-12-30",
    "event_type": "injury",
    "report_source": "manufacturer",
    "adverse_event_flag": True,
    "product_problem_flag": False,
    "product_problems": ["Occlusion Within Device", "Alarm, Audible"],
    "patient_problems": ["Underdose", "Hypotension", "No Known Impact Or Consequence To Patient"],
    "patient_outcomes": ["Required Intervention", "Hospitalization"],
    "remedial_actions": ["Repair", "Notification"],
    "devices": [
        {
            "brand_name": "EXAMPLE PUMP 100",
            "generic_name": "PUMP, INFUSION",
            "product_code": "FRN",
            "model_number": "EP-100",
            "catalog_number": None,
            "lot_number": "L123",
            "udi_di": "00812345678901",
            "manufacturer_name": "EXAMPLE MEDICAL INC.",
            "device_operator": "NURSE",
            "device_class": "2",
            "device_name": "Pump, Infusion",
        },
        {
            "brand_name": "EXAMPLE SET 7",
            "generic_name": "SET, ADMINISTRATION, INTRAVASCULAR",
            "product_code": "FPA",
            "model_number": None,
            "catalog_number": None,
            "lot_number": None,
            "udi_di": None,
            "manufacturer_name": "EXAMPLE MEDICAL INC.",
            "device_operator": None,
            "device_class": None,
            "device_name": None,
        },
    ],
    "narratives": [
        {
            "text_type": "event_description",
            "text": "IT WAS REPORTED THAT THE PUMP ALARMED FOR OCCLUSION DURING AN INFUSION.",
        },
        {"text_type": "manufacturer_evaluation", "text": "THE DEVICE WAS RETURNED AND EVALUATED. (B)(4)."},
        {"text_type": "additional_manufacturer_narrative", "text": "NO FURTHER INFORMATION."},
    ],
    "redaction_markers": ["(b)(4)"],
}


def full_report() -> dict:
    return copy.deepcopy(FULL_REPORT)


def minimal_report() -> dict:
    return {
        "mdr_report_key": "7",
        "date_received": "20250301",
        "event_type": "Malfunction",
        "mdr_text": [{"text_type_code": "Description of Event or Problem", "text": "PUMP STOPPED."}],
    }


@pytest.mark.req("DATA-2")
def test_contract_names_and_version():
    assert MAPPING_VERSION == "1"
    assert SOURCE == "maude_report"
    assert tuple(f.name for f in fields(MaudeEvent)) == EVENT_FIELDS
    assert tuple(f.name for f in fields(MaudeDevice)) == DEVICE_FIELDS
    assert tuple(f.name for f in fields(MaudeNarrative)) == NARRATIVE_FIELDS


@pytest.mark.req("DATA-2")
def test_full_report_maps_to_the_contract():
    event = map_report(full_report())
    assert isinstance(event, MaudeEvent)
    assert event.received_at == date(2025, 1, 14)
    assert event.date_of_event == date(2024, 12, 30)
    assert isinstance(event.devices, tuple) and all(isinstance(d, MaudeDevice) for d in event.devices)
    assert isinstance(event.narratives, tuple) and all(isinstance(n, MaudeNarrative) for n in event.narratives)
    for name in ("product_problems", "patient_problems", "patient_outcomes", "remedial_actions", "redaction_markers"):
        assert isinstance(getattr(event, name), tuple), name
    as_dict = event_to_dict(event)
    assert as_dict == EXPECTED
    assert tuple(as_dict) == EVENT_FIELDS
    assert tuple(as_dict["devices"][0]) == DEVICE_FIELDS
    assert tuple(as_dict["narratives"][0]) == NARRATIVE_FIELDS
    assert json.loads(json.dumps(as_dict)) == EXPECTED
    with pytest.raises(FrozenInstanceError):
        event.event_type = "death"
    with pytest.raises(FrozenInstanceError):
        event.devices[0].lot_number = "X"


@pytest.mark.req("DATA-2")
def test_mapping_is_deterministic_and_leaves_its_input_unchanged():
    raw = full_report()
    first = map_report(raw)
    assert raw == FULL_REPORT
    assert map_report(raw) == first
    assert event_to_dict(map_report(full_report())) == event_to_dict(first)


@pytest.mark.req("DATA-2")
@pytest.mark.parametrize(
    ("raw_value", "mapped"),
    [("Death", "death"), ("Injury", "injury"), ("Malfunction", "malfunction"), ("Other", "other"),
     ("No answer provided", "no_answer")],
)
def test_event_types(raw_value, mapped):
    raw = minimal_report()
    raw["event_type"] = raw_value
    assert map_report(raw).event_type == mapped


@pytest.mark.req("DATA-2")
@pytest.mark.parametrize(
    ("raw_value", "mapped"),
    [("Manufacturer report", "manufacturer"), ("Voluntary report", "voluntary"),
     ("User facility report", "user_facility"), ("Distributor report", "distributor"),
     # Amendment #2: the spelling seen in the real download (2026-11-20), next to the documented one.
     ("User Facility report", "user_facility"),
     ("", None), ("  ", None), (None, None)],
)
def test_report_sources(raw_value, mapped):
    raw = minimal_report()
    raw["report_source_code"] = raw_value
    assert map_report(raw).report_source == mapped


@pytest.mark.req("DATA-2")
@pytest.mark.parametrize(("raw_value", "mapped"), [("Y", True), ("N", False), ("", None), ("  ", None), (None, None)])
def test_flags(raw_value, mapped):
    raw = minimal_report()
    raw["adverse_event_flag"] = raw_value
    raw["product_problem_flag"] = raw_value
    event = map_report(raw)
    assert event.adverse_event_flag is mapped
    assert event.product_problem_flag is mapped


@pytest.mark.req("DATA-2")
def test_minimal_report_has_empty_optional_fields():
    event = map_report(minimal_report())
    assert event.event_id == "MAUDE-7"
    assert event.received_at == date(2025, 3, 1)
    assert event.event_type == "malfunction"
    assert (event.report_number, event.date_of_event, event.report_source) == (None, None, None)
    assert (event.adverse_event_flag, event.product_problem_flag) == (None, None)
    assert event.product_problems == event.patient_problems == event.patient_outcomes == ()
    assert event.remedial_actions == event.devices == event.redaction_markers == ()
    assert event.narratives == (MaudeNarrative("event_description", "PUMP STOPPED."),)


@pytest.mark.req("DATA-2")
def test_empty_values_become_none_or_are_skipped():
    raw = minimal_report()
    raw["report_number"] = "   "
    raw["date_of_event"] = ""
    raw["product_problems"] = ["", "Leak", "  ", "Leak", "Crack"]
    raw["remedial_action"] = None
    raw["device"] = [{name: "" for name in (
        "brand_name", "generic_name", "device_report_product_code", "model_number", "catalog_number",
        "lot_number", "udi_di", "manufacturer_d_name", "device_operator",
    )} | {"openfda": {"device_class": " ", "device_name": ""}}]
    raw["patient"] = [{"patient_problems": None, "sequence_number_outcome": ["", "Death"]}, {}]
    raw["mdr_text"] = [
        {"text_type_code": "Manufacturer Evaluation Summary", "text": "  "},
        {"text_type_code": "Description of Event or Problem", "text": "PUMP STOPPED."},
        {"text_type_code": "Additional Manufacturer Narrative", "text": ""},
    ]
    event = map_report(raw)
    assert event.report_number is None and event.date_of_event is None
    assert event.product_problems == ("Leak", "Crack")
    assert event.remedial_actions == ()
    assert event.devices == (MaudeDevice(*([None] * len(DEVICE_FIELDS))),)
    assert event.patient_problems == ()
    assert event.patient_outcomes == ("Death",)
    assert event.narratives == (MaudeNarrative("event_description", "PUMP STOPPED."),)
