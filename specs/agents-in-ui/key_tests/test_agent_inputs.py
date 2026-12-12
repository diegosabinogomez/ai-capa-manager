"""Key tests (agents-in-ui spec, Change 1, P5-P8): the agent inputs built from the store.

Each builder of capa.agent_inputs reads the state machine only (loaded from a store written through
ui.workflow, or filled by receive_event), and its input is checked field by field: the selection
rules and cuts at both edges, the order, a later entry after the first, every refusal code, and
the existing builders and parsers imported, not copied. No agent call, no network.

Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import copy
import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

import capa.capa_file
import capa.rca
import capa.review
import capa.triage
from capa import agent_inputs
from capa.agent_inputs import AgentInputError
from capa.demo_users import DEMO_USERS
from capa.model import CapaState, RiskClass, Section
from capa.signatures import SimulatedIdentity
from capa.state_machine import StateMachine
from capa.triage import counted_severity, risk_class_v2
from ui.workflow import fire_signed, load, receive, save_draft

STORIES = Path(__file__).resolve().parents[2] / "demo" / "stories"
S1 = json.loads((STORIES / "S1.json").read_text(encoding="utf-8"))
DRAFTS = S1["drafts"]


class Clock:
    """UTC clock on a chosen day; each read moves one minute on."""

    def __init__(self, day: str = "2026-12-07") -> None:
        self.day(day)

    def day(self, value: str) -> None:
        self.now = datetime.fromisoformat(value + "T09:00:00+00:00")

    def __call__(self) -> datetime:
        self.now += timedelta(minutes=1)
        return self.now


def details(received_on: str, source: str = "complaint", product: str = "Pump P", description: str = "Text.") -> dict:
    return {"schema_version": "1", "source": source, "received_on": received_on, "product": product, "lot": None,
            "description": description}


def machine_with(*events: dict) -> StateMachine:
    machine = StateMachine(DEMO_USERS, Clock())
    for number, value in enumerate(events, start=1):
        machine.receive_event(SimulatedIdentity(DEMO_USERS["U01"]), f"QE-{number:04d}", value)
    return machine


def scores(source: str, potential: str, occurrence: str) -> tuple[str, int, RiskClass]:
    exposure = "released" if source in ("complaint", "maude_report") else "contained"
    counted = counted_severity(int(potential), exposure)
    return exposure, counted, risk_class_v2(counted, int(occurrence), False, exposure == "contained" and int(potential) >= 4)


def open_capa(db, clock, value: dict, potential: str = "3", occurrence: str = "2", owner: str = "U02",
              rationale: str = "Opened by a person.") -> tuple[str, str]:
    event = receive(db, clock, "U01", value)
    exposure, _, risk = scores(value["source"], potential, occurrence)
    params = {"potential_severity": potential, "exposure": exposure, "occurrence": occurrence, "direct_process": False,
              "repeat_finding": False, "risk_class": risk, "rationale": rationale, "owner_id": owner}
    return event.id, fire_signed(db, clock, event.id, "triage_open_capa", "U01", ["U01"], params).capa_id


def problem(statement: str, severity: int, occurrence: int) -> dict:
    return {"statement": statement, "severity": severity, "occurrence": occurrence, "risk_change_reason": None}


APPROVAL = {
    Section.PROBLEM_RISK: ("approve_problem_risk", {}),
    Section.CONTAINMENT: ("approve_containment", {"containment_needed": True}),
    Section.INVESTIGATION: ("approve_investigation", {"cause_basis": "root_cause"}),
    Section.ACTION_PLAN: ("approve_action_plan", {}),
    Section.IMPLEMENTATION: ("approve_implementation", {}),
}


def approve(db, clock, capa_id: str, section: Section, content: dict, params: dict | None = None, author: str = "U02") -> None:
    save_draft(db, clock, capa_id, author, content, "draft")
    transition, default = APPROVAL[section]
    fire_signed(db, clock, capa_id, transition, "U01", [author, "U01"], default if params is None else params)


def to_closure_review(db, clock, capa_id: str, drafts: dict) -> None:
    for section in (Section.PROBLEM_RISK, Section.CONTAINMENT, Section.INVESTIGATION, Section.ACTION_PLAN, Section.IMPLEMENTATION):
        approve(db, clock, capa_id, section, drafts[section.value])
    fire_signed(db, clock, capa_id, "start_effectiveness_review", "U01", [], {"trigger": "window_elapsed"})
    save_draft(db, clock, capa_id, "U02", drafts["effectiveness"], "draft")
    fire_signed(db, clock, capa_id, "approve_effectiveness_pass", "U01", ["U02", "U01"], {})


def refused(call, code: str, detail: str | None = None) -> None:
    with pytest.raises(AgentInputError) as caught:
        call()
    assert caught.value.code == code
    if detail is not None:
        assert caught.value.detail == detail


# --- single source of truth ------------------------------------------------------------------


@pytest.mark.req("LIVE-2")
def test_the_evaluated_builders_parsers_and_limits_are_imported_not_copied():
    assert agent_inputs.build_typed_triage_input is capa.triage.build_typed_triage_input
    assert agent_inputs.parse_rca_view is capa.rca.parse_rca_view
    assert agent_inputs.build_rca_input is capa.rca.build_rca_input
    assert agent_inputs.parse_capa_file is capa.capa_file.parse_capa_file
    assert agent_inputs.build_review_input is capa.review.build_review_input
    assert agent_inputs.MAX_HISTORY is capa.rca.MAX_HISTORY
    assert agent_inputs.MAX_DRAFT_CAUSES is capa.rca.MAX_DRAFT_CAUSES
    assert agent_inputs.DEMO_COMPANY == "Calder Infusion Systems (fictitious)"
    assert (agent_inputs.SUMMARY_CHARS, agent_inputs.MAX_SIMILAR) == (300, 50)


# --- triage (P5) -----------------------------------------------------------------------------


@pytest.mark.req("LIVE-2", "TRI-1")
def test_similar_events_are_every_other_event_up_to_the_events_date_newest_first():
    machine = machine_with(
        details("2026-11-10", product="Own", description="The event triaged."),       # QE-0001
        details("2026-11-10", "ncr", "Same day", "Received the same day."),            # QE-0002: last day kept
        details("2026-11-11", "complaint", "Next day", "Received one day later."),     # QE-0003: first day left out
        details("2026-11-09", "complaint", "Older C", "Older complaint."),             # QE-0004
        details("2026-11-09", "audit_finding", "Older A", "Older audit finding."),     # QE-0005: same day, higher id first
        details("2025-11-09", "trend_signal", "Trend", "Outside the window."),         # QE-0006: kept, not in window
    )
    data = agent_inputs.triage_input(machine, "QE-0001").data
    assert data["event"]["event_id"] == "QE-0001" and data["event"]["product"] == "Own"
    assert data["similar_events"] == [
        {"event_id": "QE-0002", "source": "ncr", "received_at": "2026-11-10", "summary": "Same day: Received the same day.", "in_window": True},
        {"event_id": "QE-0005", "source": "audit_finding", "received_at": "2026-11-09", "summary": "Older A: Older audit finding.", "in_window": True},
        {"event_id": "QE-0004", "source": "complaint", "received_at": "2026-11-09", "summary": "Older C: Older complaint.", "in_window": True},
        {"event_id": "QE-0006", "source": "trend_signal", "received_at": "2025-11-09", "summary": "Trend: Outside the window.", "in_window": False},
    ]
    assert data["open_capas"] == []
    # The other way round: an event triaged later sees the earlier ones, not itself.
    later = agent_inputs.triage_input(machine, "QE-0003").data["similar_events"]
    assert [item["event_id"] for item in later] == ["QE-0002", "QE-0001", "QE-0005", "QE-0004", "QE-0006"]


@pytest.mark.req("LIVE-2")
@pytest.mark.parametrize("others, sent", [(50, 50), (51, 50)])
def test_at_most_50_similar_events_the_newest_kept(others, sent):
    start = datetime(2026, 11, 30)
    events = [details("2026-12-01", product="Own")]
    events += [details((start - timedelta(days=number)).date().isoformat(), product=f"P{number}") for number in range(others)]
    data = agent_inputs.triage_input(machine_with(*events), "QE-0001").data
    assert len(data["similar_events"]) == sent
    assert data["similar_events"][0]["event_id"] == "QE-0002"
    assert data["similar_events"][-1]["event_id"] == f"QE-{sent + 1:04d}"


@pytest.mark.req("LIVE-2")
@pytest.mark.parametrize("length, expected", [(297, 300), (298, 300)])
def test_a_summary_is_product_colon_description_cut_to_300_characters(length, expected):
    description = "".join("abcdefghij"[number % 10] for number in range(length))
    machine = machine_with(details("2026-11-10"), details("2026-11-09", product="P", description=description))
    summary = agent_inputs.triage_input(machine, "QE-0001").data["similar_events"][0]["summary"]
    assert summary == ("P: " + description)[:300]
    assert len(summary) == expected


@pytest.mark.req("LIVE-2")
def test_open_capas_are_those_not_closed_or_cancelled_with_their_own_fields(tmp_path):
    db, clock = tmp_path / "ui.sqlite3", Clock("2026-12-07")
    long_statement = "S" * 299 + "T" + "U"                              # 301 characters
    _, saved = open_capa(db, clock, details("2026-11-01", product="Saved", description="First event of CAPA-0001."), "2", "1")
    save_draft(db, clock, saved, "U02", problem(long_statement, 2, 1), "draft")
    clock.day("2026-12-08")
    description = "D" * 300
    _, unsaved = open_capa(db, clock, details("2026-11-02", "ncr", "Unsaved", description), "4", "5")
    clock.day("2026-12-09")
    _, cancelled = open_capa(db, clock, details("2026-11-03", product="Cancelled"))
    fire_signed(db, clock, cancelled, "cancel", "U01", ["U01", "U03"], {"reason": "opened_in_error"})
    _, closed = open_capa(db, clock, S1["event_details"], "4", "3", rationale="S1")
    to_closure_review(db, clock, closed, DRAFTS)
    waiting = receive(db, clock, "U01", details("2026-12-01", product="Waiting"))
    reviewed = agent_inputs.triage_input(load(db, clock), waiting.id).data["open_capas"]
    assert [item["capa_id"] for item in reviewed] == [saved, unsaved, closed]   # CLOSURE_REVIEW still open
    fire_signed(db, clock, closed, "submit_for_closure_approval", "U02", [], {})
    fire_signed(db, clock, closed, "approve_closure", "U01", ["U01", "U03"], {})
    event = receive(db, clock, "U01", details("2026-12-01", product="New"))
    machine = load(db, clock)
    assert machine.capas[cancelled].state is CapaState.CANCELLED and machine.capas[closed].state is CapaState.CLOSED
    data = agent_inputs.triage_input(machine, event.id).data
    assert data["open_capas"] == [
        {"capa_id": saved, "opened_at": "2026-12-07", "risk_class": machine.capas[saved].risk_class.value, "problem": long_statement[:300]},
        {"capa_id": unsaved, "opened_at": "2026-12-08", "risk_class": machine.capas[unsaved].risk_class.value, "problem": description},
    ]
    assert machine.capas[saved].risk_class != machine.capas[unsaved].risk_class


@pytest.mark.req("LIVE-2", "TRI-1")
def test_triage_refusals_each_with_its_own_code(tmp_path):
    db, clock = tmp_path / "ui.sqlite3", Clock()
    receive(db, clock, "U01", details("2026-11-01", "trend_signal"))
    triaged, _ = open_capa(db, clock, details("2026-11-02"))
    machine = load(db, clock)
    refused(lambda: agent_inputs.triage_input(machine, "QE-0099"), "missing_record")
    refused(lambda: agent_inputs.triage_input(machine, triaged), "wrong_state")
    refused(lambda: agent_inputs.triage_input(machine, "QE-0001"), "source_not_triaged")
    for source in ("complaint", "ncr", "audit_finding", "maude_report"):
        assert agent_inputs.triage_input(machine_with(details("2026-11-01", source)), "QE-0001").data["event"]["source"] == source


# --- RCA (P6) --------------------------------------------------------------------------------


def containment(actions: list[tuple[str, str | None]], none_needed: str | None = None) -> dict:
    return {"actions": [{"id": f"C{number}", "description": text, "owner": "U04", "done_on": "2026-12-01", "result": result}
                        for number, (text, result) in enumerate(actions, start=1)],
            "none_needed_reason": none_needed, "evidence": ["Hold list"] if actions else []}


def to_investigation(db, clock, value: dict, statement: str, contain: dict, needed: bool = True, owner: str = "U04",
                     potential: str = "3", occurrence: str = "2") -> str:
    _, capa_id = open_capa(db, clock, value, potential, occurrence, owner)
    _, counted, _ = scores(value["source"], potential, occurrence)
    approve(db, clock, capa_id, Section.PROBLEM_RISK, problem(statement, counted, int(occurrence)), author=owner)
    approve(db, clock, capa_id, Section.CONTAINMENT, contain, {"containment_needed": needed}, author=owner)
    return capa_id


@pytest.mark.req("LIVE-2", "RCA-1")
def test_rca_view_takes_each_field_from_its_own_place(tmp_path):
    db, clock = tmp_path / "ui.sqlite3", Clock()
    capa_id = to_investigation(db, clock, details("2026-11-20", "ncr", "Moulded clip", "Clip found open at inspection."),
                               "Clips from cavity 4 stay open.",
                               containment([("Hold cavity-4 clips.", "1,200 clips held."), ("Inspect stock.", None)]))
    draft = {"method": None, "hypotheses": [{"id": "H1", "text": "Hypothesis one.", "verification": None, "outcome": None, "evidence": []}],
             "root_causes": [{"id": "RC1", "text": "Root cause one.", "evidence": []}, {"id": "RC2", "text": "  ", "evidence": []},
                             {"id": "RC3", "text": "Root cause three.", "evidence": []}],
             "potential_causes": [{"id": "PC1", "text": "Potential cause one.", "evidence": []}],
             "scope_extension": [], "root_cause_not_found": None}
    save_draft(db, clock, capa_id, "U04", draft, "draft")
    machine = load(db, clock)
    agent_input = agent_inputs.rca_input(machine, capa_id)
    view = agent_input.data["rca_view"]
    assert view == {
        "schema_version": "1", "capa_id": capa_id, "company": "Calder Infusion Systems (fictitious)", "product": "Moulded clip",
        "risk_class": machine.capas[capa_id].risk_class.value, "nonconformity": "detected", "owner": "U04", "qam": "U01",
        "events": [{"id": "QE-0001", "source": "ncr", "received_on": "2026-11-20", "description": "Clip found open at inspection."}],
        "problem_statement": "Clips from cavity 4 stay open.",
        "containment": ["Hold cavity-4 clips. 1,200 clips held.", "Inspect stock."],
        "draft_causes": [{"id": "DC1", "text": "Root cause one.", "source": "author"},
                         {"id": "DC2", "text": "Root cause three.", "source": "author"},
                         {"id": "DC3", "text": "Potential cause one.", "source": "author"},
                         {"id": "DC4", "text": "Hypothesis one.", "source": "author"}],
        "history": [],
    }
    assert agent_input.record.id == capa_id and agent_input.record.state is CapaState.INVESTIGATION
    assert agent_inputs.draft_causes(machine, capa_id) == ["Root cause one.", "Root cause three.", "Potential cause one.", "Hypothesis one."]


@pytest.mark.req("LIVE-2", "RCA-1")
def test_rca_view_none_needed_reason_and_potential_nonconformity(tmp_path):
    db, clock = tmp_path / "ui.sqlite3", Clock()
    capa_id = to_investigation(db, clock, details("2026-11-20", "trend_signal", "Pump P", "Alarm rate rising."),
                               "Alarm rate rising on pump P.", containment([], "Nothing released yet."), needed=False)
    view = agent_inputs.rca_input(load(db, clock), capa_id).data["rca_view"]
    assert view["nonconformity"] == "potential"
    assert view["containment"] == ["Nothing released yet."]
    assert view["draft_causes"] == []


@pytest.mark.req("LIVE-2", "RCA-1")
@pytest.mark.parametrize("count", [10, 11])
def test_at_most_10_draft_causes_sent_and_the_count_kept(tmp_path, count):
    db, clock = tmp_path / "ui.sqlite3", Clock()
    capa_id = to_investigation(db, clock, details("2026-11-20", "ncr"), "Problem.", containment([("Hold.", None)]))
    draft = {"method": None, "hypotheses": [{"id": f"H{n}", "text": f"Hypothesis {n}.", "verification": None, "outcome": None, "evidence": []} for n in range(1, count)],
             "root_causes": [{"id": "RC1", "text": "Root cause.", "evidence": []}], "potential_causes": [],
             "scope_extension": [], "root_cause_not_found": None}
    save_draft(db, clock, capa_id, "U04", draft, "draft")
    machine = load(db, clock)
    causes = agent_inputs.rca_input(machine, capa_id).data["rca_view"]["draft_causes"]
    assert [item["id"] for item in causes] == [f"DC{n}" for n in range(1, 11)]
    assert causes[0]["text"] == "Root cause." and causes[9]["text"] == "Hypothesis 9."
    assert len(agent_inputs.draft_causes(machine, capa_id)) == count


@pytest.mark.req("LIVE-2", "RCA-1")
def test_rca_history_is_other_capas_and_unlinked_complaints_newest_first(tmp_path):
    db, clock = tmp_path / "ui.sqlite3", Clock("2026-12-07")
    long_cause = "R" * 300 + "Z"
    drafts = copy.deepcopy(DRAFTS)
    drafts["investigation"]["root_causes"][0]["text"] = long_cause
    _, earlier = open_capa(db, clock, S1["event_details"], "4", "3", rationale="S1")       # CAPA-0001, QE-0001
    for section in (Section.PROBLEM_RISK, Section.CONTAINMENT, Section.INVESTIGATION):
        approve(db, clock, earlier, section, drafts[section.value])
    clock.day("2026-12-08")
    _, unsigned = open_capa(db, clock, details("2026-11-05", "ncr", "Door latch", "Latch stiff." * 30))  # CAPA-0002, QE-0002
    receive(db, clock, "U01", details("2026-11-06", "complaint", "Clip", "C" * 300))            # QE-0003: kept whole
    receive(db, clock, "U01", details("2026-11-07", "complaint", "Clip", "D" * 301))            # QE-0004: cut
    receive(db, clock, "U01", details("2026-11-08", "ncr", "Clip", "An NCR, not a complaint."))  # QE-0005: left out
    clock.day("2026-12-09")
    capa_id = to_investigation(db, clock, details("2026-11-09", "complaint", "Own", "This CAPA's complaint."),  # QE-0006
                               "Own problem.", containment([("Hold.", None)]))
    machine = load(db, clock)
    history = agent_inputs.rca_input(machine, capa_id).data["rca_view"]["history"]
    assert history == [
        {"id": unsigned, "kind": "capa", "date": "2026-12-08", "product": "Door latch", "problem": ("Latch stiff." * 30)[:300], "cause": None},
        {"id": earlier, "kind": "capa", "date": "2026-12-07", "product": S1["event_details"]["product"],
         "problem": DRAFTS["problem_risk"]["statement"][:300], "cause": long_cause[:300]},
        {"id": "QE-0004", "kind": "complaint", "date": "2026-11-07", "product": "Clip", "problem": "D" * 300, "cause": None},
        {"id": "QE-0003", "kind": "complaint", "date": "2026-11-06", "product": "Clip", "problem": "C" * 300, "cause": None},
        {"id": "QE-0001", "kind": "complaint", "date": "2026-06-02", "product": S1["event_details"]["product"],
         "problem": S1["event_details"]["description"][:300], "cause": None},
    ]
    assert len(DRAFTS["problem_risk"]["statement"]) > 300


@pytest.mark.req("LIVE-2", "RCA-1")
@pytest.mark.parametrize("others, sent", [(14, 14), (15, 15), (16, 15)])
def test_at_most_15_history_entries_the_newest_kept(tmp_path, others, sent):
    db, clock = tmp_path / "ui.sqlite3", Clock()
    for number in range(others):
        receive(db, clock, "U01", details(f"2026-10-{number + 1:02d}", "complaint", f"P{number}"))
    capa_id = to_investigation(db, clock, details("2026-11-20", "ncr"), "Problem.", containment([("Hold.", None)]))
    history = agent_inputs.rca_input(load(db, clock), capa_id).data["rca_view"]["history"]
    assert len(history) == sent
    assert history[0]["date"] == f"2026-10-{others:02d}"
    assert history[-1]["date"] == f"2026-10-{others - sent + 1:02d}"


@pytest.mark.req("LIVE-2", "RCA-1")
def test_rca_refusals_each_with_its_own_code(tmp_path):
    db, clock = tmp_path / "ui.sqlite3", Clock()
    _, early = open_capa(db, clock, details("2026-11-01", "ncr"))
    long_action = containment([("H" * 3000, "R" * 1500)])  # each text valid, joined 4501 > 4000
    too_long = to_investigation(db, clock, details("2026-11-02", "ncr"), "Problem.", long_action)
    machine = load(db, clock)
    refused(lambda: agent_inputs.rca_input(machine, "CAPA-0099"), "missing_record")
    refused(lambda: agent_inputs.rca_input(machine, early), "wrong_state")
    refused(lambda: agent_inputs.rca_input(machine, too_long), "bad_view", "bad_value")


# --- review (P7) -----------------------------------------------------------------------------


PEOPLE = [
    {"id": "U01", "role": "QAM", "title": "Quality assurance manager"},
    {"id": "U02", "role": "SECTION_AUTHOR", "title": "CAPA owner, product engineering"},
    {"id": "U03", "role": "HOQ", "title": "Head of quality"},
    {"id": "U04", "role": "SECTION_AUTHOR", "title": "Operations and supply engineer"},
]


@pytest.mark.req("LIVE-2", "REV-1", "RISK-1")
def test_capa_file_triage_block_comes_from_the_stored_scores(tmp_path):
    db, clock = tmp_path / "ui.sqlite3", Clock("2026-12-07")
    value = details("2026-11-20", "ncr", "Moulded clip", "Clip found open at inspection.")
    # ncr, contained, potential 4 -> counted severity 2: the block must carry 2, not 4, and occurrence 5.
    _, capa_id = open_capa(db, clock, value, "4", "5", rationale="Contained at inspection; often seen.")
    drafts = copy.deepcopy(DRAFTS)
    drafts["problem_risk"].update(severity=2, occurrence=5)
    clock.day("2026-12-08")
    to_closure_review(db, clock, capa_id, drafts)
    machine = load(db, clock)
    capa_file = agent_inputs.review_input(machine, capa_id).data["capa_file"]
    assert capa_file["triage"] == {"severity": 2, "occurrence": 5, "risk_class": machine.capas[capa_id].risk_class.value,
                                   "decision": "capa", "rationale": "Contained at inspection; often seen.",
                                   "containment_decision": None, "signed_by": "U01", "signed_on": "2026-12-07"}
    assert {key: capa_file[key] for key in ("schema_version", "capa_id", "company", "product", "state", "opened_on", "owner", "qam")} == {
        "schema_version": "1", "capa_id": capa_id, "company": "Calder Infusion Systems (fictitious)", "product": "Moulded clip",
        "state": "CLOSURE_REVIEW", "opened_on": "2026-12-07", "owner": "U02", "qam": "U01"}
    assert capa_file["people"] == PEOPLE
    assert capa_file["events"] == [{"id": "QE-0001", "source": "ncr", "received_on": "2026-11-20", "description": "Clip found open at inspection.",
                                    "complaint_record": None, "mdr_record": None, "nc_record": None}]
    assert capa_file["extensions"] == [] and capa_file["communication"] is None
    for section in Section:
        assert capa_file["sections"][section.value] == {
            "meta": {"revision": 1, "author": "U02", "approver": "U01", "approved_on": "2026-12-08"},
            "content": drafts[section.value]}


@pytest.mark.req("LIVE-2", "REV-1", "RCA-1")
def test_a_reworked_capa_gives_its_latest_signed_revisions(tmp_path):
    db, clock = tmp_path / "ui.sqlite3", Clock("2026-12-07")
    _, reworked = open_capa(db, clock, S1["event_details"], "4", "3")
    for section in (Section.PROBLEM_RISK, Section.CONTAINMENT, Section.INVESTIGATION, Section.ACTION_PLAN, Section.IMPLEMENTATION):
        approve(db, clock, reworked, section, DRAFTS[section.value])
    fire_signed(db, clock, reworked, "start_effectiveness_review", "U01", [], {"trigger": "window_elapsed"})
    save_draft(db, clock, reworked, "U02", DRAFTS["effectiveness"], "draft")
    fire_signed(db, clock, reworked, "approve_effectiveness_fail", "U01", ["U02", "U01"], {"result": "fail", "reason": "Recurred."})
    clock.day("2026-12-08")
    second = copy.deepcopy(DRAFTS)
    second["investigation"]["root_causes"][0]["text"] = "Second root cause."
    second["action_plan"]["actions"][0]["description"] = "Second plan."
    for section in (Section.INVESTIGATION, Section.ACTION_PLAN, Section.IMPLEMENTATION):
        approve(db, clock, reworked, section, second[section.value])
    fire_signed(db, clock, reworked, "start_effectiveness_review", "U01", [], {"trigger": "window_elapsed"})
    save_draft(db, clock, reworked, "U02", second["effectiveness"], "draft")
    fire_signed(db, clock, reworked, "approve_effectiveness_pass", "U01", ["U02", "U01"], {})
    capa_id = to_investigation(db, clock, details("2026-11-20", "ncr"), "Problem.", containment([("Hold.", None)]))
    machine = load(db, clock)
    sections = agent_inputs.review_input(machine, reworked).data["capa_file"]["sections"]
    for section in Section:
        first = section in (Section.PROBLEM_RISK, Section.CONTAINMENT)
        assert sections[section.value] == {
            "meta": {"revision": 1 if first else 2, "author": "U02", "approver": "U01",
                     "approved_on": "2026-12-07" if first else "2026-12-08"},
            "content": (DRAFTS if first else second)[section.value]}, section
    history = agent_inputs.rca_input(machine, capa_id).data["rca_view"]["history"]
    assert [(item["id"], item["cause"]) for item in history if item["kind"] == "capa"] == [(reworked, "Second root cause.")]


@pytest.mark.req("LIVE-2", "REV-1", "RISK-2")
def test_review_refusals_each_with_its_own_code(tmp_path):
    db, clock = tmp_path / "ui.sqlite3", Clock("2026-12-05")
    # Opened under rev 0.13 (before 2026-12-06): no stored scores.
    old = receive(db, clock, "U01", S1["event_details"])
    old_capa = fire_signed(db, clock, old.id, "triage_open_capa", "U01", ["U01"],
                           {"risk_class": RiskClass.HIGH, "rationale": "Old form.", "owner_id": "U02"}).capa_id
    to_closure_review(db, clock, old_capa, DRAFTS)
    clock.day("2026-12-07")
    _, early = open_capa(db, clock, details("2026-11-01", "ncr"))
    _, viewer_owner = open_capa(db, clock, S1["event_details"], "4", "3")
    drafts = copy.deepcopy(DRAFTS)
    drafts["containment"]["actions"][0]["owner"] = "U05"   # a demo user, but not a person of the CAPA file
    to_closure_review(db, clock, viewer_owner, drafts)
    machine = load(db, clock)
    refused(lambda: agent_inputs.review_input(machine, "CAPA-0099"), "missing_record")
    refused(lambda: agent_inputs.review_input(machine, early), "wrong_state")
    refused(lambda: agent_inputs.review_input(machine, old_capa), "no_triage_scores")
    refused(lambda: agent_inputs.review_input(machine, viewer_owner), "bad_capa_file", "unknown_person")


@pytest.mark.req("LIVE-2")
def test_builders_change_nothing(tmp_path):
    db, clock = tmp_path / "ui.sqlite3", Clock()
    event = receive(db, clock, "U01", details("2026-11-01"))
    capa_id = to_investigation(db, clock, details("2026-11-02", "ncr"), "Problem.", containment([("Hold.", None)]))
    _, closing = open_capa(db, clock, S1["event_details"], "4", "3")
    to_closure_review(db, clock, closing, DRAFTS)
    machine = load(db, clock)
    before = (len(machine.trail.entries), dict(machine.events), dict(machine.capas), dict(machine.triage_scores))
    stored = db.read_bytes()
    agent_inputs.triage_input(machine, event.id)
    agent_inputs.rca_input(machine, capa_id)
    agent_inputs.draft_causes(machine, capa_id)
    agent_inputs.review_input(machine, closing)
    assert (len(machine.trail.entries), dict(machine.events), dict(machine.capas), dict(machine.triage_scores)) == before
    assert db.read_bytes() == stored
