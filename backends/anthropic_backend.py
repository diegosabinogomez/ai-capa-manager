"""Anthropic Messages backend; importing this module never constructs a client."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from capa.agent_config import AgentConfig


EFFORT = "high"


class AnthropicBackendError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class CallUsage:
    agent_name: str
    model_id: str
    input_tokens: int
    output_tokens: int


def _copy(value: object) -> object:
    if isinstance(value, Mapping):
        return {key: _copy(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_copy(item) for item in value]
    if isinstance(value, list):
        return [_copy(item) for item in value]
    return value


class AnthropicBackend:
    def __init__(self, client: object, output_schemas: Mapping[str, Mapping[str, object]]) -> None:
        self.client = client
        self.output_schemas = dict(output_schemas)
        self.usage: list[CallUsage] = []

    def complete(self, config: AgentConfig, payload: str) -> str:
        if config.name not in self.output_schemas:
            raise AnthropicBackendError("no_schema")
        schema = _copy(self.output_schemas[config.name])
        response = self.client.messages.create(  # type: ignore[attr-defined]
            model=config.model_id, max_tokens=config.max_tokens, system=config.prompt_text,
            messages=[{"role": "user", "content": payload}],
            output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": schema}},
        )
        if hasattr(response, "usage"):
            self.usage.append(CallUsage(config.name, config.model_id, response.usage.input_tokens, response.usage.output_tokens))
        if response.model != config.model_id:
            raise AnthropicBackendError("model_mismatch")
        if response.stop_reason != "end_turn":
            raise AnthropicBackendError("stop_" + str(response.stop_reason))
        texts = [block for block in response.content if getattr(block, "type", None) == "text"]
        if len(texts) != 1:
            raise AnthropicBackendError("no_text")
        return texts[0].text


def make_client() -> object:
    import anthropic
    return anthropic.Anthropic(max_retries=0)
