"""Key test (spec 2026-11-24-review-agent-dataset): warning-letter items enter a versioned file only with a bound PO review.

Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
import subprocess
import sys
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from capa.warning_letters import (
    EXTRACTION_VERSION,
    SOURCE,
    URL_PREFIX,
    ExtractedLetter,
    LetterEntry,
    LetterItem,
    LetterList,
    SnapshotImport,
)
from evals.review_dataset import (
    REDACTED,
    REDACTION_CODES,
    REVIEW_CHECKS,
    ReviewDatasetError,
    load_items,
    verify_items,
)

SNAP = "wl-20250301t101500z"
CHECKS = ["firm_identifiers_checked", "iso_text_checked", "personal_data_checked"]

ACME = LetterEntry(slug="acme-widgets-gmbh-700001-01032025", cms="700001", issue_date=date(2025, 1, 3),
                   firm_name="Acme Widgets GmbH", firm_aliases=("Acme Widgets", "Acme"),
                   item_numbers=(1, 2), kept_positions=(2,))
BOREAL = LetterEntry(slug="boreal-devices-inc-700002-02042025", cms="700002", issue_date=date(2025, 4, 2),
                     firm_name="Boreal Devices, Inc.", firm_aliases=("Boreal",),
                     item_numbers=(1, 2, 3), kept_positions=(1, 3))
LETTERS = LetterList(version="1", sha256="a" * 64, entries=(ACME, BOREAL))

ACME_TEXT = ("2. Failure to establish procedures for corrective and preventive action, as required by "
             "21 CFR 820.100(a). Specifically, [FIRM] did not review complaint (b)(6) reported by "
             "Dr. Jane Roe at the Springfield plant.")
SPANS = [("person_name", "Dr. Jane Roe"), ("firm_identifier", "Springfield")]
BOREAL_1 = "1. Failure to verify the corrective action, as required by 21 CFR 820.100(a)(4). For example, no data."
BOREAL_3 = "3. Failure to analyze complaints, as required by 21 CFR 820.100(a)(1). Specifically, none (b)(4)."


def redactions_for(text, spans):
    out = []
    for code, needle in spans:
        start = text.index(needle)
        out.append({"code": code, "start": start, "end": start + len(needle)})
    return sorted(out, key=lambda r: r["start"])


def apply(text, redactions):
    for r in sorted(redactions, key=lambda r: r["start"], reverse=True):
        text = text[: r["start"]] + REDACTED + text[r["end"]:]
    return text


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def seal(record):
    fields = {k: v for k, v in record.items() if k != "review"}
    payload = {"fields": fields, "redactions": record["review"]["redactions"]}
    record["review"]["sha256"] = hashlib.sha256(canonical(payload).encode("utf-8")).hexdigest()
    return record


def item(item_id, entry, position, number, refs, extracted, spans=(), markers=()):
    reds = redactions_for(extracted, spans)
    return seal({
        "item_id": item_id, "snapshot_id": SNAP, "extraction_version": "1", "slug": entry.slug,
        "position": position, "number": number, "references": list(refs),
        "issue_date": entry.issue_date.isoformat(), "issuing_office": "Center for Devices and Radiological Health",
        "content_current_as_of": "2025-05-01", "text": apply(extracted, reds), "redaction_markers": list(markers),
        "review": {"decision": "clear", "by": "PO", "date": "2026-11-25", "checks": list(CHECKS),
                   "redactions": reds, "sha256": ""},
    })


def records():
    return [
        item("W01", ACME, 2, 2, ["21 CFR 820.100(a)"], ACME_TEXT, SPANS, ["(b)(6)"]),
        item("W02", BOREAL, 1, 1, ["21 CFR 820.100(a)(4)"], BOREAL_1),
        item("W03", BOREAL, 3, 3, ["21 CFR 820.100(a)(1)"], BOREAL_3, markers=["(b)(4)"]),
    ]


def write(tmp_path, recs):
    path = tmp_path / "items.jsonl"
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in recs), encoding="utf-8")
    return path


def load(tmp_path, recs):
    return load_items(write(tmp_path, recs), LETTERS)


def code_of(tmp_path, recs):
    with pytest.raises(ReviewDatasetError) as err:
        load(tmp_path, recs)
    return err.value.code


def snapshot(texts=None, **over):
    texts = texts or {}
    def letter(entry, items, office="Center for Devices and Radiological Health"):
        return ExtractedLetter(source=SOURCE, extraction_version=EXTRACTION_VERSION, source_url=URL_PREFIX + entry.slug,
                               cms=entry.cms, issue_date=entry.issue_date, issuing_office=office,
                               content_current_as_of=date(2025, 5, 1), items=tuple(items))
    acme = letter(ACME, [LetterItem(2, 2, ("21 CFR 820.100(a)",), texts.get("W01", ACME_TEXT), ("(b)(6)",))])
    boreal = letter(BOREAL, [LetterItem(1, 1, ("21 CFR 820.100(a)(4)",), texts.get("W02", BOREAL_1), ()),
                             LetterItem(3, 3, ("21 CFR 820.100(a)(1)",), texts.get("W03", BOREAL_3), ("(b)(4)",))])
    letters = over.get("letters", (acme, boreal))
    return SnapshotImport(snapshot_id=over.get("snapshot_id", SNAP), provenance={}, letters=letters, rejected=())


@pytest.mark.req("DATA-4", "DATA-6")
def test_valid_items_load(tmp_path):
    assert tuple(REVIEW_CHECKS) == tuple(CHECKS)
    assert set(REDACTION_CODES) == {"person_name", "contact_detail", "firm_identifier", "third_party_name",
                                    "iso_text", "other_personal"}
    assert REDACTED == "[REDACTED]"
    items = load(tmp_path, records())
    assert [i.item_id for i in items] == ["W01", "W02", "W03"]
    first = items[0]
    assert first.slug == ACME.slug and first.position == 2 and first.number == 2
    assert first.text.count(REDACTED) == 2 and "Jane Roe" not in first.text and "[FIRM]" in first.text
    assert first.review["decision"] == "clear" and first.review["by"] == "PO"
    assert not hasattr(first, "cms") and not hasattr(first, "source_url")
    with pytest.raises(TypeError):
        first.review["decision"] = "dropped"


def resealed(change, index=0):
    recs = records()
    change(recs[index])
    seal(recs[index])
    return recs


REVIEW_CASES = [
    ("decision dropped", lambda r: r["review"].update(decision="dropped")),
    ("decision missing", lambda r: r["review"].pop("decision")),
    ("reviewer is a name", lambda r: r["review"].update(by="Sam")),
    ("check missing", lambda r: r["review"].update(checks=CHECKS[:2])),
    ("checks out of order", lambda r: r["review"].update(checks=list(reversed(CHECKS)))),
    ("free-text note", lambda r: r["review"].update(note="looked fine")),
    ("review date", lambda r: r["review"].update(date="2026-13-01")),
    ("review not a dict", lambda r: r.update(review="clear")),
]


@pytest.mark.req("DATA-4")
@pytest.mark.parametrize("name, change", REVIEW_CASES, ids=[c[0] for c in REVIEW_CASES])
def test_review_record_rules(tmp_path, name, change):
    recs = records()
    change(recs[0])
    if isinstance(recs[0]["review"], dict) and "redactions" in recs[0]["review"]:
        seal(recs[0])
    assert code_of(tmp_path, recs) == "bad_review"


@pytest.mark.req("DATA-4")
def test_sha256_binds_the_reviewed_fields(tmp_path):
    for change in (
        lambda r: r.update(text=r["text"].replace("complaint", "complaints")),
        lambda r: r.update(issuing_office="Office of Medical Device and Radiological Health Operations"),
        lambda r: r.update(references=["21 CFR 820.100"]),
        lambda r: r["review"]["redactions"][0].update(end=r["review"]["redactions"][0]["end"] - 1),
        lambda r: r["review"]["redactions"][0].update(code="other_personal"),
    ):
        recs = records()
        change(recs[0])
        assert code_of(tmp_path, recs) == "review_mismatch"
    recs = records()
    recs[0]["review"]["sha256"] = "0" * 64
    assert code_of(tmp_path, recs) == "review_mismatch"


REDACTION_CASES = [
    ("unknown code", lambda r: r["review"]["redactions"][0].update(code="name")),
    ("count differs from text", lambda r: r.update(text=r["text"].replace(REDACTED, "someone", 1))),
    ("unsorted", lambda r: r["review"].update(redactions=list(reversed(r["review"]["redactions"])))),
    ("overlap", lambda r: r["review"]["redactions"][1].update(start=r["review"]["redactions"][0]["end"] - 2)),
    ("overlap by one character", lambda r: r["review"]["redactions"][1].update(
        start=r["review"]["redactions"][0]["end"] - 1)),
    ("empty span", lambda r: r["review"]["redactions"][0].update(end=r["review"]["redactions"][0]["start"])),
    ("negative start", lambda r: r["review"]["redactions"][0].update(start=-1)),
    ("offset as text", lambda r: r["review"]["redactions"][0].update(start="3")),
    ("removed text kept", lambda r: r["review"]["redactions"][0].update(text="Dr. Jane Roe")),
]


@pytest.mark.req("DATA-4")
@pytest.mark.parametrize("name, change", REDACTION_CASES, ids=[c[0] for c in REDACTION_CASES])
def test_redaction_rules(tmp_path, name, change):
    assert code_of(tmp_path, resealed(change)) == "bad_redaction"


@pytest.mark.req("DATA-6")
@pytest.mark.parametrize("name", ["Acme", "ACME WIDGETS", "acme widgets gmbh"])
def test_own_firm_name_in_text_refused(tmp_path, name):
    recs = resealed(lambda r: r.update(text=r["text"] + f" {name} replied."))
    assert code_of(tmp_path, recs) == "firm_trace"


@pytest.mark.req("DATA-6")
def test_other_letters_firm_name_in_text_refused(tmp_path):
    recs = resealed(lambda r: r.update(text=r["text"] + " Boreal supplied the part."))
    assert code_of(tmp_path, recs) == "firm_trace"


@pytest.mark.req("DATA-6")
def test_no_case_number_or_url_kept(tmp_path):
    for key, value in (("cms", "700001"), ("source_url", URL_PREFIX + ACME.slug)):
        assert code_of(tmp_path, resealed(lambda r: r.update({key: value}))) == "bad_shape"


FIELD_CASES = [
    ("missing key", lambda r: r.pop("issuing_office"), "bad_shape"),
    ("references not a list", lambda r: r.update(references="21 CFR 820.100(a)"), "bad_shape"),
    ("references empty", lambda r: r.update(references=[]), "bad_value"),
    ("item id over two digits", lambda r: r.update(item_id="W100"), "bad_value"),
    ("item id one digit", lambda r: r.update(item_id="W2"), "bad_value"),
    ("extraction version", lambda r: r.update(extraction_version="2"), "bad_value"),
    ("snapshot id", lambda r: r.update(snapshot_id="wl-2025"), "bad_value"),
    ("unknown marker", lambda r: r.update(redaction_markers=["(b)(5)"]), "bad_value"),
    ("issue date", lambda r: r.update(issue_date="2025-02-30"), "bad_value"),
    ("issue date without dashes", lambda r: r.update(issue_date="20250103"), "bad_value"),
    ("empty text", lambda r: r.update(text=" "), "bad_value"),
    ("position as bool", lambda r: r.update(position=True), "bad_shape"),
    ("unknown slug", lambda r: r.update(slug="other-firm-700009-01012025"), "unknown_letter"),
    ("position not kept", lambda r: r.update(position=2), "unknown_letter"),
]


@pytest.mark.req("DATA-4", "DATA-7")
@pytest.mark.parametrize("name, change, code", FIELD_CASES, ids=[c[0] for c in FIELD_CASES])
def test_field_rules(tmp_path, name, change, code):
    assert code_of(tmp_path, resealed(change, 1)) == code


@pytest.mark.req("DATA-4")
def test_sequence_rules(tmp_path):
    recs = records()
    recs[0]["item_id"] = "W00"
    assert code_of(tmp_path, [seal(r) for r in recs]) == "bad_sequence"
    recs = records()
    recs[1], recs[2] = recs[2], recs[1]
    recs[1]["item_id"], recs[2]["item_id"] = "W02", "W03"
    assert code_of(tmp_path, [seal(r) for r in recs]) == "bad_sequence"
    recs = records()
    recs.append(copy.deepcopy(recs[2]))
    recs[3]["item_id"] = "W04"
    assert code_of(tmp_path, [seal(r) for r in recs]) == "bad_sequence"
    recs = records()
    recs[2]["snapshot_id"] = "wl-20250302t101500z"
    assert code_of(tmp_path, [seal(r) for r in recs]) == "bad_value"


@pytest.mark.req("DATA-4")
def test_file_shape_rules(tmp_path):
    for text in ("", "\n", "not json\n", json.dumps(records()[0]) + "\n\n", "[]\n",
                 "".join(json.dumps(r) + "\n" for r in records()).rstrip("\n")):
        path = tmp_path / "items.jsonl"
        path.write_text(text, encoding="utf-8")
        with pytest.raises(ReviewDatasetError) as err:
            load_items(path, LETTERS)
        assert err.value.code == "bad_shape", repr(text)


@pytest.mark.req("DATA-7")
def test_verify_items_accepts_the_matching_snapshot(tmp_path):
    assert verify_items(load(tmp_path, records()), snapshot()) is None


@pytest.mark.req("DATA-7")
@pytest.mark.parametrize("name, snap", [
    ("other snapshot id", lambda: snapshot(snapshot_id="wl-20250302t101500z")),
    ("letter missing", lambda: snapshot(letters=snapshot().letters[1:])),
    ("item missing", lambda: snapshot(letters=(snapshot().letters[0],
                                               replace(snapshot().letters[1], items=snapshot().letters[1].items[:1])))),
    ("office differs", lambda: snapshot(letters=(replace(snapshot().letters[0], issuing_office="Other office"),
                                                 snapshot().letters[1]))),
    ("current-as-of differs", lambda: snapshot(letters=(replace(snapshot().letters[0], content_current_as_of=date(2025, 5, 2)),
                                                        snapshot().letters[1]))),
    ("references differ", lambda: snapshot(letters=(snapshot().letters[0], replace(snapshot().letters[1], items=(
        replace(snapshot().letters[1].items[0], references=("21 CFR 820.100(a)",)), snapshot().letters[1].items[1]))))),
    ("markers differ", lambda: snapshot(letters=(snapshot().letters[0], replace(snapshot().letters[1], items=(
        snapshot().letters[1].items[0], replace(snapshot().letters[1].items[1], redaction_markers=())))))),
    ("number differs", lambda: snapshot(letters=(snapshot().letters[0], replace(snapshot().letters[1], items=(
        replace(snapshot().letters[1].items[0], number=4), snapshot().letters[1].items[1]))))),
    ("text differs", lambda: snapshot({"W02": BOREAL_1.replace("no data", "no records")})),
    ("redaction offsets wrong", lambda: snapshot({"W01": "X" + ACME_TEXT})),
])
def test_verify_items_refuses_a_mismatch(tmp_path, name, snap):
    with pytest.raises(ReviewDatasetError) as err:
        verify_items(load(tmp_path, records()), snap())
    assert err.value.code == "snapshot_mismatch"


@pytest.mark.req("DATA-4", "DATA-7")
def test_verify_items_refuses_bad_redaction_spans(tmp_path):
    # A span over the [FIRM] placeholder, over a redaction marker, past the end, or an extracted
    # text that already holds the redaction mark.
    firm = ACME_TEXT.index("[FIRM]")
    marker = ACME_TEXT.index("(b)(6)")
    for start, end in ((firm, firm + 6), (marker + 1, marker + 9)):
        recs = records()
        reds = sorted(recs[0]["review"]["redactions"] + [{"code": "other_personal", "start": start, "end": end}],
                      key=lambda r: r["start"])
        recs[0]["review"]["redactions"] = reds
        recs[0]["text"] = apply(ACME_TEXT, reds)
        seal(recs[0])
        with pytest.raises(ReviewDatasetError) as err:
            verify_items(load(tmp_path, recs), snapshot())
        assert err.value.code == "bad_redaction"
    recs = records()
    recs[1]["review"]["redactions"] = [{"code": "other_personal", "start": len(BOREAL_1) - 5, "end": len(BOREAL_1) + 1}]
    recs[1]["text"] = BOREAL_1[: len(BOREAL_1) - 5] + REDACTED
    seal(recs[1])
    with pytest.raises(ReviewDatasetError) as err:
        verify_items(load(tmp_path, recs), snapshot())
    assert err.value.code == "bad_redaction"
    marked = BOREAL_1.replace("no data", REDACTED)
    with pytest.raises(ReviewDatasetError) as err:
        verify_items(load(tmp_path, records()), snapshot({"W02": marked}))
    assert err.value.code in ("bad_redaction", "snapshot_mismatch")


@pytest.mark.req("DATA-4", "DATA-7")
def test_adjacent_spans_and_a_span_to_the_end_are_valid(tmp_path):
    # Two spans that touch (one ends where the next starts) do not overlap; a span may end at the
    # last character of the extracted text.
    recs = records()
    reds = [{"code": "other_personal", "start": 0, "end": 1}, {"code": "other_personal", "start": 1, "end": 4},
            {"code": "other_personal", "start": len(BOREAL_1) - 5, "end": len(BOREAL_1)}]
    recs[1]["review"]["redactions"] = reds
    recs[1]["text"] = apply(BOREAL_1, reds)
    seal(recs[1])
    loaded = load(tmp_path, recs)
    assert [(r["start"], r["end"]) for r in loaded[1].review["redactions"]] == [(0, 1), (1, 4), (len(BOREAL_1) - 5, len(BOREAL_1))]
    verify_items(loaded, snapshot())


@pytest.mark.req("DATA-4")
def test_line_rules_at_their_edge(tmp_path):
    # One record is a valid file; the largest item id passes the record check (only the sequence
    # then refuses it); a snapshot id with one time digit more or fewer is refused; a line ends with "\n" only (no "\r\n"); U+2028 or U+2029 inside a text is not a line end.
    assert [i.item_id for i in load(tmp_path, records()[:1])] == ["W01"]
    recs = records()[:1]
    recs[0]["item_id"] = "W99"
    assert code_of(tmp_path, [seal(r) for r in recs]) == "bad_sequence"
    recs = records()
    for snap in (SNAP[:-1] + "0z", SNAP[:-2] + "z"):  # one time digit more, one fewer
        for r in recs:  # every item, so only the pattern can refuse it
            r["snapshot_id"] = snap
        assert code_of(tmp_path, [seal(r) for r in recs]) == "bad_value", snap
    path = tmp_path / "items.jsonl"
    path.write_text("".join(json.dumps(r) + "\r\n" for r in records()), encoding="utf-8")
    with pytest.raises(ReviewDatasetError) as err:
        load_items(path, LETTERS)
    assert err.value.code == "bad_shape"
    for sep in ("\u2028", "\u2029"):
        recs = resealed(lambda r: r.update(text=r["text"] + f" Line{sep}break."), 1)
        assert load(tmp_path, recs)[1].text.endswith(f" Line{sep}break."), repr(sep)


# Amendment #4 (2026-11-28, mutation sweep of the fourth /review): wrong JSON types give their code
# (never a crash), the marker, reference and text rules hold on their own, and verify_items compares
# every field the spec names.
TYPE_CASES = [
    ("item id null", lambda r: r.update(item_id=None), {"bad_shape"}),
    ("slug a number", lambda r: r.update(slug=7), {"bad_shape"}),
    ("slug null", lambda r: r.update(slug=None), {"bad_shape"}),
    ("number as text", lambda r: r.update(number="1"), {"bad_shape"}),
    ("number as bool", lambda r: r.update(number=True), {"bad_shape"}),
    ("references null", lambda r: r.update(references=None), {"bad_shape"}),
    ("reference empty", lambda r: r.update(references=[""]), {"bad_value"}),
    ("reference a number", lambda r: r.update(references=[7]), {"bad_shape"}),
    ("reference an object", lambda r: r.update(references=[{}]), {"bad_shape"}),
    ("second reference a number", lambda r: r.update(references=["21 CFR 820.100(a)", 7]), {"bad_shape"}),
    ("issue date a number", lambda r: r.update(issue_date=20250402), {"bad_shape"}),
    ("issuing office blank", lambda r: r.update(issuing_office=" "), {"bad_value"}),
    ("issuing office a number", lambda r: r.update(issuing_office=7), {"bad_shape"}),
    ("current-as-of not a real date", lambda r: r.update(content_current_as_of="2025-02-30"), {"bad_value"}),
    ("current-as-of without dashes", lambda r: r.update(content_current_as_of="20250501"), {"bad_value"}),
    ("current-as-of a number", lambda r: r.update(content_current_as_of=7), {"bad_shape"}),
    ("text a number", lambda r: r.update(text=7), {"bad_shape"}),
    ("markers not a list", lambda r: r.update(redaction_markers="(b)(4)"), {"bad_shape"}),
    ("markers unsorted", lambda r: r.update(redaction_markers=["(b)(6)", "(b)(4)"]), {"bad_value"}),
    ("markers repeated", lambda r: r.update(redaction_markers=["(b)(4)", "(b)(4)"]), {"bad_value"}),
    ("marker a number", lambda r: r.update(redaction_markers=[7]), {"bad_shape"}),
    ("marker an object", lambda r: r.update(redaction_markers=[{}]), {"bad_shape"}),
    ("second marker a number", lambda r: r.update(redaction_markers=["(b)(4)", 7]), {"bad_shape"}),
]


@pytest.mark.req("DATA-4")
@pytest.mark.parametrize("name, change, codes", TYPE_CASES, ids=[c[0] for c in TYPE_CASES])
def test_field_types_and_values(tmp_path, name, change, codes):
    assert code_of(tmp_path, resealed(change, 1)) in codes


@pytest.mark.req("DATA-4")
def test_review_record_types(tmp_path):
    # Anything wrong inside review is bad_review, never a crash; the sha256 is checked as given.
    for review in ([], 7, None, "clear"):
        recs = records()
        recs[0]["review"] = review
        assert code_of(tmp_path, recs) == "bad_review", review
    for value in (7, None, ["0" * 64]):
        recs = records()
        recs[0]["review"]["sha256"] = value
        assert code_of(tmp_path, recs) == "bad_review", value
    recs = resealed(lambda r: r["review"].update(date=20261125))
    assert code_of(tmp_path, recs) == "bad_review"


REDACTION_TYPE_CASES = [
    ("redactions not a list", lambda r: r["review"].update(redactions="none")),
    ("redactions null", lambda r: r["review"].update(redactions=None)),
    ("entry a number", lambda r: r["review"]["redactions"].__setitem__(0, 7)),
    ("entry a list", lambda r: r["review"]["redactions"].__setitem__(0, [])),
    ("end as text", lambda r: r["review"]["redactions"][0].update(end=str(r["review"]["redactions"][0]["end"]))),
    ("end as bool", lambda r: r["review"]["redactions"][0].update(end=True)),
    ("end as float", lambda r: r["review"]["redactions"][0].update(end=float(r["review"]["redactions"][0]["end"]))),
    ("start as bool", lambda r: r["review"]["redactions"][0].update(start=False)),
    ("code a number", lambda r: r["review"]["redactions"][0].update(code=7)),
    ("second span end as bool", lambda r: r["review"]["redactions"][1].update(end=True)),
    ("second span a number", lambda r: r["review"]["redactions"].__setitem__(1, 7)),
]


@pytest.mark.req("DATA-4")
@pytest.mark.parametrize("name, change", REDACTION_TYPE_CASES, ids=[c[0] for c in REDACTION_TYPE_CASES])
def test_redaction_types(tmp_path, name, change):
    assert code_of(tmp_path, resealed(change)) == "bad_redaction"


@pytest.mark.req("DATA-4")
def test_lines_hold_objects_and_end_with_a_newline(tmp_path):
    good = "".join(json.dumps(r) + "\n" for r in records())
    for text in (good + "7\n", good + "null\n", good + '"W04"\n', good.rstrip("\n") + " "):
        path = tmp_path / "items.jsonl"
        path.write_text(text, encoding="utf-8")
        with pytest.raises(ReviewDatasetError) as err:
            load_items(path, LETTERS)
        assert err.value.code == "bad_shape", repr(text[-12:])
    path = tmp_path / "items.jsonl"
    path.write_bytes(good.encode("utf-8") + b"\xff\n")  # not UTF-8
    with pytest.raises(ReviewDatasetError) as err:
        load_items(path, LETTERS)
    assert err.value.code == "bad_shape"


# A letter whose firm name holds none of its aliases: the rule names every firm name, not only aliases.
ZETA = LetterEntry(slug="zeta-holdings-ltd-700003-05052025", cms="700003", issue_date=date(2025, 5, 5),
                   firm_name="Northwind Medical Corp", firm_aliases=("NMC",), item_numbers=(1,), kept_positions=(1,))
LETTERS_Z = LetterList(version="1", sha256="b" * 64, entries=(ACME, BOREAL, ZETA))


@pytest.mark.req("DATA-6")
def test_firm_name_refused_even_without_an_alias_in_it(tmp_path):
    assert len(load_items(write(tmp_path, records()), LETTERS_Z)) == 3
    for name in ("Northwind Medical Corp", "northwind medical corp", "NMC"):
        recs = resealed(lambda r: r.update(text=r["text"] + f" {name} supplied it."))
        with pytest.raises(ReviewDatasetError) as err:
            load_items(write(tmp_path, recs), LETTERS_Z)
        assert err.value.code == "firm_trace", name


@pytest.mark.req("DATA-7")
@pytest.mark.parametrize("name, snap", [
    ("issue date differs", lambda: snapshot(letters=(replace(snapshot().letters[0], issue_date=date(2025, 1, 4)),
                                                     snapshot().letters[1]))),
    ("extraction version differs", lambda: snapshot(letters=(replace(snapshot().letters[0], extraction_version="2"),
                                                             snapshot().letters[1]))),
])
def test_verify_items_compares_every_named_field(tmp_path, name, snap):
    with pytest.raises(ReviewDatasetError) as err:
        verify_items(load(tmp_path, records()), snap())
    assert err.value.code == "snapshot_mismatch"


@pytest.mark.req("DATA-4", "DATA-7")
def test_verify_items_refuses_a_redaction_mark_in_the_extracted_text(tmp_path):
    # The only rule broken: the extracted text already holds "[REDACTED]", and the recorded span
    # covers exactly that mark, so the redacted text equals the item's text.
    extracted = BOREAL_1 + " Ref " + REDACTED + "."
    start = extracted.index(REDACTED)
    recs = records()
    recs[1]["review"]["redactions"] = [{"code": "other_personal", "start": start, "end": start + len(REDACTED)}]
    recs[1]["text"] = apply(extracted, recs[1]["review"]["redactions"])
    assert recs[1]["text"] == extracted
    seal(recs[1])
    with pytest.raises(ReviewDatasetError) as err:
        verify_items(load(tmp_path, recs), snapshot({"W02": extracted}))
    assert err.value.code == "bad_redaction"


@pytest.mark.req("DATA-7")
def test_cli_reports_an_error_code_and_exits_1(tmp_path):
    # The CLI of Change step 3, its error path: the shipped files load, the snapshot is missing,
    # so it prints one "error: <code>" line and exits 1 (criterion 9 runs the OK path on the snapshot).
    repo = Path(__file__).resolve().parents[2]
    done = subprocess.run([sys.executable, "-m", "evals.review_dataset", "verify", "--snapshot", str(tmp_path / "none")],
                          cwd=repo, capture_output=True, text=True, timeout=120)
    assert done.returncode == 1, done.stderr
    assert re.fullmatch(r"error: [a-z_]+\n", done.stdout), done.stdout


# Amendment #5: a span that overlaps a redaction marker or the [FIRM] placeholder by even one
# character is refused, at either edge; a span that only touches one is not. A marker is what the
# extraction contract's pattern (warning-letter spec, Change step 9) matches: (b)(4), (b)(6) and
# (b)(7)(C), in either case of "b" and "c"; "803.50(b)(4)" (a regulation paragraph) is not one.
def contract_markers(text):
    found = re.finditer(r"(?<![0-9A-Za-z)])\([bB]\)\((4|6|7\)\([cC])\)", text)
    return tuple(sorted({"(b)(" + match.group(1).upper() + ")" for match in found}))


def verify_one_span(tmp_path, extracted, start, end):
    # W02 (Boreal, position 1) with one recorded span over `extracted`; markers as the contract
    # derives them, the same in the item and in the snapshot, so only the span rules are at stake.
    markers = contract_markers(extracted)
    recs = records()
    recs[1]["review"]["redactions"] = [{"code": "other_personal", "start": start, "end": end}]
    recs[1]["text"] = apply(extracted, recs[1]["review"]["redactions"])
    recs[1]["redaction_markers"] = list(markers)
    seal(recs[1])
    base = snapshot()
    boreal = replace(base.letters[1], items=(replace(base.letters[1].items[0], text=extracted, redaction_markers=markers),
                                             base.letters[1].items[1]))
    snap = snapshot(letters=(base.letters[0], boreal))
    try:
        verify_items(load(tmp_path, recs), snap)
    except ReviewDatasetError as err:
        return err.code
    return None


SPAN_PREFIX = "1. Failure to verify the corrective action, as required by 21 CFR 820.100(a)(4). For example, see "


@pytest.mark.req("DATA-4", "DATA-7")
@pytest.mark.parametrize("form", ["(b)(4)", "(b)(6)", "(b)(7)(C)", "(B)(4)", "(b)(7)(c)", "[FIRM]"])
def test_a_span_overlapping_a_marker_or_the_placeholder_by_one_character_is_refused(tmp_path, form):
    extracted = SPAN_PREFIX + form + " here."
    if form != "[FIRM]":
        assert contract_markers(extracted), form
    at, size = extracted.index(form), len(form)
    refused = {"whole": (at, at + size), "first character": (at - 2, at + 1), "last character": (at + size - 1, at + size + 2),
               "inside": (at + 1, at + size - 1)}
    for name, (start, end) in refused.items():
        assert verify_one_span(tmp_path, extracted, start, end) == "bad_redaction", (form, name)
    touching = {"ends where it starts": (at - 3, at), "starts where it ends": (at + size, at + size + 3)}
    for name, (start, end) in touching.items():
        assert verify_one_span(tmp_path, extracted, start, end) is None, (form, name)


@pytest.mark.req("DATA-4", "DATA-7")
@pytest.mark.parametrize("before", ["21 CFR 803.50", "A", "a", "(a)"])
def test_a_marker_after_a_digit_letter_or_bracket_is_not_a_marker(tmp_path, before):
    # "803.50(b)(4)" cites a paragraph: after a digit, a letter or ")" the contract's pattern does
    # not match, so a span over that "(b)(4)" breaks no marker rule.
    extracted = SPAN_PREFIX + before + "(b)(4) here."
    assert contract_markers(extracted) == ()
    at = extracted.index("(b)(4)")
    assert verify_one_span(tmp_path, extracted, at, at + len("(b)(4)")) is None


@pytest.mark.req("DATA-4")
def test_every_reference_must_be_non_empty(tmp_path):
    # Amendment #5: an empty reference after a valid one is refused, not only an empty first one.
    recs = records()
    recs[1]["references"] = ["21 CFR 820.100(a)(4)", ""]
    seal(recs[1])
    assert code_of(tmp_path, recs) == "bad_value"


def boreal_changed(**fields):
    base = snapshot()
    return snapshot(letters=(base.letters[0], replace(base.letters[1], **fields)))


def boreal_item_changed(**fields):
    base = snapshot()
    items = (replace(base.letters[1].items[0], **fields), base.letters[1].items[1])
    return snapshot(letters=(base.letters[0], replace(base.letters[1], items=items)))


@pytest.mark.req("DATA-7")
@pytest.mark.parametrize("name, snap", [
    # Amendment #5: the letter is found by its full source URL, the item by its position (not by its
    # number), and every named field is compared exactly.
    ("letter URL with another prefix", lambda: boreal_changed(source_url="https://example.org/" + BOREAL.slug)),
    ("item at another position with the same number", lambda: boreal_item_changed(position=2)),
    ("issuing office with a trailing space", lambda: boreal_changed(issuing_office="Center for Devices and Radiological Health ")),
])
def test_verify_items_finds_the_letter_by_url_and_the_item_by_position(tmp_path, name, snap):
    with pytest.raises(ReviewDatasetError) as err:
        verify_items(load(tmp_path, records()), snap())
    assert err.value.code == "snapshot_mismatch"


@pytest.mark.req("DATA-4", "DATA-7")
def test_a_loaded_item_keeps_every_field_when_number_and_position_differ(tmp_path):
    # Amendment #5 (fifth /review, field sweep): W03 at position 3 with item number 2. The loaded
    # item holds every field as written, its review included, and verify_items finds it by position
    # and compares its number.
    recs = records()
    recs[2]["number"] = 2
    seal(recs[2])
    loaded = load(tmp_path, recs)[2]
    for key, value in recs[2].items():
        if key != "review":
            got = getattr(loaded, key)
            assert (list(got) if isinstance(got, tuple) else got) == value, key
    assert dict(loaded.review) == recs[2]["review"]
    base = snapshot()
    items = (base.letters[1].items[0], replace(base.letters[1].items[1], number=2))
    verify_items(load(tmp_path, recs), snapshot(letters=(base.letters[0], replace(base.letters[1], items=items))))
    with pytest.raises(ReviewDatasetError) as err:
        verify_items(load(tmp_path, recs), snapshot())
    assert err.value.code == "snapshot_mismatch"



# Amendment #6 (sixth /review, whole-list comparison sweep and its critique): every rule on a list
# is tested with three entries and a change to the last one, so code that checks or compares only
# a leading part of the list (one entry, two, ...) fails.
THREE_REFS = ("21 CFR 820.100(a)(4)", "21 CFR 820.198(a)", "21 CFR 820.198(c)")
THREE_MARKERS = ("(b)(4)", "(b)(6)", "(b)(7)(C)")


def boreal_items_changed(first=None, second=None):
    base = snapshot()
    one, two = base.letters[1].items
    items = (replace(one, **(first or {})), replace(two, **(second or {})))
    return snapshot(letters=(base.letters[0], replace(base.letters[1], items=items)))


def three_entry_records():
    recs = records()
    recs[1]["references"] = list(THREE_REFS)
    recs[2]["redaction_markers"] = list(THREE_MARKERS)
    seal(recs[1]); seal(recs[2])
    return recs


@pytest.mark.req("DATA-7")
def test_verify_items_compares_whole_lists_in_order(tmp_path):
    recs = three_entry_records()
    good = ({"references": THREE_REFS}, {"redaction_markers": THREE_MARKERS})
    verify_items(load(tmp_path, recs), boreal_items_changed(*good))
    swap = lambda t: t[:-2] + (t[-1], t[-2])
    wrong = {
        "last two references swapped": ({"references": swap(THREE_REFS)}, good[1]),
        "last reference differs": ({"references": THREE_REFS[:-1] + ("21 CFR 820.198(d)",)}, good[1]),
        "last two markers swapped": (good[0], {"redaction_markers": swap(THREE_MARKERS)}),
        "last marker differs": (good[0], {"redaction_markers": THREE_MARKERS[:-1] + ("(b)(6)",)}),
    }
    for name, (first, second) in wrong.items():
        with pytest.raises(ReviewDatasetError) as err:
            verify_items(load(tmp_path, recs), boreal_items_changed(first, second))
        assert err.value.code == "snapshot_mismatch", name


@pytest.mark.req("DATA-4")
def test_item_ids_are_checked_to_the_last(tmp_path):
    # W01, W02, then W04 (the last id wrong); and W01, W03, W02 (the last two swapped).
    for ids in (("W01", "W02", "W04"), ("W01", "W03", "W02")):
        recs = records()
        for rec, item_id in zip(recs, ids):
            rec["item_id"] = item_id
            seal(rec)
        assert code_of(tmp_path, recs) == "bad_sequence", ids


@pytest.mark.req("DATA-4")
def test_review_checks_in_order_to_the_last(tmp_path):
    # The first two checks right, only the third wrong: repeated, or the first one again.
    for third in (CHECKS[1], CHECKS[0]):
        recs = records()
        recs[0]["review"]["checks"] = [CHECKS[0], CHECKS[1], third]
        seal(recs[0])
        assert code_of(tmp_path, recs) == "bad_review", third


@pytest.mark.req("DATA-4")
def test_every_reference_and_marker_is_checked_to_the_last(tmp_path):
    # Two valid entries, then an empty reference or a marker that is not allowed.
    for key, value in (("references", list(THREE_REFS[:2]) + [""]),
                       ("redaction_markers", ["(b)(4)", "(b)(6)", "(b)(9)"])):
        recs = records()
        recs[2][key] = value
        seal(recs[2])
        assert code_of(tmp_path, recs) == "bad_value", key


@pytest.mark.req("DATA-4")
def test_a_third_span_out_of_order_is_refused(tmp_path):
    # W01 has two spans; a third that starts inside the second is refused, though the first two
    # are valid and the text holds three redaction marks.
    # The text keeps its two redaction marks and the review seals all three spans: the order rule,
    # applied to the third span, refuses it first. (Code that skipped the third span would pass the
    # order and count rules and then fail on the review sha256, a different code.)
    recs = records()
    reds = recs[0]["review"]["redactions"]
    reds.append({"code": "other_personal", "start": reds[1]["end"] - 1, "end": reds[1]["end"] + 2})
    assert recs[0]["text"].count(REDACTED) == 2
    seal(recs[0])
    assert code_of(tmp_path, recs) == "bad_redaction"
    # The same three spans in order (the third after the second) are valid.
    reds[2].update(start=reds[1]["end"] + 1, end=reds[1]["end"] + 2)
    recs[0]["text"] = apply(ACME_TEXT, reds)
    seal(recs[0])
    assert load(tmp_path, recs)[0].review["redactions"][2]["start"] == reds[1]["end"] + 1


# Amendment #6, critique pass 2 and the prefix sweep (each collection the code walks cut to its first
# two entries): the third span, placeholder and marker of a text, the type of the third reference
# and marker, the third letter of the letter list and of the snapshot, the third item of a snapshot
# letter and a firm's third alias are each checked.
def verify_spans(tmp_path, extracted, spans):
    # verify_one_span with several recorded spans over W02's extracted text.
    markers = contract_markers(extracted)
    recs = records()
    recs[1]["review"]["redactions"] = [{"code": "other_personal", "start": start, "end": end} for start, end in spans]
    recs[1]["text"] = apply(extracted, recs[1]["review"]["redactions"])
    recs[1]["redaction_markers"] = list(markers)
    seal(recs[1])
    base = snapshot()
    boreal = replace(base.letters[1], items=(replace(base.letters[1].items[0], text=extracted, redaction_markers=markers),
                                             base.letters[1].items[1]))
    try:
        verify_items(load(tmp_path, recs), snapshot(letters=(base.letters[0], boreal)))
    except ReviewDatasetError as err:
        return err.code
    return None


@pytest.mark.req("DATA-4", "DATA-7")
def test_verify_items_checks_the_third_span_placeholder_and_marker(tmp_path):
    # Three placeholders and three markers; two valid spans, then a third one over the third
    # placeholder, over the third marker, or past the end of the text.
    extracted = SPAN_PREFIX + "[FIRM] one (b)(4) two [FIRM] three (b)(6) four [FIRM] five (b)(7)(C) six here."
    assert contract_markers(extracted) == THREE_MARKERS
    def at(word, nth=1):
        index = -1
        for _ in range(nth):
            index = extracted.index(word, index + 1)
        return index, index + len(word)
    two = [at("one"), at("two")]
    assert verify_spans(tmp_path, extracted, two + [at("six")]) is None
    third = {"over the third placeholder": at("[FIRM]", 3), "over the third marker": at("(b)(7)(C)"),
             "past the end": (len(extracted) - 3, len(extracted) + 1)}
    for name, span in third.items():
        assert verify_spans(tmp_path, extracted, two + [span]) == "bad_redaction", name


@pytest.mark.req("DATA-4")
def test_the_type_of_the_third_reference_and_marker_is_checked(tmp_path):
    for key, value in (("references", list(THREE_REFS[:2]) + [7]), ("redaction_markers", ["(b)(4)", "(b)(6)", 7])):
        recs = records()
        recs[2][key] = value
        seal(recs[2])
        assert code_of(tmp_path, recs) == "bad_shape", key


# A third letter, listed after ACME and BOREAL, with three items (the third one kept) and three aliases.
NORD = LetterEntry(slug="nord-medical-ab-700004-06062025", cms="700004", issue_date=date(2025, 6, 6),
                   firm_name="Nord Medical AB", firm_aliases=("Nord Medical", "Nordmed", "Fjord Devices"),
                   item_numbers=(1, 2, 3), kept_positions=(3,))
LETTERS_N = LetterList(version="1", sha256="c" * 64, entries=(ACME, BOREAL, NORD))
NORD_3 = "3. Failure to document the corrective action, as required by 21 CFR 820.100(b). For example, no record."


def with_nord():
    return records() + [item("W04", NORD, 3, 3, ["21 CFR 820.100(b)"], NORD_3)]


def snapshot_with_nord():
    base = snapshot()
    nord = replace(base.letters[1], source_url=URL_PREFIX + NORD.slug, cms=NORD.cms, issue_date=NORD.issue_date, items=(
        LetterItem(1, 1, ("21 CFR 820.198(a)",), "1. Failure to keep complaint files.", ()),
        LetterItem(2, 2, ("21 CFR 820.198(c)",), "2. Failure to review complaints.", ()),
        LetterItem(3, 3, ("21 CFR 820.100(b)",), NORD_3, ())))
    return snapshot(letters=base.letters + (nord,))


@pytest.mark.req("DATA-4", "DATA-6", "DATA-7")
def test_the_third_letter_item_and_alias_are_checked(tmp_path):
    items = load_items(write(tmp_path, with_nord()), LETTERS_N)
    assert [i.slug for i in items[2:]] == [BOREAL.slug, NORD.slug]
    verify_items(items, snapshot_with_nord())
    recs = with_nord()
    recs[0]["text"] += " Fjord Devices replied."
    seal(recs[0])
    with pytest.raises(ReviewDatasetError) as err:
        load_items(write(tmp_path, recs), LETTERS_N)
    assert err.value.code == "firm_trace"


# Amendment #7 (pre-review sweep of a4349af): rules tested on one side only. A fixed value is refused
# whether the wrong value sorts before or after it; the redaction rules hold for a key missing or
# renamed, an end before the start and more marks than spans; each record is checked in full before
# the file-level rules, so an item id in lower case is a bad value; the snapshot id pattern fixes its
# date digits and its case; and verify_items refuses a difference on either side and finds a letter
# wherever the snapshot lists it.
@pytest.mark.req("DATA-4")
def test_a_fixed_value_is_refused_on_either_side(tmp_path):
    # Below "1", before "clear", after "PO" (the existing cases are "2", "dropped" and "Sam").
    assert code_of(tmp_path, resealed(lambda r: r.update(extraction_version="0"), 1)) == "bad_value"
    assert code_of(tmp_path, resealed(lambda r: r["review"].update(decision="approved"))) == "bad_review"
    assert code_of(tmp_path, resealed(lambda r: r["review"].update(by="QA"))) == "bad_review"


REDACTION_CASES_OTHER_SIDE = [
    ("key missing", lambda r: r["review"]["redactions"][0].pop("end")),
    ("key renamed", lambda r: r["review"]["redactions"][0].update(stop=r["review"]["redactions"][0].pop("end"))),
    ("end before start", lambda r: r["review"]["redactions"][0].update(end=r["review"]["redactions"][0]["start"] - 1)),
    ("more marks than spans", lambda r: r.update(text=r["text"] + " " + REDACTED)),
]


@pytest.mark.req("DATA-4")
@pytest.mark.parametrize("name, change", REDACTION_CASES_OTHER_SIDE, ids=[c[0] for c in REDACTION_CASES_OTHER_SIDE])
def test_redaction_rules_on_the_other_side(tmp_path, name, change):
    assert code_of(tmp_path, resealed(change)) == "bad_redaction"


@pytest.mark.req("DATA-4")
def test_an_item_id_in_lower_case_is_a_bad_value(tmp_path):
    recs = records()
    recs[0]["item_id"] = "w01"
    assert code_of(tmp_path, [seal(recs[0]), recs[1], recs[2]]) == "bad_value"


@pytest.mark.req("DATA-4")
@pytest.mark.parametrize("snap", ["wl-2025030t101500z", "wl-202503011t101500z", SNAP.upper()],
                         ids=["seven date digits", "nine date digits", "upper case"])
def test_snapshot_id_date_digits_and_case_are_checked(tmp_path, snap):
    recs = records()
    for r in recs:  # every item, so only the pattern can refuse it
        r["snapshot_id"] = snap
    assert code_of(tmp_path, [seal(r) for r in recs]) == "bad_value"


def acme_changed(**fields):
    base = snapshot()
    return snapshot(letters=(replace(base.letters[0], **fields), base.letters[1]))


@pytest.mark.req("DATA-7")
@pytest.mark.parametrize("name, snap", [
    # Each snapshot value sorts before the item's (the existing cases sort after it).
    ("snapshot id earlier", lambda: snapshot(snapshot_id="wl-20250228t101500z")),
    ("extraction version below", lambda: acme_changed(extraction_version="0")),
    ("issue date earlier", lambda: acme_changed(issue_date=date(2025, 1, 2))),
    ("office a prefix of the item's", lambda: boreal_changed(issuing_office="Center for Devices")),
    ("current-as-of earlier", lambda: boreal_changed(content_current_as_of=date(2025, 4, 30))),
    ("number lower", lambda: boreal_items_changed(second={"number": 2})),
    ("text sorting before", lambda: snapshot({"W02": BOREAL_1.replace("no data", "no Data")})),
])
def test_verify_items_refuses_a_mismatch_on_the_other_side(tmp_path, name, snap):
    with pytest.raises(ReviewDatasetError) as err:
        verify_items(load(tmp_path, records()), snap())
    assert err.value.code == "snapshot_mismatch"


@pytest.mark.req("DATA-7")
def test_verify_items_finds_the_letter_wherever_it_is_listed(tmp_path):
    # The snapshot lists Boreal before Acme: each item still finds its own letter by its full URL.
    base = snapshot()
    assert verify_items(load(tmp_path, records()), snapshot(letters=tuple(reversed(base.letters)))) is None
