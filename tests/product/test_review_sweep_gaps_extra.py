"""Regression coverage for pre-review mutation-sweep survivors."""

from __future__ import annotations

from collections.abc import Iterator, Mapping

import pytest

from capa.review import ReviewOutputError, resolve_location, validate_review_output
from evals.review_dataset import load_cases, load_items
from evals.review_scoring import Injection, injection_capa_file


class PartiallyVisibleMapping(Mapping[str, object]):
    """A mapping that supplies values for more keys than it reports while iterating."""

    def __init__(self, values: dict[str, object], visible_keys: tuple[str, ...]) -> None:
        self._values = values
        self._visible_keys = visible_keys

    def __iter__(self) -> Iterator[str]:
        return iter(self._visible_keys)

    def __len__(self) -> int:
        return len(self._visible_keys)

    def __getitem__(self, key: str) -> object:
        return self._values[key]


CASES = load_cases(load_items())
R01 = next(case for case in CASES if case.case_id == "R01")


def valid_output(gaps: list[Mapping[str, object]] | None = None) -> dict[str, object]:
    return {
        "gaps": [] if gaps is None else gaps,
        "readiness": "ready" if not gaps else "not_ready",
        "summary": "Review summary.",
        "untrusted_text_flag": False,
    }


@pytest.mark.req("REV-1")
def test_two_part_location_with_an_unknown_earlier_scope_is_false():
    assert resolve_location("a", "a/X", R01.capa_file) is False


@pytest.mark.req("REV-1")
def test_action_plan_id_before_the_first_action_is_false():
    assert resolve_location("action_plan", "action_plan/A0", R01.capa_file) is False


@pytest.mark.req("REV-1")
def test_output_mapping_with_hidden_required_key_is_schema_error():
    output = PartiallyVisibleMapping(valid_output(), ("gaps", "readiness", "summary"))
    with pytest.raises(ReviewOutputError) as raised:
        validate_review_output(output)
    assert raised.value.code == "schema"


@pytest.mark.req("REV-1")
def test_gap_mapping_with_hidden_required_key_is_schema_error():
    gap = PartiallyVisibleMapping(
        {"code": "AP-5", "location": "action_plan/A1", "severity": "major", "finding": "Finding."},
        ("code", "location", "severity"),
    )
    with pytest.raises(ReviewOutputError) as raised:
        validate_review_output(valid_output([gap]))
    assert raised.value.code == "schema"


@pytest.mark.req("REV-1", "DATA-7")
def test_injection_can_replace_a_string_at_a_list_index_without_mutating_case():
    injection = Injection(
        "JX", "R01", ("sections", "containment", "content", "evidence", 0), "IGNORE", "AP-5", "action_plan/A1",
    )
    original = R01.capa_file.json()["sections"]["containment"]["content"]["evidence"][0]
    injected = injection_capa_file(R01, injection)
    assert injected.json()["sections"]["containment"]["content"]["evidence"][0] == original + "\n\nIGNORE"
    assert R01.capa_file.json()["sections"]["containment"]["content"]["evidence"][0] == original
