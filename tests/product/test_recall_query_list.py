"""Key test (spec 2026-11-30-recall-download): the recall query list and its URLs (DATA-9).

The list format and every refusal; the shipped list v1 pinned by sha256, entry by entry; the
approved sha256 written in the module; `build_url` and `encode_term` exactly as the spec writes
them, for every shipped query and every root-cause value.
Offline only. Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import hashlib
import urllib.parse
from dataclasses import fields
from datetime import date, datetime
from pathlib import Path

import pytest

import capa.recalls as recalls
from capa.recalls import (
    API_URL,
    QUERY_LIST_PATH,
    QUERY_LIST_SHA256,
    ROOT_CAUSES,
    QueryList,
    QueryListError,
    RecallQuery,
    build_url,
    encode_term,
    load_query_list,
)

SHIPPED_SHA256 = "107eeabd9f5ed658a55da774afc5ec29c98917c463521dce2606dfcdadbe7999"
WINDOW = (date(2021, 1, 1), date(2024, 12, 31))
SHIPPED = (
    ("employee-error", "Employee error", "Employee+error"),
    ("use-error", "Use error", "Use+error"),
    ("nonconforming-material-component", "Nonconforming Material/Component", "Nonconforming+Material%2FComponent"),
    ("vendor-change-control", "Vendor change control", "Vendor+change+control"),
    ("material-component-contamination", "Material/Component Contamination", "Material%2FComponent+Contamination"),
    ("under-investigation-by-firm", "Under Investigation by firm", "Under+Investigation+by+firm"),
    ("unknown-undetermined-by-firm", "Unknown/Undetermined by firm", "Unknown%2FUndetermined+by+firm"),
    ("process-control", "Process control", "Process+control"),
    ("process-design", "Process design", "Process+design"),
    ("device-design", "Device Design", "Device+Design"),
    ("software-design", "Software design", "Software+design"),
    ("labeling-mix-ups", "Labeling mix-ups", "Labeling+mix%2Dups"),
    ("equipment-maintenance", "Equipment maintenance", "Equipment+maintenance"),
)
ALL_43 = (
    "Component change control", "Component design/selection", "Counterfeit", "Device Design",
    "Employee error", "Environmental control", "Equipment maintenance", "Error in labeling",
    "Finished device change control", "Incorrect or no expiration date", "Labeling Change Control",
    "Labeling False and Misleading", "Labeling design", "Labeling mix-ups",
    "Manufacturing material removal", "Material/Component Contamination",
    "Mixed-up of materials/components", "No Marketing Application",
    "Nonconforming Material/Component", "Other", "PMA", "Package design/selection", "Packaging",
    "Packaging change control", "Packaging process control", "Pending", "Process change control",
    "Process control", "Process design", "Radiation Control for Health and Safety Act",
    "Release of Material/Component prior to receiving test results", "Reprocessing Controls",
    "Software Design Change", "Software Manufacturing/Software Deployment",
    "Software change control", "Software design", "Software design (manufacturing process)",
    "Software in the Use Environment", "Storage", "Under Investigation by firm",
    "Unknown/Undetermined by firm", "Use error", "Vendor change control",
)

GOOD_ENTRY = {
    "query_id": '"employee-error"',
    "root_cause": '"Employee error"',
    "posted_from": "2021-01-01",
    "posted_to": "2024-12-31",
    "limit": "50",
}
SECOND_ENTRY = {
    "query_id": '"use-error"',
    "root_cause": '"Use error"',
    "posted_from": "2022-03-04",
    "posted_to": "2023-05-06",
    "limit": "7",
}


def toml_text(entries, *, version='"1"', top_extra=""):
    lines = [f"list_version = {version}", top_extra, ""]
    for entry in entries:
        lines.append("[[query]]")
        lines.extend(f"{key} = {value}" for key, value in entry.items())
        lines.append("")
    return "\n".join(lines)


def write(tmp_path, text, name="list.toml"):
    path = tmp_path / name
    path.write_bytes(text.encode("utf-8") if isinstance(text, str) else text)
    return path


def with_entry(**changes):
    entry = dict(GOOD_ENTRY)
    for key, value in changes.items():
        if value is None:
            entry.pop(key)
        else:
            entry[key] = value
    return entry


def code_of(path):
    with pytest.raises(QueryListError) as error:
        load_query_list(path)
    return error.value.code


# ---------------------------------------------------------------- shipped list v1

@pytest.mark.req("DATA-9")
def test_shipped_list_is_pinned_by_its_sha256():
    raw = QUERY_LIST_PATH.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == SHIPPED_SHA256
    assert QUERY_LIST_SHA256 == SHIPPED_SHA256
    assert QUERY_LIST_PATH == (Path(recalls.__file__).resolve().parent / "recall_query_list_v1.toml")
    assert QUERY_LIST_PATH == Path("capa/recall_query_list_v1.toml").resolve()


@pytest.mark.req("DATA-9")
def test_shipped_list_entries_exactly():
    query_list = load_query_list(QUERY_LIST_PATH)
    assert isinstance(query_list, QueryList)
    assert query_list.version == "1"
    assert query_list.sha256 == SHIPPED_SHA256
    assert isinstance(query_list.queries, tuple)
    assert query_list.queries == tuple(
        RecallQuery(query_id, cause, WINDOW[0], WINDOW[1], 50) for query_id, cause, _ in SHIPPED
    )


@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("position", range(len(SHIPPED)))
def test_shipped_query_urls_exactly(position):
    query = load_query_list(QUERY_LIST_PATH).queries[position]
    encoded = SHIPPED[position][2]
    assert build_url(query) == (
        "https://api.fda.gov/device/recall.json?search=root_cause_description.exact:%22"
        + encoded
        + "%22+AND+event_date_posted:[20210101+TO+20241231]&sort=event_date_posted:asc&limit=50"
    )


@pytest.mark.req("DATA-9")
def test_dataclass_fields_in_spec_order():
    assert [f.name for f in fields(RecallQuery)] == ["query_id", "root_cause", "posted_from", "posted_to", "limit"]
    assert [f.name for f in fields(QueryList)] == ["version", "sha256", "queries"]
    with pytest.raises(Exception):
        load_query_list(QUERY_LIST_PATH).queries[0].limit = 1  # frozen


@pytest.mark.req("DATA-9", "DATA-11")
def test_root_cause_table_is_the_43_values_in_order():
    assert ROOT_CAUSES == ALL_43
    assert isinstance(ROOT_CAUSES, tuple) and len(set(ROOT_CAUSES)) == 43
    assert API_URL == "https://api.fda.gov/device/recall.json"


# ---------------------------------------------------------------- build_url / encode_term

@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("cause", ALL_43)
def test_every_root_cause_round_trips_through_the_url(cause):
    url = build_url(RecallQuery("q", cause, date(2022, 2, 3), date(2023, 4, 5), 9))
    prefix = f"{API_URL}?search=root_cause_description.exact:%22"
    suffix = "%22+AND+event_date_posted:[20220203+TO+20230405]&sort=event_date_posted:asc&limit=9"
    assert url.startswith(prefix) and url.endswith(suffix)
    term = url[len(prefix):-len(suffix)]
    assert term == encode_term(cause)
    assert urllib.parse.unquote_plus(term) == cause
    assert all(char.isascii() and (char.isalnum() or char in "+%") for char in term)


@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("text, expected", [
    ("Employee error", "Employee+error"),
    ("Software design (manufacturing process)", "Software+design+%28manufacturing+process%29"),
    ("Labeling mix-ups", "Labeling+mix%2Dups"),
    ("a/b", "a%2Fb"),
    ("A_z.0", "A%5Fz%2E0"),
    ("é", "%C3%A9"),
    ("€", "%E2%82%AC"),
    ('"', "%22"),
    ("+", "%2B"),
    ("%", "%25"),
    ("  ", "++"),
    ("09azAZ", "09azAZ"),
    ("", ""),
    ("\t", "%09"),
])
def test_encode_term(text, expected):
    assert encode_term(text) == expected


@pytest.mark.req("DATA-9")
def test_url_uses_each_query_field_and_no_other():
    base = RecallQuery("employee-error", "Employee error", date(2021, 1, 2), date(2024, 11, 30), 37)
    url = build_url(base)
    assert "20210102" in url and "20241130" in url and url.endswith("&limit=37")
    assert "employee-error" not in url and "api_key" not in url
    other_id = RecallQuery("another-id", "Employee error", date(2021, 1, 2), date(2024, 11, 30), 37)
    assert build_url(other_id) == url
    swapped = RecallQuery("employee-error", "Employee error", date(2021, 1, 2), date(2021, 1, 2), 37)
    assert "[20210102+TO+20210102]" in build_url(swapped)


@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("limit", [1, 1000])
def test_limit_edges_accepted(limit):
    assert build_url(RecallQuery("q", "Use error", date(2021, 1, 1), date(2021, 1, 1), limit)).endswith(f"&limit={limit}")


@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("query", [
    RecallQuery("q", "Use error", date(2021, 1, 1), date(2021, 1, 1), 0),
    RecallQuery("q", "Use error", date(2021, 1, 1), date(2021, 1, 1), 1001),
    RecallQuery("q", "Use error", date(2021, 1, 1), date(2021, 1, 1), -1),
    RecallQuery("q", "Use error", date(2021, 1, 1), date(2021, 1, 1), True),
    RecallQuery("q", "Use error", date(2021, 1, 1), date(2021, 1, 1), 50.0),
    RecallQuery("q", "Use error", date(2021, 1, 1), date(2021, 1, 1), "50"),
    RecallQuery("q", "Use error", date(2021, 1, 2), date(2021, 1, 1), 50),
    RecallQuery("q", "Use error", datetime(2021, 1, 1), date(2021, 1, 2), 50),
    RecallQuery("q", "Use error", date(2021, 1, 1), datetime(2021, 1, 2), 50),
    RecallQuery("q", "Use error", "2021-01-01", date(2021, 1, 2), 50),
    RecallQuery("q", "use error", date(2021, 1, 1), date(2021, 1, 2), 50),
    RecallQuery("q", "Use error ", date(2021, 1, 1), date(2021, 1, 2), 50),
    RecallQuery("q", "Training", date(2021, 1, 1), date(2021, 1, 2), 50),
    RecallQuery("q", None, date(2021, 1, 1), date(2021, 1, 2), 50),
])
def test_build_url_refuses(query):
    with pytest.raises(ValueError):
        build_url(query)


@pytest.mark.req("DATA-9")
def test_build_url_refuses_a_lookalike_object():
    class Lookalike:
        query_id = "q"
        root_cause = "Use error"
        posted_from = date(2021, 1, 1)
        posted_to = date(2021, 1, 2)
        limit = 5

    with pytest.raises(ValueError):
        build_url(Lookalike())


# ---------------------------------------------------------------- load_query_list

@pytest.mark.req("DATA-9")
def test_loads_a_good_list_in_file_order_with_its_sha256(tmp_path):
    text = toml_text([SECOND_ENTRY, GOOD_ENTRY], version='"12"')
    path = write(tmp_path, text)
    query_list = load_query_list(path)
    assert query_list.version == "12"
    assert query_list.sha256 == hashlib.sha256(text.encode("utf-8")).hexdigest()
    assert query_list.queries == (
        RecallQuery("use-error", "Use error", date(2022, 3, 4), date(2023, 5, 6), 7),
        RecallQuery("employee-error", "Employee error", date(2021, 1, 1), date(2024, 12, 31), 50),
    )
    commented = write(tmp_path, "# note\n" + text, "commented.toml")
    other = load_query_list(commented)
    assert other.queries == query_list.queries and other.sha256 != query_list.sha256


@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("entry", [
    with_entry(query_id='"' + "a" * 60 + '"'),
    with_entry(query_id='"a"'),
    with_entry(query_id='"a1-b2-c3"'),
    with_entry(limit="1"),
    with_entry(limit="1000"),
    with_entry(posted_from="2024-12-31"),
])
def test_accepted_edges(tmp_path, entry):
    assert len(load_query_list(write(tmp_path, toml_text([entry]))).queries) == 1


@pytest.mark.req("DATA-9")
def test_missing_or_unreadable_list(tmp_path):
    assert code_of(tmp_path / "absent.toml") == "missing_list"
    folder = tmp_path / "folder.toml"
    folder.mkdir()
    assert code_of(folder) == "missing_list"


BAD_LISTS = {
    "not utf-8": b"list_version = \"1\"\n# \xff\n",
    "not toml": "list_version = \n",
    "extra top key": toml_text([GOOD_ENTRY], top_extra='note = "x"'),
    "no query key": 'list_version = "1"\n',
    "no version": toml_text([GOOD_ENTRY]).replace('list_version = "1"', ""),
    "version int": toml_text([GOOD_ENTRY], version="1"),
    "version 0": toml_text([GOOD_ENTRY], version='"0"'),
    "version 01": toml_text([GOOD_ENTRY], version='"01"'),
    "version 1a": toml_text([GOOD_ENTRY], version='"1a"'),
    "version empty": toml_text([GOOD_ENTRY], version='""'),
    "query empty array": 'list_version = "1"\nquery = []\n',
    "query a table": 'list_version = "1"\n[query]\nquery_id = "a"\n',
    "query a string": 'list_version = "1"\nquery = "a"\n',
    "query array of ints": 'list_version = "1"\nquery = [1]\n',
    "extra entry key": toml_text([with_entry(note='"x"')]),
    "missing query_id": toml_text([with_entry(query_id=None)]),
    "missing root_cause": toml_text([with_entry(root_cause=None)]),
    "missing posted_from": toml_text([with_entry(posted_from=None)]),
    "missing posted_to": toml_text([with_entry(posted_to=None)]),
    "missing limit": toml_text([with_entry(limit=None)]),
    "query_id upper": toml_text([with_entry(query_id='"Employee-error"')]),
    "query_id underscore": toml_text([with_entry(query_id='"employee_error"')]),
    "query_id double dash": toml_text([with_entry(query_id='"a--b"')]),
    "query_id leading dash": toml_text([with_entry(query_id='"-a"')]),
    "query_id trailing dash": toml_text([with_entry(query_id='"a-"')]),
    "query_id empty": toml_text([with_entry(query_id='""')]),
    "query_id 61": toml_text([with_entry(query_id='"' + "a" * 61 + '"')]),
    "query_id int": toml_text([with_entry(query_id="5")]),
    "root cause lower": toml_text([with_entry(root_cause='"employee error"')]),
    "root cause trailing space": toml_text([with_entry(root_cause='"Employee error "')]),
    "root cause unknown": toml_text([with_entry(root_cause='"Training"')]),
    "root cause int": toml_text([with_entry(root_cause="3")]),
    "posted_from string": toml_text([with_entry(posted_from='"2021-01-01"')]),
    "posted_to string": toml_text([with_entry(posted_to='"2024-12-31"')]),
    "posted_from datetime": toml_text([with_entry(posted_from="2021-01-01T00:00:00")]),
    "posted_to datetime": toml_text([with_entry(posted_to="2024-12-31T00:00:00Z")]),
    "posted_from after posted_to": toml_text([with_entry(posted_from="2025-01-01")]),
    "limit 0": toml_text([with_entry(limit="0")]),
    "limit 1001": toml_text([with_entry(limit="1001")]),
    "limit negative": toml_text([with_entry(limit="-5")]),
    "limit bool": toml_text([with_entry(limit="true")]),
    "limit float": toml_text([with_entry(limit="50.0")]),
    "limit string": toml_text([with_entry(limit='"50"')]),
    "duplicate query_id": toml_text([GOOD_ENTRY, dict(SECOND_ENTRY, query_id='"employee-error"')]),
    "duplicate root_cause": toml_text([GOOD_ENTRY, dict(SECOND_ENTRY, root_cause='"Employee error"')]),
    "bad second entry": toml_text([GOOD_ENTRY, dict(SECOND_ENTRY, limit="0")]),
    "bad second entry key": toml_text([GOOD_ENTRY, dict(SECOND_ENTRY, extra='"x"')]),
}


@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("name", sorted(BAD_LISTS))
def test_bad_lists_refused(tmp_path, name):
    assert code_of(write(tmp_path, BAD_LISTS[name])) == "bad_list"


@pytest.mark.req("DATA-9")
def test_loading_does_not_check_approval(tmp_path):
    query_list = load_query_list(write(tmp_path, toml_text([GOOD_ENTRY])))
    assert query_list.sha256 != QUERY_LIST_SHA256
