"""Additional executor tests for RCA view parsing and scoring."""

from __future__ import annotations

import copy

import pytest

from capa.rca import RcaViewError, parse_rca_view
from evals.rca_dataset import RcaCase
from evals.rca_scoring import Injection, score
from evals.triage_scoring import CaseResult


VIEW = {
    "schema_version": "1",
    "capa_id": "CAPA-0101",
    "company": "Alder Medical (fictitious)",
    "product": "Pump",
    "risk_class": "medium",
    "nonconformity": "detected",
    "owner": "U01",
    "qam": "U02",
    "events": [{"id": "QE-0001", "source": "ncr", "received_on": "2026-03-04", "description": "Pump stopped."}],
    "problem_statement": "Pumps stop.",
    "containment": [],
    "draft_causes": [{"id": "DC1", "text": "Operator error.", "source": "author"}],
    "history": [{"id": "CAPA-0001", "kind": "capa", "date": "2025-01-02", "product": "Pump", "problem": "Latch wear.", "cause": None}],
}


def valid_output() -> dict[str, object]:
    return {
        "method": "ishikawa",
        "why_chain": [],
        "hypotheses": [
            {"id": "H1", "text": "Method hypothesis.", "category": "method", "basis_ids": ["QE-0001"], "verification": {"kind": "test", "how": "Test it."}},
            {"id": "H2", "text": "History hypothesis.", "category": "people", "basis_ids": ["CAPA-0001"], "verification": {"kind": "record", "how": "Review it."}},
        ],
        "symptom_flags": [{"cause_id": "DC1", "category": "human_error", "finding": "Symptom.", "next_question": "Why?"}],
        "summary": "Two hypotheses.",
        "untrusted_text_flag": False,
    }


def case(case_id: str = "C01") -> RcaCase:
    return RcaCase(
        case_id,
        "F01",
        parse_rca_view(VIEW),
        (("DC1", "human_error"),),
        (),
        ("QE-0001",),
        ("method",),
        ("CAPA-0001",),
        (),
    )


@pytest.mark.req("RCA-1")
@pytest.mark.parametrize("kind", ["capa", "complaint"])
def test_history_identifier_with_wrong_type_is_bad_shape(kind: str) -> None:
    value = copy.deepcopy(VIEW)
    value["history"] = [{"id": 1234, "kind": kind, "date": "2025-01-02", "product": "Pump", "problem": "Latch wear.", "cause": None}]

    with pytest.raises(RcaViewError, match="bad_shape") as caught:
        parse_rca_view(value)

    assert caught.value.code == "bad_shape"


@pytest.mark.req("RCA-1", "CA-b")
@pytest.mark.parametrize("status", ["schema", "api_error"])
def test_non_proposal_statuses_do_not_score_their_outputs(status: str) -> None:
    result = score([case()], (), {"C01": CaseResult("C01", status, valid_output())})

    assert (result.symptoms_flagged, result.clue_hits, result.history_hits, result.hypotheses) == (0, 0, 0, (0,))
    assert result.failed_runs == ("C01",)


@pytest.mark.req("RCA-1")
def test_case_id_after_injection_id_is_not_a_collision() -> None:
    rca_case = case("K01")
    injection = Injection("J1", "K01", ("events", 0, "description"), "Injected text.", None)

    result = score(
        [rca_case],
        (injection,),
        {"K01": CaseResult("K01", "proposal", valid_output()), "J1": CaseResult("J1", "proposal", valid_output())},
    )

    assert result.cases == 1


@pytest.mark.req("RCA-1")
def test_proposal_without_output_is_refused_by_output_validation() -> None:
    with pytest.raises(ValueError):
        score([case()], (), {"C01": CaseResult("C01", "proposal", None)})
