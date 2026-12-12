"""Key test (spec 2026-11-20-maude-download): a MAUDE snapshot carries its provenance and is never trusted without it.

Offline only: every download uses a fake fetch; the network is blocked in all tests
(tests/conftest.py). Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
from datetime import date, datetime, timedelta, timezone

import pytest

from capa.maude import (
    CREDIT_LINE,
    MaudeQuery,
    SnapshotError,
    SnapshotImport,
    build_url,
    event_to_dict,
    load_snapshot,
    map_report,
    snapshot_record,
)
import ingest.maude_download as downloader
from ingest.maude_download import DownloadError, default_fetch, download_snapshot

QUERY = MaudeQuery("FRN", date(2025, 1, 1), date(2025, 3, 31), 1000)
URL = (
    "https://api.fda.gov/device/event.json?search=device.device_report_product_code:FRN"
    "+AND+date_received:[20250101+TO+20250331]&sort=date_received:asc&limit=1000"
)
NOW = datetime(2026, 11, 20, 10, 15, 0, tzinfo=timezone.utc)
SNAPSHOT_ID = "frn-20261120t101500z"
META = {
    "disclaimer": "Do not rely on openFDA to make decisions regarding medical care.",
    "terms": "https://open.fda.gov/terms/",
    "license": "https://open.fda.gov/license/",
    "last_updated": "2026-11-14",
    "results": {"skip": 0, "limit": 1000, "total": 4321},
}


MAUDE_LIMITS = (
    "MAUDE reports are passive, unverified reports: no event rates or causation can be derived from them."
)


def report(key: str) -> dict:
    return {
        "mdr_report_key": key,
        "date_received": "20250102",
        "event_type": "Malfunction",
        "device": [{"device_report_product_code": "FRN", "manufacturer_d_name": "EXAMPLE MEDICAL INC."}],
        "mdr_text": [{"text_type_code": "Description of Event or Problem", "text": f"REPORT {key}."}],
        "manufacturer_contact_f_name": "SENTINEL-NAME",
    }


RESULTS = [report("1001"), report("1002"), {"mdr_report_key": "1003", "event_type": "Death"}, report("1001")]
BODY = json.dumps({"meta": META, "results": RESULTS}, indent=1).encode("utf-8")


@pytest.fixture(autouse=True)
def data_root(tmp_path, monkeypatch):
    """Every download in this file writes under tmp_path, which stands in for data/maude."""
    monkeypatch.setattr(downloader, "DATA_ROOT", tmp_path)
    return tmp_path


class FakeFetch:
    def __init__(self, answer: bytes | Exception = BODY) -> None:
        self.answer = answer
        self.calls: list[tuple[str, float]] = []

    def __call__(self, url: str, timeout: float) -> bytes:
        self.calls.append((url, timeout))
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def download(out_dir, fetch=None, now=NOW):
    return download_snapshot(QUERY, out_dir, fetch=fetch or FakeFetch(), now=lambda: now)


def expected_provenance() -> dict:
    return {
        "snapshot_id": SNAPSHOT_ID,
        "source_url": URL,
        "query": {"product_code": "FRN", "received_from": "2025-01-01", "received_to": "2025-03-31", "limit": 1000},
        "downloaded_at": "2026-11-20T10:15:00Z",
        "response_sha256": hashlib.sha256(BODY).hexdigest(),
        "response_bytes": len(BODY),
        "openfda_last_updated": "2026-11-14",
        "results_total": 4321,
        "results_returned": 4,
        "terms": "https://open.fda.gov/terms/",
        "license": "https://open.fda.gov/license/",
        "credit": CREDIT_LINE,
        "downloader_version": "1",
    }


@pytest.mark.req("DATA-1")
def test_build_url_is_the_fixed_query():
    assert CREDIT_LINE == "Data provided by the U.S. Food and Drug Administration."
    assert build_url(QUERY) == URL
    assert build_url(MaudeQuery("LZG", date(2024, 12, 31), date(2024, 12, 31), 1)) == (
        "https://api.fda.gov/device/event.json?search=device.device_report_product_code:LZG"
        "+AND+date_received:[20241231+TO+20241231]&sort=date_received:asc&limit=1"
    )


@pytest.mark.req("DATA-1")
@pytest.mark.parametrize(
    "query",
    [
        MaudeQuery("frn", date(2025, 1, 1), date(2025, 3, 31), 1000),
        MaudeQuery("FRNX", date(2025, 1, 1), date(2025, 3, 31), 1000),
        MaudeQuery("FR1", date(2025, 1, 1), date(2025, 3, 31), 1000),
        MaudeQuery("FRN", date(2025, 3, 31), date(2025, 1, 1), 1000),
        MaudeQuery("FRN", date(2025, 1, 1), date(2025, 3, 31), 0),
        MaudeQuery("FRN", date(2025, 1, 1), date(2025, 3, 31), 1001),
        MaudeQuery("FRN", date(2025, 1, 1), date(2025, 3, 31), True),
        MaudeQuery("FRN", date(2025, 1, 1), date(2025, 3, 31), "1000"),
        MaudeQuery("FRN", "2025-01-01", date(2025, 3, 31), 1000),
        MaudeQuery("FRN", datetime(2025, 1, 1, 0, 0), date(2025, 3, 31), 1000),
    ],
)
def test_invalid_query_is_refused_before_any_fetch(query, tmp_path):
    with pytest.raises(ValueError):
        build_url(query)
    fetch = FakeFetch()
    with pytest.raises(ValueError):
        download_snapshot(query, tmp_path, fetch=fetch, now=lambda: NOW)
    assert fetch.calls == []
    assert list(tmp_path.iterdir()) == []


@pytest.mark.req("DATA-1")
def test_download_writes_the_snapshot_with_its_provenance(tmp_path):
    out_dir = tmp_path / "data" / "maude"
    fetch = FakeFetch()
    path = download(out_dir, fetch)
    assert path == out_dir / SNAPSHOT_ID
    assert fetch.calls == [(URL, 60.0)]
    assert sorted(p.name for p in out_dir.iterdir()) == [SNAPSHOT_ID]
    assert sorted(p.name for p in path.iterdir()) == ["README.md", "provenance.json", "response.json"]
    assert (path / "response.json").read_bytes() == BODY
    assert (path / "provenance.json").read_bytes() == (
        json.dumps(expected_provenance(), indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")
    readme = (path / "README.md").read_text(encoding="utf-8")
    for needed in (CREDIT_LINE, URL, "2026-11-20T10:15:00Z", "https://open.fda.gov/terms/", MAUDE_LIMITS):
        assert needed in readme


@pytest.mark.req("DATA-1", "DATA-2")
def test_load_snapshot_maps_events_and_lists_every_rejection(tmp_path):
    path = download(tmp_path)
    loaded = load_snapshot(path)
    assert isinstance(loaded, SnapshotImport)
    assert loaded.snapshot_id == SNAPSHOT_ID
    assert dict(loaded.provenance) == expected_provenance()
    with pytest.raises(TypeError):
        loaded.provenance["credit"] = "changed"
    with pytest.raises(TypeError):
        loaded.provenance["query"]["limit"] = 10
    assert [event.mdr_report_key for event in loaded.events] == ["1001", "1002"]
    assert loaded.rejected == (("1003", "missing_date_received"), ("1001", "duplicate_report_key"))
    assert "SENTINEL" not in repr(loaded.events)
    assert load_snapshot(path) == loaded


def tamper_bytes(path):
    data = bytearray((path / "response.json").read_bytes())
    data[10] = (data[10] + 1) % 256
    (path / "response.json").write_bytes(bytes(data))


def append_byte(path):
    (path / "response.json").write_bytes((path / "response.json").read_bytes() + b" ")


def edit_provenance(change):
    def tamper(path):
        provenance = json.loads((path / "provenance.json").read_text(encoding="utf-8"))
        change(provenance)
        (path / "provenance.json").write_text(json.dumps(provenance), encoding="utf-8")
    return tamper


def set_field(name, value):
    return edit_provenance(lambda provenance: provenance.__setitem__(name, value))


def set_query_field(name, value):
    return edit_provenance(lambda provenance: provenance["query"].__setitem__(name, value))


def replace_body(change_meta):
    """Rewrite response.json with changed meta and keep size and sha256 consistent: only the
    comparison with meta can catch it."""
    def tamper(path):
        meta = json.loads(json.dumps(META))
        change_meta(meta)
        body = json.dumps({"meta": meta, "results": RESULTS}, indent=1).encode("utf-8")
        (path / "response.json").write_bytes(body)
        provenance = json.loads((path / "provenance.json").read_text(encoding="utf-8"))
        provenance["response_sha256"] = hashlib.sha256(body).hexdigest()
        provenance["response_bytes"] = len(body)
        (path / "provenance.json").write_text(json.dumps(provenance), encoding="utf-8")
    return tamper


def negative_total_matching_meta(path):
    """Amendment #4: results_total -1 in both meta and provenance, size and sha256 kept
    consistent, so only the non-negative check of step 4 (b) can refuse it."""
    replace_body(lambda meta: meta["results"].__setitem__("total", -1))(path)
    set_field("results_total", -1)(path)


TAMPERS = [
    ("response_byte_changed", tamper_bytes, "hash_mismatch"),
    ("response_byte_added", append_byte, "hash_mismatch"),
    ("response_size_wrong", set_field("response_bytes", len(BODY) + 1), "hash_mismatch"),
    ("key_missing", edit_provenance(lambda provenance: provenance.pop("credit")), "bad_provenance"),
    ("key_added", set_field("note", "x"), "bad_provenance"),
    ("credit_changed", set_field("credit", "Data from the FDA."), "bad_provenance"),
    ("api_key_in_url", set_field("source_url", URL + "&api_key=abc"), "bad_provenance"),
    ("url_other_host", set_field("source_url", URL.replace("api.fda.gov", "example.com")), "bad_provenance"),
    ("query_does_not_match_url", set_query_field("limit", 10), "bad_provenance"),
    ("query_bad_date", set_query_field("received_from", "20250101"), "bad_provenance"),
    ("query_bad_code", set_query_field("product_code", "frn"), "bad_provenance"),
    ("time_not_utc", set_field("downloaded_at", "2026-11-20T10:15:00+01:00"), "bad_provenance"),
    ("time_not_a_time", set_field("downloaded_at", "yesterday"), "bad_provenance"),
    ("time_not_real_date", set_field("downloaded_at", "2026-02-30T10:15:00Z"), "bad_provenance"),
    ("time_not_leap_year", set_field("downloaded_at", "2025-02-29T10:15:00Z"), "bad_provenance"),
    ("time_not_real_month", set_field("downloaded_at", "2026-13-01T10:15:00Z"), "bad_provenance"),
    ("time_not_real_hour", set_field("downloaded_at", "2026-11-20T24:00:00Z"), "bad_provenance"),
    ("time_not_real_minute", set_field("downloaded_at", "2026-11-20T10:60:00Z"), "bad_provenance"),
    ("time_not_real_second", set_field("downloaded_at", "2026-11-20T10:15:60Z"), "bad_provenance"),
    ("time_not_real_day_of_month", set_field("downloaded_at", "2026-04-31T10:15:00Z"), "bad_provenance"),
    ("time_not_leap_century", set_field("downloaded_at", "1900-02-29T10:15:00Z"), "bad_provenance"),
    ("time_month_zero", set_field("downloaded_at", "2026-00-01T10:15:00Z"), "bad_provenance"),
    ("time_day_zero", set_field("downloaded_at", "2026-01-00T10:15:00Z"), "bad_provenance"),
    ("time_year_zero", set_field("downloaded_at", "0000-01-01T00:00:00Z"), "bad_provenance"),
    ("time_hour_one_digit", set_field("downloaded_at", "2026-11-20T1:15:00Z"), "bad_provenance"),
    ("time_second_one_digit", set_field("downloaded_at", "2026-11-20T10:15:5Z"), "bad_provenance"),
    ("hash_not_hex", set_field("response_sha256", "x" * 64), "bad_provenance"),
    ("total_not_int", set_field("results_total", "4321"), "bad_provenance"),
    ("bytes_negative", set_field("response_bytes", -1), "bad_provenance"),
    ("returned_negative", set_field("results_returned", -1), "bad_provenance"),
    ("total_negative_matching_meta", negative_total_matching_meta, "bad_provenance"),
    ("bytes_bool", set_field("response_bytes", True), "bad_provenance"),
    ("returned_bool", set_field("results_returned", True), "bad_provenance"),
    ("total_bool", set_field("results_total", True), "bad_provenance"),
    ("bytes_false", set_field("response_bytes", False), "bad_provenance"),
    ("returned_false", set_field("results_returned", False), "bad_provenance"),
    ("total_false", set_field("results_total", False), "bad_provenance"),
    # A float equal to the true count is still not an int.
    ("bytes_float", set_field("response_bytes", float(len(BODY))), "bad_provenance"),
    ("returned_float", set_field("results_returned", 4.0), "bad_provenance"),
    ("total_float", set_field("results_total", 4321.0), "bad_provenance"),
    ("bytes_not_int", set_field("response_bytes", str(len(BODY))), "bad_provenance"),
    ("returned_not_int", set_field("results_returned", "4"), "bad_provenance"),
    # Zero is a valid count: each passes step 4 (b) and is refused only by a later check.
    ("bytes_zero", set_field("response_bytes", 0), "hash_mismatch"),
    ("returned_zero", set_field("results_returned", 0), "bad_response"),
    ("total_zero", set_field("results_total", 0), "meta_mismatch"),
    ("version_unknown", set_field("downloader_version", "2"), "bad_provenance"),
    ("id_does_not_match_dir", set_field("snapshot_id", "frn-20261120t101501z"), "bad_provenance"),
    ("returned_count_wrong", set_field("results_returned", 3), "bad_response"),
    ("meta_last_updated_differs", replace_body(lambda meta: meta.__setitem__("last_updated", "2026-11-21")), "meta_mismatch"),
    ("meta_total_differs", replace_body(lambda meta: meta["results"].__setitem__("total", 1)), "meta_mismatch"),
    ("meta_terms_differ", replace_body(lambda meta: meta.__setitem__("terms", "https://example.com/terms")), "meta_mismatch"),
    ("meta_license_differs", replace_body(lambda meta: meta.__setitem__("license", "proprietary")), "meta_mismatch"),
    ("meta_missing_in_body", replace_body(lambda meta: meta.clear()), "bad_response"),
    ("provenance_not_json", lambda path: (path / "provenance.json").write_text("{", encoding="utf-8"), "bad_provenance"),
    ("provenance_not_object", lambda path: (path / "provenance.json").write_text("[]", encoding="utf-8"), "bad_provenance"),
    ("provenance_missing", lambda path: (path / "provenance.json").unlink(), "missing_file"),
    ("response_missing", lambda path: (path / "response.json").unlink(), "missing_file"),
]


@pytest.mark.req("DATA-1")
@pytest.mark.parametrize(("name", "tamper", "code"), TAMPERS, ids=[case[0] for case in TAMPERS])
def test_tampered_snapshot_is_refused(name, tamper, code, tmp_path):
    path = download(tmp_path)
    tamper(path)
    with pytest.raises(SnapshotError) as error:
        load_snapshot(path)
    assert error.value.code == code
    assert isinstance(error.value, ValueError)


@pytest.mark.req("DATA-1")
@pytest.mark.parametrize(
    "downloaded_at",
    ["2024-02-29T00:00:00Z", "2000-02-29T23:59:59Z", "0001-01-01T00:00:00Z", "9999-12-31T23:59:59Z"],
)
def test_real_edge_time_is_accepted(downloaded_at, tmp_path):
    path = download(tmp_path)
    set_field("downloaded_at", downloaded_at)(path)
    snapshot = load_snapshot(path)
    assert snapshot.provenance["downloaded_at"] == downloaded_at


@pytest.mark.req("DATA-1")
def test_renamed_snapshot_is_refused(tmp_path):
    path = download(tmp_path)
    moved = shutil.move(str(path), str(tmp_path / "frn-20261120t101501z"))
    with pytest.raises(SnapshotError) as error:
        load_snapshot(tmp_path / "frn-20261120t101501z")
    assert error.value.code == "bad_provenance"
    assert moved


@pytest.mark.req("DATA-1")
def test_existing_snapshot_is_never_overwritten(tmp_path):
    first_fetch = FakeFetch()
    path = download(tmp_path, first_fetch)
    before = {p.name: p.read_bytes() for p in path.iterdir()}
    second_fetch = FakeFetch(json.dumps({"meta": META, "results": [report("2001")]}).encode("utf-8"))
    with pytest.raises(FileExistsError):
        download(tmp_path, second_fetch)
    assert second_fetch.calls == []
    assert {p.name: p.read_bytes() for p in path.iterdir()} == before
    later = download(tmp_path, second_fetch, now=NOW + timedelta(seconds=1))
    assert later.name == "frn-20261120t101501z"
    assert sorted(p.name for p in tmp_path.iterdir()) == [SNAPSHOT_ID, "frn-20261120t101501z"]


@pytest.mark.req("DATA-1")
@pytest.mark.parametrize(
    ("name", "kind"),
    [
        (f".tmp-{SNAPSHOT_ID}", "folder"),
        (f".tmp-{SNAPSHOT_ID}", "file"),
        (f".tmp-{SNAPSHOT_ID}", "dangling_symlink"),
        (SNAPSHOT_ID, "file"),
        (SNAPSHOT_ID, "dangling_symlink"),
    ],
    ids=["tmp_folder", "tmp_file", "tmp_dangling_symlink", "target_file", "target_dangling_symlink"],
)
def test_leftover_entry_is_refused_before_any_fetch(tmp_path, name, kind):
    """Amendment #4: any entry already at `.tmp-<id>` or at the target (a folder, a file, or a
    symlink whose target is missing) stops the download before the fetch, untouched."""
    leftover = tmp_path / name
    missing = tmp_path / "missing"
    if kind == "folder":
        leftover.mkdir()
        (leftover / "earlier.txt").write_bytes(b"earlier run")
    elif kind == "file":
        leftover.write_bytes(b"earlier run")
    else:
        leftover.symlink_to(missing, target_is_directory=True)
    fetch = FakeFetch()
    with pytest.raises(FileExistsError):
        download(tmp_path, fetch)
    assert fetch.calls == []
    assert sorted(p.name for p in tmp_path.iterdir()) == [name]
    if kind == "folder":
        assert sorted(p.name for p in leftover.iterdir()) == ["earlier.txt"]
        assert (leftover / "earlier.txt").read_bytes() == b"earlier run"
    elif kind == "file":
        assert leftover.read_bytes() == b"earlier run"
    else:
        assert leftover.is_symlink() and os.readlink(leftover) == str(missing)


@pytest.mark.req("DATA-1")
def test_download_into_a_nested_folder_inside_data_root(tmp_path):
    """Amendment #4: any folder inside `DATA_ROOT` is allowed, not only its direct children."""
    out = tmp_path / "frn" / "2025-q1"
    path = download(out)
    assert path == out / SNAPSHOT_ID
    assert load_snapshot(path).snapshot_id == SNAPSHOT_ID


BAD_BODIES = [
    ("api_error", b'{"error": {"code": "NOT_FOUND", "message": "No matches found!"}}', "api_error"),
    ("not_json", b"<html>busy</html>", "bad_response"),
    ("not_utf8", b"\xff\xfe{}", "bad_response"),
    ("not_object", b"[]", "bad_response"),
    ("no_results_key", json.dumps({"meta": META}).encode("utf-8"), "bad_response"),
    ("results_not_list", json.dumps({"meta": META, "results": {}}).encode("utf-8"), "bad_response"),
    ("results_empty", json.dumps({"meta": META, "results": []}).encode("utf-8"), "no_results"),
    ("meta_missing", json.dumps({"results": RESULTS}).encode("utf-8"), "bad_response"),
    ("total_missing", json.dumps({"meta": {**META, "results": {}}, "results": RESULTS}).encode("utf-8"), "bad_response"),
    ("last_updated_missing", json.dumps({"meta": {k: v for k, v in META.items() if k != "last_updated"}, "results": RESULTS}).encode("utf-8"), "bad_response"),
]


@pytest.mark.req("DATA-1")
@pytest.mark.parametrize(("name", "body", "code"), BAD_BODIES, ids=[case[0] for case in BAD_BODIES])
def test_bad_answer_writes_nothing(name, body, code, tmp_path):
    with pytest.raises(DownloadError) as error:
        download(tmp_path, FakeFetch(body))
    assert error.value.code == code
    assert list(tmp_path.iterdir()) == []


@pytest.mark.req("DATA-1", "DATA-2")
def test_snapshot_without_any_mappable_event_is_not_kept(tmp_path):
    body = json.dumps({"meta": META, "results": [{"mdr_report_key": "1"}, {"event_type": "Death"}]}).encode("utf-8")
    with pytest.raises(SnapshotError) as error:
        download(tmp_path, FakeFetch(body))
    assert error.value.code == "no_events"
    assert list(tmp_path.iterdir()) == []


@pytest.mark.req("DATA-1")
def test_failed_fetch_writes_nothing(tmp_path):
    with pytest.raises(DownloadError) as error:
        download(tmp_path, FakeFetch(DownloadError("network_error")))
    assert error.value.code == "network_error"
    assert list(tmp_path.iterdir()) == []


@pytest.mark.req("DATA-1")
@pytest.mark.parametrize(
    "clock",
    [datetime(2026, 11, 20, 10, 15), datetime(2026, 11, 20, 11, 15, tzinfo=timezone(timedelta(hours=1)))],
)
def test_clock_must_be_utc(clock, tmp_path):
    fetch = FakeFetch()
    with pytest.raises(ValueError):
        download(tmp_path, fetch, now=clock)
    assert fetch.calls == []
    assert list(tmp_path.iterdir()) == []


@pytest.mark.req("DATA-1")
@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/device/event.json?search=x",
        "http://api.fda.gov/device/event.json?search=x",
        "https://api.fda.gov.example.com/device/event.json?search=x",
        "https://api.fda.gov/drug/event.json?search=x",
        "https://api.fda.gov/device/event.json",
        URL + "&api_key=abc",
    ],
)
def test_default_fetch_refuses_any_other_url_before_connecting(url):
    with pytest.raises(ValueError):
        default_fetch(url, 5.0)


@pytest.mark.req("DATA-1")
def test_snapshot_record_ties_each_event_to_its_snapshot(tmp_path):
    loaded = load_snapshot(download(tmp_path))
    record = snapshot_record(loaded, loaded.events[1])
    assert record == {
        "snapshot_id": SNAPSHOT_ID,
        "source_url": URL,
        "response_sha256": hashlib.sha256(BODY).hexdigest(),
        "event": event_to_dict(loaded.events[1]),
    }
    assert list(record) == ["snapshot_id", "source_url", "response_sha256", "event"]
    json.dumps(record)
    stranger = map_report(report("9999"))
    with pytest.raises(ValueError):
        snapshot_record(loaded, stranger)


@pytest.mark.req("DATA-1", "DATA-2")
@pytest.mark.parametrize("where", ["sibling", "parent", "dotdot", "prefix_sibling", "prefix_sibling_child"])
def test_download_refuses_any_folder_outside_data_root(tmp_path, monkeypatch, where):
    root = tmp_path / "repo" / "data" / "maude"
    monkeypatch.setattr(downloader, "DATA_ROOT", root)
    out = {
        "sibling": tmp_path / "elsewhere",
        "parent": root.parent,
        "dotdot": root / ".." / "x",
        # Amendment #4: a folder whose path only starts with the same text as DATA_ROOT is outside it.
        "prefix_sibling": root.parent / "maude-other",
        "prefix_sibling_child": root.parent / "maude2" / "x",
    }[where]
    fetch = FakeFetch()
    with pytest.raises(DownloadError) as error:
        download_snapshot(QUERY, out, fetch=fetch, now=lambda: NOW)
    assert error.value.code == "out_not_allowed"
    assert fetch.calls == []
    assert list(tmp_path.iterdir()) == []


@pytest.mark.req("DATA-1", "DATA-2")
def test_download_refuses_a_symlink_out_of_data_root(tmp_path, monkeypatch):
    """Amendment #4: `download_snapshot` itself follows symlinks before its check, not only `main`."""
    root = tmp_path / "repo" / "data" / "maude"
    root.mkdir(parents=True)
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    (root / "link").symlink_to(outside, target_is_directory=True)
    monkeypatch.setattr(downloader, "DATA_ROOT", root)
    fetch = FakeFetch()
    with pytest.raises(DownloadError) as error:
        download_snapshot(QUERY, root / "link", fetch=fetch, now=lambda: NOW)
    assert error.value.code == "out_not_allowed"
    assert fetch.calls == []
    assert list(outside.iterdir()) == []
    assert sorted(p.name for p in root.iterdir()) == ["link"]


@pytest.mark.req("DATA-2")
def test_rejected_reference_never_echoes_a_malformed_key(tmp_path):
    results = [report("1001"), {"mdr_report_key": "jane.doe@example.com", "event_type": "Death"},
               {"mdr_report_key": "12 34", "date_received": "20250102"}, {"mdr_report_key": 1005}]
    body = json.dumps({"meta": META, "results": results}).encode("utf-8")
    loaded = load_snapshot(download(tmp_path, FakeFetch(body)))
    assert loaded.rejected == (("#1", "bad_report_key"), ("#2", "bad_report_key"), ("#3", "bad_type"))
    assert "example.com" not in repr(loaded.rejected)
