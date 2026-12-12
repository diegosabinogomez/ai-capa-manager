"""Key test (spec 2026-11-30-recall-download): the recall snapshot and its import (DATA-9, DATA-10).

Only the approved query list is accepted; provenance per query checked against the list, the
stored bytes and the answers' `meta`; every tampering refused with its code and in the spec's
order; only regular files inside the snapshot are read; refused, mismatched and duplicate records
listed; deep read-only provenance; the per-case snapshot record.
The snapshot builder here is also used by the downloader key test.
Every firm, person and number here is fictitious. Offline only.
Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import copy
import dataclasses
import hashlib
import json
import os
from pathlib import Path
from types import MappingProxyType

import pytest

import capa.recalls as recalls
from capa.recalls import (
    CREDIT_LINE,
    QUERY_LIST_PATH,
    QUERY_LIST_SHA256,
    QueryList,
    RecallQuery,
    SnapshotError,
    SnapshotImport,
    build_url,
    is_approved_list,
    load_query_list,
    load_snapshot,
    map_record,
    record_to_dict,
    snapshot_record,
)
from tests.product.test_recall_mapping_contract import raw

SNAPSHOT_ID = "rec-20261201t100000z"
LIST = load_query_list(QUERY_LIST_PATH)
IDS = [query.query_id for query in LIST.queries]
TERMS = "https://open.fda.gov/terms/"
LICENSE = "https://open.fda.gov/license/"
LAST_UPDATED = "2026-11-26"


def result_for(position, query, extra=0, **changes):
    number = f"Z-{1000 + 10 * position + extra:04d}-2021"
    values = dict(product_res_number=number, res_event_number=f"{80000 + position:05d}",
                  cfres_id=str(180000 + 10 * position + extra), root_cause_description=query.root_cause,
                  reason_for_recall=f"Reason {position}.{extra}")
    values.update(changes)
    return raw(**values)


def default_results():
    answers = {}
    for position, query in enumerate(LIST.queries):
        answers[query.query_id] = [result_for(position, query)]
    answers[IDS[1]].append(result_for(1, LIST.queries[1], extra=1))
    return answers


def answer_bytes(results, *, total=None, last_updated=LAST_UPDATED, terms=TERMS, license=LICENSE, meta=None):
    if meta is None:
        meta = {"disclaimer": "Do not rely on openFDA to make decisions regarding medical care.",
                "last_updated": last_updated, "results": {"skip": 0, "limit": 50,
                                                          "total": len(results) + 7 if total is None else total}}
        if terms is not None:
            meta["terms"] = terms
        if license is not None:
            meta["license"] = license
    return json.dumps({"meta": meta, "results": results}, indent=1).encode("utf-8")


def downloaded_at(position):
    return f"2026-12-01T10:{position * 2 // 60:02d}:{position * 2 % 60:02d}Z"


def provenance_for(query_list, bodies, snapshot_id=SNAPSHOT_ID):
    entries = []
    for position, query in enumerate(query_list.queries):
        body = bodies[query.query_id]
        answer = json.loads(body)
        entries.append({
            "query_id": query.query_id,
            "source_url": build_url(query),
            "downloaded_at": downloaded_at(position),
            "response_sha256": hashlib.sha256(body).hexdigest(),
            "response_bytes": len(body),
            "openfda_last_updated": answer["meta"]["last_updated"],
            "results_total": answer["meta"]["results"]["total"],
            "results_returned": len(answer["results"]),
            "terms": answer["meta"].get("terms", ""),
            "license": answer["meta"].get("license", ""),
        })
    return {
        "snapshot_id": snapshot_id,
        "query_list_version": query_list.version,
        "query_list_sha256": query_list.sha256,
        "credit": CREDIT_LINE,
        "downloader_version": "1",
        "queries": entries,
    }


def provenance_bytes(provenance):
    return (json.dumps(provenance, indent=2, sort_keys=True) + "\n").encode("utf-8")


def build(root, *, answers=None, bodies=None, query_list=LIST, snapshot_id=SNAPSHOT_ID):
    directory = Path(root) / snapshot_id
    (directory / "responses").mkdir(parents=True)
    if bodies is None:
        answers = default_results() if answers is None else answers
        bodies = {query.query_id: answer_bytes(answers[query.query_id]) for query in query_list.queries}
    for query_id, body in bodies.items():
        (directory / "responses" / f"{query_id}.json").write_bytes(body)
    (directory / "provenance.json").write_bytes(provenance_bytes(provenance_for(query_list, bodies, snapshot_id)))
    (directory / "README.md").write_text("informative only\n", encoding="utf-8")
    return directory


def edit_provenance(directory, change):
    path = directory / "provenance.json"
    value = json.loads(path.read_bytes())
    change(value)
    path.write_bytes(provenance_bytes(value))


def replace_body(directory, query_id, body, *, keep_provenance=False):
    (directory / "responses" / f"{query_id}.json").write_bytes(body)
    if not keep_provenance:
        def fix(value):
            for entry in value["queries"]:
                if entry["query_id"] == query_id:
                    entry["response_sha256"] = hashlib.sha256(body).hexdigest()
                    entry["response_bytes"] = len(body)
        edit_provenance(directory, fix)


def code_of(directory, query_list=LIST):
    with pytest.raises(SnapshotError) as error:
        load_snapshot(directory, query_list)
    assert str(error.value) == error.value.code
    return error.value.code


@pytest.fixture
def snap(tmp_path):
    return build(tmp_path)


# ---------------------------------------------------------------- a good snapshot

@pytest.mark.req("DATA-9", "DATA-10")
def test_a_good_snapshot_loads(snap):
    imported = load_snapshot(snap, LIST)
    assert isinstance(imported, SnapshotImport)
    assert imported.snapshot_id == SNAPSHOT_ID
    answers = default_results()
    expected = [(query.query_id, map_record(result)) for query in LIST.queries for result in answers[query.query_id]]
    assert imported.records == tuple(record for _, record in expected)
    assert imported.record_queries == tuple(query_id for query_id, _ in expected)
    assert imported.rejected == ()
    assert len(imported.records) == 14 and imported.record_queries[1:3] == (IDS[1], IDS[1])
    assert [f.name for f in dataclasses.fields(SnapshotImport)] == [
        "snapshot_id", "provenance", "records", "record_queries", "rejected"]


@pytest.mark.req("DATA-9")
def test_provenance_is_deeply_read_only(snap):
    imported = load_snapshot(snap, LIST)
    provenance = imported.provenance
    assert isinstance(provenance, MappingProxyType)
    assert isinstance(provenance["queries"], tuple) and isinstance(provenance["queries"][0], MappingProxyType)
    with pytest.raises(TypeError):
        provenance["credit"] = "x"
    with pytest.raises(TypeError):
        provenance["queries"][3]["source_url"] = "x"
    assert json.loads(json.dumps(provenance, default=lambda v: dict(v) if isinstance(v, MappingProxyType) else list(v))) \
        == json.loads((snap / "provenance.json").read_bytes())


@pytest.mark.req("DATA-9")
def test_readme_is_not_read(snap):
    (snap / "README.md").unlink()
    assert load_snapshot(snap, LIST).snapshot_id == SNAPSHOT_ID


# ---------------------------------------------------------------- approval of the list

@pytest.mark.req("DATA-9")
def test_a_list_with_another_sha256_is_not_approved(snap):
    assert code_of(snap, dataclasses.replace(LIST, sha256="0" * 64)) == "list_not_approved"


@pytest.mark.req("DATA-9")
def test_a_consistent_but_unapproved_list_is_refused(tmp_path, monkeypatch):
    other_path = tmp_path / "other.toml"
    other_path.write_bytes(b"# a caller's own list\n" + QUERY_LIST_PATH.read_bytes())
    other = load_query_list(other_path)
    assert other.queries == LIST.queries and other.sha256 != LIST.sha256
    directory = build(tmp_path / "snaps", query_list=other)
    assert code_of(directory, other) == "list_not_approved"
    monkeypatch.setattr(recalls, "QUERY_LIST_SHA256", other.sha256)
    assert code_of(directory, other) == "list_not_approved"  # the shipped file is still the list
    monkeypatch.setattr(recalls, "QUERY_LIST_PATH", other_path)
    assert load_snapshot(directory, other).snapshot_id == SNAPSHOT_ID
    assert code_of(build(tmp_path / "snaps2"), LIST) == "list_not_approved"
    monkeypatch.setattr(recalls, "QUERY_LIST_SHA256", LIST.sha256)
    assert code_of(directory, other) == "list_not_approved"  # the file's sha256 is not the approved one


def fabricated_lists():
    one = RecallQuery("employee-error", "Employee error", LIST.queries[0].posted_from, LIST.queries[0].posted_to, 50)
    return {
        "other queries": QueryList("1", QUERY_LIST_SHA256, (dataclasses.replace(one, query_id="other-id"),)),
        "one query": QueryList("1", QUERY_LIST_SHA256, (one,)),
        "a query dropped": dataclasses.replace(LIST, queries=LIST.queries[:-1]),
        "queries reordered": dataclasses.replace(LIST, queries=LIST.queries[::-1]),
        "a limit changed": dataclasses.replace(LIST, queries=(dataclasses.replace(LIST.queries[0], limit=1000),)
                                               + LIST.queries[1:]),
        "a window changed": dataclasses.replace(LIST, queries=LIST.queries[:5] + (
            dataclasses.replace(LIST.queries[5], posted_to=LIST.queries[5].posted_to.replace(year=2025)),)
            + LIST.queries[6:]),
        "version changed": dataclasses.replace(LIST, version="2"),
    }


@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("name", sorted(fabricated_lists()))
def test_a_list_carrying_the_approved_sha256_but_other_content_is_refused(tmp_path, name):
    fabricated = fabricated_lists()[name]
    assert fabricated.sha256 == QUERY_LIST_SHA256 and fabricated != LIST
    assert is_approved_list(fabricated) is False
    answers = {query.query_id: [result_for(i, query)] for i, query in enumerate(fabricated.queries)}
    directory = build(tmp_path, answers=answers, query_list=fabricated)
    assert code_of(directory, fabricated) == "list_not_approved"


@pytest.mark.req("DATA-9")
def test_is_approved_list(tmp_path, monkeypatch):
    assert is_approved_list(LIST) is True
    assert is_approved_list(copy.deepcopy(LIST)) is True
    assert is_approved_list(load_query_list(QUERY_LIST_PATH)) is True
    class EqualsAnything:
        sha256 = QUERY_LIST_SHA256
        version = "1"
        queries = LIST.queries

        def __eq__(self, other):
            return True

        __hash__ = None

    for value in (None, "x", LIST.queries, dataclasses.asdict(LIST), EqualsAnything()):
        assert is_approved_list(value) is False
    for pinned in ("0" * 64, "f" * 64, LIST.sha256.upper()):
        monkeypatch.setattr(recalls, "QUERY_LIST_SHA256", pinned)
        assert is_approved_list(LIST) is False
    monkeypatch.setattr(recalls, "QUERY_LIST_SHA256", LIST.sha256)
    monkeypatch.setattr(recalls, "QUERY_LIST_PATH", tmp_path / "absent.toml")
    assert is_approved_list(LIST) is False
    bad = tmp_path / "bad.toml"
    bad.write_text("list_version = 1\n")
    monkeypatch.setattr(recalls, "QUERY_LIST_PATH", bad)
    assert is_approved_list(LIST) is False


@pytest.mark.req("DATA-9")
def test_approval_is_checked_before_any_file(tmp_path):
    assert code_of(tmp_path / "absent", dataclasses.replace(LIST, sha256="1" * 64)) == "list_not_approved"


@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("value", [None, "list", {"version": "1"}, LIST.queries,
                                   type("Lookalike", (), {"version": "1", "sha256": LIST.sha256, "queries": LIST.queries})()])
def test_a_non_list_is_a_type_error(snap, value):
    with pytest.raises(TypeError):
        load_snapshot(snap, value)


# ---------------------------------------------------------------- files

@pytest.mark.req("DATA-9")
def test_missing_files(snap):
    (snap / "responses" / f"{IDS[4]}.json").unlink()
    assert code_of(snap) == "missing_file"


@pytest.mark.req("DATA-9")
def test_missing_provenance_and_responses(tmp_path):
    first = build(tmp_path / "a")
    (first / "provenance.json").unlink()
    assert code_of(first) == "missing_file"
    second = build(tmp_path / "b")
    for path in (second / "responses").iterdir():
        path.unlink()
    (second / "responses").rmdir()
    assert code_of(second) == "missing_file"


@pytest.mark.req("DATA-9")
def test_symlinks_and_wrong_kinds_are_not_read(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    a = build(tmp_path / "a")
    (outside / "provenance.json").write_bytes((a / "provenance.json").read_bytes())
    (a / "provenance.json").unlink()
    os.symlink(outside / "provenance.json", a / "provenance.json")
    assert code_of(a) == "not_regular"

    b = build(tmp_path / "b")
    (b / "provenance.json").unlink()
    (b / "provenance.json").mkdir()
    assert code_of(b) == "not_regular"

    c = build(tmp_path / "c")
    os.rename(c / "responses", outside / "responses")
    os.symlink(outside / "responses", c / "responses")
    assert code_of(c) == "not_regular"

    d = build(tmp_path / "d")
    for path in (d / "responses").iterdir():
        path.unlink()
    (d / "responses").rmdir()
    (d / "responses").write_bytes(b"{}")
    assert code_of(d) == "not_regular"

    e = build(tmp_path / "e")
    target = e / "responses" / f"{IDS[6]}.json"
    (outside / "answer.json").write_bytes(target.read_bytes())
    target.unlink()
    os.symlink(outside / "answer.json", target)
    assert code_of(e) == "not_regular"

    f = build(tmp_path / "f")
    target = f / "responses" / f"{IDS[0]}.json"
    target.unlink()
    target.mkdir()
    assert code_of(f) == "not_regular"


@pytest.mark.req("DATA-9")
def test_a_responses_folder_that_cannot_be_listed(snap):
    folder = snap / "responses"
    folder.chmod(0o000)
    try:
        assert code_of(snap) == "not_regular"
    finally:
        folder.chmod(0o755)


@pytest.mark.req("DATA-9")
def test_a_responses_folder_that_can_be_traversed_but_not_listed(snap):
    # Amendment #1 (pre-review sweep of ca65602): each answer's lstat works, listing fails.
    folder = snap / "responses"
    folder.chmod(0o311)
    try:
        assert code_of(snap) == "not_regular"
    finally:
        folder.chmod(0o755)


@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("kind", ["file", "folder", "json"])
def test_unexpected_entries_in_responses(snap, kind):
    extra = snap / "responses" / ("extra.json" if kind == "json" else "extra")
    if kind == "folder":
        extra.mkdir()
    else:
        extra.write_bytes(b"{}")
    assert code_of(snap) == "unexpected_file"


# ---------------------------------------------------------------- provenance

def set_key(key, value, position=None):
    def change(prov):
        target = prov if position is None else prov["queries"][position]
        if value is DROP:
            target.pop(key)
        else:
            target[key] = value
    return change


DROP = object()

BAD_PROVENANCE = {
    "top extra key": set_key("note", "x"),
    "top missing key": set_key("credit", DROP),
    "snapshot id other": set_key("snapshot_id", "rec-20261201t100001z"),
    "snapshot id not real": set_key("snapshot_id", "rec-20261301t100000z"),
    "snapshot id upper": set_key("snapshot_id", "REC-20261201T100000Z"),
    "snapshot id prefix": set_key("snapshot_id", "frn-20261201t100000z"),
    "list version int": set_key("query_list_version", 1),
    "list sha upper": set_key("query_list_sha256", LIST.sha256.upper()),
    "list sha short": set_key("query_list_sha256", LIST.sha256[:-1]),
    "list sha int": set_key("query_list_sha256", 5),
    "credit": set_key("credit", "Data provided by the FDA."),
    "downloader version": set_key("downloader_version", "2"),
    "downloader version 0": set_key("downloader_version", "0"),
    "downloader version int": set_key("downloader_version", 1),
    "snapshot id int": set_key("snapshot_id", 20261201),
    "queries empty": set_key("queries", []),
    "queries object": set_key("queries", {}),
    "entry not object": lambda p: p["queries"].__setitem__(5, "x"),
    "entry extra key": set_key("note", "x", 5),
    "entry missing key": set_key("terms", DROP, 5),
    "entry first missing key": set_key("license", DROP, 0),
    "query id pattern": set_key("query_id", "Use_Error", 1),
    "query id int": set_key("query_id", 3, 1),
    "duplicate query id": set_key("query_id", IDS[0], 1),
    "source url int": set_key("source_url", 1, 5),
    "last updated int": set_key("openfda_last_updated", 20261126, 5),
    "terms none": set_key("terms", None, 5),
    "license list": set_key("license", [], 5),
    "sha upper": lambda p: p["queries"][5].__setitem__("response_sha256", p["queries"][5]["response_sha256"].upper()),
    "sha short": lambda p: p["queries"][5].__setitem__("response_sha256", p["queries"][5]["response_sha256"][:63]),
    "bytes -1": set_key("response_bytes", -1, 5),
    "bytes bool": set_key("response_bytes", True, 5),
    "bytes float": lambda p: p["queries"][5].__setitem__("response_bytes", float(p["queries"][5]["response_bytes"])),
    "bytes text": lambda p: p["queries"][5].__setitem__("response_bytes", str(p["queries"][5]["response_bytes"])),
    "total -1": set_key("results_total", -1, 5),
    "total false": set_key("results_total", False, 5),
    "total float": set_key("results_total", 8.0, 5),
    "returned -1": set_key("results_returned", -1, 5),
    "returned true": set_key("results_returned", True, 5),
    "returned text": set_key("results_returned", "1", 5),
}
BAD_TIMES = [
    "2026-12-01 10:00:00Z", "2026-12-01T10:00:00", "2026-12-01T10:00:00+00:00", "2026-12-01T10:00:00.5Z",
    "2026-12-01T24:00:00Z", "2026-12-01T10:60:00Z", "2026-12-01T10:00:60Z", "2026-02-29T10:00:00Z",
    "1900-02-29T00:00:00Z", "2026-13-01T10:00:00Z", "2026-00-01T10:00:00Z", "2026-12-00T10:00:00Z",
    "0000-01-01T00:00:00Z", "2026-12-1T10:00:00Z", "2026-12-01T1:00:00Z", "2026-12-01T10:00:0Z",
    "20261201T100000Z", "2026-12-01t10:00:00z", "", 1,
]
GOOD_TIMES = ["2024-02-29T23:59:59Z", "2000-02-29T00:00:00Z", "0001-01-01T00:00:00Z", "9999-12-31T23:59:59Z"]


@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("name", sorted(BAD_PROVENANCE))
def test_bad_provenance(snap, name):
    edit_provenance(snap, BAD_PROVENANCE[name])
    assert code_of(snap) == "bad_provenance"


@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("value", [b"\xff\xfe", b"not json", b"[]", b'"x"', b"null"])
def test_unreadable_provenance(snap, value):
    (snap / "provenance.json").write_bytes(value)
    assert code_of(snap) == "bad_provenance"


@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("position", [0, 7])
@pytest.mark.parametrize("value", BAD_TIMES, ids=repr)
def test_bad_download_times(snap, position, value):
    edit_provenance(snap, set_key("downloaded_at", value, position))
    assert code_of(snap) == "bad_provenance"


@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("value", GOOD_TIMES)
def test_edge_download_times_load(snap, value):
    edit_provenance(snap, set_key("downloaded_at", value, 7))
    assert load_snapshot(snap, LIST).provenance["queries"][7]["downloaded_at"] == value


@pytest.mark.req("DATA-9")
def test_a_snapshot_in_a_folder_of_another_name(tmp_path):
    directory = build(tmp_path)
    renamed = directory.with_name("rec-20261201t100001z")
    directory.rename(renamed)
    assert code_of(renamed) == "bad_provenance"


@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("key, code", [("response_bytes", "hash_mismatch"), ("results_total", "meta_mismatch"),
                                       ("results_returned", "bad_response")])
def test_zero_counts_pass_the_format_check_and_fail_later(snap, key, code):
    edit_provenance(snap, set_key(key, 0, 5))
    assert code_of(snap) == code


# ---------------------------------------------------------------- the list

@pytest.mark.req("DATA-9")
def test_a_query_not_on_the_list(snap):
    edit_provenance(snap, set_key("query_id", "not-listed", 2))
    assert code_of(snap) == "not_on_list"


@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("name", ["version", "version 0", "sha", "sha 0", "order", "missing last", "missing first"])
def test_list_mismatch(snap, name):
    def change(prov):
        if name == "version":
            prov["query_list_version"] = "2"
        elif name == "version 0":
            prov["query_list_version"] = "0"
        elif name == "sha":
            prov["query_list_sha256"] = "a" * 64
        elif name == "sha 0":
            prov["query_list_sha256"] = "0" * 64
        elif name == "order":
            prov["queries"][3], prov["queries"][4] = prov["queries"][4], prov["queries"][3]
        elif name == "missing last":
            prov["queries"].pop()
        else:
            prov["queries"].pop(0)
    edit_provenance(snap, change)
    assert code_of(snap) == "list_mismatch"


@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("position", [0, 4, 12])
@pytest.mark.parametrize("change", [
    lambda url: url.replace("limit=50", "limit=49"),
    lambda url: url + "&api_key=abcdefghijklmnopqrstu",
    lambda url: url.replace("https://", "http://"),
    lambda url: url.replace("20241231", "20251231"),
    lambda url: url.replace("%22", '"'),
    lambda url: build_url(LIST.queries[0] if url != build_url(LIST.queries[0]) else LIST.queries[1]),
])
def test_url_mismatch(snap, position, change):
    edit_provenance(snap, lambda p: p["queries"][position].__setitem__("source_url", change(p["queries"][position]["source_url"])))
    assert code_of(snap) == "url_mismatch"


# ---------------------------------------------------------------- bytes, answers, meta

@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("position", [0, 9])
def test_hash_mismatch(snap, position):
    path = snap / "responses" / f"{IDS[position]}.json"
    body = path.read_bytes()
    path.write_bytes(body.replace(b"Reason", b"Raison", 1))
    assert code_of(snap) == "hash_mismatch"
    path.write_bytes(body + b" ")
    assert code_of(snap) == "hash_mismatch"
    path.write_bytes(body)
    assert load_snapshot(snap, LIST).rejected == ()


@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("delta", [1, -1, 1000])
def test_a_declared_size_other_than_the_stored_one(snap, delta):
    edit_provenance(snap, lambda p: p["queries"][6].__setitem__("response_bytes", p["queries"][6]["response_bytes"] + delta))
    assert code_of(snap) == "hash_mismatch"


@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("stored", ["0" * 64, "f" * 64])
def test_hash_mismatch_in_both_directions(snap, stored):
    edit_provenance(snap, set_key("response_sha256", stored, 6))
    assert code_of(snap) == "hash_mismatch"


@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("name", ["rec-2026121t100000z", "rec-20261201t10000z", "rec-20261201t1000z",
                                  "rec-2026121t1000z", "REC-20261201T100000Z", "rec-20261201t100000", "rec-20261201t100000Z"])
def test_a_snapshot_id_of_another_form_is_refused_even_in_a_folder_of_that_name(tmp_path, name):
    directory = build(tmp_path, snapshot_id=name)
    assert directory.name == name
    assert code_of(directory) == "bad_provenance"


@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("body", [
    b"\xff not utf-8", b"not json", b"[]", b'"text"',
    json.dumps({"meta": {"last_updated": "x", "results": {"total": 1}}}).encode(),
    json.dumps({"meta": {"last_updated": "x", "results": {"total": 1}}, "results": {}}).encode(),
    json.dumps({"results": [1]}).encode(),
    json.dumps({"meta": [], "results": [1]}).encode(),
    json.dumps({"meta": {"results": {"total": 1}}, "results": [1]}).encode(),
    json.dumps({"meta": {"last_updated": 5, "results": {"total": 1}}, "results": [1]}).encode(),
    json.dumps({"meta": {"last_updated": "x"}, "results": [1]}).encode(),
    json.dumps({"meta": {"last_updated": "x", "results": []}, "results": [1]}).encode(),
    json.dumps({"meta": {"last_updated": "x", "results": {"total": "1"}}, "results": [1]}).encode(),
    json.dumps({"meta": {"last_updated": "x", "results": {"total": True}}, "results": [1]}).encode(),
    json.dumps({"meta": {"last_updated": "x", "results": {"total": 1.0}}, "results": [1]}).encode(),
])
def test_bad_response(snap, body):
    replace_body(snap, IDS[8], body)
    assert code_of(snap) == "bad_response"


@pytest.mark.req("DATA-9")
def test_returned_count_must_match_the_answer(snap):
    edit_provenance(snap, set_key("results_returned", 2, 0))
    assert code_of(snap) == "bad_response"
    edit_provenance(snap, set_key("results_returned", 1, 0))
    edit_provenance(snap, set_key("results_returned", 1, 1))
    assert code_of(snap) == "bad_response"


@pytest.mark.req("DATA-9")
@pytest.mark.parametrize("key, value", [
    ("openfda_last_updated", "2026-11-25"), ("openfda_last_updated", "2026-11-27"), ("results_total", 9),
    ("results_total", 7), ("terms", "https://example.com/terms"), ("terms", "https://zzz.example/terms"),
    ("license", ""), ("license", "https://zzz.example/license")])
@pytest.mark.parametrize("position", [0, 11])
def test_meta_mismatch(snap, key, value, position):
    edit_provenance(snap, set_key(key, value, position))
    assert code_of(snap) == "meta_mismatch"


@pytest.mark.req("DATA-9")
def test_missing_terms_and_license_count_as_empty(tmp_path):
    answers = default_results()
    bodies = {q.query_id: answer_bytes(answers[q.query_id]) for q in LIST.queries}
    bodies[IDS[2]] = answer_bytes(answers[IDS[2]], terms=None, license=None)
    directory = build(tmp_path, bodies=bodies)
    prov = json.loads((directory / "provenance.json").read_bytes())
    assert prov["queries"][2]["terms"] == "" and prov["queries"][2]["license"] == ""
    assert load_snapshot(directory, LIST).rejected == ()
    edit_provenance(directory, set_key("terms", TERMS, 2))
    assert code_of(directory) == "meta_mismatch"


# ---------------------------------------------------------------- order of the snapshot checks

@pytest.mark.req("DATA-9")
def test_check_order(tmp_path):
    def fresh(name):
        return build(tmp_path / name)

    a = fresh("a")  # bad_provenance before not_on_list
    edit_provenance(a, lambda p: (p["queries"][2].__setitem__("query_id", "not-listed"),
                                  p.__setitem__("credit", "x")))
    assert code_of(a) == "bad_provenance"
    b = fresh("b")  # not_on_list before list_mismatch
    edit_provenance(b, lambda p: (p["queries"][2].__setitem__("query_id", "not-listed"),
                                  p.__setitem__("query_list_version", "9")))
    assert code_of(b) == "not_on_list"
    c = fresh("c")  # list_mismatch before url_mismatch
    edit_provenance(c, lambda p: (p.__setitem__("query_list_version", "9"),
                                  p["queries"][0].__setitem__("source_url", "x")))
    assert code_of(c) == "list_mismatch"
    d = fresh("d")  # url_mismatch before missing files
    edit_provenance(d, lambda p: p["queries"][0].__setitem__("source_url", "x"))
    (d / "responses" / f"{IDS[3]}.json").unlink()
    assert code_of(d) == "url_mismatch"
    e = fresh("e")  # a missing answer before an unexpected file
    (e / "responses" / f"{IDS[3]}.json").unlink()
    (e / "responses" / "extra").write_bytes(b"")
    assert code_of(e) == "missing_file"
    f = fresh("f")  # unexpected_file before hash_mismatch
    (f / "responses" / "extra").write_bytes(b"")
    (f / "responses" / f"{IDS[3]}.json").write_bytes(b"{}")
    assert code_of(f) == "unexpected_file"
    g = fresh("g")  # hash_mismatch (later query) before bad_response (earlier query)
    replace_body(g, IDS[1], b"not json")
    (g / "responses" / f"{IDS[9]}.json").write_bytes(b"changed")
    assert code_of(g) == "hash_mismatch"
    h = fresh("h")  # bad_response (later query) before meta_mismatch (earlier query)
    edit_provenance(h, set_key("results_total", 99, 1))
    replace_body(h, IDS[10], b"[]")
    assert code_of(h) == "bad_response"
    i = fresh("i")  # meta_mismatch before any mapping
    edit_provenance(i, set_key("terms", "x", 12))
    replace_body(i, IDS[0], answer_bytes([raw(product_res_number="bad")]))
    assert code_of(i) == "meta_mismatch"


# ---------------------------------------------------------------- mapping inside the snapshot

@pytest.mark.req("DATA-10")
def test_refused_mismatched_and_duplicate_records_are_listed_in_order(tmp_path):
    answers = default_results()
    first = answers[IDS[0]][0]
    use_error = LIST.queries[1]
    answers[IDS[1]] = [
        result_for(1, use_error),
        raw(product_res_number="jane.roe@example.com", root_cause_description=use_error.root_cause),
        result_for(1, use_error, extra=2, product_code="qkp"),
        result_for(1, use_error, extra=3, root_cause_description="Employee error"),
        dict(result_for(1, use_error, extra=4), product_res_number=first["product_res_number"]),
        dict(first),
        result_for(1, use_error, extra=5),
        "not an object",
    ]
    answers[IDS[5]].append(dict(answers[IDS[1]][0]))
    directory = build(tmp_path, answers=answers)
    imported = load_snapshot(directory, LIST)
    assert imported.rejected == (
        (IDS[1], "#1", "bad_product_res_number"),
        (IDS[1], "Z-1012-2021", "bad_product_code"),
        (IDS[1], "Z-1013-2021", "root_cause_mismatch"),
        (IDS[1], first["product_res_number"], "duplicate_record"),
        (IDS[1], first["product_res_number"], "root_cause_mismatch"),
        (IDS[1], "#7", "bad_type"),
        (IDS[5], answers[IDS[1]][0]["product_res_number"], "root_cause_mismatch"),
    )
    assert [r.product_res_number for r, q in zip(imported.records, imported.record_queries) if q == IDS[1]] == [
        "Z-1010-2021", "Z-1015-2021"]
    assert all(isinstance(item, tuple) and len(item) == 3 for item in imported.rejected)


@pytest.mark.req("DATA-10")
def test_a_duplicate_with_the_right_cause_in_a_later_query(tmp_path):
    answers = default_results()
    query = LIST.queries[6]
    answers[IDS[6]].append(dict(answers[IDS[6]][0], reason_for_recall="another reason"))
    answers[IDS[6]].insert(0, dict(answers[IDS[6]][0], reason_for_recall="first"))
    imported = load_snapshot(build(tmp_path, answers=answers), LIST)
    number = answers[IDS[6]][0]["product_res_number"]
    assert imported.rejected == ((IDS[6], number, "duplicate_record"), (IDS[6], number, "duplicate_record"))
    kept = [r for r in imported.records if r.product_res_number == number]
    assert len(kept) == 1 and kept[0].reason_for_recall == "first" and kept[0].root_cause == query.root_cause


@pytest.mark.req("DATA-10")
def test_no_record_kept(tmp_path):
    answers = {q.query_id: [raw(root_cause_description=q.root_cause, product_res_number=f"bad-{i}")]
               for i, q in enumerate(LIST.queries)}
    answers[IDS[3]] = [raw(root_cause_description="Pending", product_res_number="Z-5555-2021")]
    with pytest.raises(SnapshotError) as error:
        load_snapshot(build(tmp_path, answers=answers), LIST)
    assert error.value.code == "no_records" and str(error.value) == "no_records"
    expected = tuple((q.query_id, "#0", "bad_product_res_number") if i != 3 else
                     (q.query_id, "Z-5555-2021", "root_cause_mismatch") for i, q in enumerate(LIST.queries))
    assert error.value.rejected == expected


@pytest.mark.req("DATA-10")
def test_snapshot_error_keeps_its_rejections_as_tuples():
    assert SnapshotError("hash_mismatch").rejected == ()
    error = SnapshotError("no_records", [["a", "#0", "bad_type"], ("b", "Z-0000-0000", "duplicate_record")])
    assert error.rejected == (("a", "#0", "bad_type"), ("b", "Z-0000-0000", "duplicate_record"))
    assert isinstance(error.rejected, tuple) and all(isinstance(item, tuple) for item in error.rejected)
    assert isinstance(error, ValueError) and error.code == "no_records"


@pytest.mark.req("DATA-10")
def test_other_codes_carry_no_rejections(snap):
    (snap / "responses" / f"{IDS[0]}.json").write_bytes(b"changed")
    with pytest.raises(SnapshotError) as error:
        load_snapshot(snap, LIST)
    assert error.value.code == "hash_mismatch" and error.value.rejected == ()


# ---------------------------------------------------------------- snapshot record

@pytest.mark.req("DATA-9", "DATA-10")
def test_snapshot_record(snap):
    imported = load_snapshot(snap, LIST)
    record = imported.records[2]
    entry = json.loads((snap / "provenance.json").read_bytes())["queries"][1]
    result = snapshot_record(imported, record)
    assert result == {
        "snapshot_id": SNAPSHOT_ID,
        "query_id": IDS[1],
        "source_url": entry["source_url"],
        "response_sha256": entry["response_sha256"],
        "record": record_to_dict(record),
    }
    assert list(result) == ["snapshot_id", "query_id", "source_url", "response_sha256", "record"]
    last = snapshot_record(imported, imported.records[-1])
    assert last["query_id"] == IDS[12] and last["source_url"] == build_url(LIST.queries[12])


@pytest.mark.req("DATA-9", "DATA-10")
def test_snapshot_record_refuses_a_record_not_in_the_snapshot(snap):
    imported = load_snapshot(snap, LIST)
    stranger = dataclasses.replace(imported.records[0], reason_for_recall="other")
    with pytest.raises(ValueError):
        snapshot_record(imported, stranger)
    assert snapshot_record(imported, copy.deepcopy(imported.records[0]))["query_id"] == IDS[0]
