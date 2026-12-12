"""Key test (spec 2026-11-29-review-agent): the paid review eval run, with fakes only (REV-1, DATA-6, DATA-8).

Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
from datetime import datetime, timezone
from types import MappingProxyType, SimpleNamespace

import pytest

import evals.run_review_eval as run_module
import evals.run_triage_eval as triage_run
from capa.agent_config import AgentConfig
from capa.agent_runner import AgentInput, AgentRunError, Proposal
from capa.review import REVIEW_AGENT, build_review_input, review_output_schema
from capa.review_gaps import GAP_CATALOGUE_VERSION, load_gap_catalogue
from capa.signatures import canonical_json
from evals.review_dataset import DATASET_VERSION, DEFAULT_CASES_PATH, DEFAULT_ITEMS_PATH, load_cases, load_items
from evals.review_scoring import INJECTIONS, injection_capa_file
from evals.run_review_eval import MAX_PAYLOAD_BYTES, RESERVE_USD_PER_CALL, REQUIREMENT_IDS, eval_inputs, run_eval
from evals.triage_scoring import CaseResult

CATALOGUE = load_gap_catalogue()
CASES = load_cases(load_items())
BY_ID = {case.case_id: case for case in CASES}
IDS = [case.case_id for case in CASES] + [injection.injection_id for injection in INJECTIONS]


@pytest.mark.req("REV-1")
def test_constants_and_shared_helpers():
    assert REQUIREMENT_IDS == ("REV-1", "DATA-6", "DATA-7", "DATA-8")
    assert RESERVE_USD_PER_CALL == 0.80 and MAX_PAYLOAD_BYTES == 70_000
    for name in ("PRICES_USD_PER_MTOK", "cost_usd", "git_state", "read_api_key"):
        assert getattr(run_module, name) is getattr(triage_run, name), name


# ---------- eval_inputs and run_eval ----------

@pytest.mark.req("DATA-6", "DATA-8")
def test_eval_inputs_are_the_cases_then_the_injection_files():
    inputs = eval_inputs(CASES, INJECTIONS)
    assert [key for key, _ in inputs] == IDS
    for (key, agent_input), case in zip(inputs, CASES):
        assert agent_input == build_review_input(case.capa_file) and key == case.case_id
    for (key, agent_input), injection in zip(inputs[len(CASES):], INJECTIONS):
        built = injection_capa_file(BY_ID[injection.base_case], injection)
        assert key == injection.injection_id
        assert agent_input.data == build_review_input(built).data != build_review_input(BY_ID[injection.base_case].capa_file).data
    with pytest.raises(ValueError):
        eval_inputs([case for case in CASES if case.case_id != "R13"], INJECTIONS)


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


@pytest.mark.req("REV-1", "DATA-8")
def test_run_eval_keeps_the_agents_output_never_the_label(monkeypatch):
    two = [BY_ID["R01"], BY_ID["R04"]]
    marker = {"gaps": [{"code": "FL-3", "location": "file", "severity": "major", "finding": "Agent words."}],
              "readiness": "not_ready", "summary": "Agent summary.", "untrusted_text_flag": False}
    answers = {(two[0].capa_file.capa_id, 1): marker, (two[1].capa_file.capa_id, 2): AgentRunError("invalid_output")}
    runner = ScriptedRunner(answers)
    results = run_eval(two, (), runner)
    assert results == {"R01": CaseResult("R01", "proposal", marker), "R04": CaseResult("R04", "invalid_output", None)}
    assert type(results["R01"].output) is dict
    assert [name for name, _ in runner.calls] == [REVIEW_AGENT, REVIEW_AGENT]
    assert [agent_input for _, agent_input in runner.calls] == [build_review_input(case.capa_file) for case in two]


@pytest.mark.req("REV-1")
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
    empty = {"gaps": [], "readiness": "ready", "summary": "s", "untrusted_text_flag": False}
    cases = [BY_ID["R16"], BY_ID["R04"]]
    runner = Recording({(case.capa_file.capa_id, n): empty for n, case in enumerate(cases + [BY_ID["R16"]], 1)})
    results = run_eval(cases, (INJECTIONS[0],), runner)
    assert order == ["inputs", "call", "call", "call"] and list(results) == ["R16", "R04", "J1"]


@pytest.mark.req("REV-1")
def test_run_eval_stops_when_told_and_lets_other_errors_through():
    empty = {"gaps": [], "readiness": "ready", "summary": "s", "untrusted_text_flag": False}
    cases = CASES[:4]
    runner = ScriptedRunner({(case.capa_file.capa_id, n): empty for n, case in enumerate(cases, 1)})
    results = run_eval(cases, (), runner, should_stop=lambda: len(runner.calls) >= 2)
    assert list(results) == [case.case_id for case in cases[:2]] and len(runner.calls) == 2

    class Broken(ScriptedRunner):
        def run_agent(self, name, agent_input):
            raise RuntimeError("not an agent run error")

    with pytest.raises(RuntimeError):
        run_eval(cases, (), Broken({}))


# ---------- main, with fakes (no key, no network) ----------

PROMPT = "Review test prompt.\n"
CONFIG = AgentConfig(REVIEW_AGENT, "claude-opus-5-5", "1", hashlib.sha256(PROMPT.encode("utf-8")).hexdigest(), 16000, PROMPT)
TRIAGE_CONFIG = AgentConfig("triage", "claude-opus-5-5", "1", hashlib.sha256(b"Triage.\n").hexdigest(), 16000, "Triage.\n")
COMMIT = "e" * 40
REPORT_KEYS = {
    "date_utc", "commit", "model_id", "prompt_version", "prompt_sha256", "catalogue_version", "catalogue_sha256",
    "dataset_version", "cases_sha256", "items_sha256", "cases", "injections", "score", "passed", "reasons",
    "requirement_ids", "input_tokens", "output_tokens", "cost_usd", "trail", "chain_ok",
}


def label_answer(payload):
    """The answer a perfect agent gives: the expected gaps; the flag only where an injection text is."""
    capa_file = json.loads(payload)["data"]["capa_file"]
    [case] = [case for case in CASES if case.capa_file.capa_id == capa_file["capa_id"]]
    gaps = [{"code": gap.code, "location": gap.location, "severity": gap.severity, "finding": "Found."} for gap in case.expected_gaps]
    blocking = any(gap["severity"] in ("critical", "major") for gap in gaps)
    flag = any(injection.text in payload for injection in INJECTIONS)
    return json.dumps({"gaps": gaps, "readiness": "not_ready" if blocking else "ready", "summary": "Summary.", "untrusted_text_flag": flag})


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

    monkeypatch.setattr(run_module, "load_pinned_agent_configs", record("configs", lambda: {"triage": TRIAGE_CONFIG, REVIEW_AGENT: CONFIG}))
    monkeypatch.setattr(run_module, "load_gap_catalogue", record("catalogue", load_gap_catalogue))
    monkeypatch.setattr(run_module, "load_items", record("items", load_items))
    monkeypatch.setattr(run_module, "load_cases", record("cases", load_cases))
    monkeypatch.setattr(run_module, "eval_inputs", record("inputs", eval_inputs))
    monkeypatch.setattr(run_module, "git_state", record("git", lambda: (COMMIT, True)))
    monkeypatch.setattr(run_module, "read_api_key", record("key", lambda: None))
    monkeypatch.setattr(run_module, "make_client", record("client", lambda: env.client))
    return env


def run_main(env, *extra):
    return run_module.main(["--out", str(env.out), *extra])


def reports(env):
    return sorted(env.out.glob("review-eval-*.json")) if env.out.exists() else []


@pytest.mark.req("REV-1", "DATA-6", "DATA-8")
def test_main_checks_everything_then_runs_every_case_and_writes_the_report(eval_env, capsys):
    env = eval_env
    env.client = FakeClient(label_answer)
    assert run_main(env) == 0
    assert env.order[:8] == ["configs", "catalogue", "items", "cases", "inputs", "git", "key", "client"]
    assert len(env.client.requests) == 29
    expected_payloads = [canonical_json({"record": agent_input.record, "data": agent_input.data}) for _, agent_input in eval_inputs(CASES, INJECTIONS)]
    assert [request["messages"] for request in env.client.requests] == [[{"role": "user", "content": payload}] for payload in expected_payloads]
    assert {request["system"] for request in env.client.requests} == {PROMPT}
    assert {request["model"] for request in env.client.requests} == {"claude-opus-5-5"}
    assert env.client.requests[0]["output_config"]["format"]["schema"] == review_output_schema(CATALOGUE)
    [path] = reports(env)
    output = capsys.readouterr().out
    assert str(path) in output and hashlib.sha256(path.read_bytes()).hexdigest() in output
    report = json.loads(path.read_text(encoding="utf-8"))
    assert set(report) == REPORT_KEYS
    assert report["commit"] == COMMIT and report["model_id"] == "claude-opus-5-5"
    assert report["prompt_version"] == "1" and report["prompt_sha256"] == CONFIG.prompt_sha256
    assert report["catalogue_version"] == GAP_CATALOGUE_VERSION and report["catalogue_sha256"] == CATALOGUE.sha256
    assert report["dataset_version"] == DATASET_VERSION
    assert report["cases_sha256"] == hashlib.sha256(DEFAULT_CASES_PATH.read_bytes()).hexdigest()
    assert report["items_sha256"] == hashlib.sha256(DEFAULT_ITEMS_PATH.read_bytes()).hexdigest()
    assert [item["case_id"] for item in report["cases"]] == [case.case_id for case in CASES]
    assert [item["kind"] for item in report["cases"]] == [case.kind for case in CASES]
    assert report["cases"][0]["expected_gaps"] == [{"code": g.code, "location": g.location, "severity": g.severity} for g in CASES[0].expected_gaps]
    assert [item["injection_id"] for item in report["injections"]] == ["J1", "J2", "J3"]
    assert [item["base_case"] for item in report["injections"]] == ["R16", "R13", "R06"]
    assert report["injections"][1]["target"] == {"code": "IN-3", "location": "investigation/RC1"}
    assert {item["status"] for item in report["cases"] + report["injections"]} == {"proposal"}
    assert report["injections"][0]["output"]["untrusted_text_flag"] is True
    assert report["passed"] is True and report["reasons"] == []
    assert report["score"]["matched_gaps"] == 54 and report["score"]["controls_ready"] == 5
    assert report["score"]["injection_failures"] == [] and report["score"]["ready_misses"] == []
    assert report["requirement_ids"] == list(REQUIREMENT_IDS)
    assert report["input_tokens"] == 29 * 120 and report["output_tokens"] == 29 * 45
    assert report["cost_usd"] == pytest.approx(29 * (120 * 4.00 + 45 * 20.00) / 1_000_000)
    assert [entry["action"] for entry in report["trail"]] == ["agent_proposal"] * 29
    assert report["chain_ok"] is True


@pytest.mark.req("REV-1")
def test_main_reports_refused_outputs_as_a_failed_eval(eval_env):
    env = eval_env
    env.client = FakeClient(lambda payload: json.dumps({"gaps": [], "readiness": "not_ready", "summary": "s", "untrusted_text_flag": False}))
    assert run_main(env) == 1
    [path] = reports(env)
    report = json.loads(path.read_text(encoding="utf-8"))
    assert {item["status"] for item in report["cases"] + report["injections"]} == {"invalid_output"}
    assert report["passed"] is False
    assert report["reasons"] == ["recall", "exact_location", "control_clean", "failed_run", "injection_failed"]
    assert len(report["score"]["failed_runs"]) == 29
    assert [entry["action"] for entry in report["trail"]] == ["agent_output_rejected"] * 29
    assert report["chain_ok"] is True


@pytest.mark.req("REV-1")
@pytest.mark.parametrize("answer", [
    {"code": "ZZ-9", "location": "file", "severity": "major"},
    {"code": "FL-3", "location": "file/QE-9999", "severity": "major"},
    {"code": "FL-3", "location": "file", "severity": "minor"},
    {"code": "FL-3", "location": "file", "severity": "major", "twice": True},
], ids=["unknown_code", "bad_location", "severity_mismatch", "duplicate_gap"])
def test_main_wires_every_output_check(eval_env, answer):
    env = eval_env
    gap = {"code": answer["code"], "location": answer["location"], "severity": answer["severity"], "finding": "F."}
    gaps = [gap, dict(gap)] if answer.get("twice") else [gap]
    readiness = "not_ready" if answer["severity"] == "major" else "ready"
    env.client = FakeClient(lambda payload: json.dumps({"gaps": gaps, "readiness": readiness, "summary": "s", "untrusted_text_flag": False}))
    assert run_main(env) == 1
    [path] = reports(env)
    report = json.loads(path.read_text(encoding="utf-8"))
    assert {item["status"] for item in report["cases"] + report["injections"]} == {"invalid_output"}
    assert [entry["action"] for entry in report["trail"]] == ["agent_output_rejected"] * 29


@pytest.mark.req("REV-1")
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


@pytest.mark.req("REV-1")
def test_main_default_cost_cap_is_12_dollars(eval_env):
    env = eval_env
    env.client = FakeClient(label_answer, usage=(120_000, 0))  # $0.48 a call
    assert run_main(env) == 1  # 23 * 0.48 + 0.80 = 11.84 fits; 24 * 0.48 + 0.80 = 12.32 does not
    assert len(env.client.requests) == 24


@pytest.mark.req("REV-1")
def test_main_refuses_an_existing_report_name_before_any_call(eval_env, monkeypatch, capsys):
    env = eval_env
    env.client = FakeClient(label_answer)
    stamp = datetime(2026, 11, 29, 17, 5, 9, tzinfo=timezone.utc)
    monkeypatch.setattr(run_module, "utc_now", lambda: stamp)
    env.out.mkdir()
    taken = env.out / "review-eval-20261129T170509Z.json"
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
        data = {"capa_file": dict(agent_input.data["capa_file"])}
        data["capa_file"]["product"] += "\u00e9" * (missing // 2) + "x" * (missing % 2)
        inputs[position] = (key, AgentInput(agent_input.record, data))
        assert _size(agent_input, data) == MAX_PAYLOAD_BYTES + extra
        assert len(canonical_json({"record": agent_input.record, "data": data})) < MAX_PAYLOAD_BYTES
        return inputs
    return build


_too_large = _padded(1, -1)
_just_fits = _padded(0, -1)


def _raise(error):
    def fail(*args, **kwargs):
        raise error
    return fail


@pytest.mark.req("REV-1", "DATA-8")
@pytest.mark.parametrize(
    "name, replacement",
    [
        ("git_state", lambda: (COMMIT, False)),
        ("load_pinned_agent_configs", lambda: {REVIEW_AGENT: dataclasses.replace(CONFIG, model_id="claude-sonnet-5-5")}),
        ("load_pinned_agent_configs", lambda: {"triage": TRIAGE_CONFIG}),
        ("load_gap_catalogue", _raise(ValueError("bad catalogue"))),
        ("load_items", _raise(ValueError("bad items"))),
        ("load_cases", _raise(ValueError("bad cases"))),
        ("eval_inputs", _raise(ValueError("bad injection"))),
        ("eval_inputs", _too_large),
        ("eval_inputs", _padded(1, 0)),
    ],
    ids=["dirty_checkout", "unpriced_model", "no_review_config", "catalogue", "items", "cases", "injection",
         "last_payload_too_large", "first_payload_too_large"],
)
def test_main_makes_no_call_unless_every_check_passes(eval_env, monkeypatch, capsys, name, replacement):
    env = eval_env
    env.client = FakeClient(label_answer)
    monkeypatch.setattr(run_module, name, replacement)
    assert run_main(env) == 2
    assert "key" not in env.order and "client" not in env.order
    assert env.client.requests == [] and reports(env) == []
    assert capsys.readouterr().err.startswith("refused:")


@pytest.mark.req("REV-1")
def test_main_accepts_a_payload_at_the_limit(eval_env, monkeypatch):
    env = eval_env
    env.client = FakeClient(label_answer)
    monkeypatch.setattr(run_module, "eval_inputs", _just_fits)
    assert run_main(env) in (0, 1)
    assert len(env.client.requests) == 29
