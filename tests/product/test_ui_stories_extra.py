"""Additional ordering coverage for prepared-story validation."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from capa.signatures import canonical_json
from ui.stories import StoryError, load_story

REPO = Path(__file__).resolve().parents[2]


def raw_story() -> dict:
    return json.loads((REPO / "demo" / "stories" / "S1.json").read_text(encoding="utf-8"))


@pytest.mark.req("CA-a", "RCA-1")
def test_hashes_are_checked_for_every_answer_before_any_output_validator(tmp_path):
    story = raw_story()
    story["answers"]["rca"]["output"] = {}
    story["answers"]["rca"]["output_sha256"] = hashlib.sha256(canonical_json({}).encode("utf-8")).hexdigest()
    input_text = story["answers"]["triage"]["input"]
    story["answers"]["triage"]["input"] = input_text[:-1] + ("x" if input_text[-1] != "x" else "y")
    path = tmp_path / "S1.json"
    path.write_text(json.dumps(story, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(StoryError) as caught:
        load_story(path)
    assert caught.value.code == "hash_mismatch"
