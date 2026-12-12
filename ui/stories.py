"""Validated, read-only prepared demonstration stories."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from capa.agent_config import load_pinned_agent_configs
from capa.model import QualityEventRecord, Section
from capa.rca import validate_rca_output
from capa.review import validate_review_output
from capa.signatures import canonical_json
from capa.triage import validate_triage_output_v2


STORIES_DIR = Path(__file__).resolve().parents[1] / "demo" / "stories"


@dataclass(frozen=True)
class RecordedAnswer:
    agent: str
    model_id: str
    prompt_version: str
    prompt_sha256: str
    recorded_at: str
    input: str
    input_sha256: str
    output: Mapping
    output_sha256: str


@dataclass(frozen=True)
class Story:
    id: str
    title: str
    notice: str
    event_details: dict
    drafts: Mapping[Section, Mapping]
    answers: Mapping[str, RecordedAnswer]


class StoryError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


_TOP = {"schema_version", "id", "title", "notice", "event_details", "drafts", "agent_inputs", "answers"}
_ANSWER = {"agent", "model_id", "prompt_version", "prompt_sha256", "recorded_at", "input", "input_sha256", "output", "output_sha256"}
_VALIDATORS = {"triage": validate_triage_output_v2, "rca": validate_rca_output, "review": validate_review_output}


def _shape(value: object) -> dict:
    if not isinstance(value, dict) or set(value) != _TOP or value.get("schema_version") != "1":
        raise StoryError("bad_shape")
    if not all(isinstance(value[name], str) for name in ("id", "title", "notice")):
        raise StoryError("bad_shape")
    if not isinstance(value["event_details"], dict) or not isinstance(value["agent_inputs"], dict) or not isinstance(value["drafts"], dict) or not isinstance(value["answers"], dict):
        raise StoryError("bad_shape")
    if any(not isinstance(name, str) or name not in {section.value for section in Section} or not isinstance(content, dict) for name, content in value["drafts"].items()):
        raise StoryError("bad_shape")
    for name, answer in value["answers"].items():
        if name not in _VALIDATORS or not isinstance(answer, dict) or set(answer) != _ANSWER or answer.get("agent") != name:
            raise StoryError("bad_shape")
        if not isinstance(answer["output"], dict) or any(not isinstance(answer[field], str) for field in _ANSWER - {"output"}):
            raise StoryError("bad_shape")
    return value


def load_story(path: Path) -> Story:
    try:
        value = _shape(json.loads(path.read_text(encoding="utf-8")))
    except StoryError:
        raise
    except Exception:
        raise StoryError("bad_shape") from None
    for name, source in value["answers"].items():
        if hashlib.sha256(source["input"].encode("utf-8")).hexdigest() != source["input_sha256"] or hashlib.sha256(canonical_json(source["output"]).encode("utf-8")).hexdigest() != source["output_sha256"]:
            raise StoryError("hash_mismatch")
    for name, source in value["answers"].items():
        config = load_pinned_agent_configs().get(name)
        if config is None or (source["model_id"], source["prompt_version"], source["prompt_sha256"]) != (config.model_id, config.prompt_version, config.prompt_sha256):
            raise StoryError("stale_answer")
    for name, source in value["answers"].items():
        try:
            _VALIDATORS[name](source["output"])
        except Exception:
            raise StoryError("invalid_output") from None
    answers = {name: RecordedAnswer(**source) for name, source in value["answers"].items()}
    return Story(value["id"], value["title"], value["notice"], value["event_details"],
                 {Section(name): content for name, content in value["drafts"].items()}, answers)


def load_stories(directory: Path = STORIES_DIR) -> tuple[tuple[Story, ...], tuple[tuple[str, str], ...]]:
    stories: list[Story] = []
    failed: list[tuple[str, str]] = []
    for path in sorted(directory.glob("*.json")):
        try:
            stories.append(load_story(path))
        except StoryError as error:
            failed.append((path.name, error.code))
    return tuple(sorted(stories, key=lambda story: story.id)), tuple(failed)


def story_for(machine, record_id, stories) -> Story | None:
    record = machine.events.get(record_id)
    if record is None:
        capa = machine.capas.get(record_id)
        if capa is None or not capa.event_ids:
            return None
        record = machine.events.get(capa.event_ids[0])
    if not isinstance(record, QualityEventRecord):
        return None
    return next((story for story in stories if canonical_json(story.event_details) == record.details), None)
