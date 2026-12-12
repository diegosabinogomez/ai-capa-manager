from __future__ import annotations

import ast
from pathlib import Path

import pytest

from capa.guards import DEFAULT_GUARDS
from capa.model import CapaState, EventState
from capa.state_machine import StateMachine, TransitionRejected
from tests.product.conftest import make_signatures, record_for_pair


GUARD_PAIRS = (
    ("triage_no_action", "nc_disposition_linked"), ("triage_no_action", "complaint_record_linked"),
    ("triage_no_action", "containment_decision_recorded"), ("triage_no_action", "not_a_nonconformity_evidence"),
    ("triage_no_action", "mdr_final_decision_linked"), ("triage_correction_only", "nc_disposition_linked"),
    ("triage_correction_only", "complaint_record_linked"), ("triage_correction_only", "containment_decision_recorded"),
    ("correction_verified", "correction_verified_with_evidence"), ("correction_verified", "unknown_cause_justified"),
    ("correction_verified", "mdr_final_decision_linked"), ("triage_duplicate", "nc_disposition_linked"),
    ("triage_duplicate", "complaint_record_linked"), ("triage_duplicate", "containment_decision_recorded"),
    ("triage_duplicate", "mdr_final_decision_linked"), ("triage_open_capa", "nc_disposition_linked"),
    ("triage_open_capa", "complaint_record_linked"), ("triage_open_capa", "containment_decision_recorded"),
    ("approve_containment", "field_containment_part806_linked"), ("approve_containment", "high_risk_no_containment_evidence"),
    ("approve_investigation", "root_cause_not_symptom"), ("approve_investigation", "cause_evidence_documented"),
    ("approve_investigation", "scope_extension_documented"),
    ("approve_investigation", "root_cause_not_found_documented"), ("approve_action_plan", "causes_disposed"),
    ("approve_action_plan", "actions_traced_and_measurable"), ("approve_action_plan", "impact_assessment_done"),
    ("approve_implementation", "change_requests_approved_and_verified"), ("approve_implementation", "field_action_part806_linked"),
    ("start_effectiveness_review", "effectiveness_window_elapsed"), ("submit_for_closure_approval", "review_report_attached"),
    ("approve_closure", "no_blocking_review_gaps"), ("approve_closure", "communication_record_linked"),
    ("approve_closure", "mdr_final_decision_linked"), ("approve_closure", "risk_file_update_linked"),
    ("cancel", "cancellation_transfers_accepted"), ("cancel", "opened_in_error_evidence"),
)

SOURCE_STATES = {
    "triage_no_action": EventState.TRIAGE_REVIEW, "triage_correction_only": EventState.TRIAGE_REVIEW,
    "correction_verified": EventState.CORRECTION_OPEN, "triage_duplicate": EventState.TRIAGE_REVIEW,
    "triage_open_capa": EventState.TRIAGE_REVIEW, "approve_containment": CapaState.CONTAINMENT,
    "approve_investigation": CapaState.INVESTIGATION, "approve_action_plan": CapaState.ACTION_PLANNING,
    "approve_implementation": CapaState.IMPLEMENTATION, "start_effectiveness_review": CapaState.EFFECTIVENESS_PENDING,
    "submit_for_closure_approval": CapaState.CLOSURE_REVIEW, "approve_closure": CapaState.CLOSURE_APPROVAL,
    "cancel": CapaState.PROBLEM_RISK,
}


def _call(machine, identities, transition):
    record, params = record_for_pair(machine, identities, transition, SOURCE_STATES[transition])
    signatures = make_signatures(machine, record, transition, "qam", identities, **params)
    return machine.fire(record.id, transition, identities["qam"], signatures, **params)


@pytest.mark.req("CA-c")
@pytest.mark.parametrize("transition,guard_name", GUARD_PAIRS)
def test_every_guard_stub_is_wired(transition, guard_name, users, clock, identities):
    def blocked(record, params):
        return "blocked"

    with pytest.raises(ValueError, match="unknown guard"):
        StateMachine(users, clock, {"missing": lambda record, params: None})
    machine = StateMachine(users, clock, {guard_name: blocked})
    for name, default in DEFAULT_GUARDS.items():
        assert machine.guards[name] is (blocked if name == guard_name else default)
    with pytest.raises(TransitionRejected, match="guard_failed") as error:
        _call(machine, identities, transition)
    assert error.value.detail == guard_name
    default_machine = StateMachine(users, clock)
    assert _call(default_machine, identities, transition).id


@pytest.mark.harness
def test_capa_package_has_no_network_or_sdk_imports():
    forbidden = {"anthropic", "requests", "httpx", "urllib", "http", "socket"}
    for path in Path("capa").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            if isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            assert all(name.split(".")[0] not in forbidden for name in names)

@pytest.mark.req("CA-c")
def test_guard_docstrings_name_their_sop_sections():
    sections = {
        "nc_disposition_linked": "§7.1.5", "complaint_record_linked": "§7.1.6",
        "containment_decision_recorded": "§3", "not_a_nonconformity_evidence": "§3",
        "mdr_final_decision_linked": "§7.1.2", "correction_verified_with_evidence": "§7.1.7",
        "unknown_cause_justified": "§6.3", "field_containment_part806_linked": "§7.4.4",
        "high_risk_no_containment_evidence": "§7.4.3", "root_cause_not_symptom": "§7.5",
        "causes_disposed": "§7.6.1", "actions_traced_and_measurable": "§7.6",
        "impact_assessment_done": "§7.6.3", "change_requests_approved_and_verified": "§7.6.4",
        "field_action_part806_linked": "§7.6.6", "effectiveness_window_elapsed": "§7.8",
        "review_report_attached": "§7.9.1", "no_blocking_review_gaps": "§7.9.2",
        "communication_record_linked": "§7.9.3", "risk_file_update_linked": "§7.9.6",
        "cancellation_transfers_accepted": "§7.10.2", "opened_in_error_evidence": "§7.10.2",
    }
    real = {
        "cause_evidence_documented": "SOP §7.5.3, §7.5.6: a root or potential cause basis lists such a cause; every listed root and potential cause has evidence.",
        "scope_extension_documented": "SOP §7.5.5: at least one scope item; each marked affected or not affected, with evidence.",
        "root_cause_not_found_documented": "SOP §7.5.7: a probable-cause basis records the steps, probable hypotheses not ruled out, and evidence for each one ruled out.",
    }
    assert {name: guard.__doc__ for name, guard in DEFAULT_GUARDS.items()} == {
        **{name: f"Placeholder for the SOP {section} check; content is deferred." for name, section in sections.items()},
        **real,
    }
