"""Key tests: the export page names each trail parameter (streamlit-ui spec, Change step 7; PO, 2026-12-04).

Each parameter row is <tr><th class="param-name">{key}</th><td><pre class="param" data-key="{key}">{value}</pre></td></tr>,
both escaped; nothing else on the page changes.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from capa.export import export_capa
from capa.model import RiskClass
from tests.product.test_capa_export_html import parse, shown
from ui.workflow import fire_signed, load, receive, save_draft

HOSTILE_RATIONALE = "Risk <b>high</b> & \"quoted\" </pre></td></tr><tr><th class=\"param-name\">owner_id</th>"


class Counter:
    def __init__(self) -> None:
        self.now = datetime(2026, 12, 5, 9, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        self.now += timedelta(minutes=1)
        return self.now


@pytest.fixture
def exported(tmp_path):
    clock = Counter()
    db = tmp_path / "ui.sqlite3"
    details = {"schema_version": "1", "source": "complaint", "received_on": "2026-11-30", "product": "Pump",
               "lot": None, "description": "Alarm silent."}
    event = receive(db, clock, "U01", details)
    opened = fire_signed(db, clock, event.id, "triage_open_capa", "U01", ["U01"],
                         {"risk_class": RiskClass.MEDIUM, "rationale": HOSTILE_RATIONALE, "owner_id": "U02"})
    save_draft(db, clock, opened.capa_id, "U02", {"statement": "first", "severity": 3, "occurrence": 2,
                                                 "risk_change_reason": None}, "draft")
    comment = "Name the lot."
    fire_signed(db, clock, opened.capa_id, "return_section", "U01", ["U01"], {"comment": comment}, comment)
    machine = load(db, clock)
    result = export_capa(machine, opened.capa_id)
    return result, json.loads(result.json_text)


def param_rows(page):
    tree = parse(page)
    entries = tree.root.all("section", **{"class": "trail-entry"})
    out = {}
    for entry in entries:
        rows = []
        for tr in entry.all("tr"):
            names = tr.direct("th", **{"class": "param-name"})
            if not names:
                continue
            cells = [c for c in tr.children if not isinstance(c, str) or c.strip()]
            assert [c.tag for c in cells] == ["th", "td"], [c.tag for c in cells]
            pre = cells[1].one("pre", **{"class": "param"})
            rows.append((names[0].text(), pre.attrs["data-key"], pre.text()))
        out[entry.attrs["data-seq"]] = rows
    return out


@pytest.mark.req("ISO-4.2.5", "DATA-13")
def test_each_param_row_names_its_key_before_its_value(exported):
    result, package = exported
    rows = param_rows(result.html)
    assert {"event_received", "triage_open_capa", "section_content_saved", "return_section"} <= {e["action"] for e in package["trail"]}
    for entry in package["trail"]:
        expected = [(key, key, shown(value)) for key, value in entry["params"]]
        assert rows[str(entry["seq"])] == expected, entry["action"]
    triage = next(e for e in package["trail"] if e["action"] == "triage_open_capa")
    assert [name for name, _, _ in rows[str(triage["seq"])]] == ["owner_id", "rationale", "risk_class"]
    assert ("rationale", "rationale", HOSTILE_RATIONALE) in rows[str(triage["seq"])]


@pytest.mark.req("DATA-13")
def test_param_names_are_escaped_and_the_hostile_value_adds_no_row(exported):
    result, package = exported
    assert HOSTILE_RATIONALE not in result.html
    assert result.html.count('<th class="param-name">') == sum(len(e["params"]) for e in package["trail"])
    assert result.html.count('<pre class="param"') == sum(len(e["params"]) for e in package["trail"])
