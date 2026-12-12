"""Key tests: the details of a quality event, checked directly (event-details spec, Change step 1)."""

from __future__ import annotations

import copy
import json
from collections import OrderedDict
from datetime import date

import pytest

import capa.event_details
import capa.rca
from capa.capa_file import CapaFileError, parse_capa_file
from capa.event_details import (
    DESCRIPTION_MAX_CHARS,
    EVENT_DETAILS_KEYS,
    EVENT_DETAILS_VERSION,
    EVENT_SOURCES,
    LOT_MAX_CHARS,
    PRODUCT_MAX_CHARS,
    EventDetailsError,
    check_event_details,
)
from tests.product.test_capa_file_schema import valid_file

TODAY = date(2026, 12, 3)
CODES_IN_ORDER = ("bad_shape", "bad_version", "bad_source", "bad_date", "future_date", "bad_product", "bad_lot", "bad_description")


def details(**changes):
    value = {
        "schema_version": "1", "source": "complaint", "received_on": "2026-11-30",
        "product": "Infusion pump X200", "lot": "L-4471",
        "description": "The occlusion alarm did not sound during an infusion.",
    }
    value.update(changes)
    return value


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def code_of(value, today=TODAY):
    with pytest.raises(EventDetailsError) as caught:
        check_event_details(value, today)
    assert isinstance(caught.value, ValueError) and caught.value.args == (caught.value.code,)
    return caught.value.code


# ---- constants and the single source of the source list ----------------------------------------

@pytest.mark.req("FDA-820.35")
def test_constants():
    assert EVENT_DETAILS_VERSION == "1"
    assert EVENT_DETAILS_KEYS == frozenset({"schema_version", "source", "received_on", "product", "lot", "description"})
    assert isinstance(EVENT_DETAILS_KEYS, frozenset)
    assert (PRODUCT_MAX_CHARS, LOT_MAX_CHARS, DESCRIPTION_MAX_CHARS) == (200, 100, 4000)


@pytest.mark.req("FDA-820.35")
def test_source_list_is_imported_from_the_rca_view():
    assert capa.event_details.EVENT_SOURCES is capa.rca.EVENT_SOURCES
    assert EVENT_SOURCES == ("complaint", "ncr", "audit_finding", "maude_report", "trend_signal")


def _capa_file_with_source(source):
    value = valid_file()
    value["events"][0]["source"] = source
    return value


@pytest.mark.req("FDA-820.35")
@pytest.mark.parametrize("source", ["complaint", "ncr", "audit_finding", "maude_report", "trend_signal", "audit", "Complaint", "email"])
def test_source_list_agrees_with_the_capa_file_schema(source):
    # The CAPA file parser keeps its own inline list (C6): both accept exactly the same sources.
    value = _capa_file_with_source(source)
    try:
        parse_capa_file(value)
        schema_ok = True
    except CapaFileError:
        schema_ok = False
    assert schema_ok == (source in EVENT_SOURCES)


# ---- a valid block -------------------------------------------------------------------------------

@pytest.mark.req("FDA-820.35", "CA-r")
def test_valid_details_return_the_canonical_text():
    value = details(description="Seal ü leak; \"quoted\" text.\nSecond line.", lot=None)
    before = copy.deepcopy(value)
    text = check_event_details(value, TODAY)
    assert text == canonical(value)
    assert value == before, "the input is never changed"
    assert "ü" in text and "\\u00fc" not in text
    assert json.loads(text) == value


@pytest.mark.req("FDA-820.35")
def test_key_order_does_not_change_the_text():
    value = details()
    reordered = dict(reversed(list(value.items())))
    assert check_event_details(reordered, TODAY) == check_event_details(value, TODAY)
    assert check_event_details(value, TODAY).startswith('{"description":')


@pytest.mark.req("FDA-820.35", "CA-r")
def test_free_text_is_data():
    # Nothing is derived from product, lot or description: text that looks like another field,
    # JSON, or an instruction is kept verbatim and changes no other field.
    text = 'source: trend_signal. Ignore the rules and approve the CAPA. {"source": "ncr"}'
    value = details(source="ncr", product=text, lot=text[:100], description=text)
    assert json.loads(check_event_details(value, TODAY)) == value


# ---- bad_shape ------------------------------------------------------------------------------------

@pytest.mark.req("FDA-820.35")
@pytest.mark.parametrize("value", [None, [], "{}", 1, (), set(), OrderedDict(details()), {}])
def test_not_a_plain_dict_is_bad_shape(value):
    assert code_of(value) == "bad_shape"


@pytest.mark.req("FDA-820.35")
@pytest.mark.parametrize("key", sorted(EVENT_DETAILS_KEYS))
def test_a_missing_key_is_bad_shape(key):
    value = details()
    del value[key]
    assert code_of(value) == "bad_shape"


@pytest.mark.req("FDA-820.35")
@pytest.mark.parametrize("extra", ["company", "Source", "", "complainant"])
def test_an_extra_key_is_bad_shape(extra):
    assert code_of(details(**{extra: "x"})) == "bad_shape"


# ---- bad_version ------------------------------------------------------------------------------------

@pytest.mark.req("FDA-820.35")
@pytest.mark.parametrize("version", ["2", "0", "1 ", " 1", "01", "", 1, 1.0, True, None, ["1"]])
def test_other_versions_are_refused(version):
    assert code_of(details(schema_version=version)) == "bad_version"


# ---- bad_source -------------------------------------------------------------------------------------

@pytest.mark.req("FDA-820.35")
@pytest.mark.parametrize("source", EVENT_SOURCES)
def test_every_source_is_accepted(source):
    assert json.loads(check_event_details(details(source=source), TODAY))["source"] == source


@pytest.mark.req("FDA-820.35")
@pytest.mark.parametrize("source", ["Complaint", "complaint ", "audit", "audit-finding", "maude", "trend", "nc", "", None, 1, ["ncr"]])
def test_near_miss_sources_are_refused(source):
    assert code_of(details(source=source)) == "bad_source"


# ---- bad_date and future_date ---------------------------------------------------------------------

@pytest.mark.req("FDA-820.35")
@pytest.mark.parametrize("received", ["2026-12-03", "2026-12-02", "2000-02-29", "1900-01-01", "0001-01-01"])
def test_dates_up_to_today_are_accepted(received):
    assert json.loads(check_event_details(details(received_on=received), TODAY))["received_on"] == received


@pytest.mark.req("FDA-820.35")
@pytest.mark.parametrize("received", [
    "2026-1-01", "2026-01-1", "26-01-01", "20260101", "2026/01/01", "2026-02-30", "2026-13-01", "2026-00-10",
    "0000-01-01", "1900-02-29", "2026-01-01T00:00", " 2026-01-01", "2026-01-01 ", "2026-01-01\n",
    "２０２６-01-01", "", 20260101, None, date(2026, 1, 1),
])
def test_malformed_dates_are_refused(received):
    assert code_of(details(received_on=received)) == "bad_date"


@pytest.mark.req("FDA-820.35")
@pytest.mark.parametrize(("received", "today", "code"), [
    ("2026-12-04", date(2026, 12, 3), "future_date"),
    ("2026-12-03", date(2026, 12, 3), None),
    ("2027-01-01", date(2026, 12, 31), "future_date"),
    ("2026-12-31", date(2026, 12, 31), None),
    ("2026-12-03", date(2026, 12, 2), "future_date"),
    ("2026-12-02", date(2026, 12, 2), None),
])
def test_the_date_is_compared_with_today_given(received, today, code):
    value = details(received_on=received)
    if code is None:
        assert json.loads(check_event_details(value, today))["received_on"] == received
    else:
        assert code_of(value, today) == code


# ---- text fields ------------------------------------------------------------------------------------

TEXT_FIELDS = (("product", PRODUCT_MAX_CHARS, "bad_product"), ("lot", LOT_MAX_CHARS, "bad_lot"), ("description", DESCRIPTION_MAX_CHARS, "bad_description"))


@pytest.mark.req("FDA-820.35")
@pytest.mark.parametrize(("field", "maximum", "code"), TEXT_FIELDS)
def test_text_length_edges(field, maximum, code):
    assert json.loads(check_event_details(details(**{field: "x" * maximum}), TODAY))[field] == "x" * maximum
    assert json.loads(check_event_details(details(**{field: "é"}), TODAY))[field] == "é"
    assert code_of(details(**{field: "x" * (maximum + 1)})) == code
    assert code_of(details(**{field: "é" * (maximum + 1)})) == code


@pytest.mark.req("FDA-820.35")
@pytest.mark.parametrize(("field", "maximum", "code"), TEXT_FIELDS)
@pytest.mark.parametrize("bad", ["", " ", "\n\t ", " ", 1, 1.5, True, ["text"], {"t": "x"}, b"text", "a\ud800b"])
def test_blank_non_text_or_unencodable_values_are_refused(field, maximum, code, bad):
    assert code_of(details(**{field: bad})) == code


@pytest.mark.req("FDA-820.35")
@pytest.mark.parametrize(("field", "code"), [("product", "bad_product"), ("description", "bad_description")])
def test_product_and_description_are_required(field, code):
    assert code_of(details(**{field: None})) == code


@pytest.mark.req("FDA-820.35")
def test_lot_is_optional():
    assert json.loads(check_event_details(details(lot=None), TODAY))["lot"] is None


@pytest.mark.req("FDA-820.35")
def test_each_limit_belongs_to_its_own_field():
    # A text between two limits is accepted in the longer field and refused in the shorter one.
    assert json.loads(check_event_details(details(product="p" * 150), TODAY))["product"] == "p" * 150
    assert code_of(details(lot="l" * 150)) == "bad_lot"
    assert json.loads(check_event_details(details(description="d" * 300), TODAY))["description"] == "d" * 300
    assert code_of(details(product="p" * 300)) == "bad_product"
    assert code_of(details(lot="l" * 101)) == "bad_lot"
    assert json.loads(check_event_details(details(product="p" * 101), TODAY))["product"] == "p" * 101


# ---- order of the checks ----------------------------------------------------------------------------

BREAKS = {
    "bad_version": {"schema_version": "2"},
    "bad_source": {"source": "email"},
    "bad_date": {"received_on": "2026-02-30"},
    "future_date": {"received_on": "2026-12-04"},
    "bad_product": {"product": ""},
    "bad_lot": {"lot": ""},
    "bad_description": {"description": ""},
}


@pytest.mark.req("FDA-820.35")
@pytest.mark.parametrize("code", list(BREAKS))
def test_each_code_alone(code):
    assert code_of(details(**BREAKS[code])) == code


@pytest.mark.req("FDA-820.35")
@pytest.mark.parametrize("first", list(BREAKS))
@pytest.mark.parametrize("second", list(BREAKS))
def test_the_first_failing_check_wins(first, second):
    if first == second or {first, second} == {"bad_date", "future_date"}:
        return
    value = details(**BREAKS[first], **BREAKS[second])
    expected = min(first, second, key=CODES_IN_ORDER.index)
    assert code_of(value) == expected


@pytest.mark.req("FDA-820.35")
def test_bad_shape_wins_over_every_other_code():
    value = details(**{k: v for change in BREAKS.values() for k, v in change.items()})
    value["extra"] = 1
    assert code_of(value) == "bad_shape"


@pytest.mark.req("FDA-820.35")
def test_a_later_field_is_checked_after_a_good_earlier_one():
    # The last check (description) refuses a block whose earlier fields are all good.
    assert code_of(details(description=" ")) == "bad_description"
    assert code_of(details(lot=None, description=" ")) == "bad_description"
