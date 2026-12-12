"""Executor check for replay of a triage signed before SOP rev 0.14."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from capa.model import RiskClass
from ui.workflow import fire_signed, load, receive


@pytest.mark.req("RISK-2", "ISO-4.2.5")
def test_an_old_form_triage_replays_from_a_store_written_before_the_cut(tmp_path):
    db = tmp_path / "old.sqlite3"

    def before_cut():
        return datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)

    details = {
        "schema_version": "1", "source": "complaint", "received_on": "2026-12-01",
        "product": "Infusion pump X200", "lot": "L-4471", "description": "The occlusion alarm did not sound.",
    }
    event = receive(db, before_cut, "U01", details)
    fire_signed(db, before_cut, event.id, "triage_open_capa", "U01", ["U01"], {
        "risk_class": RiskClass.HIGH, "rationale": "Signed under the previous rules.", "owner_id": "U02",
    })
    replayed = load(db, lambda: datetime(2027, 1, 1, tzinfo=timezone.utc))
    scores = replayed.triage_scores[event.id]
    assert scores.rules == "0.13"
    assert (scores.potential_severity, scores.exposure, scores.counted_severity, scores.occurrence,
            scores.direct_process, scores.repeat_finding) == (None, None, None, None, None, None)
