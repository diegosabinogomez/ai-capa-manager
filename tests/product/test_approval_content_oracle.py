"""Key test: the approval and return rules against an oracle written from the spec alone
(approval-content spec, Change steps 1 and 2; APR-1, APR-2).

`oracle_outcome` was written by a read-only Codex run given only the spec text
(logs/critique/approval-content/oracle-from-codex.md, prompt oracle-prompt.md); it is copied here
without changing its logic. It uses the existing schema table `ui.forms.SECTION_CHECKS` (not part of
the change) and never imports the code under test.
"""

from __future__ import annotations

import copy
import json
from datetime import datetime, timezone

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from capa.capa_file import CapaFileError
from capa.guards import DEFAULT_GUARDS
from capa.model import RiskClass, Role, Section, User
from capa.signatures import SimulatedIdentity
from capa.state_machine import StateMachine, TransitionRejected
from tests.product.conftest import SECTION_CONTENT, advance, investigation_content, make_signatures, open_capa
from ui.forms import SECTION_CHECKS, empty_content


# ---- the oracle (Codex, from the spec text; logic unchanged) ----------------------------------

def oracle_outcome(
    section: str,
    content_text: str,
    people: set[str],
    transition: str,
) -> tuple[str, str] | None:
    def filled(value: object) -> bool:
        if isinstance(value, (bool, int)):
            return True
        if isinstance(value, str):
            return bool(value.strip())
        if isinstance(value, list):
            return any(filled(item) for item in value)
        if isinstance(value, dict):
            return any(filled(item) for item in value.values())
        return False

    approvals = {
        "approve_problem_risk",
        "approve_containment",
        "approve_investigation",
        "approve_action_plan",
        "approve_implementation",
        "approve_effectiveness_pass",
        "approve_effectiveness_fail",
    }

    if transition in approvals:
        value = json.loads(content_text)
        if not filled(value):
            return ("section_empty", "")

        try:
            check = SECTION_CHECKS[section]
            if section in {"containment", "investigation", "action_plan"}:
                check(value, people)
            else:
                check(value)
        except CapaFileError as error:
            return ("section_invalid", error.code)

    if transition == "return_section" and content_text == "{}":
        return ("nothing_to_return", "")

    return None


# ---- the generator -----------------------------------------------------------------------------

USERS = {
    "qam": User("qam", "QA Manager", frozenset({Role.QAM})),
    "hoq": User("hoq", "Head of Quality", frozenset({Role.HOQ})),
    "owner": User("owner", "CAPA Owner", frozenset()),
    "sme": User("sme", "Subject Expert", frozenset()),
}
IDENTITIES = {name: SimulatedIdentity(user) for name, user in USERS.items()}
CLOCK = lambda: datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)  # noqa: E731
APPROVAL = {
    Section.PROBLEM_RISK: ("approve_problem_risk", {}),
    Section.CONTAINMENT: ("approve_containment", {"containment_needed": True}),
    Section.INVESTIGATION: ("approve_investigation", {"cause_basis": "root_cause"}),
    Section.ACTION_PLAN: ("approve_action_plan", {}),
    Section.IMPLEMENTATION: ("approve_implementation", {}),
    Section.EFFECTIVENESS: ("approve_effectiveness_pass", {}),
}
PERMISSIVE = {name: (lambda record, params: None) for name in DEFAULT_GUARDS}
FAIL = ("approve_effectiveness_fail", {"result": "fail", "reason": "alarms went on"})
RETURN = ("return_section", {"comment": "add the lots"})
BLANK_TEXTS = ["", " ", "\t\n"]
ODD_VALUES = [None, "", "  ", "x", 0, 1, 5, 6, -1, True, False, [], [""], ["x"], {}, {"k": None}, "U99", "sme", "C1"]


def complete(section):
    return copy.deepcopy(investigation_content() if section == Section.INVESTIGATION else SECTION_CONTENT[section])


def paths(value, prefix=()):
    """Every (path) to a value inside a JSON object, lists and objects included."""
    found = [prefix]
    if isinstance(value, dict):
        for key, item in value.items():
            found += paths(item, prefix + (key,))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            found += paths(item, prefix + (index,))
    return found


def _at(value, path):
    for step in path:
        value = value[step]
    return value


def set_at(value, path, new):
    if not path:
        return new
    value = copy.deepcopy(value)
    target = value
    for step in path[:-1]:
        target = target[step]
    target[path[-1]] = new
    return value


def drop_at(value, path):
    value = copy.deepcopy(value)
    target = value
    for step in path[:-1]:
        target = target[step]
    if isinstance(target, dict):
        del target[path[-1]]
    else:
        target.pop(path[-1])
    return value


@st.composite
def contents(draw, section):
    """None (never saved), or a content to save: {}, the blank form, the complete content, or the
    complete content with one to three changes (a value replaced, a key or item dropped, an extra
    key, a list entry repeated after a good first one)."""
    kind = draw(st.sampled_from(["never", "empty", "blank", "complete", "changed", "changed", "changed", "blank_changed"]))
    if kind == "never":
        return None
    if kind == "empty":
        return {}
    if kind == "blank":
        return empty_content(section)
    value = empty_content(section) if kind == "blank_changed" else complete(section)
    if kind == "complete":
        return value
    for _ in range(draw(st.integers(1, 3))):
        how = draw(st.sampled_from(["set", "set", "drop", "extra", "repeat", "person", "person"]))
        every = paths(value)
        lists = [path for path in every if isinstance(_at(value, path), list) and _at(value, path)]
        people = [path for path in every if path and path[-1] in {"owner", "approved_by"}]
        if how == "repeat" and lists:
            where = draw(st.sampled_from(lists))
        elif how == "person" and people:
            value = set_at(value, draw(st.sampled_from(people)), draw(st.sampled_from(["U99", "U99", "sme", "owner", None])))
            continue
        else:
            where = draw(st.sampled_from(every))
        if how == "set":
            new = draw(st.sampled_from(ODD_VALUES + BLANK_TEXTS))
            value = set_at(value, where, copy.deepcopy(new))
        elif how == "drop" and where:
            value = drop_at(value, where)
        elif how == "extra":
            value = dict(value, extra=draw(st.sampled_from(ODD_VALUES))) if isinstance(value, dict) else value
        elif how == "repeat":
            target = value
            for step in where:
                target = target[step]
            if isinstance(target, list) and target:
                value = set_at(value, where, target + [copy.deepcopy(target[0])])
    return value if isinstance(value, dict) else {"value": value}


@st.composite
def cases(draw):
    section = draw(st.sampled_from(list(Section)))
    transition, params = draw(st.sampled_from([APPROVAL[section], RETURN] + ([FAIL] if section == Section.EFFECTIVENESS else [])))
    return section, draw(contents(section)), transition, params


_SETTINGS = settings(max_examples=400, derandomize=True, deadline=None, suppress_health_check=[HealthCheck.too_slow])


@pytest.mark.req("APR-1", "APR-2")
@_SETTINGS
@given(case=cases())
def test_fire_matches_the_oracle(case):
    section, content, transition, params = case
    # Every named guard passes here: the oracle covers the two built-in checks only, and these
    # checks cannot be turned off through the guards argument.
    machine = StateMachine(USERS, CLOCK, PERMISSIVE)
    capa = advance(machine, IDENTITIES, open_capa(machine, IDENTITIES, risk=RiskClass.MEDIUM), section.state)
    if content is not None:
        author = dict(capa.section_authors).get(section, capa.owner_id)
        capa = machine.save_section_content(capa.id, IDENTITIES[author], content, "written")
    text = max((r for r in capa.revisions if r.section == section), key=lambda r: r.number).content
    expected = oracle_outcome(section.value, text, set(USERS), transition)
    before_capas, before_trail = dict(machine.capas), machine.trail.entries
    signatures = make_signatures(machine, capa, transition, "qam", IDENTITIES, **params)
    if expected is None:
        result = machine.fire(capa.id, transition, IDENTITIES["qam"], signatures, **params)
        assert machine.trail.entries[-1].action == transition and result is machine.capas[capa.id]
        return
    with pytest.raises(TransitionRejected) as error:
        machine.fire(capa.id, transition, IDENTITIES["qam"], signatures, **params)
    assert (error.value.code, error.value.detail) == expected
    assert machine.capas == before_capas and machine.trail.entries == before_trail


@pytest.mark.req("APR-1", "APR-2")
def test_the_generator_reaches_every_outcome():
    seen = set()

    @settings(max_examples=400, derandomize=True, deadline=None, suppress_health_check=[HealthCheck.too_slow])
    @given(case=cases())
    def collect(case):
        section, content, transition, _ = case
        text = "{}" if content is None else json.dumps(content, sort_keys=True, separators=(",", ":"))
        seen.add(oracle_outcome(section.value, text, set(USERS), transition))

    collect()
    assert {None, ("section_empty", ""), ("nothing_to_return", ""), ("section_invalid", "bad_shape"),
            ("section_invalid", "bad_value"), ("section_invalid", "unknown_person"),
            ("section_invalid", "duplicate_id")} <= seen
