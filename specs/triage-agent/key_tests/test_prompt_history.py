"""Key test (spec 2026-11-21-triage-agent): a used prompt version cannot come back with another hash.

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


@pytest.mark.req("ISO-4.1.6")
def test_shipped_history_keeps_triage_v1_and_matches_the_shipped_config():
    history = load_prompt_history(DEFAULT_HISTORY_PATH)
    assert history[("triage", "1")] == TRIAGE_V1_SHA256
    configs = load_pinned_agent_configs()
    assert set(configs) == {"triage"}
    triage = configs["triage"]
    assert (triage.model_id, triage.prompt_version, triage.prompt_sha256, triage.max_tokens) == (
        "claude-opus-5-5", "1", TRIAGE_V1_SHA256, 16000,
    )
    text = DEFAULT_HISTORY_PATH.read_text(encoding="utf-8")
    assert text.startswith("# Every prompt version ever pinned. Append only: never change or remove a line.\n")
