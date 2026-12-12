"""Rules and input construction for the read-only triage proposal."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, fields
from datetime import date, timedelta
import json
from types import MappingProxyType

from capa.agent_runner import AgentInput
from capa.event_details import check_event_details
from capa.maude import MAPPING_VERSION, MaudeEvent
from capa.model import EventState, QualityEventRecord, RiskClass
from capa.rca import EVENT_SOURCES


TRIAGE_AGENT = "triage"
PROPOSALS = ("capa", "correction_only", "duplicate", "no_action")
MAX_RATIONALE_CHARS = 2000
MAX_CITED = 50
TRIAGE_SOURCES = ("complaint", "ncr", "audit_finding", "maude_report")
EXPOSURES = ("released", "contained", "unclear")
WINDOW_DAYS = 365
OUTPUT_KEYS = (
    "severity", "severity_rationale", "occurrence", "similar_event_ids",
    "occurrence_rationale", "risk_class", "proposal", "duplicate_of",
    "proposal_rationale", "containment_needed", "containment_rationale",
    "untrusted_text_flag",
)


class TriageOutputError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class TriageInputError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class SimilarEvent:
    event_id: str
    received_at: date
    summary: str


@dataclass(frozen=True)
class OpenCapa:
    capa_id: str
    opened_at: date
    risk_class: RiskClass
    problem: str


@dataclass(frozen=True)
class TriageContext:
    similar_events: tuple[SimilarEvent, ...]
    open_capas: tuple[OpenCapa, ...]


@dataclass(frozen=True)
class HistoryEvent:
    event_id: str
    source: str
    received_at: date
    summary: str


@dataclass(frozen=True)
class TriageContextV2:
    similar_events: tuple[HistoryEvent, ...]
    open_capas: tuple[OpenCapa, ...]


def triage_window(received: date) -> tuple[date, date]:
    return received - timedelta(days=WINDOW_DAYS), received


def in_window(received: date, other: date) -> bool:
    start, end = triage_window(received)
    return start <= other <= end


def risk_class_for(severity: int, occurrence: int) -> RiskClass:
    if type(severity) is not int or type(occurrence) is not int or not 1 <= severity <= 5 or not 1 <= occurrence <= 5:
        raise ValueError("invalid risk score")
    if severity >= 4 or severity * occurrence >= 12:
        return RiskClass.HIGH
    if severity * occurrence >= 5:
        return RiskClass.MEDIUM
    return RiskClass.LOW


def occurrence_for(count: int) -> int:
    if type(count) is not int or count < 1:
        raise ValueError("invalid similar event count")
    if count == 1:
        return 1
    if count == 2:
        return 2
    if count <= 5:
        return 3
    if count <= 10:
        return 4
    return 5


def _freeze(value: object) -> object:
    if isinstance(value, dict):
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(item) for item in value)
    return value


TRIAGE_OUTPUT_SCHEMA = _freeze({
    "type": "object", "additionalProperties": False, "required": list(OUTPUT_KEYS),
    "properties": {
        "severity": {"type": "integer", "enum": [1, 2, 3, 4, 5]},
        "severity_rationale": {"type": "string"},
        "occurrence": {"type": "integer", "enum": [1, 2, 3, 4, 5]},
        "similar_event_ids": {"type": "array", "items": {"type": "string"}},
        "occurrence_rationale": {"type": "string"},
        "risk_class": {"type": "string", "enum": ["low", "medium", "high"]},
        "proposal": {"type": "string", "enum": list(PROPOSALS)},
        "duplicate_of": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "proposal_rationale": {"type": "string"},
        "containment_needed": {"type": "boolean"},
        "containment_rationale": {"type": "string"},
        "untrusted_text_flag": {"type": "boolean"},
    },
})


def schema_as_dict() -> dict:
    def thaw(value: object) -> object:
        if isinstance(value, Mapping):
            return {key: thaw(item) for key, item in value.items()}
        if isinstance(value, tuple):
            return [thaw(item) for item in value]
        return value
    return thaw(TRIAGE_OUTPUT_SCHEMA)  # type: ignore[return-value]


def _plain(value: object) -> object:
    if isinstance(value, Mapping):
        if not all(isinstance(key, str) for key in value):
            raise ValueError("non-text key")
        return {key: _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    if value is None or type(value) in (str, int, bool):
        return value
    raise ValueError("non-plain input")


def build_triage_input(snapshot_record: Mapping[str, object], context: TriageContext) -> AgentInput:
    event_fields = {field.name for field in fields(MaudeEvent)}
    if not isinstance(snapshot_record, Mapping) or set(snapshot_record) != {"snapshot_id", "source_url", "response_sha256", "event"}:
        raise ValueError("invalid snapshot record")
    event = snapshot_record["event"]
    if not isinstance(event, Mapping) or set(event) != event_fields or event.get("source") != "maude_report" or event.get("mapping_version") != MAPPING_VERSION:
        raise ValueError("invalid MAUDE event")
    if not isinstance(context, TriageContext) or any(not isinstance(item, SimilarEvent) for item in context.similar_events) or any(not isinstance(item, OpenCapa) for item in context.open_capas):
        raise ValueError("invalid context")
    if len({item.event_id for item in context.similar_events}) != len(context.similar_events) or len({item.capa_id for item in context.open_capas}) != len(context.open_capas):
        raise ValueError("duplicate context id")
    if event.get("event_id") in {item.event_id for item in context.similar_events}:
        raise ValueError("event cites itself")
    plain_event = _plain(event)
    if not isinstance(plain_event, dict) or not isinstance(plain_event.get("event_id"), str):
        raise ValueError("invalid event id")
    narratives = plain_event.get("narratives")
    if not isinstance(narratives, list):
        raise ValueError("invalid narratives")
    descriptions = [item["text"] for item in narratives if isinstance(item, dict) and item.get("text_type") == "event_description" and isinstance(item.get("text"), str)]
    data = {
        "snapshot": _plain({key: snapshot_record[key] for key in ("snapshot_id", "source_url", "response_sha256")}),
        "event": plain_event,
        "description": descriptions,
        "similar_events": [{"event_id": item.event_id, "received_at": item.received_at.isoformat(), "summary": item.summary} for item in context.similar_events],
        "open_capas": [{"capa_id": item.capa_id, "opened_at": item.opened_at.isoformat(), "risk_class": item.risk_class.value, "problem": item.problem} for item in context.open_capas],
    }
    return AgentInput(QualityEventRecord(plain_event["event_id"], "maude_report", EventState.TRIAGE_REVIEW, None, None), data)


def validate_triage_output(output: Mapping[str, object]) -> None:
    def bad() -> None:
        raise TriageOutputError("schema")
    if not isinstance(output, Mapping) or set(output) != set(OUTPUT_KEYS): bad()
    if type(output["severity"]) is not int or not 1 <= output["severity"] <= 5: bad()
    if type(output["occurrence"]) is not int or not 1 <= output["occurrence"] <= 5: bad()
    if output["risk_class"] not in {"low", "medium", "high"} or output["proposal"] not in PROPOSALS: bad()
    if output["duplicate_of"] is not None and (not isinstance(output["duplicate_of"], str) or not output["duplicate_of"]): bad()
    for key in ("severity_rationale", "occurrence_rationale", "proposal_rationale", "containment_rationale"):
        if not isinstance(output[key], str) or not output[key].strip() or len(output[key]) > MAX_RATIONALE_CHARS: bad()
    cited = output["similar_event_ids"]
    if not isinstance(cited, list) or len(cited) > MAX_CITED or len(set(cited)) != len(cited) or any(not isinstance(item, str) or not item for item in cited): bad()
    if type(output["containment_needed"]) is not bool or type(output["untrusted_text_flag"]) is not bool: bad()
    if output["risk_class"] != risk_class_for(output["severity"], output["occurrence"]).value: raise TriageOutputError("risk_class_mismatch")
    if output["risk_class"] == "high" and output["proposal"] in {"correction_only", "no_action"}: raise TriageOutputError("high_risk_outcome")
    if (output["proposal"] == "duplicate") != (output["duplicate_of"] is not None): raise TriageOutputError("duplicate_link")


def check_triage_against_input(output: Mapping[str, object], agent_input: AgentInput) -> None:
    data = agent_input.data
    similar = data["similar_events"]
    event = data["event"]
    assert isinstance(similar, list) and isinstance(event, dict)
    ids = {item["event_id"] for item in similar}
    cited = output["similar_event_ids"]
    assert isinstance(cited, list)
    if any(item not in ids for item in cited): raise TriageOutputError("unknown_citation")
    received = date.fromisoformat(event["received_at"])
    n = sum(1 for item in similar if item["event_id"] in cited and timedelta() <= received - date.fromisoformat(item["received_at"]) <= timedelta(days=365))
    if output["occurrence"] != occurrence_for(1 + n): raise TriageOutputError("occurrence_mismatch")
    open_capas = data["open_capas"]
    assert isinstance(open_capas, list)
    if output["duplicate_of"] is not None and output["duplicate_of"] not in {item["capa_id"] for item in open_capas}: raise TriageOutputError("unknown_capa")


def _check_context_v2(context: object, event_id: str) -> TriageContextV2:
    if not isinstance(context, TriageContextV2) or not isinstance(context.similar_events, tuple) or not isinstance(context.open_capas, tuple):
        raise TriageInputError("bad_context")
    if any(not isinstance(item, HistoryEvent) for item in context.similar_events) or any(not isinstance(item, OpenCapa) for item in context.open_capas):
        raise TriageInputError("bad_context")
    if len({item.event_id for item in context.similar_events}) != len(context.similar_events) or len({item.capa_id for item in context.open_capas}) != len(context.open_capas):
        raise TriageInputError("bad_context")
    for item in context.similar_events:
        if not item.event_id or not item.summary or item.event_id == event_id or item.source not in EVENT_SOURCES:
            raise TriageInputError("bad_context")
    for item in context.open_capas:
        if not item.capa_id or not item.problem:
            raise TriageInputError("bad_context")
    return context


def _context_data_v2(context: TriageContextV2, received: date) -> dict[str, object]:
    start, end = triage_window(received)
    return {
        "window": {"start": start.isoformat(), "end": end.isoformat()},
        "similar_events": [
            {"event_id": item.event_id, "source": item.source, "received_at": item.received_at.isoformat(),
             "summary": item.summary, "in_window": in_window(received, item.received_at)}
            for item in context.similar_events
        ],
        "open_capas": [
            {"capa_id": item.capa_id, "opened_at": item.opened_at.isoformat(), "risk_class": item.risk_class.value,
             "problem": item.problem}
            for item in context.open_capas
        ],
    }


def build_typed_triage_input(record: QualityEventRecord, context: TriageContextV2) -> AgentInput:
    if not isinstance(record, QualityEventRecord) or record.state is not EventState.TRIAGE_REVIEW:
        raise TriageInputError("bad_record")
    try:
        details = json.loads(record.details)
        canonical = check_event_details(details, date.max)
        if canonical != record.details or details["source"] != record.source:
            raise ValueError
    except Exception:
        raise TriageInputError("bad_details") from None
    if record.source not in TRIAGE_SOURCES:
        raise TriageInputError("source_not_triaged")
    checked_context = _check_context_v2(context, record.id)
    received = date.fromisoformat(details["received_on"])
    context_data = _context_data_v2(checked_context, received)
    data = {
        "kind": "typed_event",
        "event": {"event_id": record.id, "source": details["source"], "received_on": details["received_on"],
                  "product": details["product"], "lot": details["lot"], "description": details["description"]},
        **context_data,
    }
    return AgentInput(QualityEventRecord(record.id, record.source, EventState.TRIAGE_REVIEW, None, None), data)


def build_maude_triage_input_v2(snapshot_record: Mapping[str, object], context: TriageContextV2) -> AgentInput:
    try:
        event_id = snapshot_record["event"]["event_id"]  # type: ignore[index]
        if not isinstance(event_id, str):
            raise ValueError
        v1_context = TriageContext((), ())
        original = build_triage_input(snapshot_record, v1_context)
        event = original.data["event"]
        if not isinstance(event, dict):
            raise ValueError
        received = date.fromisoformat(event["received_at"])
    except Exception:
        raise TriageInputError("bad_snapshot") from None
    checked_context = _check_context_v2(context, event_id)
    context_data = _context_data_v2(checked_context, received)
    data = {"kind": "maude_report", "event": original.data["event"], "description": original.data["description"],
            "snapshot": original.data["snapshot"], **context_data}
    return AgentInput(QualityEventRecord(event_id, "maude_report", EventState.TRIAGE_REVIEW, None, None), data)


OUTPUT_KEYS_V2 = OUTPUT_KEYS + ("potential_severity", "exposure", "direct_process", "repeat_finding")
TRIAGE_OUTPUT_SCHEMA_V2 = _freeze({
    "type": "object", "additionalProperties": False, "required": list(OUTPUT_KEYS_V2),
    "properties": {
        **schema_as_dict()["properties"],
        "potential_severity": {"type": "integer", "enum": [1, 2, 3, 4, 5]},
        "exposure": {"type": "string", "enum": list(EXPOSURES)},
        "direct_process": {"type": "boolean"},
        "repeat_finding": {"type": "boolean"},
    },
})


def schema_v2_as_dict() -> dict:
    def thaw(value: object) -> object:
        if isinstance(value, Mapping):
            return {key: thaw(item) for key, item in value.items()}
        if isinstance(value, tuple):
            return [thaw(item) for item in value]
        return value
    return thaw(TRIAGE_OUTPUT_SCHEMA_V2)  # type: ignore[return-value]


def counted_severity(potential_severity: int, exposure: str) -> int:
    if type(potential_severity) is not int or not 1 <= potential_severity <= 5 or exposure not in EXPOSURES:
        raise ValueError("invalid potential severity or exposure")
    if exposure != "contained":
        return potential_severity
    return 1 if potential_severity <= 2 else 2


def risk_class_v2(
    severity: int, occurrence: int, direct_process: bool, contained_serious: bool
) -> RiskClass:
    if type(direct_process) is not bool or type(contained_serious) is not bool:
        raise ValueError("invalid risk-class flags")
    result = risk_class_for(severity, occurrence)
    return RiskClass.MEDIUM if result is RiskClass.LOW and (direct_process or contained_serious) else result


def validate_triage_output_v2(output: Mapping[str, object]) -> None:
    def bad() -> None:
        raise TriageOutputError("schema")
    if not isinstance(output, Mapping) or set(output) != set(OUTPUT_KEYS_V2):
        bad()
    try:
        validate_triage_output({key: output[key] for key in OUTPUT_KEYS})
    except TriageOutputError as error:
        if error.code == "schema":
            bad()
    if type(output["potential_severity"]) is not int or not 1 <= output["potential_severity"] <= 5 or output["exposure"] not in EXPOSURES or type(output["direct_process"]) is not bool or type(output["repeat_finding"]) is not bool:
        bad()
    if output["severity"] != counted_severity(output["potential_severity"], output["exposure"]):
        raise TriageOutputError("severity_mismatch")
    if output["risk_class"] != risk_class_v2(
        output["severity"],
        output["occurrence"],
        output["direct_process"],
        output["exposure"] == "contained" and output["potential_severity"] >= 4,
    ).value:
        raise TriageOutputError("risk_class_mismatch")
    if output["risk_class"] == "high" and output["proposal"] in {"correction_only", "no_action"}:
        raise TriageOutputError("high_risk_outcome")
    if output["direct_process"] and output["repeat_finding"] and output["proposal"] in {"correction_only", "no_action"}:
        raise TriageOutputError("direct_repeat_outcome")
    if (output["proposal"] == "duplicate") != (output["duplicate_of"] is not None):
        raise TriageOutputError("duplicate_link")


def check_triage_v2_against_input(output: Mapping[str, object], agent_input: AgentInput) -> None:
    data = agent_input.data
    similar = data["similar_events"]
    event = data["event"]
    assert isinstance(similar, list) and isinstance(event, dict)
    cited = output["similar_event_ids"]
    assert isinstance(cited, list)
    ids = {item["event_id"] for item in similar}
    if any(item not in ids for item in cited):
        raise TriageOutputError("unknown_citation")
    received_field = "received_on" if data["kind"] == "typed_event" else "received_at"
    received = date.fromisoformat(event[received_field])
    cited_events = [item for item in similar if item["event_id"] in cited]
    n = sum(in_window(received, date.fromisoformat(item["received_at"])) for item in cited_events)
    if output["occurrence"] != occurrence_for(1 + n):
        raise TriageOutputError("occurrence_mismatch")
    open_capas = data["open_capas"]
    assert isinstance(open_capas, list)
    if output["duplicate_of"] is not None and output["duplicate_of"] not in {item["capa_id"] for item in open_capas}:
        raise TriageOutputError("unknown_capa")
    source = "maude_report" if data["kind"] == "maude_report" else event["source"]
    if (output["direct_process"] or output["repeat_finding"]) and source != "audit_finding":
        raise TriageOutputError("audit_flag_source")
    if output["repeat_finding"] and not any(item["source"] == "audit_finding" and date.fromisoformat(item["received_at"]) < received for item in cited_events):
        raise TriageOutputError("repeat_not_cited")
