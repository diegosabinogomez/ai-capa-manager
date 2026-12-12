"""Regression tests for RCA history causes from stored CAPA revisions."""

from __future__ import annotations

import copy
import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from capa import agent_inputs
from capa.model import Section
from capa.triage import risk_class_v2
from ui.workflow import fire_signed, load, receive, save_draft


STORY = json.loads((Path(__file__).resolve().parents[2] / "demo" / "stories" / "S1.json").read_text(encoding="utf-8"))


class Clock:
    def __init__(self) -> None:
        self.now = datetime.fromisoformat("2026-12-07T09:00:00+00:00")

    def __call__(self) -> datetime:
        self.now += timedelta(minutes=1)
        return self.now


def details(product: str) -> dict[str, object]:
    return {"schema_version": "1", "source": "ncr", "received_on": "2026-11-20", "product": product,
            "lot": None, "description": f"{product} nonconformity."}


def open_capa(db, clock, product: str) -> str:
    event = receive(db, clock, "U01", details(product))
    risk = risk_class_v2(2, 2, False, False)
    opened = fire_signed(db, clock, event.id, "triage_open_capa", "U01", ["U01"], {
        "potential_severity": "3", "exposure": "contained", "occurrence": "2", "direct_process": False,
        "repeat_finding": False, "risk_class": risk, "rationale": "Opened by a person.", "owner_id": "U02",
    })
    return opened.capa_id


def approve(db, clock, capa_id: str, section: Section, content: dict[str, object], params: dict[str, object] | None = None) -> None:
    transitions = {
        Section.PROBLEM_RISK: ("approve_problem_risk", {}),
        Section.CONTAINMENT: ("approve_containment", {"containment_needed": True}),
        Section.INVESTIGATION: ("approve_investigation", {"cause_basis": "root_cause"}),
        Section.ACTION_PLAN: ("approve_action_plan", {}),
        Section.IMPLEMENTATION: ("approve_implementation", {}),
    }
    save_draft(db, clock, capa_id, "U02", content, "draft")
    transition, default = transitions[section]
    fire_signed(db, clock, capa_id, transition, "U01", ["U02", "U01"], default if params is None else params)


def to_investigation(db, clock, product: str) -> str:
    capa_id = open_capa(db, clock, product)
    approve(db, clock, capa_id, Section.PROBLEM_RISK, {
        "statement": f"{product} problem.", "severity": 2, "occurrence": 2, "risk_change_reason": None,
    })
    approve(db, clock, capa_id, Section.CONTAINMENT, {
        "actions": [{"id": "C1", "description": "Hold stock.", "owner": "U02", "done_on": "2026-12-01", "result": None}],
        "none_needed_reason": None, "evidence": ["Hold list"],
    })
    return capa_id


def investigation(root_causes: list[dict[str, object]], potential_causes: list[dict[str, object]] | None = None) -> dict[str, object]:
    content = copy.deepcopy(STORY["drafts"]["investigation"])
    content["root_causes"] = root_causes
    if potential_causes is not None:
        content["potential_causes"] = potential_causes
    return content


def history(machine, capa_id: str) -> list[dict[str, object]]:
    return agent_inputs.rca_input(machine, capa_id).data["rca_view"]["history"]


@pytest.mark.req("LIVE-2", "RCA-1")
def test_history_uses_the_latest_signed_investigation_not_a_later_draft(tmp_path):
    db, clock = tmp_path / "ui.sqlite3", Clock()
    prior = to_investigation(db, clock, "Prior")
    signed_cause = "R" * 301
    approve(db, clock, prior, Section.INVESTIGATION,
            investigation([{"id": "RC1", "text": signed_cause, "evidence": ["Evidence."]}]))
    for section in (Section.ACTION_PLAN, Section.IMPLEMENTATION):
        approve(db, clock, prior, section, copy.deepcopy(STORY["drafts"])[section.value])
    fire_signed(db, clock, prior, "start_effectiveness_review", "U01", [], {"trigger": "window_elapsed"})
    save_draft(db, clock, prior, "U02", STORY["drafts"]["effectiveness"], "draft")
    fire_signed(db, clock, prior, "approve_effectiveness_fail", "U01", ["U02", "U01"], {"result": "fail", "reason": "Recurred."})
    save_draft(db, clock, prior, "U02", investigation([{"id": "RC2", "text": "Later draft.", "evidence": []}]), "draft")
    no_signed_investigation = open_capa(db, clock, "No signed investigation")
    current = to_investigation(db, clock, "Current")

    entries = {item["id"]: item for item in history(load(db, clock), current)}

    assert entries[prior]["cause"] == signed_cause[:300]
    assert entries[no_signed_investigation]["cause"] is None


@pytest.mark.req("LIVE-2", "RCA-1")
def test_history_never_uses_potential_causes_or_hypotheses_as_a_cause(tmp_path):
    db, clock = tmp_path / "ui.sqlite3", Clock()
    prior = to_investigation(db, clock, "Prior")
    approve(db, clock, prior, Section.INVESTIGATION,
            investigation([], [{"id": "PC1", "text": "Potential cause.", "evidence": ["Evidence."]}]),
            {"cause_basis": "potential_cause"})
    current = to_investigation(db, clock, "Current")

    entry = next(item for item in history(load(db, clock), current) if item["id"] == prior)

    assert entry["cause"] is None
