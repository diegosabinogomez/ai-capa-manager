"""Pinned configuration for product agents."""

from __future__ import annotations

import hashlib
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Mapping


CONFIG_SCHEMA_VERSION = 1
DEFAULT_CONFIG_PATH = Path(__file__).with_name("agents.toml")
DEFAULT_PROMPTS_DIR = Path(__file__).with_name("prompts")
DEFAULT_HISTORY_PATH = Path(__file__).with_name("prompt_history.toml")

_AGENT_NAME = re.compile(r"^[a-z][a-z0-9_]*$")
_MODEL_ID = re.compile(r"^claude-[a-z0-9]+(-[a-z0-9]+)*$")
_PROMPT_VERSION = re.compile(r"^[1-9][0-9]*$")
_PROMPT_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_AGENT_KEYS = {"model_id", "prompt_version", "prompt_sha256", "max_tokens"}


class AgentConfigError(ValueError):
    """The agent configuration is not a valid pinned configuration."""


@dataclass(frozen=True)
class AgentConfig:
    name: str
    model_id: str
    prompt_version: str
    prompt_sha256: str
    max_tokens: int
    prompt_text: str


def check_pinned(model_id: str, prompt_version: str, prompt_sha256: str) -> None:
    """Check the immutable identifiers recorded for an agent run."""
    if (
        not isinstance(model_id, str)
        or _MODEL_ID.fullmatch(model_id) is None
        or model_id.endswith("-latest")
        or not isinstance(prompt_version, str)
        or _PROMPT_VERSION.fullmatch(prompt_version) is None
        or not isinstance(prompt_sha256, str)
        or _PROMPT_SHA256.fullmatch(prompt_sha256) is None
    ):
        raise AgentConfigError("invalid pinned agent configuration")


def validate_agent_config(config: AgentConfig) -> None:
    """Validate a complete, already loaded agent configuration."""
    if not isinstance(config.name, str) or _AGENT_NAME.fullmatch(config.name) is None:
        raise AgentConfigError("invalid agent name")
    check_pinned(config.model_id, config.prompt_version, config.prompt_sha256)
    if type(config.max_tokens) is not int or config.max_tokens < 1:
        raise AgentConfigError("invalid max tokens")
    if not isinstance(config.prompt_text, str):
        raise AgentConfigError("invalid prompt text")
    digest = hashlib.sha256(config.prompt_text.encode("utf-8")).hexdigest()
    if digest != config.prompt_sha256:
        raise AgentConfigError("prompt hash does not match")


def load_agent_configs(config_path: Path, prompts_dir: Path) -> Mapping[str, AgentConfig]:
    """Load agent configurations and verify their versioned prompt files."""
    try:
        config_text = Path(config_path).read_text(encoding="utf-8")
        document = tomllib.loads(config_text)
        if not isinstance(document, dict) or set(document) != {"schema_version", "agents"}:
            raise AgentConfigError("invalid top-level configuration")
        if type(document["schema_version"]) is not int or document["schema_version"] != CONFIG_SCHEMA_VERSION:
            raise AgentConfigError("unsupported configuration schema")
        agents = document["agents"]
        if not isinstance(agents, dict):
            raise AgentConfigError("agents must be a table")

        loaded: dict[str, AgentConfig] = {}
        for name, values in agents.items():
            if not isinstance(values, dict) or set(values) != _AGENT_KEYS:
                raise AgentConfigError("invalid agent configuration fields")
            prompt_version = values["prompt_version"]
            if not isinstance(name, str) or _AGENT_NAME.fullmatch(name) is None or not isinstance(prompt_version, str) or _PROMPT_VERSION.fullmatch(prompt_version) is None:
                raise AgentConfigError("invalid agent name or prompt version")
            prompt_path = Path(prompts_dir) / f"{name}-v{prompt_version}.md"
            prompt_bytes = prompt_path.read_bytes()
            prompt_text = prompt_bytes.decode("utf-8")
            prompt_sha256 = values["prompt_sha256"]
            if not isinstance(prompt_sha256, str) or hashlib.sha256(prompt_bytes).hexdigest() != prompt_sha256:
                raise AgentConfigError("prompt hash does not match")
            config = AgentConfig(
                name=name,
                model_id=values["model_id"],
                prompt_version=prompt_version,
                prompt_sha256=prompt_sha256,
                max_tokens=values["max_tokens"],
                prompt_text=prompt_text,
            )
            validate_agent_config(config)
            loaded[name] = config
        return MappingProxyType(loaded)
    except AgentConfigError:
        raise
    except Exception as error:
        raise AgentConfigError("could not load agent configuration") from error


def load_prompt_history(path: Path) -> Mapping[tuple[str, str], str]:
    try:
        document = tomllib.loads(Path(path).read_text(encoding="utf-8"))
        if not isinstance(document, dict) or set(document) != {"schema_version", "prompts"}:
            raise AgentConfigError("invalid prompt history")
        if type(document["schema_version"]) is not int or document["schema_version"] != 1 or not isinstance(document["prompts"], list):
            raise AgentConfigError("invalid prompt history")
        history: dict[tuple[str, str], str] = {}
        versions: dict[str, list[int]] = {}
        for item in document["prompts"]:
            if not isinstance(item, dict) or set(item) != {"agent", "version", "sha256"}:
                raise AgentConfigError("invalid prompt history")
            agent, version, digest = item["agent"], item["version"], item["sha256"]
            if not isinstance(agent, str) or _AGENT_NAME.fullmatch(agent) is None or not isinstance(version, str) or _PROMPT_VERSION.fullmatch(version) is None or not isinstance(digest, str) or _PROMPT_SHA256.fullmatch(digest) is None:
                raise AgentConfigError("invalid prompt history")
            key = (agent, version)
            if key in history:
                raise AgentConfigError("duplicate prompt history")
            history[key] = digest
            versions.setdefault(agent, []).append(int(version))
        for values in versions.values():
            if sorted(values) != list(range(1, len(values) + 1)):
                raise AgentConfigError("gapped prompt history")
        return MappingProxyType(history)
    except AgentConfigError:
        raise
    except Exception as error:
        raise AgentConfigError("could not load prompt history") from error


def check_prompt_history(configs: Mapping[str, AgentConfig], history: Mapping[tuple[str, str], str]) -> None:
    for config in configs.values():
        if history.get((config.name, config.prompt_version)) != config.prompt_sha256:
            raise AgentConfigError("prompt is not in history")


def load_pinned_agent_configs(
    config_path: Path = DEFAULT_CONFIG_PATH,
    prompts_dir: Path = DEFAULT_PROMPTS_DIR,
    history_path: Path = DEFAULT_HISTORY_PATH,
) -> Mapping[str, AgentConfig]:
    configs = load_agent_configs(config_path, prompts_dir)
    check_prompt_history(configs, load_prompt_history(history_path))
    return configs
