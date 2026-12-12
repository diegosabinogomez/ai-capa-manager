"""Schema v1 for the CAPA review view."""

from __future__ import annotations

import copy
from dataclasses import dataclass
from datetime import date
import json
import re

from capa.model import RiskClass


SCHEMA_VERSION = "1"
_SECTIONS = ("problem_risk", "containment", "investigation", "action_plan", "implementation", "effectiveness")


class CapaFileError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def canonical_json(obj: object) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


@dataclass(frozen=True)
class CapaFile:
    capa_id: str
    risk_class: RiskClass
    _value: dict[str, object]

    def json(self) -> dict:
        return copy.deepcopy(self._value)


def _fail(code: str) -> None:
    raise CapaFileError(code)


def _obj(value: object, keys: set[str]) -> dict[str, object]:
    if not isinstance(value, dict) or set(value) != keys:
        _fail("bad_shape")
    return value


def _list(value: object, minimum: int = 0) -> list[object]:
    if not isinstance(value, list):
        _fail("bad_shape")
    if len(value) < minimum or len(value) > 50:
        _fail("bad_value")
    return value


def _text(value: object) -> str:
    if not isinstance(value, str):
        _fail("bad_shape")
    if not value.strip() or len(value) > 4000:
        _fail("bad_value")
    return value


def _nullable_text(value: object) -> None:
    if value is not None:
        _text(value)


def _integer(value: object, low: int, high: int) -> None:
    if not isinstance(value, int) or isinstance(value, bool):
        _fail("bad_shape")
    if not low <= value <= high:
        _fail("bad_value")


def _bool(value: object, nullable: bool = False) -> None:
    if nullable and value is None:
        return
    if not isinstance(value, bool):
        _fail("bad_shape")


def _date(value: object) -> None:
    if not isinstance(value, str):
        _fail("bad_shape")
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) is None:
        _fail("bad_value")
    try:
        date.fromisoformat(value)
    except ValueError:
        _fail("bad_value")


def _id(value: object, pattern: str) -> str:
    value = _text(value)
    if re.fullmatch(pattern, value) is None:
        _fail("bad_value")
    return value


def _choice(value: object, choices: set[str], nullable: bool = False) -> None:
    if nullable and value is None:
        return
    if not isinstance(value, str):
        _fail("bad_shape")
    if value not in choices:
        _fail("bad_value")


def _texts(value: object) -> None:
    for item in _list(value):
        _text(item)


def _person(value: object, people: set[str], nullable: bool = False) -> None:
    if nullable and value is None:
        return
    value = _text(value)
    if value not in people:
        _fail("unknown_person")


def _unique(values: list[str]) -> None:
    if len(values) != len(set(values)):
        _fail("duplicate_id")


def _meta(value: object, people: set[str]) -> None:
    item = _obj(value, {"revision", "author", "approver", "approved_on"})
    _integer(item["revision"], 1, 99)
    _person(item["author"], people, True)
    _person(item["approver"], people, True)
    if item["approved_on"] is not None:
        _date(item["approved_on"])


def _problem(value: object) -> None:
    item = _obj(value, {"statement", "severity", "occurrence", "risk_change_reason"})
    _text(item["statement"])
    for field in ("severity", "occurrence"):
        if item[field] is not None:
            _integer(item[field], 1, 5)
    _nullable_text(item["risk_change_reason"])


def _containment(value: object, people: set[str]) -> None:
    item = _obj(value, {"actions", "none_needed_reason", "evidence"})
    ids: list[str] = []
    for action in _list(item["actions"]):
        action = _obj(action, {"id", "description", "owner", "done_on", "result"})
        ids.append(_id(action["id"], r"C[0-9]{1,2}"))
        _text(action["description"]); _person(action["owner"], people, True)
        if action["done_on"] is not None: _date(action["done_on"])
        _nullable_text(action["result"])
    _unique(ids); _nullable_text(item["none_needed_reason"]); _texts(item["evidence"])


def parse_investigation(value: object, people: set[str]) -> None:
    item = _obj(value, {"method", "hypotheses", "root_causes", "potential_causes", "scope_extension", "root_cause_not_found"})
    _choice(item["method"], {"5_whys", "ishikawa", "both"}, True)
    for field, pattern, keys in (
        ("hypotheses", r"H[0-9]{1,2}", {"id", "text", "verification", "outcome", "evidence"}),
        ("root_causes", r"RC[0-9]{1,2}", {"id", "text", "evidence"}),
        ("potential_causes", r"PC[0-9]{1,2}", {"id", "text", "evidence"}),
    ):
        ids: list[str] = []
        for entry in _list(item[field]):
            entry = _obj(entry, keys); ids.append(_id(entry["id"], pattern)); _text(entry["text"]); _texts(entry["evidence"])
            if field == "hypotheses":
                _nullable_text(entry["verification"]); _choice(entry["outcome"], {"confirmed", "ruled_out", "open"}, True)
        _unique(ids)
    for entry in _list(item["scope_extension"]):
        entry = _obj(entry, {"item", "affected", "evidence"}); _text(entry["item"]); _bool(entry["affected"], True); _texts(entry["evidence"])
    if item["root_cause_not_found"] is not None:
        entry = _obj(item["root_cause_not_found"], {"steps", "probable_cause_ids", "approved_by"})
        _text(entry["steps"]); _texts(entry["probable_cause_ids"]); _person(entry["approved_by"], people, True)


def _action_plan(value: object, people: set[str]) -> None:
    item = _obj(value, {"actions", "cause_dispositions", "risk_file_update"})
    ids: list[str] = []
    for action in _list(item["actions"]):
        action = _obj(action, {"id", "type", "description", "owner", "due_on", "cause_ids", "impact", "change_type", "change_request", "field_action", "check_ids"})
        ids.append(_id(action["id"], r"A[0-9]{1,2}")); _choice(action["type"], {"correction", "corrective", "preventive"}); _text(action["description"])
        _person(action["owner"], people, True)
        if action["due_on"] is not None: _date(action["due_on"])
        _texts(action["cause_ids"]); _choice(action["change_type"], {"none", "design", "process", "labeling", "document"}, True); _texts(action["check_ids"])
        if action["impact"] is not None:
            impact = _obj(action["impact"], {"adverse", "reason", "evidence"}); _bool(impact["adverse"], True); _nullable_text(impact["reason"]); _texts(impact["evidence"])
        if action["change_request"] is not None:
            change = _obj(action["change_request"], {"ref", "status", "vv_result"}); _text(change["ref"]); _choice(change["status"], {"submitted", "approved", "rejected"}, True); _nullable_text(change["vv_result"])
        if action["field_action"] is not None:
            field = _obj(action["field_action"], {"ref", "part806_decision"}); _text(field["ref"]); _nullable_text(field["part806_decision"])
    _unique(ids)
    for entry in _list(item["cause_dispositions"]):
        entry = _obj(entry, {"cause_id", "disposition", "reason"}); _text(entry["cause_id"]); _choice(entry["disposition"], {"addressed", "no_action"}); _nullable_text(entry["reason"])
    risk = _obj(item["risk_file_update"], {"needed", "reason", "record"}); _bool(risk["needed"], True); _nullable_text(risk["reason"]); _nullable_text(risk["record"])


def _implementation(value: object) -> None:
    item = _obj(value, {"actions"})
    for action in _list(item["actions"]):
        action = _obj(action, {"action_id", "status", "completed_on", "evidence"}); _text(action["action_id"]); _choice(action["status"], {"done", "open", "replaced"})
        if action["completed_on"] is not None: _date(action["completed_on"])
        _texts(action["evidence"])


def _effectiveness(value: object) -> None:
    item = _obj(value, {"checks"}); ids: list[str] = []
    for check in _list(item["checks"]):
        check = _obj(check, {"id", "action_ids", "metric", "baseline", "target", "data_source", "window_start", "window_end", "result", "data", "decided_on"})
        ids.append(_id(check["id"], r"E[0-9]{1,2}")); _texts(check["action_ids"])
        for field in ("metric", "baseline", "target", "data_source", "data"): _nullable_text(check[field])
        for field in ("window_start", "window_end", "decided_on"):
            if check[field] is not None: _date(check[field])
        _choice(check["result"], {"pass", "fail", "inconclusive"}, True)
    _unique(ids)


def check_section(section: str, value: object, people: set[str]) -> None:
    if section == "problem_risk":
        _problem(value)
    elif section == "containment":
        _containment(value, people)
    elif section == "investigation":
        parse_investigation(value, people)
    elif section == "action_plan":
        _action_plan(value, people)
    elif section == "implementation":
        _implementation(value)
    elif section == "effectiveness":
        _effectiveness(value)
    else:
        _fail("bad_value")


def section_filled(value: object) -> bool:
    if isinstance(value, (bool, int)):
        return True
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, list):
        return any(section_filled(item) for item in value)
    if isinstance(value, dict):
        return any(section_filled(item) for item in value.values())
    return False


def parse_capa_file(obj: object) -> CapaFile:
    value = copy.deepcopy(obj)
    top = _obj(value, {"schema_version", "capa_id", "company", "product", "risk_class", "state", "opened_on", "owner", "qam", "people", "events", "triage", "sections", "extensions", "communication"})
    if not isinstance(top["schema_version"], str): _fail("bad_shape")
    if top["schema_version"] != SCHEMA_VERSION: _fail("bad_value")
    capa_id = _id(top["capa_id"], r"CAPA-[0-9]{4}"); _text(top["company"]); _text(top["product"])
    _choice(top["risk_class"], {"high", "medium", "low"}); risk = RiskClass(top["risk_class"])
    _choice(top["state"], {"CLOSURE_REVIEW"}); _date(top["opened_on"])
    people: set[str] = set(); ids: list[str] = []
    for person in _list(top["people"], 1):
        person = _obj(person, {"id", "role", "title"}); ident = _id(person["id"], r"U[0-9]{2}"); ids.append(ident); people.add(ident); _choice(person["role"], {"QAM", "HOQ", "SECTION_AUTHOR"}); _text(person["title"])
    _unique(ids); _person(top["owner"], people); _person(top["qam"], people)
    event_ids: list[str] = []
    for event in _list(top["events"], 1):
        event = _obj(event, {"id", "source", "received_on", "description", "complaint_record", "mdr_record", "nc_record"}); event_ids.append(_id(event["id"], r"QE-[0-9]{4}")); _choice(event["source"], {"complaint", "ncr", "audit_finding", "maude_report", "trend_signal"}); _date(event["received_on"]); _text(event["description"])
        for field in ("complaint_record", "mdr_record", "nc_record"): _nullable_text(event[field])
    _unique(event_ids)
    triage = _obj(top["triage"], {"severity", "occurrence", "risk_class", "decision", "rationale", "containment_decision", "signed_by", "signed_on"})
    _integer(triage["severity"], 1, 5); _integer(triage["occurrence"], 1, 5); _choice(triage["risk_class"], {"high", "medium", "low"}); _choice(triage["decision"], {"capa"}); _text(triage["rationale"]); _nullable_text(triage["containment_decision"]); _person(triage["signed_by"], people, True)
    if triage["signed_on"] is not None: _date(triage["signed_on"])
    sections = _obj(top["sections"], set(_SECTIONS))
    parsers = {"problem_risk": lambda x: _problem(x), "containment": lambda x: _containment(x, people), "investigation": lambda x: parse_investigation(x, people), "action_plan": lambda x: _action_plan(x, people), "implementation": _implementation, "effectiveness": _effectiveness}
    for name in _SECTIONS:
        section = _obj(sections[name], {"meta", "content"}); _meta(section["meta"], people); parsers[name](section["content"])
    for extension in _list(top["extensions"]):
        extension = _obj(extension, {"section", "reason", "approved_by", "new_due_on"}); _choice(extension["section"], set(_SECTIONS)); _text(extension["reason"]); _person(extension["approved_by"], people); _date(extension["new_due_on"])
    if top["communication"] is not None:
        communication = _obj(top["communication"], {"informed", "informed_on"}); _texts(communication["informed"])
        if communication["informed_on"] is not None: _date(communication["informed_on"])
    try:
        if len(canonical_json(value)) > 60000: _fail("too_large")
    except TypeError:
        _fail("bad_shape")
    return CapaFile(capa_id, risk, value)
