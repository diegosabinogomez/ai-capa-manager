"""Key test: check_event_details against an oracle written from the spec alone (event-details spec, step 1).

The oracle `oracle_check_event_details` was written by a read-only Codex run given only *Change* step 1
of specs/2026-12-03-event-details.md (logs/critique/event-details/oracle-from-codex.md, prompt
oracle-prompt.md); it is copied here without changing its logic (only this module's imports around it).
"""

from __future__ import annotations

import datetime
import json
import re

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
import pytest

from capa.event_details import EventDetailsError, check_event_details


# ---- oracle (Codex, verbatim logic) ---------------------------------------------------------------

def oracle_check_event_details(
    value: object, today: datetime.date
) -> tuple[str, str]:
    event_sources = (
        "complaint",
        "ncr",
        "audit_finding",
        "maude_report",
        "trend_signal",
    )
    event_details_keys = frozenset(
        {"schema_version", "source", "received_on", "product", "lot", "description"}
    )

    def is_text_field(item: object, maximum: int) -> bool:
        if type(item) is not str or not item.strip() or len(item) > maximum:
            return False
        try:
            item.encode("utf-8", "strict")
        except UnicodeEncodeError:
            return False
        return True

    if type(value) is not dict or set(value) != event_details_keys:
        return ("error", "bad_shape")

    if type(value["schema_version"]) is not str or value["schema_version"] != "1":
        return ("error", "bad_version")

    if type(value["source"]) is not str or value["source"] not in event_sources:
        return ("error", "bad_source")

    received_on = value["received_on"]
    if type(received_on) is not str or re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}", received_on
    ) is None:
        return ("error", "bad_date")

    try:
        received_date = datetime.date.fromisoformat(received_on)
    except ValueError:
        return ("error", "bad_date")

    if received_date > today:
        return ("error", "future_date")

    if not is_text_field(value["product"], 200):
        return ("error", "bad_product")

    if value["lot"] is not None and not is_text_field(value["lot"], 100):
        return ("error", "bad_lot")

    if not is_text_field(value["description"], 4000):
        return ("error", "bad_description")

    return (
        "ok",
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False),
    )


# ---- generator: valid values, every limit and a near miss of each -------------------------------

class SubStr(str):
    pass


KEYS = ("schema_version", "source", "received_on", "product", "lot", "description")
TODAYS = (datetime.date(2026, 12, 3), datetime.date(2026, 12, 31), datetime.date(2000, 2, 29))


def texts(maximum):
    return st.one_of(
        st.sampled_from(["x" * maximum, "x" * (maximum + 1), "x" * (maximum - 1), "é" * maximum, "é" * (maximum + 1),
                         "", " ", "\n\t", " ", "a\ud800b", " padded ", "Seal ü leak", '{"source": "ncr"}']),
        st.text(min_size=0, max_size=12),
        st.builds(SubStr, st.sampled_from(["pump", "x" * maximum])),
        st.sampled_from([None, 0, 1.5, True, ["t"], {"t": 1}, b"bytes"]),
    )


def dates(today):
    near = [today - datetime.timedelta(days=1), today, today + datetime.timedelta(days=1)]
    return st.one_of(
        st.sampled_from([d.isoformat() for d in near]),
        st.sampled_from(["2026-02-30", "2026-13-01", "2026-1-01", "0000-01-01", "0001-01-01", "2026-12-03T00:00",
                         " 2026-12-03", "2026-12-03\n", "２０２６-12-03", "", "20261203", "1900-02-29", "2000-02-29"]),
        st.dates(min_value=datetime.date(1, 1, 1), max_value=datetime.date(9999, 12, 31)).map(lambda d: d.isoformat()),
        st.builds(SubStr, st.sampled_from([today.isoformat()])),
        st.sampled_from([None, 20261203, today]),
    )


SOURCES = st.one_of(
    st.sampled_from(["complaint", "ncr", "audit_finding", "maude_report", "trend_signal"]),
    st.sampled_from(["Complaint", "audit", "trend", "", "ncr "]),
    st.builds(SubStr, st.sampled_from(["complaint", "ncr"])),
    st.sampled_from([None, 1, ["ncr"]]),
)
VERSIONS = st.one_of(st.just("1"), st.sampled_from(["2", "1 ", "01", ""]), st.builds(SubStr, st.just("1")), st.sampled_from([1, 1.0, None]))


@st.composite
def cases(draw):
    today = draw(st.sampled_from(TODAYS))
    value = {
        "schema_version": draw(st.one_of(st.just("1"), VERSIONS)),
        "source": draw(st.one_of(st.just("complaint"), SOURCES)),
        "received_on": draw(st.one_of(st.just((today - datetime.timedelta(days=3)).isoformat()), dates(today))),
        "product": draw(st.one_of(st.just("Infusion pump X200"), texts(200))),
        "lot": draw(st.one_of(st.just("L-4471"), st.none(), texts(100))),
        "description": draw(st.one_of(st.just("Alarm did not sound."), texts(4000))),
    }
    shape = draw(st.sampled_from(["keep"] * 8 + ["drop", "extra", "list", "none", "subclass"]))
    if shape == "drop":
        del value[draw(st.sampled_from(KEYS))]
    elif shape == "extra":
        value[draw(st.sampled_from(["company", "Source", ""]))] = "x"
    elif shape == "list":
        value = list(value.items())
    elif shape == "none":
        value = None
    elif shape == "subclass":
        value = type("SubDict", (dict,), {})(value)
    return value, today


def real(value, today):
    try:
        return ("ok", check_event_details(value, today))
    except EventDetailsError as error:
        return ("error", error.code)


@pytest.mark.req("FDA-820.35")
@settings(max_examples=3000, derandomize=True, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(cases())
def test_check_event_details_matches_the_oracle(case):
    value, today = case
    assert real(value, today) == oracle_check_event_details(value, today)


@pytest.mark.req("FDA-820.35")
def test_the_generator_reaches_every_result():
    # Every code and success are reached by the generator above (same settings, fixed seed).
    seen = set()

    @settings(max_examples=3000, derandomize=True, deadline=None, suppress_health_check=[HealthCheck.too_slow])
    @given(cases())
    def collect(case):
        seen.add(real(*case)[1] if real(*case)[0] == "error" else "ok")

    collect()
    assert seen == {"ok", "bad_shape", "bad_version", "bad_source", "bad_date", "future_date", "bad_product", "bad_lot", "bad_description"}
