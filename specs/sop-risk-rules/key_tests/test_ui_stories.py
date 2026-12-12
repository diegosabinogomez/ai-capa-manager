"""Key tests: prepared stories and their recorded agent answers (streamlit-ui spec, Change step 5).

Copy of spec 2026-12-06-sop-risk-rules: the streamlit-ui key test with one change. RCA is now
pinned at prompt v2, so the stale prompt version in the "prompt version" fault is "1".

A recorded answer is only shown: it must be the pinned agent's answer to the stored input,
untouched, and reading a story writes nothing.
"""

from __future__ import annotations

import builtins
import copy
import hashlib
import json
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from capa.agent_config import load_pinned_agent_configs
from capa.model import RiskClass, Section
from capa.signatures import canonical_json
from ui.stories import STORIES_DIR, RecordedAnswer, Story, StoryError, load_stories, load_story, story_for
from ui.workflow import fire_signed, load, receive

REPO_STORIES = Path(__file__).resolve().parents[2] / "demo" / "stories"


class Counter:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 5, 9, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        self.now += timedelta(minutes=1)
        return self.now


def raw(name: str) -> dict:
    return json.loads((REPO_STORIES / f"{name}.json").read_text(encoding="utf-8"))


def write(tmp_path: Path, name: str, value: dict) -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(value, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return path


def rehash(answer: dict) -> None:
    answer["output_sha256"] = hashlib.sha256(canonical_json(answer["output"]).encode("utf-8")).hexdigest()


@pytest.mark.req("CA-a", "RCA-1", "REV-1")
def test_both_stories_load_with_their_recorded_answers():
    assert STORIES_DIR == REPO_STORIES
    stories, failed = load_stories()
    assert failed == ()
    assert [s.id for s in stories] == ["S1", "S2"]
    s1, s2 = stories
    assert isinstance(s1, Story) and set(s1.answers) == {"triage", "rca", "review"} and set(s2.answers) == {"triage"}
    assert set(s1.drafts) == set(Section) and s2.drafts == {}
    configs = load_pinned_agent_configs()
    for story in stories:
        source = raw(story.id)
        assert (story.title, story.notice, story.event_details) == (source["title"], source["notice"], source["event_details"])
        assert {section.value: content for section, content in story.drafts.items()} == source["drafts"]
        for name, answer in story.answers.items():
            stored = source["answers"][name]
            assert isinstance(answer, RecordedAnswer)
            assert {field: getattr(answer, field) for field in stored if field != "output"} == {
                field: value for field, value in stored.items() if field != "output"}
            assert dict(answer.output) == stored["output"]
            config = configs[name]
            assert (answer.agent, answer.model_id, answer.prompt_version, answer.prompt_sha256) == (
                name, config.model_id, config.prompt_version, config.prompt_sha256)
            assert answer.input_sha256 == hashlib.sha256(answer.input.encode("utf-8")).hexdigest()
            # The input it answered is the story's prepared input.
            assert json.loads(answer.input)["data"] is not None


def faults() -> list[tuple[str, str, object]]:
    def drop(key):
        return lambda s: s.pop(key)

    def answer_field(agent, field, value):
        return lambda s: s["answers"][agent].__setitem__(field, value)

    def drop_answer_field(agent, field):
        return lambda s: s["answers"][agent].pop(field)

    def unknown_agent(s):
        s["answers"]["planner"] = copy.deepcopy(s["answers"]["triage"])
        s["answers"]["planner"]["agent"] = "planner"

    def unknown_section(s):
        s["drafts"]["closure"] = {}

    def edit_input(s):
        text = s["answers"]["rca"]["input"]
        s["answers"]["rca"]["input"] = text[:-2] + ("x" if text[-2] != "x" else "y") + text[-1]

    def edit_output(s):
        s["answers"]["review"]["output"]["summary"] = s["answers"]["review"]["output"]["summary"] + " (edited)"

    def invalid_triage(s):
        s["answers"]["triage"]["output"]["proposal"] = "maybe"
        rehash(s["answers"]["triage"])

    def invalid_review(s):
        s["answers"]["review"]["output"]["readiness"] = "almost"
        rehash(s["answers"]["review"])

    return [
        ("no title", "bad_shape", drop("title")),
        ("no agent inputs", "bad_shape", drop("agent_inputs")),
        ("wrong schema version", "bad_shape", lambda s: s.__setitem__("schema_version", "2")),
        ("unknown agent", "bad_shape", unknown_agent),
        ("unknown section", "bad_shape", unknown_section),
        ("answer without recorded_at", "bad_shape", drop_answer_field("triage", "recorded_at")),
        ("answer of another agent", "bad_shape", answer_field("rca", "agent", "triage")),
        ("output not an object", "bad_shape", answer_field("triage", "output", ["x"])),
        ("input edited", "hash_mismatch", edit_input),
        ("output edited", "hash_mismatch", edit_output),
        ("input hash wrong", "hash_mismatch", answer_field("triage", "input_sha256", "0" * 64)),
        ("model id", "stale_answer", answer_field("review", "model_id", "claude-other-1")),
        ("prompt version", "stale_answer", answer_field("rca", "prompt_version", "1")),
        ("prompt sha256", "stale_answer", answer_field("triage", "prompt_sha256", "f" * 64)),
        ("triage output refused", "invalid_output", invalid_triage),
        ("review output refused", "invalid_output", invalid_review),
    ]


@pytest.mark.req("CA-a", "RCA-1", "REV-1")
@pytest.mark.parametrize("label,code,change", faults(), ids=[f[0] for f in faults()])
def test_each_fault_gives_its_own_code(tmp_path, label, code, change):
    story = raw("S1")
    change(story)
    with pytest.raises(StoryError) as caught:
        load_story(write(tmp_path, "S1.json", story))
    assert caught.value.code == code


@pytest.mark.req("CA-a")
def test_unreadable_files_are_bad_shape(tmp_path):
    (tmp_path / "S7.json").write_text("{not json", encoding="utf-8")
    (tmp_path / "S8.json").write_text("[]", encoding="utf-8")
    for name in ("S7.json", "S8.json", "missing.json"):
        with pytest.raises(StoryError) as caught:
            load_story(tmp_path / name)
        assert caught.value.code == "bad_shape"


@pytest.mark.req("CA-a", "RCA-1", "REV-1")
def test_load_stories_keeps_the_good_and_names_the_bad(tmp_path):
    shutil.copy(REPO_STORIES / "S2.json", tmp_path / "S2.json")
    shutil.copy(REPO_STORIES / "S1.json", tmp_path / "S1.json")
    stale = raw("S1")
    stale["id"] = "S9"
    stale["answers"]["triage"]["prompt_version"] = "9"
    write(tmp_path, "S9.json", stale)
    (tmp_path / "notes.txt").write_text("not a story", encoding="utf-8")
    stories, failed = load_stories(tmp_path)
    assert [s.id for s in stories] == ["S1", "S2"]
    assert failed == (("S9.json", "stale_answer"),)


@pytest.mark.req("CA-a")
def test_story_for_finds_the_story_by_event_details(tmp_path):
    clock = Counter()
    db = tmp_path / "ui.sqlite3"
    stories, _ = load_stories()
    s1, s2 = stories
    e1 = receive(db, clock, "U01", s1.event_details)
    other = dict(s2.event_details, description=s2.event_details["description"] + " Second report.")
    e2 = receive(db, clock, "U01", other)
    e3 = receive(db, clock, "U01", s2.event_details)
    opened = fire_signed(db, clock, e1.id, "triage_open_capa", "U01", ["U01"],
                         {"risk_class": RiskClass.HIGH, "rationale": "Free flow.", "owner_id": "U02"})
    machine = load(db, clock)
    assert story_for(machine, e1.id, stories) is s1
    assert story_for(machine, opened.capa_id, stories) is s1
    assert story_for(machine, e2.id, stories) is None
    assert story_for(machine, e3.id, stories) is s2
    assert story_for(machine, "QE-9999", stories) is None


@pytest.mark.req("CA-a", "CA-r")
def test_reading_stories_writes_nothing(monkeypatch):
    real_open = builtins.open

    def read_only_open(file, mode="r", *args, **kwargs):
        if any(flag in mode for flag in "wax+"):
            raise AssertionError(f"write open: {file} {mode}")
        return real_open(file, mode, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", read_only_open)
    monkeypatch.setattr(Path, "write_text", lambda *a, **k: (_ for _ in ()).throw(AssertionError("write_text")))
    monkeypatch.setattr(Path, "write_bytes", lambda *a, **k: (_ for _ in ()).throw(AssertionError("write_bytes")))
    before = {p.name: p.read_bytes() for p in REPO_STORIES.glob("*.json")}
    stories, failed = load_stories()
    assert len(stories) == 2 and failed == ()
    assert {p.name: p.read_bytes() for p in REPO_STORIES.glob("*.json")} == before
