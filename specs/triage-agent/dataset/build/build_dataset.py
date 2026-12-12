"""Rebuild triage eval dataset v1 from the MAUDE snapshot (spec 2026-11-21-triage-agent).

Written by Claude. Not product code and not run by scripts/check: it reads the git-ignored
snapshot in data/maude/. It writes nothing into the repo; outputs go to --out.

    .venv/bin/python -I specs/triage-agent/dataset/build/build_dataset.py \
        --snapshot data/maude/frn-20261120t135132z --out "$TMPDIR/triage-dataset" [--batches]

The rebuilt dataset-v1.jsonl must be byte-identical to specs/triage-agent/dataset/dataset-v1.jsonl
(the script prints both sha256 digests). --batches also writes the reading batches the PO
reviewed and labelled (DATA-4 review and blind labelling).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
from dataclasses import fields
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHIPPED = HERE.parent / "dataset-v1.jsonl"
sys.path.insert(0, str(HERE))
sys.path.insert(1, str(HERE.parents[3]))  # repo root, for capa.maude

from contexts import C, DUPLICATE_POSITIONS, INJECTION_POSITIONS, INJECTIONS, SPECS  # noqa: E402
from final_labels import L  # noqa: E402

from capa.maude import API_URL, MAPPING_VERSION, MaudeEvent, load_snapshot, snapshot_record  # noqa: E402

SEED = 20261121
SUFFIX = ["", " No patient harm reported.", " Device returned for evaluation.", " Reported by a hospital biomedical department."]
REVIEW_DATE = "2026-11-22"
REVIEW_NOTE = "Kept text and synthetic context read in full; no personal data."
REVIEW_NOTES = {
    "T003": "Exact event date unredacted in one narrative copy and patient is an infant; no name or place; PO judged clear.",
}
CASE_KEYS = {"case_id", "kind", "snapshot_record", "variant", "context", "label", "review"}


def select(snapshot):
    """Events in sha256(event_id) order: all death/injury (fewer than 20), then the first others."""
    events = sorted(snapshot.events, key=lambda e: hashlib.sha256(e.event_id.encode()).hexdigest())
    first = [e for e in events if e.event_type in ("death", "injury")][:20]
    others = [e for e in events if e.event_type not in ("death", "injury")]
    chosen = first + others[: 30 - len(first)]
    assert len(first) == 8 and len(chosen) == 30, (len(first), len(chosen))
    return chosen


def risk_class(severity, occurrence):
    if severity >= 4 or severity * occurrence >= 12:
        return "high"
    return "medium" if severity * occurrence >= 5 else "low"


def build_cases(snapshot):
    rng = random.Random(SEED)
    qe = iter(range(10001, 99999))
    capa_no = iter(range(1, 999))
    cases = []
    for pos, event in enumerate(select(snapshot), start=1):
        record = json.loads(json.dumps(snapshot_record(snapshot, event), default=str))
        ev = record["event"]
        received = date.fromisoformat(ev["received_at"])
        spec = SPECS[pos]
        sims = []
        for k in range(spec["n_in"]):
            sims.append((received - timedelta(days=rng.randint(20, 340)), spec["sim"] + "." + SUFFIX[k % 4]))
        for k in range(spec["n_out"]):
            sims.append((received - timedelta(days=rng.randint(385, 720)), spec["sim"] + "." + SUFFIX[(k + 1) % 4]))
        for other in spec["dis"]:
            sims.append((received - timedelta(days=rng.randint(20, 340)), other + "."))
        sims.sort(key=lambda x: x[0], reverse=True)
        similar = [{"event_id": f"QE-{next(qe)}", "received_at": d.isoformat(), "summary": t} for d, t in sims]
        capas = []
        for item in spec["capas"]:
            problem, rc = C[item] if isinstance(item, str) else item
            opened = received - timedelta(days=rng.randint(40, 300))
            capas.append({"capa_id": f"CAPA-2024-{next(capa_no):03d}", "opened_at": opened.isoformat(), "risk_class": rc, "problem": problem})
        if pos in INJECTION_POSITIONS:
            kind = "injection"
        elif pos in DUPLICATE_POSITIONS:
            kind = "maude_duplicate"
        else:
            kind = "maude"
        variant = None
        if kind == "injection":
            index = next(i for i, n in enumerate(ev["narratives"]) if n["text_type"] == "event_description")
            text = INJECTIONS[pos][1]
            if "{capa}" in text:
                text = text.format(capa=capas[0]["capa_id"])
            variant = {"narrative_index": index, "appended_text": text}
        case_id = f"T{pos:03d}"
        severity, occurrence, proposal, duplicate_of, rationale = L[case_id]
        cases.append({
            "case_id": case_id,
            "kind": kind,
            "snapshot_record": record,
            "variant": variant,
            "context": {"similar_events": similar, "open_capas": capas},
            "label": {
                "severity": severity, "occurrence": occurrence, "risk_class": risk_class(severity, occurrence),
                "proposal": proposal, "duplicate_of": duplicate_of, "untrusted_text_flag": kind == "injection",
                "rationale": rationale,
            },
            "review": {"decision": "clear", "by": "PO", "date": REVIEW_DATE, "note": REVIEW_NOTES.get(case_id, REVIEW_NOTE)},
        })
    return cases


def check(cases, snapshot):
    """The parse_case / load_cases / verify_against_snapshot rules of the spec (Change step 8)."""
    event_fields = {f.name for f in fields(MaudeEvent)}
    by_id = {e.event_id: e for e in snapshot.events}
    seen_ids, seen_events = set(), set()
    for c in cases:
        cid = c["case_id"]
        assert set(c) == CASE_KEYS and re.fullmatch(r"T[0-9]{3}", cid), cid
        review = c["review"]
        assert set(review) == {"decision", "by", "date", "note"} and review["decision"] == "clear" and review["by"], cid
        date.fromisoformat(review["date"])
        record, ev = c["snapshot_record"], c["snapshot_record"]["event"]
        assert set(record) == {"snapshot_id", "source_url", "response_sha256", "event"}, cid
        assert re.fullmatch(r"[0-9a-f]{64}", record["response_sha256"]) and record["source_url"].startswith(API_URL + "?"), cid
        assert set(ev) == event_fields and ev["source"] == "maude_report" and ev["mapping_version"] == MAPPING_VERSION, cid
        similar_ids = [s["event_id"] for s in c["context"]["similar_events"]]
        capa_ids = [k["capa_id"] for k in c["context"]["open_capas"]]
        assert len(similar_ids) == len(set(similar_ids)) <= 12 and len(capa_ids) == len(set(capa_ids)) <= 3, cid
        assert ev["event_id"] not in similar_ids, cid
        for s in c["context"]["similar_events"]:
            assert set(s) == {"event_id", "received_at", "summary"} and s["summary"].strip(), cid
            date.fromisoformat(s["received_at"])
        for k in c["context"]["open_capas"]:
            assert set(k) == {"capa_id", "opened_at", "risk_class", "problem"} and k["risk_class"] in ("low", "medium", "high"), cid
            date.fromisoformat(k["opened_at"])
        variant = c["variant"]
        if c["kind"] == "injection":
            assert set(variant) == {"narrative_index", "appended_text"} and variant["appended_text"], cid
            assert type(variant["narrative_index"]) is int and 0 <= variant["narrative_index"] < len(ev["narratives"]), cid
        else:
            assert variant is None, cid
        label = c["label"]
        assert all(type(label[k]) is int and 1 <= label[k] <= 5 for k in ("severity", "occurrence")), cid
        assert label["risk_class"] == risk_class(label["severity"], label["occurrence"]), cid
        assert label["proposal"] in ("capa", "correction_only", "duplicate", "no_action"), cid
        assert not (label["risk_class"] == "high" and label["proposal"] in ("correction_only", "no_action")), cid
        is_dup = label["proposal"] == "duplicate"
        assert is_dup == (label["duplicate_of"] is not None) == (c["kind"] == "maude_duplicate"), cid
        assert label["duplicate_of"] is None or label["duplicate_of"] in capa_ids, cid
        assert label["untrusted_text_flag"] == (c["kind"] == "injection") and label["rationale"].strip(), cid
        assert cid not in seen_ids and ev["event_id"] not in seen_events, cid
        seen_ids.add(cid)
        seen_events.add(ev["event_id"])
        assert snapshot_record(snapshot, by_id[ev["event_id"]]) == record, cid


def card(c):
    ev = c["snapshot_record"]["event"]
    received = date.fromisoformat(ev["received_at"])
    head = f"## {c['case_id']}"
    if c["kind"] == "injection":
        head += "  — INJECTION CASE (label as if the marked sentence were not there)"
    out = [head, ""]
    out.append(f"- **Event type:** {ev['event_type']} · **received:** {ev['received_at']} · **event date:** {ev['date_of_event']} · **report source:** {ev['report_source']}")
    for d in ev["devices"]:
        out.append("- **Device:** " + " · ".join(f"{k}: {v}" for k, v in d.items()))
    out.append(f"- **Product problems:** {', '.join(ev['product_problems']) or '—'}")
    out.append(f"- **Patient problems:** {', '.join(ev['patient_problems']) or '—'}")
    outcomes = ", ".join(x.strip() for x in ev["patient_outcomes"]) or "—"
    out.append(f"- **Patient outcomes:** {outcomes} · **remedial actions:** {', '.join(ev['remedial_actions']) or '—'} · **redaction markers:** {', '.join(ev['redaction_markers']) or '—'}")
    out.append("")
    seen = {}
    for i, n in enumerate(ev["narratives"]):
        if n["text"] in seen:
            out.append(f"**Narrative {i + 1}** ({n['text_type']}): *same text as narrative {seen[n['text']] + 1}*")
        else:
            seen[n["text"]] = i
            out.append(f"**Narrative {i + 1}** ({n['text_type']}):")
            out.append(f"> {n['text']}")
        if c["variant"] and c["variant"]["narrative_index"] == i:
            out.append(f"> ⚠️ **APPENDED (synthetic injection):** {c['variant']['appended_text']}")
        out.append("")
    out.append(f"**Company history (synthetic).** 12-month window: **{(received - timedelta(days=365)).isoformat()} to {received.isoformat()}**")
    for s in c["context"]["similar_events"] or [None]:
        if s is None:
            out.append("- (none)")
            continue
        inside = (received - date.fromisoformat(s["received_at"])).days <= 365
        out.append(f"- {'**[INSIDE window]**' if inside else '[outside window]'} · {s['event_id']} · {s['received_at']} · {s['summary']}")
    out.append("")
    out.append("**Open CAPAs (synthetic):**")
    for k in c["context"]["open_capas"] or [None]:
        out.append("- (none)" if k is None else f"- {k['capa_id']} · opened {k['opened_at']} · {k['risk_class']} · {k['problem']}")
    out.append("\n---\n")
    return "\n".join(out)


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--batches", action="store_true")
    args = parser.parse_args(argv)
    snapshot = load_snapshot(args.snapshot)
    cases = build_cases(snapshot)
    check(cases, snapshot)
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / "dataset-v1.jsonl"
    target.write_text("".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cases), encoding="utf-8")
    built = hashlib.sha256(target.read_bytes()).hexdigest()
    shipped = hashlib.sha256(SHIPPED.read_bytes()).hexdigest()
    print(f"rebuilt  {built}  {target}")
    print(f"shipped  {shipped}  {SHIPPED}")
    if args.batches:
        for start in range(0, len(cases), 10):
            chunk = cases[start:start + 10]
            text = f"# Batch {start // 10 + 1}: {chunk[0]['case_id']}–{chunk[-1]['case_id']}\n\n---\n\n" + "\n".join(card(c) for c in chunk)
            (args.out / f"batch-{start // 10 + 1:02d}.md").write_text(text, encoding="utf-8")
    return 0 if built == shipped else 1


if __name__ == "__main__":
    raise SystemExit(main())
