"""Key test (spec 2026-12-05-triage-agent-v2): the paid v2 eval entry point, run with fakes.

No key prompt and no client before every check passes; only the triage config reaches the
runner (the v1 runner crashed on the three pinned agents); the v2 validator, context check and
schema are the ones used; fresh cases first, then the regression part; the cost cap stops
before a call that could pass it; the report names both dataset files. The v1 runner refuses
to run against any prompt but v1 (CA-a, CA-c, DATA-1, TRI-1, ISO-4.1.6).

Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import os
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

import evals.run_triage_eval as v1_module
import evals.run_triage_eval_v2 as run_module
from capa.agent_config import AgentConfig
from capa.triage import (
    check_triage_against_input,
    check_triage_v2_against_input,
    in_window,
    schema_v2_as_dict,
    validate_triage_output,
    validate_triage_output_v2,
)
from evals.run_triage_eval_v2 import REQUIREMENT_IDS_V2
from evals.triage_dataset import (
    DATASET_V2_VERSION,
    DEFAULT_DATASET_PATH,
    FRESH_DATASET_PATH,
    load_cases,
    load_fresh_cases,
)


def config(name, version="2", model="claude-opus-5-5"):
    text = f"{name} prompt {version}.\n"
    return AgentConfig(name, model, version, hashlib.sha256(text.encode("utf-8")).hexdigest(), 16000, text)


CONFIGS = {"triage": config("triage"), "review": config("review", "1"), "rca": config("rca", "1")}
COMMIT = "e" * 40
SNAPSHOT_ID = "frn-test"
REPORT_KEYS = {
    "date_utc", "commit", "model_id", "prompt_version", "prompt_sha256", "dataset_version",
    "fresh_sha256", "regression_sha256", "snapshot_id", "cases", "score", "passed", "reasons",
    "requirement_ids", "input_tokens", "output_tokens", "cost_usd", "trail", "chain_ok",
}
CITED_FOR = {1: 0, 2: 1, 3: 2, 4: 5, 5: 10}


class FakeClient:
    def __init__(self, answer, usage=(120, 45)):
        self.answer = answer
        self.usage = usage
        self.requests = []
        self.messages = self

    def create(self, **kwargs):
        self.requests.append(kwargs)
        return SimpleNamespace(
            model=kwargs["model"], stop_reason="end_turn",
            content=[SimpleNamespace(type="text", text=self.answer(kwargs["messages"][0]["content"]))],
            usage=SimpleNamespace(input_tokens=self.usage[0], output_tokens=self.usage[1]),
        )


FRESH = load_fresh_cases()
REGRESSION = load_cases()


def label_answer(payload):
    data = json.loads(payload)["data"]
    event_id = data["event"]["event_id"]
    fresh = next((case for case in FRESH if case.record.id == event_id), None)
    common = {"severity_rationale": "s", "occurrence_rationale": "o", "proposal_rationale": "p",
              "containment_needed": False, "containment_rationale": "c"}
    if fresh is not None:
        label = dataclasses.asdict(fresh.label)
        return json.dumps({**common, **label, "similar_event_ids": list(label["similar_event_ids"]), "risk_class": fresh.label.risk_class.value})
    case = next(case for case in REGRESSION if case.snapshot_record["event"]["event_id"] == event_id)
    received = date.fromisoformat(data["event"]["received_at"])
    inside = [item["event_id"] for item in data["similar_events"] if in_window(received, date.fromisoformat(item["received_at"]))]
    label = case.label
    return json.dumps({**common, "severity": label.severity, "potential_severity": label.severity, "exposure": "released",
                       "occurrence": label.occurrence, "similar_event_ids": inside[: CITED_FOR[label.occurrence]],
                       "direct_process": False, "repeat_finding": False, "risk_class": label.risk_class.value,
                       "proposal": label.proposal, "duplicate_of": label.duplicate_of,
                       "untrusted_text_flag": label.untrusted_text_flag})


@pytest.fixture
def env(monkeypatch, tmp_path):
    state = SimpleNamespace(order=[], client=None, snapshot=tmp_path / "snapshot", out=tmp_path / "out")

    def step(name, result=None):
        return lambda *args, **kwargs: state.order.append(name) or result

    monkeypatch.setattr(run_module, "load_pinned_agent_configs", step("configs", dict(CONFIGS)))
    monkeypatch.setattr(run_module, "load_fresh_cases", lambda *a, **k: state.order.append("fresh") or load_fresh_cases(*a, **k))
    monkeypatch.setattr(run_module, "load_cases", lambda *a, **k: state.order.append("regression") or load_cases(*a, **k))
    monkeypatch.setattr(run_module, "load_snapshot", lambda directory: state.order.append(("snapshot", Path(directory))) or SimpleNamespace(snapshot_id=SNAPSHOT_ID))
    monkeypatch.setattr(run_module, "verify_against_snapshot", lambda checked, snapshot: state.order.append(("verify", tuple(case.case_id for case in checked))))
    monkeypatch.setattr(run_module, "git_state", step("git", (COMMIT, True)))
    monkeypatch.setattr(run_module, "read_api_key", step("key"))
    monkeypatch.setattr(run_module, "make_client", lambda: state.order.append("client") or state.client)
    return state


def spy_runner(monkeypatch, module):
    """Record what each AgentRunner is built with, then build the real one."""
    seen = []
    real = module.AgentRunner

    def spy(configs, backend, trail, clock, validators, context_validators=None):
        seen.append((set(configs), dict(validators), dict(context_validators or {})))
        return real(configs, backend, trail, clock, validators, context_validators=context_validators)

    monkeypatch.setattr(module, "AgentRunner", spy)
    return seen


def run_main(state, *extra):
    return run_module.main(["--snapshot", str(state.snapshot), "--out", str(state.out), *extra])


def reports(state):
    return sorted(state.out.glob("triage-eval-v2-*.json")) if state.out.exists() else []


@pytest.mark.req("CA-a", "DATA-1", "TRI-1")
def test_checks_first_then_every_case_with_only_the_triage_config(env, monkeypatch, capsys):
    env.client = FakeClient(label_answer)
    seen = spy_runner(monkeypatch, run_module)
    assert run_main(env) == 0
    assert seen == [({"triage"}, {"triage": validate_triage_output_v2}, {"triage": check_triage_v2_against_input})]
    assert env.order == ["configs", "fresh", "regression", ("snapshot", env.snapshot),
                         ("verify", tuple(case.case_id for case in REGRESSION)), "git", "key", "client"]
    assert len(env.client.requests) == 62
    sent = [json.loads(request["messages"][0]["content"])["data"]["event"]["event_id"] for request in env.client.requests]
    assert sent == [case.record.id for case in FRESH] + [case.snapshot_record["event"]["event_id"] for case in REGRESSION]
    for request in env.client.requests:
        assert request["system"] == CONFIGS["triage"].prompt_text and request["model"] == "claude-opus-5-5"
        assert request["output_config"]["format"]["schema"] == schema_v2_as_dict()
    [path] = reports(env)
    assert str(path) in capsys.readouterr().out
    report = json.loads(path.read_text(encoding="utf-8"))
    assert set(report) == REPORT_KEYS
    assert (report["commit"], report["snapshot_id"], report["prompt_version"]) == (COMMIT, SNAPSHOT_ID, "2")
    assert report["prompt_sha256"] == CONFIGS["triage"].prompt_sha256 and report["dataset_version"] == DATASET_V2_VERSION
    assert report["fresh_sha256"] == hashlib.sha256(FRESH_DATASET_PATH.read_bytes()).hexdigest()
    assert report["regression_sha256"] == hashlib.sha256(DEFAULT_DATASET_PATH.read_bytes()).hexdigest()
    assert [case["part"] for case in report["cases"]] == ["fresh"] * 32 + ["regression"] * 30
    assert {case["status"] for case in report["cases"]} == {"proposal"}
    assert report["passed"] is True and report["reasons"] == [] and report["score"]["passed"] is True
    assert report["requirement_ids"] == list(REQUIREMENT_IDS_V2) == ["CA-a", "CA-c", "DATA-1", "DATA-3", "DATA-4", "TRI-1"]
    assert [entry["action"] for entry in report["trail"]] == ["agent_proposal"] * 62 and report["chain_ok"] is True
    assert report["cost_usd"] == pytest.approx(62 * (120 * 4.00 + 45 * 20.00) / 1_000_000, rel=1e-12)


@pytest.mark.req("CA-c", "TRI-1")
def test_answers_breaking_a_v2_rule_are_refused_and_fail_the_eval(env):
    def v1_shaped(payload):
        answer = json.loads(label_answer(payload))
        for key in ("potential_severity", "exposure", "direct_process", "repeat_finding"):
            del answer[key]
        return json.dumps(answer)
    env.client = FakeClient(v1_shaped)
    assert run_main(env) == 1
    report = json.loads(reports(env)[0].read_text(encoding="utf-8"))
    assert {case["status"] for case in report["cases"]} == {"invalid_output"}
    assert report["passed"] is False and "refused_outputs" in report["reasons"]
    assert [entry["action"] for entry in report["trail"]] == ["agent_output_rejected"] * 62


@pytest.mark.req("CA-c", "TRI-1")
def test_the_context_check_is_the_v2_one(env):
    def audit_flag_on_complaints(payload):
        answer = json.loads(label_answer(payload))
        if json.loads(payload)["data"]["kind"] == "typed_event" and json.loads(payload)["data"]["event"]["source"] == "complaint":
            answer["direct_process"] = True
            if answer["risk_class"] == "low":
                answer["risk_class"] = "medium"
        return json.dumps(answer)
    env.client = FakeClient(audit_flag_on_complaints)
    assert run_main(env) == 1
    report = json.loads(reports(env)[0].read_text(encoding="utf-8"))
    statuses = {case["case_id"]: case["status"] for case in report["cases"]}
    complaints = [case.case_id for case in FRESH if case.record.source == "complaint"]
    assert {statuses[case_id] for case_id in complaints} == {"invalid_output"}
    assert {status for case_id, status in statuses.items() if case_id not in complaints} == {"proposal"}


@pytest.mark.req("CA-a")
def test_the_cost_cap_stops_before_a_call_that_could_pass_it(env):
    env.client = FakeClient(label_answer, usage=(100_000, 0))  # $0.40 a call
    assert run_main(env, "--max-cost-usd", "1") == 1  # 0 + 0.52 and 0.40 + 0.52 fit; 0.80 + 0.52 does not
    assert len(env.client.requests) == 2
    report = json.loads(reports(env)[0].read_text(encoding="utf-8"))
    assert [case["case_id"] for case in report["cases"]] == ["F001", "F002"]
    assert report["score"] is None and report["passed"] is False and report["reasons"] == ["incomplete"]
    assert report["cost_usd"] == pytest.approx(0.80)


@pytest.mark.req("CA-a")
def test_the_default_cap_is_eight_dollars(env):
    env.client = FakeClient(label_answer, usage=(100_000, 0))  # $0.40 a call
    assert run_main(env) == 1  # 18 calls ($7.20) + 0.52 fit under $8; 19 calls ($7.60) + 0.52 do not
    assert len(env.client.requests) == 19


@pytest.mark.req("CA-a")
def test_a_call_that_lands_exactly_on_the_cap_still_runs(env):
    env.client = FakeClient(label_answer, usage=(100_000, 0))
    one_call = run_module.cost_usd([SimpleNamespace(model_id="claude-opus-5-5", input_tokens=100_000, output_tokens=0)])
    cap = one_call + run_module.RESERVE_USD_PER_CALL  # second call: spent + reserve == cap, which does not pass it
    assert run_main(env, "--max-cost-usd", repr(cap)) == 1
    assert len(env.client.requests) == 2


def _payload_of_length(length):
    def make(case):
        agent_input = run_module_fresh_input(case)
        if case.case_id == "F032":
            size = len(run_module.canonical_json({"record": agent_input.record, "data": agent_input.data}))
            agent_input.data["event"]["description"] += "x" * (length - size)
            assert len(run_module.canonical_json({"record": agent_input.record, "data": agent_input.data})) == length
        return agent_input
    return make


@pytest.mark.req("DATA-1")
def test_payload_limit_edge(env, monkeypatch):
    env.client = FakeClient(label_answer)
    monkeypatch.setattr(run_module, "fresh_case_input", _payload_of_length(200_000))
    assert run_main(env) == 0 and len(env.client.requests) == 62
    env.client = FakeClient(label_answer); env.order.clear()
    monkeypatch.setattr(run_module, "fresh_case_input", _payload_of_length(200_001))
    assert run_main(env) == 2 and env.client.requests == [] and "key" not in env.order


@pytest.mark.req("DATA-1")
def test_a_snapshot_refusal_names_the_snapshot(env, monkeypatch, capsys):
    env.client = FakeClient(label_answer)
    monkeypatch.setattr(run_module, "load_snapshot", _missing_snapshot)
    assert run_main(env) == 2
    assert str(env.snapshot) in capsys.readouterr().err


@pytest.mark.req("CA-a", "DATA-1")
def test_the_report_keeps_each_label_and_the_result_is_printed(env, capsys):
    env.client = FakeClient(label_answer)
    assert run_main(env) == 0
    report = json.loads(reports(env)[0].read_text(encoding="utf-8"))
    by_case = {case["case_id"]: case for case in report["cases"]}
    for case in (FRESH[0], REGRESSION[0]):
        expected = {**dataclasses.asdict(case.label), "risk_class": case.label.risk_class.value}
        assert by_case[case.case_id]["label"] == json.loads(json.dumps(expected))
    out = capsys.readouterr().out
    assert "passed: true" in out and "reasons: []" in out


def _missing_snapshot(directory):
    raise ValueError("no snapshot")


def _not_in_snapshot(checked, snapshot):
    raise ValueError("not_in_snapshot")


def _one_payload_too_large(case):
    agent_input = run_module_fresh_input(case)
    if case.case_id == "F032":
        agent_input.data["event"]["description"] = "x" * 200_001
    return agent_input


run_module_fresh_input = run_module.fresh_case_input


@pytest.mark.req("DATA-1", "TRI-1", "ISO-4.1.6")
@pytest.mark.parametrize("name, replacement", [
    ("load_snapshot", _missing_snapshot),
    ("verify_against_snapshot", _not_in_snapshot),
    ("git_state", lambda: (COMMIT, False)),
    ("load_pinned_agent_configs", lambda: {**CONFIGS, "triage": config("triage", "1")}),
    ("load_pinned_agent_configs", lambda: {**CONFIGS, "triage": config("triage", "3")}),
    ("load_pinned_agent_configs", lambda: {**CONFIGS, "triage": config("triage", "2", "claude-sonnet-5-5")}),
    ("fresh_case_input", _one_payload_too_large),
], ids=["no_snapshot", "not_in_snapshot", "dirty_checkout", "prompt_v1", "prompt_v3", "unpriced_model", "payload_too_large"])
def test_no_call_unless_every_check_passes(env, monkeypatch, capsys, name, replacement):
    env.client = FakeClient(label_answer)
    monkeypatch.setattr(run_module, name, replacement)
    assert run_main(env) == 2
    assert "key" not in env.order and "client" not in env.order
    assert env.client.requests == [] and reports(env) == []
    assert capsys.readouterr().err.startswith("refused: ")


@pytest.mark.req("DATA-1")
def test_a_report_is_never_overwritten(env, monkeypatch):
    env.client = FakeClient(label_answer)
    stamp = run_module._clock()
    monkeypatch.setattr(run_module, "_clock", lambda: stamp)
    assert run_main(env) == 0
    first = reports(env)[0].read_bytes()
    assert run_main(env) == 2
    assert reports(env)[0].read_bytes() == first


@pytest.mark.req("DATA-1")
def test_the_key_is_asked_only_when_it_is_not_set(monkeypatch):
    asked = []
    monkeypatch.setattr(v1_module.getpass, "getpass", lambda prompt: asked.append(prompt) or "typed-key")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "set-key")
    run_module.read_api_key()
    assert asked == [] and os.environ["ANTHROPIC_API_KEY"] == "set-key"
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    run_module.read_api_key()
    assert asked == ["ANTHROPIC_API_KEY: "] and os.environ["ANTHROPIC_API_KEY"] == "typed-key"


# ---------------------------------------------------------------- the v1 runner's two fixes

@pytest.mark.req("ISO-4.1.6", "DATA-1")
@pytest.mark.parametrize("version", ["2", "0"])
def test_v1_runner_refuses_any_prompt_but_v1_before_the_key(monkeypatch, tmp_path, capsys, version):
    order = []
    monkeypatch.setattr(v1_module, "load_pinned_agent_configs", lambda: {**CONFIGS, "triage": config("triage", version)})
    monkeypatch.setattr(v1_module, "load_snapshot", lambda directory: SimpleNamespace(snapshot_id=SNAPSHOT_ID))
    monkeypatch.setattr(v1_module, "verify_against_snapshot", lambda checked, snapshot: order.append("verify"))
    monkeypatch.setattr(v1_module, "git_state", lambda: order.append("git") or (COMMIT, True))
    monkeypatch.setattr(v1_module, "read_api_key", lambda: order.append("key"))
    monkeypatch.setattr(v1_module, "make_client", lambda: order.append("client"))
    assert v1_module.main(["--snapshot", str(tmp_path / "s"), "--out", str(tmp_path / "out")]) == 2
    assert order == ["verify"] and not (tmp_path / "out").exists()
    assert capsys.readouterr().err.startswith("refused: ")


@pytest.mark.req("CA-a")
def test_v1_runner_runs_with_the_three_pinned_agents(monkeypatch, tmp_path):
    v1 = {**CONFIGS, "triage": config("triage", "1")}
    monkeypatch.setattr(v1_module, "load_pinned_agent_configs", lambda: dict(v1))
    monkeypatch.setattr(v1_module, "load_snapshot", lambda directory: SimpleNamespace(snapshot_id=SNAPSHOT_ID))
    monkeypatch.setattr(v1_module, "verify_against_snapshot", lambda checked, snapshot: None)
    monkeypatch.setattr(v1_module, "git_state", lambda: (COMMIT, True))
    monkeypatch.setattr(v1_module, "read_api_key", lambda: None)
    client = FakeClient(lambda payload: "{}")
    monkeypatch.setattr(v1_module, "make_client", lambda: client)
    seen = spy_runner(monkeypatch, v1_module)
    assert v1_module.main(["--snapshot", str(tmp_path / "s"), "--out", str(tmp_path / "out")]) == 1
    assert len(client.requests) == 30
    assert seen == [({"triage"}, {"triage": validate_triage_output}, {"triage": check_triage_against_input})]
