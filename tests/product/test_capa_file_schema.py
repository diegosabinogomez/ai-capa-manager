"""Key test (spec 2026-11-24-review-agent-dataset): CAPA file schema v1 checks structure, never SOP compliance.

Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import copy
import json
import re

import pytest

from capa.capa_file import SCHEMA_VERSION, CapaFileError, canonical_json, parse_capa_file
from capa.model import RiskClass

pytestmark = pytest.mark.req("DATA-8")


def meta(author="U02", approver="U01"):
    return {"revision": 1, "author": author, "approver": approver, "approved_on": "2026-03-02"}


def valid_file():
    return {
        "schema_version": "1",
        "capa_id": "CAPA-0042",
        "company": "Alder Medical (fictitious)",
        "product": "Single-use infusion set",
        "risk_class": "medium",
        "state": "CLOSURE_REVIEW",
        "opened_on": "2026-01-10",
        "owner": "U02",
        "qam": "U01",
        "people": [
            {"id": "U01", "role": "QAM", "title": "Quality assurance manager"},
            {"id": "U02", "role": "SECTION_AUTHOR", "title": "Process engineer"},
            {"id": "U03", "role": "HOQ", "title": "Head of quality"},
        ],
        "events": [
            {"id": "QE-0007", "source": "complaint", "received_on": "2026-01-05",
             "description": "Leak at the luer connector during priming.", "complaint_record": "CMP-0031",
             "mdr_record": "MDR-0009", "nc_record": None},
        ],
        "triage": {"severity": 3, "occurrence": 2, "risk_class": "medium", "decision": "capa",
                   "rationale": "Repeat leak complaint.", "containment_decision": "Hold lot 2401.",
                   "signed_by": "U01", "signed_on": "2026-01-08"},
        "sections": {
            "problem_risk": {"meta": meta(), "content": {
                "statement": "Two leak complaints for lot 2401 at the luer connector, found at priming.",
                "severity": 3, "occurrence": 2, "risk_change_reason": None}},
            "containment": {"meta": meta(), "content": {
                "actions": [{"id": "C1", "description": "Hold lot 2401 in stock.", "owner": "U02",
                             "done_on": "2026-01-11", "result": "120 units held."}],
                "none_needed_reason": None, "evidence": ["Stock record SR-77"]}},
            "investigation": {"meta": meta(), "content": {
                "method": "5_whys",
                "hypotheses": [{"id": "H1", "text": "Bonding cure time too short.", "verification": "Cure study.",
                                "outcome": "confirmed", "evidence": ["Study TR-12"]}],
                "root_causes": [{"id": "RC1", "text": "Cure time set below the validated minimum.",
                                 "evidence": ["Study TR-12"]}],
                "potential_causes": [],
                "scope_extension": [{"item": "Lot 2402", "affected": False, "evidence": ["Test TR-13"]}],
                "root_cause_not_found": None}},
            "action_plan": {"meta": meta(), "content": {
                "actions": [{"id": "A1", "type": "corrective", "description": "Restore the validated cure time.",
                             "owner": "U02", "due_on": "2026-02-15", "cause_ids": ["RC1"],
                             "impact": {"adverse": False, "reason": "Returns to the validated setting.",
                                        "evidence": ["Validation VR-3"]},
                             "change_type": "process",
                             "change_request": {"ref": "CR-0101", "status": "approved", "vv_result": "Passed."},
                             "field_action": None, "check_ids": ["E1"]}],
                "cause_dispositions": [{"cause_id": "RC1", "disposition": "addressed", "reason": None}],
                "risk_file_update": {"needed": False, "reason": "Known hazard, estimate holds.", "record": None}}},
            "implementation": {"meta": meta(), "content": {
                "actions": [{"action_id": "A1", "status": "done", "completed_on": "2026-02-10",
                             "evidence": ["Work instruction WI-5 rev C"]}]}},
            "effectiveness": {"meta": meta(), "content": {
                "checks": [{"id": "E1", "action_ids": ["A1"], "metric": "Leak complaints per quarter",
                            "baseline": "2", "target": "0", "data_source": "Complaint system",
                            "window_start": "2026-02-11", "window_end": "2026-05-11", "result": "pass",
                            "data": "0 complaints.", "decided_on": "2026-05-20"}]}},
        },
        "extensions": [],
        "communication": {"informed": ["Production", "Complaint handling"], "informed_on": "2026-05-25"},
    }


def deficient_file():
    """A file full of SOP gaps: every one of them is still valid structure."""
    f = valid_file()
    f["triage"].update(signed_by=None, signed_on=None, containment_decision=None)
    c = f["sections"]["containment"]["content"]
    c["actions"][0].update(owner=None, done_on=None, result=None)
    c["evidence"] = []
    inv = f["sections"]["investigation"]["content"]
    inv.update(method=None, scope_extension=[])
    inv["root_causes"][0]["evidence"] = []
    ap = f["sections"]["action_plan"]["content"]
    ap["actions"][0].update(owner=None, due_on=None, cause_ids=["RC9"], impact=None, change_type=None,
                            change_request=None, check_ids=[])
    ap["cause_dispositions"] = []
    ap["risk_file_update"] = {"needed": None, "reason": None, "record": None}
    f["sections"]["implementation"]["content"]["actions"][0].update(completed_on=None, evidence=[])
    f["sections"]["effectiveness"]["content"]["checks"][0].update(
        action_ids=[], metric=None, baseline=None, target=None, data_source=None, window_start=None,
        window_end=None, result=None, data=None, decided_on=None)
    f["sections"]["effectiveness"]["meta"].update(author="U01", approver="U01")
    f["communication"] = None
    return f


def code_of(obj):
    with pytest.raises(CapaFileError) as err:
        parse_capa_file(obj)
    return err.value.code


def test_valid_file_parses_and_round_trips():
    f = valid_file()
    parsed = parse_capa_file(copy.deepcopy(f))
    assert SCHEMA_VERSION == "1"
    assert parsed.capa_id == "CAPA-0042"
    assert parsed.risk_class is RiskClass.MEDIUM
    assert parsed.json() == f
    assert parse_capa_file(parsed.json()).json() == f


def test_json_is_an_isolated_copy():
    f = valid_file()
    source = copy.deepcopy(f)
    parsed = parse_capa_file(source)
    source["people"][0]["title"] = "Changed after parsing"
    out = parsed.json()
    out["sections"]["problem_risk"]["content"]["statement"] = "Changed copy"
    out["people"].append({"id": "U09", "role": "QAM", "title": "Extra"})
    assert parsed.json() == f
    with pytest.raises(Exception):
        parsed.capa_id = "CAPA-0001"


def test_sop_deficient_structure_is_accepted():
    f = deficient_file()
    assert parse_capa_file(copy.deepcopy(f)).json() == f


def test_canonical_json_is_fixed():
    obj = {"b": [1, "é"], "a": None}
    assert canonical_json(obj) == '{"a":null,"b":[1,"é"]}'
    assert canonical_json(valid_file()) == json.dumps(
        valid_file(), sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def drop(path):
    def change(f):
        *head, last = path
        target = f
        for key in head:
            target = target[key]
        del target[last]
    return change


def put(path, value):
    def change(f):
        *head, last = path
        target = f
        for key in head:
            target = target[key]
        target[last] = value
    return change


ACTION = ("sections", "action_plan", "content", "actions", 0)
CHECK = ("sections", "effectiveness", "content", "checks", 0)

SHAPE_CASES = [
    ("only an unknown key", lambda f: f.clear() or f.update({"x": 1})),
    ("missing top key", drop(("communication",))),
    ("extra top key", put(("signatures",), [])),
    ("missing section", drop(("sections", "effectiveness"))),
    ("extra section", put(("sections", "closure"), {"meta": meta(), "content": {}})),
    ("missing meta key", drop(("sections", "containment", "meta", "approved_on"))),
    ("extra content key", put(("sections", "investigation", "content", "notes"), "x")),
    ("missing nested key", drop(ACTION + ("impact",))),
    ("extra nested key", put(CHECK + ("comment",), "x")),
    ("people not a list", put(("people",), {"id": "U01"})),
    ("evidence not a list", put(("sections", "containment", "content", "evidence"), "SR-77")),
    ("severity as text", put(("triage", "severity"), "3")),
    ("revision as bool", put(("sections", "problem_risk", "meta", "revision"), True)),
    ("affected as text", put(("sections", "investigation", "content", "scope_extension", 0, "affected"), "no")),
    ("text as number", put(("product",), 7)),
    ("cause id not text", put(ACTION + ("cause_ids",), [1])),
]

VALUE_CASES = [
    ("schema version", put(("schema_version",), "2")),
    ("capa id pattern", put(("capa_id",), "CAPA-42")),
    ("state", put(("state",), "CLOSED")),
    ("risk class", put(("risk_class",), "critical")),
    ("role", put(("people", 1, "role"), "ADMIN")),
    ("person id pattern", put(("people", 2, "id"), "U3")),
    ("event source", put(("events", 0, "source"), "email")),
    ("event id pattern", put(("events", 0, "id"), "QE-7")),
    ("triage decision", put(("triage", "decision"), "no_action")),
    ("severity range", put(("triage", "severity"), 6)),
    ("occurrence range", put(("sections", "problem_risk", "content", "occurrence"), 0)),
    ("revision range", put(("sections", "problem_risk", "meta", "revision"), 0)),
    ("empty text", put(("company",), "   ")),
    ("empty text in list", put(("sections", "containment", "content", "evidence"), [""])),
    ("too long text", put(("product",), "x" * 4001)),
    ("not a real date", put(("opened_on",), "2026-02-30")),
    ("date format", put(("opened_on",), "10/01/2026")),
    ("date without dashes", put(("opened_on",), "20260110")),
    ("method", put(("sections", "investigation", "content", "method"), "8d")),
    ("outcome", put(("sections", "investigation", "content", "hypotheses", 0, "outcome"), "maybe")),
    ("action type", put(ACTION + ("type",), "containment")),
    ("change type", put(ACTION + ("change_type",), "software")),
    ("change request status", put(ACTION + ("change_request", "status"), "pending")),
    ("disposition", put(("sections", "action_plan", "content", "cause_dispositions", 0, "disposition"), "later")),
    ("implementation status", put(("sections", "implementation", "content", "actions", 0, "status"), "closed")),
    ("effectiveness result", put(CHECK + ("result",), "passed")),
    ("action id pattern", put(ACTION + ("id",), "A100")),
    ("root cause id pattern", put(("sections", "investigation", "content", "root_causes", 0, "id"), "R1")),
    ("extension section", put(("extensions",), [{"section": "closure", "reason": "x", "approved_by": "U01",
                                                 "new_due_on": "2026-03-01"}])),
    ("list over 50", put(("sections", "containment", "content", "evidence"), ["e"] * 51)),
    ("people over 50", put(("people",), [{"id": f"U{n:02d}", "role": "QAM", "title": "Staff"} for n in range(51)])),
    ("no events", put(("events",), [])),
]

PERSON_CASES = [
    ("owner", put(("owner",), "U09")),
    ("qam", put(("qam",), "U09")),
    ("triage signer", put(("triage", "signed_by"), "U09")),
    ("section author", put(("sections", "investigation", "meta", "author"), "U09")),
    ("section approver", put(("sections", "effectiveness", "meta", "approver"), "U09")),
    ("containment owner", put(("sections", "containment", "content", "actions", 0, "owner"), "U09")),
    ("action owner", put(ACTION + ("owner",), "U09")),
    ("root-cause-not-found approver", put(("sections", "investigation", "content", "root_cause_not_found"),
                                          {"steps": "Two studies.", "probable_cause_ids": [], "approved_by": "U09"})),
    ("extension approver", put(("extensions",), [{"section": "investigation", "reason": "Lab delay.",
                                                  "approved_by": "U09", "new_due_on": "2026-03-01"}])),
]


def add_twice(path, entry):
    def change(f):
        target = f
        for key in path:
            target = target[key]
        target.append(copy.deepcopy(entry))
    return change


DUPLICATE_CASES = [
    ("people", add_twice(("people",), {"id": "U01", "role": "HOQ", "title": "Second"})),
    ("events", add_twice(("events",), {"id": "QE-0007", "source": "ncr", "received_on": "2026-01-06",
                                        "description": "x", "complaint_record": None, "mdr_record": None,
                                        "nc_record": None})),
    ("actions", lambda f: f["sections"]["action_plan"]["content"]["actions"].append(
        copy.deepcopy(f["sections"]["action_plan"]["content"]["actions"][0]))),
    ("root causes", lambda f: f["sections"]["investigation"]["content"]["root_causes"].append(
        copy.deepcopy(f["sections"]["investigation"]["content"]["root_causes"][0]))),
    ("checks", lambda f: f["sections"]["effectiveness"]["content"]["checks"].append(
        copy.deepcopy(f["sections"]["effectiveness"]["content"]["checks"][0]))),
]


def mutated(change):
    f = valid_file()
    change(f)
    return f


@pytest.mark.parametrize("name, change", SHAPE_CASES, ids=[c[0] for c in SHAPE_CASES])
def test_bad_shape_refused(name, change):
    assert code_of(mutated(change)) == "bad_shape"


@pytest.mark.parametrize("name, change", VALUE_CASES, ids=[c[0] for c in VALUE_CASES])
def test_bad_value_refused(name, change):
    assert code_of(mutated(change)) == "bad_value"


@pytest.mark.parametrize("name, change", PERSON_CASES, ids=[c[0] for c in PERSON_CASES])
def test_unknown_person_refused(name, change):
    assert code_of(mutated(change)) == "unknown_person"


@pytest.mark.parametrize("name, change", DUPLICATE_CASES, ids=[c[0] for c in DUPLICATE_CASES])
def test_duplicate_id_refused(name, change):
    assert code_of(mutated(change)) == "duplicate_id"


def test_not_a_dict_refused():
    for obj in (None, [], "file", 3):
        assert code_of(obj) == "bad_shape"


def test_too_large_refused():
    f = valid_file()
    f["sections"]["containment"]["content"]["evidence"] = ["x" * 3000] * 21
    assert len(canonical_json(f)) > 60_000
    assert code_of(f) == "too_large"


def sized_file(total):
    # A valid file whose canonical JSON is exactly `total` characters (padding in one evidence list).
    f = valid_file()
    evidence = f["sections"]["containment"]["content"]["evidence"]
    while len(canonical_json(f)) + 4000 < total:
        evidence.append("x" * 3000)
    evidence.append("")
    evidence[-1] = "x" * (total - len(canonical_json(f)))
    assert len(canonical_json(f)) == total
    return f


def test_size_limit_is_exact():
    assert parse_capa_file(sized_file(60_000)).json() == sized_file(60_000)
    assert code_of(sized_file(60_001)) == "too_large"


def test_limits_accept_their_maximum():
    # Each limit accepts its own maximum: 4,000 characters in a text, 50 entries in a list.
    f = valid_file()
    f["product"] = "x" * 4000
    f["sections"]["containment"]["content"]["evidence"] = ["e"] * 50
    f["people"] = f["people"] + [{"id": f"U{n:02d}", "role": "SECTION_AUTHOR", "title": "Staff"}
                                 for n in range(len(f["people"]) + 1, 51)]
    assert len(f["people"]) == 50
    assert parse_capa_file(copy.deepcopy(f)).json() == f


EXTENSION = {"section": "investigation", "reason": "Supplier data late.", "approved_by": "U01",
             "new_due_on": "2026-03-01"}


@pytest.mark.parametrize("key", ["events", "extensions"])
def test_top_level_lists_at_fifty(key):
    # The 50-entry limit holds for every list, not only for evidence and people.
    def entries(n):
        if key == "events":
            first = valid_file()["events"][0]
            return [dict(first, id=f"QE-{k:04d}") for k in range(1, n + 1)]
        return [dict(EXTENSION) for _ in range(n)]
    f = valid_file()
    f[key] = entries(50)
    assert parse_capa_file(copy.deepcopy(f)).json() == f
    f[key] = entries(51)
    assert code_of(f) == "bad_value"


def test_dangling_content_references_are_valid():
    f = valid_file()
    f["sections"]["action_plan"]["content"]["actions"][0]["cause_ids"] = ["RC7"]
    f["sections"]["action_plan"]["content"]["actions"][0]["check_ids"] = ["E9"]
    f["sections"]["action_plan"]["content"]["cause_dispositions"][0]["cause_id"] = "PC4"
    f["sections"]["implementation"]["content"]["actions"][0]["action_id"] = "A8"
    f["sections"]["effectiveness"]["content"]["checks"][0]["action_ids"] = ["A5"]
    f["sections"]["investigation"]["content"]["root_cause_not_found"] = {"steps": "Two studies.",
                                                                         "probable_cause_ids": ["PC2"],
                                                                         "approved_by": None}
    assert parse_capa_file(copy.deepcopy(f)).json() == f


# Each id pattern at its edge: the largest id of the pattern is valid, one more digit is refused.
# The id goes on an extra entry copied from the first one of its list (or replaces the CAPA id).
def with_id(path, new_id, template=None):
    def change(f):
        target = f
        for key in path:
            target = target[key]
        if path == ("capa_id",):
            f["capa_id"] = new_id
            return
        entry = copy.deepcopy(template if template is not None else target[0])
        entry["id"] = new_id
        target.append(entry)
    return change


POTENTIAL = {"id": "PC1", "text": "Supplier resin lot changed.", "evidence": []}
ID_EDGES = [
    (("capa_id",), "CAPA-9999", "CAPA-10000", None),
    (("people",), "U99", "U100", None),
    (("events",), "QE-9999", "QE-10000", None),
    (("sections", "containment", "content", "actions"), "C99", "C100", None),
    (("sections", "investigation", "content", "hypotheses"), "H99", "H100", None),
    (("sections", "investigation", "content", "root_causes"), "RC99", "RC100", None),
    (("sections", "investigation", "content", "potential_causes"), "PC99", "PC100", POTENTIAL),
    (("sections", "action_plan", "content", "actions"), "A99", "A100", None),
    (("sections", "effectiveness", "content", "checks"), "E99", "E100", None),
]


@pytest.mark.parametrize("path, largest, over, template", ID_EDGES, ids=[e[1] for e in ID_EDGES])
def test_id_patterns_at_their_edge(path, largest, over, template):
    parse_capa_file(mutated(with_id(path, largest, template)))
    assert code_of(mutated(with_id(path, over, template))) == "bad_value"


def test_one_digit_ids_where_two_are_fixed():
    assert code_of(mutated(with_id(("people",), "U9"))) == "bad_value"


# One digit fewer than the pattern allows (no digit at all for the {1,2} ids).
SHORT_IDS = [(e[0], short, e[3]) for e, short in zip(ID_EDGES, (
    "CAPA-999", "U9", "QE-999", "C", "H", "RC", "PC", "A", "E"))]


@pytest.mark.parametrize("path, short, template", SHORT_IDS, ids=[s[1] for s in SHORT_IDS])
def test_ids_one_digit_short_refused(path, short, template):
    assert code_of(mutated(with_id(path, short, template))) == "bad_value"


RANGE_EDGES = [
    (("triage", "severity"), 1, 5), (("triage", "occurrence"), 1, 5),
    (("sections", "problem_risk", "content", "severity"), 1, 5),
    (("sections", "problem_risk", "content", "occurrence"), 1, 5),
    (("sections", "investigation", "meta", "revision"), 1, 99),
]


@pytest.mark.parametrize("path, low, high", RANGE_EDGES, ids=["/".join(r[0]) for r in RANGE_EDGES])
def test_integer_ranges_at_their_edge(path, low, high):
    for value in (low, high):
        parse_capa_file(mutated(put(path, value)))
    for value in (low - 1, high + 1):
        assert code_of(mutated(put(path, value))) == "bad_value", value


def test_one_person_is_enough_and_none_is_refused():
    # Every reference to U02 and U03 moved to U01, the only person left.
    f = json.loads(json.dumps(valid_file()).replace('"U02"', '"U01"').replace('"U03"', '"U01"'))
    f["people"] = f["people"][:1]
    assert parse_capa_file(copy.deepcopy(f)).json() == f
    f["people"] = []
    assert code_of(f) == "bad_value"


# Amendment #4 (2026-11-28, mutation sweep of the fourth /review): every optional (`?`) value refuses a
# wrong non-null value, every object refuses an extra key, a missing key and a value that is not an
# object, every list refuses an entry of the wrong type, and every id list refuses a duplicate id.
# The walking tests read full_file(), so each object and list of the schema is covered.

def full_file():
    """valid_file() with every optional value set and every list holding at least one entry."""
    f = valid_file()
    f["events"][0]["nc_record"] = "NC-0040"
    f["sections"]["problem_risk"]["content"]["risk_change_reason"] = "Second complaint raised the occurrence."
    f["sections"]["containment"]["content"]["none_needed_reason"] = "Lot 2402 needs no hold."
    inv = f["sections"]["investigation"]["content"]
    inv["potential_causes"] = [{"id": "PC1", "text": "Supplier resin lot changed.", "evidence": ["Supplier note SN-4"]}]
    inv["root_cause_not_found"] = {"steps": "Two studies.", "probable_cause_ids": ["PC1"], "approved_by": "U03"}
    ap = f["sections"]["action_plan"]["content"]
    ap["actions"][0]["field_action"] = {"ref": "FA-0002", "part806_decision": "Not reportable."}
    ap["cause_dispositions"][0]["reason"] = "Action A1."
    ap["risk_file_update"]["record"] = "RMF-12 rev D"
    f["extensions"] = [dict(EXTENSION)]
    return f


def walk(value, path=()):
    yield path, value
    if isinstance(value, dict):
        for key, child in value.items():
            yield from walk(child, path + (key,))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            yield from walk(child, path + (index,))


def test_full_file_parses_and_sets_every_value():
    f = full_file()
    assert parse_capa_file(copy.deepcopy(f)).json() == f
    assert [p for p, v in walk(f) if v is None or v == []] == []


ACTION_PLAN = ("sections", "action_plan", "content")
SECTION_META = [("sections", name, "meta", key) for name in ("problem_risk", "containment", "investigation",
                                                             "action_plan", "implementation", "effectiveness")
                for key in ("author", "approver", "approved_on")]
OPTIONAL = [  # every `?` value of the schema and every "null or {...}" object, with its kind
    *[(("events", 0, key), "text") for key in ("complaint_record", "mdr_record", "nc_record")],
    (("triage", "containment_decision"), "text"), (("triage", "signed_by"), "person"), (("triage", "signed_on"), "date"),
    *[(path, "date" if path[-1] == "approved_on" else "person") for path in SECTION_META],
    (("sections", "problem_risk", "content", "severity"), "score"),
    (("sections", "problem_risk", "content", "occurrence"), "score"),
    (("sections", "problem_risk", "content", "risk_change_reason"), "text"),
    (("sections", "containment", "content", "actions", 0, "owner"), "person"),
    (("sections", "containment", "content", "actions", 0, "done_on"), "date"),
    (("sections", "containment", "content", "actions", 0, "result"), "text"),
    (("sections", "containment", "content", "none_needed_reason"), "text"),
    (("sections", "investigation", "content", "method"), "choice"),
    (("sections", "investigation", "content", "hypotheses", 0, "verification"), "text"),
    (("sections", "investigation", "content", "hypotheses", 0, "outcome"), "choice"),
    (("sections", "investigation", "content", "scope_extension", 0, "affected"), "bool"),
    (("sections", "investigation", "content", "root_cause_not_found"), "object"),
    (("sections", "investigation", "content", "root_cause_not_found", "approved_by"), "person"),
    (ACTION_PLAN + ("actions", 0, "owner"), "person"), (ACTION_PLAN + ("actions", 0, "due_on"), "date"),
    (ACTION_PLAN + ("actions", 0, "impact"), "object"), (ACTION_PLAN + ("actions", 0, "impact", "adverse"), "bool"),
    (ACTION_PLAN + ("actions", 0, "impact", "reason"), "text"), (ACTION_PLAN + ("actions", 0, "change_type"), "choice"),
    (ACTION_PLAN + ("actions", 0, "change_request"), "object"),
    (ACTION_PLAN + ("actions", 0, "change_request", "status"), "choice"),
    (ACTION_PLAN + ("actions", 0, "change_request", "vv_result"), "text"),
    (ACTION_PLAN + ("actions", 0, "field_action"), "object"),
    (ACTION_PLAN + ("actions", 0, "field_action", "part806_decision"), "text"),
    (ACTION_PLAN + ("cause_dispositions", 0, "reason"), "text"),
    (ACTION_PLAN + ("risk_file_update", "needed"), "bool"), (ACTION_PLAN + ("risk_file_update", "reason"), "text"),
    (ACTION_PLAN + ("risk_file_update", "record"), "text"),
    (("sections", "implementation", "content", "actions", 0, "completed_on"), "date"),
    *[(CHECK + (key,), "text") for key in ("metric", "baseline", "target", "data_source", "data")],
    *[(CHECK + (key,), "date") for key in ("window_start", "window_end", "decided_on")],
    (CHECK + ("result",), "choice"),
    (("communication",), "object"), (("communication", "informed_on"), "date"),
]
WRONG = {  # per kind: wrong non-null values and the code each must give
    "text": [(7, "bad_shape"), ([], "bad_shape"), (" ", "bad_value"), ("x" * 4001, "bad_value")],
    "date": [(7, "bad_shape"), ("2026-02-30", "bad_value"), ("20260110", "bad_value")],
    "person": [(7, "bad_shape"), ("U09", "unknown_person")],
    "score": [("3", "bad_shape"), (True, "bad_shape"), (0, "bad_value"), (6, "bad_value")],
    "bool": [("no", "bad_shape"), (0, "bad_shape")],
    "choice": [(7, "bad_shape"), ("zzz", "bad_value")],
    "object": [(7, "bad_shape"), ([], "bad_shape"), ("x", "bad_shape")],
}


def full_with(path, value):
    f = full_file()
    put(path, copy.deepcopy(value))(f)
    return f


@pytest.mark.parametrize("path, kind", OPTIONAL, ids=["/".join(map(str, o[0])) for o in OPTIONAL])
def test_optional_values_accept_null_and_refuse_a_wrong_value(path, kind):
    assert parse_capa_file(full_with(path, None)).json() == full_with(path, None)
    for value, code in WRONG[kind]:
        assert code_of(full_with(path, value)) == code, (value, code)


def test_every_optional_value_is_in_the_table():
    # A value that may be null in the schema is listed in OPTIONAL (or is the list-valued
    # probable_cause_ids, which is not optional): checked against full_file() by trying null.
    listed = {path for path, _ in OPTIONAL}
    for path, _ in walk(full_file()):
        if not path or path in listed:
            continue
        try:
            parse_capa_file(full_with(path, None))
        except CapaFileError:
            continue
        raise AssertionError(f"null accepted but not listed: {path}")


OBJECT_PATHS = [p for p, v in walk(full_file()) if isinstance(v, dict)]
LIST_PATHS = [p for p, v in walk(full_file()) if isinstance(v, list)]


@pytest.mark.parametrize("path", OBJECT_PATHS, ids=["/".join(map(str, p)) or "top" for p in OBJECT_PATHS])
def test_every_object_has_exactly_its_keys(path):
    def at(f):
        target = f
        for key in path:
            target = target[key]
        return target
    f = full_file()
    at(f)["zz_extra"] = 1
    assert code_of(f) == "bad_shape", "extra key"
    for key in list(at(full_file())):
        f = full_file()
        del at(f)[key]
        assert code_of(f) == "bad_shape", key
    if path:
        for value in (7, "x", []):
            assert code_of(full_with(path, value)) == "bad_shape", value


def numbered(entry, n):
    """A copy of a list entry, given the n-th id of its own pattern (U01, QE-0001, C1, ...) if it has an id."""
    entry = copy.deepcopy(entry)
    if isinstance(entry, dict) and "id" in entry:
        prefix, digits = re.fullmatch(r"([A-Z]+-?)([0-9]+)", entry["id"]).groups()
        entry["id"] = prefix + str(n).zfill(len(digits))
    return entry


@pytest.mark.parametrize("path", LIST_PATHS, ids=["/".join(map(str, p)) for p in LIST_PATHS])
def test_every_list_is_checked_whole(path):
    # The container itself, the 50-entry limit, and every entry after the first one, on every list.
    first = full_file()
    for key in path:
        first = first[key]
    first = first[0]
    for value in (7, "x", {}):
        assert code_of(full_with(path, value)) == "bad_shape", value
    # 50 distinct valid entries load; 51 are refused by the limit alone (distinct ids, valid entries).
    fifty = full_with(path, [numbered(first, n) for n in range(1, 51)])
    assert parse_capa_file(copy.deepcopy(fifty)).json() == fifty
    assert code_of(full_with(path, [numbered(first, n) for n in range(1, 52)])) == "bad_value", "51 entries"
    # A wrong second entry, after a valid first one.
    if isinstance(first, str):
        seconds = [7, None, True]
    else:
        second = numbered(first, 2)
        seconds = [7, None, "x", [], dict(second, zz_extra=1)]
        seconds += [{k: v for k, v in second.items() if k != key} for key in second]
    for value in seconds:
        assert code_of(full_with(path, [first, value])) == "bad_shape", value


@pytest.mark.parametrize("name", ["problem_risk", "containment", "investigation", "action_plan", "implementation",
                                  "effectiveness"])
def test_revision_range_in_every_section(name):
    path = ("sections", name, "meta", "revision")
    for value in (1, 99):
        parse_capa_file(full_with(path, value))
    for value in (0, 100):
        assert code_of(full_with(path, value)) == "bad_value", value


@pytest.mark.parametrize("path", LIST_PATHS, ids=["/".join(map(str, p)) for p in LIST_PATHS])
def test_every_list_refuses_an_entry_of_the_wrong_type(path):
    first = full_file()
    for key in path:
        first = first[key]
    first = first[0]
    wrong = (7, None, True) if isinstance(first, str) else (7, None, "x", [])
    for value in wrong:
        assert code_of(full_with(path + (0,), value)) == "bad_shape", value


ID_LISTS = [("people",), ("events",), ("sections", "containment", "content", "actions"),
            ("sections", "investigation", "content", "hypotheses"),
            ("sections", "investigation", "content", "root_causes"),
            ("sections", "investigation", "content", "potential_causes"),
            ACTION_PLAN + ("actions",), ("sections", "effectiveness", "content", "checks")]


@pytest.mark.parametrize("path", ID_LISTS, ids=["/".join(p) for p in ID_LISTS])
def test_every_id_list_refuses_a_duplicate_id(path):
    f = full_file()
    target = f
    for key in path:
        target = target[key]
    target.append(copy.deepcopy(target[0]))
    assert code_of(f) == "duplicate_id"


# Amendment #5 (fifth /review, field sweep): every value of every closed list of *CAPA file schema*
# loads, so a value left out of the code's list (a valid file refused) fails a test.
CLOSED = [
    (("risk_class",), ("high", "medium", "low")),
    (("state",), ("CLOSURE_REVIEW",)),
    (("people", 0, "role"), ("QAM", "HOQ", "SECTION_AUTHOR")),
    (("events", 0, "source"), ("complaint", "ncr", "audit_finding", "maude_report", "trend_signal")),
    (("triage", "risk_class"), ("high", "medium", "low")),
    (("triage", "decision"), ("capa",)),
    (("sections", "investigation", "content", "method"), ("5_whys", "ishikawa", "both")),
    (("sections", "investigation", "content", "hypotheses", 0, "outcome"), ("confirmed", "ruled_out", "open")),
    (ACTION_PLAN + ("actions", 0, "type"), ("correction", "corrective", "preventive")),
    (ACTION_PLAN + ("actions", 0, "change_type"), ("none", "design", "process", "labeling", "document")),
    (ACTION_PLAN + ("actions", 0, "change_request", "status"), ("submitted", "approved", "rejected")),
    (ACTION_PLAN + ("cause_dispositions", 0, "disposition"), ("addressed", "no_action")),
    (("sections", "implementation", "content", "actions", 0, "status"), ("done", "open", "replaced")),
    (CHECK + ("result",), ("pass", "fail", "inconclusive")),
    (("extensions", 0, "section"), ("problem_risk", "containment", "investigation", "action_plan", "implementation",
                                    "effectiveness")),
]


@pytest.mark.parametrize("path, values", CLOSED, ids=["/".join(map(str, c[0])) for c in CLOSED])
def test_every_value_of_a_closed_list_loads(path, values):
    for value in values:
        f = full_with(path, value)
        got = parse_capa_file(copy.deepcopy(f)).json()
        for key in path:
            got = got[key]
        assert got == value, (path, value)


# Amendment #6 (critique of the whole-list sweep): every list is checked to its last entry. Three
# valid entries load; with a blank value in the third one (blank is a wrong value for every string
# value of an entry, optional ones and choices included) the file is refused.
@pytest.mark.parametrize("path", LIST_PATHS, ids=["/".join(map(str, p)) for p in LIST_PATHS])
def test_every_list_checks_its_last_entry(path):
    first = full_file()
    for key in path:
        first = first[key]
    first = first[0]
    three = [numbered(first, n) for n in (1, 2, 3)]
    assert parse_capa_file(copy.deepcopy(full_with(path, three))).json() is not None
    last = copy.deepcopy(three[2])
    if isinstance(last, str):
        last = "  "
    else:
        key = sorted(k for k, v in last.items() if isinstance(v, str))[0]
        last[key] = "  "
    assert code_of(full_with(path, three[:2] + [last])) == "bad_value", path


# Amendment #6, critique pass 2: every id list refuses a third entry whose id repeats the first one's.
@pytest.mark.parametrize("path", ID_LISTS, ids=["/".join(p) for p in ID_LISTS])
def test_every_id_list_refuses_a_third_id_repeating_the_first(path):
    first = full_file()
    for key in path:
        first = first[key]
    first = first[0]
    assert code_of(full_with(path, [numbered(first, 1), numbered(first, 2), numbered(first, 1)])) == "duplicate_id"


# Amendment #7 (pre-review sweep of a4349af): a schema version that sorts below "1" is refused (only
# one above was tested), and every id pattern is case-sensitive: its largest id in lower case is refused.
def test_a_schema_version_below_one_is_refused():
    assert code_of(mutated(put(("schema_version",), "0"))) == "bad_value"


@pytest.mark.parametrize("path, largest, over, template", ID_EDGES, ids=[e[1] for e in ID_EDGES])
def test_ids_in_lower_case_are_refused(path, largest, over, template):
    assert largest.lower() != largest
    assert code_of(mutated(with_id(path, largest.lower(), template))) == "bad_value"
