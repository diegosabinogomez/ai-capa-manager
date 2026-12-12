"""Deterministic backend used by automated tests."""

from __future__ import annotations

from collections.abc import Mapping

from capa.agent_config import AgentConfig


class FakeBackend:
    def __init__(self, answers: Mapping[str, str | BaseException]) -> None:
        self.answers = answers
        self.calls: list[tuple[AgentConfig, str]] = []

    def complete(self, config: AgentConfig, payload: str) -> str:
        self.calls.append((config, payload))
        if config.name not in self.answers:
            raise LookupError(config.name)
        answer = self.answers[config.name]
        if isinstance(answer, BaseException):
            raise answer
        return answer
