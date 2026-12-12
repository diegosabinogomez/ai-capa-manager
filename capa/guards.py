"""Named guards reserved for the finer-grained CAPA specifications."""

from __future__ import annotations

import json
from typing import Callable

from capa.capa_file import parse_investigation
from capa.model import CapaRecord, Section

Guard = Callable[[object, dict[str, object]], str | None]


def _make_stub(name: str, sop_section: str) -> Guard:
    def guard(record: object, params: dict[str, object]) -> None:
        return None

    guard.__name__ = name
    guard.__doc__ = f"Placeholder for the SOP {sop_section} check; content is deferred."
    return guard


nc_disposition_linked = _make_stub("nc_disposition_linked", "§7.1.5")
complaint_record_linked = _make_stub("complaint_record_linked", "§7.1.6")
containment_decision_recorded = _make_stub("containment_decision_recorded", "§3")
not_a_nonconformity_evidence = _make_stub("not_a_nonconformity_evidence", "§3")
mdr_final_decision_linked = _make_stub("mdr_final_decision_linked", "§7.1.2")
correction_verified_with_evidence = _make_stub("correction_verified_with_evidence", "§7.1.7")
unknown_cause_justified = _make_stub("unknown_cause_justified", "§6.3")
field_containment_part806_linked = _make_stub("field_containment_part806_linked", "§7.4.4")
high_risk_no_containment_evidence = _make_stub("high_risk_no_containment_evidence", "§7.4.3")
root_cause_not_symptom = _make_stub("root_cause_not_symptom", "§7.5")


def investigation_content(record: object) -> dict | None:
    if not isinstance(record, CapaRecord):
        return None
    revisions = [revision for revision in record.revisions if revision.section == Section.INVESTIGATION]
    if not revisions:
        return None
    try:
        value = json.loads(max(revisions, key=lambda revision: revision.number).content)
        parse_investigation(value, set())
    except ValueError:
        return None
    return value


def cause_evidence_documented(record: object, params: dict[str, object]) -> str | None:
    """SOP §7.5.3, §7.5.6: a root or potential cause basis lists such a cause; every listed root and potential cause has evidence."""
    c = investigation_content(record)
    if c is None:
        return "investigation_malformed"
    basis = params["cause_basis"]
    if basis == "root_cause" and not c["root_causes"]:
        return "no_root_cause"
    if basis == "potential_cause" and not c["potential_causes"]:
        return "no_potential_cause"
    if any(not cause["evidence"] for cause in c["root_causes"] + c["potential_causes"]):
        return "cause_without_evidence"
    return None


def scope_extension_documented(record: object, params: dict[str, object]) -> str | None:
    """SOP §7.5.5: at least one scope item; each marked affected or not affected, with evidence."""
    c = investigation_content(record)
    if c is None:
        return "investigation_malformed"
    if not c["scope_extension"]:
        return "no_scope_extension"
    if any(item["affected"] is None for item in c["scope_extension"]):
        return "scope_item_undecided"
    if any(not item["evidence"] for item in c["scope_extension"]):
        return "scope_item_without_evidence"
    return None


def root_cause_not_found_documented(record: object, params: dict[str, object]) -> str | None:
    """SOP §7.5.7: a probable-cause basis records the steps, probable hypotheses not ruled out, and evidence for each one ruled out."""
    c = investigation_content(record)
    if c is None:
        return "investigation_malformed"
    b = c["root_cause_not_found"]
    if params["cause_basis"] != "probable_cause":
        return "not_found_unexpected" if b is not None else None
    if b is None:
        return "not_found_missing"
    ids = b["probable_cause_ids"]
    if not ids:
        return "no_probable_cause"
    if len(ids) != len(set(ids)):
        return "probable_cause_duplicate"
    hypotheses = {hypothesis["id"]: hypothesis for hypothesis in c["hypotheses"]}
    if any(cause_id not in hypotheses for cause_id in ids):
        return "probable_cause_unknown"
    if any(hypotheses[cause_id]["outcome"] == "ruled_out" for cause_id in ids):
        return "probable_cause_ruled_out"
    if any(hypothesis["outcome"] == "ruled_out" and not hypothesis["evidence"] for hypothesis in c["hypotheses"]):
        return "ruled_out_without_evidence"
    return None


causes_disposed = _make_stub("causes_disposed", "§7.6.1")
actions_traced_and_measurable = _make_stub("actions_traced_and_measurable", "§7.6")
impact_assessment_done = _make_stub("impact_assessment_done", "§7.6.3")
change_requests_approved_and_verified = _make_stub("change_requests_approved_and_verified", "§7.6.4")
field_action_part806_linked = _make_stub("field_action_part806_linked", "§7.6.6")
effectiveness_window_elapsed = _make_stub("effectiveness_window_elapsed", "§7.8")
review_report_attached = _make_stub("review_report_attached", "§7.9.1")
no_blocking_review_gaps = _make_stub("no_blocking_review_gaps", "§7.9.2")
communication_record_linked = _make_stub("communication_record_linked", "§7.9.3")
risk_file_update_linked = _make_stub("risk_file_update_linked", "§7.9.6")
cancellation_transfers_accepted = _make_stub("cancellation_transfers_accepted", "§7.10.2")
opened_in_error_evidence = _make_stub("opened_in_error_evidence", "§7.10.2")

DEFAULT_GUARDS: dict[str, Guard] = {
    name: globals()[name] for name in (
        "nc_disposition_linked", "complaint_record_linked", "containment_decision_recorded",
        "not_a_nonconformity_evidence", "mdr_final_decision_linked",
        "correction_verified_with_evidence", "unknown_cause_justified",
        "field_containment_part806_linked", "high_risk_no_containment_evidence",
        "root_cause_not_symptom", "cause_evidence_documented", "scope_extension_documented", "root_cause_not_found_documented",
        "causes_disposed", "actions_traced_and_measurable", "impact_assessment_done",
        "change_requests_approved_and_verified", "field_action_part806_linked",
        "effectiveness_window_elapsed", "review_report_attached", "no_blocking_review_gaps",
        "communication_record_linked", "risk_file_update_linked", "cancellation_transfers_accepted",
        "opened_in_error_evidence",
    )
}
