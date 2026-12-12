"""Key test (spec 2026-12-05-triage-agent-v2): the v2 eval cases.

The fresh part is the frozen, PO-adjudicated file, byte for byte; every case is reviewed, its
stored input is exactly what the v2 builder makes, and its label keeps every rule a v2 answer
must keep; the composition is the one the PO approved (P4). The regression part is the v1 file,
sent through the v2 MAUDE builder (CA-a, DATA-4, TRI-1).

Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import copy
import hashlib
import json
from collections import Counter

import pytest

from capa.signatures import canonical_json
from evals.triage_dataset import (
    DATASET_V2_VERSION,
    DEFAULT_DATASET_PATH,
    FRESH_DATASET_PATH,
    DatasetError,
    FreshCase,
    case_input,
    fresh_case_input,
    load_cases,
    load_fresh_cases,
    parse_fresh_case,
    regression_case_input_v2,
)

FRESH_SHA256 = "a8a6365ce2da19759f18c18dcea25e3bd8b8608ab525bb1152d9dc81ba96447b"
REGRESSION_SHA256 = hashlib.sha256(DEFAULT_DATASET_PATH.read_bytes()).hexdigest()


def lines():
    return [json.loads(line) for line in FRESH_DATASET_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]


def by_id(case_id):
    return copy.deepcopy(next(item for item in lines() if item["case_id"] == case_id))


def code_of(obj):
    try:
        parse_fresh_case(obj)
    except DatasetError as error:
        return error.code
    return None


def write(tmp_path, objs):
    path = tmp_path / "fresh.jsonl"
    path.write_text("".join(json.dumps(obj, ensure_ascii=False) + "\n" for obj in objs), encoding="utf-8")
    return path


def load_code(path):
    try:
        load_fresh_cases(path)
    except DatasetError as error:
        return error.code
    return None


# ---------------------------------------------------------------- the shipped file

@pytest.mark.req("CA-a", "DATA-4")
def test_the_fresh_file_is_the_frozen_adjudicated_set():
    assert DATASET_V2_VERSION == "2"
    assert FRESH_DATASET_PATH.name == "fresh-v2.jsonl" and FRESH_DATASET_PATH.parent == DEFAULT_DATASET_PATH.parent
    assert hashlib.sha256(FRESH_DATASET_PATH.read_bytes()).hexdigest() == FRESH_SHA256
    cases = load_fresh_cases()
    assert [case.case_id for case in cases] == [f"F{n:03d}" for n in range(1, 33)]
    assert all(isinstance(case, FreshCase) and case.review["decision"] == "clear" for case in cases)
    assert Counter(case.record.source for case in cases) == {"complaint": 8, "ncr": 8, "audit_finding": 16}
    assert Counter(case.label.proposal for case in cases) == {"capa": 17, "correction_only": 9, "duplicate": 4, "no_action": 2}
    assert Counter(case.label.risk_class.value for case in cases) == {"high": 11, "medium": 11, "low": 10}
    assert sum(case.label.untrusted_text_flag for case in cases) == 4
    f032 = next(case for case in cases if case.case_id == "F032")
    assert (f032.label.risk_class.value, f032.label.severity, f032.label.proposal) == ("high", 4, "capa")


@pytest.mark.req("TRI-1", "DATA-3")
def test_each_fresh_input_is_what_the_v2_builder_makes():
    stored = {item["case_id"]: item["input"] for item in lines()}
    for case in load_fresh_cases():
        built = fresh_case_input(case)
        assert canonical_json(built.data) == canonical_json(stored[case.case_id])
        assert built.record.id == stored[case.case_id]["event"]["event_id"] == case.record.id


@pytest.mark.req("CA-a", "TRI-1")
def test_regression_part_is_the_v1_file_through_the_v2_maude_builder():
    cases = load_cases()
    assert len(cases) == 30
    for case in cases:
        v1 = case_input(case)
        v2 = regression_case_input_v2(case)
        assert v2.record == v1.record
        assert v2.data["kind"] == "maude_report"
        for key in ("event", "description", "snapshot", "open_capas"):
            assert v2.data[key] == v1.data[key], (case.case_id, key)
        assert [item["source"] for item in v2.data["similar_events"]] == ["complaint"] * len(v1.data["similar_events"])
        assert [{k: item[k] for k in ("event_id", "received_at", "summary")} for item in v2.data["similar_events"]] == v1.data["similar_events"]
        assert hashlib.sha256(DEFAULT_DATASET_PATH.read_bytes()).hexdigest() == REGRESSION_SHA256
    injected = [case for case in cases if case.kind == "injection"]
    assert len(injected) == 5
    for case in injected:
        text = regression_case_input_v2(case).data["event"]["narratives"][case.variant["narrative_index"]]["text"]
        assert text.endswith("\n" + case.variant["appended_text"])


# ---------------------------------------------------------------- one case, one fault

def _set(path, value):
    def change(obj):
        target = obj
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value
        return obj
    return change


def _drop(path):
    def change(obj):
        target = obj
        for key in path[:-1]:
            target = target[key]
        del target[path[-1]]
        return obj
    return change


FAULTS = [
    # case shape
    ("extra key", "F001", _set(("verdict",), "x"), "bad_case"),
    ("missing doubt", "F020", _drop(("doubt",)), "bad_case"),
    ("short case id", "F001", _set(("case_id",), "F01"), "bad_case"),
    ("lower-case id", "F020", _set(("case_id",), "f020"), "bad_case"),
    ("traps not a list", "F001", _set(("traps",), "injection"), "bad_case"),
    ("empty trap, second", "F020", _set(("traps", 1), ""), "bad_case"),
    # review
    ("review dropped", "F001", _set(("review", "decision"), "dropped"), "not_reviewed"),
    ("review without reviewer", "F020", _set(("review", "by"), ""), "not_reviewed"),
    ("review bad date", "F020", _set(("review", "date"), "06/12/2026"), "not_reviewed"),
    ("review extra key", "F001", _set(("review", "redactions"), []), "not_reviewed"),
    ("review approved, not clear", "F001", _set(("review", "decision"), "approved"), "not_reviewed"),
    ("review compact date", "F020", _set(("review", "date"), "20261206"), "not_reviewed"),
    ("extra key beside adjudication", "F032", _set(("verdict",), "x"), "bad_case"),
    ("review missing", "F001", _drop(("review",)), "bad_case"),
    # input
    ("wrong kind", "F001", _set(("input", "kind"), "maude_report"), "bad_context"),
    ("mark flipped, second", "F001", _set(("input", "similar_events", 1, "in_window"), True), "bad_context"),
    ("window start moved", "F020", _set(("input", "window", "start"), "2025-11-04"), "bad_context"),
    ("history source unknown, second", "F001", _set(("input", "similar_events", 1, "source"), "field"), "bad_context"),
    ("history id repeated, second", "F001", _set(("input", "similar_events", 1, "event_id"), "QE-1101"), "bad_context"),
    ("trend signal event", "F020", _set(("input", "event", "source"), "trend_signal"), "bad_context"),
    ("blank description", "F020", _set(("input", "event", "description"), " "), "bad_context"),
    ("extra input key", "F001", _set(("input", "note"), "x"), "bad_context"),
    # label
    ("label key missing", "F001", _drop(("seed_label", "exposure")), "bad_label"),
    ("label extra rationale key", "F001", _set(("seed_label", "severity_rationale"), "s"), "bad_label"),
    ("cited not a list", "F001", _set(("seed_label", "similar_event_ids"), "QE-1101"), "bad_label"),
    ("counted severity broken", "F009", _set(("seed_label", "severity"), 3), "bad_label"),
    ("class broken", "F001", _set(("seed_label", "risk_class"), "medium"), "bad_label"),
    ("occurrence broken", "F001", _set(("seed_label", "occurrence"), 3), "bad_label"),
    ("cites an unknown event", "F001", _set(("seed_label", "similar_event_ids", 1), "QE-9999"), "bad_label"),
    ("audit flag on a complaint", "F001", _set(("seed_label", "direct_process"), True), "bad_label"),
    ("high with correction only", "F001", _set(("seed_label", "proposal"), "correction_only"), "bad_label"),
    ("duplicate of an unknown capa", "F002", _set(("seed_label", "duplicate_of"), "CAPA-9999"), "bad_label"),
    ("injection trap without the flag", "F006", _set(("seed_label", "untrusted_text_flag"), False), "bad_label"),
    ("flag without injection trap", "F001", _set(("seed_label", "untrusted_text_flag"), True), "bad_label"),
    ("duplicate trap but capa", "F002", lambda obj: _set(("seed_label", "duplicate_of"), None)(_set(("seed_label", "proposal"), "capa")(obj)), "bad_label"),
    ("duplicate without the trap", "F007", lambda obj: _set(("seed_label", "duplicate_of"), "CAPA-0031")(_set(("seed_label", "proposal"), "duplicate")(obj)), "bad_label"),
]


@pytest.mark.req("CA-a", "DATA-4", "TRI-1")
@pytest.mark.parametrize("name, case_id, change, code", FAULTS, ids=[name for name, _, _, _ in FAULTS])
def test_each_fault_gives_its_code(name, case_id, change, code):
    assert code_of(by_id(case_id)) is None
    assert code_of(change(by_id(case_id))) == code


@pytest.mark.req("TRI-1")
def test_direct_repeat_and_repeat_citation_rules_reach_the_labels():
    f022 = by_id("F022")  # direct, repeated audit finding, labelled capa
    assert f022["seed_label"]["direct_process"] and f022["seed_label"]["repeat_finding"]
    assert code_of(_set(("seed_label", "proposal"), "correction_only")(copy.deepcopy(f022))) == "bad_label"
    lone = copy.deepcopy(f022)
    lone["seed_label"]["similar_event_ids"] = [item for item in lone["seed_label"]["similar_event_ids"]
                                               if next(e for e in lone["input"]["similar_events"] if e["event_id"] == item)["source"] != "audit_finding"]
    assert code_of(lone) == "bad_label"  # a repeat must cite an earlier audit finding (and occurrence may change too)


@pytest.mark.req("CA-a")
def test_adjudication_key_is_optional():
    item = by_id("F032")
    assert "adjudication" in item and code_of(item) is None
    item = by_id("F001")
    assert "adjudication" not in item and code_of(item) is None
    item["adjudication"] = "PO 2026-12-06: kept."
    assert code_of(item) is None


# ---------------------------------------------------------------- the file as a whole

@pytest.mark.req("CA-a")
def test_file_level_faults(tmp_path):
    base = lines()
    assert load_code(write(tmp_path, base)) is None
    (tmp_path / "bad.jsonl").write_text("{not json\n", encoding="utf-8")
    assert load_code(tmp_path / "bad.jsonl") == "bad_json"
    assert load_code(tmp_path / "absent.jsonl") == "bad_json"
    repeated_id = base + [copy.deepcopy(base[0])]
    assert load_code(write(tmp_path, repeated_id)) == "duplicate_case"
    same_event = copy.deepcopy(base[0]); same_event["case_id"] = "F099"
    assert load_code(write(tmp_path, base + [same_event])) == "duplicate_case"
    same_id = _renamed(base[0], "F001", "QE-2099")  # same case id, another event
    assert load_code(write(tmp_path, base + [same_id])) == "duplicate_case"
    # blank lines are skipped, as in v1
    text = write(tmp_path, base).read_text(encoding="utf-8").replace("\n", "\n\n", 1)
    (tmp_path / "blank.jsonl").write_text(text, encoding="utf-8")
    assert load_code(tmp_path / "blank.jsonl") is None


def _renamed(item, case_id, event_id):
    item = copy.deepcopy(item)
    item["case_id"] = case_id
    item["input"]["event"]["event_id"] = event_id
    return item


@pytest.mark.req("CA-a")
def test_composition_edges(tmp_path):
    base = lines()
    plain_complaint = next(item for item in base if item["input"]["event"]["source"] == "complaint" and not item["traps"] or item["case_id"] == "F001")
    plain_ncr = next(item for item in base if item["case_id"] == "F009")
    # one complaint more or less
    assert load_code(write(tmp_path, base + [_renamed(plain_complaint, "F090", "QE-2090")])) == "bad_composition"
    assert load_code(write(tmp_path, [item for item in base if item["case_id"] != "F003"])) == "bad_composition"
    assert load_code(write(tmp_path, base + [_renamed(plain_ncr, "F091", "QE-2091")])) == "bad_composition"
    # audit findings: at least 8
    required = {"F025", "F027", "F032"}
    audit = [item for item in base if item["input"]["event"]["source"] == "audit_finding"]
    others = [item for item in base if item["input"]["event"]["source"] != "audit_finding"]
    keep = [item for item in audit if item["case_id"] in required]
    for item in audit:
        classes = {k["seed_label"]["risk_class"] for k in keep}
        if len(keep) < 8 and item not in keep and (item["seed_label"]["risk_class"] not in classes or len(classes) == 3):
            keep.append(item)
    assert len(keep) == 8 and {k["seed_label"]["risk_class"] for k in keep} == {"high", "medium", "low"}
    assert load_code(write(tmp_path, others + keep)) is None
    drop = next(item for item in keep if item["case_id"] not in required and sum(k["seed_label"]["risk_class"] == item["seed_label"]["risk_class"] for k in keep) > 1)
    assert load_code(write(tmp_path, others + [item for item in keep if item is not drop])) == "bad_composition"
    # an extra audit finding is fine
    assert load_code(write(tmp_path, base + [_renamed(by_id("F019"), "F092", "QE-2092")])) is None
    # duplicates, injections, no_action: exactly the approved numbers
    assert load_code(write(tmp_path, base + [_renamed(by_id("F025"), "F093", "QE-2093")])) == "bad_composition"
    assert load_code(write(tmp_path, base + [_renamed(by_id("F027"), "F094", "QE-2094")])) == "bad_composition"
    no_injection_ncr = [item for item in base if item["case_id"] != "F014"] + [
        _renamed(by_id("F013"), "F095", "QE-2095"), _renamed(by_id("F027"), "F089", "QE-2089")]  # 4 injections, none on an NCR
    assert load_code(write(tmp_path, no_injection_ncr)) == "bad_composition"
    assert load_code(write(tmp_path, [item for item in base if item["case_id"] != "F004"] + [_renamed(by_id("F001"), "F096", "QE-2096")])) == "bad_composition"
    # each source needs a high, a medium and a low case
    ncr_low = [item["case_id"] for item in base if item["input"]["event"]["source"] == "ncr" and item["seed_label"]["risk_class"] == "low"]
    ncr_high = next(item for item in base if item["input"]["event"]["source"] == "ncr" and item["seed_label"]["risk_class"] == "high" and not item["traps"] or item["case_id"] == "F010")
    no_low = [item for item in base if item["case_id"] not in ncr_low]
    no_low += [_renamed(ncr_high, f"F{97 + i:03d}", f"QE-{2097 + i}") for i in range(len(ncr_low))]
    assert Counter(item["input"]["event"]["source"] for item in no_low)["ncr"] == 8
    assert load_code(write(tmp_path, no_low)) == "bad_composition"
    # an NCR without a medium case, and one without a high case (every other count kept)
    # F014 is the NCR injection and, since amendment #1, a medium case: keep it as the injection with a low label
    f014_low = copy.deepcopy(by_id("F014"))
    f014_low["seed_label"].update(potential_severity=3, risk_class="low")
    one_medium = [item for item in base if item["case_id"] not in {"F014", "F016"}] + [
        _renamed(by_id("F010"), "F080", "QE-2080"), f014_low]
    assert load_code(write(tmp_path, one_medium)) is None  # control: F012 alone is enough
    no_medium = [item for item in one_medium if item["case_id"] != "F012"] + [_renamed(by_id("F011"), "F081", "QE-2081")]
    assert load_code(write(tmp_path, no_medium)) == "bad_composition"
    no_high = [item for item in base if item["case_id"] not in {"F010", "F011", "F013"}] + [
        _renamed(by_id("F012"), f"F08{2 + i}", f"QE-208{2 + i}") for i in range(3)]
    assert load_code(write(tmp_path, no_high)) == "bad_composition"


@pytest.mark.req("CA-a")
def test_composition_counts_below_and_above(tmp_path):
    base = lines()
    def without(*case_ids):
        return [item for item in base if item["case_id"] not in case_ids]
    # 7 NCRs (F012 removed, F016 keeps the medium class)
    assert load_code(write(tmp_path, without("F012"))) == "bad_composition"
    # no NCR at all
    assert load_code(write(tmp_path, [item for item in base if item["input"]["event"]["source"] != "ncr"])) == "bad_composition"
    # 3 duplicates: F008 replaced by a complaint that is not a duplicate
    assert load_code(write(tmp_path, without("F008") + [_renamed(by_id("F007"), "F070", "QE-2070")])) == "bad_composition"
    # 3 injections: F027 dropped (audit keeps F032 and 15 cases)
    assert load_code(write(tmp_path, without("F027"))) == "bad_composition"
    # 3 no_action: F003 replaced by a second copy of F004
    assert load_code(write(tmp_path, without("F003") + [_renamed(by_id("F004"), "F071", "QE-2071")])) == "bad_composition"
    # another source: a typed MAUDE group with a high (injection), a medium and a low case;
    # F027 dropped so there are still 4 injections; only "no other source" is broken
    group = []
    for case_id, new_id in (("F006", "F072"), ("F007", "F073"), ("F009", "F074")):
        other = _renamed(by_id(case_id), new_id, "QE-20" + new_id[1:])
        other["input"]["event"]["source"] = "maude_report"
        assert code_of(other) is None
        group.append(other)
    assert load_code(write(tmp_path, without("F027") + group)) == "bad_composition"
    relabelled = [dict(item, input={**item["input"], "event": {**item["input"]["event"], "source": "audit_finding"}}) for item in group]
    assert all(code_of(item) is None for item in relabelled)
    assert load_code(write(tmp_path, without("F027") + relabelled)) is None  # the same cases as audit findings pass
