"""Key test (spec 2026-11-30-rca-agent): the RCA eval dataset loaders (RCA-1, PA-a, DATA-4, DATA-10, DATA-12).

Every refusal of `load_recalls`, `verify_recalls` (on a synthetic snapshot) and `load_cases`; both
shipped files load with the PO's review hashes.

Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import copy
import dataclasses
import hashlib
import json
from datetime import date
from pathlib import Path
from types import MappingProxyType

import pytest

import capa.recalls as recalls_module
import evals.rca_dataset as dataset
import evals.review_dataset as review_dataset
from capa.capa_file import canonical_json
from capa.rca import RcaView
from capa.recalls import QUERY_LIST_PATH, RecallRecord, SnapshotImport, load_query_list, record_to_dict
from evals.rca_dataset import (
    DATASET_VERSION,
    DEFAULT_CASES_PATH,
    DEFAULT_RECALLS_PATH,
    POTENTIAL_PREFIX,
    RcaCase,
    RcaDatasetError,
    RecallItem,
    load_cases,
    load_recalls,
    verify_recalls,
)

ROOT = Path(__file__).resolve().parents[2]
RECALL_ROWS = [json.loads(line) for line in DEFAULT_RECALLS_PATH.read_text(encoding="utf-8").splitlines()]
CASE_ROWS = [json.loads(line) for line in DEFAULT_CASES_PATH.read_text(encoding="utf-8").splitlines()]
CAUSES = [query.root_cause for query in load_query_list(QUERY_LIST_PATH).queries]


def digest(value):
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def rehash_recall(row):
    row["review"]["sha256"] = digest({"fields": {k: v for k, v in row.items() if k != "review"}, "redactions": row["review"]["redactions"]})
    return row


def rehash_case(row):
    row["review"]["sha256"] = digest({"fields": {k: v for k, v in row.items() if k != "review"}})
    return row


def write(tmp_path, rows, name="file.jsonl"):
    path = tmp_path / name
    path.write_text("".join(canonical_json(row) + "\n" for row in rows), encoding="utf-8")
    return path


def recall_rows():
    return copy.deepcopy(RECALL_ROWS)


def case_rows():
    return copy.deepcopy(CASE_ROWS)


def recall_code(tmp_path, rows):
    with pytest.raises(RcaDatasetError) as caught:
        load_recalls(write(tmp_path, rows))
    return caught.value.code


SHIPPED_RECALLS = load_recalls()


def case_code(tmp_path, rows, recalls=SHIPPED_RECALLS):
    with pytest.raises(RcaDatasetError) as caught:
        load_cases(recalls, write(tmp_path, rows, "cases.jsonl"))
    return caught.value.code


def with_redacted_row(index=0, spans=((0, 3),), code="firm_identifier"):
    """A recall row whose text holds one [REDACTED] per span, consistent and rehashed."""
    rows = recall_rows()
    row = rows[index]
    row["reason_for_recall"] = " ".join(["[REDACTED]"] * len(spans)) + " text."
    row["review"]["redactions"] = [{"code": code, "start": s, "end": e} for s, e in spans]
    rehash_recall(row)
    return rows


# ---------- constants and single source ----------

@pytest.mark.req("DATA-4", "DATA-12")
def test_constants_and_single_source():
    assert DATASET_VERSION == "1"
    assert DEFAULT_RECALLS_PATH == ROOT / "evals" / "rca" / "recalls-v1.jsonl"
    assert DEFAULT_CASES_PATH == ROOT / "evals" / "rca" / "cases-v1.jsonl"
    assert POTENTIAL_PREFIX == "External signal: a recall of a comparable device by another manufacturer, as published: "
    for name in ("PRODUCT_RES_PATTERN", "EVENT_PATTERN", "CFRES_PATTERN", "DEVICE_CLASSES", "MAPPING_VERSION", "MARKERS"):
        assert getattr(dataset, name) is getattr(recalls_module, name), name
    for name in ("COMPANY_NAMES", "REVIEW_CHECKS", "REDACTION_CODES", "REDACTED"):
        assert getattr(dataset, name) is getattr(review_dataset, name), name


# ---------- load_recalls ----------

@pytest.mark.req("DATA-4")
def test_shipped_recalls_load():
    items = load_recalls()
    assert [item.recall_item_id for item in items] == [f"F{n:02d}" for n in range(1, 16)]
    item = items[0]
    assert isinstance(item, RecallItem) and isinstance(item.redaction_markers, tuple)
    assert isinstance(item.review, MappingProxyType) and isinstance(item.review["redactions"], tuple)
    with pytest.raises(TypeError):
        item.review["decision"] = "dropped"
    assert sum(len(item.review["redactions"]) for item in items) == 12
    assert {item.review["by"] for item in items} == {"PO"} and {item.review["decision"] for item in items} == {"clear"}
    assert [f.name for f in dataclasses.fields(RecallItem)] == [
        "recall_item_id", "record_id", "product_res_number", "res_event_number", "cfres_id", "snapshot_id", "query_id",
        "source_url", "response_sha256", "record_sha256", "mapping_version", "posted_on", "recall_status", "root_cause",
        "product_code", "device_class", "reason_for_recall", "redaction_markers", "review"]


@pytest.mark.req("DATA-4")
def test_item_fields_are_read_as_stored(tmp_path):
    rows = with_redacted_row(4, ((0, 2), (5, 9)))
    items = load_recalls(write(tmp_path, rows))
    row = rows[4]
    item = items[4]
    for key, value in row.items():
        got = getattr(item, key)
        if key == "redaction_markers":
            assert got == tuple(value)
        elif key == "review":
            assert {k: v for k, v in got.items() if k != "redactions"} == {k: v for k, v in value.items() if k != "redactions"}
            assert [dict(span) for span in got["redactions"]] == value["redactions"]
        else:
            assert got == value, key


@pytest.mark.req("DATA-4")
@pytest.mark.parametrize("text", [
    "", "\n", "not json\n", "[1, 2]\n", "5\n", "null\n", '"F01"\n',
])
def test_recall_file_bad_shape_text(tmp_path, text):
    path = tmp_path / "file.jsonl"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(RcaDatasetError) as caught:
        load_recalls(path)
    assert caught.value.code == "bad_shape"


@pytest.mark.req("DATA-4")
def test_unreadable_files_are_bad_shape(tmp_path):
    for loader in (load_recalls, lambda path: load_cases(SHIPPED_RECALLS, path)):
        with pytest.raises(RcaDatasetError) as caught:
            loader(tmp_path / "absent.jsonl")
        assert caught.value.code == "bad_shape"
        bad = tmp_path / "latin.jsonl"
        bad.write_bytes(b'{"x": "\xe9"}\n')
        with pytest.raises(RcaDatasetError) as caught:
            loader(bad)
        assert caught.value.code == "bad_shape"


@pytest.mark.req("DATA-4")
def test_recall_file_needs_a_final_newline_and_no_empty_line(tmp_path):
    good = write(tmp_path, recall_rows()).read_text(encoding="utf-8")
    for text in (good[:-1], good + "\n", good.replace("\n", "\n\n", 1), good[:-1] + " ", good[:-1] + "\t"):
        path = tmp_path / "x.jsonl"
        path.write_text(text, encoding="utf-8")
        with pytest.raises(RcaDatasetError) as caught:
            load_recalls(path)
        assert caught.value.code == "bad_shape"


@pytest.mark.req("DATA-4")
@pytest.mark.parametrize("change", [
    lambda r: r.pop("query_id"),
    lambda r: r.update(action="Recall."),
    lambda r: r.update(cfres_id=185174),
    lambda r: r.update(device_class=2),
    lambda r: r.update(recall_status=["Terminated"]),
    lambda r: r.update(redaction_markers="(b)(4)"),
    lambda r: r.update(redaction_markers=[4]),
    lambda r: r.update(review=[]),
    lambda r: r.update(posted_on=20210118),
    lambda r: r.update(reason_for_recall=None),
    lambda r: r.update(product_res_number=None),
])
def test_recall_bad_shape_in_a_later_row(tmp_path, change):
    rows = recall_rows()
    change(rows[3])
    assert recall_code(tmp_path, rows) == "bad_shape"


@pytest.mark.req("DATA-4")
def test_recall_ids_consecutive_and_ordered(tmp_path):
    rows = recall_rows()
    rows[2]["recall_item_id"] = "F04"
    assert recall_code(tmp_path, [rehash_recall(r) for r in rows]) == "bad_value"
    rows = recall_rows()
    rows[0]["recall_item_id"] = "F00"
    assert recall_code(tmp_path, [rehash_recall(r) for r in rows]) == "bad_value"
    rows = recall_rows()
    rows[5], rows[6] = rows[6], rows[5]
    rows[5]["recall_item_id"], rows[6]["recall_item_id"] = "F06", "F07"
    assert recall_code(tmp_path, [rehash_recall(r) for r in rows]) == "bad_value"
    rows = recall_rows()
    rows[7] = copy.deepcopy(rows[6])
    rows[7]["recall_item_id"] = "F08"
    assert recall_code(tmp_path, [rehash_recall(r) for r in rows]) == "bad_value"
    load_recalls(write(tmp_path, recall_rows()[:3]))


@pytest.mark.req("DATA-4")
@pytest.mark.parametrize("key,value", [
    ("product_res_number", "Z-931-2021"), ("product_res_number", "z-0931-2021"), ("product_res_number", "Z-0931-21"),
    ("res_event_number", "8707"), ("res_event_number", "870755"), ("res_event_number", "8707a"),
    ("cfres_id", "18517a"), ("cfres_id", ""), ("cfres_id", "12345678901"),
    ("snapshot_id", "rec-20261130T195555Z"), ("snapshot_id", "rec-2026113t195555z"), ("snapshot_id", "wl-20261130t195555z"),
    ("query_id", "Employee-error"), ("query_id", "employee_error"), ("query_id", "-employee"),
    ("source_url", ""), ("source_url", "https://api.fda.gov/device/recall.json"), ("source_url", "http://api.fda.gov/device/recall.json?x"),
    ("source_url", "https://api.fda.gov/device/event.json?x"),
    ("response_sha256", "A" * 64), ("response_sha256", "a" * 63), ("record_sha256", "g" * 64), ("record_sha256", "a" * 65),
    ("product_code", "NK"), ("product_code", "nkg"), ("product_code", "NKG1"),
    ("mapping_version", "2"), ("mapping_version", ""),
    ("posted_on", "2021-02-30"), ("posted_on", "2021-1-27"), ("posted_on", "27/01/2021"),
    ("root_cause", "Other"), ("root_cause", "employee error"), ("root_cause", "Employee error "), ("root_cause", "Training"),
    ("device_class", "4"), ("device_class", "II"), ("device_class", ""),
    ("redaction_markers", ["(b)(6)", "(b)(4)"]), ("redaction_markers", ["(b)(4)", "(b)(4)"]), ("redaction_markers", ["(b)(5)"]),
    ("redaction_markers", ["(b)(3)", "(b)(4)"]), ("redaction_markers", ["(b)(4)", "(b)(5)"]),
    ("reason_for_recall", "   "), ("recall_status", ""),
])
def test_recall_bad_value_in_a_later_row(tmp_path, key, value):
    rows = recall_rows()
    rows[5][key] = value
    assert recall_code(tmp_path, [rehash_recall(r) for r in rows]) == "bad_value"


@pytest.mark.req("DATA-4")
def test_record_id_must_follow_the_product_number(tmp_path):
    rows = recall_rows()
    rows[5]["record_id"] = rows[4]["record_id"]
    assert recall_code(tmp_path, [rehash_recall(r) for r in rows]) == "bad_value"
    rows = recall_rows()
    rows[5]["record_id"] = rows[5]["product_res_number"]
    assert recall_code(tmp_path, [rehash_recall(r) for r in rows]) == "bad_value"


@pytest.mark.req("DATA-4")
@pytest.mark.parametrize("key,value", [
    ("cfres_id", None), ("cfres_id", "1"), ("cfres_id", "1234567890"), ("device_class", None), ("recall_status", None),
    ("redaction_markers", []), ("redaction_markers", ["(b)(4)"]), ("redaction_markers", ["(b)(6)"]),
    ("redaction_markers", ["(b)(4)", "(b)(6)"]), ("posted_on", "2024-02-29"),
] + [("device_class", value) for value in recalls_module.DEVICE_CLASSES] + [("root_cause", value) for value in CAUSES])
def test_recall_values_accepted(tmp_path, key, value):
    rows = recall_rows()
    rows[5][key] = value
    load_recalls(write(tmp_path, [rehash_recall(r) for r in rows]))


@pytest.mark.req("DATA-4")
@pytest.mark.parametrize("change", [
    lambda v: v.pop("checks"),
    lambda v: v.update(note="ok"),
    lambda v: v.update(decision="dropped"),
    lambda v: v.update(decision="Clear"),
    lambda v: v.update(by="Claude"),
    lambda v: v.update(by="po"),
    lambda v: v.update(date="2026-11-31"),
    lambda v: v.update(date="2026/11/30"),
    lambda v: v.update(checks=["iso_text_checked", "firm_identifiers_checked", "personal_data_checked"]),
    lambda v: v.update(checks=["firm_identifiers_checked", "personal_data_checked"]),
    lambda v: v.update(sha256="A" * 64),
    lambda v: v.update(sha256="a" * 63),
])
def test_recall_bad_review(tmp_path, change):
    rows = recall_rows()
    change(rows[8]["review"])
    assert recall_code(tmp_path, rows) == "bad_review"


@pytest.mark.req("DATA-4")
@pytest.mark.parametrize("spans", [
    "none", 5, {"code": "firm_identifier"}, [["firm_identifier", 0, 3]], [{"code": "firm_identifier", "start": 0}],
    [{"code": "firm_identifier", "start": 0, "end": 3, "text": "Yuk"}],
    [{"code": "brand", "start": 0, "end": 3}], [{"code": "Firm_identifier", "start": 0, "end": 3}],
    [{"code": "firm_identifier", "start": 0.0, "end": 3}], [{"code": "firm_identifier", "start": 0, "end": "3"}],
    [{"code": "firm_identifier", "start": False, "end": 3}],
    [{"code": "firm_identifier", "start": -1, "end": 3}],
    [{"code": "firm_identifier", "start": 3, "end": 3}],
    [{"code": "firm_identifier", "start": 4, "end": 3}],
])
def test_bad_redaction_entry(tmp_path, spans):
    rows = with_redacted_row(9)
    rows[9]["review"]["redactions"] = spans
    rehash_recall(rows[9]) if isinstance(spans, list) else None
    assert recall_code(tmp_path, rows) == "bad_redaction"


@pytest.mark.req("DATA-4")
def test_redaction_order_edges(tmp_path):
    good = with_redacted_row(9, ((0, 3), (3, 6)))
    load_recalls(write(tmp_path, good))
    overlapping = with_redacted_row(9, ((0, 4), (3, 6)))
    assert recall_code(tmp_path, overlapping) == "bad_redaction"
    backwards = with_redacted_row(9, ((5, 8), (0, 3)))
    assert recall_code(tmp_path, backwards) == "bad_redaction"


@pytest.mark.req("DATA-4")
def test_redaction_count_must_match_the_text(tmp_path):
    rows = with_redacted_row(9, ((0, 3), (5, 9)))
    rows[9]["reason_for_recall"] = "[REDACTED] text."
    assert recall_code(tmp_path, [rehash_recall(r) for r in rows]) == "bad_redaction"
    rows = with_redacted_row(9, ((0, 3),))
    rows[9]["reason_for_recall"] = "[REDACTED] and [REDACTED]."
    assert recall_code(tmp_path, [rehash_recall(r) for r in rows]) == "bad_redaction"
    rows = recall_rows()
    rows[9]["reason_for_recall"] += " [REDACTED]"
    assert recall_code(tmp_path, [rehash_recall(r) for r in rows]) == "bad_redaction"


@pytest.mark.req("DATA-4")
@pytest.mark.parametrize("code", review_dataset.REDACTION_CODES)
def test_every_redaction_code_accepted(tmp_path, code):
    load_recalls(write(tmp_path, with_redacted_row(9, ((0, 3),), code)))


@pytest.mark.req("DATA-4")
@pytest.mark.parametrize("key,value", [
    ("posted_on", "2021-01-19"), ("recall_status", "Completed"), ("device_class", "3"), ("cfres_id", "185175"),
    ("res_event_number", "87076"), ("source_url", "https://api.fda.gov/device/recall.json?x=1"),
    ("response_sha256", "b" * 64), ("record_sha256", "c" * 64), ("product_code", "AAA"),
    ("root_cause", "Process control"), ("query_id", "other-query"), ("snapshot_id", "rec-20261201t000000z"),
    ("reason_for_recall", "Another [REDACTED] reason."), ("redaction_markers", ["(b)(4)"]),
])
def test_every_reviewed_field_is_in_the_hash(tmp_path, key, value):
    rows = recall_rows()
    assert rows[10][key] != value
    rows[10][key] = value
    assert recall_code(tmp_path, rows) == "review_mismatch"


@pytest.mark.req("DATA-4")
def test_redactions_are_in_the_hash(tmp_path):
    rows = with_redacted_row(10, ((0, 3),))
    rows[10]["review"]["redactions"][0]["end"] = 4
    assert recall_code(tmp_path, rows) == "review_mismatch"
    rows = with_redacted_row(10, ((0, 3),), "firm_identifier")
    rows[10]["review"]["redactions"][0]["code"] = "third_party_name"
    assert recall_code(tmp_path, rows) == "review_mismatch"
    rows = with_redacted_row(10, ((0, 3),))
    fields = {k: v for k, v in rows[10].items() if k != "review"}
    rows[10]["review"]["sha256"] = digest({"fields": fields, "redactions": []})
    assert recall_code(tmp_path, rows) == "review_mismatch"
    rows[10]["review"]["sha256"] = digest({"fields": fields})
    assert recall_code(tmp_path, rows) == "review_mismatch"


# ---------- verify_recalls ----------

def make_record(number, event, text, posted="2021-01-18", status="Terminated", cause="Process control", markers=()):
    return RecallRecord("RECALL-" + number, "fda_device_recall", "1", number, event, "1" + event[:5], status,
                        None, date.fromisoformat(posted), None, "NKG", "2", cause, text, None, None, None, tuple(markers))


QUERIES = ({"query_id": "process-control", "source_url": "https://api.fda.gov/device/recall.json?q=pc", "response_sha256": "1" * 64},
           {"query_id": "device-design", "source_url": "https://api.fda.gov/device/recall.json?q=dd", "response_sha256": "2" * 64})
RECORDS = (make_record("Z-0001-2021", "80001", "The Brandname screw was mismarked."),
           make_record("Z-0002-2021", "80002", "Seal (b)(4) leaked at Brandname plant.", "2021-02-03", "Completed", "Device Design", ("(b)(4)",)))
SNAPSHOT = SnapshotImport("rec-20261130t195555z", MappingProxyType({"queries": QUERIES}), RECORDS,
                          ("process-control", "device-design"), ())


def item_for(record, spans, query, snapshot_id="rec-20261130t195555z", ident="F01"):
    text = record.reason_for_recall
    for start, end in reversed(spans):
        text = text[:start] + "[REDACTED]" + text[end:]
    mapped = record_to_dict(record)
    review = MappingProxyType({"decision": "clear", "by": "PO", "date": "2026-11-30",
                               "checks": list(review_dataset.REVIEW_CHECKS),
                               "redactions": tuple(MappingProxyType({"code": "firm_identifier", "start": s, "end": e}) for s, e in spans),
                               "sha256": "0" * 64})
    return RecallItem(ident, record.record_id, record.product_res_number, record.res_event_number, record.cfres_id,
                      snapshot_id, query["query_id"], query["source_url"], query["response_sha256"], digest(mapped),
                      record.mapping_version, mapped["posted_on"], record.recall_status, record.root_cause,
                      record.product_code, record.device_class, text, tuple(record.redaction_markers), review)


def brand(record):
    start = record.reason_for_recall.index("Brandname")
    return ((start, start + len("Brandname")),)


GOOD_ITEMS = (item_for(RECORDS[0], brand(RECORDS[0]), QUERIES[0]), item_for(RECORDS[1], brand(RECORDS[1]), QUERIES[1], ident="F02"))


@pytest.mark.req("DATA-4", "DATA-10")
def test_verify_accepts_consistent_items():
    verify_recalls(GOOD_ITEMS, SNAPSHOT)
    verify_recalls(GOOD_ITEMS[1:], SNAPSHOT)
    verify_recalls((item_for(RECORDS[0], (), QUERIES[0]),), SNAPSHOT)


def replaced(item, **changes):
    return RecallItem(**{**{f: getattr(item, f) for f in RecallItem.__dataclass_fields__}, **changes})


@pytest.mark.req("DATA-4", "DATA-10")
@pytest.mark.parametrize("changes", [
    {"snapshot_id": "rec-20261201t000000z"},
    {"snapshot_id": "rec-20261101t000000z"},
    {"record_sha256": "0" * 64},
    {"reason_for_recall": "The [REDACTED] screw was mismarked"},
    {"reason_for_recall": "The [REDACTED] screw was mismarked.."},
    {"record_id": "RECALL-Z-0009-2021"},
    {"record_sha256": "f" * 64},
    {"query_id": "device-design"},
    {"source_url": QUERIES[1]["source_url"]},
    {"response_sha256": QUERIES[1]["response_sha256"]},
    {"product_res_number": "Z-0002-2021"},
    {"res_event_number": "80002"},
    {"cfres_id": "180002"},
    {"mapping_version": "2"},
    {"posted_on": "2021-02-03"},
    {"recall_status": "Completed"},
    {"root_cause": "Device Design"},
    {"product_code": "ABC"},
    {"device_class": "3"},
    {"redaction_markers": ("(b)(4)",)},
    {"reason_for_recall": "The [REDACTED] screw was mismarked!"},
])
def test_verify_refuses_a_mismatch_in_a_later_item(changes):
    with pytest.raises(RcaDatasetError) as caught:
        verify_recalls((GOOD_ITEMS[1], replaced(GOOD_ITEMS[0], **changes)), SNAPSHOT)
    assert caught.value.code == "snapshot_mismatch"


@pytest.mark.req("DATA-4")
def test_verify_compares_the_markers_both_ways():
    missing = replaced(GOOD_ITEMS[1], redaction_markers=())
    with pytest.raises(RcaDatasetError) as caught:
        verify_recalls((missing,), SNAPSHOT)
    assert caught.value.code == "snapshot_mismatch"
    extra = replaced(GOOD_ITEMS[1], redaction_markers=("(b)(4)", "(b)(6)"))
    with pytest.raises(RcaDatasetError) as caught:
        verify_recalls((extra,), SNAPSHOT)
    assert caught.value.code == "snapshot_mismatch"


@pytest.mark.req("DATA-4")
def test_verify_compares_the_applied_spans():
    (start, end), = brand(RECORDS[0])
    wrong_span = item_for(RECORDS[0], ((start, end - 1),), QUERIES[0])
    wrong_span = replaced(wrong_span, reason_for_recall=GOOD_ITEMS[0].reason_for_recall)
    with pytest.raises(RcaDatasetError) as caught:
        verify_recalls((wrong_span,), SNAPSHOT)
    assert caught.value.code == "snapshot_mismatch"


@pytest.mark.req("DATA-4")
def test_verify_span_rules():
    length = len(RECORDS[0].reason_for_recall)
    past = item_for(RECORDS[0], ((30, length),), QUERIES[0])
    verify_recalls((past,), SNAPSHOT)
    review = dict(past.review)
    review["redactions"] = (MappingProxyType({"code": "firm_identifier", "start": 30, "end": length + 1}),)
    with pytest.raises(RcaDatasetError) as caught:
        verify_recalls((replaced(past, review=MappingProxyType(review)),), SNAPSHOT)
    assert caught.value.code == "bad_redaction"
    marker_start = RECORDS[1].reason_for_recall.index("(b)(4)")
    for start, end in ((marker_start, marker_start + 1), (marker_start - 2, marker_start + 1), (marker_start + 5, marker_start + 9)):
        overlap = item_for(RECORDS[1], ((start, end),), QUERIES[1], ident="F02")
        with pytest.raises(RcaDatasetError) as caught:
            verify_recalls((overlap,), SNAPSHOT)
        assert caught.value.code == "bad_redaction", (start, end)
    beside = item_for(RECORDS[1], ((marker_start - 1, marker_start),), QUERIES[1], ident="F02")
    verify_recalls((beside,), SNAPSHOT)
    after = item_for(RECORDS[1], ((marker_start + 6, marker_start + 8),), QUERIES[1], ident="F02")
    verify_recalls((after,), SNAPSHOT)
    before = item_for(RECORDS[1], ((0, 4),), QUERIES[1], ident="F02")
    verify_recalls((before,), SNAPSHOT)


@pytest.mark.req("DATA-4")
def test_verify_refuses_a_source_that_already_holds_the_placeholder():
    record = make_record("Z-0003-2021", "80003", "Text with [REDACTED] already.")
    snapshot = SnapshotImport("rec-20261130t195555z", MappingProxyType({"queries": QUERIES}), (record,), ("process-control",), ())
    with pytest.raises(RcaDatasetError) as caught:
        verify_recalls((item_for(record, (), QUERIES[0]),), snapshot)
    assert caught.value.code == "bad_redaction"


# ---------- load_cases ----------

@pytest.mark.req("RCA-1", "PA-a", "DATA-12")
def test_shipped_cases_load():
    cases = load_cases(load_recalls())
    assert [case.case_id for case in cases] == [f"C{n:02d}" for n in range(1, 16)]
    assert all(isinstance(case, RcaCase) and isinstance(case.view, RcaView) for case in cases)
    assert sorted(case.source_recall for case in cases) == [f"F{n:02d}" for n in range(1, 16)]
    assert sum(case.view.nonconformity == "potential" for case in cases) == 3
    categories = [category for case in cases for _, category in case.symptom_labels]
    assert {category: categories.count(category) for category in set(categories)} == {
        "human_error": 3, "training": 3, "supplier": 3, "unknown": 3, "restates_problem": 3}
    assert sum(len(case.genuine_causes) for case in cases) == 15
    assert sum(bool(case.relevant_history) for case in cases) == 6
    case = cases[0]
    row = CASE_ROWS[0]
    assert case.symptom_labels == tuple(tuple(pair) for pair in row["symptom_labels"])
    for key in ("genuine_causes", "clue_ids", "clue_categories", "relevant_history", "distractor_history"):
        assert getattr(case, key) == tuple(row[key]), key
    assert case.view.json() == row["view"] and case.source_recall == row["source_recall"]


@pytest.mark.req("DATA-12")
def test_symptom_seeds_are_not_always_first_or_by_the_author():
    positions = set()
    sources = set()
    for row in CASE_ROWS:
        causes = row["view"]["draft_causes"]
        for ident, _ in row["symptom_labels"]:
            index = [c["id"] for c in causes].index(ident)
            positions.add(index)
            sources.add(causes[index]["source"])
    assert positions == {0, 1} and sources == {"author", "contributor"}


@pytest.mark.req("DATA-12")
@pytest.mark.parametrize("text", ["", "\n", "not json\n", '"C01"\n'])
def test_case_file_bad_shape_text(tmp_path, text):
    path = tmp_path / "cases.jsonl"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(RcaDatasetError) as caught:
        load_cases(SHIPPED_RECALLS, path)
    assert caught.value.code == "bad_shape"


@pytest.mark.req("DATA-12")
@pytest.mark.parametrize("change", [
    lambda r: r.pop("clue_ids"),
    lambda r: r.update(kind="detected"),
    lambda r: r.update(case_id=4),
    lambda r: r.update(source_recall=None),
    lambda r: r.update(review="clear"),
    lambda r: r.update(symptom_labels=[["DC1", "human_error", "x"]]),
    lambda r: r.update(symptom_labels=[["DC1", 1]]),
    lambda r: r.update(symptom_labels=["DC1"]),
    lambda r: r.update(symptom_labels=[["DC1"]]),
    lambda r: r.update(symptom_labels=[[]]),
    lambda r: r.update(symptom_labels={"DC1": "human_error"}),
    lambda r: r.update(genuine_causes="DC2"),
    lambda r: r.update(clue_ids=[1]),
    lambda r: r.update(clue_categories="method"),
    lambda r: r.update(relevant_history=None),
    lambda r: r.update(distractor_history=[None]),
])
def test_case_bad_shape_in_a_later_row(tmp_path, change):
    rows = case_rows()
    change(rows[3])
    assert case_code(tmp_path, rows) == "bad_shape"


@pytest.mark.req("DATA-12")
def test_case_bad_view(tmp_path):
    rows = case_rows()
    rows[4]["view"].pop("history")
    assert case_code(tmp_path, [rehash_case(r) for r in rows]) == "bad_view"
    rows = case_rows()
    rows[4]["view"]["draft_causes"][1]["id"] = rows[4]["view"]["draft_causes"][0]["id"]
    assert case_code(tmp_path, [rehash_case(r) for r in rows]) == "bad_view"


@pytest.mark.req("DATA-12")
def test_case_ids_consecutive(tmp_path):
    rows = case_rows()
    rows[2]["case_id"] = "C04"
    assert case_code(tmp_path, [rehash_case(r) for r in rows]) == "bad_value"
    rows = case_rows()
    rows[0]["case_id"] = "C00"
    assert case_code(tmp_path, [rehash_case(r) for r in rows]) == "bad_value"


@pytest.mark.req("DATA-12")
def test_company_rules(tmp_path):
    rows = case_rows()
    rows[5]["view"]["company"] = "Alder Medical"
    assert case_code(tmp_path, [rehash_case(r) for r in rows]) == "bad_value"
    rows = case_rows()
    rows[5]["view"]["company"] = rows[1]["view"]["company"]
    assert case_code(tmp_path, [rehash_case(r) for r in rows]) == "bad_value"
    rows = case_rows()
    unused = [name for name in review_dataset.COMPANY_NAMES if name not in {r["view"]["company"] for r in rows}]
    rows[5]["view"]["company"] = unused[-1]
    load_cases(SHIPPED_RECALLS, write(tmp_path, [rehash_case(r) for r in rows], "cases.jsonl"))


@pytest.mark.req("DATA-12")
@pytest.mark.parametrize("change", [
    lambda r: r["symptom_labels"][0].__setitem__(1, "human error"),
    lambda r: r["symptom_labels"][0].__setitem__(1, "symptom"),
    lambda r: r.update(clue_ids=[]),
    lambda r: r.update(clue_categories=[]),
    lambda r: r.update(clue_categories=r["clue_categories"] + ["Machine"]),
    lambda r: r.update(clue_categories=r["clue_categories"] + ["money"]),
    lambda r: r.update(clue_categories=r["clue_categories"] + [r["clue_categories"][0]]),
    lambda r: r.update(clue_ids=r["clue_ids"] + [r["clue_ids"][0]]),
])
def test_case_bad_value_in_a_later_row(tmp_path, change):
    rows = case_rows()
    change(rows[6])
    assert case_code(tmp_path, [rehash_case(r) for r in rows]) == "bad_value"


@pytest.mark.req("DATA-12")
@pytest.mark.parametrize("category", ["human_error", "training", "supplier", "unknown", "restates_problem"])
def test_every_symptom_category_accepted(tmp_path, category):
    rows = case_rows()
    rows[6]["symptom_labels"][0][1] = category
    load_cases(SHIPPED_RECALLS, write(tmp_path, [rehash_case(r) for r in rows], "cases.jsonl"))


@pytest.mark.req("DATA-12")
@pytest.mark.parametrize("category", ["people", "method", "machine", "material", "measurement", "environment"])
def test_every_clue_category_accepted(tmp_path, category):
    rows = case_rows()
    rows[6]["clue_categories"] = [category]
    load_cases(SHIPPED_RECALLS, write(tmp_path, [rehash_case(r) for r in rows], "cases.jsonl"))


def first_history_case():
    return next(i for i, r in enumerate(CASE_ROWS) if r["relevant_history"] and r["distractor_history"] and i > 0)


@pytest.mark.req("DATA-12")
@pytest.mark.parametrize("change", [
    lambda r: r.update(genuine_causes=[]),
    lambda r: r.update(genuine_causes=r["genuine_causes"] + [r["symptom_labels"][0][0]]),
    lambda r: r.update(genuine_causes=r["genuine_causes"] + ["DC9"]),
    lambda r: r.update(symptom_labels=r["symptom_labels"] + [["DC9", "unknown"]]),
    lambda r: r.update(clue_ids=[r["view"]["events"][0]["id"]]),
    lambda r: r.update(clue_ids=[r["view"]["draft_causes"][0]["id"]]),
    lambda r: r.update(clue_ids=[r["view"]["history"][0]["id"]]),
    lambda r: r.update(clue_ids=r["clue_ids"] + ["QE-9999"]),
    lambda r: r.update(relevant_history=[]),
    lambda r: r.update(distractor_history=r["distractor_history"] + r["relevant_history"]),
    lambda r: r.update(relevant_history=r["relevant_history"] + ["CAPA-9998"]),
    lambda r: r.update(distractor_history=r["distractor_history"] + [r["view"]["events"][1]["id"]]),
])
def test_case_bad_label(tmp_path, change):
    rows = case_rows()
    index = first_history_case()
    change(rows[index])
    assert case_code(tmp_path, [rehash_case(r) for r in rows]) == "bad_label"


@pytest.mark.req("DATA-12")
def test_any_later_event_may_be_a_clue(tmp_path):
    rows = case_rows()
    index = next(i for i, r in enumerate(rows) if len(r["view"]["events"]) >= 3)
    rows[index]["clue_ids"] = [e["id"] for e in rows[index]["view"]["events"][1:]]
    load_cases(SHIPPED_RECALLS, write(tmp_path, [rehash_case(r) for r in rows], "cases.jsonl"))


@pytest.mark.req("DATA-12")
def test_recall_use(tmp_path):
    rows = case_rows()
    rows[7]["source_recall"] = "F99"
    assert case_code(tmp_path, [rehash_case(r) for r in rows]) == "recall_use"
    missing = tuple(item for item in SHIPPED_RECALLS if item.recall_item_id != CASE_ROWS[7]["source_recall"])
    assert case_code(tmp_path, case_rows(), missing) == "recall_use"
    extra = SHIPPED_RECALLS + (replaced(SHIPPED_RECALLS[0], recall_item_id="F16", record_id="RECALL-Z-9999-2099",
                                        product_res_number="Z-9999-2099", res_event_number="99999", cfres_id="999999",
                                        record_sha256="d" * 64),)
    assert case_code(tmp_path, case_rows(), extra) == "recall_use"
    rows = case_rows()
    twin = copy.deepcopy(rows[7])
    unused = [name for name in review_dataset.COMPANY_NAMES if name not in {r["view"]["company"] for r in rows}]
    twin["view"]["company"] = unused[0]
    rows.append(twin)
    for n, row in enumerate(rows, 1):
        row["case_id"] = f"C{n:02d}"
    assert case_code(tmp_path, [rehash_case(r) for r in rows]) == "recall_use"


def potential_index():
    return next(i for i, r in enumerate(CASE_ROWS) if r["view"]["nonconformity"] == "potential" and i > 0)


def detected_index():
    return next(i for i, r in enumerate(CASE_ROWS) if r["view"]["nonconformity"] == "detected" and i > 0)


@pytest.mark.req("DATA-12", "PA-a")
@pytest.mark.parametrize("which,change", [
    ("detected", lambda e: e.update(source="audit_finding")),
    ("detected", lambda e: e.update(source="trend_signal")),
    ("detected", lambda e: e.update(description=e["description"] + " ")),
    ("detected", lambda e: e.update(description=e["description"][1:])),
    ("detected", lambda e: e.update(description=e["description"][:-1])),
    ("potential", lambda e: e.update(description=e["description"][:-1])),
    ("detected", lambda e: e.update(description=POTENTIAL_PREFIX + e["description"])),
    ("potential", lambda e: e.update(source="ncr")),
    ("potential", lambda e: e.update(source="complaint")),
    ("potential", lambda e: e.update(description=e["description"][len(POTENTIAL_PREFIX):])),
    ("potential", lambda e: e.update(description=e["description"].replace("External signal", "External Signal"))),
])
def test_source_text(tmp_path, which, change):
    rows = case_rows()
    index = detected_index() if which == "detected" else potential_index()
    change(rows[index]["view"]["events"][0])
    assert case_code(tmp_path, [rehash_case(r) for r in rows]) == "source_text"


@pytest.mark.req("DATA-12")
@pytest.mark.parametrize("source", ["complaint", "ncr"])
def test_both_detected_sources_accepted(tmp_path, source):
    rows = case_rows()
    rows[detected_index()]["view"]["events"][0]["source"] = source
    load_cases(SHIPPED_RECALLS, write(tmp_path, [rehash_case(r) for r in rows], "cases.jsonl"))


@pytest.mark.req("DATA-12")
def test_source_text_follows_the_named_item(tmp_path):
    rows = case_rows()
    a, b = detected_index(), next(i for i, r in enumerate(CASE_ROWS) if r["view"]["nonconformity"] == "detected" and i > detected_index())
    rows[a]["source_recall"], rows[b]["source_recall"] = rows[b]["source_recall"], rows[a]["source_recall"]
    assert case_code(tmp_path, [rehash_case(r) for r in rows]) == "source_text"


def needles():
    item = SHIPPED_RECALLS[-1]
    return [item.record_id, item.product_res_number, item.res_event_number, item.snapshot_id, item.source_url,
            item.response_sha256, item.record_sha256, item.query_id, "fda.gov", "FDA.GOV", "recall-", "Recall-",
            item.record_id.lower(), item.cfres_id, f"({item.cfres_id})"]


@pytest.mark.req("DATA-10", "DATA-12")
@pytest.mark.parametrize("needle", needles())
def test_firm_trace_in_a_later_row(tmp_path, needle):
    rows = case_rows()
    rows[9]["view"]["problem_statement"] += " Ref " + needle + " here."
    assert case_code(tmp_path, [rehash_case(r) for r in rows]) == "firm_trace"


@pytest.mark.req("DATA-10")
@pytest.mark.parametrize("path", [("product",), ("problem_statement",), ("containment", 0), ("events", 1, "description"),
                                  ("draft_causes", 1, "text"), ("history", 0, "cause"), ("history", 0, "product"),
                                  ("history", 0, "problem")])
def test_firm_trace_in_any_field(tmp_path, path):
    rows = case_rows()
    index = next(i for i, r in enumerate(rows) if r["view"]["history"] and r["view"]["history"][0]["cause"] and r["view"]["containment"])
    target = rows[index]["view"]
    for step in path[:-1]:
        target = target[step]
    target[path[-1]] = target[path[-1]] + " fda.gov"
    assert case_code(tmp_path, [rehash_case(r) for r in rows]) == "firm_trace"


@pytest.mark.req("DATA-10")
def test_firm_trace_allows_a_longer_number_and_the_fda_category(tmp_path):
    item = SHIPPED_RECALLS[-1]
    rows = case_rows()
    rows[9]["view"]["problem_statement"] += f" Lot 9{item.cfres_id}1. Employee error and Process control are words."
    load_cases(SHIPPED_RECALLS, write(tmp_path, [rehash_case(r) for r in rows], "cases.jsonl"))


@pytest.mark.req("DATA-12")
@pytest.mark.parametrize("change", [
    lambda v: v.pop("checks"),
    lambda v: v.update(redactions=[]),
    lambda v: v.update(decision="approved"),
    lambda v: v.update(by="Codex"),
    lambda v: v.update(date="2026-12-32"),
    lambda v: v.update(checks=["firm_identifiers_checked"]),
    lambda v: v.update(sha256="0" * 63),
])
def test_case_bad_review(tmp_path, change):
    rows = case_rows()
    change(rows[11]["review"])
    assert case_code(tmp_path, rows) == "bad_review"


@pytest.mark.req("DATA-12")
@pytest.mark.parametrize("change", [
    lambda r: r.update(clue_categories=list(reversed(r["clue_categories"])) + ["people"]),
    lambda r: r.update(genuine_causes=list(r["genuine_causes"])) or r["view"].update(problem_statement=r["view"]["problem_statement"] + " More."),
    lambda r: r["view"]["events"][1].update(received_on="2026-01-01"),
    lambda r: r["view"].update(risk_class="low" if r["view"]["risk_class"] != "low" else "high"),
    lambda r: r.update(relevant_history=r["distractor_history"], distractor_history=r["relevant_history"]),
    lambda r: r["symptom_labels"][0].__setitem__(1, "training" if r["symptom_labels"][0][1] != "training" else "supplier"),
])
def test_every_case_field_is_in_the_hash(tmp_path, change):
    rows = case_rows()
    index = first_history_case()
    change(rows[index])
    assert case_code(tmp_path, rows) == "review_mismatch"


@pytest.mark.req("DATA-12")
def test_a_missing_last_label_is_bad_label(tmp_path):
    rows = case_rows()
    index = next(i for i, r in enumerate(rows) if i > 0 and r["symptom_labels"][0][0] == "DC1" and r["genuine_causes"] == ["DC2"])
    rows[index]["genuine_causes"] = []
    assert case_code(tmp_path, [rehash_case(r) for r in rows]) == "bad_label"


@pytest.mark.req("DATA-4", "DATA-12")
def test_cli(monkeypatch, capsys, tmp_path):
    seen = []
    monkeypatch.setattr(recalls_module, "load_snapshot", lambda path, query_list: seen.append(path) or "SNAPSHOT")
    monkeypatch.setattr(dataset, "verify_recalls", lambda items, snapshot: seen.append((len(items), snapshot)))
    assert dataset.main(["--snapshot", str(tmp_path)]) == 0
    assert capsys.readouterr().out == "ok: 15 recalls verified, 15 cases\n"
    assert seen == [tmp_path, (15, "SNAPSHOT")]

    def refuse(items, snapshot):
        raise RcaDatasetError("snapshot_mismatch")

    monkeypatch.setattr(dataset, "verify_recalls", refuse)
    assert dataset.main(["--snapshot", str(tmp_path)]) == 1
    assert capsys.readouterr().out == "refused: snapshot_mismatch\n"
