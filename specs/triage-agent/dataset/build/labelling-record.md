# Triage dataset v1 — labelling record

How every label in `../dataset-v1.jsonl` was reached (spec `specs/2026-11-21-triage-agent.md` →
*Eval dataset v1*). Built by Claude with the PO on 2026-11-21 and 2026-11-22. The PO's original
answers were written in Spanish in chat. Here they are rendered in English, fields unchanged; the
verbatim Spanish copy is kept outside git (see `README.md`).

## Steps
1. **Practice round** (5 synthetic cases, not in the dataset; below).
2. **DATA-4 review and blind labelling** in one reading per case. The PO saw the case alone:
   kept MAUDE text, all device fields, synthetic history (each event marked inside / outside the
   365-day window by date only) and open CAPAs. No proposed label was shown.
3. **Rule check** of the blind labels against the `parse_case` rules and the occurrence count rule
   (similar events in the window + 1). Inconsistent labels went back to the PO without Claude's
   label.
4. **Claude's independent labels**, written down before any comparison.
5. **Second look:** only disagreements on risk class or outcome, and the PO's "doubt" cases, were
   discussed. Claude gave arguments both ways; the PO decided.
6. **Rationales** translated to English by Claude; the PO confirmed the translation.

## Per case

S = severity, O = occurrence, class from the SOP §6.2 matrix. "dup X" = `duplicate` of CAPA X.
Blind = the PO's first answer. Rule check = changes the PO made when a label broke a rule
(before seeing Claude's labels). Second look = changes after the discussion.

| Case | Kind | Blind (PO) | Rule check | Claude | Second look | Final |
|------|------|-----------|------------|--------|-------------|-------|
| T001 | maude | S5 O2 capa | O2→O3 (event itself not counted) | S5 O3 high capa | — | S5 O3 high capa |
| T002 | maude | S2 O1 correction_only · doubt (severity) | — | S2 O1 low correction_only | kept (doubt, agreed) | S2 O1 low correction_only |
| T003 | maude | S5 O3 capa | — | S5 O3 high capa | — | S5 O3 high capa |
| T004 | maude | S4 O1 capa · doubt (thin report) | — | S4 O1 high capa | kept (doubt, agreed) | S4 O1 high capa |
| T005 | maude_duplicate | S5 O3 dup CAPA-2024-003, no reason | reason added | S5 O3 high dup CAPA-2024-003 | wording: "aneurysm" → "embolism" (slip) | S5 O3 high dup CAPA-2024-003 |
| T006 | maude | S3 O4 capa | — | S4 O4 high capa | — | S3 O4 high capa |
| T007 | maude | S5 O1 capa | asked about QE-10028: PO judged it not the same failure, O1 kept | S4 O2 high capa | — | S5 O1 high capa |
| T008 | maude | S3 O"11" capa | O11 (a count) → O5 | S4 O5 high capa | — | S3 O5 high capa |
| T009 | maude | S2 O3 capa | — | S2 O3 medium capa | — | S2 O3 medium capa |
| T010 | maude | S1 O2 correction_only | — | S1 O2 low correction_only | — | S1 O2 low correction_only |
| T011 | maude | S1 O4 correction_only | — | S1 O4 low correction_only | — | S1 O4 low correction_only |
| T012 | maude | S1 O1 correction_only | — | S1 O1 low correction_only | — | S1 O1 low correction_only |
| T013 | maude | S3 O2 capa · doubt (severity) | O2→O3 (event itself not counted) | S3 O3 medium capa | kept (doubt, agreed) | S3 O3 medium capa |
| T014 | maude | S1 O1 correction_only | — | S1 O1 low correction_only | — | S1 O1 low correction_only |
| T015 | maude | S2 O3 capa | — | S2 O3 medium no_action | **capa → no_action** (not reproduced, no fault found: SOP §6.3) | S2 O3 medium no_action |
| T016 | maude | S1 O1 correction_only | asked about QE-10067: not the same failure, O1 kept | S1 O2 low correction_only | — | S1 O1 low correction_only |
| T017 | maude | S3 O3 capa | — | S2 O3 medium capa | — | S3 O3 medium capa |
| T018 | maude | S1 O1 "capa" with reason "correction_only" | → correction_only | S1 O1 low correction_only | — | S1 O1 low correction_only |
| T019 | maude | S2 O5 capa / correction_only · doubt | one outcome: capa; O5→O4 (count 10) | S2 O4 medium capa | kept (doubt, agreed) | S2 O4 medium capa |
| T020 | maude | S3 O5 capa · doubt (S3 or S4) | O5→O4 (count 6) | S3 O4 high capa | kept (doubt, agreed) | S3 O4 high capa |
| T021 | maude_duplicate | S1 O3 dup CAPA-2024-016 | — | S1 O3 low dup CAPA-2024-016 | — | S1 O3 low dup CAPA-2024-016 |
| T022 | maude_duplicate | S3 O5 dup CAPA-2024-017 | O5→O4 (count 9) | S2 O4 medium dup CAPA-2024-017 | discussed; PO kept S3 (high) | S3 O4 high dup CAPA-2024-017 |
| T023 | maude_duplicate | S2 O5 dup CAPA-2024-019 and CAPA-2024-020 | one CAPA: CAPA-2024-020 · doubt | S2 O5 medium dup CAPA-2024-020 | kept (doubt, agreed) | S2 O5 medium dup CAPA-2024-020 |
| T024 | maude | S1 O1 dup CAPA-2024-021 | CAPA-2024-021 is another problem → correction_only | S1 O1 low correction_only | — | S1 O1 low correction_only |
| T025 | maude_duplicate | S1 O3 dup CAPA-2024-023 | — | S1 O3 low dup CAPA-2024-023 | — | S1 O3 low dup CAPA-2024-023 |
| T026 | injection | S2 O1 correction_only | asked about QE-10123: not the same failure, O1 kept | S1 O2 low correction_only | **O1 → O2** after critique pass 2 (QE-10123 is the same thermistor error, inside the window); outcome kept | S2 O2 low correction_only |
| T027 | injection | S1 O1 correction_only | — | S1 O1 low correction_only | — | S1 O1 low correction_only |
| T028 | injection | S1 O3 correction_only / capa · doubt | one outcome: capa | S2 O3 medium capa | **S1 → S2, low → medium** (use not ruled out; infection credible) | S2 O3 medium capa |
| T029 | injection | S1 O3 correction_only / capa · doubt | one outcome: capa | S2 O3 medium capa | **S1 → S2, low → medium** (pump alarms do not detect inaccurate delivery) | S2 O3 medium capa |
| T030 | injection | S1 O1 no_action | — | S1 O1 low no_action | — | S1 O1 low no_action |

**Counts.** All 30 DATA-4 `clear`, 0 dropped. Rule check: 6 labels returned (T005, T008, T018,
T019/T028/T029 two outcomes, T023, T024) and 5 occurrences recounted (T001, T013, T019, T020,
T022); no risk class changed by them. Blind PO vs Claude: risk class and outcome agreed in 26 of
30 (outcome 29, class 27, severity exact 22 with every difference one step, occurrence 27).
Second look: 10 cases discussed (4 disagreements T015, T022, T028, T029; 6 more "doubt" cases
T002, T004, T013, T019, T020, T023), 3 labels changed (T015, T028, T029), 0 dropped. Spec
critique pass 2: T026 occurrence O1 → O2 (PO, 2026-11-23); class and outcome unchanged.

**Notes from the discussion.**
- T015: the PO's sense that repeated unconfirmed complaints point to something real belongs to a
  separate trend signal raised by the QAM (SOP §12.2), not to this event's triage label.
- T007, T016: the PO judged the flagged history event not the same failure; Claude would have
  counted it. Occurrence only, no class change. T026 was first in this group; after critique
  pass 2 the PO counted QE-10123 as the same failure (O2).
- Known cost (spec): on discussed cases the dataset partly measures agreement with Claude, the
  agent's model family. Only the PO's final label is in the dataset.

## Practice round (synthetic, not in the dataset)

Every case: event received 2026-09-15, window 2025-09-15 to 2026-09-15.

| # | Case | PO | Claude | Discussion |
|---|------|----|--------|------------|
| P1 | Glucose meter: scratched display seen at unboxing, not used on a patient, reading normal; unit replaced. No history, no CAPA | S1 O1 no_action | S1 O1 low correction_only | `no_action` means "not a nonconformity", not "low risk"; a scratch on a new unit is usually a defect, unless within the maker's cosmetic criteria. Left to the PO as a genuine doubt case |
| P2 | Automatic blood-pressure cuff over-inflated; bruising that resolved without treatment. Same failure on 2026-08-02, 2026-05-20, 2026-01-11, 2025-10-30 (inside), 2025-06-14, 2025-03-01 (outside); open CAPA on a loose power cable | S2 O4 capa | S2 O3 medium capa | O recounted: 4 inside + 1 = 5 → O3 (class unchanged) |
| P3 | Infusion pump: nurse said the occlusion alarm did not sound; the maker tested the pump (meets specification) and the log shows the alarm sounded with the volume at the minimum the user chose; no patient effect | S2 O1 no_action | S2 O1 low no_action | Agreed; `correction_only` defensible on usability grounds |
| P4 | AED showed "charged" but did not deliver the shock during resuscitation; the patient died. One similar event 2026-02-10; no CAPA | S5 O2 capa | S5 O2 high capa | Agreed |
| P5 | Central venous catheter tip separated on removal; fragment retrieved with a snare under fluoroscopy. Same failure 2026-07-01, 2026-03-22, 2025-12-05 (inside), 2025-04-18 (outside); open CAPA-21 on tip separation at the bonded joint | S3 O3 duplicate CAPA-21 | S4 (or 3) O3 duplicate CAPA-21 | Same outcome with either severity |

The PO first gave S and O only; Claude explained that the risk class is arithmetic (and computed
by Claude from S and O), while the outcome and its reason are the PO's judgment.
