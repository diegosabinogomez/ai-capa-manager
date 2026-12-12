"""Key test: `check_triage_decision` and `check_problem_risk_scores` against oracles (triage-record
spec, Change steps 2 and 3; RISK-1, RISK-2, RISK-3).

The two oracle functions below were written by a read-only Codex run given only this spec's
decisions P1-P4, Change steps 1-2 and SOP-CAPA-001 rev 0.14 §6.1-§6.5
(`logs/critique/triage-record/oracle-prompt.md`, answer `oracle-from-codex.md`; it opened no file),
copied without changing their logic. They import nothing from the repository.
"""

from __future__ import annotations

import datetime
from datetime import date, timezone

import pytest
from hypothesis import HealthCheck, given, settings, strategies as st

from capa.model import Meaning, RiskClass, Role, TriageScores, User
from capa.signatures import SimulatedIdentity, sign, signed_payload_hash
from capa.state_machine import StateMachine, TransitionRejected
from capa.triage_decision import TriageDecisionError, check_problem_risk_scores, check_triage_decision


# ===== oracle written by Codex (read-only, spec text only), logic unchanged =====

def oracle_triage(
    source: str, transition: str, params: dict, signed_on: datetime.date
) -> tuple:
    old_params = {"risk_class", "rationale"}
    if transition == "triage_duplicate":
        old_params |= {"duplicate_of"}
    elif transition == "triage_open_capa":
        old_params |= {"owner_id"}
    elif transition not in ("triage_no_action", "triage_correction_only"):
        return ("refused", "invalid_params")

    judgement_params = {
        "potential_severity",
        "exposure",
        "occurrence",
        "direct_process",
        "repeat_finding",
    }
    keys = set(params)
    is_old = keys == old_params
    is_new = keys == old_params | judgement_params

    if not (is_old or is_new):
        return ("refused", "invalid_params")

    rules_from = datetime.date(2026, 12, 6)
    if is_old:
        if signed_on >= rules_from:
            return ("refused", "risk_scores_required")
        if (
            params["risk_class"] == "high"
            and transition in ("triage_no_action", "triage_correction_only")
        ):
            return ("refused", "risk_high_requires_capa")
        return ("accepted", ("0.13", None, None, None, None, None, None))

    if signed_on < rules_from:
        return ("refused", "rules_not_in_force")

    potential = params["potential_severity"]
    occurrence = params["occurrence"]
    exposure = params["exposure"]
    direct_process = params["direct_process"]
    repeat_finding = params["repeat_finding"]

    if (
        potential not in ("1", "2", "3", "4", "5")
        or occurrence not in ("1", "2", "3", "4", "5")
        or exposure not in ("released", "contained", "unclear")
        or type(direct_process) is not bool
        or type(repeat_finding) is not bool
    ):
        return ("refused", "invalid_params")

    if source in ("complaint", "maude_report") and exposure != "released":
        return ("refused", "exposure_must_be_released")

    if source != "audit_finding" and (direct_process or repeat_finding):
        return ("refused", "audit_answer_wrong_source")

    potential = int(potential)
    occurrence = int(occurrence)
    counted = potential if exposure != "contained" else (1 if potential <= 2 else 2)
    product = counted * occurrence

    if counted >= 4 or product >= 12:
        risk_class = "high"
    elif product >= 5:
        risk_class = "medium"
    else:
        risk_class = "low"

    if risk_class == "low" and (
        (exposure == "contained" and potential >= 4) or direct_process
    ):
        risk_class = "medium"

    if params["risk_class"] != risk_class:
        return ("refused", "risk_class_mismatch")

    if transition in ("triage_no_action", "triage_correction_only"):
        if risk_class == "high":
            return ("refused", "risk_high_requires_capa")
        if direct_process and repeat_finding:
            return ("refused", "direct_repeat_requires_capa")

    return (
        "accepted",
        (
            "0.14",
            potential,
            exposure,
            counted,
            occurrence,
            direct_process,
            repeat_finding,
        ),
    )


def oracle_problem_risk(triage: tuple | None, content: dict) -> str | None:
    if triage is None or triage[0] == "0.13":
        return None

    _, _, _, counted_severity, occurrence, _, _ = triage
    severity = content["severity"]
    current_occurrence = content["occurrence"]

    if severity is None or current_occurrence is None:
        return "risk_scores_missing"

    reason = content["risk_change_reason"]
    if (
        severity != counted_severity or current_occurrence != occurrence
    ) and (reason is None or not reason.strip()):
        return "risk_change_unexplained"

    return None
# ===== end of the oracle =====


SOURCES = ("complaint", "ncr", "audit_finding", "maude_report", "trend_signal")
TRIAGES = ("triage_no_action", "triage_correction_only", "triage_duplicate", "triage_open_capa")
JUDGEMENTS = ("potential_severity", "exposure", "occurrence", "direct_process", "repeat_finding")
DATES = (date(2026, 11, 1), date(2026, 12, 4), date(2026, 12, 5), date(2026, 12, 6), date(2026, 12, 7), date(2027, 1, 1))
SCORES = st.sampled_from(("1", "2", "3", "4", "5", "0", "6", 3, " 3", None))
EXPOSURE = st.sampled_from(("released", "contained", "unclear", "Released", "", None))
ANSWER = st.sampled_from((False, True, 0, 1, None))


def old_set(transition, risk):
    params = {"risk_class": risk, "rationale": "documented rationale"}
    if transition == "triage_duplicate":
        params["duplicate_of"] = "CAPA-0001"
    if transition == "triage_open_capa":
        params["owner_id"] = "owner"
    return params


@st.composite
def triage_inputs(draw, transitions=TRIAGES + ("approve_problem_risk", "correction_verified")):
    source = draw(st.sampled_from(SOURCES + ("audit_finding",)))
    transition = draw(st.sampled_from(transitions))
    params = old_set(transition if transition in TRIAGES else "triage_no_action", draw(st.sampled_from(tuple(RiskClass))))
    shape = draw(st.sampled_from(("old", "new", "new", "new", "new", "partial", "extra")))
    if shape != "old":
        # mostly valid values, so every later check is reached; near misses now and then
        valid = draw(st.booleans())
        params.update(
            potential_severity=draw(st.sampled_from(("1", "2", "3", "4", "5"))) if valid else draw(SCORES),
            exposure=draw(st.sampled_from(("released", "contained", "unclear"))) if valid else draw(EXPOSURE),
            occurrence=draw(st.sampled_from(("1", "2", "3", "4", "5"))) if valid else draw(SCORES),
            direct_process=draw(st.booleans()) if valid else draw(ANSWER),
            repeat_finding=draw(st.booleans()) if valid else draw(ANSWER),
        )
    if shape == "new" and draw(st.integers(0, 3)) == 0:
        # a quarter of the time a direct and repeated audit finding
        source = "audit_finding"
        params.update(direct_process=True, repeat_finding=True)
    if shape == "new" and draw(st.booleans()):
        # half the time the class the oracle derives, so the outcome rules are reached often
        for risk in RiskClass:
            if oracle_triage(source, transition, dict(params, risk_class=risk), date(2026, 12, 6)) != ("refused", "risk_class_mismatch"):
                params["risk_class"] = risk
                break
    if shape == "partial":
        del params[draw(st.sampled_from(JUDGEMENTS))]
    if shape == "extra":
        params["extra"] = "x"
    return source, transition, params, draw(st.sampled_from(DATES))


def real_outcome(source, transition, params, signed_on):
    try:
        result = check_triage_decision(source, transition, dict(params), signed_on)
    except TriageDecisionError as error:
        return ("refused", error.code)
    assert type(result) is TriageScores
    return ("accepted", tuple(getattr(result, name) for name in TriageScores.__dataclass_fields__))


@pytest.mark.req("RISK-1", "RISK-2")
@settings(max_examples=1500, derandomize=True, deadline=None)
@given(triage_inputs())
def test_check_triage_decision_agrees_with_the_oracle(case):
    source, transition, params, signed_on = case
    assert real_outcome(source, transition, params, signed_on) == oracle_triage(source, transition, dict(params), signed_on)


# --- the same through StateMachine.fire ----------------------------------------------------

USERS = {
    "qam": User("qam", "QA Manager", frozenset({Role.QAM})),
    "owner": User("owner", "CAPA Owner", frozenset()),
}
IDS = {user_id: SimulatedIdentity(user) for user_id, user in USERS.items()}


def details(source):
    return {"schema_version": "1", "source": source, "received_on": "2026-11-01", "product": "Infusion pump X200",
            "lot": "L-4471", "description": "The occlusion alarm did not sound during an infusion."}


def fire(machine, record_id, transition, params):
    record = machine.events[record_id]
    digest = signed_payload_hash(record, transition, params)
    signature = sign(IDS["qam"], Role.QAM, Meaning.APPROVED, digest, machine.clock)
    return machine.fire(record_id, transition, IDS["qam"], (signature,), **params)


def machine_on(day):
    now = datetime.datetime(day.year, day.month, day.day, 12, 0, tzinfo=timezone.utc)
    machine = StateMachine(USERS, lambda: now)
    machine.receive_event(IDS["qam"], "E-0", details("ncr"))
    support = old_set("triage_open_capa", RiskClass.LOW)
    if day >= date(2026, 12, 6):
        support.update(potential_severity="1", exposure="unclear", occurrence="1", direct_process=False, repeat_finding=False)
    fire(machine, "E-0", "triage_open_capa", support)
    return machine


@pytest.mark.req("RISK-1", "RISK-2")
@settings(max_examples=400, derandomize=True, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(triage_inputs(transitions=TRIAGES))
def test_fire_agrees_with_the_oracle(case):
    source, transition, params, signed_on = case
    machine = machine_on(signed_on)
    machine.receive_event(IDS["qam"], "E-1", details(source))
    entries = len(machine.trail.entries)
    expected = oracle_triage(source, transition, dict(params), signed_on)
    try:
        fire(machine, "E-1", transition, params)
    except TransitionRejected as error:
        assert ("refused", error.code) == expected
        assert len(machine.trail.entries) == entries and "E-1" not in machine.triage_scores
        return
    assert expected[0] == "accepted"
    assert machine.triage_scores["E-1"] == TriageScores(*expected[1])
    assert machine.events["E-1"].risk_class is params["risk_class"]


# --- the problem-and-risk check ------------------------------------------------------------

TRIAGE_SCORES = st.one_of(
    st.none(),
    st.just(("0.13", None, None, None, None, None, None)),
    st.builds(
        lambda potential, exposure, occurrence, direct, repeat: (
            "0.14", potential, exposure,
            potential if exposure != "contained" else (1 if potential <= 2 else 2),
            occurrence, direct, repeat),
        st.integers(1, 5), st.sampled_from(("released", "contained", "unclear")), st.integers(1, 5),
        st.booleans(), st.booleans()),
)
CONTENT = st.fixed_dictionaries({
    "statement": st.just("The occlusion alarm did not sound."),
    "severity": st.one_of(st.none(), st.integers(1, 5)),
    "occurrence": st.one_of(st.none(), st.integers(1, 5)),
    "risk_change_reason": st.sampled_from((None, "", " ", "\t\n", "x", " new evidence ")),
})


@st.composite
def problem_cases(draw):
    triage = draw(TRIAGE_SCORES)
    value = draw(CONTENT)
    if triage is not None and triage[0] == "0.14" and draw(st.booleans()):
        # half the time the section starts from the triage's own scores
        value["severity"], value["occurrence"] = triage[3], triage[4]
    return triage, value


@pytest.mark.req("RISK-3")
@settings(max_examples=1000, derandomize=True, deadline=None)
@given(problem_cases())
def test_check_problem_risk_scores_agrees_with_the_oracle(case):
    triage, value = case
    scores = None if triage is None else TriageScores(*triage)
    try:
        check_problem_risk_scores(scores, dict(value))
        real = None
    except TriageDecisionError as error:
        real = error.code
    assert real == oracle_problem_risk(triage, dict(value))


@pytest.mark.req("RISK-3")
def test_the_generators_reach_every_outcome():
    # the generators above reach each refusal and acceptance (checked on fixed seeds)
    seen = set()

    @settings(max_examples=1500, derandomize=True, deadline=None)
    @given(triage_inputs())
    def collect(case):
        outcome = oracle_triage(*case)
        seen.add(outcome[1] if outcome[0] == "refused" else ("accepted", outcome[1][0]))

    collect()
    assert seen >= {"invalid_params", "risk_scores_required", "rules_not_in_force", "exposure_must_be_released",
                    "audit_answer_wrong_source", "risk_class_mismatch", "risk_high_requires_capa",
                    "direct_repeat_requires_capa", ("accepted", "0.13"), ("accepted", "0.14")}
    codes = set()

    @settings(max_examples=1000, derandomize=True, deadline=None)
    @given(problem_cases())
    def collect_problem(case):
        codes.add(oracle_problem_risk(*case))

    collect_problem()
    assert codes == {None, "risk_scores_missing", "risk_change_unexplained"}
