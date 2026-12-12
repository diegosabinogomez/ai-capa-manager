"""Plain words used by the offline Streamlit demonstration."""

from __future__ import annotations

from types import MappingProxyType
from typing import Mapping

from capa.model import CapaState, EventState, Section


SECTION_NAMES: Mapping[Section, str] = MappingProxyType({
    Section.PROBLEM_RISK: "Problem and risk",
    Section.CONTAINMENT: "Containment",
    Section.INVESTIGATION: "Investigation",
    Section.ACTION_PLAN: "Action plan",
    Section.IMPLEMENTATION: "Implementation",
    Section.EFFECTIVENESS: "Effectiveness",
})

STATE_NAMES: Mapping[str, str] = MappingProxyType({
    EventState.TRIAGE_REVIEW.value: "Triage review",
    EventState.CORRECTION_OPEN.value: "Correction open",
    EventState.EVENT_CLOSED.value: "Event closed",
    EventState.LINKED_TO_CAPA.value: "Linked to a CAPA",
    EventState.CAPA_OPENED.value: "CAPA opened",
    CapaState.PROBLEM_RISK.value: "Section 1 of 6: Problem and risk",
    CapaState.CONTAINMENT.value: "Section 2 of 6: Containment",
    CapaState.INVESTIGATION.value: "Section 3 of 6: Investigation",
    CapaState.ACTION_PLANNING.value: "Section 4 of 6: Action plan",
    CapaState.IMPLEMENTATION.value: "Section 5 of 6: Implementation",
    CapaState.EFFECTIVENESS_PENDING.value: "Effectiveness review pending",
    CapaState.EFFECTIVENESS_REVIEW.value: "Section 6 of 6: Effectiveness",
    CapaState.CLOSURE_REVIEW.value: "Closure review",
    CapaState.CLOSURE_APPROVAL.value: "Closure approval",
    CapaState.CLOSED.value: "Closed",
    CapaState.CANCELLED.value: "Cancelled",
})

TRANSITION_NAMES: Mapping[str, str] = MappingProxyType({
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
})

WRITE_SECTION = "write_section"
ACTION_NAMES: Mapping[str, str] = MappingProxyType({WRITE_SECTION: "Write and save this section", **TRANSITION_NAMES})

PARAM_NAMES: Mapping[str, str] = MappingProxyType({
    "risk_class": "Risk class",
    "potential_severity": "Potential severity (1-5)",
    "exposure": "Exposure",
    "occurrence": "Occurrence O (1-5)",
    "direct_process": "Direct process",
    "repeat_finding": "Repeat finding",
    "rationale": "Rationale",
    "owner_id": "Owner",
    "duplicate_of": "Duplicate of",
    "containment_needed": "Containment needed",
    "cause_basis": "Cause basis",
    "trigger": "Trigger",
    "result": "Result",
    "reason": "Reason",
    "comment": "Comment",
    "target_section": "Target section",
})

FIELD_OVERRIDES: Mapping[str, str] = MappingProxyType({
    "statement": "Problem statement",
    "severity": "Severity S, counted (1-5)",
    "occurrence": "Occurrence O (1-5)",
    "risk_change_reason": "Reason for a risk change from triage",
    "texts": "Text (one per line)",
    "evidence": "Evidence (one per line)",
    "cause_ids": "Cause ids (one per line)",
    "action_ids": "Action ids (one per line)",
    "check_ids": "Check ids (one per line)",
    "probable_cause_ids": "Probable cause ids (one per line)",
    "root_cause_not_found": "Root cause not found",
    "risk_file_update": "Risk file update",
    "done_on": "Done on",
})

CODE_WORDS: Mapping[str, str] = MappingProxyType({
    "agent_not_allowed": "An agent cannot make this decision.",
    "unknown_actor": "The acting person is not known.",
    "wrong_role": "This person may not take this action.",
    "invalid_params": "One or more values are not valid.",
    "unknown_record": "This record was not found.",
    "forbidden_transition": "This action is not available here.",
    "revision_locked": "This section revision is no longer open for editing.",
    "risk_high_requires_capa": "A high-risk event requires a CAPA.",
    "risk_scores_required": "Triage scores are required under these rules.",
    "rules_not_in_force": "These triage rules were not yet in force.",
    "exposure_must_be_released": "Complaints and MAUDE reports must be recorded as released.",
    "audit_answer_wrong_source": "Audit-finding answers apply only to audit findings.",
    "risk_class_mismatch": "The risk class does not match the signed scores.",
    "direct_repeat_requires_capa": "A direct and repeated audit finding requires a CAPA.",
    "risk_scores_missing": "Severity and occurrence must confirm the signed triage scores.",
    "risk_change_unexplained": "Explain why the risk scores changed from triage.",
    "guard_failed": "A required check did not pass.",
    "invalid_signature": "The signature is not valid.",
    "separation_of_duties": "The required signers must be different people.",
    "missing_signature": "A required signature is missing.",
    "unknown_basis": "The required basis is not known.",
    "unknown_user": "This demo user is not known.",
    "missing_record": "This record was not found.",
    "wrong_state": "This action is not available in this record's current state.",
    "source_not_triaged": "The triage agent does not assess trend signals.",
    "no_triage_scores": "This CAPA has no stored triage scores for the review input.",
    "bad_view": "The stored investigation view is not valid for the RCA agent.",
    "bad_capa_file": "The stored CAPA file is not valid for the review agent.",
    "unknown_agent": "This agent is not available.",
    "no_api_key": "Live agents are not available because there is no API key.",
    "confirmation_used": "This call confirmation was already used.",
    "confirmation_stale": "This call confirmation no longer matches the record.",
    "invalid_input": "The agent input is not valid.",
    "backend_error": "The agent service did not return an answer.",
    "invalid_output": "The agent answer was not valid.",
    "signers_mismatch": "The selected signers do not match the required signatures.",
    "missing_signer": "Pick every required signer first.",
    "invalid_content": "The section content is not valid.",
    "bad_form": "A form value has the wrong type.",
    "bad_shape": "The event details have the wrong shape.",
    "bad_version": "The event details version is not supported.",
    "bad_source": "The event source is not valid.",
    "bad_date": "The received date is not valid.",
    "future_date": "The received date cannot be in the future.",
    "bad_product": "The product is not valid.",
    "bad_lot": "The lot is not valid.",
    "bad_description": "The description is not valid.",
    "missing_input": "Fill in first.",
    "section_empty": "Nothing is written in this section yet: its author must fill it in and save it first.",
    "section_invalid": "The saved section is incomplete or not valid: its author must correct it and save it first.",
    "nothing_to_return": "Nothing new was saved since this section was opened, so there is nothing to return.",
})


def humanize(name: str) -> str:
    value = name.replace("_", " ")
    return value[:1].upper() + value[1:]


def field_label(name: str) -> str:
    if "." in name:
        parent, child = name.split(".", 1)
        return f"{field_label(parent)} — {field_label(child)}"
    return FIELD_OVERRIDES.get(name, humanize(name))


def refusal_words(code: str, detail: str = "") -> str:
    if code == "invalid_params" and detail in CODE_WORDS:
        return CODE_WORDS[detail]
    if code == "missing_input":
        names = [PARAM_NAMES.get(name, field_label(name)) for name in detail.split(",") if name]
        return f"Fill in first: {', '.join(names)}" if names else CODE_WORDS[code]
    return CODE_WORDS.get(code, "The action was refused.")


def plain_value(value: object) -> str:
    if value is None:
        return "—"
    if value is True:
        return "yes"
    if value is False:
        return "no"
    if isinstance(value, list):
        return "; ".join(plain_value(item) for item in value)
    if isinstance(value, Mapping):
        return "; ".join(f"{humanize(str(key))}: {plain_value(item)}" for key, item in value.items())
    return str(value)


def answer_report(output: Mapping) -> tuple[tuple[str, object], ...]:
    blocks = []
    for key, value in output.items():
        label = humanize(str(key))
        if isinstance(value, list) and value and all(isinstance(item, Mapping) for item in value):
            rows = tuple({humanize(str(name)): plain_value(item) for name, item in row.items()} for row in value)
            blocks.append(("table", (label, rows)))
        else:
            blocks.append(("line", f"{label}: {plain_value(value)}"))
    return tuple(blocks)
