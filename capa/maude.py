"""MAUDE report mapping and offline snapshot validation."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, fields
from datetime import date, datetime
import hashlib
import json
from pathlib import Path
import re
from types import MappingProxyType


MAPPING_VERSION = "1"
SOURCE = "maude_report"
CREDIT_LINE = "Data provided by the U.S. Food and Drug Administration."
API_URL = "https://api.fda.gov/device/event.json"
DOWNLOADER_VERSION = "1"


class MaudeMappingError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class SnapshotError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class MaudeDevice:
    brand_name: str | None
    generic_name: str | None
    product_code: str | None
    model_number: str | None
    catalog_number: str | None
    lot_number: str | None
    udi_di: str | None
    manufacturer_name: str | None
    device_operator: str | None
    device_class: str | None
    device_name: str | None


@dataclass(frozen=True)
class MaudeNarrative:
    text_type: str
    text: str


@dataclass(frozen=True)
class MaudeEvent:
    event_id: str
    source: str
    mapping_version: str
    mdr_report_key: str
    report_number: str | None
    received_at: date
    date_of_event: date | None
    event_type: str
    report_source: str | None
    adverse_event_flag: bool | None
    product_problem_flag: bool | None
    product_problems: tuple[str, ...]
    patient_problems: tuple[str, ...]
    patient_outcomes: tuple[str, ...]
    remedial_actions: tuple[str, ...]
    devices: tuple[MaudeDevice, ...]
    narratives: tuple[MaudeNarrative, ...]
    redaction_markers: tuple[str, ...]


def _empty(value: object) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _optional_text(record: dict, name: str) -> str | None:
    value = record.get(name)
    if _empty(value):
        return None
    if not isinstance(value, str):
        raise MaudeMappingError("bad_type")
    return value


def _text_list(record: dict, name: str) -> tuple[str, ...]:
    value = record.get(name)
    if _empty(value):
        return ()
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise MaudeMappingError("bad_type")
    kept: list[str] = []
    for item in value:
        if item.strip() and item not in kept:
            kept.append(item)
    return tuple(kept)


def _date(value: str) -> date:
    if not re.fullmatch(r"[0-9]{8}", value):
        raise MaudeMappingError("bad_date")
    try:
        return datetime.strptime(value, "%Y%m%d").date()
    except ValueError:
        raise MaudeMappingError("bad_date") from None


def _flag(record: dict, name: str) -> bool | None:
    value = _optional_text(record, name)
    if value is None:
        return None
    if value == "Y":
        return True
    if value == "N":
        return False
    raise MaudeMappingError("bad_flag")


def map_report(raw: object) -> MaudeEvent:
    if not isinstance(raw, dict):
        raise MaudeMappingError("bad_type")

    report_key = _optional_text(raw, "mdr_report_key")
    if report_key is None:
        raise MaudeMappingError("missing_report_key")
    if not re.fullmatch(r"[0-9]{1,20}", report_key):
        raise MaudeMappingError("bad_report_key")

    received = _optional_text(raw, "date_received")
    if received is None:
        raise MaudeMappingError("missing_date_received")
    received_at = _date(received)
    event_date_text = _optional_text(raw, "date_of_event")
    event_date = _date(event_date_text) if event_date_text is not None else None

    raw_event_type = _optional_text(raw, "event_type")
    if raw_event_type is None:
        raise MaudeMappingError("missing_event_type")
    event_types = {
        "Death": "death", "Injury": "injury", "Malfunction": "malfunction",
        "Other": "other", "No answer provided": "no_answer",
    }
    if raw_event_type not in event_types:
        raise MaudeMappingError("unknown_event_type")

    source_value = _optional_text(raw, "report_source_code")
    sources = {
        "Manufacturer report": "manufacturer", "Voluntary report": "voluntary",
        "User facility report": "user_facility", "User Facility report": "user_facility",
        "Distributor report": "distributor",
    }
    if source_value is not None and source_value not in sources:
        raise MaudeMappingError("unknown_report_source")

    product_problems = _text_list(raw, "product_problems")
    remedial_actions = _text_list(raw, "remedial_action")

    devices_value = raw.get("device")
    if _empty(devices_value):
        devices_value = []
    if not isinstance(devices_value, list) or any(not isinstance(item, dict) for item in devices_value):
        raise MaudeMappingError("bad_type")
    devices: list[MaudeDevice] = []
    device_strings: list[str] = []
    for device in devices_value:
        openfda = device.get("openfda", {})
        if not isinstance(openfda, dict):
            raise MaudeMappingError("bad_type")
        values = (
            _optional_text(device, "brand_name"),
            _optional_text(device, "generic_name"),
            _optional_text(device, "device_report_product_code"),
            _optional_text(device, "model_number"),
            _optional_text(device, "catalog_number"),
            _optional_text(device, "lot_number"),
            _optional_text(device, "udi_di"),
            _optional_text(device, "manufacturer_d_name"),
            _optional_text(device, "device_operator"),
            _optional_text(openfda, "device_class"),
            _optional_text(openfda, "device_name"),
        )
        devices.append(MaudeDevice(*values))
        device_strings.extend(value for value in values if value is not None)

    patients_value = raw.get("patient")
    if _empty(patients_value):
        patients_value = []
    if not isinstance(patients_value, list) or any(not isinstance(item, dict) for item in patients_value):
        raise MaudeMappingError("bad_type")
    patient_problems: list[str] = []
    patient_outcomes: list[str] = []
    for patient in patients_value:
        for item in _text_list(patient, "patient_problems"):
            if item not in patient_problems:
                patient_problems.append(item)
        for item in _text_list(patient, "sequence_number_outcome"):
            if item not in patient_outcomes:
                patient_outcomes.append(item)

    text_value = raw.get("mdr_text")
    if _empty(text_value):
        text_value = []
    if not isinstance(text_value, list) or any(not isinstance(item, dict) for item in text_value):
        raise MaudeMappingError("bad_type")
    text_types = {
        "Description of Event or Problem": "event_description",
        "Manufacturer Evaluation Summary": "manufacturer_evaluation",
        "Additional Manufacturer Narrative": "additional_manufacturer_narrative",
    }
    narratives: list[MaudeNarrative] = []
    for item in text_value:
        text_type = item.get("text_type_code")
        if not isinstance(text_type, str) or text_type not in text_types:
            raise MaudeMappingError("unknown_text_type")
        text = item.get("text")
        if text is not None and not isinstance(text, str):
            raise MaudeMappingError("bad_type")
        if isinstance(text, str) and text.strip():
            narratives.append(MaudeNarrative(text_types[text_type], text))
    if not any(item.text_type == "event_description" for item in narratives):
        raise MaudeMappingError("no_event_description")

    report_number = _optional_text(raw, "report_number")
    kept_strings = [value for value in (report_number, *product_problems, *patient_problems,
                                         *patient_outcomes, *remedial_actions, *device_strings)
                    if value is not None]
    kept_strings.extend(item.text for item in narratives)
    markers = tuple(marker for marker in ("(b)(4)", "(b)(6)")
                    if any(marker in value.lower() for value in kept_strings))

    return MaudeEvent(
        f"MAUDE-{report_key}", SOURCE, MAPPING_VERSION, report_key, report_number, received_at,
        event_date, event_types[raw_event_type], sources.get(source_value),
        _flag(raw, "adverse_event_flag"), _flag(raw, "product_problem_flag"), product_problems,
        tuple(patient_problems), tuple(patient_outcomes), remedial_actions, tuple(devices),
        tuple(narratives), markers,
    )


def event_to_dict(event: MaudeEvent) -> dict[str, object]:
    result: dict[str, object] = {}
    for field in fields(MaudeEvent):
        value = getattr(event, field.name)
        if isinstance(value, date):
            result[field.name] = value.isoformat()
        elif field.name == "devices":
            result[field.name] = [
                {device_field.name: getattr(device, device_field.name) for device_field in fields(MaudeDevice)}
                for device in value
            ]
        elif field.name == "narratives":
            result[field.name] = [
                {narrative_field.name: getattr(narrative, narrative_field.name)
                 for narrative_field in fields(MaudeNarrative)}
                for narrative in value
            ]
        elif isinstance(value, tuple):
            result[field.name] = list(value)
        else:
            result[field.name] = value
    return result


@dataclass(frozen=True)
class MaudeQuery:
    product_code: str
    received_from: date
    received_to: date
    limit: int


def build_url(query: MaudeQuery) -> str:
    if (not isinstance(query.product_code, str) or not re.fullmatch(r"[A-Z]{3}", query.product_code)
            or not isinstance(query.received_from, date) or isinstance(query.received_from, datetime)
            or not isinstance(query.received_to, date) or isinstance(query.received_to, datetime)
            or query.received_from > query.received_to or not isinstance(query.limit, int)
            or isinstance(query.limit, bool) or not 1 <= query.limit <= 1000):
        raise ValueError("invalid query")
    return (
        f"{API_URL}?search=device.device_report_product_code:{query.product_code}+AND+"
        f"date_received:[{query.received_from:%Y%m%d}+TO+{query.received_to:%Y%m%d}]"
        f"&sort=date_received:asc&limit={query.limit}"
    )


@dataclass(frozen=True)
class SnapshotImport:
    snapshot_id: str
    provenance: Mapping[str, object]
    events: tuple[MaudeEvent, ...]
    rejected: tuple[tuple[str, str], ...]


def _readonly(value: object) -> object:
    if isinstance(value, dict):
        return MappingProxyType({key: _readonly(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_readonly(item) for item in value)
    return value


def _load_json_bytes(path: Path, code: str) -> object:
    try:
        return json.loads(path.read_bytes().decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise SnapshotError(code) from None


def _provenance_query(value: object) -> MaudeQuery:
    if not isinstance(value, dict) or set(value) != {"product_code", "received_from", "received_to", "limit"}:
        raise SnapshotError("bad_provenance")
    code = value.get("product_code")
    start = value.get("received_from")
    end = value.get("received_to")
    limit = value.get("limit")
    if not isinstance(code, str) or not isinstance(start, str) or not isinstance(end, str):
        raise SnapshotError("bad_provenance")
    try:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", start):
            raise ValueError
        if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", end):
            raise ValueError
        return MaudeQuery(code, date.fromisoformat(start), date.fromisoformat(end), limit)
    except ValueError:
        raise SnapshotError("bad_provenance") from None


def load_snapshot(directory: Path) -> SnapshotImport:
    directory = Path(directory)
    provenance_path = directory / "provenance.json"
    response_path = directory / "response.json"
    if not provenance_path.is_file() or not response_path.is_file():
        raise SnapshotError("missing_file")
    provenance = _load_json_bytes(provenance_path, "bad_provenance")
    required_keys = {
        "snapshot_id", "source_url", "query", "downloaded_at", "response_sha256", "response_bytes",
        "openfda_last_updated", "results_total", "results_returned", "terms", "license", "credit",
        "downloader_version",
    }
    if not isinstance(provenance, dict) or set(provenance) != required_keys:
        raise SnapshotError("bad_provenance")
    query = _provenance_query(provenance["query"])
    try:
        source_url = build_url(query)
    except ValueError:
        raise SnapshotError("bad_provenance") from None
    if (provenance["source_url"] != source_url or provenance["snapshot_id"] != directory.name
            or provenance["credit"] != CREDIT_LINE or provenance["downloader_version"] != DOWNLOADER_VERSION):
        raise SnapshotError("bad_provenance")
    downloaded_at = provenance["downloaded_at"]
    response_hash = provenance["response_sha256"]
    integer_keys = ("response_bytes", "results_total", "results_returned")
    if (not isinstance(downloaded_at, str)
            or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", downloaded_at)
            or not isinstance(response_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", response_hash)
            or any(not isinstance(provenance[key], int) or isinstance(provenance[key], bool)
                   or provenance[key] < 0 for key in integer_keys)
            or any(not isinstance(provenance[key], str) for key in ("openfda_last_updated", "terms", "license"))):
        raise SnapshotError("bad_provenance")
    try:
        datetime.strptime(downloaded_at, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        raise SnapshotError("bad_provenance") from None
    try:
        body = response_path.read_bytes()
    except OSError:
        raise SnapshotError("missing_file") from None
    if len(body) != provenance["response_bytes"] or hashlib.sha256(body).hexdigest() != response_hash:
        raise SnapshotError("hash_mismatch")
    try:
        response = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise SnapshotError("bad_response") from None
    if not isinstance(response, dict) or not isinstance(response.get("results"), list):
        raise SnapshotError("bad_response")
    results = response["results"]
    meta = response.get("meta")
    if (len(results) != provenance["results_returned"] or not isinstance(meta, dict)
            or not isinstance(meta.get("last_updated"), str) or not isinstance(meta.get("results"), dict)
            or not isinstance(meta["results"].get("total"), int)
            or isinstance(meta["results"].get("total"), bool)):
        raise SnapshotError("bad_response")
    if (meta["last_updated"] != provenance["openfda_last_updated"]
            or meta["results"]["total"] != provenance["results_total"]
            or meta.get("terms", "") != provenance["terms"]
            or meta.get("license", "") != provenance["license"]):
        raise SnapshotError("meta_mismatch")
    events: list[MaudeEvent] = []
    rejected: list[tuple[str, str]] = []
    seen: set[str] = set()
    for index, result in enumerate(results):
        ref = f"#{index}"
        if isinstance(result, dict) and isinstance(result.get("mdr_report_key"), str):
            key = result["mdr_report_key"]
            if re.fullmatch(r"[0-9]{1,20}", key):
                ref = key
        try:
            event = map_report(result)
        except MaudeMappingError as error:
            rejected.append((ref, error.code))
            continue
        if event.mdr_report_key in seen:
            rejected.append((event.mdr_report_key, "duplicate_report_key"))
            continue
        seen.add(event.mdr_report_key)
        events.append(event)
    if not events:
        raise SnapshotError("no_events")
    return SnapshotImport(provenance["snapshot_id"], _readonly(provenance), tuple(events), tuple(rejected))


def snapshot_record(snapshot: SnapshotImport, event: MaudeEvent) -> dict[str, object]:
    if event not in snapshot.events:
        raise ValueError("event is not in snapshot")
    return {
        "snapshot_id": snapshot.snapshot_id,
        "source_url": snapshot.provenance["source_url"],
        "response_sha256": snapshot.provenance["response_sha256"],
        "event": event_to_dict(event),
    }
