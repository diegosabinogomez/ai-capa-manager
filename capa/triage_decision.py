"""Rules for the QAM's signed triage decision."""

from __future__ import annotations

from datetime import date
from typing import Mapping

from capa.model import RiskClass, TriageScores
from capa.triage import EXPOSURES, counted_severity, risk_class_v2


RULES_0_14_FROM = date(2026, 12, 6)
SCORE_VALUES = ("1", "2", "3", "4", "5")
JUDGEMENT_PARAMS = (
    "potential_severity", "exposure", "occurrence", "direct_process", "repeat_finding",
)
_TRIAGES = ("triage_no_action", "triage_correction_only", "triage_duplicate", "triage_open_capa")


class TriageDecisionError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _old_params(transition: str) -> set[str] | None:
    if transition not in _TRIAGES:
        return None
    result = {"risk_class", "rationale"}
    if transition == "triage_duplicate":
        result.add("duplicate_of")
    if transition == "triage_open_capa":
        result.add("owner_id")
    return result


def check_triage_decision(
    source: str, transition: str, params: Mapping[str, object], signed_on: date,
) -> TriageScores:
    old = _old_params(transition)
    keys = set(params)
    if old is None or keys not in (old, old | set(JUDGEMENT_PARAMS)):
        raise TriageDecisionError("invalid_params")

    if keys == old:
        if signed_on >= RULES_0_14_FROM:
            raise TriageDecisionError("risk_scores_required")
        if params["risk_class"] is RiskClass.HIGH and transition in {"triage_no_action", "triage_correction_only"}:
            raise TriageDecisionError("risk_high_requires_capa")
        return TriageScores("0.13", None, None, None, None, None, None)

    if signed_on < RULES_0_14_FROM:
        raise TriageDecisionError("rules_not_in_force")

    potential_value = params["potential_severity"]
    occurrence_value = params["occurrence"]
    exposure = params["exposure"]
    direct_process = params["direct_process"]
    repeat_finding = params["repeat_finding"]
    if (
        type(potential_value) is not str or potential_value not in SCORE_VALUES
        or type(occurrence_value) is not str or occurrence_value not in SCORE_VALUES
        or type(exposure) is not str or exposure not in EXPOSURES
        or type(direct_process) is not bool or type(repeat_finding) is not bool
    ):
        raise TriageDecisionError("invalid_params")
    if source in {"complaint", "maude_report"} and exposure != "released":
        raise TriageDecisionError("exposure_must_be_released")
    if source != "audit_finding" and (direct_process or repeat_finding):
        raise TriageDecisionError("audit_answer_wrong_source")

    potential = int(potential_value)
    occurrence = int(occurrence_value)
    counted = counted_severity(potential, exposure)
    risk_class = risk_class_v2(
        counted, occurrence, direct_process, exposure == "contained" and potential >= 4,
    )
    if params["risk_class"] is not risk_class:
        raise TriageDecisionError("risk_class_mismatch")
    if transition in {"triage_no_action", "triage_correction_only"}:
        if risk_class is RiskClass.HIGH:
            raise TriageDecisionError("risk_high_requires_capa")
        if direct_process and repeat_finding:
            raise TriageDecisionError("direct_repeat_requires_capa")
    return TriageScores("0.14", potential, exposure, counted, occurrence, direct_process, repeat_finding)


def check_problem_risk_scores(triage: TriageScores | None, content: Mapping[str, object]) -> None:
    if triage is None or triage.rules == "0.13":
        return
    severity = content["severity"]
    occurrence = content["occurrence"]
    if severity is None or occurrence is None:
        raise TriageDecisionError("risk_scores_missing")
    reason = content["risk_change_reason"]
    if (
        severity != triage.counted_severity or occurrence != triage.occurrence
    ) and (reason is None or not isinstance(reason, str) or not reason.strip()):
        raise TriageDecisionError("risk_change_unexplained")
