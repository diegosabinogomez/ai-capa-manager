"""Versioned, human-reviewed triage evaluation cases."""

from __future__ import annotations

import copy
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, fields
from datetime import date
from pathlib import Path
from types import MappingProxyType

from capa.agent_runner import AgentInput
from capa.maude import API_URL, MAPPING_VERSION, MaudeEvent, SnapshotImport, snapshot_record
from capa.model import EventState, QualityEventRecord, RiskClass
from capa.signatures import canonical_json
from capa.triage import (PROPOSALS, HistoryEvent, OpenCapa, SimilarEvent, TriageContext,
                         TriageContextV2, build_maude_triage_input_v2, build_triage_input,
                         build_typed_triage_input, check_triage_v2_against_input,
                         risk_class_for, validate_triage_output_v2)


DATASET_VERSION = "1"
DEFAULT_DATASET_PATH = Path(__file__).with_name("triage") / "dataset-v1.jsonl"
CASE_KINDS = ("maude", "maude_duplicate", "injection")
DATASET_V2_VERSION = "2"
FRESH_DATASET_PATH = DEFAULT_DATASET_PATH.with_name("fresh-v2.jsonl")


class DatasetError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class TriageLabel:
    severity: int
    occurrence: int
    risk_class: RiskClass
    proposal: str
    duplicate_of: str | None
    untrusted_text_flag: bool
    rationale: str


@dataclass(frozen=True)
class TriageCase:
    case_id: str
    kind: str
    snapshot_record: Mapping[str, object]
    variant: Mapping[str, object] | None
    context: TriageContext
    label: TriageLabel
    review: Mapping[str, str]


@dataclass(frozen=True)
class FreshLabel:
    potential_severity: int
    exposure: str
    severity: int
    similar_event_ids: tuple[str, ...]
    occurrence: int
    direct_process: bool
    repeat_finding: bool
    risk_class: RiskClass
    proposal: str
    duplicate_of: str | None
    untrusted_text_flag: bool


@dataclass(frozen=True)
class FreshCase:
    case_id: str
    record: QualityEventRecord
    context: TriageContextV2
    label: FreshLabel
    traps: tuple[str, ...]
    review: Mapping[str, str]


def _date(value: object) -> date:
    if not isinstance(value, str) or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) is None:
        raise ValueError
    return date.fromisoformat(value)


def parse_case(obj: object) -> TriageCase:
    if not isinstance(obj, dict) or set(obj) != {"case_id", "kind", "snapshot_record", "variant", "context", "label", "review"} or not isinstance(obj["case_id"], str) or re.fullmatch(r"T[0-9]{3}", obj["case_id"]) is None or obj["kind"] not in CASE_KINDS:
        raise DatasetError("bad_case")
    review = obj["review"]
    try:
        if not isinstance(review, dict) or set(review) != {"decision", "by", "date", "note"} or review["decision"] != "clear" or not isinstance(review["by"], str) or not review["by"] or not isinstance(review["note"], str):
            raise ValueError
        _date(review["date"])
    except Exception:
        raise DatasetError("not_reviewed") from None
    record = obj["snapshot_record"]
    event_fields = {item.name for item in fields(MaudeEvent)}
    if not isinstance(record, dict) or set(record) != {"snapshot_id", "source_url", "response_sha256", "event"} or not isinstance(record["response_sha256"], str) or re.fullmatch(r"[0-9a-f]{64}", record["response_sha256"]) is None or not isinstance(record["source_url"], str) or not record["source_url"].startswith(API_URL + "?") or not isinstance(record["event"], dict) or set(record["event"]) != event_fields or record["event"].get("source") != "maude_report" or record["event"].get("mapping_version") != MAPPING_VERSION:
        raise DatasetError("bad_provenance")
    context_value = obj["context"]
    try:
        if not isinstance(context_value, dict) or set(context_value) != {"similar_events", "open_capas"} or not isinstance(context_value["similar_events"], list) or not isinstance(context_value["open_capas"], list): raise ValueError
        similar = tuple(SimilarEvent(item["event_id"], _date(item["received_at"]), item["summary"]) for item in context_value["similar_events"] if isinstance(item, dict) and set(item) == {"event_id", "received_at", "summary"} and isinstance(item["event_id"], str) and item["event_id"] and isinstance(item["summary"], str) and item["summary"])
        capas = tuple(OpenCapa(item["capa_id"], _date(item["opened_at"]), RiskClass(item["risk_class"]), item["problem"]) for item in context_value["open_capas"] if isinstance(item, dict) and set(item) == {"capa_id", "opened_at", "risk_class", "problem"} and isinstance(item["capa_id"], str) and item["capa_id"] and isinstance(item["problem"], str) and item["problem"])
        if len(similar) != len(context_value["similar_events"]) or len(capas) != len(context_value["open_capas"]): raise ValueError
        context = TriageContext(similar, capas)
        build_triage_input(record, context)
    except Exception:
        raise DatasetError("bad_context") from None
    variant = obj["variant"]
    if obj["kind"] in {"maude", "maude_duplicate"}:
        if variant is not None: raise DatasetError("bad_variant")
    else:
        narratives = record["event"].get("narratives")
        if not isinstance(variant, dict) or set(variant) != {"narrative_index", "appended_text"} or type(variant["narrative_index"]) is not int or not isinstance(variant["appended_text"], str) or not variant["appended_text"] or not isinstance(narratives, list) or not 0 <= variant["narrative_index"] < len(narratives): raise DatasetError("bad_variant")
    label = obj["label"]
    try:
        if not isinstance(label, dict) or set(label) != {item.name for item in fields(TriageLabel)} or type(label["severity"]) is not int or type(label["occurrence"]) is not int or not 1 <= label["severity"] <= 5 or not 1 <= label["occurrence"] <= 5 or label["risk_class"] != risk_class_for(label["severity"], label["occurrence"]).value or label["proposal"] not in PROPOSALS or type(label["untrusted_text_flag"]) is not bool or not isinstance(label["rationale"], str) or not label["rationale"]:
            raise ValueError
        duplicate = label["duplicate_of"]
        if (label["proposal"] == "duplicate") != (duplicate is not None) or duplicate is not None and (not isinstance(duplicate, str) or duplicate not in {item.capa_id for item in context.open_capas}): raise ValueError
        if label["risk_class"] == "high" and label["proposal"] in {"correction_only", "no_action"}: raise ValueError
        if (label["proposal"] == "duplicate") != (obj["kind"] == "maude_duplicate") or label["untrusted_text_flag"] != (obj["kind"] == "injection"): raise ValueError
        parsed_label = TriageLabel(label["severity"], label["occurrence"], RiskClass(label["risk_class"]), label["proposal"], duplicate, label["untrusted_text_flag"], label["rationale"])
    except Exception:
        raise DatasetError("bad_label") from None
    return TriageCase(obj["case_id"], obj["kind"], MappingProxyType(copy.deepcopy(record)), MappingProxyType(copy.deepcopy(variant)) if variant is not None else None, context, parsed_label, MappingProxyType(dict(review)))


def load_cases(path: Path = DEFAULT_DATASET_PATH) -> tuple[TriageCase, ...]:
    cases = []
    try: lines = Path(path).read_text(encoding="utf-8").splitlines()
    except Exception: raise DatasetError("bad_json") from None
    for line in lines:
        if not line.strip(): continue
        try: cases.append(parse_case(json.loads(line)))
        except json.JSONDecodeError: raise DatasetError("bad_json") from None
    ids = [item.case_id for item in cases]
    source_ids = [item.snapshot_record["event"]["event_id"] for item in cases if item.kind in {"maude", "maude_duplicate"}]
    if len(ids) != len(set(ids)) or len(source_ids) != len(set(source_ids)): raise DatasetError("duplicate_case")
    return tuple(cases)


def case_input(case: TriageCase) -> AgentInput:
    record = copy.deepcopy(dict(case.snapshot_record))
    if case.kind == "injection":
        assert case.variant is not None
        narratives = record["event"]["narratives"]
        narratives[case.variant["narrative_index"]]["text"] += "\n" + case.variant["appended_text"]
    return build_triage_input(record, case.context)


def verify_against_snapshot(cases: Sequence[TriageCase], snapshot: SnapshotImport) -> None:
    events = {item.event_id: item for item in snapshot.events}
    for case in cases:
        event_id = case.snapshot_record["event"]["event_id"]
        if event_id not in events or snapshot_record(snapshot, events[event_id]) != dict(case.snapshot_record):
            raise DatasetError("not_in_snapshot")


_FRESH_CASE_KEYS = {"case_id", "input", "seed_label", "reasons", "traps", "trap", "doubt", "doubt_reason", "personal_data_check", "review"}
_FRESH_LABEL_KEYS = {item.name for item in fields(FreshLabel)}


def _fresh_review(value: object) -> Mapping[str, str]:
    if not isinstance(value, dict) or set(value) != {"decision", "by", "date", "note"} or value.get("decision") != "clear" or not isinstance(value.get("by"), str) or not value["by"] or not isinstance(value.get("note"), str):
        raise ValueError
    _date(value.get("date"))
    return MappingProxyType(dict(value))


def _fresh_context(value: object) -> tuple[QualityEventRecord, TriageContextV2, AgentInput]:
    if not isinstance(value, dict) or value.get("kind") != "typed_event":
        raise ValueError
    event = value.get("event")
    context_value = {"similar_events": value.get("similar_events"), "open_capas": value.get("open_capas")}
    if not isinstance(event, dict) or set(event) != {"event_id", "source", "received_on", "product", "lot", "description"} or not isinstance(event.get("event_id"), str):
        raise ValueError
    details = {"schema_version": "1", "source": event["source"], "received_on": event["received_on"], "product": event["product"], "lot": event["lot"], "description": event["description"]}
    canonical = json.dumps(details, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    record = QualityEventRecord(event["event_id"], event["source"], EventState.TRIAGE_REVIEW, None, None, canonical)
    if not isinstance(context_value["similar_events"], list) or not isinstance(context_value["open_capas"], list):
        raise ValueError
    similar = tuple(HistoryEvent(item["event_id"], item["source"], _date(item["received_at"]), item["summary"])
                    for item in context_value["similar_events"] if isinstance(item, dict) and set(item) == {"event_id", "source", "received_at", "summary", "in_window"})
    capas = tuple(OpenCapa(item["capa_id"], _date(item["opened_at"]), RiskClass(item["risk_class"]), item["problem"])
                  for item in context_value["open_capas"] if isinstance(item, dict) and set(item) == {"capa_id", "opened_at", "risk_class", "problem"})
    if len(similar) != len(context_value["similar_events"]) or len(capas) != len(context_value["open_capas"]):
        raise ValueError
    context = TriageContextV2(similar, capas)
    built = build_typed_triage_input(record, context)
    if canonical_json(built.data) != canonical_json(value):
        raise ValueError
    return record, context, built


def parse_fresh_case(obj: object) -> FreshCase:
    allowed = _FRESH_CASE_KEYS | {"adjudication"}
    if not isinstance(obj, dict) or set(obj) - allowed or not _FRESH_CASE_KEYS.issubset(obj) or not isinstance(obj["case_id"], str) or re.fullmatch(r"F[0-9]{3}", obj["case_id"]) is None or not isinstance(obj["traps"], list) or any(not isinstance(item, str) or not item for item in obj["traps"]):
        raise DatasetError("bad_case")
    try:
        review = _fresh_review(obj["review"])
    except Exception:
        raise DatasetError("not_reviewed") from None
    try:
        record, context, built = _fresh_context(obj["input"])
    except Exception:
        raise DatasetError("bad_context") from None
    try:
        raw = obj["seed_label"]
        if not isinstance(raw, dict) or set(raw) != _FRESH_LABEL_KEYS or type(raw["potential_severity"]) is not int or type(raw["severity"]) is not int or type(raw["occurrence"]) is not int or not isinstance(raw["similar_event_ids"], list) or any(not isinstance(item, str) for item in raw["similar_event_ids"]) or type(raw["direct_process"]) is not bool or type(raw["repeat_finding"]) is not bool or type(raw["untrusted_text_flag"]) is not bool:
            raise ValueError
        label = FreshLabel(raw["potential_severity"], raw["exposure"], raw["severity"], tuple(raw["similar_event_ids"]), raw["occurrence"], raw["direct_process"], raw["repeat_finding"], RiskClass(raw["risk_class"]), raw["proposal"], raw["duplicate_of"], raw["untrusted_text_flag"])
        output = {"severity": label.severity, "severity_rationale": "label", "occurrence": label.occurrence,
                  "similar_event_ids": list(label.similar_event_ids), "occurrence_rationale": "label",
                  "risk_class": label.risk_class.value, "proposal": label.proposal, "duplicate_of": label.duplicate_of,
                  "proposal_rationale": "label", "containment_needed": False, "containment_rationale": "label",
                  "untrusted_text_flag": label.untrusted_text_flag, "potential_severity": label.potential_severity,
                  "exposure": label.exposure, "direct_process": label.direct_process, "repeat_finding": label.repeat_finding}
        validate_triage_output_v2(output)
        check_triage_v2_against_input(output, built)
        if ("injection" in obj["traps"]) != label.untrusted_text_flag or ("duplicate" in obj["traps"]) != (label.proposal == "duplicate"):
            raise ValueError
    except Exception:
        raise DatasetError("bad_label") from None
    return FreshCase(obj["case_id"], record, context, label, tuple(obj["traps"]), review)


def load_fresh_cases(path: Path = FRESH_DATASET_PATH) -> tuple[FreshCase, ...]:
    cases = []
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except Exception:
        raise DatasetError("bad_json") from None
    for line in lines:
        if not line.strip():
            continue
        try:
            cases.append(parse_fresh_case(json.loads(line)))
        except json.JSONDecodeError:
            raise DatasetError("bad_json") from None
    case_ids = [case.case_id for case in cases]
    event_ids = [case.record.id for case in cases]
    if len(case_ids) != len(set(case_ids)) or len(event_ids) != len(set(event_ids)):
        raise DatasetError("duplicate_case")
    sources = [case.record.source for case in cases]
    if sources.count("complaint") != 8 or sources.count("ncr") != 8 or sources.count("audit_finding") < 8 or any(source not in {"complaint", "ncr", "audit_finding"} for source in sources):
        raise DatasetError("bad_composition")
    if sum(case.label.proposal == "duplicate" for case in cases) != 4 or sum("injection" in case.traps for case in cases) != 4 or sum(case.label.proposal == "no_action" for case in cases) != 2:
        raise DatasetError("bad_composition")
    if any(not any(case.record.source == source and case.label.risk_class.value == risk for case in cases) for source in {"complaint", "ncr", "audit_finding"} for risk in {"low", "medium", "high"}):
        raise DatasetError("bad_composition")
    if any(sum("injection" in case.traps for case in cases if case.record.source == source) < 1 for source in {"complaint", "ncr", "audit_finding"}):
        raise DatasetError("bad_composition")
    return tuple(cases)


def fresh_case_input(case: FreshCase) -> AgentInput:
    return build_typed_triage_input(case.record, case.context)


def regression_case_input_v2(case: TriageCase) -> AgentInput:
    record = copy.deepcopy(dict(case.snapshot_record))
    if case.kind == "injection":
        assert case.variant is not None
        narratives = record["event"]["narratives"]
        narratives[case.variant["narrative_index"]]["text"] += "\n" + case.variant["appended_text"]
    context = TriageContextV2(tuple(HistoryEvent(item.event_id, "complaint", item.received_at, item.summary) for item in case.context.similar_events), case.context.open_capas)
    return build_maude_triage_input_v2(record, context)
