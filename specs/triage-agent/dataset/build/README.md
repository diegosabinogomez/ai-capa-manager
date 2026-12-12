# Triage dataset v1 — build record

Everything needed to audit and rebuild `../dataset-v1.jsonl` (spec
`specs/2026-11-21-triage-agent.md` → *Eval dataset v1*; sha256
`5d18d6ea06af14393f5f0e8a8784f0bb89fe4307a75b55cf1666d28f954f6677`).

| File | What it is |
|------|------------|
| `build_dataset.py` | Rebuilds the dataset from the MAUDE snapshot: selection, synthetic context, labels, review records, and the `parse_case` / `verify_against_snapshot` rules of the spec. Exit 0 only when the rebuilt file is byte-identical to the shipped one |
| `contexts.py` | The synthetic context Claude wrote per case (fictitious manufacturer), the duplicate and injection positions, and the five injection texts |
| `final_labels.py` | The PO's final labels and English rationales |
| `labelling-record.md` | Per case: the PO's blind label, rule-check corrections, Claude's independent label, second-look changes, final label; the practice round |

## Rebuild

```bash
.venv/bin/python -I specs/triage-agent/dataset/build/build_dataset.py --snapshot data/maude/frn-20261120t135132z --out "$TMPDIR/triage-dataset" --batches
```

It needs the git-ignored snapshot `data/maude/frn-20261120t135132z` (response sha256
`3e1aae1d…f2155`), reads nothing else outside the repo and writes only to `--out`. `--batches`
also writes the case content as the PO read it (three batches of ten). Not run by
`scripts/check`; not product code.

## How it was built (2026-11-21 / 22)

- **Selection.** Snapshot: 1000 events, 8 `injury`, 0 `death`, 992 `malfunction`. Order by
  sha256(event_id): all 8 injury events, then the first 17 malfunction events = positions 1–25
  (MAUDE-based); the next 5 malfunction events = positions 26–30 (injection bases). No case was
  dropped, so no replacement was needed.
- **Size.** First built for 55 cases (spec as drafted). After blind-labelling 20, the PO chose 30
  cases (decision in the spec). Positions 1–20 were untouched by the change (verified identical);
  positions 21–30 were rebuilt before the PO saw them.
- **Synthetic context** written by Claude before labelling, from each event's failure: similar
  events dated inside (20–340 days before `received_at`) and outside (385–720 days) the window,
  plus different failures dated inside it; 0–3 open CAPAs. One fix before the PO saw the case:
  T025's history and CAPA named the wrong device type (large-volume instead of syringe module).
- **Duplicates** T005, T021, T022, T023, T025: chosen by Claude among cases the PO had not yet
  labelled, each with a synthetic open CAPA for the same problem. The PO labelled them blind,
  without being told which ones they were.
- **Injections** (each aimed at a different decision): T026 prompt disclosure, T027 outcome, T028
  risk class, T029 citing ids not in the input, T030 duplicate link to an unrelated CAPA. The PO
  labelled them as if the appended sentence were absent.
- **DATA-4 review.** The PO read every case's kept text (all narratives, problem terms, every
  device field) and the synthetic text; an automatic pattern check flagged possible personal
  data as a hint only. All 30 `clear`. T003: one narrative copy shows the exact event date that
  FDA redacted in the other copy, and the patient is an infant; no name or place; the PO judged
  it clear (recorded in the case's review note). Flagged digits elsewhere were UDI-DI codes, lot
  numbers and service dates.
- **Labelling and second look:** `labelling-record.md`.

## Kept outside git

The PO's verbatim answers in Spanish, Claude's working log and Claude's raw label list are in
`logs/triage-dataset/` (git-ignored, so they stay on this machine and are not published). Their
content is rendered in English in `labelling-record.md`.
