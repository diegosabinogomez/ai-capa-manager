"""Key tests: a section is returned only when its current revision holds saved work, and the three
new refusals have their own plain words (approval-content spec, Change steps 2 and 3; APR-2, APR-1)."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from capa.model import CapaState, RevisionStatus, RiskClass, Section
from capa.state_machine import TransitionRejected
from tests.product.conftest import SECTION_CONTENT, advance, make_signatures, open_capa
from ui.forms import empty_content
from ui.labels import CODE_WORDS, refusal_words
from ui.workflow import UiError, fire_signed, load, receive, save_draft

STORIES = Path(__file__).resolve().parents[2] / "demo" / "stories"
COMMENT = {"comment": "Name the lot."}


def save(machine, identities, capa, content):
    capa = machine.capas[capa.id]
    section = next(item for item in Section if item.state == capa.state)
    author = dict(capa.section_authors).get(section, capa.owner_id)
    return machine.save_section_content(capa.id, identities[author], content, "written")


def give_back(machine, identities, capa, params=COMMENT, actor="qam"):
    capa = machine.capas[capa.id]
    signatures = make_signatures(machine, capa, "return_section", actor, identities, **params)
    return machine.fire(capa.id, "return_section", identities[actor], signatures, **params)


def refused(machine, identities, capa, actor="qam"):
    before_capas, before_trail = dict(machine.capas), machine.trail.entries
    with pytest.raises(TransitionRejected) as error:
        give_back(machine, identities, capa, actor=actor)
    assert machine.capas == before_capas and machine.trail.entries == before_trail
    return error.value.code, error.value.detail


def revisions(capa, section):
    return sorted((r for r in capa.revisions if r.section == section), key=lambda r: r.number)


@pytest.mark.req("APR-2")
def test_a_never_saved_first_revision_cannot_be_returned(machine, identities):
    capa = open_capa(machine, identities)
    assert refused(machine, identities, capa) == ("nothing_to_return", "")


@pytest.mark.req("APR-2")
def test_a_second_return_needs_a_save_in_between(machine, identities):
    capa = save(machine, identities, open_capa(machine, identities), SECTION_CONTENT[Section.PROBLEM_RISK])
    capa = give_back(machine, identities, capa)
    assert [(r.number, r.status) for r in revisions(capa, Section.PROBLEM_RISK)] == [
        (1, RevisionStatus.RETURNED), (2, RevisionStatus.OPEN)]
    # The PO's case: "Return with comment" clicked a second time with no new work.
    assert refused(machine, identities, capa) == ("nothing_to_return", "")
    capa = save(machine, identities, capa, dict(SECTION_CONTENT[Section.PROBLEM_RISK], statement="Lot L-4471 named."))
    capa = give_back(machine, identities, capa)
    assert [r.number for r in revisions(capa, Section.PROBLEM_RISK)] == [1, 2, 3]
    assert refused(machine, identities, capa) == ("nothing_to_return", "")


@pytest.mark.req("APR-2")
@pytest.mark.parametrize("content,allowed", [
    ({}, False),
    ({"anything": None}, True),
    ("blank form", True),
    ({"statement": "only the statement"}, True),
    (SECTION_CONTENT[Section.PROBLEM_RISK], True),
], ids=["empty-object", "one-key", "blank-form", "invalid", "complete"])
def test_any_save_other_than_an_empty_object_counts_as_new_work(content, allowed, machine, identities):
    # A return sends back what was written, also incomplete or invalid work; an empty object is
    # what a revision holds before its first save.
    if content == "blank form":
        content = empty_content(Section.PROBLEM_RISK)
    capa = save(machine, identities, open_capa(machine, identities), content)
    if allowed:
        returned = give_back(machine, identities, capa)
        assert revisions(returned, Section.PROBLEM_RISK)[0].status == RevisionStatus.RETURNED
    else:
        assert refused(machine, identities, capa) == ("nothing_to_return", "")


@pytest.mark.req("APR-2")
@pytest.mark.parametrize("section", [Section.CONTAINMENT, Section.ACTION_PLAN, Section.IMPLEMENTATION, Section.EFFECTIVENESS])
def test_every_section_state_follows_the_rule(section, machine, identities):
    capa = advance(machine, identities, open_capa(machine, identities), section.state)
    assert refused(machine, identities, capa) == ("nothing_to_return", "")
    capa = save(machine, identities, capa, SECTION_CONTENT[section])
    assert give_back(machine, identities, capa).state == section.state


@pytest.mark.req("APR-2")
def test_reopened_revisions_start_with_nothing_to_return(machine, identities):
    # After a failed effectiveness review: the new investigation revision.
    capa = advance(machine, identities, open_capa(machine, identities), CapaState.EFFECTIVENESS_REVIEW)
    capa = save(machine, identities, capa, SECTION_CONTENT[Section.EFFECTIVENESS])
    params = {"result": "fail", "reason": "alarms went on"}
    capa = machine.fire(capa.id, "approve_effectiveness_fail", identities["qam"],
                        make_signatures(machine, capa, "approve_effectiveness_fail", "qam", identities, **params), **params)
    assert capa.state == CapaState.INVESTIGATION and revisions(capa, Section.INVESTIGATION)[-1].content == "{}"
    assert refused(machine, identities, capa) == ("nothing_to_return", "")
    # After a return from closure approval: the reopened section; the return from closure itself
    # is not held by this rule.
    capa = advance(machine, identities, open_capa(machine, identities), CapaState.CLOSURE_APPROVAL)
    params = {"target_section": Section.ACTION_PLAN, "comment": "trace A1"}
    capa = machine.fire(capa.id, "return_from_closure", identities["qam"],
                        make_signatures(machine, capa, "return_from_closure", "qam", identities, **params), **params)
    assert capa.state == CapaState.ACTION_PLANNING
    assert refused(machine, identities, capa) == ("nothing_to_return", "")
    capa = save(machine, identities, capa, SECTION_CONTENT[Section.ACTION_PLAN])
    assert give_back(machine, identities, capa).state == CapaState.ACTION_PLANNING


@pytest.mark.req("APR-2")
def test_role_and_signature_checks_come_first(machine, identities):
    capa = open_capa(machine, identities)
    with pytest.raises(TransitionRejected) as error:
        give_back(machine, identities, capa, actor="hoq")
    assert error.value.code == "wrong_role"
    with pytest.raises(TransitionRejected) as error:
        machine.fire(capa.id, "return_section", identities["qam"], (), **COMMENT)
    assert error.value.code == "missing_signature"
    # The HoQ returning a QAM-written section is held to the same rule.
    own = open_capa(machine, identities, owner_id="qam")
    assert refused(machine, identities, own, actor="hoq") == ("nothing_to_return", "")


# ---- through the UI functions: the double click, and the words ---------------------------------

class Counter:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 5, 9, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        self.now += timedelta(minutes=1)
        return self.now


@pytest.mark.req("APR-2", "APR-1")
def test_the_ui_refuses_a_second_return_and_an_empty_approval_and_saves_nothing(tmp_path):
    db, clock = tmp_path / "ui.sqlite3", Counter()
    s1 = json.loads((STORIES / "S1.json").read_text(encoding="utf-8"))
    event = receive(db, clock, "U01", s1["event_details"])
    capa_id = fire_signed(db, clock, event.id, "triage_open_capa", "U01", ["U01"],
                          {"risk_class": RiskClass.HIGH, "rationale": "Alarm failure.", "owner_id": "U02"}).capa_id
    for code, call in (
        ("section_empty", lambda: fire_signed(db, clock, capa_id, "approve_problem_risk", "U01", ["U02", "U01"], {})),
        ("nothing_to_return", lambda: fire_signed(db, clock, capa_id, "return_section", "U01", ["U01"], COMMENT, COMMENT["comment"])),
    ):
        before = db.read_bytes()
        with pytest.raises(UiError) as error:
            call()
        assert error.value.code == code and db.read_bytes() == before
    save_draft(db, clock, capa_id, "U02", s1["drafts"]["problem_risk"], "prepared draft")
    fire_signed(db, clock, capa_id, "return_section", "U01", ["U01"], COMMENT, COMMENT["comment"])
    before = db.read_bytes()
    with pytest.raises(UiError) as error:
        fire_signed(db, clock, capa_id, "return_section", "U01", ["U01"], COMMENT, COMMENT["comment"])
    assert error.value.code == "nothing_to_return" and db.read_bytes() == before
    assert [e.action for e in load(db, clock).trail.entries].count("return_section") == 1


@pytest.mark.req("APR-1", "APR-2")
def test_the_three_refusals_have_their_own_words():
    words = {
        "section_empty": "Nothing is written in this section yet: its author must fill it in and save it first.",
        "section_invalid": "The saved section is incomplete or not valid: its author must correct it and save it first.",
        "nothing_to_return": "Nothing new was saved since this section was opened, so there is nothing to return.",
    }
    for code, text in words.items():
        assert CODE_WORDS[code] == text
        assert refusal_words(code) == text
        assert refusal_words(code, "bad_shape") == text
