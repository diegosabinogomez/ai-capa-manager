"""Key test (spec 2026-11-24-review-agent-dataset): the review gap catalogue is fixed and tied to SOP clauses.

Written by Claude; the executor copies it byte for byte and never edits it.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

import pytest

from capa.review_gaps import (
    GAP_CATALOGUE_PATH,
    GAP_CATALOGUE_VERSION,
    GAP_SCOPES,
    SEVERITIES,
    GapCatalogueError,
    load_gap_catalogue,
)

pytestmark = pytest.mark.req("DATA-8")

SOP = Path(__file__).resolve().parents[2] / "sop" / "SOP-CAPA-001.md"
# Pinned at step B6 with the spec's approval (critique finding 10): a changed catalogue is a new version.
SHIPPED_SHA256 = "3036da0c8ff3c9a77ecece60c77b18bbbdba03acac636f77e9cd4126989015d1"
SECTIONS = ("problem_risk", "containment", "investigation", "action_plan", "implementation", "effectiveness")

GOOD = '''version = "1"

[[gap]]
code = "PR-1"
scope = "problem_risk"
sop = "7.3.1"
default_severity = "major"
critical_if_high = true
device_knowledge = true
title = "Problem statement incomplete"

[[gap]]
code = "FL-2"
scope = "file"
sop = "9"
default_severity = "minor"
critical_if_high = false
device_knowledge = false
title = "Step overdue"
'''


def write(tmp_path, text):
    path = tmp_path / "gaps.toml"
    path.write_text(text, encoding="utf-8")
    return path


def test_constants():
    assert GAP_CATALOGUE_VERSION == "1"
    assert tuple(SEVERITIES) == ("critical", "major", "minor")
    assert set(GAP_SCOPES) == set(SECTIONS) | {"file"}
    assert len(tuple(GAP_SCOPES)) == 7


def test_small_catalogue_loads_in_order(tmp_path):
    path = write(tmp_path, GOOD)
    cat = load_gap_catalogue(path)
    assert cat.version == "1"
    assert cat.sha256 == hashlib.sha256(GOOD.encode("utf-8")).hexdigest()
    assert list(cat.gaps) == ["PR-1", "FL-2"]
    gap = cat.gaps["FL-2"]
    assert (gap.code, gap.scope, gap.sop, gap.default_severity, gap.critical_if_high, gap.device_knowledge,
            gap.title) == ("FL-2", "file", "9", "minor", False, False, "Step overdue")
    assert cat.gaps["PR-1"].critical_if_high is True and cat.gaps["PR-1"].device_knowledge is True
    with pytest.raises(TypeError):
        cat.gaps["XX-1"] = gap


def test_shipped_catalogue_loads_and_cites_real_sop_clauses():
    cat = load_gap_catalogue()
    assert GAP_CATALOGUE_PATH.name == "review_gaps_v1.toml"
    assert cat.version == "1"
    assert cat.sha256 == hashlib.sha256(GAP_CATALOGUE_PATH.read_bytes()).hexdigest() == SHIPPED_SHA256
    sop_lines = SOP.read_text(encoding="utf-8").splitlines()
    for code, gap in cat.gaps.items():
        assert code == gap.code and re.fullmatch(r"[A-Z]{2}-[0-9]{1,2}", code)
        assert gap.scope in GAP_SCOPES and gap.default_severity in SEVERITIES
        assert isinstance(gap.critical_if_high, bool) and isinstance(gap.device_knowledge, bool)
        assert gap.title.strip() and "\n" not in gap.title
        clause = re.escape(gap.sop)
        assert any(re.match(rf"({clause} |## {clause}\. )", line) for line in sop_lines), (code, gap.sop)
    # The device-knowledge codes of the spec (Decisions -> Device scope).
    assert {c for c, g in cat.gaps.items() if g.device_knowledge} == {"CT-2", "IN-2", "IN-3", "IN-5", "AP-4", "FL-1"}
    for scope in SECTIONS + ("file",):
        assert any(g.scope == scope for g in cat.gaps.values()), scope


ANNEX_HEADING = "## Annex A. Review gap codes"
ANNEX_HEADER = "| Code | Clause | Default severity | Critical on high risk | Gap |"
# SOP Annex A, A.1-A.3 (purpose, severity rule, one defect one code): pinned with the spec (critique pass 4).
ANNEX_RULES_SHA256 = "b820cc9951b5761c4b2a96dfbb1862930362d6ac9a9967a166c4cd88000418ae"
ANNEX_ROW = re.compile(r"\| ([A-Z]{2}-[0-9]{1,2}) \| ([0-9]+(?:\.[0-9]+)*) \| (critical|major|minor) \| (yes|no) \| (\S(?:.*\S)?) \|")


def annex_rows(sop_text):
    assert sop_text.count(ANNEX_HEADING + "\n") == 1
    annex = sop_text.split(ANNEX_HEADING + "\n", 1)[1].split("\n## ", 1)[0]
    lines = annex.splitlines()
    assert lines.count(ANNEX_HEADER) == 1
    rows = []
    for line in lines[lines.index(ANNEX_HEADER) + 2:]:
        if not line.startswith("|"):
            break
        match = ANNEX_ROW.fullmatch(line)
        assert match, line
        rows.append(match.groups())
    return rows


def test_sop_annex_a_equals_the_shipped_catalogue():
    # SOP Annex A is what people and the review agent read; the TOML is its machine copy (PO, 2026-11-27).
    rows = annex_rows(SOP.read_text(encoding="utf-8"))
    cat = load_gap_catalogue()
    assert [row[0] for row in rows] == list(cat.gaps)
    for code, clause, severity, high, title in rows:
        gap = cat.gaps[code]
        assert (gap.sop, gap.default_severity, gap.critical_if_high, gap.title) == (clause, severity, high == "yes", title), code


def test_sop_annex_a_rules_are_the_approved_ones():
    annex = SOP.read_text(encoding="utf-8").split(ANNEX_HEADING + "\n", 1)[1]
    assert annex.count("\nA.4 Codes:") == 1
    rules = annex.split("\nA.4 Codes:", 1)[0]
    assert hashlib.sha256(rules.encode("utf-8")).hexdigest() == ANNEX_RULES_SHA256


BAD = [
    ("version", GOOD.replace('version = "1"', 'version = "2"')),
    ("no version", GOOD.replace('version = "1"\n', "")),
    ("extra top key", GOOD.replace('version = "1"', 'version = "1"\nowner = "PO"')),
    ("code pattern", GOOD.replace('code = "PR-1"', 'code = "PR1"')),
    ("lowercase code", GOOD.replace('code = "PR-1"', 'code = "pr-1"')),
    ("duplicate code", GOOD.replace('code = "FL-2"', 'code = "PR-1"')),
    ("unknown scope", GOOD.replace('scope = "file"', 'scope = "closure"')),
    ("unknown severity", GOOD.replace('default_severity = "minor"', 'default_severity = "low"')),
    ("empty title", GOOD.replace('title = "Step overdue"', 'title = "  "')),
    ("missing key", GOOD.replace('sop = "9"\n', "")),
    ("extra key", GOOD.replace('title = "Step overdue"', 'title = "Step overdue"\nnote = "x"')),
    ("sop not text", GOOD.replace('sop = "9"', "sop = 9")),
    ("sop not a clause number", GOOD.replace('sop = "9"', 'sop = "§9"')),
    ("critical_if_high not bool", GOOD.replace("critical_if_high = false", 'critical_if_high = "no"')),
    ("ISO in title", GOOD.replace('title = "Step overdue"', 'title = "Step overdue per iso clause"')),
    ("13485 in title", GOOD.replace('title = "Step overdue"', 'title = "Step overdue (13485)"')),
    ("device_knowledge not bool", GOOD.replace("device_knowledge = false", "device_knowledge = 0")),
    ("device_knowledge missing", GOOD.replace("device_knowledge = false\n", "")),
    ("critical_if_high missing", GOOD.replace("critical_if_high = false\n", "")),
    ("no gaps", 'version = "1"\n'),
    ("not toml", "version = \n"),
    # Amendment #4 (2026-11-28, mutation sweep of the fourth /review): an empty gap list, a title on
    # two lines, and wrong value types are refused as bad_catalogue (never another error).
    ("gap an empty list", 'version = "1"\ngap = []\n'),
    ("gap a string", 'version = "1"\ngap = "PR-1"\n'),
    ("gap a list of numbers", 'version = "1"\ngap = [1]\n'),
    ("version a number", GOOD.replace('version = "1"', "version = 1")),
    ("title on two lines", GOOD.replace('title = "Step overdue"', 'title = "Step\\noverdue"')),
    ("title not text", GOOD.replace('title = "Step overdue"', "title = 7")),
    ("title a list", GOOD.replace('title = "Step overdue"', 'title = ["Step overdue"]')),
    ("code not text", GOOD.replace('code = "FL-2"', "code = 2")),
    ("scope not text", GOOD.replace('scope = "file"', "scope = 7")),
    ("default severity not text", GOOD.replace('default_severity = "minor"', "default_severity = 1")),
    # Amendment #5 (fifth /review): a sop clause number is digits separated by single dots, nothing after.
    ("sop with a trailing dot", GOOD.replace('sop = "7.3.1"', 'sop = "7.3.1."')),
    ("sop with an empty level", GOOD.replace('sop = "7.3.1"', 'sop = "7..3"')),
    ("sop starting with a dot", GOOD.replace('sop = "9"', 'sop = ".9"')),
    ("code without a number", GOOD.replace('code = "PR-1"', 'code = "PR-"')),
    # Amendment #7 (pre-review sweep of a4349af): a version that sorts below "1", and a code with one
    # letter fewer or one more than the two the pattern fixes.
    ("version below", GOOD.replace('version = "1"', 'version = "0"')),
    ("code with one letter", GOOD.replace('code = "PR-1"', 'code = "P-1"')),
    ("code with three letters", GOOD.replace('code = "PR-1"', 'code = "PRR-1"')),
]


@pytest.mark.parametrize("name, text", BAD, ids=[b[0] for b in BAD])
def test_bad_catalogue_refused(tmp_path, name, text):
    with pytest.raises(GapCatalogueError) as err:
        load_gap_catalogue(write(tmp_path, text))
    assert err.value.code == "bad_catalogue"



def test_catalogue_not_utf8_refused(tmp_path):
    # Amendment #4: a file that is not UTF-8 is bad_catalogue (never a decoding error).
    path = tmp_path / "gaps.toml"
    path.write_bytes(GOOD.encode("utf-8").replace(b"Step overdue", b"Step \xff overdue"))
    with pytest.raises(GapCatalogueError) as err:
        load_gap_catalogue(path)
    assert err.value.code == "bad_catalogue"


def test_catalogue_edges(tmp_path):
    # One gap is a valid catalogue; a two-digit code number is valid, three digits are refused.
    head, first = GOOD.split("[[gap]]")[:2]
    one = head + "[[gap]]" + first.rstrip("\n") + "\n"
    assert list(load_gap_catalogue(write(tmp_path, one)).gaps) == ["PR-1"]
    assert "PR-99" in load_gap_catalogue(write(tmp_path, GOOD.replace('code = "PR-1"', 'code = "PR-99"'))).gaps
    with pytest.raises(GapCatalogueError) as err:
        load_gap_catalogue(write(tmp_path, GOOD.replace('code = "PR-1"', 'code = "PR-100"')))
    assert err.value.code == "bad_catalogue"


def test_catalogue_accepts_long_clause_levels_and_iso_inside_a_word(tmp_path):
    # Amendment #5 (fifth /review, pattern sweep): a clause level may have two or more digits, and
    # only the word "ISO" is refused in a title, not the letters inside another word.
    cat = load_gap_catalogue(write(tmp_path, GOOD.replace('sop = "7.3.1"', 'sop = "7.10.12"')))
    assert cat.gaps["PR-1"].sop == "7.10.12"
    for title in ("Proviso not checked", "Isolation not checked"):
        cat = load_gap_catalogue(write(tmp_path, GOOD.replace('title = "Step overdue"', f'title = "{title}"')))
        assert cat.gaps["FL-2"].title == title


# Amendment #6, critique pass 2 and the prefix sweep: the catalogue is checked to its third gap and
# its last top-level key.
THIRD = '''
[[gap]]
code = "IN-3"
scope = "investigation"
sop = "7.5.3"
default_severity = "major"
critical_if_high = true
device_knowledge = false
title = "Cause not verified"
'''


def test_a_third_gap_is_checked(tmp_path):
    assert list(load_gap_catalogue(write(tmp_path, GOOD + THIRD)).gaps) == ["PR-1", "FL-2", "IN-3"]
    # The third gap wrong in its last field only, or repeating the first gap's code.
    for wrong in (THIRD.replace('"Cause not verified"', '"ISO cause not verified"'),
                  THIRD.replace('"Cause not verified"', '"  "'),
                  THIRD.replace('"IN-3"', '"PR-1"')):
        with pytest.raises(GapCatalogueError) as err:
            load_gap_catalogue(write(tmp_path, GOOD + wrong))
        assert err.value.code == "bad_catalogue", wrong


def test_a_top_level_key_after_the_gaps_is_refused(tmp_path):
    # With an inline array, a key after the gaps is a third top-level key (after [[gap]] tables it
    # would belong to the last gap).
    inline = ('version = "1"\ngap = [\n  {code = "PR-1", scope = "problem_risk", sop = "7.3.1", default_severity = "major", '
              'critical_if_high = true, device_knowledge = true, title = "Problem statement incomplete"},\n]\n')
    assert list(load_gap_catalogue(write(tmp_path, inline)).gaps) == ["PR-1"]
    with pytest.raises(GapCatalogueError) as err:
        load_gap_catalogue(write(tmp_path, inline + 'note = "x"\n'))
    assert err.value.code == "bad_catalogue"
