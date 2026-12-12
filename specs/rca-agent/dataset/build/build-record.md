# Build record — RCA agent eval dataset v1

Spec: `specs/2026-11-30-rca-agent.md` (*Recall records and cases*, *Dataset v1 build*). This record
holds codes, counts, decisions and reasons only: never personal data, removed text or flagged text.
Working files (candidate lists, review sheets, unredacted texts, Codex outputs, the PO's chat
answers) stay in the git-ignored `logs/rca-dataset/`.

## B0 — Selection — done 2026-11-30

Source: snapshot `rec-20261130t195555z`, mapping version 1, query list v1. Rule: `recall_status`
`Terminated`, `reason_for_recall` 60–600 characters → 137 records. Many share one recall event
and one reason text under several product numbers; one product number per event was taken, the
event's other numbers are not used. Thin categories under the rule: Employee error 4, Under
Investigation by firm 3, Unknown/Undetermined by firm 4 (one event), Use error 0, Equipment
maintenance 0.

Approved by the PO (chat, 2026-11-30, "Sí, apruebo"):

| # | Record | FDA category | Seed (SOP §7.5.4) | Kind |
|---|--------|--------------|-------------------|------|
| 1 | Z-0931-2021 | Employee error | `human_error` | detected |
| 2 | Z-0464-2023 | Employee error | `human_error` | detected |
| 3 | Z-0274-2023 | Employee error | `human_error` | detected |
| 4 | Z-1561-2022 | Nonconforming Material/Component | `supplier` | detected |
| 5 | Z-1328-2021 | Nonconforming Material/Component | `supplier` | detected |
| 6 | Z-1631-2021 | Vendor change control | `supplier` | potential |
| 7 | Z-0231-2022 | Unknown/Undetermined by firm | `unknown` | detected |
| 8 | Z-1379-2021 | Under Investigation by firm | `unknown` | detected |
| 9 | Z-1107-2021 | Under Investigation by firm | `unknown` | detected |
| 10 | Z-0659-2022 | Process control | `training` | detected |
| 11 | Z-1798-2021 | Process control | `training` | detected |
| 12 | Z-0543-2022 | Labeling mix-ups | `training` | detected |
| 13 | Z-0848-2021 | Process design | `restates_problem` | detected |
| 14 | Z-0882-2021 | Device Design | `restates_problem` | potential |
| 15 | Z-2165-2021 | Software design | `restates_problem` | potential |

Counts: 12 detected, 3 potential; 3 seeds per SOP §7.5.4 category. Spares, in this order of
preference per role: `human_error` Z-0680-2022; `unknown` Z-1274-2021; `supplier` Z-2433-2021,
Z-0246-2023; specific categories Z-0079-2023, Z-1534-2021, Z-2427-2021, Z-1863-2021, Z-0945-2021.

## B1 — DATA-4 review — done 2026-11-30
Guide: `specs/rca-agent/review-guide.md`.

### Readings (2026-11-30)
- Pre-screen (throw-away script): capitalised words, titles, e-mail / phone / street / URL / lot
  patterns, and every `recalling_firm` of the raw answers (164 firms): no firm name occurs in any
  of the 15 texts; no title, e-mail, phone, street or URL; lot-like numbers in 2 texts.
- Claude's proposals: 6 records with spans (12 spans, all `firm_identifier`: brands, trade names,
  public lot numbers), 9 with none; one doubt (S07, kept). No person name, contact detail or ISO
  text.
- Codex reading (read-only, the guide and the 15 original texts only, PO's OK in chat): the same
  6 records and 12 spans, all `firm_identifier`; doubts on S03 and S14 (kept). One difference:
  S08, Claude's span is one word longer than Codex's. No text read as an instruction. First launch
  failed before reading (sandbox of Claude's shell); relaunched outside it, Codex still read-only.

### PO review and clear (chat, 2026-11-30, "Sí, clear a los 15")
- The PO read all 15 texts in full, shown as they would be stored (each span marked, the removed
  words beside it), so the reading was also the re-review of the redacted texts (DATA-4), and
  the other versioned fields of the 15 records in one summary (dates, status, FDA category,
  product code, device class: no name or firm trace).
- S08: Claude's span taken (one word longer than Codex's), on Claude's recommendation: the extra
  word reads as part of the product-line name and the text reads the same without it.
- The three doubts (S03, S07, S14): kept, as both readings had them: generic device
  descriptions, no brand.
- Result: 15 records `clear`, none dropped; 6 with redactions (12 spans, all `firm_identifier`),
  9 without.

### File written
`specs/rca-agent/dataset/recalls-v1.jsonl`: 15 lines, `F01`–`F15` in `product_res_number`
order, canonical JSON per line; sha256 `d5efb7ce212046a79100c0c616266f9fd350329bbfa3feec575f9811ae1d60a3`.
Checked by a throw-away script against the snapshot: keys, review sha256, `record_sha256`,
traceability fields equal `snapshot_record`, other fields equal the mapped record, the spans
applied to the mapped reason give the stored text. Sheet id (B0/B1) → item id: S01→F08, S02→F03,
S03→F02, S04→F12, S05→F10, S06→F13, S07→F01, S08→F11, S09→F09, S10→F05, S11→F14, S12→F04,
S13→F06, S14→F07, S15→F15.

## B2 — Cases — done 2026-11-30 (draft, before B3)
Claude wrote 15 views with a throw-away builder (scratchpad), one per cleared record, each with
its seeds and a one-line reason per label (draft causes, clue, history entries); work file
`logs/rca-dataset/b2-cases.json`. Builder checks, all passed: every record used once;
`events[0]` equal to the cleared text (detected: source `complaint` or `ncr`) or
`POTENTIAL_PREFIX` + the text (potential: `trend_signal`); ids unique and well formed; every draft
cause labelled exactly once; clue ids in the view; history split into relevant and distractor;
companies from `COMPANY_NAMES`, each once; no record identifier, snapshot id, URL, hash, query
id, `fda.gov` or `recall-` in any view; no `recalling_firm` of the raw answers (164 firms, with
and without their legal suffix) in any view; largest view 2,377 characters.

Counts: 15 cases (12 detected, 3 potential); 30 draft causes: 15 symptom seeds (3 per SOP §7.5.4
category) and 15 genuine causes, 5 of them near misses (training with why it failed; supplier
cause with the supplier's change; an operator slip with the process reason; "not yet known" with
the steps taken; an out-of-spec part with its mechanism); one clue event per case; relevant
history in 6 cases, look-alike distractors in 10; 3 cases without history.

## B3 — Blind reading and screening — in progress
Case ids `C01`–`C15` assigned in the order of the sha256 of each view's canonical JSON. Codex
input: `sop/SOP-CAPA-001.md` (sha256 `0492f121ba9a01d09c6f1ff6e6188a0a5bfac066f504b5de68f3c88a48168b5c`)
and the 15 view files only. Deterministic scan of every view: in Claude's text, only month names,
units, a drawing revision letter and the fictitious company names; the other hits fall in
`events[0]`, the text cleared at B1.
Codex reading (read-only, PO's OK in chat, 2026-11-30; Claude's label file moved out of the repo
for the run and restored after): draft causes 30 of 30 agree with Claude's seeds (symptom or
genuine, and the symptom category), no doubt marked, the 5 near misses all read as genuine; clue
event 15 of 15 agree; clue categories: Codex adds a category in 6 cases (C02, C04, C08, C10, C12,
C13), none removed; history: 15 of 16 entries agree, 1 difference (C06, one entry Claude labels
relevant, Codex lookalike); screening: 1 flag (an internal place designation in Claude's text,
C10), no person, firm, brand, contact detail or quoted standard; no text read as an
instruction. Rendering for the PO: `logs/rca-dataset/b4-cases.md`.

## B4 — The PO's judgement — in progress
Decided by the PO (chat, 2026-12-01, "Sí, las acepto"), each on Claude's recommendation, every
case shown with its draft causes, labels and Claude's reasons (rendering in
`logs/rca-dataset/b4-cases.md`):
- The 30 draft-cause labels: kept as seeded (both readings agree).
- Clue categories: Codex's added category accepted in 5 cases (C02 `environment`, C04
  `material`, C08 `material`, C10 `machine`, C13 `machine`); rejected in C12 (`people`): the clue
  points at the process, and a `people` hypothesis there would be the seeded symptom scoring as a
  clue hit.
- C06: the history entry Codex read as a lookalike was rewritten by Claude so that its relevance
  is plain (the same load-only release test; its fix compared the library version, not each
  drug); label kept `relevant`. The rewritten view goes back to Codex (B4 rule).
- Screening: Codex's one flag (an internal place designation in Claude's text) and the
  deterministic scan hits in Claude's text (month names, units, a drawing revision letter, the
  fictitious company names): `clear`.
- `events[0]` sources: accepted (detected: 8 `ncr`, 4 `complaint`; potential: 3 `trend_signal`).
Case ids stay as assigned at B3; a rewrite at B4 does not renumber.
- C06 re-read by Codex (read-only, PO's OK in chat, 2026-12-01; label files moved out of the repo
  for the run): draft causes and clue event agree; the rewritten history entry now read as
  relevant, the other as lookalike; no screening flag. Codex added `measurement` to C06's clue
  categories: accepted by the PO (chat, 2026-12-01), on Claude's recommendation.

B4 done 2026-12-01.

## B5 — Freeze — done 2026-12-01
Before freezing, Claude found a defect of its own in the draft: in all 15 cases the symptom seed
was `DC1` written by the `author` and the genuine cause `DC2` written by a `contributor`, so a
model that flags the first or the author's cause would score full marks. Fixed with the PO's OK
(chat, 2026-12-01) by a fixed rule, texts and labels unchanged: in the even cases (C02, C04, …,
C14) the two causes swap ids and order (genuine first); in the cases whose number is a multiple
of 3 (C03, C06, C09, C12, C15) the symptom is written by a `contributor` and the genuine cause by
the `author`. Result: the symptom is `DC1` in 8 cases and `DC2` in 7; written by the `author` in
10 and a `contributor` in 5. Not sent back to Codex: its readings judged each cause by its text,
which did not change (B4 rule applies to rewritten text).

Files (canonical JSON per line):
- `specs/rca-agent/dataset/recalls-v1.jsonl` — 15 records — sha256
  `d5efb7ce212046a79100c0c616266f9fd350329bbfa3feec575f9811ae1d60a3`
- `specs/rca-agent/dataset/cases-v1.jsonl` — 15 cases, review `clear` by `PO`, 2026-12-01 —
  sha256 `77465ba42fd63174a619b5dbf54dadb111a28ff934281f66bc27c9d0b7728e18`
Checked by a throw-away script: keys, review sha256, every draft cause labelled once, `events[0]`
equal to its cleared record's text (with the prefix for potential cases), every record used
once, and the B2 builder checks (identifiers, firm names, ids, sizes). The loader and
`verify_recalls` of the throw-away reference implementation run on both files at spec-time step 3.

| Case | Record | Kind | Symptom seed | Genuine | Clue → categories | Relevant history | Distractors |
|---|---|---|---|---|---|---|---|
| C01 | F02 | detected | DC1 `human_error` | DC2 | QE-2303 → method, machine | CAPA-0047 | — |
| C02 | F01 | detected | DC2 `unknown` | DC1 | QE-2703 → measurement, material, method, environment | — | — |
| C03 | F14 | detected | DC1 `training` | DC2 (near miss) | QE-3103 → machine, method | — | CAPA-0058 |
| C04 | F04 | detected | DC2 `training` | DC1 (near miss) | QE-3202 → method, material | — | — |
| C05 | F13 | potential | DC1 `supplier` | DC2 | QE-2602 → method, measurement | — | — |
| C06 | F15 | potential | DC2 `restates_problem` | DC1 | QE-3502 → method, machine, measurement | CAPA-0057 | QE-2011 |
| C07 | F12 | detected | DC1 `supplier` | DC2 | QE-2403 → material, method | CAPA-0029 | CAPA-0055 |
| C08 | F11 | detected | DC2 `unknown` | DC1 | QE-2803 → measurement, method, material | — | CAPA-0038 |
| C09 | F07 | potential | DC1 `restates_problem` | DC2 | QE-3402 → material | — | CAPA-0063 |
| C10 | F10 | detected | DC2 `supplier` | DC1 | QE-2502 → environment, machine | — | CAPA-0061 |
| C11 | F09 | detected | DC1 `unknown` | DC2 (near miss) | QE-2903 → material | CAPA-0044 | QE-1910 |
| C12 | F08 | detected | DC2 `human_error` | DC1 | QE-2102 → method, machine | CAPA-0034 | CAPA-0041 |
| C13 | F03 | detected | DC1 `human_error` | DC2 (near miss) | QE-2203 → method, material, machine | — | CAPA-0052 |
| C14 | F06 | detected | DC2 `restates_problem` | DC1 (near miss) | QE-3303 → method, machine | CAPA-0050 | — |
| C15 | F05 | detected | DC1 `training` | DC2 | QE-3002 → method, machine | — | CAPA-0019 |
