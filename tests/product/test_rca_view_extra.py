"""Additional executor regressions for RCA view parsing."""

from __future__ import annotations

import copy
import threading

import pytest

from capa.rca import RcaViewError, parse_rca_view


VIEW = {
    "schema_version": "1",
    "capa_id": "CAPA-0101",
    "company": "Alder Medical (fictitious)",
    "product": "Pump",
    "risk_class": "medium",
    "nonconformity": "detected",
    "owner": "U01",
    "qam": "U02",
    "events": [{"id": "QE-0001", "source": "ncr", "received_on": "2026-03-04", "description": "Pump stopped."}],
    "problem_statement": "Pumps stop.",
    "containment": [],
    "draft_causes": [{"id": "DC1", "text": "Operator error.", "source": "author"}],
    "history": [{"id": "CAPA-0001", "kind": "capa", "date": "2025-01-02", "product": "Pump", "problem": "Latch wear.", "cause": None}],
}


class _CopyChangingView(dict):
    def __init__(self, replacement: tuple[str, object]) -> None:
        super().__init__(copy.deepcopy(VIEW))
        self._replacement = replacement

    def __deepcopy__(self, memo: dict[int, object]) -> dict[str, object]:
        copied = copy.deepcopy(dict(self), memo)
        copied[self._replacement[0]] = self._replacement[1]
        return copied


@pytest.mark.req("RCA-1")
@pytest.mark.parametrize(
    ("field", "replacement"),
    [("capa_id", 12345), ("history", "not a list")],
)
def test_copy_changed_after_validation_is_bad_shape(field: str, replacement: object) -> None:
    with pytest.raises(RcaViewError) as caught:
        parse_rca_view(_CopyChangingView((field, replacement)))

    assert caught.value.code == "bad_shape"


@pytest.mark.req("RCA-1")
def test_valid_plain_dict_is_unchanged() -> None:
    value = copy.deepcopy(VIEW)
    original = copy.deepcopy(value)

    parse_rca_view(value)

    assert value == original


@pytest.mark.req("RCA-1")
@pytest.mark.parametrize("value", [threading.Lock(), (item for item in [])])
def test_noncopyable_top_level_input_is_bad_shape(value: object) -> None:
    with pytest.raises(RcaViewError) as caught:
        parse_rca_view(value)

    assert caught.value.code == "bad_shape"


@pytest.mark.req("RCA-1")
def test_noncopyable_history_value_is_bad_shape() -> None:
    value = copy.deepcopy(VIEW)
    value["history"][0]["problem"] = threading.Lock()

    with pytest.raises(RcaViewError) as caught:
        parse_rca_view(value)

    assert caught.value.code == "bad_shape"


@pytest.mark.req("RCA-1")
def test_noncopyable_extra_event_value_is_bad_shape() -> None:
    value = copy.deepcopy(VIEW)
    value["events"][0]["extra"] = threading.Lock()

    with pytest.raises(RcaViewError) as caught:
        parse_rca_view(value)

    assert caught.value.code == "bad_shape"
