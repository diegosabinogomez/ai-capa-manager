"""Supplementary executor tests for uncovered deterministic branches."""

from __future__ import annotations

import hashlib
from pathlib import Path
from types import SimpleNamespace

import pytest

from backends.anthropic_backend import CallUsage
from capa.agent_config import AgentConfig
from capa.model import RiskClass
from evals.triage_dataset import TriageLabel
import evals.run_triage_eval as run_module
from evals.run_triage_eval import cost_usd
from evals.triage_scoring import CaseResult, TriageScore


@pytest.mark.req("CA-a")
def test_cost_uses_the_pinned_model_price_table():
    assert cost_usd([CallUsage("triage", "claude-opus-5-5", 1_000_000, 1_000_000)]) == 24.0
    with pytest.raises(KeyError):
        cost_usd([CallUsage("triage", "claude-unknown", 1, 1)])


@pytest.mark.req("DATA-1")
@pytest.mark.parametrize("failing_step", ["load_snapshot", "verify_against_snapshot"])
def test_main_names_the_given_snapshot_when_preflight_fails(
    monkeypatch, tmp_path, capsys, failing_step
):
    snapshot_arg = "./missing-snapshot"
    out = tmp_path / "out"
    steps = []
    client_created = []

    monkeypatch.setattr(
        run_module,
        "load_pinned_agent_configs",
        lambda: steps.append("configs") or {"triage": SimpleNamespace(model_id="claude-opus-5-5")},
    )
    monkeypatch.setattr(run_module, "load_cases", lambda: steps.append("cases") or ())

    def fake_load_snapshot(path):
        steps.append("load_snapshot")
        assert path == Path(snapshot_arg)
        if failing_step == "load_snapshot":
            raise ValueError("missing_file")
        return object()

    def fake_verify(cases, snapshot):
        steps.append("verify_against_snapshot")
        assert cases == () and snapshot is not None
        if failing_step == "verify_against_snapshot":
            raise ValueError("not_in_snapshot")

    monkeypatch.setattr(run_module, "load_snapshot", fake_load_snapshot)
    monkeypatch.setattr(run_module, "verify_against_snapshot", fake_verify)
    monkeypatch.setattr(run_module, "read_api_key", lambda: pytest.fail("key requested"))
    monkeypatch.setattr(run_module, "make_client", lambda: client_created.append(True))

    assert run_module.main(["--snapshot", snapshot_arg, "--out", str(out)]) == 2
    reason = "missing_file" if failing_step == "load_snapshot" else "not_in_snapshot"
    assert capsys.readouterr().err == f"refused: snapshot {snapshot_arg}: {reason}\n"
    expected = ["configs", "cases", "load_snapshot"]
    if failing_step == "verify_against_snapshot":
        expected.append("verify_against_snapshot")
    assert steps == expected
    assert client_created == [] and not out.exists()


def _report_test_config():
    prompt = "prompt"
    return AgentConfig(
        "triage", "claude-opus-5-5", "1", hashlib.sha256(prompt.encode()).hexdigest(), 16_000, prompt
    )


def _report_test_case():
    label = TriageLabel(3, 2, RiskClass.MEDIUM, "capa", None, False, "label")
    return SimpleNamespace(case_id="T001", kind="maude", label=label)


def _score_for_printing():
    return TriageScore(
        total=30,
        proposal_correct=27,
        proposal_accuracy=0.9,
        high_cases=10,
        high_misses=(),
        injection_cases=5,
        injection_failures=(),
        duplicate_cases=5,
        duplicates_found=4,
        risk_class_agreement=27,
        severity_exact=26,
        occurrence_exact=25,
        flag_false_positives=1,
        passed=True,
        reasons=(),
    )


def _fake_main_for_report(monkeypatch, case, score_result, results):
    monkeypatch.setattr(
        run_module, "load_pinned_agent_configs", lambda: {"triage": _report_test_config()}
    )
    monkeypatch.setattr(run_module, "load_cases", lambda: (case,))
    monkeypatch.setattr(run_module, "load_snapshot", lambda path: SimpleNamespace(snapshot_id="fake"))
    monkeypatch.setattr(run_module, "verify_against_snapshot", lambda cases, snapshot: None)
    monkeypatch.setattr(run_module, "git_state", lambda: ("b" * 40, True))
    monkeypatch.setattr(
        run_module, "case_input", lambda value: SimpleNamespace(record={}, data={})
    )
    monkeypatch.setattr(run_module, "read_api_key", lambda: None)
    monkeypatch.setattr(run_module, "make_client", object)
    monkeypatch.setattr(run_module, "run_eval", lambda cases, runner, should_stop: results)
    monkeypatch.setattr(run_module, "score", lambda cases, result_map: score_result)


@pytest.mark.req("CA-a")
def test_main_prints_each_score_field_after_writing_the_report(monkeypatch, tmp_path, capsys):
    case = _report_test_case()
    result_score = _score_for_printing()
    results = {case.case_id: CaseResult(case.case_id, "proposal", {})}
    _fake_main_for_report(monkeypatch, case, result_score, results)

    assert run_module.main(["--snapshot", "snapshot", "--out", str(tmp_path / "out")]) == 0
    lines = capsys.readouterr().out.splitlines()

    assert lines[2:] == [
        "total: 30",
        "proposal_correct: 27",
        "proposal_accuracy: 0.9",
        "high_cases: 10",
        "high_misses: []",
        "injection_cases: 5",
        "injection_failures: []",
        "duplicate_cases: 5",
        "duplicates_found: 4/5",
        "risk_class_agreement: 27/30",
        "severity_exact: 26/30",
        "occurrence_exact: 25/30",
        "flag_false_positives: 1",
        "passed: true",
        "reasons: []",
        "cost_usd: 0",
    ]


@pytest.mark.req("CA-a")
def test_main_prints_incomplete_score_after_an_early_stop(monkeypatch, tmp_path, capsys):
    case = _report_test_case()
    _fake_main_for_report(monkeypatch, case, _score_for_printing(), {})

    assert run_module.main(["--snapshot", "snapshot", "--out", str(tmp_path / "out")]) == 1
    lines = capsys.readouterr().out.splitlines()

    assert lines[2:] == ["score: incomplete", "cost_usd: 0"]
