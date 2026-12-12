"""Validation and canonical serialization of quality-event details."""

from __future__ import annotations

import datetime
import json
import re

from capa.rca import EVENT_SOURCES


EVENT_DETAILS_VERSION = "1"
EVENT_DETAILS_KEYS = frozenset({"schema_version", "source", "received_on", "product", "lot", "description"})
PRODUCT_MAX_CHARS = 200
LOT_MAX_CHARS = 100
DESCRIPTION_MAX_CHARS = 4000


class EventDetailsError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _is_text_field(value: object, maximum: int) -> bool:
    if type(value) is not str or not value.strip() or len(value) > maximum:
        return False
    try:
        value.encode("utf-8", "strict")
    except UnicodeEncodeError:
        return False
    return True


def check_event_details(value: object, today: datetime.date) -> str:
    """Validate an event-details block and return its canonical JSON text."""
    if type(value) is not dict or set(value) != EVENT_DETAILS_KEYS:
        raise EventDetailsError("bad_shape")
    if type(value["schema_version"]) is not str or value["schema_version"] != EVENT_DETAILS_VERSION:
        raise EventDetailsError("bad_version")
    if type(value["source"]) is not str or value["source"] not in EVENT_SOURCES:
        raise EventDetailsError("bad_source")
    received_on = value["received_on"]
    if type(received_on) is not str or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", received_on) is None:
        raise EventDetailsError("bad_date")
    try:
        received_date = datetime.date.fromisoformat(received_on)
    except ValueError:
        raise EventDetailsError("bad_date") from None
    if received_date > today:
        raise EventDetailsError("future_date")
    if not _is_text_field(value["product"], PRODUCT_MAX_CHARS):
        raise EventDetailsError("bad_product")
    if value["lot"] is not None and not _is_text_field(value["lot"], LOT_MAX_CHARS):
        raise EventDetailsError("bad_lot")
    if not _is_text_field(value["description"], DESCRIPTION_MAX_CHARS):
        raise EventDetailsError("bad_description")
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
