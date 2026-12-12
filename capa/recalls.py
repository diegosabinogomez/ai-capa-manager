"""FDA device-recall mapping and offline snapshot validation."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, fields
from datetime import date, datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tomllib
from types import MappingProxyType


MAPPING_VERSION = "1"
SOURCE = "fda_device_recall"
DOWNLOADER_VERSION = "1"
CREDIT_LINE = "Data provided by the U.S. Food and Drug Administration."
API_URL = "https://api.fda.gov/device/recall.json"
ROOT_CAUSES = (
    "Component change control", "Component design/selection", "Counterfeit", "Device Design",
    "Employee error", "Environmental control", "Equipment maintenance", "Error in labeling",
    "Finished device change control", "Incorrect or no expiration date", "Labeling Change Control",
    "Labeling False and Misleading", "Labeling design", "Labeling mix-ups",
    "Manufacturing material removal", "Material/Component Contamination",
    "Mixed-up of materials/components", "No Marketing Application",
    "Nonconforming Material/Component", "Other", "PMA", "Package design/selection", "Packaging",
    "Packaging change control", "Packaging process control", "Pending", "Process change control",
    "Process control", "Process design", "Radiation Control for Health and Safety Act",
    "Release of Material/Component prior to receiving test results", "Reprocessing Controls",
    "Software Design Change", "Software Manufacturing/Software Deployment",
    "Software change control", "Software design", "Software design (manufacturing process)",
    "Software in the Use Environment", "Storage", "Under Investigation by firm",
    "Unknown/Undetermined by firm", "Use error", "Vendor change control",
)
DEVICE_CLASSES = ("1", "2", "3", "U", "N", "F")
MARKERS = ("(b)(4)", "(b)(6)")
PRODUCT_RES_PATTERN = r"Z-[0-9]{4}-[0-9]{4}"
EVENT_PATTERN = r"[0-9]{5}"
CFRES_PATTERN = r"[0-9]{1,10}"
QUERY_ID_PATTERN = r"[a-z0-9]+(?:-[a-z0-9]+)*"
QUERY_LIST_PATH = Path(__file__).resolve().parent / "recall_query_list_v1.toml"
QUERY_LIST_SHA256 = "107eeabd9f5ed658a55da774afc5ec29c98917c463521dce2606dfcdadbe7999"


class QueryListError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class RecallMappingError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class SnapshotError(ValueError):
    def __init__(self, code: str, rejected: tuple[tuple[str, str, str], ...] = ()) -> None:
        super().__init__(code)
        self.code = code
        self.rejected = tuple(tuple(item) for item in rejected)


@dataclass(frozen=True)
class RecallQuery:
    query_id: str
    root_cause: str
    posted_from: date
    posted_to: date
    limit: int


@dataclass(frozen=True)
class QueryList:
    version: str
    sha256: str
    queries: tuple[RecallQuery, ...]


@dataclass(frozen=True)
class RecallRecord:
    record_id: str
    source: str
    mapping_version: str
    product_res_number: str
    res_event_number: str
    cfres_id: str | None
    recall_status: str | None
    initiated_on: date | None
    posted_on: date
    terminated_on: date | None
    product_code: str
    device_class: str | None
    root_cause: str
    reason_for_recall: str
    product_description: str | None
    action: str | None
    product_quantity: str | None
    redaction_markers: tuple[str, ...]


@dataclass(frozen=True)
class SnapshotImport:
    snapshot_id: str
    provenance: Mapping[str, object]
    records: tuple[RecallRecord, ...]
    record_queries: tuple[str, ...]
    rejected: tuple[tuple[str, str, str], ...]


def _empty(value: object) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _optional(value: str | None) -> str | None:
    return None if _empty(value) else value


def _date(value: str) -> date:
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) is None:
        raise RecallMappingError("bad_date")
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise RecallMappingError("bad_date") from None


def map_record(raw: object) -> RecallRecord:
    read_fields = (
        "product_res_number", "res_event_number", "cfres_id", "recall_status",
        "event_date_initiated", "event_date_posted", "event_date_terminated", "product_code",
        "root_cause_description", "reason_for_recall", "product_description", "action", "product_quantity",
    )
    if not isinstance(raw, dict):
        raise RecallMappingError("bad_type")
    if any(name in raw and raw[name] is not None and not isinstance(raw[name], str) for name in read_fields):
        raise RecallMappingError("bad_type")
    openfda = raw.get("openfda")
    if openfda is not None and not isinstance(openfda, dict):
        raise RecallMappingError("bad_type")
    device_class = openfda.get("device_class") if isinstance(openfda, dict) else None
    if device_class is not None and not isinstance(device_class, str):
        raise RecallMappingError("bad_type")

    product_res_number = raw.get("product_res_number")
    if _empty(product_res_number):
        raise RecallMappingError("missing_product_res_number")
    if re.fullmatch(PRODUCT_RES_PATTERN, product_res_number) is None:
        raise RecallMappingError("bad_product_res_number")
    event_number = raw.get("res_event_number")
    if _empty(event_number):
        raise RecallMappingError("missing_event_number")
    if re.fullmatch(EVENT_PATTERN, event_number) is None:
        raise RecallMappingError("bad_event_number")
    cfres_id = raw.get("cfres_id")
    if not _empty(cfres_id) and re.fullmatch(CFRES_PATTERN, cfres_id) is None:
        raise RecallMappingError("bad_cfres_id")

    posted = raw.get("event_date_posted")
    if _empty(posted):
        raise RecallMappingError("missing_date_posted")
    initiated = raw.get("event_date_initiated")
    terminated = raw.get("event_date_terminated")
    posted_on = _date(posted)
    initiated_on = _date(initiated) if not _empty(initiated) else None
    terminated_on = _date(terminated) if not _empty(terminated) else None

    product_code = raw.get("product_code")
    if _empty(product_code):
        raise RecallMappingError("missing_product_code")
    if re.fullmatch(r"[A-Z]{3}", product_code) is None:
        raise RecallMappingError("bad_product_code")
    if not _empty(device_class) and device_class not in DEVICE_CLASSES:
        raise RecallMappingError("unknown_device_class")
    root_cause = raw.get("root_cause_description")
    if _empty(root_cause):
        raise RecallMappingError("missing_root_cause")
    if root_cause not in ROOT_CAUSES:
        raise RecallMappingError("unknown_root_cause")
    reason = raw.get("reason_for_recall")
    if _empty(reason):
        raise RecallMappingError("missing_reason")

    recall_status = _optional(raw.get("recall_status"))
    description = _optional(raw.get("product_description"))
    action = _optional(raw.get("action"))
    quantity = _optional(raw.get("product_quantity"))
    kept = (recall_status, reason, description, action, quantity)
    markers = tuple(marker for marker in MARKERS if any(marker in text.lower() for text in kept if text is not None))
    return RecallRecord(
        "RECALL-" + product_res_number, SOURCE, MAPPING_VERSION, product_res_number, event_number,
        _optional(cfres_id), recall_status, initiated_on, posted_on, terminated_on, product_code,
        _optional(device_class), root_cause, reason, description, action, quantity, markers,
    )


def record_to_dict(record: RecallRecord) -> dict[str, object]:
    result: dict[str, object] = {}
    for field in fields(RecallRecord):
        value = getattr(record, field.name)
        if isinstance(value, date):
            result[field.name] = value.isoformat()
        elif isinstance(value, tuple):
            result[field.name] = list(value)
        else:
            result[field.name] = value
    return result


def load_query_list(path: Path) -> QueryList:
    try:
        raw = Path(path).read_bytes()
    except OSError:
        raise QueryListError("missing_list") from None
    try:
        value = tomllib.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError):
        raise QueryListError("bad_list") from None
    if not isinstance(value, dict) or set(value) != {"list_version", "query"}:
        raise QueryListError("bad_list")
    version = value["list_version"]
    entries = value["query"]
    if not isinstance(version, str) or re.fullmatch(r"[1-9][0-9]*", version) is None:
        raise QueryListError("bad_list")
    if not isinstance(entries, list) or not entries:
        raise QueryListError("bad_list")
    queries: list[RecallQuery] = []
    ids: set[str] = set()
    causes: set[str] = set()
    required = {"query_id", "root_cause", "posted_from", "posted_to", "limit"}
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != required:
            raise QueryListError("bad_list")
        query_id, root_cause = entry["query_id"], entry["root_cause"]
        start, end, limit = entry["posted_from"], entry["posted_to"], entry["limit"]
        if (not isinstance(query_id, str) or len(query_id) > 60
                or re.fullmatch(QUERY_ID_PATTERN, query_id) is None or root_cause not in ROOT_CAUSES
                or not isinstance(root_cause, str) or not isinstance(start, date) or isinstance(start, datetime)
                or not isinstance(end, date) or isinstance(end, datetime) or start > end
                or not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= 1000
                or query_id in ids or root_cause in causes):
            raise QueryListError("bad_list")
        ids.add(query_id)
        causes.add(root_cause)
        queries.append(RecallQuery(query_id, root_cause, start, end, limit))
    return QueryList(version, hashlib.sha256(raw).hexdigest(), tuple(queries))


def is_approved_list(query_list: object) -> bool:
    if not isinstance(query_list, QueryList):
        return False
    try:
        approved = load_query_list(QUERY_LIST_PATH)
    except QueryListError:
        return False
    return approved.sha256 == QUERY_LIST_SHA256 and query_list == approved


def encode_term(text: str) -> str:
    output: list[str] = []
    for character in text:
        if character in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789":
            output.append(character)
        elif character == " ":
            output.append("+")
        else:
            output.extend(f"%{byte:02X}" for byte in character.encode("utf-8"))
    return "".join(output)


def build_url(query: RecallQuery) -> str:
    if (not isinstance(query, RecallQuery) or query.root_cause not in ROOT_CAUSES
            or not isinstance(query.posted_from, date) or isinstance(query.posted_from, datetime)
            or not isinstance(query.posted_to, date) or isinstance(query.posted_to, datetime)
            or query.posted_from > query.posted_to or not isinstance(query.limit, int)
            or isinstance(query.limit, bool) or not 1 <= query.limit <= 1000):
        raise ValueError("invalid query")
    return (
        f"{API_URL}?search=root_cause_description.exact:%22{encode_term(query.root_cause)}%22+AND+"
        f"event_date_posted:[{query.posted_from:%Y%m%d}+TO+{query.posted_to:%Y%m%d}]&"
        f"sort=event_date_posted:asc&limit={query.limit}"
    )


def _readonly(value: object) -> object:
    if isinstance(value, dict):
        return MappingProxyType({key: _readonly(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_readonly(item) for item in value)
    return value


def _regular(path: Path, directory: bool) -> None:
    try:
        mode = os.lstat(path).st_mode
    except FileNotFoundError:
        raise SnapshotError("missing_file") from None
    except OSError:
        raise SnapshotError("not_regular") from None
    if stat.S_ISLNK(mode) or (not stat.S_ISDIR(mode) if directory else not stat.S_ISREG(mode)):
        raise SnapshotError("not_regular")


def _timestamp(value: object) -> bool:
    if not isinstance(value, str) or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", value) is None:
        return False
    try:
        datetime(int(value[0:4]), int(value[5:7]), int(value[8:10]), int(value[11:13]), int(value[14:16]), int(value[17:19]), tzinfo=timezone.utc)
        return True
    except ValueError:
        return False


def _snapshot_id(value: object) -> bool:
    if not isinstance(value, str) or re.fullmatch(r"rec-[0-9]{8}t[0-9]{6}z", value) is None:
        return False
    return _timestamp(value[4:8] + "-" + value[8:10] + "-" + value[10:12] + "T" + value[13:15] + ":" + value[15:17] + ":" + value[17:19] + "Z")


def _provenance(value: object, directory: Path) -> tuple[dict[str, object], list[dict[str, object]]]:
    keys = {"snapshot_id", "query_list_version", "query_list_sha256", "credit", "downloader_version", "queries"}
    record_keys = {"query_id", "source_url", "downloaded_at", "response_sha256", "response_bytes", "openfda_last_updated", "results_total", "results_returned", "terms", "license"}
    if not isinstance(value, dict) or set(value) != keys:
        raise SnapshotError("bad_provenance")
    queries = value["queries"]
    if (not _snapshot_id(value["snapshot_id"]) or value["snapshot_id"] != directory.name
            or not isinstance(value["query_list_version"], str)
            or not isinstance(value["query_list_sha256"], str) or re.fullmatch(r"[0-9a-f]{64}", value["query_list_sha256"]) is None
            or value["credit"] != CREDIT_LINE or value["downloader_version"] != DOWNLOADER_VERSION
            or not isinstance(queries, list) or not queries):
        raise SnapshotError("bad_provenance")
    parsed: list[dict[str, object]] = []
    seen: set[str] = set()
    for query in queries:
        if not isinstance(query, dict) or set(query) != record_keys:
            raise SnapshotError("bad_provenance")
        query_id = query["query_id"]
        if (not isinstance(query_id, str) or re.fullmatch(QUERY_ID_PATTERN, query_id) is None
                or not isinstance(query["source_url"], str) or not isinstance(query["openfda_last_updated"], str)
                or not isinstance(query["terms"], str) or not isinstance(query["license"], str)
                or not _timestamp(query["downloaded_at"])
                or not isinstance(query["response_sha256"], str) or re.fullmatch(r"[0-9a-f]{64}", query["response_sha256"]) is None
                or any(not isinstance(query[name], int) or isinstance(query[name], bool) or query[name] < 0
                       for name in ("response_bytes", "results_total", "results_returned"))
                or query_id in seen):
            raise SnapshotError("bad_provenance")
        seen.add(query_id)
        parsed.append(query)
    return value, parsed


def load_snapshot(directory: Path, query_list: QueryList) -> SnapshotImport:
    if not isinstance(query_list, QueryList):
        raise TypeError("query_list")
    if not is_approved_list(query_list):
        raise SnapshotError("list_not_approved")
    directory = Path(directory)
    provenance_path = directory / "provenance.json"
    _regular(provenance_path, False)
    try:
        provenance_value = json.loads(provenance_path.read_bytes().decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise SnapshotError("bad_provenance") from None
    provenance, query_rows = _provenance(provenance_value, directory)
    list_by_id = {query.query_id: query for query in query_list.queries}
    if any(row["query_id"] not in list_by_id for row in query_rows):
        raise SnapshotError("not_on_list")
    if (provenance["query_list_version"] != query_list.version or provenance["query_list_sha256"] != query_list.sha256
            or [row["query_id"] for row in query_rows] != [query.query_id for query in query_list.queries]):
        raise SnapshotError("list_mismatch")
    for row in query_rows:
        if row["source_url"] != build_url(list_by_id[row["query_id"]]):
            raise SnapshotError("url_mismatch")

    responses = directory / "responses"
    _regular(responses, True)
    expected = {query.query_id + ".json" for query in query_list.queries}
    for name in sorted(expected):
        _regular(responses / name, False)
    try:
        names = {path.name for path in responses.iterdir()}
    except OSError:
        raise SnapshotError("not_regular") from None
    if names != expected:
        raise SnapshotError("unexpected_file")
    bodies: dict[str, bytes] = {}
    for row in query_rows:
        query_id = row["query_id"]
        try:
            body = (responses / f"{query_id}.json").read_bytes()
        except OSError:
            raise SnapshotError("missing_file") from None
        if len(body) != row["response_bytes"] or hashlib.sha256(body).hexdigest() != row["response_sha256"]:
            raise SnapshotError("hash_mismatch")
        bodies[query_id] = body
    answers: dict[str, dict] = {}
    for row in query_rows:
        try:
            answer = json.loads(bodies[row["query_id"]].decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise SnapshotError("bad_response") from None
        if (not isinstance(answer, dict) or not isinstance(answer.get("results"), list)
                or len(answer["results"]) != row["results_returned"] or not isinstance(answer.get("meta"), dict)
                or not isinstance(answer["meta"].get("last_updated"), str)
                or not isinstance(answer["meta"].get("results"), dict)
                or not isinstance(answer["meta"]["results"].get("total"), int)
                or isinstance(answer["meta"]["results"].get("total"), bool)):
            raise SnapshotError("bad_response")
        answers[row["query_id"]] = answer
    for row in query_rows:
        meta = answers[row["query_id"]]["meta"]
        if (meta["last_updated"] != row["openfda_last_updated"] or meta["results"]["total"] != row["results_total"]
                or meta.get("terms", "") != row["terms"] or meta.get("license", "") != row["license"]):
            raise SnapshotError("meta_mismatch")
    records: list[RecallRecord] = []
    record_queries: list[str] = []
    rejected: list[tuple[str, str, str]] = []
    seen: set[str] = set()
    for query in query_list.queries:
        for index, result in enumerate(answers[query.query_id]["results"]):
            ref = f"#{index}"
            if isinstance(result, dict) and isinstance(result.get("product_res_number"), str) and re.fullmatch(PRODUCT_RES_PATTERN, result["product_res_number"]):
                ref = result["product_res_number"]
            try:
                record = map_record(result)
            except RecallMappingError as error:
                rejected.append((query.query_id, ref, error.code))
                continue
            if record.root_cause != query.root_cause:
                rejected.append((query.query_id, record.product_res_number, "root_cause_mismatch"))
                continue
            if record.product_res_number in seen:
                rejected.append((query.query_id, record.product_res_number, "duplicate_record"))
                continue
            seen.add(record.product_res_number)
            records.append(record)
            record_queries.append(query.query_id)
    if not records:
        raise SnapshotError("no_records", tuple(rejected))
    return SnapshotImport(provenance["snapshot_id"], _readonly(provenance), tuple(records), tuple(record_queries), tuple(rejected))


def snapshot_record(snapshot: SnapshotImport, record: RecallRecord) -> dict[str, object]:
    try:
        index = snapshot.records.index(record)
    except ValueError:
        raise ValueError("record is not in snapshot") from None
    query_id = snapshot.record_queries[index]
    row = next(item for item in snapshot.provenance["queries"] if item["query_id"] == query_id)
    return {
        "snapshot_id": snapshot.snapshot_id,
        "query_id": query_id,
        "source_url": row["source_url"],
        "response_sha256": row["response_sha256"],
        "record": record_to_dict(record),
    }
