"""Key tests: the words the screens use, and who may act now (ui-screen-fixes spec, Change steps 1-2)."""

from __future__ import annotations

import ast
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from capa.model import CapaState, EventState, RiskClass, Section
from capa.state_machine import TRANSITIONS
from ui.forms import FIELDS
from ui.labels import (
    ACTION_NAMES,
    CODE_WORDS,
    SECTION_NAMES,
    STATE_NAMES,
    TRANSITION_NAMES,
    answer_report,
    field_label,
    plain_value,
    refusal_words,
)
from ui.workflow import available_transitions, fire_signed, load, receive, save_draft, who_may_act

REPO = Path(__file__).resolve().parents[2]
STORIES = REPO / "demo" / "stories"
# TriageDecisionError: the triage rules raise it, the machine re-raises its code (triage-record spec)
ERRORS = {"TransitionRejected", "UiError", "FormError", "EventDetailsError", "TriageDecisionError"}

EXPECTED_TRANSITION_NAMES = {
    "triage_no_action": "No action: close the event",
    "triage_correction_only": "Correction only, no CAPA",
    "correction_verified": "Correction verified: close the event",
    "triage_duplicate": "Duplicate of an existing CAPA",
    "triage_open_capa": "Open a CAPA",
    "approve_problem_risk": "Approve this section",
    "approve_containment": "Approve this section",
    "approve_investigation": "Approve this section",
    "approve_action_plan": "Approve this section",
    "approve_implementation": "Approve this section",
    "start_effectiveness_review": "Start the effectiveness review",
    "approve_effectiveness_pass": "Approve: the actions were effective",
    "approve_effectiveness_fail": "Not effective: back to investigation",
    "return_section": "Return this section to its author, with a comment",
    "submit_for_closure_approval": "Submit for closure approval",
    "approve_closure": "Approve closure",
    "return_from_closure": "Return to a section, with a comment",
}
EXPECTED_SECTION_NAMES = {
    Section.PROBLEM_RISK: "Problem and risk",
    Section.CONTAINMENT: "Containment",
    Section.INVESTIGATION: "Investigation",
    Section.ACTION_PLAN: "Action plan",
    Section.IMPLEMENTATION: "Implementation",
    Section.EFFECTIVENESS: "Effectiveness",
}


class Counter:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 5, 9, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        self.now += timedelta(minutes=1)
        return self.now


def story(name: str) -> dict:
    return json.loads((STORIES / f"{name}.json").read_text(encoding="utf-8"))


def codes_in_code() -> set[str]:
    """Every literal first argument of a refusal raised in capa/ or ui/."""
    found = set()
    for path in sorted((REPO / "capa").glob("*.py")) + sorted((REPO / "ui").glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ERRORS and node.args:
                first = node.args[0]
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    found.add(first.value)
    return found


@pytest.mark.req("CA-r")
def test_every_refusal_code_in_the_code_has_its_own_words():
    codes = codes_in_code()
    assert {"invalid_params", "wrong_role", "guard_failed", "missing_signer", "invalid_content", "future_date", "missing_input"} <= codes
    for code in sorted(codes):
        words = refusal_words(code)
        assert code in CODE_WORDS, code
        assert words == CODE_WORDS[code], code
        assert words and "_" not in words and words != "The action was refused.", code
    assert refusal_words("no_such_code") == "The action was refused."


@pytest.mark.req("CA-r")
@pytest.mark.parametrize("detail", ["bad_date", "bad_description", "bad_lot", "bad_product", "bad_shape", "bad_source", "bad_version", "future_date"])
def test_an_event_detail_refusal_says_which_detail(detail):
    assert refusal_words("invalid_params", detail) == CODE_WORDS[detail]
    assert refusal_words("invalid_params", detail) != CODE_WORDS["invalid_params"]


@pytest.mark.req("CA-r")
def test_invalid_params_without_a_known_detail_keeps_its_own_words():
    assert refusal_words("invalid_params") == CODE_WORDS["invalid_params"]
    assert refusal_words("invalid_params", "something_else") == CODE_WORDS["invalid_params"]
    assert refusal_words("wrong_role", "future_date") == CODE_WORDS["wrong_role"]


@pytest.mark.req("CA-r")
@pytest.mark.parametrize("detail,expected", [
    ("reason", "Fill in first: Reason"),
    ("comment", "Fill in first: Comment"),
    ("rationale,owner_id", "Fill in first: Rationale, Owner"),
    ("risk_class,rationale,duplicate_of", "Fill in first: Risk class, Rationale, Duplicate of"),
    ("containment_needed", "Fill in first: Containment needed"),
    ("cause_basis", "Fill in first: Cause basis"),
    ("target_section,comment", "Fill in first: Target section, Comment"),
])
def test_missing_input_names_each_missing_value(detail, expected):
    assert refusal_words("missing_input", detail) == expected


@pytest.mark.req("CA-r", "FDA-11")
def test_every_offered_transition_has_exactly_its_plain_name():
    offered = {spec.name for spec in TRANSITIONS} - {"cancel", "assign_section_author"}
    assert dict(TRANSITION_NAMES) == EXPECTED_TRANSITION_NAMES
    assert set(TRANSITION_NAMES) == offered
    assert dict(ACTION_NAMES) == {"write_section": "Write and save this section", **EXPECTED_TRANSITION_NAMES}
    for name, words in TRANSITION_NAMES.items():
        # an approval never reads as a return, and a return never as an approval
        assert ("Return" in words) == name.startswith("return_"), name
        assert ("Approve" in words) == (name.startswith("approve_") and name != "approve_effectiveness_fail"), name


@pytest.mark.req("ISO-4.2.5")
def test_section_and_state_names_say_where_the_record_is():
    assert dict(SECTION_NAMES) == EXPECTED_SECTION_NAMES
    assert set(STATE_NAMES) == {state.value for state in EventState} | {state.value for state in CapaState}
    for number, section in enumerate(Section, start=1):
        assert STATE_NAMES[section.state.value] == f"Section {number} of 6: {EXPECTED_SECTION_NAMES[section]}"
    for name, words in STATE_NAMES.items():
        assert words and "_" not in words, name


@pytest.mark.req("ISO-4.2.5")
def test_every_form_field_has_a_readable_label():
    for section, fields in FIELDS.items():
        labels = []
        for name, kind in fields.items():
            names = [name]
            if isinstance(kind, tuple) and kind[0] == "object":
                names = [f"{name}.{child}" for child in kind[1]]
            for item in names:
                label = field_label(item)
                assert label and label != "Value" and "_" not in label, (section, item)
                labels.append(label)
        assert len(labels) == len(set(labels)), section
    assert field_label("statement") == "Problem statement"
    assert field_label("severity") == "Severity S, counted (1-5)"
    assert field_label("occurrence") == "Occurrence O (1-5)"
    assert field_label("risk_change_reason") == "Reason for a risk change from triage"
    assert field_label("risk_file_update.needed") == "Risk file update — Needed"
    assert field_label("root_cause_not_found.probable_cause_ids") == "Root cause not found — Probable cause ids (one per line)"
    assert field_label("done_on") == "Done on"


@pytest.mark.req("CA-a")
def test_plain_value_writes_every_kind_in_words():
    assert plain_value(None) == "—"
    assert plain_value(True) == "yes"
    assert plain_value(False) == "no"
    assert plain_value(3) == "3"
    assert plain_value("not_ready") == "not_ready"
    assert plain_value(["a", "b", None]) == "a; b; —"
    assert plain_value({"why_one": "x", "n": 2}) == "Why one: x; N: 2"


def leaves(value) -> list[str]:
    if isinstance(value, dict):
        return [leaf for item in value.values() for leaf in leaves(item)]
    if isinstance(value, list):
        return [leaf for item in value for leaf in leaves(item)]
    return [plain_value(value)]


@pytest.mark.req("CA-a", "RCA-1", "REV-1")
@pytest.mark.parametrize("name,agent", [("S1", "triage"), ("S1", "rca"), ("S1", "review"), ("S2", "triage")])
def test_a_recorded_answer_reads_as_a_report_with_every_value(name, agent):
    output = story(name)["answers"][agent]["output"]
    blocks = answer_report(output)
    assert len(blocks) == len(output)
    shown = []
    for (kind, block), (key, value) in zip(blocks, output.items()):
        label = key.replace("_", " ")
        label = label[:1].upper() + label[1:]
        if isinstance(value, list) and value and all(isinstance(item, dict) for item in value):
            assert kind == "table", key
            title, rows = block
            assert title == label
            assert len(rows) == len(value)
            assert all(isinstance(cell, str) for row in rows for cell in row.values())
            shown.extend(cell for row in rows for cell in row.values())
        else:
            assert kind == "line", key
            assert block == f"{label}: {plain_value(value)}"
            assert not block.split(": ", 1)[1].startswith(("{", "["))
            shown.append(block)
    text = "\n".join(shown)
    for leaf in leaves(output):
        assert leaf in text, (agent, leaf)


@pytest.mark.req("CA-a", "REV-1")
def test_review_gaps_become_one_row_each_with_their_own_fields():
    output = story("S1")["answers"]["review"]["output"]
    tables = {block[0]: block[1] for kind, block in answer_report(output) if kind == "table"}
    rows = tables["Gaps"]
    assert [row["Code"] for row in rows] == [gap["code"] for gap in output["gaps"]]
    assert [row["Severity"] for row in rows] == [gap["severity"] for gap in output["gaps"]]
    assert rows[-1]["Location"] == output["gaps"][-1]["location"]


@pytest.mark.req("CA-r", "FDA-11")
def test_who_may_act_follows_the_state_machine_and_reads_only(tmp_path):
    db = tmp_path / "ui.sqlite3"
    clock = Counter()
    s1 = story("S1")
    event = receive(db, clock, "U01", s1["event_details"])
    before = db.read_bytes()
    assert who_may_act(load(db, clock), event.id) == (
        ("U01", "triage_no_action"), ("U01", "triage_correction_only"), ("U01", "triage_duplicate"), ("U01", "triage_open_capa"))
    assert db.read_bytes() == before
    capa_id = fire_signed(db, clock, event.id, "triage_open_capa", "U01", ["U01"],
                          {"risk_class": RiskClass.HIGH, "rationale": "Free flow.", "owner_id": "U02"}).capa_id
    assert who_may_act(load(db, clock), event.id) == ()
    assert who_may_act(load(db, clock), capa_id) == (("U01", "approve_problem_risk"), ("U01", "return_section"), ("U02", "write_section"))
    save_draft(db, clock, capa_id, "U02", s1["drafts"]["problem_risk"], "draft")
    fire_signed(db, clock, capa_id, "approve_problem_risk", "U01", ["U02", "U01"], {})
    machine = load(db, clock)
    assert who_may_act(machine, capa_id) == (("U01", "approve_containment"), ("U01", "return_section"), ("U02", "write_section"))
    for user in ("U01", "U02", "U03", "U04", "U05"):
        assert [action for who, action in who_may_act(machine, capa_id) if who == user and action != "write_section"] == list(available_transitions(machine, capa_id, user))
    assert who_may_act(machine, "CAPA-9999") == ()


@pytest.mark.req("CA-r")
def test_who_may_act_names_the_section_author_not_the_owner(tmp_path):
    db = tmp_path / "ui.sqlite3"
    clock = Counter()
    event = receive(db, clock, "U01", story("S1")["event_details"])
    capa_id = fire_signed(db, clock, event.id, "triage_open_capa", "U01", ["U01"],
                          {"risk_class": RiskClass.MEDIUM, "rationale": "Open.", "owner_id": "U02"}).capa_id
    assert ("U02", "write_section") in who_may_act(load(db, clock), capa_id)
    fire_signed(db, clock, capa_id, "assign_section_author", "U01", [], {"section": Section.PROBLEM_RISK, "author_id": "U04"})
    pairs = who_may_act(load(db, clock), capa_id)
    assert ("U04", "write_section") in pairs
    assert ("U02", "write_section") not in pairs
