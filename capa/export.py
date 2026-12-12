"""Read-only CAPA file exports in JSON and readable HTML."""

from __future__ import annotations

from dataclasses import dataclass
import html
import json

from capa.model import Section
from capa.state_machine import StateMachine


EXPORT_VERSION = "1"

HTML_STYLE = """body { font-family: sans-serif; margin: 2rem; }
table { border-collapse: collapse; margin: 1rem 0; width: 100%; }
th, td { border: 1px solid #999; padding: 0.35rem; text-align: left; vertical-align: top; }
pre { white-space: pre-wrap; }
.notice { font-style: italic; }"""

_SECTION_TITLES = {
    Section.PROBLEM_RISK.value: "Problem and risk",
    Section.CONTAINMENT.value: "Containment",
    Section.INVESTIGATION.value: "Investigation",
    Section.ACTION_PLAN.value: "Action plan",
    Section.IMPLEMENTATION.value: "Implementation",
    Section.EFFECTIVENESS.value: "Effectiveness",
}
_SIGNATURE_FIELDS = ("signer_id", "role", "meaning", "timestamp", "comment", "record_hash")
_SIGNATURE_HEADERS = ("Signer", "Role", "Meaning", "Time", "Comment", "Signed record hash")


class ExportError(ValueError):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class CapaExport:
    capa_id: str
    json_text: str
    html: str


def shown(value: object) -> str:
    """Return a package value by the export page's single display rule."""
    if isinstance(value, str):
        return value
    if value is None:
        return "—"
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _escaped(value: object) -> str:
    return html.escape(shown(value), quote=True)


def _signature(signature: object) -> dict[str, str]:
    return {
        "signer_id": signature.signer_id,  # type: ignore[union-attr]
        "role": signature.role.value,  # type: ignore[union-attr]
        "meaning": signature.meaning.value,  # type: ignore[union-attr]
        "timestamp": signature.timestamp.isoformat(),  # type: ignore[union-attr]
        "comment": signature.comment,  # type: ignore[union-attr]
        "record_hash": signature.record_hash,  # type: ignore[union-attr]
    }


def _package(machine: StateMachine, capa_id: str, exported_at: str) -> dict[str, object]:
    capa = machine.capas[capa_id]
    events = [event for event in machine.events.values() if event.capa_id == capa_id]
    event_ids = {event.id for event in events}
    sections = []
    for section in Section:
        revisions = sorted(
            (revision for revision in capa.revisions if revision.section == section),
            key=lambda revision: revision.number,
        )
        current_revision = revisions[-1].number
        sections.append({
            "section": section.value,
            "current_revision": current_revision,
            "revisions": [{
                "number": revision.number,
                "supersedes": revision.supersedes,
                "status": revision.status.value,
                "author_id": revision.author_id,
                "current": revision.number == current_revision,
                "content": json.loads(revision.content),
                "signatures": [_signature(signature) for signature in revision.signatures],
            } for revision in revisions],
        })
    trail = [{
        "seq": entry.seq,
        "timestamp": entry.timestamp,
        "actor_id": entry.actor_id,
        "actor_kind": entry.actor_kind,
        "record_kind": entry.record_kind,
        "record_id": entry.record_id,
        "action": entry.action,
        "before_state": entry.before_state,
        "after_state": entry.after_state,
        "reason": entry.reason,
        "params": [[key, value] for key, value in entry.params],
        "signatures": [_signature(signature) for signature in entry.signatures],
        "revisions_opened": [[section.value, number] for section, number in entry.revisions_opened],
        "model_id": entry.model_id,
        "prompt_version": entry.prompt_version,
        "prompt_sha256": entry.prompt_sha256,
        "prev_hash": entry.prev_hash,
        "hash": entry.hash,
    } for entry in machine.trail.entries if (
        entry.record_kind == "capa" and entry.record_id == capa_id
    ) or (
        entry.record_kind == "event" and entry.record_id in event_ids
    )]
    head = machine.trail.entries[-1]
    return {
        "export_version": EXPORT_VERSION,
        "exported_at": exported_at,
        "capa": {
            "id": capa.id,
            "state": capa.state.value,
            "risk_class": capa.risk_class.value,
            "qam_id": capa.qam_id,
            "owner_id": capa.owner_id,
            "event_ids": list(capa.event_ids),
            "section_authors": {section.value: user_id for section, user_id in capa.section_authors},
            "closure_rework": capa.closure_rework.value if capa.closure_rework is not None else None,
        },
        "people": [{
            "id": user.id,
            "name": user.name,
            "roles": sorted(role.value for role in user.roles),
        } for user in sorted(machine.users.values(), key=lambda user: user.id)],
        "events": [{
            "id": event.id,
            "state": event.state.value,
            "risk_class": event.risk_class.value if event.risk_class is not None else None,
            "capa_id": event.capa_id,
            "details": json.loads(event.details),
        } for event in events],
        "sections": sections,
        "trail": trail,
        "trail_head": {"seq": head.seq, "hash": head.hash},
    }


def _row(label: str, field: str, value: object) -> str:
    return f'<tr><th>{label}</th><td data-field="{field}">{_escaped(value)}</td></tr>'


def _signature_table(signatures: list[dict[str, str]]) -> str:
    rows = ["<table class=\"signatures\"><tr>"]
    rows.extend(f"<th>{header}</th>" for header in _SIGNATURE_HEADERS)
    rows.append("</tr>")
    for signature in signatures:
        rows.append('<tr class="signature">')
        rows.extend(
            f'<td data-field="{field}">{_escaped(signature[field])}</td>'
            for field in _SIGNATURE_FIELDS
        )
        rows.append("</tr>")
    rows.append("</table>")
    return "".join(rows)


def _page(package: dict[str, object]) -> str:
    capa = package["capa"]
    assert isinstance(capa, dict)
    trail_head = package["trail_head"]
    assert isinstance(trail_head, dict)
    lines = [
        "<!doctype html>",
        '<html lang="en">',
        "<head>",
        '<meta charset="utf-8">',
        f"<title>CAPA file {_escaped(capa['id'])}</title>",
        f"<style>{HTML_STYLE}</style>",
        "</head>",
        "<body>",
        f"<h1>CAPA file {_escaped(capa['id'])}</h1>",
        '<p class="notice">This page is a copy of the stored CAPA record, for reading. The record of truth is the store and its audit trail.</p>',
        '<table class="summary">',
    ]
    summary = (
        ("export_version", package["export_version"]),
        ("exported_at", package["exported_at"]),
        ("capa_id", capa["id"]),
        ("state", capa["state"]),
        ("risk_class", capa["risk_class"]),
        ("qam_id", capa["qam_id"]),
        ("owner_id", capa["owner_id"]),
        ("event_ids", capa["event_ids"]),
        ("section_authors", capa["section_authors"]),
        ("closure_rework", capa["closure_rework"]),
        ("trail_head_seq", trail_head["seq"]),
        ("trail_head_hash", trail_head["hash"]),
    )
    lines.extend(_row(field, field, value) for field, value in summary)
    lines.extend(["</table>", "<h2>People</h2>", '<table class="people">'])
    people = package["people"]
    assert isinstance(people, list)
    for person in people:
        assert isinstance(person, dict)
        lines.append(f'<tr class="person" data-person="{_escaped(person["id"])}">')
        lines.append(f'<td data-field="id">{_escaped(person["id"])}</td>')
        lines.append(f'<td data-field="name">{_escaped(person["name"])}</td>')
        lines.append(f'<td data-field="roles">{_escaped(", ".join(person["roles"]))}</td>')
        lines.append("</tr>")
    lines.append("</table>")
    events = package["events"]
    assert isinstance(events, list)
    for event in events:
        assert isinstance(event, dict)
        details = event["details"]
        assert isinstance(details, dict)
        lines.extend([
            f'<section class="event" data-event="{_escaped(event["id"])}">',
            f"<h2>Quality event {_escaped(event['id'])}</h2>",
            "<table>",
        ])
        for field in ("id", "state", "risk_class", "capa_id"):
            lines.append(_row(field, field, event[field]))
        for field in ("schema_version", "source", "received_on", "product", "lot", "description"):
            lines.append(_row(field, field, details[field]))
        lines.extend(["</table>", "</section>"])
    sections = package["sections"]
    assert isinstance(sections, list)
    for item in sections:
        assert isinstance(item, dict)
        lines.extend([
            f'<section class="capa-section" data-section="{_escaped(item["section"])}">',
            f"<h2>{_SECTION_TITLES[item['section']]}</h2>",
        ])
        revisions = item["revisions"]
        assert isinstance(revisions, list)
        for revision in sorted(revisions, key=lambda value: value["number"], reverse=True):
            assert isinstance(revision, dict)
            current = revision["current"]
            heading = (
                f"Revision {_escaped(revision['number'])} (current)"
                if current else
                f"Revision {_escaped(revision['number'])} (superseded; current: revision {_escaped(item['current_revision'])})"
            )
            lines.extend([
                f'<section class="revision" data-revision="{_escaped(revision["number"])}" data-current="{_escaped(current)}">',
                f"<h3>{heading}</h3>",
                "<table>",
                _row("status", "status", revision["status"]),
                _row("supersedes", "supersedes", revision["supersedes"]),
                _row("author_id", "author_id", revision["author_id"]),
                "</table>",
                _signature_table(revision["signatures"]),
                f'<pre class="content">{html.escape(json.dumps(revision["content"], ensure_ascii=False, sort_keys=True, indent=2), quote=True)}</pre>',
                "</section>",
            ])
        lines.append("</section>")
    lines.extend(['<section class="trail">', "<h2>Audit trail</h2>"])
    trail = package["trail"]
    assert isinstance(trail, list)
    for entry in trail:
        assert isinstance(entry, dict)
        lines.extend([
            f'<section class="trail-entry" data-seq="{_escaped(entry["seq"])}">',
            f"<h3>#{_escaped(entry['seq'])} {_escaped(entry['action'])}</h3>",
        ])
        if entry["actor_kind"] == "agent":
            lines.append('<p class="agent-note">Agent output: a proposal, not a decision (SOP-CAPA-001 §13.3).</p>')
        lines.append("<table>")
        for field in (
            "seq", "timestamp", "actor_id", "actor_kind", "record_kind", "record_id", "action",
            "before_state", "after_state", "reason", "revisions_opened", "model_id", "prompt_version",
            "prompt_sha256", "prev_hash", "hash",
        ):
            lines.append(_row(field, field, entry[field]))
        lines.extend(["</table>", "<table>"])
        for key, value in entry["params"]:
            lines.append(f'<tr><th class="param-name">{_escaped(key)}</th><td><pre class="param" data-key="{_escaped(key)}">{_escaped(value)}</pre></td></tr>')
        lines.extend(["</table>", _signature_table(entry["signatures"]), "</section>"])
    lines.extend(["</section>", "</body>", "</html>"])
    return "\n".join(lines)


def export_capa(machine: StateMachine, capa_id: str) -> CapaExport:
    if type(capa_id) is not str or capa_id not in machine.capas:
        raise ExportError("unknown_record")
    exported_at = machine.clock().isoformat()
    package = _package(machine, capa_id, exported_at)
    json_text = json.dumps(package, ensure_ascii=False, sort_keys=True, indent=2)
    return CapaExport(capa_id, json_text, _page(package))
