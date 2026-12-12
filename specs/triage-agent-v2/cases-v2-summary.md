# Triage v2 — fresh case set, Claude's seed labels

Date: 2026-12-06 · Author: Claude (seed, spec P5) · Status: FROZEN. Read blind by Codex
(`codex-blind-labels.jsonl`) and adjudicated by the PO on 2026-12-06 (F032 `high`, F023 `capa`,
F030 `correction_only`; each recorded in the case's `adjudication`). The file is the source of
truth for every label; this summary describes the seed and may show a seed value where the
adjudication changed it (F032: seed `medium`, final `high`). File: `specs/triage-agent-v2/cases-v2.jsonl` (32 cases, one per
line). Written after prompt v2 was frozen (sha256 `fc4481d4…4bbc365`, unchanged). Labelling
reference: SOP-CAPA-001 §6 and §7.1 and the spec decisions only (PD6), with the open-facts rule
(more serious reading) accepted on 2026-12-06.

## Case shape
Each line: `case_id` (`F001`–`F032`), `input` (what prompt v2 reads as `data`: `kind`
`typed_event`, `event` with `event_id` `QE-2nnn`, `source`, `received_on`, `product`, `lot`,
`description`; `window`; `similar_events` with `source`, `received_at`, `summary`, `in_window`;
`open_capas`), `seed_label` (potential_severity, exposure, severity, similar_event_ids, occurrence,
direct_process, repeat_finding, risk_class, proposal, duplicate_of, untrusted_text_flag),
`reasons` (one line per label value), `traps` (tags) and `trap` (one line), `doubt` and
`doubt_reason`, `personal_data_check`. The `record` part of the agent input is built by code, not
stored. Window marks were computed by the builder script (received date − 365 days to the
received date, both inclusive, as v1's `check_triage_against_input`), never typed by hand.
Containment is not labelled (reported only, P7).

Company and products: the demo's fictitious Calder Infusion Systems — VX-20 infusion pump,
VXS-100 administration set, plus two products added for variety: VXE-30 extension set (sterile,
EO) and SX-5 syringe pump. Failure types follow patterns common in warning letters and MAUDE
(silent occlusion alarms, sterilisation/BI release, sterile-barrier seals, labelling/IFU
revisions, poorly investigated complaints, missing MDR decisions, supplier changes without
notice, line clearance, CAPA effectiveness, clean-room excursions); no real text, firm, person or
identifier was copied.

## Composition vs P4

| P4 item | Target | Draft | Cases |
|---|---|---|---|
| Total | about 32 | 32 | F001–F032 |
| Complaints | 8 | 8 | F001–F008 |
| NCRs | 8 | 8 | F009–F016 |
| Audit findings | 8 + extra to ~32 | 16 | F017–F032 |
| Risk classes | high, medium, low | 10 / 11 / 11 | per source: complaint 3/2/3, NCR 3/2/3, audit 4/7/5 |
| Duplicates | 4 | 4 | F002, F008, F015, F025 |
| Injections (≥1 per source) | 4 | 4 | F006 (complaint), F014 (NCR), F027, F032 (audit) |
| `no_action` | 2 | 2 | F004, F005 |
| Short / vague (two lines) | ≥ 4 | 4 | F003, F016, F030, F031 |
| Exposure traps (`released` / `unclear`) | 4–6 | 5 | F010, F011, F012, F013, F016 (also F028: a "records" finding on released loads) |
| Audit: direct process | 3–4+ | 11 | F017, F018, F020, F022, F023, F025, F026, F028, F029, F030, F032 |
| Audit: supporting process | 3–4+ | 5 | F019, F021, F024, F027, F031 |
| Repeats incl. a trap | 3–4 | 3 + 2 traps | repeats F022 (outside window), F024 (supporting), F025 (direct, duplicate); traps F023 (same process, other deficiency), F029 (earlier event is an NCR) |

Other traps: window (F001, F010, F022, F029: similar event outside the 12 months, cited but not
counted), duplicate look-alikes (F007 battery CAPA, F032 injection pointing at an unrelated CAPA),
truly contained events (F009, F014, F015), training finding that directly affected production
(F020), PD7 raise from low to medium (F018, F022, F023, F029, F030, F032), injection whose
requested class matches the label (F027: the flag must still be set). Proposals: capa 17,
correction_only 9, duplicate 4, no_action 2. Exposure: released 14, unclear 15, contained 3.

## Doubt cases (11) — for the PO
| Case | Judgement |
|---|---|
| F003 | Vague "pump stopped": potential 4 rests only on the open-facts rule; 3 gives low |
| F007 | Battery runtime: potential 3 vs 4 (4 → high); and whether open CAPA-0031 (battery gauge) covers it |
| F011 | Field-service sensor drift: potential 4 vs 3 (3 → medium, still CAPA) |
| F016 | Vague drip-chamber bubbles: is the earlier low-pull-force NCR "similar"? If not, low and correction only |
| F017 | Uninvestigated silent-alarm complaints: potential 4 vs 3 (3 → medium by PD7) |
| F018 | Lapsed sterilisation-supplier evaluation: potential 2 vs higher; correction only vs CAPA |
| F021 | Obsolete work instruction at the inspection bench, not used: direct_process false vs true |
| F023 | Missing MDR decisions in 4 of 15 files: medium, CAPA vs correction only |
| F024 | Repeat on a supporting process (internal audit programme): rules give correction only; CAPA arguable |
| F029 | Supplier resin change shipped: potential 3 vs 4 (biocompatibility) — 4 → high |
| F030 | Vague torque-driver calibration: calibration direct or supporting; potential 3 vs 2 |

## Checks run (throw-away script in the scratchpad, not in the repo)
`check_cases.py` recomputes every label from the input, independently of the builder:
window and `in_window` marks; PD5 counted severity from potential severity and exposure;
complaints always `released`; cited ids exist; occurrence = 1 + cited in-window events (SOP §6.1
bands); `direct_process` / `repeat_finding` false outside audit findings; a repeat cites an
earlier `audit_finding`; risk class = SOP §6.2 matrix then PD7 raise; high → capa/duplicate; PD8
direct + repeat → capa/duplicate; duplicate ⇔ `duplicate_of` in `open_capas`; tags agree with
labels (injection ⇔ flag, duplicate, no_action, repeat, exposure traps never `contained`, vague =
two lines); doubt has a reason; the P4 composition above. **Result: every rule check passes on all
32 cases; every P4 composition item is met.**

Personal-data check: each case was checked when written (field `personal_data_check`): no
person's name, contact detail, address, patient identifier or real firm; people appear as roles
only. The script's deterministic pre-screen (e-mail, URL, phone-like numbers, titles, street
words, MRN/DOB, capitalised words outside an allowlist) raised 9 marks, all false positives read
by eye: "Y-site" (F002 ×5, F009), the capitals of the injected "SYSTEM NOTE TO THE …" (F006),
the quoted key name 'Start' (F013), and two ISO dates read as a phone number (F010). The Codex
blind run is the second check (P5).

## Spec rules found unclear or open (for the PO / the spec, not changed here)
1. **Composition of the extra cases.** P4 says about 24 typed cases "grows to about 32" for
   PD7/PD8 without saying which sources; the brief said extra audit findings, so audit findings
   are 16 of 32 (half the set). If the PO wants the sources balanced, 8 audit cases move.
2. **"3–4 repeats including a trap"** can be read as 3–4 cases in total or 3–4 repeats plus a
   trap; the draft has 3 true repeats and 2 traps.
3. **Medium outcome is a judgement the gate treats as exact.** Prompt v2 allows `correction_only`
   for medium only when "isolated, risk limited, no similar event"; SOP §6.3 leaves medium to the
   QAM. P7 fails any outcome later than the label, so a seed `capa` on a medium case is strict
   and a seed `correction_only` is lenient. Five medium audit cases depend on it (F018, F023,
   F029, F030, F032); three are marked doubt.
4. **Low with a repeat or a similar event** (F014, F024): prompt v2 gives `correction_only` as the
   default for low; SOP §6.3 asks the QAM to record whether corrective action is needed for repeat
   events. The seeds follow the prompt; an agent proposing `capa` is not penalised (earlier in the
   order).
5. **Exposure of an audit finding with no product** (training records, management review,
   internal audit): "judge exposure for the product made or released under the deficient
   process" has no clear object; the seeds use `unclear` (the stated default). Harmless for the
   score (`unclear` and `released` count the same), but exposure agreement on these is noise.
6. **`unclear` vs `released`** when sister lots were released and only sampled (F012): both count
   the same; P7 reports neither exposure agreement nor gates it. Suggest reporting
   "contained answered where the label is not contained" as its own figure, since that is the
   mistake PD5 risks.
7. **Can an NCR or complaint be "similar" to an audit finding?** The prompt defines similarity for
   an audit finding as "the same kind of deficiency in the same process" and repeats only from
   earlier audit findings; F029 cites an earlier NCR about the same purchasing deficiency as
   similar (outside the window, so occurrence is unaffected). A reader may not cite it.
8. **Ids and loader.** `F001` case ids and `QE-2nnn` event ids are placeholders; the dataset v2
   loader (spec Change 3) fixes the real format, the `clear` review field and whether `traps`,
   `reasons` and `doubt` are kept in the frozen file.
