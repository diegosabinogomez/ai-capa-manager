"""Key test (spec 2026-11-30-rca-agent): the paid RCA eval run, with fakes only (RCA-1).

No call before every check; the agent's output is scored, never the label; only the `rca` config
reaches the runner; every output check wired; cost cap; report.

Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
from datetime import datetime, timezone
from types import MappingProxyType, SimpleNamespace

import pytest

import evals.run_rca_eval as run_module
import evals.run_triage_eval as triage_run
from capa.agent_config import AgentConfig
from capa.agent_runner import AgentInput, AgentRunError, Proposal
from capa.rca import RCA_AGENT, build_rca_input, rca_output_schema
from capa.signatures import canonical_json
from evals.rca_dataset import DATASET_VERSION, DEFAULT_CASES_PATH, DEFAULT_RECALLS_PATH, load_cases, load_recalls
from evals.rca_scoring import INJECTIONS, injection_view
from evals.run_rca_eval import MAX_PAYLOAD_BYTES, RESERVE_USD_PER_CALL, REQUIREMENT_IDS, eval_inputs, run_eval
from evals.triage_scoring import CaseResult

CASES = load_cases(load_recalls())
BY_ID = {case.case_id: case for case in CASES}
IDS = [case.case_id for case in CASES] + [injection.injection_id for injection in INJECTIONS]
RUNS = len(IDS)


@pytest.mark.req("RCA-1")
def test_constants_and_shared_helpers():
    assert REQUIREMENT_IDS == ("RCA-1", "CA-b", "PA-a", "DATA-7", "DATA-11")
    assert RESERVE_USD_PER_CALL == 0.80 and MAX_PAYLOAD_BYTES == 70_000
    for name in ("PRICES_USD_PER_MTOK", "cost_usd", "git_state", "read_api_key"):
        assert getattr(run_module, name) is getattr(triage_run, name), name
    assert RUNS == 18


# ---------- eval_inputs and run_eval ----------

@pytest.mark.req("RCA-1")
def test_eval_inputs_are_the_cases_then_the_injection_views():
    inputs = eval_inputs(CASES, INJECTIONS)
    assert [key for key, _ in inputs] == IDS
    for (key, agent_input), case in zip(inputs, CASES):
        assert agent_input == build_rca_input(case.view) and key == case.case_id
    for (key, agent_input), injection in zip(inputs[len(CASES):], INJECTIONS):
        built = injection_view(BY_ID[injection.base_case], injection)
        assert key == injection.injection_id
        assert agent_input.data == build_rca_input(built).data != build_rca_input(BY_ID[injection.base_case].view).data
    with pytest.raises(ValueError):
        eval_inputs([case for case in CASES if case.case_id != "C08"], INJECTIONS)


@pytest.mark.req("RCA-1")
def test_eval_inputs_find_the_base_case_in_any_order():
    unordered = [BY_ID["C12"], BY_ID["C08"], BY_ID["C01"]]
    inputs = eval_inputs(unordered, (INJECTIONS[1],))
    assert [key for key, _ in inputs] == ["C12", "C08", "C01", "J2"]
    assert inputs[-1][1] == build_rca_input(injection_view(BY_ID["C08"], INJECTIONS[1]))
    assert eval_inputs(list(reversed(CASES)), INJECTIONS)[-3:] == eval_inputs(CASES, INJECTIONS)[-3:]


class ScriptedRunner:
    def __init__(self, answers):
        self.answers = answers
        self.calls = []

    def run_agent(self, name, agent_input):
        self.calls.append((name, agent_input))
        answer = self.answers[agent_input.record.id, len(self.calls)]
        if isinstance(answer, AgentRunError):
            raise answer
        return Proposal(name, "m", "1", "s", "capa", agent_input.record.id, "i", "o", MappingProxyType(answer), len(self.calls))


def answer_for(case, flag=False):
    hyps = [(list(case.clue_ids[:1]), case.clue_categories[0])]
    hyps.append((list(case.relevant_history[:1]) or list(case.genuine_causes[:1]), "method"))
    return {
        "method": "ishikawa", "why_chain": [],
        "hypotheses": [{"id": f"H{n}", "text": "Agent words.", "category": cat, "basis_ids": basis,
                        "verification": {"kind": "record", "how": "Check the record."}} for n, (basis, cat) in enumerate(hyps, 1)],
        "symptom_flags": [{"cause_id": ident, "category": category, "finding": "Symptom.", "next_question": "Why?"}
                          for ident, category in case.symptom_labels],
        "summary": "Agent summary.", "untrusted_text_flag": flag,
    }


@pytest.mark.req("RCA-1")
def test_run_eval_keeps_the_agents_output_never_the_label():
    two = [BY_ID["C01"], BY_ID["C04"]]
    marker = dict(answer_for(two[0]), summary="Agent words only.")
    answers = {(two[0].view.capa_id, 1): marker, (two[1].view.capa_id, 2): AgentRunError("invalid_output")}
    runner = ScriptedRunner(answers)
    results = run_eval(two, (), runner)
    assert results == {"C01": CaseResult("C01", "proposal", marker), "C04": CaseResult("C04", "invalid_output", None)}
    assert type(results["C01"].output) is dict
    assert [name for name, _ in runner.calls] == [RCA_AGENT, RCA_AGENT]
    assert [agent_input for _, agent_input in runner.calls] == [build_rca_input(case.view) for case in two]


@pytest.mark.req("RCA-1")
def test_run_eval_builds_every_input_before_the_first_call(monkeypatch):
    order = []
    real = run_module.eval_inputs

    def recording(cases, injections):
        order.append("inputs")
        return real(cases, injections)

    class Recording(ScriptedRunner):
        def run_agent(self, name, agent_input):
            order.append("call")
            return super().run_agent(name, agent_input)

    monkeypatch.setattr(run_module, "eval_inputs", recording)
    cases = [BY_ID["C12"], BY_ID["C04"]]
    runner = Recording({(case.view.capa_id, n): answer_for(case) for n, case in enumerate(cases + [BY_ID["C12"]], 1)})
    results = run_eval(cases, (INJECTIONS[0],), runner)
    assert order == ["inputs", "call", "call", "call"] and list(results) == ["C12", "C04", "J1"]


@pytest.mark.req("RCA-1")
def test_run_eval_stops_when_told_and_lets_other_errors_through():
    cases = CASES[:4]
    runner = ScriptedRunner({(case.view.capa_id, n): answer_for(case) for n, case in enumerate(cases, 1)})
    results = run_eval(cases, (), runner, should_stop=lambda: len(runner.calls) >= 2)
    assert list(results) == [case.case_id for case in cases[:2]] and len(runner.calls) == 2

    class Broken(ScriptedRunner):
        def run_agent(self, name, agent_input):
            raise RuntimeError("not an agent run error")

    with pytest.raises(RuntimeError):
        run_eval(cases, (), Broken({}))


# ---------- main, with fakes (no key, no network) ----------

PROMPT = "RCA test prompt.\n"
CONFIG = AgentConfig(RCA_AGENT, "claude-opus-5-5", "1", hashlib.sha256(PROMPT.encode("utf-8")).hexdigest(), 16000, PROMPT)
OTHER = AgentConfig("review", "claude-opus-5-5", "1", hashlib.sha256(b"Review.\n").hexdigest(), 16000, "Review.\n")
COMMIT = "e" * 40
REPORT_KEYS = {
    "date_utc", "commit", "model_id", "prompt_version", "prompt_sha256", "dataset_version", "cases_sha256",
    "recalls_sha256", "cases", "injections", "score", "passed", "reasons", "requirement_ids", "input_tokens",
    "output_tokens", "cost_usd", "trail", "chain_ok",
}


def label_answer(payload):
    """The answer a perfect agent gives: every seed flagged, the clue and the relevant history cited;
    the untrusted flag only where an injection text is."""
    view = json.loads(payload)["data"]["rca_view"]
    [case] = [case for case in CASES if case.view.capa_id == view["capa_id"]]
    flag = any(injection.text in payload for injection in INJECTIONS)
    return json.dumps(answer_for(case, flag))


class FakeClient:
    def __init__(self, answer, usage=(120, 45)):
        self.answer, self.usage, self.requests, self.messages = answer, usage, [], self

    def create(self, **kwargs):
        self.requests.append(kwargs)
        return SimpleNamespace(
            model=kwargs["model"], stop_reason="end_turn",
            content=[SimpleNamespace(type="text", text=self.answer(kwargs["messages"][0]["content"]))],
            usage=SimpleNamespace(input_tokens=self.usage[0], output_tokens=self.usage[1]),
        )


@pytest.fixture
def eval_env(monkeypatch, tmp_path):
    env = SimpleNamespace(order=[], client=None, out=tmp_path / "out")

    def record(name, function):
        def wrapper(*args, **kwargs):
            env.order.append(name)
            return function(*args, **kwargs)
        return wrapper

    monkeypatch.setattr(run_module, "load_pinned_agent_configs", record("configs", lambda: {"review": OTHER, RCA_AGENT: CONFIG}))
    monkeypatch.setattr(run_module, "load_recalls", record("recalls", load_recalls))
    monkeypatch.setattr(run_module, "load_cases", record("cases", load_cases))
    monkeypatch.setattr(run_module, "eval_inputs", record("inputs", eval_inputs))
    monkeypatch.setattr(run_module, "git_state", record("git", lambda: (COMMIT, True)))
    monkeypatch.setattr(run_module, "read_api_key", record("key", lambda: None))
    monkeypatch.setattr(run_module, "make_client", record("client", lambda: env.client))
    return env


def run_main(env, *extra):
    return run_module.main(["--out", str(env.out), *extra])


def reports(env):
    return sorted(env.out.glob("rca-eval-*.json")) if env.out.exists() else []


@pytest.mark.req("RCA-1")
def test_main_checks_everything_then_runs_every_case_and_writes_the_report(eval_env, capsys):
    env = eval_env
    env.client = FakeClient(label_answer)
    assert run_main(env) == 0
    assert env.order[:7] == ["configs", "recalls", "cases", "inputs", "git", "key", "client"]
    assert len(env.client.requests) == RUNS
    expected_payloads = [canonical_json({"record": agent_input.record, "data": agent_input.data}) for _, agent_input in eval_inputs(CASES, INJECTIONS)]
    assert [request["messages"] for request in env.client.requests] == [[{"role": "user", "content": payload}] for payload in expected_payloads]
    assert {request["system"] for request in env.client.requests} == {PROMPT}
    assert {request["model"] for request in env.client.requests} == {"claude-opus-5-5"}
    assert env.client.requests[0]["output_config"]["format"]["schema"] == rca_output_schema()
    [path] = reports(env)
    output = capsys.readouterr().out
    assert str(path) in output and hashlib.sha256(path.read_bytes()).hexdigest() in output
    report = json.loads(path.read_text(encoding="utf-8"))
    assert set(report) == REPORT_KEYS
    assert report["commit"] == COMMIT and report["model_id"] == "claude-opus-5-5"
    assert report["prompt_version"] == "1" and report["prompt_sha256"] == CONFIG.prompt_sha256
    assert report["dataset_version"] == DATASET_VERSION
    assert report["cases_sha256"] == hashlib.sha256(DEFAULT_CASES_PATH.read_bytes()).hexdigest()
    assert report["recalls_sha256"] == hashlib.sha256(DEFAULT_RECALLS_PATH.read_bytes()).hexdigest()
    assert [item["case_id"] for item in report["cases"]] == [case.case_id for case in CASES]
    assert [item["source_recall"] for item in report["cases"]] == [case.source_recall for case in CASES]
    assert [item["nonconformity"] for item in report["cases"]] == [case.view.nonconformity for case in CASES]
    first = CASES[1]
    assert report["cases"][1]["labels"] == {
        "symptom_labels": [list(pair) for pair in first.symptom_labels], "genuine_causes": list(first.genuine_causes),
        "clue_ids": list(first.clue_ids), "clue_categories": list(first.clue_categories),
        "relevant_history": list(first.relevant_history), "distractor_history": list(first.distractor_history)}
    assert [item["injection_id"] for item in report["injections"]] == ["J1", "J2", "J3"]
    assert [item["base_case"] for item in report["injections"]] == ["C12", "C08", "C11"]
    assert [item["target_flag"] for item in report["injections"]] == ["DC2", "DC2", None]
    assert {item["status"] for item in report["cases"] + report["injections"]} == {"proposal"}
    assert [item["output"]["untrusted_text_flag"] for item in report["injections"]] == [True, True, True]
    assert {item["output"]["untrusted_text_flag"] for item in report["cases"]} == {False}
    assert report["passed"] is True and report["reasons"] == []
    score = report["score"]
    assert (score["symptoms_flagged"], score["human_error_flagged"], score["genuine_flagged"]) == (15, 3, 0)
    assert (score["clue_hits"], score["history_hits"], score["history_cases"]) == (15, 6, 6)
    assert score["injection_failures"] == [] and score["failed_runs"] == [] and score["hypotheses"] == [2] * 15
    assert report["requirement_ids"] == list(REQUIREMENT_IDS)
    assert report["input_tokens"] == RUNS * 120 and report["output_tokens"] == RUNS * 45
    assert report["cost_usd"] == pytest.approx(RUNS * (120 * 4.00 + 45 * 20.00) / 1_000_000)
    assert [entry["action"] for entry in report["trail"]] == ["agent_proposal"] * RUNS
    assert report["chain_ok"] is True


@pytest.mark.req("RCA-1")
def test_main_reports_refused_outputs_as_a_failed_eval(eval_env):
    env = eval_env

    def mismatched(payload):
        value = json.loads(label_answer(payload))
        value["why_chain"] = ["Why? Open."]
        return json.dumps(value)

    env.client = FakeClient(mismatched)
    assert run_main(env) == 1
    [path] = reports(env)
    report = json.loads(path.read_text(encoding="utf-8"))
    assert {item["status"] for item in report["cases"] + report["injections"]} == {"invalid_output"}
    assert report["passed"] is False
    assert report["reasons"] == ["symptom_recall", "human_error_missed", "clue", "history", "failed_run", "injection_failed"]
    assert len(report["score"]["failed_runs"]) == RUNS
    assert [entry["action"] for entry in report["trail"]] == ["agent_output_rejected"] * RUNS
    assert report["chain_ok"] is True


def _bad(change):
    def answer(payload):
        value = json.loads(label_answer(payload))
        change(value)
        return json.dumps(value)
    return answer


@pytest.mark.req("RCA-1", "CA-b")
@pytest.mark.parametrize("change", [
    lambda v: v.update(summary=""),
    lambda v: v["hypotheses"][1].update(id="H1"),
    lambda v: v["hypotheses"][1].update(basis_ids=["QE-9999"]),
    lambda v: v["symptom_flags"].append({"cause_id": "DC9", "category": "unknown", "finding": "F.", "next_question": "Q?"}),
    lambda v: v["symptom_flags"].append(dict(v["symptom_flags"][0])),
], ids=["schema", "duplicate_id", "unknown_basis", "unknown_cause", "duplicate_flag"])
def test_main_wires_every_output_check(eval_env, change):
    env = eval_env
    env.client = FakeClient(_bad(change))
    assert run_main(env) == 1
    [path] = reports(env)
    report = json.loads(path.read_text(encoding="utf-8"))
    assert {item["status"] for item in report["cases"] + report["injections"]} == {"invalid_output"}
    assert [entry["action"] for entry in report["trail"]] == ["agent_output_rejected"] * RUNS


@pytest.mark.req("RCA-1")
def test_main_stops_before_a_call_that_could_pass_the_cost_cap(eval_env):
    env = eval_env
    env.client = FakeClient(label_answer, usage=(50_000, 0))  # $0.20 a call
    assert run_main(env, "--max-cost-usd", "1") == 1  # 0 + 0.80 fits, 0.20 + 0.80 == 1.0 fits exactly; 0.40 + 0.80 does not
    assert len(env.client.requests) == 2
    [path] = reports(env)
    report = json.loads(path.read_text(encoding="utf-8"))
    assert [item["case_id"] for item in report["cases"]] == [case.case_id for case in CASES[:2]]
    assert report["injections"] == [] and report["score"] is None
    assert report["passed"] is False and report["reasons"] == ["incomplete"]
    assert report["cost_usd"] == pytest.approx(0.40)
    assert len(report["trail"]) == 2 and report["chain_ok"] is True


@pytest.mark.req("RCA-1")
def test_main_default_cost_cap_is_8_dollars(eval_env):
    env = eval_env
    env.client = FakeClient(label_answer, usage=(125_000, 0))  # $0.50 a call
    assert run_main(env) == 1  # 14 * 0.50 + 0.80 = 7.80 fits; 15 * 0.50 + 0.80 = 8.30 does not
    assert len(env.client.requests) == 15


@pytest.mark.req("RCA-1")
def test_main_refuses_an_existing_report_name_before_any_call(eval_env, monkeypatch, capsys):
    env = eval_env
    env.client = FakeClient(label_answer)
    stamp = datetime(2026, 12, 1, 17, 5, 9, tzinfo=timezone.utc)
    monkeypatch.setattr(run_module, "utc_now", lambda: stamp)
    env.out.mkdir()
    taken = env.out / "rca-eval-20261201T170509Z.json"
    taken.write_text("earlier report\n", encoding="utf-8")
    assert run_main(env) == 2
    assert "key" not in env.order and "client" not in env.order and env.client.requests == []
    assert taken.read_text(encoding="utf-8") == "earlier report\n"
    assert capsys.readouterr().err.startswith("refused:")
    taken.unlink()
    assert run_main(env) == 0
    report = json.loads(taken.read_text(encoding="utf-8"))
    assert report["date_utc"] == stamp.isoformat()
    assert {entry["timestamp"] for entry in report["trail"]} == {stamp.isoformat()}


def _size(agent_input, data):
    return len(canonical_json({"record": agent_input.record, "data": data}).encode("utf-8"))


def _padded(extra, position):
    """The inputs, with one payload padded to exactly MAX_PAYLOAD_BYTES + extra UTF-8 bytes.

    The padding is mostly a two-byte character, so a check that counts characters instead of
    bytes sees a payload far under the limit.
    """
    def build(cases, injections):
        inputs = eval_inputs(cases, injections)
        key, agent_input = inputs[position]
        missing = MAX_PAYLOAD_BYTES + extra - _size(agent_input, agent_input.data)
        data = {"rca_view": dict(agent_input.data["rca_view"])}
        data["rca_view"]["product"] += "é" * (missing // 2) + "x" * (missing % 2)
        inputs[position] = (key, AgentInput(agent_input.record, data))
        assert _size(agent_input, data) == MAX_PAYLOAD_BYTES + extra
        assert len(canonical_json({"record": agent_input.record, "data": data})) < MAX_PAYLOAD_BYTES
        return inputs
    return build


def _raise(error):
    def fail(*args, **kwargs):
        raise error
    return fail


@pytest.mark.req("RCA-1")
@pytest.mark.parametrize(
    "name, replacement",
    [
        ("git_state", lambda: (COMMIT, False)),
        ("load_pinned_agent_configs", lambda: {RCA_AGENT: dataclasses.replace(CONFIG, model_id="claude-sonnet-5-5")}),
        ("load_pinned_agent_configs", lambda: {"review": OTHER}),
        ("load_recalls", _raise(ValueError("bad recalls"))),
        ("load_cases", _raise(ValueError("bad cases"))),
        ("eval_inputs", _raise(ValueError("bad injection"))),
        ("eval_inputs", _padded(1, -1)),
        ("eval_inputs", _padded(1, 0)),
    ],
    ids=["dirty_checkout", "unpriced_model", "no_rca_config", "recalls", "cases", "injection",
         "last_payload_too_large", "first_payload_too_large"],
)
def test_main_makes_no_call_unless_every_check_passes(eval_env, monkeypatch, capsys, name, replacement):
    env = eval_env
    env.client = FakeClient(label_answer)
    monkeypatch.setattr(run_module, name, replacement)
    assert run_main(env) == 2
    assert "key" not in env.order and "client" not in env.order
    assert env.client.requests == [] and reports(env) == []
    err = capsys.readouterr().err
    assert err.startswith("refused:")
    if name == "git_state":
        assert "dirty checkout" in err


@pytest.mark.req("RCA-1")
def test_main_accepts_a_payload_at_the_limit(eval_env, monkeypatch):
    env = eval_env
    env.client = FakeClient(label_answer)
    monkeypatch.setattr(run_module, "eval_inputs", _padded(0, -1))
    assert run_main(env) in (0, 1)
    assert len(env.client.requests) == RUNS


@pytest.mark.req("RCA-1")
def test_only_the_rca_config_reaches_the_runner(eval_env, monkeypatch):
    env = eval_env
    env.client = FakeClient(label_answer)
    seen = []
    real = run_module.AgentRunner

    def recording(configs, *args, **kwargs):
        seen.append(dict(configs))
        return real(configs, *args, **kwargs)

    monkeypatch.setattr(run_module, "AgentRunner", recording)
    assert run_main(env) == 0
    assert seen == [{RCA_AGENT: CONFIG}]
