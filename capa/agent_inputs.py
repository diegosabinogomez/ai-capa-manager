"""Build evaluated agent inputs from the stored CAPA state."""

from __future__ import annotations

import json
from datetime import date

from capa.agent_runner import AgentInput
from capa.capa_file import CapaFileError, parse_capa_file
from capa.model import CapaState, EventState, RevisionStatus, Section
from capa.rca import MAX_DRAFT_CAUSES, MAX_HISTORY, RcaViewError, build_rca_input, parse_rca_view
from capa.review import build_review_input
from capa.triage import HistoryEvent, OpenCapa, TriageContextV2, build_typed_triage_input


DEMO_COMPANY = "Calder Infusion Systems (fictitious)"
SUMMARY_CHARS = 300
MAX_SIMILAR = 50
DEMO_PEOPLE = (
    {"id": "U01", "role": "QAM", "title": "Quality assurance manager"},
    {"id": "U02", "role": "SECTION_AUTHOR", "title": "CAPA owner, product engineering"},
    {"id": "U03", "role": "HOQ", "title": "Head of quality"},
    {"id": "U04", "role": "SECTION_AUTHOR", "title": "Operations and supply engineer"},
)


class AgentInputError(ValueError):
    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code)
        self.code = code
        self.detail = detail


def _details(event) -> dict[str, object]:
    return json.loads(event.details)


def _current(capa, section: Section):
    return max((item for item in capa.revisions if item.section is section), key=lambda item: item.number)


def _signed(capa, section: Section):
    return max(
        (item for item in capa.revisions if item.section is section and item.status is RevisionStatus.SIGNED),
        key=lambda item: item.number,
    )


def _content(revision) -> dict[str, object]:
    return json.loads(revision.content)


def _trail_entry(machine, record_id: str, action: str):
    return next(item for item in machine.trail.entries if item.record_id == record_id and item.action == action)


def _opened_on(machine, capa_id: str) -> str:
    return _trail_entry(machine, capa_id, "capa_created").timestamp[:10]


def _problem_for(machine, capa) -> str:
    content = _content(_current(capa, Section.PROBLEM_RISK))
    value = content.get("statement")
    if isinstance(value, str) and value.strip():
        return value[:SUMMARY_CHARS]
    return str(_details(machine.events[capa.event_ids[0]])["description"])[:SUMMARY_CHARS]


def _event_data(machine, event_id: str) -> dict[str, object]:
    return _details(machine.events[event_id])


def triage_input(machine, event_id: str) -> AgentInput:
    event = machine.events.get(event_id)
    if event is None:
        raise AgentInputError("missing_record")
    if event.state is not EventState.TRIAGE_REVIEW:
        raise AgentInputError("wrong_state")
    if event.source == "trend_signal":
        raise AgentInputError("source_not_triaged")
    own = _details(event)
    received = date.fromisoformat(str(own["received_on"]))
    others = []
    for other in machine.events.values():
        if other.id == event.id:
            continue
        values = _details(other)
        other_date = date.fromisoformat(str(values["received_on"]))
        if other_date <= received:
            others.append((other_date, other.id, other, values))
    others.sort(key=lambda item: (item[0], item[1]), reverse=True)
    similar = tuple(
        HistoryEvent(
            other.id, other.source, received_at,
            (str(values["product"]) + ": " + str(values["description"]))[:SUMMARY_CHARS],
        )
        for received_at, _, other, values in others[:MAX_SIMILAR]
    )
    open_capas = []
    for capa in machine.capas.values():
        if capa.state in (CapaState.CLOSED, CapaState.CANCELLED):
            continue
        open_capas.append(OpenCapa(capa.id, date.fromisoformat(_opened_on(machine, capa.id)), capa.risk_class, _problem_for(machine, capa)))
    return build_typed_triage_input(event, TriageContextV2(similar, tuple(open_capas)))


def _causes(capa) -> list[str]:
    content = _content(_current(capa, Section.INVESTIGATION))
    result = []
    for name in ("root_causes", "potential_causes", "hypotheses"):
        for item in content.get(name, []):
            value = item.get("text") if isinstance(item, dict) else None
            if isinstance(value, str) and value.strip():
                result.append(value)
    return result


def draft_causes(machine, capa_id: str) -> list[str]:
    capa = machine.capas.get(capa_id)
    if capa is None:
        raise AgentInputError("missing_record")
    if capa.state is not CapaState.INVESTIGATION:
        raise AgentInputError("wrong_state")
    return _causes(capa)


def _history(machine, capa) -> list[dict[str, object]]:
    values: list[dict[str, object]] = []
    for other in machine.capas.values():
        if other.id == capa.id:
            continue
        cause = None
        investigations = [
            item for item in other.revisions
            if item.section is Section.INVESTIGATION and item.status is RevisionStatus.SIGNED
        ]
        if investigations:
            investigation = max(investigations, key=lambda item: item.number)
            for item in _content(investigation).get("root_causes", []):
                value = item.get("text") if isinstance(item, dict) else None
                if not isinstance(value, str) or not value.strip():
                    continue
                cause = value[:SUMMARY_CHARS]
                break
        values.append({"id": other.id, "kind": "capa", "date": _opened_on(machine, other.id),
                       "product": str(_event_data(machine, other.event_ids[0])["product"]),
                       "problem": _problem_for(machine, other), "cause": cause})
    linked = set(capa.event_ids)
    for event in machine.events.values():
        if event.id in linked or event.source != "complaint":
            continue
        detail = _details(event)
        values.append({"id": event.id, "kind": "complaint", "date": detail["received_on"],
                       "product": detail["product"], "problem": str(detail["description"])[:SUMMARY_CHARS], "cause": None})
    values.sort(key=lambda item: (item["date"], item["id"]), reverse=True)
    return values[:MAX_HISTORY]


def rca_input(machine, capa_id: str) -> AgentInput:
    capa = machine.capas.get(capa_id)
    if capa is None:
        raise AgentInputError("missing_record")
    if capa.state is not CapaState.INVESTIGATION:
        raise AgentInputError("wrong_state")
    first = machine.events[capa.event_ids[0]]
    first_detail = _details(first)
    containment = _content(_signed(capa, Section.CONTAINMENT))
    actions = containment["actions"]
    if actions:
        contained = [
            str(item["description"]) + (" " + item["result"] if isinstance(item.get("result"), str) and item["result"].strip() else "")
            for item in actions
        ]
    else:
        contained = [containment["none_needed_reason"]]
    causes = [{"id": f"DC{number}", "text": text, "source": "author"}
              for number, text in enumerate(_causes(capa)[:MAX_DRAFT_CAUSES], start=1)]
    view = {
        "schema_version": "1", "capa_id": capa.id, "company": DEMO_COMPANY,
        "product": first_detail["product"], "risk_class": capa.risk_class.value,
        "nonconformity": "potential" if first.source == "trend_signal" else "detected",
        "owner": capa.owner_id, "qam": capa.qam_id,
        "events": [{"id": event_id, "source": machine.events[event_id].source,
                    "received_on": _event_data(machine, event_id)["received_on"],
                    "description": _event_data(machine, event_id)["description"]} for event_id in capa.event_ids],
        "problem_statement": _content(_signed(capa, Section.PROBLEM_RISK))["statement"],
        "containment": contained, "draft_causes": causes, "history": _history(machine, capa),
    }
    try:
        return build_rca_input(parse_rca_view(view))
    except RcaViewError as error:
        raise AgentInputError("bad_view", error.code) from None


def _section_value(capa, section: Section) -> dict[str, object]:
    revision = _current(capa, section)
    if revision.status is not RevisionStatus.SIGNED:
        meta = {"revision": revision.number, "author": None, "approver": None, "approved_on": None}
    else:
        authored = next(item for item in revision.signatures if item.meaning.value == "authored")
        approved = next(item for item in revision.signatures if item.meaning.value == "approved")
        meta = {"revision": revision.number, "author": authored.signer_id, "approver": approved.signer_id,
                "approved_on": approved.timestamp.date().isoformat()}
    return {"meta": meta, "content": _content(revision)}


def review_input(machine, capa_id: str) -> AgentInput:
    capa = machine.capas.get(capa_id)
    if capa is None:
        raise AgentInputError("missing_record")
    if capa.state is not CapaState.CLOSURE_REVIEW:
        raise AgentInputError("wrong_state")
    event = machine.events[capa.event_ids[0]]
    scores = machine.triage_scores.get(event.id)
    if scores is None or scores.rules != "0.14" or scores.counted_severity is None or scores.occurrence is None:
        raise AgentInputError("no_triage_scores")
    triage = _trail_entry(machine, event.id, "triage_open_capa")
    params = dict(triage.params)
    detail = _details(event)
    value = {
        "schema_version": "1", "capa_id": capa.id, "company": DEMO_COMPANY, "product": detail["product"],
        "risk_class": capa.risk_class.value, "state": "CLOSURE_REVIEW", "opened_on": _opened_on(machine, capa.id),
        "owner": capa.owner_id, "qam": capa.qam_id, "people": list(DEMO_PEOPLE),
        "events": [{"id": event_id, "source": machine.events[event_id].source,
                    "received_on": _event_data(machine, event_id)["received_on"],
                    "description": _event_data(machine, event_id)["description"],
                    "complaint_record": None, "mdr_record": None, "nc_record": None} for event_id in capa.event_ids],
        "triage": {"severity": scores.counted_severity, "occurrence": scores.occurrence,
                   "risk_class": params["risk_class"], "decision": "capa", "rationale": params["rationale"],
                   "containment_decision": None, "signed_by": triage.signatures[0].signer_id,
                   "signed_on": triage.timestamp[:10]},
        "sections": {section.value: _section_value(capa, section) for section in Section},
        "extensions": [], "communication": None,
    }
    try:
        return build_review_input(parse_capa_file(value))
    except CapaFileError as error:
        raise AgentInputError("bad_capa_file", error.code) from None
