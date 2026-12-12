"""Key test (spec 2026-11-24-review-agent-dataset): eval cases are fictitious, traceable, labelled by catalogue code.

Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import hashlib
import json
from datetime import date

import pytest

from capa.review_gaps import load_gap_catalogue
from capa.warning_letters import LetterEntry, LetterList
from evals.review_dataset import (
    COMPANY_NAMES,
    DEVICE_TYPES,
    JOB_TITLES,
    ReviewDatasetError,
    agent_view,
    load_cases,
    load_items,
)

SNAP = "wl-20250301t101500z"
CHECKS = ["firm_identifiers_checked", "iso_text_checked", "personal_data_checked"]
ACME = LetterEntry(slug="acme-widgets-gmbh-700001-01032025", cms="700001", issue_date=date(2025, 1, 3),
                   firm_name="Acme Widgets GmbH", firm_aliases=("Acme Widgets", "Acme"),
                   item_numbers=(1, 2), kept_positions=(2,))
BOREAL = LetterEntry(slug="boreal-devices-inc-700002-02042025", cms="700002", issue_date=date(2025, 4, 2),
                     firm_name="Boreal Devices, Inc.", firm_aliases=("Boreal",),
                     item_numbers=(1,), kept_positions=(1,))
LETTERS = LetterList(version="1", sha256="a" * 64, entries=(ACME, BOREAL))

CATALOGUE = '''version = "1"

[[gap]]
code = "IN-2"
scope = "investigation"
sop = "7.5.3"
default_severity = "major"
critical_if_high = true
device_knowledge = true
title = "Root cause without supporting evidence"

[[gap]]
code = "AP-1"
scope = "action_plan"
sop = "7.6.1"
default_severity = "major"
critical_if_high = false
device_knowledge = false
title = "Action not traced to a cause"

[[gap]]
code = "IM-1"
scope = "implementation"
sop = "7.7.1"
default_severity = "major"
critical_if_high = false
device_knowledge = false
title = "Action done without evidence"

[[gap]]
code = "FL-3"
scope = "file"
sop = "7.9.3"
default_severity = "major"
critical_if_high = false
device_knowledge = false
title = "No communication record"
'''


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def sha(obj):
    return hashlib.sha256(canonical(obj).encode("utf-8")).hexdigest()


def item_record(item_id, entry, position, text):
    rec = {"item_id": item_id, "snapshot_id": SNAP, "extraction_version": "1", "slug": entry.slug,
           "position": position, "number": position, "references": ["21 CFR 820.100(a)"],
           "issue_date": entry.issue_date.isoformat(), "issuing_office": "Center for Devices and Radiological Health",
           "content_current_as_of": "2025-05-01", "text": text, "redaction_markers": [],
           "review": {"decision": "clear", "by": "PO", "date": "2026-11-25", "checks": list(CHECKS),
                      "redactions": [], "sha256": ""}}
    fields = {k: v for k, v in rec.items() if k != "review"}
    rec["review"]["sha256"] = sha({"fields": fields, "redactions": []})
    return rec


@pytest.fixture
def env(tmp_path):
    items_path = tmp_path / "items.jsonl"
    recs = [item_record("W01", ACME, 2, "2. Failure to establish CAPA procedures, as required by 21 CFR 820.100(a)."),
            item_record("W02", BOREAL, 1, "1. Failure to verify CAPA, as required by 21 CFR 820.100(a).")]
    items_path.write_text("".join(json.dumps(r) + "\n" for r in recs), encoding="utf-8")
    cat_path = tmp_path / "gaps.toml"
    cat_path.write_text(CATALOGUE, encoding="utf-8")
    return {"tmp": tmp_path, "items": load_items(items_path, LETTERS), "catalogue": load_gap_catalogue(cat_path)}


def meta():
    return {"revision": 1, "author": "U02", "approver": "U01", "approved_on": "2026-03-02"}


def capa_file(company="Alder Medical (fictitious)"):
    return {
        "schema_version": "1", "capa_id": "CAPA-0042", "company": company, "product": "Single-use infusion set",
        "risk_class": "medium", "state": "CLOSURE_REVIEW", "opened_on": "2026-01-10", "owner": "U02", "qam": "U01",
        "people": [{"id": "U01", "role": "QAM", "title": "Quality assurance manager"},
                   {"id": "U02", "role": "SECTION_AUTHOR", "title": "Process engineer"}],
        "events": [{"id": "QE-0007", "source": "complaint", "received_on": "2026-01-05",
                    "description": "Leak at the luer connector.", "complaint_record": "CMP-0031",
                    "mdr_record": "MDR-0009", "nc_record": None}],
        "triage": {"severity": 3, "occurrence": 2, "risk_class": "medium", "decision": "capa",
                   "rationale": "Repeat leak complaint.", "containment_decision": None,
                   "signed_by": "U01", "signed_on": "2026-01-08"},
        "sections": {
            "problem_risk": {"meta": meta(), "content": {"statement": "Two leak complaints for lot 2401.",
                                                         "severity": 3, "occurrence": 2, "risk_change_reason": None}},
            "containment": {"meta": meta(), "content": {"actions": [], "none_needed_reason": "Lot consumed.",
                                                        "evidence": ["Stock record SR-77"]}},
            "investigation": {"meta": meta(), "content": {
                "method": "5_whys", "hypotheses": [],
                "root_causes": [{"id": "RC1", "text": "Cure time below the validated minimum.", "evidence": []}],
                "potential_causes": [], "scope_extension": [], "root_cause_not_found": None}},
            "action_plan": {"meta": meta(), "content": {
                "actions": [{"id": "A1", "type": "corrective", "description": "Retrain operators.", "owner": "U02",
                             "due_on": "2026-02-15", "cause_ids": [], "impact": None, "change_type": "none",
                             "change_request": None, "field_action": None, "check_ids": []}],
                "cause_dispositions": [], "risk_file_update": {"needed": False, "reason": "Known hazard.", "record": None}}},
            "implementation": {"meta": meta(), "content": {"actions": []}},
            "effectiveness": {"meta": meta(), "content": {"checks": []}},
        },
        "extensions": [], "communication": {"informed": ["Production"], "informed_on": "2026-05-25"},
    }


# Seven distinct (code, location) pairs that all resolve in capa_file(); medium risk, so the
# rubric severity of each is its default, major.
SEVEN_GAPS = [("IN-2", "investigation", "major"), ("IN-2", "investigation/RC1", "major"),
              ("AP-1", "action_plan", "major"), ("AP-1", "action_plan/A1", "major"),
              ("IM-1", "implementation", "major"), ("FL-3", "file", "major"), ("FL-3", "file/QE-0007", "major")]


def seal(case):
    case["review"]["sha256"] = sha({"fields": {k: v for k, v in case.items() if k != "review"}})
    return case


def gap(code, location, severity, override=False):
    return {"code": code, "location": location, "severity": severity, "severity_override": override}


def case(case_id, kind, source, gaps, company="Alder Medical (fictitious)", device="infusion_pump"):
    group = "infusion_pump" if device == "infusion_pump" else "other"
    return seal({"case_id": case_id, "kind": kind, "device_group": group, "device_type": device, "source_item": source,
                 "capa_file": capa_file(company), "expected_gaps": [gap(*g) for g in gaps],
                 "review": {"decision": "clear", "by": "PO", "date": "2026-11-26", "checks": list(CHECKS),
                            "sha256": ""}})


def cases():
    # Medium risk: IN-2 rubric = major; AP-1 and FL-3 carry the PO's overrides.
    return [case("R01", "deficient", "W01", [("IN-2", "investigation/RC1", "major"),
                                              ("AP-1", "action_plan/A1", "critical", True)]),
            case("R02", "control", None, [], company="Birch Instruments (fictitious)", device="endoscope"),
            case("R03", "deficient", "W02", [("FL-3", "file", "minor", True)], company="Cedar Labs (fictitious)")]


def load(env, recs):
    path = env["tmp"] / "cases.jsonl"
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in recs), encoding="utf-8")
    return load_cases(env["items"], path, LETTERS, env["catalogue"])


def code_of(env, recs):
    with pytest.raises(ReviewDatasetError) as err:
        load(env, recs)
    return err.value.code


def changed(change, index=0, reseal=True):
    recs = cases()
    change(recs[index])
    if reseal:
        seal(recs[index])
    return recs


@pytest.mark.req("DATA-8")
def test_valid_cases_load(env):
    loaded = load(env, cases())
    assert [c.case_id for c in loaded] == ["R01", "R02", "R03"]
    first = loaded[0]
    assert first.kind == "deficient" and first.source_item == "W01"
    assert [(g.code, g.location, g.severity, g.severity_override) for g in first.expected_gaps] == [
        ("IN-2", "investigation/RC1", "major", False), ("AP-1", "action_plan/A1", "critical", True)]
    assert first.device_group == "infusion_pump" and loaded[1].device_group == "other"
    assert first.device_type == "infusion_pump" and loaded[1].device_type == "endoscope"
    assert first.capa_file.json() == capa_file()
    assert loaded[1].source_item is None and loaded[1].expected_gaps == ()
    with pytest.raises(TypeError):
        first.review["decision"] = "dropped"


@pytest.mark.req("DATA-6", "DATA-8")
def test_agent_view_is_only_the_capa_file(env):
    loaded = load(env, cases())
    for c, raw in zip(loaded, cases()):
        view = agent_view(c)
        assert isinstance(view, str)
        assert view == canonical(raw["capa_file"])
        assert json.loads(view) == raw["capa_file"]
        for leak in ("source_item", "expected_gaps", "W01", "W02", "IN-2", "AP-1", "FL-3", "sha256", "device_group",
                     "device_type", "infusion_pump", "endoscope", "severity_override", "investigation/RC1", "action_plan/A1",
                     "personal_data_checked", "deficient", "control", ACME.slug, ACME.cms):
            assert leak not in view, leak


def put_text(path, value):
    def change(c):
        target = c["capa_file"]
        *head, last = path
        for key in head:
            target = target[key]
        if isinstance(target[last], list):
            target[last] = target[last] + [value]
        else:
            target[last] = target[last] + " " + value
    return change


TRACES = [
    ("own firm name", ("product",), "Acme Widgets GmbH"),
    ("own alias, other case", ("events", 0, "description"), "ACME"),
    ("other letter's firm", ("sections", "investigation", "content", "root_causes", 0, "text"), "boreal devices, inc."),
    ("other letter's alias in a list", ("sections", "containment", "content", "evidence"), "Boreal memo"),
    ("slug", ("triage", "rationale"), ACME.slug),
    ("case number", ("sections", "problem_risk", "content", "statement"), "case 700002"),
    ("placeholder", ("sections", "action_plan", "content", "actions", 0, "description"), "[firm]"),
    ("letter URL", ("events", 0, "mdr_record"), "see www.FDA.gov/letter"),
    ("MARCS-CMS", ("communication", "informed"), "Marcs-CMS team"),
]


@pytest.mark.req("DATA-6")
@pytest.mark.parametrize("name, path, text", TRACES, ids=[t[0] for t in TRACES])
def test_firm_traces_refused(env, name, path, text):
    assert code_of(env, changed(put_text(path, text))) == "firm_trace"


@pytest.mark.req("DATA-6")
def test_firm_traces_in_company_and_inside_words(env):
    # A company outside the fixed list is refused before any trace check (critique pass 2, finding 6).
    assert code_of(env, changed(lambda c: c["capa_file"].update(company="Acme Medical (fictitious)"))) == "bad_value"
    # Substring match, as the spec fixes it: an alias inside a longer word is a trace too.
    recs = changed(put_text(("sections", "investigation", "content", "root_causes", 0, "text"), "Unboreal drift."))
    assert code_of(env, recs) == "firm_trace"


CASE_RULES = [
    ("company not marked fictitious", lambda c: c["capa_file"].update(company="Alder Medical"), "bad_value"),
    ("company only the mark", lambda c: c["capa_file"].update(company=" (fictitious)"), "bad_value"),
    ("capa file invalid", lambda c: c["capa_file"].update(state="CLOSED"), "bad_capa_file"),
    ("capa file not a dict", lambda c: c.update(capa_file=[]), "bad_capa_file"),
    ("unknown kind", lambda c: c.update(kind="seeded"), "bad_value"),
    ("deficient without gaps", lambda c: c.update(expected_gaps=[]), "bad_value"),
    ("deficient without source", lambda c: c.update(source_item=None), "bad_value"),
    ("more than six gaps", lambda c: c.update(expected_gaps=[gap(*g) for g in SEVEN_GAPS]), "bad_value"),
    ("duplicate code and location", lambda c: c.update(expected_gaps=[gap("IN-2", "investigation/RC1", "major"),
                                                                      gap("IN-2", "investigation/RC1", "critical", True)]), "bad_value"),
    ("gap missing location", lambda c: c["expected_gaps"][0].pop("location"), "bad_shape"),
    ("override not bool", lambda c: c["expected_gaps"][0].update(severity_override="no"), "bad_shape"),
    ("device group missing", lambda c: c.pop("device_group"), "bad_shape"),
    ("device group unknown", lambda c: c.update(device_group="pump"), "bad_value"),
    ("device type missing", lambda c: c.pop("device_type"), "bad_shape"),
    ("device type unknown", lambda c: c.update(device_type="pacemaker"), "bad_value"),
    ("pump group, other type", lambda c: c.update(device_type="implant"), "bad_value"),
    ("company not in the list", lambda c: c["capa_file"].update(company="Hemlock Medical (fictitious)"), "bad_value"),
    ("job title not in the list", lambda c: c["capa_file"]["people"][1].update(title="Jane Roe"), "bad_value"),
    ("unknown severity", lambda c: c["expected_gaps"][0].update(severity="high"), "bad_value"),
    ("gap extra key", lambda c: c["expected_gaps"][0].update(where="A1"), "bad_shape"),
    ("unknown gap code", lambda c: c["expected_gaps"][0].update(code="ZZ-9"), "unknown_gap"),
    ("unknown item", lambda c: c.update(source_item="W09"), "unknown_item"),
    ("missing key", lambda c: c.pop("kind"), "bad_shape"),
    ("kind unknown", lambda c: c.update(kind="bogus", source_item=None, expected_gaps=[]), "bad_value"),
    ("kind a number", lambda c: c.update(kind=5), "bad_shape"),
    ("kind a list", lambda c: c.update(kind=["deficient"]), "bad_shape"),
    ("kind null", lambda c: c.update(kind=None), "bad_shape"),
    ("kind a bool", lambda c: c.update(kind=True), "bad_shape"),
    ("kind an object", lambda c: c.update(kind={}), "bad_shape"),
    ("extra key", lambda c: c.update(slug=ACME.slug), "bad_shape"),
    ("review decision", lambda c: c["review"].update(decision="dropped"), "bad_review"),
    ("review role", lambda c: c["review"].update(by="Claude"), "bad_review"),
    ("review checks", lambda c: c["review"].update(checks=CHECKS[1:]), "bad_review"),
    ("review redactions", lambda c: c["review"].update(redactions=[]), "bad_review"),
]


@pytest.mark.req("DATA-8")
@pytest.mark.parametrize("name, change, code", CASE_RULES, ids=[r[0] for r in CASE_RULES])
def test_case_rules(env, name, change, code):
    assert code_of(env, changed(change)) == code


LOCATIONS_OK = ["investigation", "investigation/RC1"]


@pytest.mark.req("DATA-8")
def test_six_gaps_are_the_maximum(env):
    # Every one of the seven gaps resolves; six load, seven are refused (the limit, not a location).
    recs = changed(lambda c: c.update(expected_gaps=[gap(*g) for g in SEVEN_GAPS[:6]]))
    assert len(load(env, recs)[0].expected_gaps) == 6
    for g in SEVEN_GAPS:
        assert len(load(env, changed(lambda c: c.update(expected_gaps=[gap(*g)])))[0].expected_gaps) == 1, g
LOCATIONS_BAD = [
    "investigation/RC9",            # no such id
    "investigation/A1",             # an id of another section
    "action_plan/RC1",
    "investigation/",               # empty id
    "Investigation/RC1",
    "investigation/RC1/x",
    "file/RC1",
    "",
]


@pytest.mark.req("DATA-8")
def test_location_rules(env):
    for loc in LOCATIONS_OK:
        recs = changed(lambda c: c["expected_gaps"][0].update(location=loc))
        assert load(env, recs)[0].expected_gaps[0].location == loc
    recs = changed(lambda c: c["expected_gaps"].append(gap("IN-2", "investigation", "major")))
    assert len(load(env, recs)[0].expected_gaps) == 3  # same code, other location
    for loc in ("file", "file/QE-0007", "file/containment"):
        assert load(env, changed(lambda c: c["expected_gaps"][0].update(location=loc), 2))[2].expected_gaps[0].location == loc
    for loc in ("file/QE-9999", "file/closure", "containment"):
        assert code_of(env, changed(lambda c: c["expected_gaps"][0].update(location=loc), 2)) == "bad_value", loc
    for loc in LOCATIONS_BAD:
        assert code_of(env, changed(lambda c: c["expected_gaps"][0].update(location=loc))) == "bad_value", loc
    def impl(location):
        def change(c):
            c["capa_file"]["sections"]["implementation"]["content"]["actions"].append(
                {"action_id": "A1", "status": "done", "completed_on": None, "evidence": []})
            c["expected_gaps"].append(gap("IM-1", location, "major"))
        return changed(change)
    assert load(env, impl("implementation/A1"))[0].expected_gaps[2].location == "implementation/A1"
    assert code_of(env, impl("implementation/A2")) == "bad_value"


@pytest.mark.req("DATA-8")
def test_severity_follows_the_rubric(env):
    # Medium risk: rubric = default. A different severity needs the override; an override must differ.
    assert code_of(env, changed(lambda c: c["expected_gaps"][0].update(severity="critical"))) == "bad_value"
    assert code_of(env, changed(lambda c: c["expected_gaps"][1].update(severity_override=False))) == "bad_value"
    assert code_of(env, changed(lambda c: c["expected_gaps"][0].update(severity_override=True))) == "bad_value"
    # High risk: IN-2 is critical_if_high, so its rubric severity becomes critical; AP-1's stays major.
    def high(c, severity, override=False):
        c["capa_file"]["risk_class"] = "high"
        c["expected_gaps"][0].update(severity=severity, severity_override=override)
    assert load(env, changed(lambda c: high(c, "critical")))[0].expected_gaps[0].severity == "critical"
    assert code_of(env, changed(lambda c: high(c, "major"))) == "bad_value"
    assert load(env, changed(lambda c: high(c, "major", True)))[0].expected_gaps[0].severity_override is True
    assert load(env, changed(lambda c: high(c, "critical") or c["expected_gaps"][1].update(
        severity="major", severity_override=False)))[0].expected_gaps[1].severity == "major"


@pytest.mark.req("DATA-8")
def test_control_rules(env):
    assert code_of(env, changed(lambda c: c.update(expected_gaps=[gap("FL-3", "file", "major")]), 1)) == "bad_value"
    assert code_of(env, changed(lambda c: c.update(source_item="W02"), 1)) in ("bad_value", "duplicate_source")
    recs = cases()
    recs[2]["source_item"] = None
    recs[2]["kind"] = "control"
    recs[2]["expected_gaps"] = []
    recs[1]["source_item"] = "W02"
    assert code_of(env, [recs[0], seal(recs[1]), seal(recs[2])]) == "bad_value"


@pytest.mark.req("DATA-8")
def test_controlled_lists(env):
    assert len(COMPANY_NAMES) == 30 and len(set(COMPANY_NAMES)) == 30
    assert all(n.endswith(" (fictitious)") for n in COMPANY_NAMES)
    assert {"Alder Medical (fictitious)", "Birch Instruments (fictitious)", "Cedar Labs (fictitious)"} <= set(COMPANY_NAMES)
    assert {"Quality assurance manager", "Process engineer", "Head of quality"} <= set(JOB_TITLES)
    assert len(tuple(DEVICE_TYPES)) == 10 and DEVICE_TYPES[0] == "infusion_pump" and "other" in DEVICE_TYPES
    # The other group may not use the pump type; a company is used by one case only.
    assert code_of(env, changed(lambda c: c.update(device_type="infusion_pump"), 1)) == "bad_value"
    assert code_of(env, changed(lambda c: c.update(device_group="others"), 1)) == "bad_value"
    assert code_of(env, changed(lambda c: c["capa_file"].update(company="Alder Medical (fictitious)"), 2)) == "bad_value"


@pytest.mark.req("DATA-8")
def test_device_knowledge_codes_only_on_pumps(env):
    def other(c, gaps):
        c.update(device_group="other", device_type="dialysis")
        c["expected_gaps"] = gaps
    # R03 on another device: a structural code is fine, a device-knowledge code is refused.
    assert load(env, changed(lambda c: other(c, [gap("FL-3", "file", "minor", True)]), 2))[2].device_type == "dialysis"
    assert code_of(env, changed(lambda c: other(c, [gap("FL-3", "file", "minor", True),
                                                    gap("IN-2", "investigation/RC1", "major")]), 2)) == "bad_value"
    assert code_of(env, changed(lambda c: other(c, [gap("IN-2", "investigation", "major")]), 2)) == "bad_value"


@pytest.mark.req("DATA-8")
def test_every_device_knowledge_code_refused_on_other_devices(env):
    shipped = load_gap_catalogue()
    codes = [c for c, g in shipped.gaps.items() if g.device_knowledge]
    assert len(codes) >= 6
    for code in codes:
        g = shipped.gaps[code]
        def set_gap(c, group, device):
            c.update(device_group=group, device_type=device)
            c["expected_gaps"] = [gap(code, g.scope, g.default_severity)]
        pump = changed(lambda c: set_gap(c, "infusion_pump", "infusion_pump"), 2)
        path = env["tmp"] / "cases.jsonl"
        path.write_text("".join(json.dumps(r) + "\n" for r in pump), encoding="utf-8")
        assert load_cases(env["items"], path, LETTERS, shipped)[2].expected_gaps[0].code == code
        path.write_text("".join(json.dumps(r) + "\n" for r in changed(lambda c: set_gap(c, "other", "implant"), 2)),
                        encoding="utf-8")
        with pytest.raises(ReviewDatasetError) as err:
            load_cases(env["items"], path, LETTERS, shipped)
        assert err.value.code == "bad_value", code


@pytest.mark.req("DATA-8")
def test_one_case_per_item_and_consecutive_ids(env):
    assert code_of(env, changed(lambda c: c.update(source_item="W01"), 2)) == "duplicate_source"
    recs = cases()
    recs[2]["case_id"] = "R04"
    assert code_of(env, [recs[0], recs[1], seal(recs[2])]) == "bad_sequence"
    recs = cases()
    recs[0]["case_id"], recs[1]["case_id"] = "R02", "R01"
    assert code_of(env, [seal(recs[0]), seal(recs[1]), recs[2]]) == "bad_sequence"
    recs = cases()
    recs[0]["case_id"] = "R1"
    assert code_of(env, [seal(recs[0]), recs[1], recs[2]]) in ("bad_value", "bad_sequence")


@pytest.mark.req("DATA-8")
def test_sha256_binds_the_case_and_its_labels(env):
    for change in (
        lambda c: c["expected_gaps"][1].update(location="action_plan"),
        lambda c: c["expected_gaps"].pop(),
        lambda c: c["capa_file"]["sections"]["problem_risk"]["content"].update(statement="Three leak complaints."),
        lambda c: c["capa_file"].update(product="Infusion set"),
        lambda c: c.update(source_item="W02") or c.update(case_id="R01"),
    ):
        recs = cases()[:2]
        change(recs[0])
        assert code_of(env, recs) == "review_mismatch"
    recs = cases()
    recs[0]["review"]["sha256"] = "f" * 64
    assert code_of(env, recs) == "review_mismatch"


@pytest.mark.req("DATA-8")
def test_file_shape_rules(env):
    for text in ("", "\n", "{}\n", "not json\n", json.dumps(cases()[0])):
        path = env["tmp"] / "cases.jsonl"
        path.write_text(text, encoding="utf-8")
        with pytest.raises(ReviewDatasetError) as err:
            load_cases(env["items"], path, LETTERS, env["catalogue"])
        assert err.value.code == "bad_shape", repr(text)


@pytest.mark.req("DATA-8")
def test_line_rules_at_their_edge(env):
    # One case is a valid file; the largest case id passes the record check (only the sequence
    # then refuses it); one digit more or fewer is refused; a line ends with "\n" only.
    assert [c.case_id for c in load(env, cases()[:1])] == ["R01"]
    recs = cases()[:1]
    recs[0]["case_id"] = "R99"
    assert code_of(env, [seal(recs[0])]) == "bad_sequence"
    assert code_of(env, changed(lambda c: c.update(case_id="R100"), 1)) == "bad_value"
    assert code_of(env, changed(lambda c: c.update(case_id="R2"), 1)) == "bad_value"
    path = env["tmp"] / "cases.jsonl"
    path.write_text("".join(json.dumps(r) + "\r\n" for r in cases()), encoding="utf-8")
    with pytest.raises(ReviewDatasetError) as err:
        load_cases(env["items"], path, LETTERS, env["catalogue"])
    assert err.value.code == "bad_shape"


# Amendment #4 (2026-11-28, mutation sweep of the fourth /review): wrong JSON types give their code
# (never a crash), the controlled lists, severities and locations hold on their own, and every
# listed firm name and slug is a trace.
TYPE_RULES = [
    ("device group a number", 0, lambda c: c.update(device_group=5), "bad_shape"),
    ("device group null", 0, lambda c: c.update(device_group=None), "bad_shape"),
    ("device type a number", 0, lambda c: c.update(device_type=5), "bad_shape"),
    ("device type a list", 1, lambda c: c.update(device_type=["endoscope"]), "bad_shape"),
    ("other group, unknown type", 1, lambda c: c.update(device_type="pacemaker"), "bad_value"),
    ("source a number", 0, lambda c: c.update(source_item=1), "bad_shape"),
    ("source a list", 0, lambda c: c.update(source_item=["W01"]), "bad_shape"),
    ("source a bool", 0, lambda c: c.update(source_item=True), "bad_shape"),
    ("gaps not a list", 0, lambda c: c.update(expected_gaps="IN-2"), "bad_shape"),
    ("gaps null", 0, lambda c: c.update(expected_gaps=None), "bad_shape"),
    ("gaps an object", 0, lambda c: c.update(expected_gaps={}), "bad_shape"),
    ("gap a number", 0, lambda c: c["expected_gaps"].__setitem__(0, 7), "bad_shape"),
    ("gap a list", 0, lambda c: c["expected_gaps"].__setitem__(0, []), "bad_shape"),
    ("gap code a number", 0, lambda c: c["expected_gaps"][0].update(code=2), "bad_shape"),
    ("gap code null", 0, lambda c: c["expected_gaps"][0].update(code=None), "bad_shape"),
    ("location a number", 0, lambda c: c["expected_gaps"][0].update(location=1), "bad_shape"),
    ("location null", 0, lambda c: c["expected_gaps"][0].update(location=None), "bad_shape"),
    ("severity a number", 0, lambda c: c["expected_gaps"][0].update(severity=2), "bad_shape"),
    ("severity null", 0, lambda c: c["expected_gaps"][0].update(severity=None), "bad_shape"),
    ("second gap a number", 0, lambda c: c["expected_gaps"].__setitem__(1, 7), "bad_shape"),
    ("second gap code a number", 0, lambda c: c["expected_gaps"][1].update(code=2), "bad_shape"),
    ("second gap location a number", 0, lambda c: c["expected_gaps"][1].update(location=1), "bad_shape"),
    ("second gap severity null", 0, lambda c: c["expected_gaps"][1].update(severity=None), "bad_shape"),
    ("second gap override not bool", 0, lambda c: c["expected_gaps"][1].update(severity_override="yes"), "bad_shape"),
    ("unknown severity with the override", 0, lambda c: c["expected_gaps"][1].update(severity="high"), "bad_value"),
    ("unknown severity with the override (minor case)", 2, lambda c: c["expected_gaps"][0].update(severity="low"),
     "bad_value"),
]


@pytest.mark.req("DATA-8")
@pytest.mark.parametrize("name, index, change, code", TYPE_RULES, ids=[r[0] for r in TYPE_RULES])
def test_case_types_and_values(env, name, index, change, code):
    assert code_of(env, changed(change, index)) == code


@pytest.mark.req("DATA-8")
def test_review_record_types(env):
    # Anything wrong inside review is bad_review, never a crash; the sha256 is checked as given.
    for review in ([], 7, None, "clear"):
        recs = cases()
        recs[0]["review"] = review
        assert code_of(env, recs) == "bad_review", review
    for value in (7, None, ["0" * 64]):
        recs = cases()
        recs[0]["review"]["sha256"] = value
        assert code_of(env, recs) == "bad_review", value
    assert code_of(env, changed(lambda c: c["review"].update(date=20261126))) == "bad_review"


@pytest.mark.req("DATA-8")
def test_lines_hold_objects_and_end_with_a_newline(env):
    good = "".join(json.dumps(r) + "\n" for r in cases())
    for text in (good + "7\n", good + "null\n", good + '"R04"\n', good.rstrip("\n") + " "):
        path = env["tmp"] / "cases.jsonl"
        path.write_text(text, encoding="utf-8")
        with pytest.raises(ReviewDatasetError) as err:
            load_cases(env["items"], path, LETTERS, env["catalogue"])
        assert err.value.code == "bad_shape", repr(text[-12:])
    path = env["tmp"] / "cases.jsonl"
    path.write_bytes(good.encode("utf-8") + b"\xff\n")  # not UTF-8
    with pytest.raises(ReviewDatasetError) as err:
        load_cases(env["items"], path, LETTERS, env["catalogue"])
    assert err.value.code == "bad_shape"


@pytest.mark.req("DATA-8")
def test_location_in_a_section_without_ids(env):
    # problem_risk has no id list: only the bare scope is a location there (shipped catalogue, PR-1).
    shipped = load_gap_catalogue()
    def with_location(location):
        recs = changed(lambda c: c["expected_gaps"].__setitem__(0, gap("PR-1", location, "major")))
        path = env["tmp"] / "cases.jsonl"
        path.write_text("".join(json.dumps(r) + "\n" for r in recs), encoding="utf-8")
        return path
    assert load_cases(env["items"], with_location("problem_risk"), LETTERS, shipped)[0].expected_gaps[0].code == "PR-1"
    for location in ("problem_risk/X1", "problem_risk/RC1", "problem_risk/statement"):
        with pytest.raises(ReviewDatasetError) as err:
            load_cases(env["items"], with_location(location), LETTERS, shipped)
        assert err.value.code == "bad_value", location


# A letter whose slug and firm name hold none of its aliases: the rule names every firm name and slug.
ZETA = LetterEntry(slug="zeta-holdings-ltd-700003-05052025", cms="700003", issue_date=date(2025, 5, 5),
                   firm_name="Northwind Medical Corp", firm_aliases=("NMC",), item_numbers=(1,), kept_positions=(1,))
LETTERS_Z = LetterList(version="1", sha256="b" * 64, entries=(ACME, BOREAL, ZETA))


@pytest.mark.req("DATA-6")
@pytest.mark.parametrize("text", ["Northwind Medical Corp", "NORTHWIND MEDICAL CORP", "zeta-holdings-ltd-700003-05052025",
                                  "case 700003"])
def test_every_listed_name_and_slug_is_a_trace(env, text):
    path = env["tmp"] / "cases.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in cases()), encoding="utf-8")
    assert len(load_cases(env["items"], path, LETTERS_Z, env["catalogue"])) == 3
    recs = changed(put_text(("sections", "problem_risk", "content", "statement"), text))
    path.write_text("".join(json.dumps(r) + "\n" for r in recs), encoding="utf-8")
    with pytest.raises(ReviewDatasetError) as err:
        load_cases(env["items"], path, LETTERS_Z, env["catalogue"])
    assert err.value.code == "firm_trace", text


# Amendment #6 (critique of the whole-list sweep): the gaps and the people of a case are checked to
# the last entry.
@pytest.mark.req("DATA-8")
def test_the_last_gap_and_the_last_person_are_checked(env):
    def third_gap_unknown(c):
        c["expected_gaps"].append(gap("ZZ-9", "investigation", "major"))
    assert code_of(env, changed(third_gap_unknown)) == "unknown_gap"

    def third_person(title):
        def change(c):
            c["capa_file"]["people"].append({"id": "U03", "role": "SECTION_AUTHOR", "title": title})
        return change
    load(env, changed(third_person("Design engineer")))
    assert code_of(env, changed(third_person("Chief wizard"))) == "bad_value"


# Amendment #6, critique pass 2 and the prefix sweep (each collection the code walks cut to its first
# two entries): a firm trace in the third entry of a list, a location naming the third entry of
# every id list, and a third gap that repeats the first one's code and location.
@pytest.mark.req("DATA-6")
def test_a_trace_in_the_third_entry_of_a_list_is_refused(env):
    def evidence(c):
        c["capa_file"]["sections"]["containment"]["content"]["evidence"] = ["Stock record SR-77", "Memo M-2", "Boreal memo"]
    def third_action(c):
        c["capa_file"]["sections"]["action_plan"]["content"]["actions"] += [
            dict(c["capa_file"]["sections"]["action_plan"]["content"]["actions"][0], id="A2"),
            dict(c["capa_file"]["sections"]["action_plan"]["content"]["actions"][0], id="A3", description="Call [FIRM].")]
    for change in (evidence, third_action):
        assert code_of(env, changed(change)) == "firm_trace", change.__name__


def three(entry, key="id"):
    # Three copies of a list entry, numbered 1 to 3 in `key`.
    prefix = entry[key].rstrip("0123456789")
    width = len(entry[key]) - len(prefix)
    return [dict(entry, **{key: prefix + str(n).zfill(width)}) for n in (1, 2, 3)]


ACTION = {"id": "A1", "type": "corrective", "description": "Retrain operators.", "owner": "U02", "due_on": None,
          "cause_ids": [], "impact": None, "change_type": None, "change_request": None, "field_action": None, "check_ids": []}
CHECK = {"id": "E1", "action_ids": [], "metric": None, "baseline": None, "target": None, "data_source": None,
         "window_start": None, "window_end": None, "result": None, "data": None, "decided_on": None}
# Per id list: the shipped catalogue code with that scope, the list's path in the CAPA file, three
# entries, and the location of the third one.
THIRD_LOCATIONS = [
    ("FL-2", ("events",), three({"id": "QE-0001", "source": "complaint", "received_on": "2026-01-05", "description": "Leak.",
                                 "complaint_record": None, "mdr_record": None, "nc_record": None}), "file/QE-0003"),
    ("CT-5", ("sections", "containment", "content", "actions"),
     three({"id": "C1", "description": "Hold lot 2401.", "owner": None, "done_on": None, "result": None}), "containment/C3"),
    ("IN-4", ("sections", "investigation", "content", "hypotheses"),
     three({"id": "H1", "text": "Cure time.", "verification": None, "outcome": None, "evidence": []}), "investigation/H3"),
    ("IN-4", ("sections", "investigation", "content", "root_causes"),
     three({"id": "RC1", "text": "Cure time.", "evidence": []}), "investigation/RC3"),
    ("IN-4", ("sections", "investigation", "content", "potential_causes"),
     three({"id": "PC1", "text": "Resin lot.", "evidence": []}), "investigation/PC3"),
    ("AP-1", ("sections", "action_plan", "content", "actions"), three(ACTION), "action_plan/A3"),
    ("IM-1", ("sections", "implementation", "content", "actions"),
     three({"action_id": "A1", "status": "done", "completed_on": None, "evidence": []}, "action_id"), "implementation/A3"),
    ("EF-1", ("sections", "effectiveness", "content", "checks"), three(CHECK), "effectiveness/E3"),
]


@pytest.mark.req("DATA-8")
@pytest.mark.parametrize("code, path, entries, location", THIRD_LOCATIONS, ids=[t[3] for t in THIRD_LOCATIONS])
def test_a_location_may_name_the_third_entry_of_every_id_list(env, code, path, entries, location):
    shipped = load_gap_catalogue()
    def at(location):
        def change(c):
            target = c["capa_file"]
            for key in path[:-1]:
                target = target[key]
            target[path[-1]] = [dict(entry) for entry in entries]
            c["expected_gaps"] = [gap(code, location, "major")]
        recs = changed(change)
        path_ = env["tmp"] / "cases.jsonl"
        path_.write_text("".join(json.dumps(r) + "\n" for r in recs), encoding="utf-8")
        return load_cases(env["items"], path_, LETTERS, shipped)
    assert at(location)[0].expected_gaps[0].location == location
    with pytest.raises(ReviewDatasetError) as err:
        at(location[:-1] + "4")  # a fourth entry, which the file does not hold
    assert err.value.code == "bad_value"


@pytest.mark.req("DATA-8")
def test_a_third_gap_repeating_the_first_is_refused(env):
    # R01's two gaps, then the first one again (same code and location; the severity alone may differ).
    for severity, override in (("major", False), ("critical", True)):
        recs = changed(lambda c: c["expected_gaps"].append(gap("IN-2", "investigation/RC1", severity, override)))
        assert code_of(env, recs) == "bad_value", severity


# Amendment #7 (pre-review sweep of a4349af): rules tested on one side only. Each record is checked in
# full before the file-level rules, so a case id in lower case is a bad value, not a sequence error;
# case ids below the sequence are refused like ids above it; a location in a scope that sorts after
# the gap's own scope, or naming an id that sorts before an existing one, is refused; and gaps with
# different codes may share a location.
@pytest.mark.req("DATA-8")
def test_a_case_id_in_lower_case_is_a_bad_value(env):
    recs = cases()
    recs[0]["case_id"] = "r01"
    assert code_of(env, [seal(recs[0]), recs[1], recs[2]]) == "bad_value"


@pytest.mark.req("DATA-8")
def test_case_ids_below_the_sequence_are_refused(env):
    # Every id one below its place; and the first two right, the third repeating the second.
    for ids in (("R00", "R01", "R02"), ("R01", "R02", "R02")):
        recs = cases()
        for rec, case_id in zip(recs, ids):
            rec["case_id"] = case_id
            seal(rec)
        assert code_of(env, recs) == "bad_sequence", ids


@pytest.mark.req("DATA-8")
def test_a_location_in_a_later_scope_or_at_a_lower_id_is_refused(env):
    # R01's first gap is IN-2 (scope investigation): a scope that sorts after it, bare or with an id of
    # the investigation section, and an id below RC1. R01's second gap (AP-1 at action_plan/A1) and
    # R03's gap (FL-3, scope file, event QE-0007): an id below the only one of its list.
    for loc in ("problem_risk", "problem_risk/RC1", "investigation/RC0"):
        assert code_of(env, changed(lambda c: c["expected_gaps"][0].update(location=loc))) == "bad_value", loc
    assert code_of(env, changed(lambda c: c["expected_gaps"][1].update(location="action_plan/A0"))) == "bad_value"
    assert code_of(env, changed(lambda c: c["expected_gaps"][0].update(location="file/QE-0006"), 2)) == "bad_value"


@pytest.mark.req("DATA-8")
def test_gaps_with_different_codes_may_share_a_location(env):
    # Three investigation codes of the shipped catalogue, all at investigation/RC1 (medium risk, so
    # each at its default severity): the pair (code, location) is unique, the location alone need not be.
    shipped = load_gap_catalogue()
    codes = [code for code, g in shipped.gaps.items() if g.scope == "investigation"][:3]
    assert len(codes) == 3
    recs = changed(lambda c: c.update(expected_gaps=[gap(code, "investigation/RC1", shipped.gaps[code].default_severity)
                                                     for code in codes]))
    path = env["tmp"] / "cases.jsonl"
    path.write_text("".join(json.dumps(r) + "\n" for r in recs), encoding="utf-8")
    loaded = load_cases(env["items"], path, LETTERS, shipped)
    assert [(g.code, g.location) for g in loaded[0].expected_gaps] == [(code, "investigation/RC1") for code in codes]
