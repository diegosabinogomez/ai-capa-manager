"""Reviewed warning-letter items and synthetic CAPA review cases."""

from __future__ import annotations

import copy
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
import hashlib
import json
from pathlib import Path
import re
from types import MappingProxyType

from capa.capa_file import CapaFile, CapaFileError, canonical_json, parse_capa_file
from capa.review_gaps import GAP_CATALOGUE_PATH, GapCatalogue, load_gap_catalogue
from capa.warning_letters import EXTRACTION_VERSION, LETTER_LIST_PATH, URL_PREFIX, LetterList, SnapshotImport, _MARKERS, load_letter_list, load_snapshot


DATASET_VERSION = "1"
DEFAULT_ITEMS_PATH = Path(__file__).with_name("review") / "items-v1.jsonl"
DEFAULT_CASES_PATH = Path(__file__).with_name("review") / "cases-v1.jsonl"
REVIEW_CHECKS = ("firm_identifiers_checked", "iso_text_checked", "personal_data_checked")
REDACTION_CODES = ("person_name", "contact_detail", "firm_identifier", "third_party_name", "iso_text", "other_personal")
REDACTED = "[REDACTED]"
COMPANY_NAMES = tuple(f"{name} (fictitious)" for name in (
    "Alder Medical", "Aspen Instruments", "Beech Labs", "Birch Instruments", "Cedar Labs", "Cypress Devices",
    "Dogwood Devices", "Elm Surgical", "Fir Diagnostics", "Ginkgo Health Systems", "Hazel Medical", "Ironwood Instruments",
    "Juniper Labs", "Kauri Devices", "Larch Surgical", "Laurel Surgical", "Maple Diagnostics", "Myrtle Medical",
    "Oak Instruments", "Poplar Labs", "Quince Devices", "Rowan Surgical", "Spruce Diagnostics", "Tamarack Medical",
    "Teak Instruments", "Umber Labs", "Vine Devices", "Willow Surgical", "Yew Diagnostics", "Zelkova Medical",
))
JOB_TITLES = ("Quality assurance manager", "Head of quality", "Process engineer", "Quality engineer", "Design engineer",
              "Manufacturing engineer", "Test engineer", "Software engineer", "Service engineer", "Supplier quality engineer",
              "Complaint handling specialist", "Regulatory affairs specialist", "Production supervisor", "Clinical specialist", "Microbiologist")
DEVICE_TYPES = ("infusion_pump", "implant", "x_ray", "endoscope", "dialysis", "in_vitro_diagnostic", "surgical_instrument", "patient_monitor", "respiratory", "other")


class ReviewDatasetError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class ReviewedItem:
    item_id: str
    snapshot_id: str
    extraction_version: str
    slug: str
    position: int
    number: int
    references: tuple[str, ...]
    issue_date: str
    issuing_office: str
    content_current_as_of: str
    text: str
    redaction_markers: tuple[str, ...]
    review: Mapping[str, object]


@dataclass(frozen=True)
class ExpectedGap:
    code: str
    location: str
    severity: str
    severity_override: bool


@dataclass(frozen=True)
class ReviewCase:
    case_id: str
    kind: str
    source_item: str | None
    capa_file: CapaFile
    device_group: str
    device_type: str
    expected_gaps: tuple[ExpectedGap, ...]
    review: Mapping[str, object]


def _error(code: str) -> None:
    raise ReviewDatasetError(code)


def _canonical_hash(value: object) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def _date(value: object) -> None:
    if not isinstance(value, str): _error("bad_shape")
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) is None: _error("bad_value")
    try: date.fromisoformat(value)
    except ValueError: _error("bad_value")


def _text(value: object) -> str:
    if not isinstance(value, str): _error("bad_shape")
    if not value.strip(): _error("bad_value")
    return value


def _read_jsonl(path: Path) -> list[dict[str, object]]:
    try:
        raw = Path(path).read_bytes()
        text = raw.decode("utf-8")
    except (OSError, UnicodeDecodeError, TypeError):
        _error("bad_shape")
    if not text or not text.endswith("\n") or "\n\n" in text or "\r" in text:
        _error("bad_shape")
    result: list[dict[str, object]] = []
    for line in text[:-1].split("\n"):
        try: value = json.loads(line)
        except json.JSONDecodeError: _error("bad_shape")
        if not isinstance(value, dict): _error("bad_shape")
        result.append(value)
    if not result: _error("bad_shape")
    return result


def _review(value: object, *, items: bool) -> Mapping[str, object]:
    expected = {"decision", "by", "date", "checks", "sha256"} | ({"redactions"} if items else set())
    if not isinstance(value, dict) or set(value) != expected:
        _error("bad_review")
    if value["decision"] != "clear" or value["by"] != "PO" or not isinstance(value["date"], str): _error("bad_review")
    try: _date(value["date"])
    except ReviewDatasetError: _error("bad_review")
    if value["checks"] != list(REVIEW_CHECKS) or not isinstance(value["sha256"], str) or re.fullmatch(r"[0-9a-f]{64}", value["sha256"]) is None:
        _error("bad_review")
    return MappingProxyType(copy.deepcopy(value))


def _redactions(value: object, text: str) -> tuple[dict[str, object], ...]:
    if not isinstance(value, list): _error("bad_redaction")
    result: list[dict[str, object]] = []; previous = -1
    for entry in value:
        if not isinstance(entry, dict) or set(entry) != {"code", "start", "end"}: _error("bad_redaction")
        code, start, end = entry["code"], entry["start"], entry["end"]
        if code not in REDACTION_CODES or type(start) is not int or type(end) is not int or start < 0 or end <= start or start < previous:
            _error("bad_redaction")
        previous = end; result.append(copy.deepcopy(entry))
    if text.count(REDACTED) != len(result): _error("bad_redaction")
    return tuple(result)


def _letter_list(letter_list: LetterList | None) -> LetterList:
    return load_letter_list(LETTER_LIST_PATH) if letter_list is None else letter_list


def _firm_needles(letter_list: LetterList) -> set[str]:
    values: set[str] = set()
    for entry in letter_list.entries:
        values.add(entry.firm_name.casefold()); values.add(entry.slug.casefold())
        values.update(alias.casefold() for alias in entry.firm_aliases)
    return values


def _check_item_fields(record: dict[str, object], letters: LetterList) -> ReviewedItem:
    keys = {"item_id", "snapshot_id", "extraction_version", "slug", "position", "number", "references", "issue_date", "issuing_office", "content_current_as_of", "text", "redaction_markers", "review"}
    if set(record) != keys: _error("bad_shape")
    item_id = record["item_id"]
    if not isinstance(item_id, str): _error("bad_shape")
    if re.fullmatch(r"W[0-9]{2}", item_id) is None: _error("bad_value")
    snapshot_id = record["snapshot_id"]
    if not isinstance(snapshot_id, str): _error("bad_shape")
    if re.fullmatch(r"wl-[0-9]{8}t[0-9]{6}z", snapshot_id) is None: _error("bad_value")
    if not isinstance(record["extraction_version"], str): _error("bad_shape")
    if record["extraction_version"] != EXTRACTION_VERSION: _error("bad_value")
    slug = record["slug"]
    if not isinstance(slug, str): _error("bad_shape")
    entries = {entry.slug: entry for entry in letters.entries}
    entry = entries.get(slug)
    if entry is None: _error("unknown_letter")
    if type(record["position"]) is not int or type(record["number"]) is not int: _error("bad_shape")
    if record["position"] not in entry.kept_positions: _error("unknown_letter")
    refs = record["references"]
    if not isinstance(refs, list): _error("bad_shape")
    if any(not isinstance(value, str) for value in refs): _error("bad_shape")
    if not refs or any(not value for value in refs): _error("bad_value")
    _date(record["issue_date"]); _text(record["issuing_office"]); _date(record["content_current_as_of"]); text = _text(record["text"])
    markers = record["redaction_markers"]
    allowed_markers = ("(b)(4)", "(b)(6)", "(b)(7)(C)")
    if not isinstance(markers, list): _error("bad_shape")
    if any(not isinstance(marker, str) for marker in markers): _error("bad_shape")
    if markers != sorted(set(markers)) or any(marker not in allowed_markers for marker in markers): _error("bad_value")
    review = _review(record["review"], items=True)
    reds = _redactions(review["redactions"], text)
    payload = {"fields": {key: value for key, value in record.items() if key != "review"}, "redactions": list(reds)}
    if review["sha256"] != _canonical_hash(payload): _error("review_mismatch")
    if any(needle in text.casefold() for needle in _firm_needles(letters)): _error("firm_trace")
    return ReviewedItem(item_id, snapshot_id, record["extraction_version"], slug, record["position"], record["number"], tuple(refs), record["issue_date"], record["issuing_office"], record["content_current_as_of"], text, tuple(markers), review)


def load_items(path: Path = DEFAULT_ITEMS_PATH, letter_list: LetterList | None = None) -> tuple[ReviewedItem, ...]:
    letters = _letter_list(letter_list)
    items = tuple(_check_item_fields(record, letters) for record in _read_jsonl(path))
    ids = [item.item_id for item in items]
    if ids != [f"W{number:02d}" for number in range(1, len(items) + 1)]: _error("bad_sequence")
    order = {entry.slug: index for index, entry in enumerate(letters.entries)}
    positions = [(order[item.slug], item.position) for item in items]
    if any(left >= right for left, right in zip(positions, positions[1:])): _error("bad_sequence")
    if len({item.snapshot_id for item in items}) != 1: _error("bad_value")
    return items


def _strings(value: object):
    if isinstance(value, str): yield value
    elif isinstance(value, dict):
        for child in value.values(): yield from _strings(child)
    elif isinstance(value, list):
        for child in value: yield from _strings(child)


def _location(gap_scope: str, location: str, capa: CapaFile) -> bool:
    parts = location.split("/")
    if len(parts) not in (1, 2) or parts[0] != gap_scope or not all(parts): return False
    if len(parts) == 1: return True
    ident = parts[1]; data = capa.json()
    if gap_scope == "file":
        return ident in {event["id"] for event in data["events"]} | set(data["sections"])
    lists = {
        "containment": ("actions", "id"), "investigation": ("hypotheses", "id"),
        "action_plan": ("actions", "id"), "implementation": ("actions", "action_id"),
        "effectiveness": ("checks", "id"),
    }
    if gap_scope == "investigation":
        return any(ident == item["id"] for name in ("hypotheses", "root_causes", "potential_causes") for item in data["sections"]["investigation"]["content"][name])
    if gap_scope not in lists: return False
    name, field = lists[gap_scope]
    return any(ident == item[field] for item in data["sections"][gap_scope]["content"][name])


def _check_case(record: dict[str, object], items: Sequence[ReviewedItem], letters: LetterList, catalogue: GapCatalogue) -> ReviewCase:
    keys = {"case_id", "kind", "device_group", "device_type", "source_item", "capa_file", "expected_gaps", "review"}
    if set(record) != keys: _error("bad_shape")
    case_id = record["case_id"]
    if not isinstance(case_id, str): _error("bad_shape")
    if re.fullmatch(r"R[0-9]{2}", case_id) is None: _error("bad_value")
    if not isinstance(record["kind"], str): _error("bad_shape")
    if record["kind"] not in {"deficient", "control"}: _error("bad_value")
    if not isinstance(record["device_group"], str) or not isinstance(record["device_type"], str): _error("bad_shape")
    if record["device_group"] not in {"infusion_pump", "other"} or record["device_type"] not in DEVICE_TYPES or (record["device_group"] == "infusion_pump") != (record["device_type"] == "infusion_pump"): _error("bad_value")
    try: capa = parse_capa_file(record["capa_file"])
    except CapaFileError: _error("bad_capa_file")
    company = capa.json()["company"]
    if company not in COMPANY_NAMES or any(person["title"] not in JOB_TITLES for person in capa.json()["people"]): _error("bad_value")
    source = record["source_item"]
    if source is not None and not isinstance(source, str): _error("bad_shape")
    item_ids = {item.item_id for item in items}
    if source is not None and source not in item_ids: _error("unknown_item")
    gaps_value = record["expected_gaps"]
    if not isinstance(gaps_value, list): _error("bad_shape")
    if len(gaps_value) > 6: _error("bad_value")
    gaps: list[ExpectedGap] = []
    for entry in gaps_value:
        if not isinstance(entry, dict) or set(entry) != {"code", "location", "severity", "severity_override"}: _error("bad_shape")
        if not isinstance(entry["code"], str) or not isinstance(entry["location"], str) or not isinstance(entry["severity"], str) or type(entry["severity_override"]) is not bool: _error("bad_shape")
        gap = catalogue.gaps.get(entry["code"])
        if gap is None: _error("unknown_gap")
        if entry["severity"] not in {"critical", "major", "minor"} or not _location(gap.scope, entry["location"], capa): _error("bad_value")
        rubric = "critical" if capa.risk_class.value == "high" and gap.critical_if_high else gap.default_severity
        if (entry["severity"] != rubric) != entry["severity_override"]: _error("bad_value")
        if record["device_group"] == "other" and gap.device_knowledge: _error("bad_value")
        gaps.append(ExpectedGap(entry["code"], entry["location"], entry["severity"], entry["severity_override"]))
    if len({(gap.code, gap.location) for gap in gaps}) != len(gaps): _error("bad_value")
    if record["kind"] == "deficient":
        if source is None or not gaps: _error("bad_value")
    elif source is not None or gaps: _error("bad_value")
    review = _review(record["review"], items=False)
    if review["sha256"] != _canonical_hash({"fields": {key: value for key, value in record.items() if key != "review"}}): _error("review_mismatch")
    needles = _firm_needles(letters) | {"[firm]", "fda.gov", "marcs-cms"} | {entry.cms.casefold() for entry in letters.entries}
    if any(needle in value.casefold() for value in _strings(record["capa_file"]) for needle in needles): _error("firm_trace")
    return ReviewCase(case_id, record["kind"], source, capa, record["device_group"], record["device_type"], tuple(gaps), review)


def load_cases(items: Sequence[ReviewedItem], path: Path = DEFAULT_CASES_PATH, letter_list: LetterList | None = None, catalogue: GapCatalogue | None = None) -> tuple[ReviewCase, ...]:
    letters = _letter_list(letter_list); catalogue = load_gap_catalogue(GAP_CATALOGUE_PATH) if catalogue is None else catalogue
    cases = tuple(_check_case(record, items, letters, catalogue) for record in _read_jsonl(path))
    if [case.case_id for case in cases] != [f"R{number:02d}" for number in range(1, len(cases) + 1)]: _error("bad_sequence")
    sources = [case.source_item for case in cases if case.source_item is not None]
    if len(sources) != len(set(sources)): _error("duplicate_source")
    companies = [case.capa_file.json()["company"] for case in cases]
    if len(companies) != len(set(companies)): _error("bad_value")
    return cases


def _apply_redactions(text: str, redactions: Sequence[Mapping[str, object]]) -> str:
    for redaction in reversed(redactions): text = text[:redaction["start"]] + REDACTED + text[redaction["end"]:]
    return text


def verify_items(items: Sequence[ReviewedItem], snapshot: SnapshotImport) -> None:
    for item in items:
        if item.snapshot_id != snapshot.snapshot_id: _error("snapshot_mismatch")
        letter = next((letter for letter in snapshot.letters if letter.source_url == URL_PREFIX + item.slug), None)
        if letter is None: _error("snapshot_mismatch")
        source = next((entry for entry in letter.items if entry.position == item.position), None)
        if source is None: _error("snapshot_mismatch")
        if (item.extraction_version != letter.extraction_version or item.number != source.number or item.references != source.references
                or item.issue_date != letter.issue_date.isoformat() or item.issuing_office != letter.issuing_office
                or item.content_current_as_of != letter.content_current_as_of.isoformat() or item.redaction_markers != source.redaction_markers): _error("snapshot_mismatch")
        text = source.text
        if REDACTED in text: _error("bad_redaction")
        spans = item.review["redactions"]
        firm_spans = tuple(match.span() for match in re.finditer(re.escape("[FIRM]"), text))
        for redaction in spans:
            start, end = redaction["start"], redaction["end"]
            if end > len(text): _error("bad_redaction")
            if (any(start < match.end() and end > match.start() for match in _MARKERS.finditer(text))
                    or any(start < firm_end and end > firm_start for firm_start, firm_end in firm_spans)):
                _error("bad_redaction")
        if _apply_redactions(text, spans) != item.text: _error("snapshot_mismatch")


def agent_view(case: ReviewCase) -> str:
    return canonical_json(case.capa_file.json())


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    verify = sub.add_parser("verify"); verify.add_argument("--snapshot", required=True)
    args = parser.parse_args()
    try:
        letters = load_letter_list(LETTER_LIST_PATH); catalogue = load_gap_catalogue()
        items = load_items(letter_list=letters); cases = load_cases(items, letter_list=letters, catalogue=catalogue)
        verify_items(items, load_snapshot(Path(args.snapshot), letters))
    except (ReviewDatasetError, ValueError) as error:
        print(f"error: {getattr(error, 'code', 'bad_value')}")
        return 1
    print(f"OK: {len(items)} items, {len(cases)} cases ({sum(case.kind == 'control' for case in cases)} control)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
