"""Additional executor regressions for the RCA dataset loader."""

from __future__ import annotations

import copy
import hashlib
import json

import pytest

from capa.capa_file import canonical_json
from evals.rca_dataset import DEFAULT_CASES_PATH, RcaDatasetError, load_cases, load_recalls


def _digest(value: object) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


@pytest.mark.req("DATA-10")
def test_firm_trace_refuses_numeric_identifier_as_a_substring_in_c10(tmp_path) -> None:
    rows = [json.loads(line) for line in DEFAULT_CASES_PATH.read_text(encoding="utf-8").splitlines()]
    row = copy.deepcopy(rows[9])
    row["view"]["problem_statement"] += " Lot 9882461 checked."
    row["review"]["sha256"] = _digest({"fields": {key: value for key, value in row.items() if key != "review"}})
    rows[9] = row
    path = tmp_path / "cases.jsonl"
    path.write_text("".join(canonical_json(item) + "\n" for item in rows), encoding="utf-8")

    with pytest.raises(RcaDatasetError) as caught:
        load_cases(load_recalls(), path)

    assert caught.value.code == "firm_trace"
