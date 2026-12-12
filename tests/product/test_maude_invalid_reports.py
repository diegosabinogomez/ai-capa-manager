"""Key test (spec 2026-11-20-maude-download): a report that does not fit the contract is refused, never guessed.

Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import copy

import pytest

from capa.maude import MaudeMappingError, map_report

GOOD = {
    "mdr_report_key": "20250004",
    "date_received": "20250117",
    "date_of_event": "20250110",
    "event_type": "Injury",
    "report_source_code": "Manufacturer report",
    "adverse_event_flag": "Y",
    "product_problems": ["Occlusion Within Device"],
    "remedial_action": ["Repair"],
    "device": [{"brand_name": "EXAMPLE PUMP 400", "openfda": {"device_class": "2"}}],
    "patient": [{"patient_problems": ["Underdose"], "sequence_number_outcome": ["Required Intervention"]}],
    "mdr_text": [
        {"text_type_code": "Description of Event or Problem", "text": "THE PUMP UNDER-INFUSED."},
        {"text_type_code": "Manufacturer Evaluation Summary", "text": "UNDER EVALUATION."},
    ],
}


def setter(*path, value):
    def change(raw):
        target = raw
        for step in path[:-1]:
            target = target[step]
        target[path[-1]] = value
        return raw
    return change


def deleter(*path):
    def change(raw):
        target = raw
        for step in path[:-1]:
            target = target[step]
        del target[path[-1]]
        return raw
    return change


CASES = [
    ("report_is_list", lambda raw: [raw], "bad_type"),
    ("report_is_text", lambda raw: "20250004", "bad_type"),
    ("report_is_none", lambda raw: None, "bad_type"),
    ("key_missing", deleter("mdr_report_key"), "missing_report_key"),
    ("key_empty", setter("mdr_report_key", value=""), "missing_report_key"),
    ("key_blank", setter("mdr_report_key", value="  "), "missing_report_key"),
    ("key_not_digits", setter("mdr_report_key", value="12a"), "bad_report_key"),
    ("key_too_long", setter("mdr_report_key", value="1" * 21), "bad_report_key"),
    ("key_padded", setter("mdr_report_key", value=" 12"), "bad_report_key"),
    ("key_number", setter("mdr_report_key", value=20250004), "bad_type"),
    ("received_missing", deleter("date_received"), "missing_date_received"),
    ("received_empty", setter("date_received", value=""), "missing_date_received"),
    ("received_blank", setter("date_received", value="   "), "missing_date_received"),
    ("received_iso", setter("date_received", value="2025-01-17"), "bad_date"),
    ("received_impossible", setter("date_received", value="20250231"), "bad_date"),
    ("received_short", setter("date_received", value="2025011"), "bad_date"),
    ("received_number", setter("date_received", value=20250117), "bad_type"),
    ("event_date_bad", setter("date_of_event", value="20251301"), "bad_date"),
    ("event_type_missing", deleter("event_type"), "missing_event_type"),
    ("event_type_empty", setter("event_type", value=""), "missing_event_type"),
    ("event_type_unknown", setter("event_type", value="Serious Injury"), "unknown_event_type"),
    ("event_type_lowercase", setter("event_type", value="injury"), "unknown_event_type"),
    ("event_type_list", setter("event_type", value=["Injury"]), "bad_type"),
    ("source_unknown", setter("report_source_code", value="Consumer report"), "unknown_report_source"),
    # Amendment #2: only the five exact spellings map; no case folding, no trimming.
    ("source_lowercase", setter("report_source_code", value="user facility report"), "unknown_report_source"),
    ("source_uppercase", setter("report_source_code", value="USER FACILITY REPORT"), "unknown_report_source"),
    ("source_padded", setter("report_source_code", value=" User Facility report"), "unknown_report_source"),
    ("source_right_padded", setter("report_source_code", value="User Facility report "), "unknown_report_source"),
    ("source_title_case", setter("report_source_code", value="User Facility Report"), "unknown_report_source"),
    ("source_number", setter("report_source_code", value=5), "bad_type"),
    ("flag_word", setter("adverse_event_flag", value="Yes"), "bad_flag"),
    ("flag_lowercase", setter("adverse_event_flag", value="y"), "bad_flag"),
    ("flag_bool", setter("adverse_event_flag", value=True), "bad_type"),
    ("problems_text", setter("product_problems", value="Occlusion Within Device"), "bad_type"),
    ("problems_number", setter("product_problems", value=[1]), "bad_type"),
    ("remedial_dict", setter("remedial_action", value={"a": "Repair"}), "bad_type"),
    ("device_not_list", setter("device", value={"brand_name": "X"}), "bad_type"),
    ("device_item_text", setter("device", value=["EXAMPLE PUMP 400"]), "bad_type"),
    ("device_field_number", setter("device", 0, "lot_number", value=5), "bad_type"),
    ("openfda_not_dict", setter("device", 0, "openfda", value=["2"]), "bad_type"),
    ("openfda_field_number", setter("device", 0, "openfda", "device_class", value=2), "bad_type"),
    ("patient_not_list", setter("patient", value={"patient_problems": []}), "bad_type"),
    ("patient_item_text", setter("patient", value=["1"]), "bad_type"),
    ("outcome_text", setter("patient", 0, "sequence_number_outcome", value="Death"), "bad_type"),
    ("text_missing", deleter("mdr_text"), "no_event_description"),
    ("text_empty_list", setter("mdr_text", value=[]), "no_event_description"),
    ("text_only_evaluation", lambda raw: setter("mdr_text", value=raw["mdr_text"][1:])(raw), "no_event_description"),
    ("text_description_blank", setter("mdr_text", 0, "text", value=" \n "), "no_event_description"),
    ("text_not_list", setter("mdr_text", value={"text": "X"}), "bad_type"),
    ("text_item_text", setter("mdr_text", value=["THE PUMP UNDER-INFUSED."]), "bad_type"),
    ("text_type_unknown", setter("mdr_text", 1, "text_type_code", value="Reporter Narrative"), "unknown_text_type"),
    ("text_type_missing", deleter("mdr_text", 1, "text_type_code"), "unknown_text_type"),
    ("text_type_number", setter("mdr_text", 1, "text_type_code", value=3), "unknown_text_type"),
    ("text_type_unknown_empty_text", lambda raw: setter("mdr_text", value=raw["mdr_text"] + [{"text_type_code": "Other Narrative", "text": ""}])(raw), "unknown_text_type"),
    ("text_body_number", setter("mdr_text", 0, "text", value=42), "bad_type"),
]


@pytest.mark.req("DATA-2")
def test_good_report_maps():
    assert map_report(copy.deepcopy(GOOD)).event_id == "MAUDE-20250004"


@pytest.mark.req("DATA-2")
@pytest.mark.parametrize(("name", "change", "code"), CASES, ids=[case[0] for case in CASES])
def test_report_outside_the_contract_is_refused(name, change, code):
    raw = change(copy.deepcopy(GOOD))
    with pytest.raises(MaudeMappingError) as error:
        map_report(raw)
    assert error.value.code == code
    assert isinstance(error.value, ValueError)
