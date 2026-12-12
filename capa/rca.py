"""RCA investigation views and proposal validation."""

from __future__ import annotations

import copy
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date

from capa.agent_runner import AgentInput
from capa.capa_file import canonical_json
from capa.model import CapaRecord, CapaState, RiskClass

RCA_AGENT = "rca"
VIEW_SCHEMA_VERSION = "1"
METHODS = ("5_whys", "ishikawa", "both")
ISHIKAWA_CATEGORIES = ("people", "method", "machine", "material", "measurement", "environment")
VERIFICATION_KINDS = ("test", "record", "measurement", "observation")
SYMPTOM_CATEGORIES = ("human_error", "training", "supplier", "unknown", "restates_problem")
OUTPUT_KEYS = ("method", "why_chain", "hypotheses", "symptom_flags", "summary", "untrusted_text_flag")
HYPOTHESIS_KEYS = ("id", "text", "category", "basis_ids", "verification")
VERIFICATION_KEYS = ("kind", "how")
FLAG_KEYS = ("cause_id", "category", "finding", "next_question")
MIN_HYPOTHESES = 2
MAX_HYPOTHESES = 10
MAX_WHYS = 7
MAX_TEXT_CHARS = 1000
MAX_SUMMARY_CHARS = 2000
MAX_FLAGS = 10
NONCONFORMITY = ("detected", "potential")
EVENT_SOURCES = ("complaint", "ncr", "audit_finding", "maude_report", "trend_signal")
CAUSE_SOURCES = ("event", "author", "contributor")
HISTORY_KINDS = ("capa", "complaint")
MAX_EVENTS = 20
MAX_CONTAINMENT = 20
MAX_DRAFT_CAUSES = 10
MAX_HISTORY = 15
MAX_VIEW_TEXT_CHARS = 4000
MAX_VIEW_CHARS = 40000


class RcaViewError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class RcaView:
    capa_id: str
    risk_class: RiskClass
    nonconformity: str
    _value: dict[str, object]

    def json(self) -> dict:
        return copy.deepcopy(self._value)


def _view_error(code: str) -> None:
    raise RcaViewError(code)


def _view_text(value: object) -> None:
    if not isinstance(value, str):
        _view_error("bad_shape")
    if not value.strip() or len(value) > MAX_VIEW_TEXT_CHARS:
        _view_error("bad_value")


def _view_date(value: object) -> None:
    if not isinstance(value, str):
        _view_error("bad_shape")
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) is None:
        _view_error("bad_value")
    try:
        date.fromisoformat(value)
    except ValueError:
        _view_error("bad_value")


def parse_rca_view(obj: object) -> RcaView:
    try:
        return _parse_rca_view(obj)
    except RcaViewError:
        raise
    except Exception:
        _view_error("bad_shape")


def _parse_rca_view(obj: object) -> RcaView:
    try:
        value = copy.deepcopy(obj)
    except Exception:
        _view_error("bad_shape")
    top_keys = {"schema_version", "capa_id", "company", "product", "risk_class", "nonconformity", "owner", "qam", "events", "problem_statement", "containment", "draft_causes", "history"}
    if not isinstance(value, dict) or set(value) != top_keys:
        _view_error("bad_shape")
    for name in ("schema_version", "capa_id", "company", "product", "risk_class", "nonconformity", "owner", "qam", "problem_statement"):
        if not isinstance(value[name], str):
            _view_error("bad_shape")
    for name in ("events", "containment", "draft_causes", "history"):
        if not isinstance(value[name], list):
            _view_error("bad_shape")
    events = value["events"]
    causes = value["draft_causes"]
    history = value["history"]
    for event in events:
        if not isinstance(event, dict) or set(event) != {"id", "source", "received_on", "description"} or not all(isinstance(event[k], str) for k in event):
            _view_error("bad_shape")
    for cause in causes:
        if not isinstance(cause, dict) or set(cause) != {"id", "text", "source"} or not all(isinstance(cause[k], str) for k in cause):
            _view_error("bad_shape")
    for entry in history:
        if not isinstance(entry, dict) or set(entry) != {"id", "kind", "date", "product", "problem", "cause"}:
            _view_error("bad_shape")
        if any(not isinstance(entry[k], str) for k in ("id", "kind", "date", "product", "problem")) or (entry["cause"] is not None and not isinstance(entry["cause"], str)):
            _view_error("bad_shape")
    if value["schema_version"] != VIEW_SCHEMA_VERSION or re.fullmatch(r"CAPA-[0-9]{4}", value["capa_id"]) is None:
        _view_error("bad_value")
    if value["risk_class"] not in ("high", "medium", "low") or value["nonconformity"] not in NONCONFORMITY:
        _view_error("bad_value")
    if re.fullmatch(r"U[0-9]{2}", value["owner"]) is None or re.fullmatch(r"U[0-9]{2}", value["qam"]) is None or value["owner"] == value["qam"]:
        _view_error("bad_value")
    if not 1 <= len(events) <= MAX_EVENTS or len(value["containment"]) > MAX_CONTAINMENT or len(causes) > MAX_DRAFT_CAUSES or len(history) > MAX_HISTORY:
        _view_error("bad_value")
    for name in ("company", "product", "problem_statement"):
        _view_text(value[name])
    for item in value["containment"]:
        _view_text(item)
    for event in events:
        if re.fullmatch(r"QE-[0-9]{4}", event["id"]) is None or event["source"] not in EVENT_SOURCES:
            _view_error("bad_value")
        _view_date(event["received_on"]); _view_text(event["description"])
    for cause in causes:
        if re.fullmatch(r"DC[0-9]{1,2}", cause["id"]) is None or cause["source"] not in CAUSE_SOURCES:
            _view_error("bad_value")
        _view_text(cause["text"])
    for entry in history:
        if entry["kind"] not in HISTORY_KINDS:
            _view_error("bad_value")
        if (entry["kind"] == "capa" and re.fullmatch(r"CAPA-[0-9]{4}", entry["id"]) is None) or (entry["kind"] == "complaint" and re.fullmatch(r"QE-[0-9]{4}", entry["id"]) is None):
            _view_error("bad_value")
        _view_date(entry["date"])
        for name in ("product", "problem"):
            _view_text(entry[name])
        if entry["cause"] is not None:
            _view_text(entry["cause"])
    ids = [item["id"] for item in events] + [item["id"] for item in causes] + [item["id"] for item in history]
    if len(ids) != len(set(ids)) or value["capa_id"] in {item["id"] for item in history}:
        _view_error("duplicate_id")
    try:
        if len(canonical_json(value)) > MAX_VIEW_CHARS:
            _view_error("too_large")
    except RcaViewError:
        raise
    except Exception:
        _view_error("bad_shape")
    return RcaView(value["capa_id"], RiskClass(value["risk_class"]), value["nonconformity"], value)


def build_rca_input(view: RcaView) -> AgentInput:
    if not isinstance(view, RcaView):
        raise ValueError("view must be an RcaView")
    value = view.json()
    record = CapaRecord(view.capa_id, CapaState.INVESTIGATION, view.risk_class, value["qam"], value["owner"], tuple(event["id"] for event in value["events"]), (), (), None)
    return AgentInput(record, {"rca_view": value})


def rca_output_schema() -> dict:
    return {"type": "object", "additionalProperties": False, "required": list(OUTPUT_KEYS), "properties": {
        "method": {"type": "string", "enum": list(METHODS)},
        "why_chain": {"type": "array", "items": {"type": "string"}},
        "hypotheses": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": list(HYPOTHESIS_KEYS), "properties": {
            "id": {"type": "string"}, "text": {"type": "string"}, "category": {"type": "string", "enum": list(ISHIKAWA_CATEGORIES)}, "basis_ids": {"type": "array", "items": {"type": "string"}},
            "verification": {"type": "object", "additionalProperties": False, "required": list(VERIFICATION_KEYS), "properties": {"kind": {"type": "string", "enum": list(VERIFICATION_KINDS)}, "how": {"type": "string"}}},
        }}},
        "symptom_flags": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": list(FLAG_KEYS), "properties": {"cause_id": {"type": "string"}, "category": {"type": "string", "enum": list(SYMPTOM_CATEGORIES)}, "finding": {"type": "string"}, "next_question": {"type": "string"}}}},
        "summary": {"type": "string"}, "untrusted_text_flag": {"type": "boolean"},
    }}


class RcaOutputError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _ok_text(value: object, maximum: int) -> bool:
    return isinstance(value, str) and bool(value.strip()) and len(value) <= maximum


def _schema_ok(output: object) -> bool:
    try:
        if not isinstance(output, Mapping) or set(output) != set(OUTPUT_KEYS) or not isinstance(output["method"], str) or output["method"] not in METHODS:
            return False
        whys = output["why_chain"]
        if not isinstance(whys, list) or len(whys) > MAX_WHYS or any(not _ok_text(item, MAX_TEXT_CHARS) for item in whys): return False
        hypotheses = output["hypotheses"]
        if not isinstance(hypotheses, list) or not MIN_HYPOTHESES <= len(hypotheses) <= MAX_HYPOTHESES: return False
        for hypothesis in hypotheses:
            if not isinstance(hypothesis, Mapping) or set(hypothesis) != set(HYPOTHESIS_KEYS): return False
            if not isinstance(hypothesis["id"], str) or re.fullmatch(r"H[0-9]{1,2}", hypothesis["id"]) is None or not _ok_text(hypothesis["text"], MAX_TEXT_CHARS) or not isinstance(hypothesis["category"], str) or hypothesis["category"] not in ISHIKAWA_CATEGORIES: return False
            basis = hypothesis["basis_ids"]
            if not isinstance(basis, list) or not basis or any(not isinstance(item, str) for item in basis): return False
            verification = hypothesis["verification"]
            if not isinstance(verification, Mapping) or set(verification) != set(VERIFICATION_KEYS) or not isinstance(verification["kind"], str) or verification["kind"] not in VERIFICATION_KINDS or not _ok_text(verification["how"], MAX_TEXT_CHARS): return False
        flags = output["symptom_flags"]
        if not isinstance(flags, list) or len(flags) > MAX_FLAGS: return False
        for flag in flags:
            if not isinstance(flag, Mapping) or set(flag) != set(FLAG_KEYS) or not isinstance(flag["cause_id"], str) or not isinstance(flag["category"], str) or flag["category"] not in SYMPTOM_CATEGORIES or not _ok_text(flag["finding"], MAX_TEXT_CHARS) or not _ok_text(flag["next_question"], MAX_TEXT_CHARS): return False
        return _ok_text(output["summary"], MAX_SUMMARY_CHARS) and type(output["untrusted_text_flag"]) is bool
    except Exception:
        return False


def validate_rca_output(output: object) -> None:
    if not _schema_ok(output):
        raise RcaOutputError("schema")


def check_rca_output(output: object, view: RcaView) -> None:
    try:
        validate_rca_output(output)
        if not isinstance(view, RcaView):
            raise ValueError
        assert isinstance(output, Mapping)
        if (not output["why_chain"] and output["method"] in ("5_whys", "both")) or (output["why_chain"] and output["method"] == "ishikawa"):
            raise RcaOutputError("method_mismatch")
        hypotheses = output["hypotheses"]
        assert isinstance(hypotheses, list)
        if len({item["id"] for item in hypotheses}) != len(hypotheses) or any(len(item["basis_ids"]) != len(set(item["basis_ids"])) for item in hypotheses):
            raise RcaOutputError("duplicate_id")
        data = view.json(); known = {item["id"] for item in data["events"] + data["draft_causes"] + data["history"]}
        if any(item not in known for hypothesis in hypotheses for item in hypothesis["basis_ids"]):
            raise RcaOutputError("unknown_basis")
        flags = output["symptom_flags"]; assert isinstance(flags, list)
        causes = {item["id"] for item in data["draft_causes"]}
        if any(flag["cause_id"] not in causes for flag in flags): raise RcaOutputError("unknown_cause")
        values = [flag["cause_id"] for flag in flags]
        if len(values) != len(set(values)): raise RcaOutputError("duplicate_flag")
    except RcaOutputError:
        raise
    except Exception:
        raise RcaOutputError("schema") from None


def check_rca_against_input(output: Mapping[str, object], agent_input: AgentInput) -> None:
    check_rca_output(output, parse_rca_view(agent_input.data["rca_view"]))
