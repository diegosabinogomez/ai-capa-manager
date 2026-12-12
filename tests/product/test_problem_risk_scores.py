"""Key tests: the problem-and-risk approval confirms or explains the triage scores (triage-record
spec, Change steps 2 and 3, decisions P4 and P5; RISK-3).
"""

from __future__ import annotations

import json
import socket
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from capa.model import CapaState, Meaning, RiskClass, Role, Section, TriageScores, User
from capa.signatures import SimulatedIdentity, sign, signed_payload_hash
from capa.state_machine import StateMachine, TransitionRejected
from capa.triage_decision import TriageDecisionError, check_problem_risk_scores
from ui.workflow import UiError, fire_signed, receive, save_draft

UTC = timezone.utc
REPO = Path(__file__).resolve().parents[2]
OLD_DAY = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
NEW_DAY = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)
LOW, MEDIUM, HIGH = RiskClass.LOW, RiskClass.MEDIUM, RiskClass.HIGH
USERS = {
    "qam": User("qam", "QA Manager", frozenset({Role.QAM})),
    "hoq": User("hoq", "Head of Quality", frozenset({Role.HOQ})),
    "owner": User("owner", "CAPA Owner", frozenset()),
}
IDS = {user_id: SimulatedIdentity(user) for user_id, user in USERS.items()}
T = TriageScores("0.14", 5, "released", 5, 2, False, False)


def content(severity, occurrence, reason=None):
    return {"statement": "The occlusion alarm did not sound.", "severity": severity, "occurrence": occurrence,
            "risk_change_reason": reason}


def outcome(triage, value):
    try:
        check_problem_risk_scores(triage, value)
    except TriageDecisionError as error:
        return error.code
    return None


# --- the rule, called directly ----------------------------------------------------------------

@pytest.mark.req("RISK-3")
def test_no_check_without_0_14_scores():
    for triage in (None, TriageScores("0.13", None, None, None, None, None, None)):
        for value in (content(None, None), content(1, 5), content(None, 3, "  "), content(5, 2)):
            assert outcome(triage, value) is None


@pytest.mark.req("RISK-3")
def test_empty_scores_are_missing_even_with_a_reason():
    assert outcome(T, content(None, 2)) == "risk_scores_missing"
    assert outcome(T, content(5, None)) == "risk_scores_missing"
    assert outcome(T, content(None, None)) == "risk_scores_missing"
    assert outcome(T, content(None, 2, "new evidence")) == "risk_scores_missing"
    assert outcome(T, content(4, None, "new evidence")) == "risk_scores_missing"


@pytest.mark.req("RISK-3")
def test_equal_scores_need_no_reason():
    assert outcome(T, content(5, 2)) is None
    assert outcome(T, content(5, 2, "confirmed")) is None
    assert outcome(T, content(5, 2, "")) is None


T4 = TriageScores("0.14", 4, "unclear", 4, 2, False, False)


@pytest.mark.req("RISK-3")
@pytest.mark.parametrize("triage, severity, occurrence", (
    (T, 4, 2), (T, 5, 1), (T, 5, 3), (T, 4, 3), (T, 1, 1), (T4, 5, 2), (T4, 3, 2),
))
def test_a_changed_score_needs_a_reason(triage, severity, occurrence):
    for reason in (None, "", " ", "\t\n "):
        assert outcome(triage, content(severity, occurrence, reason)) == "risk_change_unexplained", reason
    assert outcome(triage, content(severity, occurrence, "new evidence from the field")) is None
    assert outcome(triage, content(severity, occurrence, " x ")) is None


@pytest.mark.req("RISK-3")
def test_counted_severity_and_occurrence_are_the_ones_compared():
    contained = TriageScores("0.14", 4, "contained", 2, 3, False, False)
    assert outcome(contained, content(2, 3)) is None                                   # counted, not potential
    assert outcome(contained, content(4, 3)) == "risk_change_unexplained"              # the potential is not S
    swapped = TriageScores("0.14", 3, "released", 3, 1, False, False)
    assert outcome(swapped, content(3, 1)) is None
    assert outcome(swapped, content(1, 3)) == "risk_change_unexplained"
    # each side of each score by one
    for severity, occurrence in ((2, 1), (4, 1), (3, 2)):
        assert outcome(swapped, content(severity, occurrence)) == "risk_change_unexplained"


# --- through fire ---------------------------------------------------------------------------

class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


def details(source="complaint"):
    return {"schema_version": "1", "source": source, "received_on": "2026-11-01", "product": "Infusion pump X200",
            "lot": "L-4471", "description": "The occlusion alarm did not sound during an infusion."}


def signed(machine, record, transition, params, signers):
    digest = signed_payload_hash(record, transition, params)
    roles = {"qam": (Role.QAM, Meaning.APPROVED), "owner": (Role.SECTION_AUTHOR, Meaning.AUTHORED),
             "hoq": (Role.HOQ, Meaning.APPROVED)}
    return tuple(sign(IDS[signer], *roles[signer], digest, machine.clock) for signer in signers)


def triage_open(machine, event_id, source="complaint", scores=("3", "released", "2"), risk=MEDIUM, old=False):
    machine.receive_event(IDS["qam"], event_id, details(source))
    params = {"risk_class": risk, "rationale": "documented rationale", "owner_id": "owner"}
    if not old:
        params.update(potential_severity=scores[0], exposure=scores[1], occurrence=scores[2],
                      direct_process=False, repeat_finding=False)
    event = machine.fire(event_id, "triage_open_capa", IDS["qam"], signed(machine, machine.events[event_id], "triage_open_capa", params, ["qam"]), **params)
    return event.capa_id


def approve(machine, capa_id, signers=("owner", "qam")):
    capa = machine.capas[capa_id]
    return machine.fire(capa_id, "approve_problem_risk", IDS["qam"], signed(machine, capa, "approve_problem_risk", {}, signers))


def refused(machine, capa_id, **kwargs):
    before = (dict(machine.capas), dict(machine.events), dict(machine.triage_scores), len(machine.trail.entries))
    with pytest.raises(TransitionRejected) as caught:
        approve(machine, capa_id, **kwargs)
    assert (dict(machine.capas), dict(machine.events), dict(machine.triage_scores), len(machine.trail.entries)) == before
    return caught.value.code, caught.value.detail


@pytest.mark.req("RISK-3")
def test_through_fire_equal_scores_pass_and_a_change_needs_a_reason():
    machine = StateMachine(USERS, Clock(NEW_DAY))
    capa_id = triage_open(machine, "E-1")
    machine.save_section_content(capa_id, IDS["owner"], content(3, 2), "draft")
    assert approve(machine, capa_id).state == CapaState.CONTAINMENT

    capa_id = triage_open(machine, "E-2")
    machine.save_section_content(capa_id, IDS["owner"], content(3, 3), "draft")
    assert refused(machine, capa_id) == ("risk_change_unexplained", "")
    # a blank reason is refused by schema v1 at the approval, before this check (APR-1 comes first;
    # the direct tests cover a blank reason)
    machine.save_section_content(capa_id, IDS["owner"], content(3, 3, "   "), "draft")
    assert refused(machine, capa_id) == ("section_invalid", "bad_value")
    machine.save_section_content(capa_id, IDS["owner"], content(3, 3, "Two more cases found."), "draft")
    assert approve(machine, capa_id).state == CapaState.CONTAINMENT

    capa_id = triage_open(machine, "E-3")
    machine.save_section_content(capa_id, IDS["owner"], content(None, 2, "not known yet"), "draft")
    assert refused(machine, capa_id) == ("risk_scores_missing", "")


@pytest.mark.req("RISK-3", "APR-1")
def test_the_check_comes_after_the_section_and_signature_checks():
    machine = StateMachine(USERS, Clock(NEW_DAY))
    capa_id = triage_open(machine, "E-1")
    assert refused(machine, capa_id) == ("section_empty", "")                              # never saved
    machine.save_section_content(capa_id, IDS["owner"], content(None, None), "draft")
    assert refused(machine, capa_id, signers=("owner",)) == ("missing_signature", "")
    assert refused(machine, capa_id) == ("risk_scores_missing", "")
    machine.save_section_content(capa_id, IDS["owner"], content(9, 2), "draft")             # schema: 1-5
    assert refused(machine, capa_id) == ("section_invalid", "bad_value")


@pytest.mark.req("RISK-3", "RISK-2")
def test_a_capa_opened_by_an_old_form_triage_is_not_checked():
    clock = Clock(OLD_DAY)
    machine = StateMachine(USERS, clock)
    capa_id = triage_open(machine, "E-1", risk=HIGH, old=True)
    clock.now = NEW_DAY
    machine.save_section_content(capa_id, IDS["owner"], content(None, None), "draft")
    assert approve(machine, capa_id).state == CapaState.CONTAINMENT
    capa_id = triage_open(machine, "E-2", scores=("1", "released", "1"), risk=LOW)
    machine.save_section_content(capa_id, IDS["owner"], content(4, 4), "draft")
    assert refused(machine, capa_id) == ("risk_change_unexplained", "")                     # the new one is


@pytest.mark.req("RISK-3")
def test_the_opening_events_scores_are_used_not_a_later_duplicates():
    machine = StateMachine(USERS, Clock(NEW_DAY))
    capa_id = triage_open(machine, "E-1", source="ncr", scores=("3", "unclear", "2"))
    machine.receive_event(IDS["qam"], "E-2", details("audit_finding"))
    params = {"risk_class": HIGH, "rationale": "same problem", "duplicate_of": capa_id, "potential_severity": "5",
              "exposure": "unclear", "occurrence": "1", "direct_process": False, "repeat_finding": False}
    machine.fire("E-2", "triage_duplicate", IDS["qam"], signed(machine, machine.events["E-2"], "triage_duplicate", params, ["qam"]), **params)
    machine.save_section_content(capa_id, IDS["owner"], content(5, 1), "draft")
    assert refused(machine, capa_id) == ("risk_change_unexplained", "")
    machine.save_section_content(capa_id, IDS["owner"], content(3, 2), "draft")
    assert approve(machine, capa_id).state == CapaState.CONTAINMENT


@pytest.mark.req("RISK-3")
def test_only_the_problem_risk_approval_is_checked():
    machine = StateMachine(USERS, Clock(NEW_DAY))
    capa_id = triage_open(machine, "E-1")
    machine.save_section_content(capa_id, IDS["owner"], content(3, 2), "draft")
    approve(machine, capa_id)
    containment = {"actions": [], "none_needed_reason": "Nothing left in the field.", "evidence": ["Stock check SC-1"]}
    machine.save_section_content(capa_id, IDS["owner"], containment, "draft")
    capa = machine.capas[capa_id]
    params = {"containment_needed": False}
    result = machine.fire(capa_id, "approve_containment", IDS["qam"], signed(machine, capa, "approve_containment", params, ["owner", "qam"]), **params)
    assert result.state == CapaState.INVESTIGATION


# --- story S1, signed with the triage agent's scores (P5) ------------------------------------

class Counter:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 6, 9, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        self.now += timedelta(minutes=1)
        return self.now


@pytest.fixture
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("network connection attempted")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


@pytest.mark.req("RISK-3", "RISK-1")
def test_story_s1_signed_with_the_agents_scores_needs_a_reason(tmp_path, no_network):
    db = tmp_path / "s1.sqlite3"
    clock = Counter()
    s1 = json.loads((REPO / "demo" / "stories" / "S1.json").read_text(encoding="utf-8"))
    agent = s1["answers"]["triage"]["output"]
    assert (agent["potential_severity"], agent["exposure"], agent["occurrence"], agent["risk_class"]) == (5, "released", 2, "high")
    draft = s1["drafts"]["problem_risk"]
    assert (draft["severity"], draft["occurrence"], draft["risk_change_reason"]) == (4, 3, None)
    event = receive(db, clock, "U01", s1["event_details"])
    params = {"risk_class": RiskClass(agent["risk_class"]), "rationale": "As the agent proposed.", "owner_id": "U02",
              "potential_severity": str(agent["potential_severity"]), "exposure": agent["exposure"],
              "occurrence": str(agent["occurrence"]), "direct_process": agent["direct_process"],
              "repeat_finding": agent["repeat_finding"]}
    capa_id = fire_signed(db, clock, event.id, "triage_open_capa", "U01", ["U01"], params).capa_id
    save_draft(db, clock, capa_id, "U02", draft, "draft")
    with pytest.raises(UiError) as caught:
        fire_signed(db, clock, capa_id, "approve_problem_risk", "U01", ["U02", "U01"], {})
    assert caught.value.code == "risk_change_unexplained"
    save_draft(db, clock, capa_id, "U02", dict(draft, risk_change_reason="Severity 4: the device stops the infusion before harm; O 3 counts the two earlier complaints."), "reason")
    result = fire_signed(db, clock, capa_id, "approve_problem_risk", "U01", ["U02", "U01"], {})
    assert result.state == CapaState.CONTAINMENT
    signed_revision = [rev for rev in result.revisions if rev.section == Section.PROBLEM_RISK and rev.status.value == "signed"]
    assert len(signed_revision) == 1
    assert json.loads(signed_revision[0].content)["risk_change_reason"].startswith("Severity 4:")
