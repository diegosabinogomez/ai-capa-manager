"""Additional review-output safety coverage."""

from __future__ import annotations

from collections.abc import Iterator, Mapping

import pytest

from capa.review import ReviewOutputError, check_review_output
from capa.review_gaps import load_gap_catalogue
from evals.review_dataset import load_cases, load_items


class ExplodingMapping(Mapping[str, object]):
    def __iter__(self) -> Iterator[str]:
        raise RuntimeError("untrusted mapping")

    def __len__(self) -> int:
        return 4

    def __getitem__(self, key: str) -> object:
        raise RuntimeError("untrusted mapping")


@pytest.mark.req("REV-1")
def test_hostile_mapping_is_only_a_schema_failure():
    capa_file = load_cases(load_items())[0].capa_file
    with pytest.raises(ReviewOutputError) as raised:
        check_review_output(ExplodingMapping(), capa_file, load_gap_catalogue())
    assert raised.value.code == "schema"
