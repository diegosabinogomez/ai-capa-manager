"""Key test (spec 2026-12-06-sop-risk-rules; replaces the copy of spec 2026-12-05-triage-agent-v2): prompt history.

A used prompt version cannot come back with another hash; the shipped history keeps triage v1,
review v1, rca v1 and triage v2 and gains review v2 and rca v2 at its end; the shipped config pins
triage v2, review v2 and rca v2, the frozen prompts, byte for byte; the demo stories' triage
answers are prompt v2 answers to exactly the input the v2 builder makes from each story, and
story S1's RCA and review answers are prompt v2 answers to the same input as before
(ISO-4.1.6, TRI-1, RCA-1, REV-1).

Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import hashlib

import pytest

from capa.agent_config import (
    DEFAULT_HISTORY_PATH,
    AgentConfig,
    AgentConfigError,
    check_prompt_history,
    load_agent_configs,
    load_pinned_agent_configs,
    load_prompt_history,
)

TRIAGE_V1_SHA256 = "97061b387c17d99fb29099e3a5b85b7c78129aee0ccd2286873dfc2639324065"
REVIEW_V1_SHA256 = "f50862b89025383d70c758bdd47e209774bedc1a21cdc0fec5101d7d96ce859d"
RCA_V1_SHA256 = "2fc9e605e5606442e6a9a164104d39f2c0c28dab442a39a36ee95f9bfb908589"
TRIAGE_V2_SHA256 = "6c3b5a0940a58ab14a24178fad08efbfc2d03a09557b39bd5a48fb0c1eb109e1"
REVIEW_V2_SHA256 = "5c6c3213c1971fde473ebeeddfca45d4f07f853326eeed486fd88d2598f7d8eb"
RCA_V2_SHA256 = "dddd9ac552356ef202bea8bdc441163f0b4a7f5e94a52ff5af68c90efda45320"
# The inputs story S1's RCA and review answers were recorded on (unchanged from prompt v1).
S1_RCA_INPUT_SHA256 = "1a4200c033b00669fc4cbe08662040cb4a0140e9612a58693b40dcbf228df3a7"
S1_REVIEW_INPUT_SHA256 = "fd9b92aeab00cd6a90193601607da296393123fe439da49e230a58e00818e1c1"
SHA_A = "a" * 64
SHA_B = "b" * 64


def history_file(tmp_path, body, name="history.toml"):
    path = tmp_path / name
    path.write_text(body, encoding="utf-8")
    return path


def entry(agent, version, sha):
    return f'[[prompts]]\nagent = "{agent}"\nversion = "{version}"\nsha256 = "{sha}"\n'


def config(name, version, text):
    return AgentConfig(name, "claude-opus-5-5", version, hashlib.sha256(text.encode("utf-8")).hexdigest(), 1000, text)


@pytest.mark.req("ISO-4.1.6")
def test_history_loads_as_a_read_only_mapping(tmp_path):
    path = history_file(tmp_path, "schema_version = 1\n" + entry("triage", "1", SHA_A) + entry("triage", "2", SHA_B) + entry("review", "1", SHA_A))
    history = load_prompt_history(path)
    assert dict(history) == {("triage", "1"): SHA_A, ("triage", "2"): SHA_B, ("review", "1"): SHA_A}
    with pytest.raises(TypeError):
        history[("triage", "3")] = SHA_A


@pytest.mark.req("ISO-4.1.6")
@pytest.mark.parametrize(
    "body",
    [
        "",
        "schema_version = 2\n" + entry("triage", "1", SHA_A),
        "schema_version = true\n" + entry("triage", "1", SHA_A),
        "schema_version = 1\n",
        "schema_version = 1\nextra = 1\n" + entry("triage", "1", SHA_A),
        "schema_version = 1\n" + entry("triage", "1", SHA_A) + entry("triage", "1", SHA_A),
        "schema_version = 1\n" + entry("triage", "1", SHA_A) + entry("triage", "1", SHA_B),
        "schema_version = 1\n" + entry("triage", "1", SHA_A) + entry("triage", "3", SHA_B),
        "schema_version = 1\n" + entry("triage", "2", SHA_A),
        "schema_version = 1\n" + entry("triage", "01", SHA_A),
        "schema_version = 1\n" + entry("Triage", "1", SHA_A),
        "schema_version = 1\n" + entry("triage", "1", "A" * 64),
        "schema_version = 1\n" + entry("triage", "1", "a" * 63),
        "schema_version = 1\n" + entry("triage", "1", SHA_A) + 'note = "x"\n',
        "schema_version = 1\n[[prompts]]\nagent = \"triage\"\nversion = 1\nsha256 = \"" + SHA_A + "\"\n",
        "not toml = = =",
    ],
)
def test_malformed_history_rejected(tmp_path, body):
    with pytest.raises(AgentConfigError):
        load_prompt_history(history_file(tmp_path, body))


@pytest.mark.req("ISO-4.1.6")
def test_missing_history_file_rejected(tmp_path):
    with pytest.raises(AgentConfigError):
        load_prompt_history(tmp_path / "absent.toml")


@pytest.mark.req("ISO-4.1.6")
def test_used_version_with_another_hash_is_refused():
    first = config("triage", "1", "Prompt one.\n")
    history = {("triage", "1"): first.prompt_sha256}
    check_prompt_history({"triage": first}, history)
    edited = config("triage", "1", "Prompt one, edited.\n")
    with pytest.raises(AgentConfigError):
        check_prompt_history({"triage": edited}, history)
    unlisted = config("triage", "2", "Prompt two.\n")
    with pytest.raises(AgentConfigError):
        check_prompt_history({"triage": unlisted}, history)
    other_agent = config("review", "1", "Prompt one.\n")
    with pytest.raises(AgentConfigError):
        check_prompt_history({"review": other_agent}, history)


@pytest.mark.req("ISO-4.1.6")
def test_pinned_load_checks_the_history(tmp_path):
    prompts = tmp_path / "prompts"
    prompts.mkdir()
    text = "Pinned prompt.\n"
    (prompts / "triage-v1.md").write_text(text, encoding="utf-8")
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    config_path = tmp_path / "agents.toml"
    config_path.write_text(
        "schema_version = 1\n[agents.triage]\n"
        f'model_id = "claude-opus-5-5"\nprompt_version = "1"\nprompt_sha256 = "{digest}"\nmax_tokens = 1000\n',
        encoding="utf-8",
    )
    good = history_file(tmp_path, "schema_version = 1\n" + entry("triage", "1", digest), "good.toml")
    loaded = load_pinned_agent_configs(config_path, prompts, good)
    assert loaded["triage"] == load_agent_configs(config_path, prompts)["triage"]
    stale = history_file(tmp_path, "schema_version = 1\n" + entry("triage", "1", SHA_A), "stale.toml")
    with pytest.raises(AgentConfigError):
        load_pinned_agent_configs(config_path, prompts, stale)


@pytest.mark.req("ISO-4.1.6", "RCA-1", "REV-1")
def test_shipped_history_appends_review_v2_and_rca_v2_and_the_config_pins_them():
    history = load_prompt_history(DEFAULT_HISTORY_PATH)
    assert dict(history) == {("triage", "1"): TRIAGE_V1_SHA256, ("review", "1"): REVIEW_V1_SHA256,
                             ("rca", "1"): RCA_V1_SHA256, ("triage", "2"): TRIAGE_V2_SHA256,
                             ("review", "2"): REVIEW_V2_SHA256, ("rca", "2"): RCA_V2_SHA256}
    configs = load_pinned_agent_configs()
    assert set(configs) == {"triage", "review", "rca"}
    for name, version, digest in (("triage", "2", TRIAGE_V2_SHA256), ("review", "2", REVIEW_V2_SHA256), ("rca", "2", RCA_V2_SHA256)):
        assert (configs[name].prompt_version, configs[name].prompt_sha256) == (version, digest)
        assert configs[name].model_id == "claude-opus-5-5" and configs[name].max_tokens == 16000
    text = DEFAULT_HISTORY_PATH.read_text(encoding="utf-8")
    assert text.startswith("# Every prompt version ever pinned. Append only: never change or remove a line.\n")
    assert text.index('agent = "triage"') < text.index('agent = "review"') < text.index('agent = "rca"')
    assert text.rstrip("\n").endswith(
        f'[[prompts]]\nagent = "triage"\nversion = "2"\nsha256 = "{TRIAGE_V2_SHA256}"\n\n'
        f'[[prompts]]\nagent = "review"\nversion = "2"\nsha256 = "{REVIEW_V2_SHA256}"\n\n'
        f'[[prompts]]\nagent = "rca"\nversion = "2"\nsha256 = "{RCA_V2_SHA256}"')


@pytest.mark.req("ISO-4.1.6", "TRI-1", "RCA-1", "REV-1")
def test_prompt_files_are_the_frozen_ones():
    prompts = DEFAULT_HISTORY_PATH.parent / "prompts"
    for name, digest in (("triage-v1.md", TRIAGE_V1_SHA256), ("triage-v2.md", TRIAGE_V2_SHA256),
                         ("review-v1.md", REVIEW_V1_SHA256), ("review-v2.md", REVIEW_V2_SHA256),
                         ("rca-v1.md", RCA_V1_SHA256), ("rca-v2.md", RCA_V2_SHA256)):
        assert hashlib.sha256((prompts / name).read_bytes()).hexdigest() == digest, name


@pytest.mark.req("RCA-1", "REV-1", "ISO-4.1.6")
@pytest.mark.parametrize(("agent", "input_sha256", "digest"), [
    ("rca", S1_RCA_INPUT_SHA256, RCA_V2_SHA256),
    ("review", S1_REVIEW_INPUT_SHA256, REVIEW_V2_SHA256),
])
def test_story_s1_rca_and_review_answers_are_v2_answers_to_the_same_input(agent, input_sha256, digest):
    import json
    from pathlib import Path

    from ui.stories import STORIES_DIR, load_story

    raw = json.loads((Path(STORIES_DIR) / "S1.json").read_text(encoding="utf-8"))
    stored = raw["answers"][agent]
    assert (stored["prompt_version"], stored["prompt_sha256"], stored["model_id"]) == ("2", digest, "claude-opus-5-5")
    assert stored["input_sha256"] == input_sha256
    assert hashlib.sha256(stored["input"].encode("utf-8")).hexdigest() == input_sha256
    answer = load_story(Path(STORIES_DIR) / "S1.json").answers[agent]
    assert (answer.prompt_version, answer.prompt_sha256, answer.input_sha256) == ("2", digest, input_sha256)


STORY_RECORD_IDS = {"S1": "QE-0001", "S2": "QE-0002"}


@pytest.mark.req("TRI-1", "ISO-4.1.6")
@pytest.mark.parametrize("story_id", ["S1", "S2"])
def test_story_triage_answers_are_v2_answers_to_the_v2_input(story_id):
    import json
    from datetime import date
    from pathlib import Path

    from capa.event_details import check_event_details
    from capa.model import EventState, QualityEventRecord, RiskClass
    from capa.signatures import canonical_json
    from capa.triage import (
        HistoryEvent, OpenCapa, TriageContextV2, build_typed_triage_input, check_triage_v2_against_input,
        validate_triage_output_v2,
    )
    from ui.stories import STORIES_DIR, load_story

    raw = json.loads((Path(STORIES_DIR) / f"{story_id}.json").read_text(encoding="utf-8"))
    context = raw["agent_inputs"]["triage"]["context"]
    assert set(raw["agent_inputs"]["triage"]) == {"context"} and set(context) == {"similar_events", "open_capas"}
    record = QualityEventRecord(STORY_RECORD_IDS[story_id], raw["event_details"]["source"], EventState.TRIAGE_REVIEW, None, None,
                                check_event_details(raw["event_details"], date.max))
    built = build_typed_triage_input(record, TriageContextV2(
        tuple(HistoryEvent(item["event_id"], item["source"], date.fromisoformat(item["received_at"]), item["summary"]) for item in context["similar_events"]),
        tuple(OpenCapa(item["capa_id"], date.fromisoformat(item["opened_at"]), RiskClass(item["risk_class"]), item["problem"]) for item in context["open_capas"]),
    ))
    story = load_story(Path(STORIES_DIR) / f"{story_id}.json")
    answer = story.answers["triage"]
    assert answer.input == canonical_json({"record": built.record, "data": built.data})
    assert (answer.prompt_version, answer.prompt_sha256) == ("2", TRIAGE_V2_SHA256)
    output = raw["answers"]["triage"]["output"]
    validate_triage_output_v2(output)
    check_triage_v2_against_input(output, built)


@pytest.mark.req("TRI-1")
def test_a_story_with_a_v1_shaped_triage_answer_is_refused(tmp_path):
    import json
    from pathlib import Path

    from capa.signatures import canonical_json
    from ui.stories import STORIES_DIR, StoryError, load_story

    raw = json.loads((Path(STORIES_DIR) / "S2.json").read_text(encoding="utf-8"))
    answer = raw["answers"]["triage"]
    for key in ("potential_severity", "exposure", "direct_process", "repeat_finding"):
        del answer["output"][key]
    answer["output_sha256"] = hashlib.sha256(canonical_json(answer["output"]).encode("utf-8")).hexdigest()
    path = tmp_path / "S2.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(StoryError) as error:
        load_story(path)
    assert error.value.code == "invalid_output"
