"""Pure conversions between CAPA section content and form values."""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping

from capa import capa_file
from capa.capa_file import CapaFileError
from capa.model import Section


class FormError(ValueError):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


def _table(fields: Mapping[str, object]) -> tuple[str, Mapping[str, object]]:
    return ("table", fields)


def _object(fields: Mapping[str, object], nullable: bool) -> tuple[str, Mapping[str, object], bool]:
    return ("object", fields, nullable)


FIELDS: Mapping[str, Mapping[str, object]] = {
    "problem_risk": {
        "statement": "text", "severity": "int15", "occurrence": "int15", "risk_change_reason": "ntext",
    },
    "containment": {
        "actions": _table({"id": "text", "description": "text", "owner": "person", "done_on": "date", "result": "ntext"}),
        "none_needed_reason": "ntext", "evidence": "texts",
    },
    "investigation": {
        "method": ("choice", ("5_whys", "ishikawa", "both")),
        "hypotheses": _table({"id": "text", "text": "text", "verification": "ntext", "outcome": ("choice", ("confirmed", "ruled_out", "open")), "evidence": "texts"}),
        "root_causes": _table({"id": "text", "text": "text", "evidence": "texts"}),
        "potential_causes": _table({"id": "text", "text": "text", "evidence": "texts"}),
        "scope_extension": _table({"item": "text", "affected": "yesno", "evidence": "texts"}),
        "root_cause_not_found": _object({"steps": "text", "probable_cause_ids": "texts", "approved_by": "person"}, True),
    },
    "action_plan": {
        "actions": _table({
            "id": "text", "type": ("choice", ("correction", "corrective", "preventive")), "description": "text", "owner": "person", "due_on": "date", "cause_ids": "texts",
            "impact": _object({"adverse": "yesno", "reason": "ntext", "evidence": "texts"}, True),
            "change_type": ("choice", ("none", "design", "process", "labeling", "document")),
            "change_request": _object({"ref": "text", "status": ("choice", ("submitted", "approved", "rejected")), "vv_result": "ntext"}, True),
            "field_action": _object({"ref": "text", "part806_decision": "ntext"}, True), "check_ids": "texts",
        }),
        "cause_dispositions": _table({"cause_id": "text", "disposition": ("choice", ("addressed", "no_action")), "reason": "ntext"}),
        "risk_file_update": _object({"needed": "yesno", "reason": "ntext", "record": "ntext"}, False),
    },
    "implementation": {"actions": _table({"action_id": "text", "status": ("choice", ("done", "open", "replaced")), "completed_on": "date", "evidence": "texts"})},
    "effectiveness": {"checks": _table({"id": "text", "action_ids": "texts", "metric": "ntext", "baseline": "ntext", "target": "ntext", "data_source": "ntext", "window_start": "date", "window_end": "date", "result": ("choice", ("pass", "fail", "inconclusive")), "data": "ntext", "decided_on": "date"})},
}

SECTION_CHECKS: Mapping[str, Callable] = {
    "problem_risk": capa_file._problem, "containment": capa_file._containment,
    "investigation": capa_file.parse_investigation, "action_plan": capa_file._action_plan,
    "implementation": capa_file._implementation, "effectiveness": capa_file._effectiveness,
}


def _nan(value: object) -> bool:
    return type(value) is float and math.isnan(value)


def _bad(key: str) -> None:
    raise FormError("bad_form", key)


def _empty(kind: object) -> object:
    if isinstance(kind, str):
        return "" if kind in {"text", "ntext", "date", "texts"} else None
    if kind[0] == "choice":
        return None
    if kind[0] == "table":
        return []
    return {child: _empty(child_kind) for child, child_kind in kind[1].items()}


def _content_to_form(fields: Mapping[str, object], content: Mapping[str, object]) -> dict:
    result: dict = {}
    for name, kind in fields.items():
        value = content[name]
        if isinstance(kind, str):
            if kind in {"ntext", "date"}:
                result[name] = "" if value is None else value
            elif kind == "texts":
                result[name] = "\n".join(value)
            else:
                result[name] = value
        elif kind[0] == "choice":
            result[name] = value
        elif kind[0] == "table":
            result[name] = [_content_to_form(kind[1], row) for row in value]
        else:
            nested = value if value is not None else {child: _content_empty(child_kind) for child, child_kind in kind[1].items()}
            for child, child_value in _content_to_form(kind[1], nested).items():
                result[f"{name}.{child}"] = child_value
    return result


def _content_empty(kind: object) -> object:
    if isinstance(kind, str):
        return [] if kind == "texts" else ("" if kind == "text" else None)
    if kind[0] == "choice":
        return None
    if kind[0] == "table":
        return []
    return {name: _content_empty(child) for name, child in kind[1].items()}


def content_to_form(section: Section, content: Mapping) -> dict:
    return _content_to_form(FIELDS[section.value], content)


def _value(kind: object, value: object, key: str) -> object:
    if _nan(value):
        value = "" if isinstance(kind, str) and kind in {"text", "ntext", "date", "texts"} else None
    if isinstance(kind, str):
        if kind in {"text", "ntext", "date"}:
            if value is None:
                value = ""
            if not isinstance(value, str):
                _bad(key)
            return value if kind == "text" else (None if value == "" else value)
        if kind == "texts":
            if value is None:
                value = ""
            if not isinstance(value, str):
                _bad(key)
            return [line.strip() for line in value.split("\n") if line.strip()]
        if kind == "int15":
            if value is None:
                return None
            if type(value) is float and value.is_integer():
                value = int(value)
            if type(value) is not int or not 1 <= value <= 5:
                _bad(key)
            return value
        if kind == "yesno":
            if value is None or type(value) is bool:
                return value
            _bad(key)
        if kind == "person":
            if value is None or isinstance(value, str):
                return value
            _bad(key)
    if kind[0] == "choice":
        if value is None or isinstance(value, str) and value in kind[1]:
            return value
        _bad(key)
    if kind[0] == "table":
        if not isinstance(value, list):
            _bad(key)
        rows = []
        for row in value:
            if not isinstance(row, Mapping):
                _bad(key)
            rows.append(_form_to_content(kind[1], row))
        return rows
    raise AssertionError("unknown form kind")


def _form_to_content(fields: Mapping[str, object], form: Mapping) -> dict:
    result: dict = {}
    for name, kind in fields.items():
        if isinstance(kind, tuple) and kind[0] == "object":
            nested_form = {child: form.get(f"{name}.{child}") for child in kind[1]}
            nested = _form_to_content(kind[1], nested_form)
            if kind[2] and all(value in (None, "", []) for value in nested.values()):
                result[name] = None
            else:
                result[name] = nested
        else:
            result[name] = _value(kind, form.get(name), name)
    return result


def form_to_content(section: Section, form: Mapping) -> dict:
    return _form_to_content(FIELDS[section.value], form)


def empty_content(section: Section) -> dict:
    fields = FIELDS[section.value]
    empty_form: dict = {}
    for name, kind in fields.items():
        if isinstance(kind, tuple) and kind[0] == "object":
            empty_form.update({f"{name}.{child}": _empty(child_kind) for child, child_kind in kind[1].items()})
        else:
            empty_form[name] = _empty(kind)
    return form_to_content(section, empty_form)


def check_content(section: Section, content: Mapping, people: set[str]) -> None:
    try:
        check = SECTION_CHECKS[section.value]
        if section.value in {"containment", "investigation", "action_plan"}:
            check(content, people)
        else:
            check(content)
    except CapaFileError as error:
        raise FormError("invalid_content", error.code) from None
