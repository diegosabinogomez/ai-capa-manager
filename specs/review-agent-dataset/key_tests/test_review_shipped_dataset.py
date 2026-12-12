"""Key test (spec 2026-11-24-review-agent-dataset): the shipped review dataset loads under every rule.

Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest

from capa.review_gaps import GAP_CATALOGUE_PATH, load_gap_catalogue
from capa.warning_letters import FIRM_PLACEHOLDER, LETTER_LIST_PATH, URL_PREFIX, load_letter_list
from evals.review_dataset import (
    DATASET_VERSION,
    DEFAULT_CASES_PATH,
    DEFAULT_ITEMS_PATH,
    agent_view,
    load_cases,
    load_items,
)


@pytest.fixture(scope="module")
def shipped():
    letters = load_letter_list(LETTER_LIST_PATH)
    items = load_items()
    cases = load_cases(items)
    return letters, items, cases, load_gap_catalogue()


@pytest.mark.req("DATA-4", "DATA-8")
def test_shipped_dataset_loads_with_defaults(shipped):
    letters, items, cases, catalogue = shipped
    assert DATASET_VERSION == "1"
    assert DEFAULT_ITEMS_PATH.name == "items-v1.jsonl" and DEFAULT_CASES_PATH.name == "cases-v1.jsonl"
    assert DEFAULT_ITEMS_PATH.parent.name == "review" and DEFAULT_ITEMS_PATH.parent == DEFAULT_CASES_PATH.parent
    assert load_items(DEFAULT_ITEMS_PATH, letters) == items
    assert load_cases(items, DEFAULT_CASES_PATH, letters, catalogue) == cases
    assert 1 <= len(items) <= 21
    assert all(i.review["decision"] == "clear" and i.review["by"] == "PO" for i in items)
    assert all(c.review["decision"] == "clear" and c.review["by"] == "PO" for c in cases)


# Fixed by the spec (Decisions -> Size, Device scope); a drop during the build changes these numbers
# in the DRAFT before approval, never after (critique finding 2).
DEFICIENT, CONTROL = 21, 5
PUMP, OTHER, OTHER_CONTROL = 13, 13, 3
MIN_OTHER_TYPES = 5


@pytest.mark.req("DATA-8")
def test_shipped_composition(shipped):
    _, items, cases, catalogue = shipped
    kinds = Counter(c.kind for c in cases)
    assert (kinds["deficient"], kinds["control"]) == (DEFICIENT, CONTROL)
    assert len(items) == DEFICIENT
    groups = Counter(c.device_group for c in cases)
    assert (groups["infusion_pump"], groups["other"]) == (PUMP, OTHER)
    assert sum(c.device_group == "other" and c.kind == "control" for c in cases) == OTHER_CONTROL
    other = [c for c in cases if c.device_group == "other"]
    assert len({c.device_type for c in other}) >= MIN_OTHER_TYPES
    assert not any(catalogue.gaps[g.code].device_knowledge for c in other for g in c.expected_gaps)
    deficient = [c for c in cases if c.kind == "deficient"]
    sources = [c.source_item for c in deficient]
    assert sorted(sources) == sorted(i.item_id for i in items)
    for c in deficient:
        assert 1 <= len(c.expected_gaps) <= 6
        high = c.capa_file.risk_class.value == "high"
        for g in c.expected_gaps:
            gap = catalogue.gaps[g.code]
            rubric = "critical" if high and gap.critical_if_high else gap.default_severity
            assert (g.severity == rubric) is (not g.severity_override), (c.case_id, g.code)
            assert g.location.split("/")[0] == gap.scope
    assert all(c.expected_gaps == () and c.source_item is None for c in cases if c.kind == "control")
    assert all(c.capa_file.json()["company"].endswith(" (fictitious)") for c in cases)


ROOT = Path(__file__).resolve().parents[2]
SOURCES = ROOT / "specs" / "review-agent-dataset"


@pytest.mark.req("DATA-4", "DATA-8")
def test_shipped_copies_equal_their_reviewed_sources():
    pairs = [(DEFAULT_ITEMS_PATH, SOURCES / "dataset" / "items-v1.jsonl"),
             (DEFAULT_CASES_PATH, SOURCES / "dataset" / "cases-v1.jsonl"),
             (GAP_CATALOGUE_PATH, SOURCES / "review_gaps_v1.toml")]
    for copy, source in pairs:
        assert copy.read_bytes() == source.read_bytes(), copy.name


@pytest.mark.req("DATA-6")
def test_shipped_agent_views_hold_no_firm_trace(shipped):
    letters, items, cases, _ = shipped
    needles = {FIRM_PLACEHOLDER.casefold(), "fda.gov", "marcs-cms", URL_PREFIX.casefold()}
    for entry in letters.entries:
        needles |= {entry.slug, entry.cms, entry.firm_name.casefold(), *(a.casefold() for a in entry.firm_aliases)}
    needles |= {i.item_id.casefold() for i in items}
    for c in cases:
        view = agent_view(c).casefold()
        for needle in needles:
            assert needle not in view, (c.case_id, needle)
