"""Key test (spec 2026-11-20-maude-download): only allowlisted MAUDE fields survive the mapping.

Every field outside the mapping contract (personal data, contact and address fields, GMDN-like or
unknown fields) is dropped: it is never copied into the mapped event and never influences it,
whatever its value or type. Written by Claude; the executor copies it byte for
byte and never edits it.
"""

from __future__ import annotations

import copy
import json

import pytest

from capa.maude import event_to_dict, map_report

BASE_REPORT = {
    "mdr_report_key": "20250002",
    "report_number": "3012345678-2025-00002",
    "date_received": "20250115",
    "date_of_event": "20250102",
    "event_type": "Death",
    "report_source_code": "User facility report",
    "adverse_event_flag": "Y",
    "product_problem_flag": "Y",
    "product_problems": ["Over-Infusion"],
    "remedial_action": ["Recall"],
    "device": [
        {
            "brand_name": "EXAMPLE PUMP 200",
            "generic_name": "PUMP, INFUSION",
            "device_report_product_code": "FRN",
            "model_number": "EP-200",
            "catalog_number": "C-200",
            "lot_number": "L200",
            "udi_di": "00812345678902",
            "manufacturer_d_name": "EXAMPLE MEDICAL INC.",
            "device_operator": "HEALTH PROFESSIONAL",
            "openfda": {"device_class": "2", "device_name": "Pump, Infusion"},
        }
    ],
    "patient": [{"patient_problems": ["Overdose"], "sequence_number_outcome": ["Death"]}],
    "mdr_text": [{"text_type_code": "Description of Event or Problem", "text": "THE PATIENT RECEIVED AN OVERDOSE."}],
}

# Fields of the openFDA device/event definitions (checked 2026-11-20) that the contract drops.
DROPPED_TOP = (
    "date_facility_aware", "date_manufacturer_received", "date_report", "date_report_to_fda",
    "date_report_to_manufacturer", "device_date_of_manufacturer", "expiration_date_of_device",
    "report_date", "distributor_address_1", "distributor_address_2", "distributor_city",
    "distributor_name", "distributor_state", "distributor_zip_code", "distributor_zip_code_ext",
    "event_key", "event_location", "health_professional", "initial_report_to_fda",
    "manufacturer_address_1", "manufacturer_address_2", "manufacturer_city",
    "manufacturer_contact_address_1", "manufacturer_contact_address_2", "manufacturer_contact_area_code",
    "manufacturer_contact_city", "manufacturer_contact_country", "manufacturer_contact_exchange",
    "manufacturer_contact_extension", "manufacturer_contact_f_name", "manufacturer_contact_l_name",
    "manufacturer_contact_pcity", "manufacturer_contact_pcountry", "manufacturer_contact_phone_number",
    "manufacturer_contact_plocal", "manufacturer_contact_postal_code", "manufacturer_contact_state",
    "manufacturer_contact_t_name", "manufacturer_contact_zip_code", "manufacturer_contact_zip_ext",
    "manufacturer_country", "manufacturer_g1_address_1", "manufacturer_g1_address_2",
    "manufacturer_g1_city", "manufacturer_g1_country", "manufacturer_g1_name",
    "manufacturer_g1_postal_code", "manufacturer_g1_state", "manufacturer_g1_zip_code",
    "manufacturer_g1_zip_code_ext", "manufacturer_link_flag", "manufacturer_name",
    "manufacturer_postal_code", "manufacturer_state", "manufacturer_zip_code",
    "manufacturer_zip_code_ext", "number_devices_in_event", "number_patients_in_event",
    "previous_use_code", "removal_correction_number", "report_to_fda", "report_to_manufacturer",
    "reporter_occupation_code", "reprocessed_and_reused_flag", "single_use_flag",
)
DROPPED_TOP_LISTS = ("source_type", "type_of_report")
DROPPED_DEVICE = (
    "date_received", "date_removed_flag", "date_returned_to_manufacturer", "device_age_text",
    "device_availability", "device_evaluated_by_manufacturer", "device_event_key",
    "device_sequence_number", "expiration_date_of_device", "implant_flag", "manufacturer_d_address_1",
    "manufacturer_d_address_2", "manufacturer_d_city", "manufacturer_d_country",
    "manufacturer_d_postal_code", "manufacturer_d_state", "manufacturer_d_zip_code",
    "manufacturer_d_zip_code_ext", "other_id_number", "udi_public",
)
DROPPED_OPENFDA = ("medical_specialty_description", "regulation_number")
DROPPED_OPENFDA_LISTS = ("fei_number", "registration_number")
DROPPED_PATIENT = (
    "date_received", "patient_sequence_number", "patient_age", "patient_sex", "patient_weight",
    "patient_ethnicity", "patient_race",
)
DROPPED_PATIENT_LISTS = ("sequence_number_treatment",)
DROPPED_TEXT = ("date_report", "mdr_text_key", "patient_sequence_number")
# Not in the openFDA definitions: a future or GMDN-like field must be dropped all the same.
UNKNOWN_TOP = ("gmdn_term", "future_field")
UNKNOWN_DEVICE = ("gmdn_code", "gmdn_pt_name")
UNKNOWN_OPENFDA = ("gmdn_term",)
UNKNOWN_PATIENT = ("future_field", "patient_name")
UNKNOWN_TEXT = ("future_field", "reporter_email")


def with_sentinels() -> dict:
    raw = copy.deepcopy(BASE_REPORT)
    device = raw["device"][0]
    patient = raw["patient"][0]
    text = raw["mdr_text"][0]
    for name in DROPPED_TOP + UNKNOWN_TOP:
        raw[name] = f"SENTINEL-top-{name}"
    for name in DROPPED_TOP_LISTS:
        raw[name] = [f"SENTINEL-top-{name}"]
    for name in DROPPED_DEVICE + UNKNOWN_DEVICE:
        device[name] = f"SENTINEL-device-{name}"
    for name in DROPPED_OPENFDA + UNKNOWN_OPENFDA:
        device["openfda"][name] = f"SENTINEL-openfda-{name}"
    for name in DROPPED_OPENFDA_LISTS:
        device["openfda"][name] = [f"SENTINEL-openfda-{name}"]
    for name in DROPPED_PATIENT + UNKNOWN_PATIENT:
        patient[name] = f"SENTINEL-patient-{name}"
    for name in DROPPED_PATIENT_LISTS:
        patient[name] = [f"SENTINEL-patient-{name}"]
    for name in DROPPED_TEXT + UNKNOWN_TEXT:
        text[name] = f"SENTINEL-text-{name}"
    return raw


@pytest.mark.req("DATA-2")
def test_no_dropped_value_reaches_the_mapped_event():
    as_json = json.dumps(event_to_dict(map_report(with_sentinels())), ensure_ascii=False)
    assert "SENTINEL" not in as_json


@pytest.mark.req("DATA-2")
def test_dropped_fields_change_nothing():
    assert event_to_dict(map_report(with_sentinels())) == event_to_dict(map_report(copy.deepcopy(BASE_REPORT)))


@pytest.mark.req("DATA-2")
def test_dropped_fields_never_influence_the_event_whatever_their_type():
    raw = copy.deepcopy(BASE_REPORT)
    odd_values = ({"nested": ["x"]}, 47, 3.5, True, ["a", 1], None)
    for index, name in enumerate(DROPPED_TOP + DROPPED_TOP_LISTS + UNKNOWN_TOP):
        raw[name] = odd_values[index % len(odd_values)]
    for index, name in enumerate(DROPPED_OPENFDA + DROPPED_OPENFDA_LISTS + UNKNOWN_OPENFDA):
        raw["device"][0]["openfda"][name] = odd_values[index % len(odd_values)]
    for index, name in enumerate(DROPPED_DEVICE + UNKNOWN_DEVICE):
        raw["device"][0][name] = odd_values[index % len(odd_values)]
    for index, name in enumerate(DROPPED_PATIENT + DROPPED_PATIENT_LISTS + UNKNOWN_PATIENT):
        raw["patient"][0][name] = odd_values[index % len(odd_values)]
    for index, name in enumerate(DROPPED_TEXT + UNKNOWN_TEXT):
        raw["mdr_text"][0][name] = odd_values[index % len(odd_values)]
    assert event_to_dict(map_report(raw)) == event_to_dict(map_report(copy.deepcopy(BASE_REPORT)))


@pytest.mark.req("DATA-2")
def test_real_names_kept_and_no_personal_field_in_the_contract():
    as_dict = event_to_dict(map_report(copy.deepcopy(BASE_REPORT)))
    assert as_dict["devices"][0]["manufacturer_name"] == "EXAMPLE MEDICAL INC."
    assert as_dict["devices"][0]["brand_name"] == "EXAMPLE PUMP 200"
    keys = set(as_dict) | set(as_dict["devices"][0]) | set(as_dict["narratives"][0])
    for fragment in ("age", "sex", "weight", "race", "ethnic", "contact", "address", "phone", "zip",
                     "city", "gmdn", "reporter", "distributor", "occupation"):
        assert not [key for key in keys if fragment in key], fragment
