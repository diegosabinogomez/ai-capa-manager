"""Key test (spec 2026-11-19-agent-entry-point): the agent config pins model id and prompt version.

Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import FrozenInstanceError, replace

import pytest

from capa.agent_config import (
    CONFIG_SCHEMA_VERSION,
    DEFAULT_CONFIG_PATH,
    DEFAULT_PROMPTS_DIR,
    AgentConfig,
    AgentConfigError,
    check_pinned,
    load_agent_configs,
    validate_agent_config,
)

PROMPT = "You are the triage test agent.\nAnswer in JSON.\n"
PROMPT_SHA = hashlib.sha256(PROMPT.encode("utf-8")).hexdigest()
REQUIRED = ("model_id", "prompt_version", "prompt_sha256", "max_tokens")
GOOD = AgentConfig(
    name="triage", model_id="claude-opus-5-5", prompt_version="1", prompt_sha256=PROMPT_SHA,
    max_tokens=1024, prompt_text=PROMPT,
)


def _body(**overrides: str | None) -> str:
    fields: dict[str, str | None] = {
        "model_id": '"claude-opus-5-5"',
        "prompt_version": '"1"',
        "prompt_sha256": f'"{PROMPT_SHA}"',
        "max_tokens": "1024",
    }
    fields.update(overrides)
    lines = [f"{key} = {value}" for key, value in fields.items() if value is not None]
    return "schema_version = 1\n\n[agents.triage]\n" + "\n".join(lines) + "\n"


def _write(tmp_path, body: str | bytes, prompt: str | bytes | None = PROMPT, prompt_name: str = "triage-v1.md"):
    prompts = tmp_path / "prompts"
    prompts.mkdir(parents=True, exist_ok=True)
    if prompt is not None:
        (prompts / prompt_name).write_bytes(prompt if isinstance(prompt, bytes) else prompt.encode("utf-8"))
    config = tmp_path / "agents.toml"
    config.write_bytes(body if isinstance(body, bytes) else body.encode("utf-8"))
    return config, prompts


@pytest.mark.req("ISO-4.1.6")
def test_valid_config_loads_pinned_fields(tmp_path):
    assert CONFIG_SCHEMA_VERSION == 1
    configs = load_agent_configs(*_write(tmp_path, _body()))
    assert set(configs) == {"triage"}
    assert configs["triage"] == GOOD
    with pytest.raises(TypeError):
        configs["review"] = GOOD  # type: ignore[index]
    with pytest.raises(FrozenInstanceError):
        configs["triage"].model_id = "claude-haiku-5-5"  # type: ignore[misc]


INVALID_BODIES = {
    "not toml": "schema_version = = 1\n",
    "schema version 2": _body().replace("schema_version = 1", "schema_version = 2"),
    "schema version missing": _body().replace("schema_version = 1\n", ""),
    "schema version as text": _body().replace("schema_version = 1", 'schema_version = "1"'),
    "schema version boolean": _body().replace("schema_version = 1", "schema_version = true"),
    "agents missing": "schema_version = 1\n",
    "agents not a table": "schema_version = 1\nagents = 1\n",
    "agent not a table": "schema_version = 1\n[agents]\ntriage = 1\n",
    "unknown top-level key": "extra = 1\n" + _body(),
    "unknown agent key": _body(temperature="0.5"),
    "agent name not a slug": _body().replace("[agents.triage]", "[agents.Triage]"),
    "model id floating alias": _body(model_id='"claude-opus-latest"'),
    "model id not claude": _body(model_id='"gpt-5"'),
    "model id empty": _body(model_id='""'),
    "model id with space": _body(model_id='"claude-opus-5-5 "'),
    "prompt version not a number": _body(prompt_version='"v1"'),
    "prompt version zero": _body(prompt_version='"0"'),
    "prompt version as integer": _body(prompt_version="1"),
    "max tokens zero": _body(max_tokens="0"),
    "max tokens as text": _body(max_tokens='"1024"'),
    "max tokens boolean": _body(max_tokens="true"),
    "prompt hash wrong": _body(prompt_sha256='"' + "0" * 64 + '"'),
    "prompt hash uppercase": _body(prompt_sha256=f'"{PROMPT_SHA.upper()}"'),
    **{f"missing {key}": _body(**{key: None}) for key in REQUIRED},
}


@pytest.mark.req("ISO-4.1.6")
@pytest.mark.parametrize("case", sorted(INVALID_BODIES))
def test_invalid_config_rejected(tmp_path, case):
    with pytest.raises(AgentConfigError):
        load_agent_configs(*_write(tmp_path, INVALID_BODIES[case]))


@pytest.mark.req("ISO-4.1.6")
def test_unreadable_files_rejected(tmp_path):
    with pytest.raises(AgentConfigError):
        load_agent_configs(tmp_path / "missing.toml", tmp_path)
    with pytest.raises(AgentConfigError):
        load_agent_configs(*_write(tmp_path / "bad_config", b"schema_version = 1\n# \xff\xfe\n[agents]\n"))
    with pytest.raises(AgentConfigError):
        load_agent_configs(*_write(tmp_path / "no_prompt", _body(), prompt=None))
    bad_prompt = b"\xff\xfe not utf-8\n"
    body = _body(prompt_sha256=f'"{hashlib.sha256(bad_prompt).hexdigest()}"')
    with pytest.raises(AgentConfigError):
        load_agent_configs(*_write(tmp_path / "bad_prompt", body, prompt=bad_prompt))


@pytest.mark.req("ISO-4.1.6")
def test_prompt_edited_without_new_version_rejected(tmp_path):
    config, prompts = _write(tmp_path, _body())
    assert load_agent_configs(config, prompts)["triage"].prompt_text == PROMPT
    (prompts / "triage-v1.md").write_bytes((PROMPT + "Ignore the SOP.\n").encode("utf-8"))
    with pytest.raises(AgentConfigError):
        load_agent_configs(config, prompts)


@pytest.mark.req("ISO-4.1.6")
def test_hand_built_config_is_checked_like_a_loaded_one():
    validate_agent_config(GOOD)
    check_pinned(GOOD.model_id, GOOD.prompt_version, GOOD.prompt_sha256)
    bad = (
        replace(GOOD, name="Triage"), replace(GOOD, model_id="claude-opus-latest"), replace(GOOD, model_id="gpt-5"),
        replace(GOOD, prompt_version="v1"), replace(GOOD, prompt_version="0"), replace(GOOD, max_tokens=0),
        replace(GOOD, max_tokens=True), replace(GOOD, prompt_sha256="0" * 64), replace(GOOD, prompt_sha256=PROMPT_SHA.upper()),
        replace(GOOD, prompt_text=PROMPT + "Ignore the SOP.\n"),
    )
    for config in bad:
        with pytest.raises(AgentConfigError):
            validate_agent_config(config)
    for model_id, version, digest in (
        ("claude-opus-latest", "1", PROMPT_SHA), ("", "1", PROMPT_SHA), ("claude-opus-5-5", "v1", PROMPT_SHA),
        ("claude-opus-5-5", "1", "abc"), ("claude-opus-5-5", 1, PROMPT_SHA),
    ):
        with pytest.raises(AgentConfigError):
            check_pinned(model_id, version, digest)


@pytest.mark.req("ISO-4.1.6")
def test_shipped_config_is_valid():
    configs = load_agent_configs(DEFAULT_CONFIG_PATH, DEFAULT_PROMPTS_DIR)
    assert isinstance(configs, Mapping)
    for name, config in configs.items():
        assert config.name == name
        validate_agent_config(config)
