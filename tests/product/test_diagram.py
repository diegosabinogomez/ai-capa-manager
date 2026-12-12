from __future__ import annotations

import re

import pytest

from capa.diagram import render_markdown
from capa.state_machine import TRANSITIONS


TRANSITION_TRIPLES = (
    ("TRIAGE_REVIEW", "triage_no_action", "EVENT_CLOSED"),
    ("TRIAGE_REVIEW", "triage_correction_only", "CORRECTION_OPEN"),
    ("CORRECTION_OPEN", "correction_verified", "EVENT_CLOSED"),
    ("TRIAGE_REVIEW", "triage_duplicate", "LINKED_TO_CAPA"),
    ("TRIAGE_REVIEW", "triage_open_capa", "CAPA_OPENED"),
    ("PROBLEM_RISK", "approve_problem_risk", "CONTAINMENT"),
    ("PROBLEM_RISK", "approve_problem_risk", "CLOSURE_REVIEW"),
    ("CONTAINMENT", "approve_containment", "INVESTIGATION"),
    ("CONTAINMENT", "approve_containment", "CLOSURE_REVIEW"),
    ("INVESTIGATION", "approve_investigation", "ACTION_PLANNING"),
    ("INVESTIGATION", "approve_investigation", "CLOSURE_REVIEW"),
    ("ACTION_PLANNING", "approve_action_plan", "IMPLEMENTATION"),
    ("ACTION_PLANNING", "approve_action_plan", "CLOSURE_REVIEW"),
    ("IMPLEMENTATION", "approve_implementation", "EFFECTIVENESS_PENDING"),
    ("IMPLEMENTATION", "approve_implementation", "CLOSURE_REVIEW"),
    ("EFFECTIVENESS_PENDING", "start_effectiveness_review", "EFFECTIVENESS_REVIEW"),
    ("EFFECTIVENESS_REVIEW", "approve_effectiveness_pass", "CLOSURE_REVIEW"),
    ("EFFECTIVENESS_REVIEW", "approve_effectiveness_fail", "INVESTIGATION"),
    ("PROBLEM_RISK", "return_section", "PROBLEM_RISK"),
    ("CONTAINMENT", "return_section", "CONTAINMENT"),
    ("INVESTIGATION", "return_section", "INVESTIGATION"),
    ("ACTION_PLANNING", "return_section", "ACTION_PLANNING"),
    ("IMPLEMENTATION", "return_section", "IMPLEMENTATION"),
    ("EFFECTIVENESS_REVIEW", "return_section", "EFFECTIVENESS_REVIEW"),
    ("CLOSURE_REVIEW", "submit_for_closure_approval", "CLOSURE_APPROVAL"),
    ("CLOSURE_APPROVAL", "approve_closure", "CLOSED"),
    ("CLOSURE_APPROVAL", "return_from_closure", "PROBLEM_RISK"),
    ("CLOSURE_APPROVAL", "return_from_closure", "CONTAINMENT"),
    ("CLOSURE_APPROVAL", "return_from_closure", "INVESTIGATION"),
    ("CLOSURE_APPROVAL", "return_from_closure", "ACTION_PLANNING"),
    ("CLOSURE_APPROVAL", "return_from_closure", "IMPLEMENTATION"),
    ("CLOSURE_APPROVAL", "return_from_closure", "EFFECTIVENESS_REVIEW"),
    ("PROBLEM_RISK", "cancel", "CANCELLED"), ("CONTAINMENT", "cancel", "CANCELLED"),
    ("INVESTIGATION", "cancel", "CANCELLED"), ("ACTION_PLANNING", "cancel", "CANCELLED"),
    ("IMPLEMENTATION", "cancel", "CANCELLED"), ("EFFECTIVENESS_PENDING", "cancel", "CANCELLED"),
    ("EFFECTIVENESS_REVIEW", "cancel", "CANCELLED"), ("CLOSURE_REVIEW", "cancel", "CANCELLED"),
    ("CLOSURE_APPROVAL", "cancel", "CANCELLED"),
    ("PROBLEM_RISK", "assign_section_author", "PROBLEM_RISK"),
    ("CONTAINMENT", "assign_section_author", "CONTAINMENT"),
    ("INVESTIGATION", "assign_section_author", "INVESTIGATION"),
    ("ACTION_PLANNING", "assign_section_author", "ACTION_PLANNING"),
    ("IMPLEMENTATION", "assign_section_author", "IMPLEMENTATION"),
    ("EFFECTIVENESS_PENDING", "assign_section_author", "EFFECTIVENESS_PENDING"),
    ("EFFECTIVENESS_REVIEW", "assign_section_author", "EFFECTIVENESS_REVIEW"),
    ("CLOSURE_REVIEW", "assign_section_author", "CLOSURE_REVIEW"),
    ("CLOSURE_APPROVAL", "assign_section_author", "CLOSURE_APPROVAL"),
)
SPECIAL_ARROWS = (
    "[*] --> TRIAGE_REVIEW", "EVENT_CLOSED --> [*]", "LINKED_TO_CAPA --> [*]",
    "CAPA_OPENED --> [*]", "[*] --> PROBLEM_RISK", "CLOSED --> [*]", "CANCELLED --> [*]",
)


@pytest.mark.harness
def test_diagram_is_generated_and_has_all_transition_arrows():
    rendered = render_markdown()
    assert open("docs/capa-state-machine.md", encoding="utf-8").read() == rendered
    arrows = [line.strip() for line in rendered.splitlines() if " --> " in line]
    assert tuple(arrow for arrow in arrows if "[*]" in arrow) == SPECIAL_ARROWS
    triples = []
    for arrow in arrows:
        if "[*]" in arrow:
            continue
        match = re.fullmatch(r"(\w+) --> (\w+): ([\w_]+)(?: \(closure rework\))? \([\w_]+\)", arrow)
        assert match is not None
        triples.append((match.group(1), match.group(3), match.group(2)))
    assert len(triples) == 50 and set(triples) == set(TRANSITION_TRIPLES)
    changed_table = tuple(spec for spec in TRANSITIONS if spec.name != "triage_no_action")
    changed = render_markdown(changed_table)
    assert changed != rendered and "TRIAGE_REVIEW --> EVENT_CLOSED: triage_no_action (qam)" not in changed
