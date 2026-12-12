"""Key tests: section forms turn CAPA file content into form values and back (streamlit-ui spec, Change step 3).

Cases: every section of every review-dataset CAPA file (26 files, written to the CAPA file schema
v1 and checked by it) and the S1 story drafts.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from capa import capa_file
from capa.model import Section
from ui.forms import FIELDS, SECTION_CHECKS, FormError, check_content, content_to_form, empty_content, form_to_content

REPO = Path(__file__).resolve().parents[2]
PEOPLE = {"U01", "U02", "U03", "U04", "U05", "U06", "U07", "U08", "U09"}
NAN = float("nan")


def dataset_sections() -> list[tuple[str, Section, dict]]:
    cases = []
    for line in (REPO / "evals" / "review" / "cases-v1.jsonl").read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        for name, value in record["capa_file"]["sections"].items():
            cases.append((record["case_id"], Section(name), value["content"]))
    s1 = json.loads((REPO / "demo" / "stories" / "S1.json").read_text(encoding="utf-8"))
    cases.extend(("S1", Section(name), content) for name, content in s1["drafts"].items())
    return cases


def round_trip_allowed(section: Section, content: dict) -> bool:
    """The spec's exclusions: texts in a list that are empty, multi-line or padded; empty nested objects."""
    def walk(fields, value):
        for name, kind in fields.items():
            item = value[name]
            if kind == "texts" and any(t == "" or "\n" in t or t != t.strip() for t in item):
                return False
            if isinstance(kind, tuple) and kind[0] == "table" and not all(walk(kind[1], row) for row in item):
                return False
            if isinstance(kind, tuple) and kind[0] == "object" and item is not None:
                if kind[2] and all(v in (None, "", []) for v in item.values()):
                    return False
                if not walk(kind[1], item):
                    return False
        return True
    return walk(FIELDS[section.value], content)


CASES = dataset_sections()


@pytest.mark.req("ISO-4.2.5", "CA-r")
def test_the_cases_cover_every_section_and_every_kind():
    assert len(CASES) == 27 * 6
    allowed = [c for c in CASES if round_trip_allowed(c[1], c[2])]
    assert len(allowed) >= 150
    assert {section for _, section, _ in allowed} == set(Section)
    seen = set()

    def kinds(fields, value):
        for name, kind in fields.items():
            item = value[name]
            label = kind if isinstance(kind, str) else kind[0]
            seen.add((label, item is None or item == [] or item == ""))
            if isinstance(kind, tuple) and kind[0] == "table":
                for row in item:
                    kinds(kind[1], row)
            if isinstance(kind, tuple) and kind[0] == "object" and item is not None:
                kinds(kind[1], item)

    for _, section, content in allowed:
        kinds(FIELDS[section.value], content)
    for label in ("text", "ntext", "date", "int15", "yesno", "choice", "person", "texts", "table", "object"):
        assert (label, False) in seen, label
    for label in ("ntext", "date", "yesno", "person", "texts", "table", "object"):
        assert (label, True) in seen, label


@pytest.mark.req("ISO-4.2.5", "CA-r")
def test_round_trip_of_empty_choices_and_people():
    # The dataset has no empty choice: every nullable choice and person, empty, in a later row.
    investigation = {"method": None, "hypotheses": [
        {"id": "H1", "text": "T", "verification": "V", "outcome": "open", "evidence": ["e"]},
        {"id": "H2", "text": "U", "verification": None, "outcome": None, "evidence": []}],
        "root_causes": [], "potential_causes": [], "scope_extension": [], "root_cause_not_found": {
            "steps": "S", "probable_cause_ids": ["H2"], "approved_by": None}}
    plan = {"actions": [
        {"id": "A1", "type": "correction", "description": "D", "owner": "U02", "due_on": None, "cause_ids": [],
         "impact": None, "change_type": "none", "change_request": None, "field_action": None, "check_ids": []},
        {"id": "A2", "type": "preventive", "description": "E", "owner": None, "due_on": None, "cause_ids": [],
         "impact": {"adverse": None, "reason": "R", "evidence": []}, "change_type": None,
         "change_request": {"ref": "CHG-9", "status": None, "vv_result": None}, "field_action": None, "check_ids": []}],
        "cause_dispositions": [], "risk_file_update": {"needed": None, "reason": None, "record": None}}
    effectiveness = {"checks": [{"id": "E1", "action_ids": ["A1"], "metric": None, "baseline": None, "target": None,
                                 "data_source": None, "window_start": None, "window_end": None, "result": None,
                                 "data": None, "decided_on": None}]}
    for section, content in ((Section.INVESTIGATION, investigation), (Section.ACTION_PLAN, plan),
                             (Section.EFFECTIVENESS, effectiveness)):
        check_content(section, content, PEOPLE)
        assert form_to_content(section, content_to_form(section, content)) == content


@pytest.mark.req("ISO-4.2.5", "CA-r")
@pytest.mark.parametrize("case_id,section,content", CASES, ids=[f"{c[0]}-{c[1].value}" for c in CASES])
def test_round_trip_keeps_every_field(case_id, section, content):
    check_content(section, content, PEOPLE)
    if not round_trip_allowed(section, content):
        pytest.skip("outside the round-trip rule")
    form = content_to_form(section, json.loads(json.dumps(content)))
    assert json.loads(json.dumps(form)) == form
    assert form_to_content(section, form) == content


@pytest.mark.req("CA-r")
def test_fields_match_the_schema_of_each_section():
    s1 = json.loads((REPO / "demo" / "stories" / "S1.json").read_text(encoding="utf-8"))["drafts"]
    assert list(FIELDS) == [s.value for s in Section]

    def keys(fields, value):
        assert set(fields) == set(value)
        for name, kind in fields.items():
            if isinstance(kind, tuple) and kind[0] == "table" and value[name]:
                keys(kind[1], value[name][0])
            if isinstance(kind, tuple) and kind[0] == "object" and value[name] is not None:
                keys(kind[1], value[name])

    for section in Section:
        keys(FIELDS[section.value], s1[section.value])


@pytest.mark.req("CA-r")
def test_form_values_by_kind():
    s1 = json.loads((REPO / "demo" / "stories" / "S1.json").read_text(encoding="utf-8"))["drafts"]
    form = content_to_form(Section.INVESTIGATION, s1["investigation"])
    assert form["method"] == "5_whys"
    assert form["hypotheses"][1]["evidence"] == s1["investigation"]["hypotheses"][1]["evidence"][0]
    assert form["hypotheses"][0]["outcome"] == "ruled_out" and form["hypotheses"][0]["id"] == "H1"
    assert form["scope_extension"][0]["affected"] is False and form["scope_extension"][1]["affected"] is True
    assert form["root_cause_not_found.steps"] == "" and form["root_cause_not_found.probable_cause_ids"] == ""
    assert form["root_cause_not_found.approved_by"] is None
    assert "root_cause_not_found" not in form
    plan = content_to_form(Section.ACTION_PLAN, s1["action_plan"])
    first, second = plan["actions"][0], plan["actions"][1]
    assert first["field_action.ref"] == "FA-2026-03" and first["change_request.ref"] == ""
    assert first["change_request.status"] is None and first["change_request.vv_result"] == ""
    assert second["change_request.status"] == "approved" and second["field_action.part806_decision"] == ""
    assert second["impact.evidence"] == "Impact review IR-0112-2" and second["check_ids"] == "E1"
    assert first["check_ids"] == "" and first["cause_ids"] == "RC1"
    assert plan["risk_file_update.needed"] is True and "risk_file_update" not in plan
    problem = content_to_form(Section.PROBLEM_RISK, {"statement": "S", "severity": None, "occurrence": 4, "risk_change_reason": None})
    assert problem == {"statement": "S", "severity": None, "occurrence": 4, "risk_change_reason": ""}
    containment = content_to_form(Section.CONTAINMENT, s1["containment"])
    assert containment["evidence"] == "\n".join(s1["containment"]["evidence"])
    assert containment["none_needed_reason"] == "" and containment["actions"][1]["owner"] == "U02"


@pytest.mark.req("CA-r")
def test_form_to_content_reads_editor_cells():
    content = form_to_content(Section.PROBLEM_RISK, {"statement": "S", "severity": 3.0, "occurrence": NAN, "risk_change_reason": NAN})
    assert content == {"statement": "S", "severity": 3, "occurrence": None, "risk_change_reason": None}
    assert type(content["severity"]) is int
    rows = [{"id": "C1", "description": "D", "owner": NAN, "done_on": NAN, "result": None},
            {"id": "C2", "description": "E", "owner": "U04", "done_on": "2026-06-04", "result": "R"}]
    content = form_to_content(Section.CONTAINMENT, {"actions": rows, "none_needed_reason": None, "evidence": "a\n\n  b  \n"})
    assert content == {"actions": [{"id": "C1", "description": "D", "owner": None, "done_on": None, "result": None},
                                   {"id": "C2", "description": "E", "owner": "U04", "done_on": "2026-06-04", "result": "R"}],
                       "none_needed_reason": None, "evidence": ["a", "b"]}
    action = {"id": "A1", "type": "corrective", "description": "D", "owner": None, "due_on": "", "cause_ids": "RC1\nPC1",
              "impact.adverse": NAN, "impact.reason": NAN, "impact.evidence": NAN,
              "change_type": None, "change_request.ref": "CHG-1", "change_request.status": NAN,
              "change_request.vv_result": "", "field_action.ref": "", "field_action.part806_decision": None, "check_ids": ""}
    form = {"actions": [action], "cause_dispositions": [], "risk_file_update.needed": NAN,
            "risk_file_update.reason": "", "risk_file_update.record": None}
    assert form_to_content(Section.ACTION_PLAN, form) == {
        "actions": [{"id": "A1", "type": "corrective", "description": "D", "owner": None, "due_on": None,
                     "cause_ids": ["RC1", "PC1"], "impact": None, "change_type": None,
                     "change_request": {"ref": "CHG-1", "status": None, "vv_result": None}, "field_action": None,
                     "check_ids": []}],
        "cause_dispositions": [], "risk_file_update": {"needed": None, "reason": None, "record": None}}
    investigation = form_to_content(Section.INVESTIGATION, {
        "method": None, "hypotheses": [], "root_causes": [], "potential_causes": [], "scope_extension": [],
        "root_cause_not_found.steps": "Tried three tests", "root_cause_not_found.probable_cause_ids": "H2",
        "root_cause_not_found.approved_by": NAN})
    assert investigation["root_cause_not_found"] == {"steps": "Tried three tests", "probable_cause_ids": ["H2"], "approved_by": None}


@pytest.mark.req("CA-r")
def test_empty_content_of_each_section():
    assert empty_content(Section.PROBLEM_RISK) == {"statement": "", "severity": None, "occurrence": None, "risk_change_reason": None}
    assert empty_content(Section.CONTAINMENT) == {"actions": [], "none_needed_reason": None, "evidence": []}
    assert empty_content(Section.INVESTIGATION) == {"method": None, "hypotheses": [], "root_causes": [], "potential_causes": [],
                                                    "scope_extension": [], "root_cause_not_found": None}
    assert empty_content(Section.ACTION_PLAN) == {"actions": [], "cause_dispositions": [],
                                                  "risk_file_update": {"needed": None, "reason": None, "record": None}}
    assert empty_content(Section.IMPLEMENTATION) == {"actions": []}
    assert empty_content(Section.EFFECTIVENESS) == {"checks": []}
    for section in Section:
        assert form_to_content(section, content_to_form(section, empty_content(section))) == empty_content(section)


@pytest.mark.req("CA-r")
@pytest.mark.parametrize("section,form,detail", [
    (Section.PROBLEM_RISK, {"statement": "S", "severity": "3", "occurrence": None, "risk_change_reason": ""}, "severity"),
    (Section.PROBLEM_RISK, {"statement": "S", "severity": True, "occurrence": None, "risk_change_reason": ""}, "severity"),
    (Section.PROBLEM_RISK, {"statement": "S", "severity": 2.5, "occurrence": None, "risk_change_reason": ""}, "severity"),
    (Section.PROBLEM_RISK, {"statement": ["S"], "severity": None, "occurrence": None, "risk_change_reason": ""}, "statement"),
    (Section.CONTAINMENT, {"actions": [], "none_needed_reason": "", "evidence": ["a"]}, "evidence"),
    (Section.CONTAINMENT, {"actions": "C1", "none_needed_reason": "", "evidence": ""}, "actions"),
    (Section.CONTAINMENT, {"actions": [{"id": "C1", "description": "D", "owner": 5, "done_on": "", "result": ""}],
                           "none_needed_reason": "", "evidence": ""}, "owner"),
    (Section.INVESTIGATION, {"method": None, "hypotheses": [], "root_causes": [], "potential_causes": [],
                             "scope_extension": [{"item": "I", "affected": "no", "evidence": ""}]}, "affected"),
    (Section.EFFECTIVENESS, {"checks": [{"id": "E1", "action_ids": "", "metric": "", "baseline": "", "target": "",
                                         "data_source": "", "window_start": 20260101, "window_end": "", "result": None,
                                         "data": "", "decided_on": ""}]}, "window_start"),
])
def test_wrong_form_values_are_bad_form(section, form, detail):
    with pytest.raises(FormError) as caught:
        form_to_content(section, form)
    assert (caught.value.code, caught.value.detail) == ("bad_form", detail)


@pytest.mark.req("CA-r", "CA-b")
def test_check_content_uses_the_capa_file_schema():
    assert SECTION_CHECKS == {
        "problem_risk": capa_file._problem, "containment": capa_file._containment,
        "investigation": capa_file.parse_investigation, "action_plan": capa_file._action_plan,
        "implementation": capa_file._implementation, "effectiveness": capa_file._effectiveness}
    for name, check in SECTION_CHECKS.items():
        assert check is getattr(capa_file, check.__name__), name
    s1 = json.loads((REPO / "demo" / "stories" / "S1.json").read_text(encoding="utf-8"))["drafts"]
    for section in Section:
        check_content(section, s1[section.value], PEOPLE)
    bad = [
        (Section.PROBLEM_RISK, dict(s1["problem_risk"], statement=" "), "bad_value"),
        (Section.PROBLEM_RISK, dict(s1["problem_risk"], severity=6), "bad_value"),
        (Section.CONTAINMENT, dict(s1["containment"], actions=[dict(s1["containment"]["actions"][0], id="X1")]), "bad_value"),
        (Section.CONTAINMENT, dict(s1["containment"], actions=[s1["containment"]["actions"][0], dict(s1["containment"]["actions"][1], owner="U99")]), "unknown_person"),
        (Section.INVESTIGATION, dict(s1["investigation"], method="guess"), "bad_value"),
        (Section.ACTION_PLAN, dict(s1["action_plan"], risk_file_update=None), "bad_shape"),
        (Section.IMPLEMENTATION, {"actions": [dict(s1["implementation"]["actions"][0], completed_on="05/06/2026")]}, "bad_value"),
        (Section.EFFECTIVENESS, {"checks": [dict(s1["effectiveness"]["checks"][0], result="ok")]}, "bad_value"),
    ]
    for section, content, code in bad:
        with pytest.raises(FormError) as caught:
            check_content(section, content, PEOPLE)
        assert (caught.value.code, caught.value.detail) == ("invalid_content", code), (section, content)
    with pytest.raises(FormError) as caught:
        check_content(Section.CONTAINMENT, s1["containment"], {"U01", "U02"})
    assert caught.value.code == "invalid_content"
    assert not math.isnan(1.0)
