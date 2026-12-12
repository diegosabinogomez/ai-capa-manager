"""Additional boundary tests for the review dataset loaders."""

from __future__ import annotations

import copy
from datetime import date
import json
from pathlib import Path
from types import MappingProxyType

import pytest

from capa.capa_file import CapaFileError, parse_capa_file
from capa.review_gaps import GapCatalogue, GapCatalogueError, load_gap_catalogue
from capa.warning_letters import EXTRACTION_VERSION, SOURCE, URL_PREFIX, ExtractedLetter, LetterItem, LetterList, SnapshotImport
from evals.review_dataset import REDACTED, ReviewDatasetError, ReviewedItem, _read_jsonl, load_cases, load_items, verify_items


def _replace(text: str, start: int, end: int) -> str:
    return text[:start] + REDACTED + text[end:]


def _snapshot(text: str) -> SnapshotImport:
    letter = ExtractedLetter(
        source=SOURCE,
        extraction_version=EXTRACTION_VERSION,
        source_url=URL_PREFIX,
        cms="",
        issue_date=date(2026, 1, 1),
        issuing_office="Office",
        content_current_as_of=date(2026, 1, 2),
        items=(LetterItem(1, 1, ("record",), text, ()),),
    )
    return SnapshotImport(snapshot_id="wl-20260101t000000z", provenance={}, letters=(letter,), rejected=())


def _item(text: str, start: int, end: int) -> ReviewedItem:
    return ReviewedItem(
        item_id="W01",
        snapshot_id="wl-20260101t000000z",
        extraction_version=EXTRACTION_VERSION,
        slug="",
        position=1,
        number=1,
        references=("record",),
        issue_date="2026-01-01",
        issuing_office="Office",
        content_current_as_of="2026-01-02",
        text=_replace(text, start, end),
        redaction_markers=(),
        review={"redactions": [{"code": "other_personal", "start": start, "end": end}]},
    )


@pytest.mark.req("DATA-4", "DATA-7")
def test_verify_items_accepts_offset_zero_without_firm_placeholder():
    text = "plain content"
    verify_items((_item(text, 0, 5),), _snapshot(text))


@pytest.mark.req("DATA-4", "DATA-7")
def test_verify_items_refuses_a_span_over_the_second_firm_placeholder():
    text = "first[FIRM]middle[FIRM]last"
    start = text.rfind("[FIRM]")
    with pytest.raises(ReviewDatasetError) as error:
        verify_items((_item(text, start, start + len("[FIRM]")),), _snapshot(text))
    assert error.value.code == "bad_redaction"


def _catalogue(title: str) -> str:
    return f'''version = "1"

[[gap]]
code = "PR-1"
scope = "problem_risk"
sop = "7.3.1"
default_severity = "major"
critical_if_high = false
device_knowledge = false
title = "{title}"
'''


@pytest.mark.req("DATA-8")
@pytest.mark.parametrize("title", ("Isolation check", "Comparison check"))
def test_catalogue_titles_with_iso_substrings_load(tmp_path: Path, title: str):
    path = tmp_path / "catalogue.toml"
    path.write_text(_catalogue(title), encoding="utf-8")
    assert load_gap_catalogue(path).gaps["PR-1"].title == title


@pytest.mark.req("DATA-8")
@pytest.mark.parametrize("title", ("iso check", "ISO check", "iSo check"))
def test_catalogue_title_with_iso_word_is_refused(tmp_path: Path, title: str):
    path = tmp_path / "catalogue.toml"
    path.write_text(_catalogue(title), encoding="utf-8")
    with pytest.raises(GapCatalogueError) as error:
        load_gap_catalogue(path)
    assert error.value.code == "bad_catalogue"


def _write_jsonl(path: Path, value: dict[str, object]) -> Path:
    path.write_text(json.dumps(value) + "\n", encoding="utf-8")
    return path


def _item_record() -> dict[str, object]:
    return {
        "item_id": "W01",
        "snapshot_id": "wl-20260101t000000z",
        "extraction_version": EXTRACTION_VERSION,
        "slug": "",
        "position": 1,
        "number": 1,
        "references": ["record"],
        "issue_date": "2026-01-01",
        "issuing_office": "Office",
        "content_current_as_of": "2026-01-02",
        "text": "content",
        "redaction_markers": [],
        "review": {},
    }


def _case_record() -> dict[str, object]:
    return {
        "case_id": "R01",
        "kind": "control",
        "device_group": "other",
        "device_type": "other",
        "source_item": None,
        "capa_file": {},
        "expected_gaps": [],
        "review": {},
    }


@pytest.mark.req("DATA-4")
@pytest.mark.parametrize("field", ("item_id", "snapshot_id", "extraction_version"))
@pytest.mark.parametrize("value", (7, None, True), ids=("number", "null", "bool"))
def test_item_top_level_wrong_types_are_bad_shape(tmp_path: Path, field: str, value: object):
    record = _item_record()
    record[field] = value
    letters = LetterList(version="1", sha256="0" * 64, entries=())
    with pytest.raises(ReviewDatasetError) as error:
        load_items(_write_jsonl(tmp_path / "items.jsonl", record), letters)
    assert error.value.code == "bad_shape"


@pytest.mark.req("DATA-8")
@pytest.mark.parametrize("field", ("case_id", "kind"))
@pytest.mark.parametrize("value", (7, None, True), ids=("number", "null", "bool"))
def test_case_top_level_wrong_types_are_bad_shape(tmp_path: Path, field: str, value: object):
    record = _case_record()
    record[field] = value
    catalogue = GapCatalogue(version="1", sha256="0" * 64, gaps=MappingProxyType({}))
    letters = LetterList(version="1", sha256="0" * 64, entries=())
    with pytest.raises(ReviewDatasetError) as error:
        load_cases((), _write_jsonl(tmp_path / "cases.jsonl", record), letters, catalogue)
    assert error.value.code == "bad_shape"


def _capa_top(schema_version: object) -> dict[str, object]:
    keys = (
        "schema_version", "capa_id", "company", "product", "risk_class", "state", "opened_on", "owner", "qam",
        "people", "events", "triage", "sections", "extensions", "communication",
    )
    result = {key: {} for key in keys}
    result["schema_version"] = schema_version
    return result


@pytest.mark.req("DATA-8")
@pytest.mark.parametrize("value", (7, None, True), ids=("number", "null", "bool"))
def test_schema_version_wrong_types_are_bad_shape(value: object):
    with pytest.raises(CapaFileError) as error:
        parse_capa_file(_capa_top(value))
    assert error.value.code == "bad_shape"


def _valid_capa_file() -> dict[str, object]:
    def section(content: dict[str, object]) -> dict[str, object]:
        return {
            "meta": {"revision": 1, "author": None, "approver": None, "approved_on": None},
            "content": content,
        }

    return {
        "schema_version": "1",
        "capa_id": "CAPA-0001",
        "company": "synthetic organization",
        "product": "generic device",
        "risk_class": "medium",
        "state": "CLOSURE_REVIEW",
        "opened_on": "2026-01-01",
        "owner": "U01",
        "qam": "U01",
        "people": [{"id": "U01", "role": "QAM", "title": "role"}],
        "events": [{
            "id": "QE-0001",
            "source": "audit_finding",
            "received_on": "2026-01-01",
            "description": "text",
            "complaint_record": None,
            "mdr_record": None,
            "nc_record": None,
        }],
        "triage": {
            "severity": 1,
            "occurrence": 1,
            "risk_class": "medium",
            "decision": "capa",
            "rationale": "text",
            "containment_decision": None,
            "signed_by": None,
            "signed_on": None,
        },
        "sections": {
            "problem_risk": section({
                "statement": "text",
                "severity": None,
                "occurrence": None,
                "risk_change_reason": None,
            }),
            "containment": section({
                "actions": [{
                    "id": "C1",
                    "description": "text",
                    "owner": None,
                    "done_on": None,
                    "result": None,
                }],
                "none_needed_reason": None,
                "evidence": ["text"],
            }),
            "investigation": section({
                "method": None,
                "hypotheses": [{
                    "id": "H1",
                    "text": "text",
                    "verification": None,
                    "outcome": None,
                    "evidence": ["text"],
                }],
                "root_causes": [{"id": "RC1", "text": "text", "evidence": ["text"]}],
                "potential_causes": [{"id": "PC1", "text": "text", "evidence": ["text"]}],
                "scope_extension": [{"item": "text", "affected": None, "evidence": ["text"]}],
                "root_cause_not_found": {
                    "steps": "text",
                    "probable_cause_ids": ["text"],
                    "approved_by": None,
                },
            }),
            "action_plan": section({
                "actions": [{
                    "id": "A1",
                    "type": "corrective",
                    "description": "text",
                    "owner": None,
                    "due_on": None,
                    "cause_ids": ["text"],
                    "impact": {"adverse": None, "reason": None, "evidence": ["text"]},
                    "change_type": None,
                    "change_request": {"ref": "text", "status": None, "vv_result": None},
                    "field_action": {"ref": "text", "part806_decision": None},
                    "check_ids": ["text"],
                }],
                "cause_dispositions": [{"cause_id": "text", "disposition": "addressed", "reason": None}],
                "risk_file_update": {"needed": None, "reason": None, "record": None},
            }),
            "implementation": section({
                "actions": [{"action_id": "text", "status": "done", "completed_on": None, "evidence": ["text"]}],
            }),
            "effectiveness": section({
                "checks": [{
                    "id": "E1",
                    "action_ids": ["text"],
                    "metric": None,
                    "baseline": None,
                    "target": None,
                    "data_source": None,
                    "window_start": None,
                    "window_end": None,
                    "result": None,
                    "data": None,
                    "decided_on": None,
                }],
            }),
        },
        "extensions": [{"section": "containment", "reason": "text", "approved_by": "U01", "new_due_on": "2026-01-01"}],
        "communication": {"informed": ["text"], "informed_on": None},
    }


_SECTION_NAMES = ("problem_risk", "containment", "investigation", "action_plan", "implementation", "effectiveness")
_SECTION_WRAPPER_PATHS = tuple(
    path
    for name in _SECTION_NAMES
    for path in (
        ("sections", name),
        ("sections", name, "meta"),
        ("sections", name, "meta", "revision"),
        ("sections", name, "content"),
    )
)
_NULL_PATHS = (
    ("schema_version",), ("capa_id",), ("company",), ("product",), ("risk_class",), ("state",),
    ("opened_on",), ("owner",), ("qam",), ("people",), ("events",), ("triage",), ("sections",),
    ("extensions",),
    ("people", 0, "id"), ("people", 0, "role"), ("people", 0, "title"),
    ("events", 0, "id"), ("events", 0, "source"), ("events", 0, "received_on"), ("events", 0, "description"),
    ("triage", "severity"), ("triage", "occurrence"), ("triage", "risk_class"),
    ("triage", "decision"), ("triage", "rationale"),
    *_SECTION_WRAPPER_PATHS,
    ("sections", "problem_risk", "content", "statement"),
    ("sections", "containment", "content", "actions"),
    ("sections", "containment", "content", "actions", 0, "id"),
    ("sections", "containment", "content", "actions", 0, "description"),
    ("sections", "containment", "content", "evidence"),
    ("sections", "investigation", "content", "hypotheses"),
    ("sections", "investigation", "content", "hypotheses", 0, "id"),
    ("sections", "investigation", "content", "hypotheses", 0, "text"),
    ("sections", "investigation", "content", "hypotheses", 0, "evidence"),
    ("sections", "investigation", "content", "root_causes"),
    ("sections", "investigation", "content", "root_causes", 0, "id"),
    ("sections", "investigation", "content", "root_causes", 0, "text"),
    ("sections", "investigation", "content", "root_causes", 0, "evidence"),
    ("sections", "investigation", "content", "potential_causes"),
    ("sections", "investigation", "content", "potential_causes", 0, "id"),
    ("sections", "investigation", "content", "potential_causes", 0, "text"),
    ("sections", "investigation", "content", "potential_causes", 0, "evidence"),
    ("sections", "investigation", "content", "scope_extension"),
    ("sections", "investigation", "content", "scope_extension", 0, "item"),
    ("sections", "investigation", "content", "scope_extension", 0, "evidence"),
    ("sections", "investigation", "content", "root_cause_not_found", "steps"),
    ("sections", "investigation", "content", "root_cause_not_found", "probable_cause_ids"),
    ("sections", "action_plan", "content", "actions"),
    ("sections", "action_plan", "content", "actions", 0, "id"),
    ("sections", "action_plan", "content", "actions", 0, "type"),
    ("sections", "action_plan", "content", "actions", 0, "description"),
    ("sections", "action_plan", "content", "actions", 0, "cause_ids"),
    ("sections", "action_plan", "content", "actions", 0, "impact", "evidence"),
    ("sections", "action_plan", "content", "actions", 0, "change_request", "ref"),
    ("sections", "action_plan", "content", "actions", 0, "field_action", "ref"),
    ("sections", "action_plan", "content", "actions", 0, "check_ids"),
    ("sections", "action_plan", "content", "cause_dispositions"),
    ("sections", "action_plan", "content", "cause_dispositions", 0, "cause_id"),
    ("sections", "action_plan", "content", "cause_dispositions", 0, "disposition"),
    ("sections", "action_plan", "content", "risk_file_update"),
    ("sections", "implementation", "content", "actions"),
    ("sections", "implementation", "content", "actions", 0, "action_id"),
    ("sections", "implementation", "content", "actions", 0, "status"),
    ("sections", "implementation", "content", "actions", 0, "evidence"),
    ("sections", "effectiveness", "content", "checks"),
    ("sections", "effectiveness", "content", "checks", 0, "id"),
    ("sections", "effectiveness", "content", "checks", 0, "action_ids"),
    ("extensions", 0, "section"), ("extensions", 0, "reason"),
    ("extensions", 0, "approved_by"), ("extensions", 0, "new_due_on"),
    ("communication", "informed"),
)


@pytest.mark.req("DATA-8")
@pytest.mark.parametrize("path", _NULL_PATHS, ids=lambda path: ".".join(str(part) for part in path))
def test_schema_v1_nonnullable_fields_refuse_null_as_bad_shape(path: tuple[object, ...]):
    capa_file = _valid_capa_file()
    assert parse_capa_file(copy.deepcopy(capa_file)).json() == capa_file
    target = capa_file
    for part in path[:-1]:
        target = target[part]
    target[path[-1]] = None
    with pytest.raises(CapaFileError) as error:
        parse_capa_file(capa_file)
    assert error.value.code == "bad_shape"


@pytest.mark.req("DATA-4")
def test_items_reader_refuses_a_carriage_return_line_end(tmp_path: Path):
    path = tmp_path / "items.jsonl"
    path.write_bytes(b"{}\r\n")
    with pytest.raises(ReviewDatasetError) as error:
        load_items(path, LetterList(version="1", sha256="0" * 64, entries=()))
    assert error.value.code == "bad_shape"


@pytest.mark.req("DATA-8")
def test_cases_reader_refuses_a_carriage_return_line_end(tmp_path: Path):
    path = tmp_path / "cases.jsonl"
    path.write_bytes(b"{}\r\n")
    catalogue = GapCatalogue(version="1", sha256="0" * 64, gaps=MappingProxyType({}))
    with pytest.raises(ReviewDatasetError) as error:
        load_cases((), path, LetterList(version="1", sha256="0" * 64, entries=()), catalogue)
    assert error.value.code == "bad_shape"


@pytest.mark.req("DATA-4", "DATA-8")
def test_reader_accepts_a_json_carriage_return_escape(tmp_path: Path):
    path = tmp_path / "records.jsonl"
    path.write_text(json.dumps({"value": "\r"}) + "\n", encoding="utf-8")
    assert _read_jsonl(path) == [{"value": "\r"}]
