"""Key test (spec 2026-11-30-recall-download): recall mapping version 1 (DATA-10).

A golden record field by field; every dropped field (contact, address, facility, firm, trade
name, premarket numbers, unknown fields) never copied and never influencing the record, whatever
its value or type; every refusal code from an input that gives only that code, and the order of
the codes; empty handling; the record as a dict.
Every firm, person and number here is fictitious. Offline only.
Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import copy
import itertools
import json
from dataclasses import fields
from datetime import date

import pytest

from capa.recalls import (
    MAPPING_VERSION,
    SOURCE,
    RecallMappingError,
    RecallRecord,
    map_record,
    record_to_dict,
)

REASON = "The firm found that an operator assembled the tubing set with the wrong connector."
DESCRIPTION = "Fictiva infusion tubing set, model AX-1, sterile, single use."
ACTION = "On 01/11/2021 the firm sent an Urgent Medical Device Recall letter to consignees."
QUANTITY = "1,200 units"

BASE = {
    "cfres_id": "185635",
    "product_res_number": "Z-1132-2021",
    "res_event_number": "87259",
    "recall_status": "Terminated",
    "event_date_initiated": "2021-01-11",
    "event_date_posted": "2021-02-17",
    "event_date_terminated": "2021-12-03",
    "event_date_created": "2021-01-20",
    "product_code": "QKP",
    "root_cause_description": "Employee error",
    "reason_for_recall": REASON,
    "product_description": DESCRIPTION,
    "action": ACTION,
    "product_quantity": QUANTITY,
    "recalling_firm": "Fictiva Medical Inc., 1 Example Way, Springfield",
    "address_1": "1 Example Way",
    "address_2": "Suite 200",
    "city": "Springfield",
    "state": "ZZ",
    "postal_code": "00000",
    "country": "United States",
    "additional_info_contact": "Jane Roe 555-0100 jane.roe@example.com",
    "firm_fei_number": "3001234567",
    "code_info": "Lot 20A1, 20A2; UDI 00812345678901",
    "distribution_pattern": "US nationwide and Canada",
    "k_numbers": ["K123456"],
    "pma_numbers": ["P990001"],
    "other_submission_description": "exempt",
    "openfda": {
        "device_class": "2",
        "device_name": "Fictiva Set",
        "fei_number": ["3001234567"],
        "registration_number": ["9999999"],
        "regulation_number": ["880.5440"],
        "medical_specialty_description": "General Hospital",
        "k_number": ["K123456"],
    },
}

GOLDEN = RecallRecord(
    record_id="RECALL-Z-1132-2021",
    source="fda_device_recall",
    mapping_version="1",
    product_res_number="Z-1132-2021",
    res_event_number="87259",
    cfres_id="185635",
    recall_status="Terminated",
    initiated_on=date(2021, 1, 11),
    posted_on=date(2021, 2, 17),
    terminated_on=date(2021, 12, 3),
    product_code="QKP",
    device_class="2",
    root_cause="Employee error",
    reason_for_recall=REASON,
    product_description=DESCRIPTION,
    action=ACTION,
    product_quantity=QUANTITY,
    redaction_markers=(),
)

FIELD_ORDER = [
    "record_id", "source", "mapping_version", "product_res_number", "res_event_number", "cfres_id",
    "recall_status", "initiated_on", "posted_on", "terminated_on", "product_code", "device_class",
    "root_cause", "reason_for_recall", "product_description", "action", "product_quantity",
    "redaction_markers",
]
DROPPED_TOP = [
    "recalling_firm", "address_1", "address_2", "city", "state", "postal_code", "country",
    "additional_info_contact", "firm_fei_number", "code_info", "distribution_pattern",
    "event_date_created", "k_numbers", "pma_numbers", "other_submission_description",
    "unknown_future_field", "gmdn_term", "patient_name",
]
DROPPED_OPENFDA = [
    "device_name", "fei_number", "registration_number", "regulation_number",
    "medical_specialty_description", "k_number", "gmdn_pt_name", "unknown_future_field",
]
ODD_VALUES = [
    None, "", 7, 3.5, True, ["Process control"], {"x": "(b)(6)"}, "(b)(4) Jane Roe (b)(6)",
    "Process control", "Z-9999-2099",
]


def raw(**changes):
    value = copy.deepcopy(BASE)
    for key, item in changes.items():
        if key == "device_class" and item is DELETE:
            value["openfda"].pop("device_class", None)
        elif key == "device_class":
            value["openfda"]["device_class"] = item
        elif item is DELETE:
            value.pop(key, None)
        else:
            value[key] = item
    return value


DELETE = object()


def code_of(value):
    with pytest.raises(RecallMappingError) as error:
        map_record(value)
    assert str(error.value) == error.value.code
    return error.value.code


# ---------------------------------------------------------------- golden

@pytest.mark.req("DATA-10")
def test_golden_record():
    assert map_record(raw()) == GOLDEN
    assert SOURCE == "fda_device_recall" and MAPPING_VERSION == "1"


@pytest.mark.req("DATA-10")
def test_field_order_and_frozen():
    assert [f.name for f in fields(RecallRecord)] == FIELD_ORDER
    with pytest.raises(Exception):
        map_record(raw()).root_cause = "Process control"


@pytest.mark.req("DATA-10")
def test_record_to_dict_exactly():
    expected = {
        "record_id": "RECALL-Z-1132-2021", "source": "fda_device_recall", "mapping_version": "1",
        "product_res_number": "Z-1132-2021", "res_event_number": "87259", "cfres_id": "185635",
        "recall_status": "Terminated", "initiated_on": "2021-01-11", "posted_on": "2021-02-17",
        "terminated_on": "2021-12-03", "product_code": "QKP", "device_class": "2",
        "root_cause": "Employee error", "reason_for_recall": REASON,
        "product_description": DESCRIPTION, "action": ACTION, "product_quantity": QUANTITY,
        "redaction_markers": [],
    }
    result = record_to_dict(GOLDEN)
    assert result == expected and list(result) == FIELD_ORDER
    assert json.loads(json.dumps(result)) == expected
    marked = map_record(raw(action="(b)(6) and (b)(4)", event_date_initiated=DELETE))
    as_dict = record_to_dict(marked)
    assert as_dict["redaction_markers"] == ["(b)(4)", "(b)(6)"] and as_dict["initiated_on"] is None


@pytest.mark.req("DATA-10")
def test_each_kept_field_comes_from_its_own_source():
    distinct = raw(
        product_res_number="Z-0001-2022", res_event_number="12345", cfres_id="7",
        recall_status="Open, Classified", event_date_initiated="2020-03-04",
        event_date_posted="2021-05-06", event_date_terminated="2022-07-08", product_code="ABC",
        device_class="N", root_cause_description="Use error", reason_for_recall="reason text",
        product_description="description text", action="action text", product_quantity="quantity text",
    )
    record = map_record(distinct)
    assert record == RecallRecord(
        "RECALL-Z-0001-2022", "fda_device_recall", "1", "Z-0001-2022", "12345", "7", "Open, Classified",
        date(2020, 3, 4), date(2021, 5, 6), date(2022, 7, 8), "ABC", "N", "Use error", "reason text",
        "description text", "action text", "quantity text", (),
    )


# ---------------------------------------------------------------- dropped fields

@pytest.mark.req("DATA-10")
@pytest.mark.parametrize("name", DROPPED_TOP)
@pytest.mark.parametrize("value", ODD_VALUES, ids=repr)
def test_dropped_top_level_field_never_influences(name, value):
    assert map_record(raw(**{name: value})) == GOLDEN
    assert map_record(raw(**{name: DELETE})) == GOLDEN


@pytest.mark.req("DATA-10")
@pytest.mark.parametrize("name", DROPPED_OPENFDA)
@pytest.mark.parametrize("value", ODD_VALUES, ids=repr)
def test_dropped_openfda_field_never_influences(name, value):
    value_raw = raw()
    value_raw["openfda"][name] = value
    assert map_record(value_raw) == GOLDEN
    value_raw["openfda"].pop(name)
    assert map_record(value_raw) == GOLDEN


@pytest.mark.req("DATA-10")
def test_only_named_fields_reach_the_record():
    minimal = {key: BASE[key] for key in (
        "cfres_id", "product_res_number", "res_event_number", "recall_status", "event_date_initiated",
        "event_date_posted", "event_date_terminated", "product_code", "root_cause_description",
        "reason_for_recall", "product_description", "action", "product_quantity",
    )}
    minimal["openfda"] = {"device_class": "2"}
    assert map_record(minimal) == GOLDEN
    text = json.dumps(record_to_dict(map_record(raw())))
    for secret in ("Jane Roe", "555-0100", "example.com", "Example Way", "Springfield", "Fictiva Medical",
                   "Fictiva Set", "3001234567", "K123456", "P990001", "Lot 20A1", "nationwide", "880.5440",
                   "General Hospital", "2021-01-20", "9999999", "exempt"):
        assert secret not in text


@pytest.mark.req("DATA-10")
def test_raw_is_never_changed():
    value = raw()
    before = copy.deepcopy(value)
    map_record(value)
    assert value == before
    bad = raw(product_code="qkp")
    before_bad = copy.deepcopy(bad)
    with pytest.raises(RecallMappingError):
        map_record(bad)
    assert bad == before_bad


# ---------------------------------------------------------------- empty handling and optional fields

@pytest.mark.req("DATA-10")
@pytest.mark.parametrize("empty", [DELETE, None, "", " ", "\n\t "])
def test_optional_fields_empty_become_none(empty):
    record = map_record(raw(
        cfres_id=empty, recall_status=empty, event_date_initiated=empty, event_date_terminated=empty,
        product_description=empty, action=empty, product_quantity=empty, device_class=empty,
    ))
    assert (record.cfres_id, record.recall_status, record.initiated_on, record.terminated_on,
            record.product_description, record.action, record.product_quantity, record.device_class) == (None,) * 8
    assert record.reason_for_recall == REASON and record.posted_on == date(2021, 2, 17)


@pytest.mark.req("DATA-10")
@pytest.mark.parametrize("openfda", [DELETE, None, {}])
def test_missing_openfda_gives_no_device_class(openfda):
    value = raw(openfda=openfda)
    assert map_record(value).device_class is None


@pytest.mark.req("DATA-10")
def test_optional_text_is_kept_verbatim_with_its_spaces():
    record = map_record(raw(recall_status=" Terminated ", product_description="  two  spaces ",
                            action="Line 1\nLine 2", product_quantity="\t12 units"))
    assert record.recall_status == " Terminated "
    assert record.product_description == "  two  spaces "
    assert record.action == "Line 1\nLine 2"
    assert record.product_quantity == "\t12 units"


# ---------------------------------------------------------------- refusals

READ_FIELDS = [
    "product_res_number", "res_event_number", "cfres_id", "recall_status", "event_date_initiated",
    "event_date_posted", "event_date_terminated", "product_code", "root_cause_description",
    "reason_for_recall", "product_description", "action", "product_quantity",
]


@pytest.mark.req("DATA-10")
@pytest.mark.parametrize("value", [[], ["x"], 5, "text", None, 1.5, True])
def test_non_object_record_refused(value):
    assert code_of(value) == "bad_type"


@pytest.mark.req("DATA-10")
@pytest.mark.parametrize("name", READ_FIELDS)
@pytest.mark.parametrize("value", [5, 0, True, False, 2.5, ["x"], {"a": "b"}], ids=repr)
def test_read_field_of_wrong_type_refused(name, value):
    assert code_of(raw(**{name: value})) == "bad_type"


@pytest.mark.req("DATA-10")
@pytest.mark.parametrize("value", [[], ["2"], "2", 2, True], ids=repr)
def test_openfda_not_an_object_refused(value):
    assert code_of(raw(openfda=value)) == "bad_type"


@pytest.mark.req("DATA-10")
@pytest.mark.parametrize("value", [2, True, ["2"], {"c": "2"}, 2.0], ids=repr)
def test_device_class_of_wrong_type_refused(value):
    assert code_of(raw(device_class=value)) == "bad_type"


# One break per code, each touching a field no other break in its pair touches.
BREAKS = {
    "bad_type": ("action", 5),
    "missing_product_res_number": ("product_res_number", DELETE),
    "bad_product_res_number": ("product_res_number", "Z-113-2021"),
    "missing_event_number": ("res_event_number", "  "),
    "bad_event_number": ("res_event_number", "872590"),
    "bad_cfres_id": ("cfres_id", "18563A"),
    "missing_date_posted": ("event_date_posted", None),
    "bad_date": ("event_date_terminated", "2021-02-30"),
    "missing_product_code": ("product_code", ""),
    "bad_product_code": ("product_code", "QK1"),
    "unknown_device_class": ("device_class", "II"),
    "missing_root_cause": ("root_cause_description", DELETE),
    "unknown_root_cause": ("root_cause_description", "Employee Error"),
    "missing_reason": ("reason_for_recall", "\n"),
}
ORDER = list(BREAKS)


@pytest.mark.req("DATA-10")
@pytest.mark.parametrize("code", ORDER)
def test_each_code_alone(code):
    name, value = BREAKS[code]
    assert code_of(raw(**{name: value})) == code


@pytest.mark.req("DATA-10")
@pytest.mark.parametrize("first, second", [
    (a, b) for a, b in itertools.combinations(ORDER, 2) if BREAKS[a][0] != BREAKS[b][0]
])
def test_codes_are_checked_in_spec_order(first, second):
    value = raw(**{BREAKS[first][0]: BREAKS[first][1], BREAKS[second][0]: BREAKS[second][1]})
    assert code_of(value) == first


@pytest.mark.req("DATA-10")
@pytest.mark.parametrize("name, value, code", [
    ("product_res_number", "", "missing_product_res_number"),
    ("product_res_number", "   ", "missing_product_res_number"),
    ("product_res_number", None, "missing_product_res_number"),
    ("res_event_number", DELETE, "missing_event_number"),
    ("res_event_number", None, "missing_event_number"),
    ("event_date_posted", DELETE, "missing_date_posted"),
    ("event_date_posted", " ", "missing_date_posted"),
    ("product_code", DELETE, "missing_product_code"),
    ("product_code", None, "missing_product_code"),
    ("root_cause_description", "", "missing_root_cause"),
    ("root_cause_description", None, "missing_root_cause"),
    ("reason_for_recall", DELETE, "missing_reason"),
    ("reason_for_recall", None, "missing_reason"),
    ("reason_for_recall", "", "missing_reason"),
])
def test_every_empty_form_of_a_required_field(name, value, code):
    assert code_of(raw(**{name: value})) == code


@pytest.mark.req("DATA-10")
@pytest.mark.parametrize("value, ok", [
    ("Z-0000-0000", True), ("Z-9999-9999", True), ("Z-1132-2021", True),
    ("Z-113-2021", False), ("Z-11320-2021", False), ("Z-1132-202", False), ("Z-1132-20210", False),
    ("z-1132-2021", False), ("Y-1132-2021", False), ("Z1132-2021", False), ("Z-1132_2021", False),
    (" Z-1132-2021", False), ("Z-1132-2021 ", False), ("Z-1132-2021\n", False), ("ZZ-1132-2021", False),
    ("Z-11a2-2021", False), ("Z-١١٣٢-2021", False),
])
def test_product_recall_number_pattern(value, ok):
    if ok:
        record = map_record(raw(product_res_number=value))
        assert record.product_res_number == value and record.record_id == "RECALL-" + value
    else:
        assert code_of(raw(product_res_number=value)) == "bad_product_res_number"


@pytest.mark.req("DATA-10")
@pytest.mark.parametrize("value, ok", [
    ("00000", True), ("99999", True), ("12345", True),
    ("1234", False), ("123456", False), (" 12345", False), ("12345 ", False), ("1234a", False),
    ("12 45", False), ("١٢٣٤٥", False), ("+1234", False),
])
def test_event_number_is_exactly_five_digits(value, ok):
    if ok:
        assert map_record(raw(res_event_number=value)).res_event_number == value
    else:
        assert code_of(raw(res_event_number=value)) == "bad_event_number"


@pytest.mark.req("DATA-10")
@pytest.mark.parametrize("value, ok", [
    ("1", True), ("0", True), ("1234567890", True), ("0000000001", True),
    ("12345678901", False), ("12a", False), (" 12", False), ("12 ", False), ("-1", False), ("1.0", False),
    ("١٢", False),
])
def test_cfres_id_one_to_ten_digits(value, ok):
    if ok:
        assert map_record(raw(cfres_id=value)).cfres_id == value
    else:
        assert code_of(raw(cfres_id=value)) == "bad_cfres_id"


@pytest.mark.req("DATA-10")
@pytest.mark.parametrize("field", ["event_date_posted", "event_date_initiated", "event_date_terminated"])
@pytest.mark.parametrize("value", [
    "2021-02-30", "2023-02-29", "1900-02-29", "2021-13-01", "2021-00-10", "2021-01-00", "2021-01-32",
    "20210217", "2021-2-17", "2021-02-7", "21-02-17", "2021/02/17", "2021-02-17T00:00:00",
    " 2021-02-17", "2021-02-17 ", "0000-01-01", "2021-W07", "２０２１-02-17",
])
def test_bad_dates_refused_in_each_date_field(field, value):
    assert code_of(raw(**{field: value})) == "bad_date"


@pytest.mark.req("DATA-10")
@pytest.mark.parametrize("value, expected", [
    ("2024-02-29", date(2024, 2, 29)), ("2000-02-29", date(2000, 2, 29)), ("0001-01-01", date(1, 1, 1)),
    ("9999-12-31", date(9999, 12, 31)), ("2021-12-31", date(2021, 12, 31)),
])
def test_real_dates_accepted_in_each_date_field(value, expected):
    for field, attr in (("event_date_posted", "posted_on"), ("event_date_initiated", "initiated_on"),
                        ("event_date_terminated", "terminated_on")):
        assert getattr(map_record(raw(**{field: value})), attr) == expected


@pytest.mark.req("DATA-10")
def test_date_fields_are_checked_posted_then_initiated_then_terminated():
    both = raw(event_date_posted="2021-02-30", event_date_initiated="bad")
    assert code_of(both) == "bad_date"
    assert map_record(raw(event_date_initiated="2021-03-01")).initiated_on == date(2021, 3, 1)
    assert map_record(raw(event_date_terminated="2022-04-02")).terminated_on == date(2022, 4, 2)


@pytest.mark.req("DATA-10")
@pytest.mark.parametrize("value, ok", [
    ("AAA", True), ("ZZZ", True), ("QKP", True),
    ("AA", False), ("AAAA", False), ("aaa", False), ("AaA", False), ("A1A", False), (" AAA", False),
    ("AAA ", False), ("ÄAA", False),
])
def test_product_code_pattern(value, ok):
    if ok:
        assert map_record(raw(product_code=value)).product_code == value
    else:
        assert code_of(raw(product_code=value)) == "bad_product_code"


# ---------------------------------------------------------------- oracle (HARNESS.md -> Test strength -> Oracle)
# Written by a subagent given only the spec's text (2026-11-30, logs/critique/recall-download/
# oracles-from-subagent.py); copied here without changing its logic (only the table renamed to
# ORACLE_ROOT_CAUSES). It never imports the code under test.

import base64 as _oracle_base64  # noqa: E402,F401
import re  # noqa: E402

from hypothesis import HealthCheck, given, settings  # noqa: E402
from hypothesis import strategies as st  # noqa: E402

ORACLE_ROOT_CAUSES = (
    "Component change control",
    "Component design/selection",
    "Counterfeit",
    "Device Design",
    "Employee error",
    "Environmental control",
    "Equipment maintenance",
    "Error in labeling",
    "Finished device change control",
    "Incorrect or no expiration date",
    "Labeling Change Control",
    "Labeling False and Misleading",
    "Labeling design",
    "Labeling mix-ups",
    "Manufacturing material removal",
    "Material/Component Contamination",
    "Mixed-up of materials/components",
    "No Marketing Application",
    "Nonconforming Material/Component",
    "Other",
    "PMA",
    "Package design/selection",
    "Packaging",
    "Packaging change control",
    "Packaging process control",
    "Pending",
    "Process change control",
    "Process control",
    "Process design",
    "Radiation Control for Health and Safety Act",
    "Release of Material/Component prior to receiving test results",
    "Reprocessing Controls",
    "Software Design Change",
    "Software Manufacturing/Software Deployment",
    "Software change control",
    "Software design",
    "Software design (manufacturing process)",
    "Software in the Use Environment",
    "Storage",
    "Under Investigation by firm",
    "Unknown/Undetermined by firm",
    "Use error",
    "Vendor change control",
)
assert len(ORACLE_ROOT_CAUSES) == 43 and len(set(ORACLE_ROOT_CAUSES)) == 43


def oracle_map_record(raw):
    device_classes = ("1", "2", "3", "U", "N", "F")
    markers = ("(b)(4)", "(b)(6)")
    read_fields = (
        "product_res_number", "res_event_number", "cfres_id", "recall_status",
        "event_date_initiated", "event_date_posted", "event_date_terminated",
        "product_code", "root_cause_description", "reason_for_recall",
        "product_description", "action", "product_quantity",
    )

    # (a)
    if not isinstance(raw, dict):
        return ("error", "bad_type")
    for name in read_fields:
        if name in raw and raw[name] is not None and not isinstance(raw[name], str):
            return ("error", "bad_type")
    openfda = raw.get("openfda")
    if openfda is not None and not isinstance(openfda, dict):
        return ("error", "bad_type")
    device_class = None
    if isinstance(openfda, dict):
        device_class = openfda.get("device_class")
        if device_class is not None and not isinstance(device_class, str):
            return ("error", "bad_type")

    def get(name):
        return raw.get(name)

    def empty(value):
        return value is None or value.strip() == ""

    # (b)
    prn = get("product_res_number")
    if empty(prn):
        return ("error", "missing_product_res_number")
    if re.fullmatch(r"Z-[0-9]{4}-[0-9]{4}", prn) is None:
        return ("error", "bad_product_res_number")

    # (c)
    event = get("res_event_number")
    if empty(event):
        return ("error", "missing_event_number")
    if re.fullmatch(r"[0-9]{5}", event) is None:
        return ("error", "bad_event_number")

    # (d)
    cfres = get("cfres_id")
    if not empty(cfres) and re.fullmatch(r"[0-9]{1,10}", cfres) is None:
        return ("error", "bad_cfres_id")

    # (e)
    posted = get("event_date_posted")
    if empty(posted):
        return ("error", "missing_date_posted")
    initiated = get("event_date_initiated")
    terminated = get("event_date_terminated")
    parsed = {}
    for name, value in (("posted", posted), ("initiated", initiated), ("terminated", terminated)):
        if name != "posted" and empty(value):
            parsed[name] = None
            continue
        if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) is None:
            return ("error", "bad_date")
        try:
            parsed[name] = date.fromisoformat(value)
        except ValueError:
            return ("error", "bad_date")

    # (f)
    code = get("product_code")
    if empty(code):
        return ("error", "missing_product_code")
    if re.fullmatch(r"[A-Z]{3}", code) is None:
        return ("error", "bad_product_code")

    # (g)
    if not empty(device_class) and device_class not in device_classes:
        return ("error", "unknown_device_class")

    # (h)
    root = get("root_cause_description")
    if empty(root):
        return ("error", "missing_root_cause")
    if root not in ORACLE_ROOT_CAUSES:
        return ("error", "unknown_root_cause")

    # (i)
    reason = get("reason_for_recall")
    if empty(reason):
        return ("error", "missing_reason")

    def optional(value):
        return None if empty(value) else value

    recall_status = optional(get("recall_status"))
    product_description = optional(get("product_description"))
    action = optional(get("action"))
    product_quantity = optional(get("product_quantity"))

    texts = [t for t in (recall_status, reason, product_description, action, product_quantity)
             if t is not None]
    found = tuple(m for m in markers if any(m in t.lower() for t in texts))

    fields = (
        "RECALL-" + prn,
        "fda_device_recall",
        "1",
        prn,
        event,
        optional(cfres),
        recall_status,
        parsed["initiated"],
        parsed["posted"],
        parsed["terminated"],
        code,
        optional(device_class),
        root,
        reason,
        product_description,
        action,
        product_quantity,
        found,
    )
    return ("ok", fields)


MISSING = object()
GOOD_VALUES = {
    "product_res_number": "Z-1132-2021", "res_event_number": "87259", "cfres_id": "185635",
    "recall_status": "Terminated", "event_date_initiated": "2021-01-11", "event_date_posted": "2021-02-17",
    "event_date_terminated": "2021-12-03", "product_code": "QKP", "root_cause_description": "Employee error",
    "reason_for_recall": "Reason (b)(4) here", "product_description": "Fictiva set", "action": "Letter sent",
    "product_quantity": "10 units",
}
EDGE_VALUES = {
    "product_res_number": ["Z-0000-9999", "Z-113-2021", "z-1132-2021", "Z-1132-2021 ", "", " ", None, MISSING,
                           "jane.roe@example.com", "Z-١١٣٢-2021"],
    "res_event_number": ["00000", "99999", "8725", "872590", " 87259", "", None, MISSING, "8725a"],
    "cfres_id": ["1", "1234567890", "12345678901", "12a", "", " ", None, MISSING],
    "recall_status": [" Terminated ", "(B)(6) open", "", None, MISSING],
    "event_date_initiated": ["2024-02-29", "2023-02-29", "20210111", "2021-1-11", "", " ", None, MISSING],
    "event_date_posted": ["2000-02-29", "1900-02-29", "2021-13-01", "", " ", None, MISSING],
    "event_date_terminated": ["0001-01-01", "2021-12-32", "2021-12-03T00:00:00", "", None, MISSING],
    "product_code": ["ZZZ", "QK", "QKPP", "qkp", "QK1", "", None, MISSING],
    "root_cause_description": list(ORACLE_ROOT_CAUSES) + ["employee error", "Employee error ", "Training", "", " ",
                                                          None, MISSING],
    "reason_for_recall": ["x", "  spaced  ", "", "\n", None, MISSING],
    "product_description": ["(B)(4)", "(b)(6) and (B)(4)", "", None, MISSING],
    "action": ["(b)(6)", "(b) (6)", "", "\t", None, MISSING],
    "product_quantity": ["(b)(4)", "", None, MISSING],
}
WRONG_TYPES = [5, 0, True, 1.5, ["x"], {"a": "b"}]
DROPPED_VALUES = [MISSING, MISSING, "Jane Roe (b)(6)", None, 5, ["x"], {"a": "(b)(4)"}]
OPENFDA_VALUES = [MISSING, None, {}, [], "2", {"device_name": "(b)(6)"}] + [
    {"device_class": value, "fei_number": ["1"]} for value in
    ["1", "2", "3", "U", "N", "F", "2", "2", "2", "2", "II", "u", "", " ", None, 2, ["2"], "4"]]


@st.composite
def raw_records(draw):
    if draw(st.sampled_from([False] * 40 + [True])):
        return draw(st.sampled_from([None, [], "x", 5, ["a"]]))
    value = {}
    for name, good in GOOD_VALUES.items():
        item = draw(st.sampled_from(EDGE_VALUES[name])) if draw(st.sampled_from([False] * 7 + [True])) else good
        if item is not MISSING:
            value[name] = item
    if draw(st.sampled_from([False] * 12 + [True])):
        value[draw(st.sampled_from(sorted(GOOD_VALUES)))] = draw(st.sampled_from(WRONG_TYPES))
    openfda = draw(st.sampled_from(OPENFDA_VALUES))
    if openfda is not MISSING:
        value["openfda"] = copy.deepcopy(openfda)
    for name in ("recalling_firm", "additional_info_contact", "address_1", "code_info", "unknown_field"):
        item = draw(st.sampled_from(DROPPED_VALUES))
        if item is not MISSING:
            value[name] = item
    return value


def implementation_result(value):
    try:
        record = map_record(value)
    except RecallMappingError as error:
        return ("error", error.code)
    return ("ok", tuple(getattr(record, name) for name in FIELD_ORDER))


@pytest.mark.req("DATA-10", "DATA-11")
@settings(max_examples=4000, derandomize=True, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(raw_records())
def test_map_record_agrees_with_the_oracle(value):
    before = copy.deepcopy(value)
    assert implementation_result(value) == oracle_map_record(copy.deepcopy(value))
    assert value == before


@pytest.mark.req("DATA-10")
def test_the_oracle_sees_both_outcomes():
    assert oracle_map_record(raw())[0] == "ok"
    assert oracle_map_record(raw(product_code="qkp")) == ("error", "bad_product_code")
