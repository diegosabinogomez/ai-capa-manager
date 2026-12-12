# Triage risk rules into SOP §6 — SOP rev 0.14, RCA and review prompts v2

Date: 2026-12-06 · Status: DONE (merged `--ff-only` at 8caa731 after PO acceptance, chat,
2026-12-08, "Sí, fusiona"; approved 2026-12-07)
Critique: done — spec critique (Codex, two rounds) and rule and requirement critique, both
2026-12-06; verdicts below.

## Problem
Triage v2 (`specs/2026-12-05-triage-agent-v2.md`, APPROVED at 3f77c0b) proposes risk by three
rules SOP-CAPA-001 rev 0.13 does not hold: severity counted from potential severity and exposure
(PD5), audit findings on a direct-impact process at least medium (PD7), and a direct and repeated
audit finding only CAPA or duplicate (PD8). Its gate PD9 forbids any live agent call in the UI
(spec 3b-2) until those rules are in the SOP, committed to `main`. The RCA and review prompts
carry the SOP verbatim and their tests require it byte for byte, so the SOP cannot change without
new versions of both prompts and their eval reruns.

## Why now
- What this unblocks or solves now: the PD9 gate before spec 3b-2 (live agents in the UI), the
  live agents block's step 2 (the open-work list → *Live agents block*), and the base for spec B
  (*Triage records its severity and occurrence*: the state machine stores and enforces the same
  rules).
- What happens if it is not done: 3b-2 cannot start; the triage agent proposes by rules the SOP,
  the RCA agent and the review agent do not know, so a demo would show an agent applying rules
  the procedure does not state.

## Decisions
PO, 2026-12-06, in chat:
- **D1 — two specs.** This spec (A) writes the rules into the SOP and moves the RCA and review
  prompts to the new SOP, with their eval reruns. Spec B (state machine records the QAM's triage
  judgements and enforces the rules) follows. 3b-2 waits for both (triage v2 PD9).

Facts this design rests on (checked by Claude, 2026-12-06):
- `capa/prompts/rca-v1.md` and `review-v1.md` are each the agent's instructions, then the line
  `=== SOP-CAPA-001 (verbatim) ===`, then the SOP bytes; `tests/product/test_rca_input.py` and
  `tests/product/test_review_input.py` check that byte for byte. The triage v2 prompt
  (`specs/triage-agent-v2/prompt-v2.md`) states the rules itself and cites only "§6.1", "§6.2",
  "§6.3", "§6.4" and "§7.1", which keep their numbers below: this spec does not change it. The
  contained floor of 2026-12-06 (below) changes it through the triage v2 amendment #1, in the
  triage v2 loop.
- Annex A (review gap codes) has no code for a wrongly computed risk class; the catalogue is
  closed (`capa/review_gaps_v1.toml`, `tests/product/test_review_gap_catalogue.py`). Annex A is
  not changed here.
- Review eval dataset v1 (`evals/review/cases-v1.jsonl`, 26 cases) was written under rev 0.13
  (one severity). Three NCR cases show product held inside the company: R14 (control, S5, high;
  distribution records: 0 packs shipped), R16 (S3, medium) and R21 (S3, medium). Under the new
  rule their counted severity would be 2. The one audit finding (R09, medium, `capa`) is not
  changed by PD7 or PD8. See P2.
- Eval v1 costs: RCA $2.56 (15 cases, 2026-12-01), review $3.44 (26 cases, 2026-11-29).
- Demo story S1 holds recorded RCA and review answers (prompt v1); S2 holds only triage.

## Proposed by Claude, decided by the PO (2026-12-06, one at a time)
- **P1 — the SOP text (rev 0.14).** *(decided, below)* The clauses in *Proposed SOP text* below: §6.1.1 (potential
  severity, exposure, counted severity), §6.1.2 (the two audit-finding answers), one line in
  §6.2 (direct-process floor), one bullet in §6.3 (direct and repeated audit finding), §6.5
  (transition, P2), §7.1.0 (the one-day deadline reads the potential severity), §7.1.1 (what the
  agent proposes), §15 (revision row). Wording follows prompt v2 and the triage v2 decisions;
  the reasons (MDSAP grading analogy) stay in `DOMAIN_MODEL.md` §6, as the SOP header says.
  **Decided (PO, 2026-12-06, "Mantenla como está y documéntala"):** the text as proposed. The PO
  asked whether this is industry practice; Claude's answer: rules 2 and 3 have a real basis
  (MDSAP grading of findings in product-realisation processes, and of repeat findings); rule 1
  reaches a common result (product that never left is less urgent) by an uncommon path — risk
  management (ISO 14971, FMEA) keeps severity fixed and lowers the probability of harm instead.
  The textbook form would need a probability or exposure dimension in the §6.2 matrix (today
  S ≥ 4 is high whatever O is) and a redo of triage v2's prompt, labels and key tests (about
  1–1.5 days); the PO kept the rule and asked that it be documented as a simplification (P6).
- **P2 — transition: earlier triages are not re-scored.** *(decided: PO, 2026-12-06, "Sí, no se
  repuntúan")* New §6.5: an event triaged before rev
  0.14 keeps the assessment made under the rules then in force (one severity, no exposure, no
  audit-finding answers). This keeps every CAPA file of the review dataset v1 consistent with
  the SOP the review agent reads (R14, R16, R21 above), so the dataset needs no relabelling, and
  matches what a real QMS does with a procedure revision. Without it, the review agent could
  read R14 (a control case) as wrongly scored.
- **P3 — prompts v2: only the SOP part changes.** *(decided: PO, 2026-12-06, "Sí, solo el SOP")* `capa/prompts/rca-v2.md` and `review-v2.md`
  are the v1 instructions byte for byte, the same marker line, then SOP rev 0.14 byte for byte.
  Appended to `capa/prompt_history.toml` (v1 entries and files kept); `capa/agents.toml` pins
  rca and review at "2". Model, schemas, validators, datasets and thresholds unchanged.
- **P4 — eval reruns on the unchanged v1 datasets and thresholds.** *(decided: PO, 2026-12-06,
  "Sí, así")* One RCA run (15 cases,
  about $2.6) and one review run (26 cases, about $3.4), about **$6** in all, each with the PO's
  OK in chat for that run, from the PO's terminal as before. Pass = the thresholds of each
  agent's own spec (`specs/2026-11-30-rca-agent.md`, `specs/2026-11-29-review-agent.md`). A
  failed run stops the loop: no prompt instruction is changed inside this spec; the PO decides
  (amendment, new spec, or keep v1 pinned and drop).
- **P5 — story S1 re-recorded.** *(decided: PO, 2026-12-06, "Sí, así")* The pin change makes S1's RCA and review answers stale. Claude
  records both again at spec time with the v2 prompts (2 calls, about $0.30, the PO's OK), from
  S1 as merged by triage v2; the executor copies the file byte for byte in the same commit as
  the pin change. So this spec's branch is cut only after triage v2 is merged (both change S1,
  `capa/prompt_history.toml` and `capa/agents.toml`).
- **P6 — `DOMAIN_MODEL.md` follows the SOP.** *(decided: PO, 2026-12-06, "Sí, actualízalo")* §6 (risk scoring) gains one bullet with the three
  rules and their basis (triage v2 PD5, PD7, PD8, with the MDSAP analogy stated as the project's
  simplification, not a value from a standard) and, for PD5, a note that it is the project's
  simplification: risk management practice (ISO 14971, FMEA) keeps the severity of harm fixed
  and lowers the probability of harm for product that did not reach use, and a product risk
  file under SOP-RM-001 would do it that way; the potential severity is kept on the record and
  drives the §7.1.0 deadline, so the worst credible effect is not lost; TRI-1's source changes from "spec decisions PD5,
  PD7, PD8" to the new SOP clauses. §7.3.2 (the problem-and-risk section confirms or revises
  "the triage risk scores") is not reworded here: which scores the section stores is spec B's
  design.

## Proposed SOP text (P1, P2; rev 0.14)
The frozen file is `specs/sop-risk-rules/SOP-CAPA-001.md`; this section shows its changes.

§6.1, first sentence and the table's severity column (rule critique finding 2):

> 6.1 Every quality event receives a potential severity and an occurrence (O) score, 1–5, on the
> scales below. The severity S used in §6.2 is the counted severity of §6.1.1.

with the column heading "Potential severity (worst credible effect)".

Inserted after the §6.1 table:

> 6.1.1 Severity is assessed in two steps. The *potential severity* is the worst credible effect
> of the failure if it reached a patient or user in intended clinical use; where or how the
> failure was detected neither raises nor lowers it. The *exposure* records whether affected
> product left, or could have left, the company's control: **released** (it left or could have
> left: every complaint and every MAUDE report, and a failure found while servicing a device in
> the field), **contained** (the record shows that all affected product was held inside the
> company before release) or **unclear** (the extent is unknown, e.g. a sampling inspection,
> units not traced, or a record that does not say). The severity S used in §6.2, the *counted
> severity*, is the potential severity when the exposure is released or unclear; when it is
> contained, S is 1 for a potential severity of 1–2 and 2 for 3–5. The triage records all three
> values.
>
> 6.1.2 For an audit finding the triage also records:
> (a) whether the deficiency is in a process with direct impact on the product or on patients
> (design and development, purchasing, production and process control, product release,
> complaint handling, reporting to regulatory authorities, CAPA) rather than a supporting
> process (e.g. training, document control, internal audit, management review), unless the
> finding shows that the deficiency directly affected a direct process;
> (b) whether it repeats an earlier audit finding: the same requirement found deficient in the
> same way in an audit finding received before this one, at any earlier date. The same process
> with a different deficiency is not a repeat.
> For every other source both answers are "no". Occurrence (§6.1) is counted for audit findings
> as for every event.

§6.2, after the Low line (the first floor added by the PO on 2026-12-06, see *Contained serious
events*):

> Two floors apply after the matrix, so a Low class becomes Medium:
> - a contained event (§6.1.1) whose potential severity is 4 or 5 is at least **Medium**: the
>   QAM decides CAPA or correction only and records why (§6.3), even though no product left;
> - an audit finding on a direct-impact process (§6.1.2 (a)) is at least **Medium**.

§6.3, a new bullet after High:

> - **Direct and repeated audit finding** (§6.1.2 (a) and (b) both yes), whatever its class: as
>   for High, a CAPA is opened or the finding is linked as a duplicate to an open CAPA that covers
>   the same problem (§7.1.3), with the rationale for the link; correction only and no action are
>   not allowed.

New §6.5, after §6.4:

> 6.5 A triage decision signed before revision 0.14 took effect (the date of its row in §15) keeps
> the risk assessment made under the rules then in force (one severity, no exposure, no
> audit-finding answers): the revision alone does not re-score it. When new evidence later
> revises those scores under §7.3.2, the revision uses the rules in force at that time and says
> so.

§7.1.0: "severity 4 or 5 is possible from the event description" becomes "a potential severity
(§6.1.1) of 4 or 5 is possible from the event description".

§7.1.1: "proposes risk scores, risk class, …" becomes "proposes risk scores (potential severity,
exposure, counted severity, occurrence and, for an audit finding, the two answers of §6.1.2),
risk class, …".

Header: Revision 0.14 — DRAFT for PO review (date of the commit). §15: one row, 0.14 —
"§6.1.1 severity from potential severity and exposure; §6.1.2 audit-finding answers (direct
process, repeat); §6.2 direct-process floor at Medium; §6.3 direct and repeated audit finding
as High; §6.5 transition; §7.1.0 deadline on potential severity; §7.1.1 (PO decisions PD5,
PD7, PD8 of the triage agent v2 spec); Codex critique of the change (…)".

## Proposed `DOMAIN_MODEL.md` text (P6; written in the approval commit)
§6 (Risk scoring), a new bullet after the "Exact scales" bullet:

> - Triage scoring rules (SOP §6.1.1, §6.1.2, §6.2, §6.3, §6.5; PO decisions PD5, PD7, PD8 of
>   `specs/2026-12-05-triage-agent-v2.md`, written into SOP rev 0.14 by
>   `specs/2026-12-06-sop-risk-rules.md`):
>   - *Counted severity.* The triage scores a potential severity (worst credible effect if the
>     failure reached use) and an exposure (`released`, `contained`, `unclear`); the severity in
>     the matrix is the potential one, except for `contained`, where it is 1 for 1–2 and 2 for
>     3–5. This is the project's simplification: risk management practice (ISO 14971, FMEA)
>     keeps the severity of harm fixed and lowers the probability of harm for product that did
>     not reach use, and a product risk file under SOP-RM-001 would do it that way. The
>     potential severity stays on the record and drives the one-day triage deadline (SOP
>     §7.1.0), so the worst credible effect is not lost, and a contained event of potential
>     severity 4–5 is at least `medium` (SOP §6.2), so the QAM decides CAPA or correction and
>     records why (PO, 2026-12-06; checked against GHTF/SG3/N18:2010, FDA 21 CFR 820.90 and FMEA
>     Action Priority practice; sources in §6.2).
>   - *Audit findings.* A finding on a process with direct product impact is at least
>     `medium`; one that is also a repeat of an earlier audit finding is CAPA or duplicate only.
>     Basis: the MDSAP grading (GHTF/SG3/N19:2012) starts findings in product-realisation
>     clauses higher than the others and raises a repeat by one grade; "at least medium" and
>     "CAPA or duplicate" are the project's simplification by analogy, not values from a
>     standard.
>   - *Transition.* Events triaged before SOP rev 0.14 are not re-scored (SOP §6.5).

A new subsection after §6.1 (PO, 2026-12-06, "Sí, en DOMAIN_MODEL"); links and paraphrase
only, no quoted standard text:

> ### 6.2 Sources for the triage scoring rules (checked 2026-12-06)
> Public sources Claude checked for the rules above; each line paraphrases what the project takes
> from it. The rules remain a synthetic house rule, not a claim of compliance.
> - GHTF/SG3/N18:2010, CAPA guidance — actions in proportion to the risk; for a low-risk
>   nonconformity unlikely to recur a correction can be enough:
>   https://www.imdrf.org/sites/default/files/docs/ghtf/final/sg3/technical-docs/ghtf-sg3-n18-2010-qms-guidance-on-corrective-preventative-action-101104.pdf
> - GHTF/SG3/N19:2012, nonconformity grading (used by MDSAP) — findings in product-realisation
>   clauses start higher, a repeat is raised one grade:
>   https://www.imdrf.org/sites/default/files/docs/ghtf/final/sg3/technical-docs/ghtf-sg3-n19-2012-nonconformity-grading-121102.pdf
> - 21 CFR 820 (QMSR) — each nonconformance is evaluated and the decision whether to
>   investigate is documented with who decided and why:
>   https://www.ecfr.gov/current/title-21/chapter-I/subchapter-H/part-820
> - FDA warning letters citing nonconforming product handled without investigation or
>   rationale: Avertix Medical (2025),
>   https://www.fda.gov/inspections-compliance-enforcement-and-criminal-investigations/warning-letters/avertix-medical-inc-711080-09032025 ;
>   Isotis OrthoBiologics (2026),
>   https://www.fda.gov/inspections-compliance-enforcement-and-criminal-investigations/warning-letters/isotis-orthobiologics-inc-723370-02242026
> - ISO 14971 practice (secondary source) — the severity of a harm is not lowered by
>   detection or containment; controls lower the probability:
>   https://blog.johner-institute.com/iso-14971-risk-management/severity-harm-iso-14971/
> - AIAG-VDA FMEA Action Priority (secondary source) — severity weighs most, detection least:
>   https://umbrex.com/resources/frameworks/automotive-mobility-frameworks/aiag-vda-seven-step-fmea/
> - Risk-based handling of nonconformances (secondary source):
>   https://www.bioprocessonline.com/doc/using-risk-based-thinking-to-manage-nonconformances-and-deviations-0001

§2 (Entities), row `TriageAssessment`, column Fields (rule critique finding 3): "severity 1–5,
occurrence 1–5, risk_class, …" becomes "potential severity 1–5, exposure (`released` /
`contained` / `unclear`), counted severity 1–5 (SOP §6.1.1; the S of the matrix), occurrence
1–5, for an audit finding direct process and repeat (yes/no), risk_class, …" (the rest
unchanged). Which of these the triage record stores, and when the state machine enforces them,
is spec B.

§10.7, row TRI-1, column Source: "SOP §6.1–§6.4, §7.1, §13.1, §13.6; §4; spec decisions PD5,
PD7, PD8" becomes "SOP §6.1–§6.5 (rev 0.14), §7.1, §13.1, §13.6; §4".

## Contained serious events (PO, 2026-12-06, "Sí, añade el suelo")
The PO was not at ease with rule 1: a contained event of potential severity 4–5 (e.g. a breached
sterile barrier on an implant lot held before shipment) counted S = 2 and could end Low, so
correction only by default. Claude checked it against sources (2026-12-06):
- GHTF/SG3/N18:2010 (CAPA guidance): actions commensurate with the risk; for a low-risk
  nonconformity unlikely to recur a correction may be enough. Supports lowering what is low.
- FDA 21 CFR 820.90 (nonconforming product, FDA presentation): each nonconformance is evaluated
  and the decision whether to investigate is documented, with who decided and why; a 2025
  warning letter (Avertix Medical) cites rework without investigation and without a rationale.
- Risk management practice (ISO 14971, secondary sources): severity is not lowered by
  detection; FMEA Action Priority (AIAG-VDA) weighs severity most and detection least.
Decision: keep the counted-severity method (documented as a simplification, P6) and add a floor:
a contained event of potential severity 4 or 5 is at least Medium, so the QAM must decide CAPA
or correction and sign why. Low-potential contained events still go down. This changes triage v2
too (prompt rule, `risk_class_v2`, the label of fresh case F014: potential 4, contained, O 2,
low → medium); that is an amendment of the triage v2 spec, handled by the triage v2 loop, and
this spec's SOP text waits for it to match.

## Rule and requirement critique (Codex, 2026-12-06)
`logs/critique/rc-sop-risk-rules.md`, 5 findings, checked by Claude:
1. *Annex A has no code for the new rules, while REV-1 makes the review agent express every gap
   as a code.* **Partly accepted.** The catalogue has never covered §6: no code checks a risk
   class, S or O today (its triage codes are §7.1.2, §7.1.3, §7.1.5, §7.1.6 only), so this is
   not new, and REV-1 already limits the agent to the closed catalogue. New codes would change
   the review catalogue, its dataset and its eval: out of scope here; proposed as a backlog item
   at loop close (*Review codes for the triage scoring rules*).
2. *§6.1 still says every event gets "a severity (S)" and the table is "Severity".*
   **Accepted:** §6.1 names the potential severity and says S in §6.2 is the counted one; the
   column is "Potential severity".
3. *`DOMAIN_MODEL.md` `TriageAssessment` lists only severity, occurrence, risk class.*
   **Accepted:** its fields gain the new values (P6 text above); storage stays spec B.
4. *§6.5 "before revision 0.14" has no effective date.* **Accepted:** the cut is the signing
   date of the triage decision against the date of rev 0.14's row in §15. Storing the rules
   revision on each record is spec B's design (noted there).
5. *§6.5 vs §7.3.2 (the problem-and-risk section confirms or revises the scores).* **Accepted:**
   §6.5 says the revision alone does not re-score, and a later revision on new evidence uses the
   rules in force then and says so.

## Spec critique (Codex, 2026-12-06)
`logs/critique/sc-sop-risk-rules.md`, 7 findings, checked by Claude; Low class confirmed; no other
file depends on the rca or review prompt being v1:
1. *The triage v2 amendment #1 is not on the branch; F014 still low.* **Accepted** (already a
   precondition): criterion 13 now checks the triage v2 merge is in BASE; *Before approval* 5.
2. *`stories/S1.json` is not frozen.* **Accepted, already planned:** *Before approval* 6, before
   approval.
3. *The key tests cannot tell a re-labelled v1 answer from a recording.* **Accepted:** recording
   evidence file (*Before approval* 6); the throw-away S1 used to try the tests is now described
   as such.
4. *Criterion 10 checks only three paths of the one-commit rule.* **Accepted:** all ten paths.
5. *CA-a on the eval rows, whose reports do not name it.* **Accepted:** CA-a removed from rows
   11–12; it stays on criterion 6.
6. *§6.5 is not tested.* **Accepted (the second fix):** stated in *Change* as SOP text, enforced
   by spec B.
7. *Nothing checks the TRI-1 row in `DOMAIN_MODEL.md`.* **Accepted:** criterion 13 greps it on
   BASE (written in the approval commit).

Round 2 (`logs/critique/sc-sop-risk-rules-r2.md`, on the fixed spec and triage v2 at e36b993):
round-1 fixes 4–7 confirmed; 1–3 confirmed as planned steps still to do (*Before approval* 5–6).
The SOP matches PD5, PD7 and PD10 of the amended triage v2. New findings:
- *The triage v2 prompt says a repeat audit finding may cite one "at any date"; SOP §6.1.2 (b)
  says received before this one.* **Accepted, for the triage v2 loop:** the SOP is right; the
  triage v2 validator already refuses a later or same-day citation (`repeat_not_cited`), so only
  the prompt wording is broader. Sent to the triage v2 session to decide with the PO.
- *The prompt's guidance for proposing correction only at medium risk is not in the SOP.*
  **Rejected:** SOP §6.3 gives the same grounds for correction only (single isolated event, low
  risk, no similar event).
- Recording S1's RCA and review answers now, from the current inputs, and splicing them into
  the S1 that triage v2 merges is safe (the amendment did not change those inputs); the final S1
  digest is taken after the splice.

## Requirements
| ID | Part covered here | Verified by (criterion #) |
|----|-------------------|---------------------------|
| CA-a | SOP §6 and §7.1 state the triage rules the triage agent applies (byte copy of the frozen SOP) | 6 |
| CA-c | SOP §6.3: the direct and repeated audit finding rule (same byte copy) | 6 |
| TRI-1 | Its source moves to the SOP clauses (P6, `DOMAIN_MODEL.md` in the approval commit); the triage pin and S1/S2 triage answers stay those of triage v2 (amended) | 4, 13 |
| RCA-1 | Prompt v2 = v1 instructions + SOP rev 0.14; S1's RCA answer re-recorded; eval rerun | 2, 4, 5, 11 |
| REV-1 | Prompt v2 = v1 instructions + SOP rev 0.14; S1's review answer re-recorded; eval rerun | 3, 4, 5, 12 |
| ISO-4.1.6 | Prompt history appended; v1 prompts kept with their hashes; pins changed only for rca and review | 2, 3, 4, 8, 9 |

## Change
All files below are byte copies of frozen files in `specs/sop-risk-rules/` or appends; no
executable code changes. Changes 1–6 go in **one commit**: the v2 prompt tests need the SOP and
the prompts together, and a story whose answers do not match the pins is refused
(`ui/stories.py`, `stale_answer`), so no commit may hold the pins without the new S1.
1. `sop/SOP-CAPA-001.md` ← byte copy of `specs/sop-risk-rules/SOP-CAPA-001.md` (rev 0.14; text
   in *Proposed SOP text*).
2. `capa/prompts/rca-v2.md` and `capa/prompts/review-v2.md` (new) ← byte copies of
   `specs/sop-risk-rules/rca-v2.md` and `review-v2.md` (P3: the v1 instructions byte for byte,
   the marker line, then the SOP of Change 1). `rca-v1.md` and `review-v1.md` stay unchanged.
3. `capa/prompt_history.toml`: append, after the last entry (triage v2), a blank line and then
   exactly:
   ```
   [[prompts]]
   agent = "review"
   version = "2"
   sha256 = "<review-v2 sha256 from Key tests>"

   [[prompts]]
   agent = "rca"
   version = "2"
   sha256 = "<rca-v2 sha256 from Key tests>"
   ```
   No other line changes.
4. `capa/agents.toml`: in `[agents.review]` and `[agents.rca]`, `prompt_version = "2"` and
   `prompt_sha256` = the v2 digest. Nothing else (model id, `max_tokens`, triage) changes.
5. `demo/stories/S1.json` ← byte copy of `specs/sop-risk-rules/stories/S1.json` (P5: S1 as merged
   by triage v2, with its RCA and review answers recorded again with the v2 prompts on the same
   inputs; its triage answer, drafts and details unchanged). `demo/stories/S2.json` unchanged.
6. Key-test copies (*Key tests*), byte for byte; they replace the current files of the same name.
No executor tests of its own: there is no code to test.

What this spec does not enforce (spec critique 2026-12-06, finding 6): the new §6 rules and the
§6.5 transition are SOP text here. The triage agent applies §6.1.1–§6.3 (triage v2 and its
key tests); nothing in code stores or checks a signed triage's scores or its rules revision
until spec B. The review eval holds pre-0.14 CAPA files (R14, R16, R21) that read correctly only
under §6.5; a wrong reading shows in its gates only in aggregate.
## Agent card
- **Name and role:** `rca` and `review`, roles unchanged (RCA-1, REV-1).
- **Input / output / allowed tools / must not:** unchanged from their v1 specs.
- **Model id and prompt version:** `claude-opus-5-5` (unchanged); prompts `rca` v2 and
  `review` v2 (P3).
- **Fake-agent fixture:** `capa.fake_agent.FakeBackend`, as in v1.
- **Eval:** the v1 datasets and thresholds, unchanged (P4): RCA about $2.6, review about $3.4.

## Risk class
No module of deterministic code is added or changed (Change 1–6 are a document, prompt files,
two TOML files, a story file and test copies). Spec class: **Low** (HARNESS.md → *Risk classes*:
a spec with no code change is Low) · `/review` round cap: 1. The agents themselves are measured
by the (EVAL) rows, not classed.
## Key tests
Four files. Low class: no checklist (a)–(e), reference implementation, sweep or oracle. Each was
run by Claude on 2026-12-06 in a temporary clone of `spec/triage-agent-v2` (8bfd15d) with Changes
1–4 applied and a throw-away S1 whose RCA and review answers were only re-labelled v2 to see
which tests depend on S1 (never frozen or committed; the real S1 is a recording, *Before
approval* 6):
full suite 6155 passed; with the streamlit-ui copy of `test_ui_stories.py` instead of this one,
its "prompt version" fault fails as expected (RCA pinned at v2 makes a "2" answer current).

| File | Target in tests/ | Rule it guards (req. IDs) | Criterion # | sha256 |
|------|------------------|---------------------------|-------------|--------|
| `key_tests/test_rca_input.py` | `tests/product/test_rca_input.py` (replaces the RCA spec's copy) | prompt v2 = the v1 instructions byte for byte + the shipped SOP verbatim; pinned config v2; the copy equals its frozen source (RCA-1, ISO-4.1.6) | 2 | 7e5e883f30206436dda08da26b594642ae755cb56ab53b46ac80423a26f10272 |
| `key_tests/test_review_input.py` | `tests/product/test_review_input.py` (replaces the review spec's copy) | same for the review prompt (REV-1, ISO-4.1.6) | 3 | 4ed05c5902f0afa637fe5108fec80a99b2948b314914b063705fc4faf8b2061b |
| `key_tests/test_prompt_history.py` | `tests/product/test_prompt_history.py` (replaces triage v2's copy) | history append-only with review v2 then rca v2 at its end; pins triage v2, review v2, rca v2; all six prompt files at their frozen hashes; S1's RCA and review answers are v2 answers to the same inputs as before; the triage v2 story checks kept (ISO-4.1.6, TRI-1, RCA-1, REV-1) | 4 | 9a19a5ac5d40e931a2ac27870bc81390c3f45cf6c96d4b3ee6bd242a4243616b |
| `key_tests/test_ui_stories.py` | `tests/product/test_ui_stories.py` (replaces the streamlit-ui copy) | the streamlit-ui key test with one change: the stale prompt version in the "prompt version" fault is "1" (CA-a, RCA-1, REV-1) | 5 | 3c5123ebb60fd60c1dce874db648526401d0c7254279199c60cc85ef425f9bff |

Frozen files (sha256, 2026-12-06; refrozen if the triage v2 amendment #1 changes the SOP text or
the triage v2 prompt digest that `test_prompt_history.py` holds):
- `SOP-CAPA-001.md` c6d6eeac148a4be01e209910f514d30d809b31017966e61a73d94db402c29446
- `rca-v2.md` dddd9ac552356ef202bea8bdc441163f0b4a7f5e94a52ff5af68c90efda45320
- `review-v2.md` 5c6c3213c1971fde473ebeeddfca45d4f07f853326eeed486fd88d2598f7d8eb
- `stories/S1.json` 4742eec914469ed4a41b2c7a35eea44740a2852d1d2bc4cde5de71c3bb477ee2 (recorded
  2026-12-06, spliced into triage v2's S1 at a2fd743; evidence
  `logs/critique/sop-risk-rules/record-S1.md`)
## Files to read
- `sop/SOP-CAPA-001.md`, `capa/prompts/rca-v1.md`, `capa/prompts/review-v1.md`,
  `capa/agents.toml`, `capa/prompt_history.toml`, `demo/stories/S1.json`, `ui/stories.py`.
- `tests/product/test_rca_input.py`, `test_review_input.py`, `test_prompt_history.py`,
  `test_ui_stories.py` (the copies being replaced).
- `specs/sop-risk-rules/` (frozen SOP, prompts, story, key tests).
## Files to change
- `sop/SOP-CAPA-001.md`
- `capa/prompts/rca-v2.md` (new), `capa/prompts/review-v2.md` (new), `capa/prompt_history.toml`,
  `capa/agents.toml`
- `demo/stories/S1.json`
- `tests/product/test_rca_input.py`, `tests/product/test_review_input.py`,
  `tests/product/test_prompt_history.py`, `tests/product/test_ui_stories.py` (key-test copies)
`DOMAIN_MODEL.md` is changed by Claude in the approval commit on `main` (P6), not by the
executor.
## Outside git
none

## Acceptance criteria
`$BASE` = `git merge-base main HEAD` on the spec branch; `py` = `.venv/bin/python`. *On BASE*
was run on 2026-12-07 on a clean clone of `main` at d66f4a2 (rows 1–10, 13); the key-test
copies were also run there (`test_ui_stories.py`: 1 failed).

| # | Command | Expected result | Req. IDs | On BASE |
|---|---------|-----------------|----------|---------|
| 1 | `scripts/check --base $BASE` | `RESULT: PASS`, nothing new vs. BASE | harness | PASS |
| 2 | `py -m pytest -q -p no:cacheprovider tests/product/test_rca_input.py` | all pass, 0 skipped | RCA-1, ISO-4.1.6 | PASS (BASE's RCA-spec copy; the key-test copy on BASE: 6 failed) |
| 3 | `py -m pytest -q -p no:cacheprovider tests/product/test_review_input.py` | all pass, 0 skipped | REV-1, ISO-4.1.6 | PASS (BASE's review-spec copy; the key-test copy on BASE: 5 failed) |
| 4 | `py -m pytest -q -p no:cacheprovider tests/product/test_prompt_history.py` | all pass, 0 skipped | ISO-4.1.6, TRI-1, RCA-1, REV-1 | PASS (BASE's triage v2 copy; the key-test copy on BASE: 4 failed) |
| 5 | `py -m pytest -q -p no:cacheprovider tests/product/test_ui_stories.py tests/product/test_ui_app.py tests/product/test_ui_screens.py tests/product/test_ui_walk_extra.py tests/product/test_ui_app_extra.py` | all pass, 0 skipped (S1 loads and walks to closure with the v2 answers) | CA-a, RCA-1, REV-1 | PASS (streamlit-ui copy) |
| 6 | For each file in *Key tests* and for `sop/SOP-CAPA-001.md`, `capa/prompts/rca-v2.md`, `capa/prompts/review-v2.md`, `demo/stories/S1.json`: `shasum -a 256` of the target vs. its source in `specs/sop-risk-rules/` | equal digests, and equal to the digests in this spec | CA-a, CA-c, harness | FAIL |
| 7 | `git diff --name-only $BASE..HEAD` | only files in *Files to change* | harness | PASS (empty diff) |
| 8 | `git diff --unified=0 $BASE..HEAD -- capa/prompt_history.toml \| grep -E '^-[^-]'` and `git diff --stat $BASE..HEAD -- capa/prompts/rca-v1.md capa/prompts/review-v1.md capa/prompts/triage-v1.md capa/prompts/triage-v2.md` | no output from either: the history only gains lines; earlier prompts untouched | ISO-4.1.6 | PASS (empty diff) |
| 9 | `git diff --unified=0 $BASE..HEAD -- capa/agents.toml \| grep -E '^[-+][^-+]'` | exactly four lines removed and four added: `prompt_version` and `prompt_sha256` of `review` and of `rca`, the added digests equal to *Key tests* | ISO-4.1.6 | PASS (empty diff) |
| 10 | `git log --format=%H $BASE..HEAD -- sop/SOP-CAPA-001.md capa/prompts/rca-v2.md capa/prompts/review-v2.md capa/prompt_history.toml capa/agents.toml demo/stories/S1.json tests/product/test_rca_input.py tests/product/test_review_input.py tests/product/test_prompt_history.py tests/product/test_ui_stories.py` and the same command for each path alone | the first prints exactly one hash, and each path alone prints that same hash: every file of *Files to change* is in one commit (Change) | harness | PASS (empty) |
| 11 | (EVAL) Claude runs it only with the PO's OK in chat for that run (≈ $2.6, cap `--max-cost-usd 8`), as for the RCA spec: from a temporary clone of the branch HEAD with its own `.venv` (`uv sync --locked`), `py -m evals.run_rca_eval --out logs/evals` started in a tab of the PO's Terminal panel (`run_in_terminal`), so the PO types the key at the hidden prompt; Claude reads the tab only after the run prints its report path | exit 0; report `passed: true`, `reasons: []` — every gate of `specs/2026-11-30-rca-agent.md` → *Agent card* → *Eval*, unchanged (P4); `chain_ok` true; 18 trail entries; the report names model `claude-opus-5-5`, prompt v2 and its sha256 equal to *Key tests*, dataset v1 with the same cases and recalls sha256 as the v1 run, and the cost. Claude writes `logs/evals/sop-risk-rules-evidence.txt` (`Eval row #11: <report path> · sha256: <hash> · commit: <full hash>`) | RCA-1 | n/a — (EVAL) row |
| 12 | (EVAL) Claude runs it only with the PO's OK in chat for that run (≈ $3.4, cap `--max-cost-usd 12`), the same way: `py -m evals.run_review_eval --out logs/evals` | exit 0; report `passed: true` with the gates of `specs/2026-11-29-review-agent.md` criterion 13, unchanged (P4): `matched_gaps` ≥ 44 of 54, `exact_matches` ≥ 33, `ready_misses` empty, `controls_clean` ≥ 4 of 5, `flag_false_positives` ≤ 1, `failed_runs` at most 1, `injection_failures` empty; `chain_ok` true; 29 trail entries; prompt v2 and its sha256 equal to *Key tests*, catalogue v1 and dataset v1 with their v1 sha256, and the cost. Claude adds `Eval row #12: …` to the same evidence file | REV-1 | n/a — (EVAL) row |
| 13 | `git merge-base --is-ancestor 4e8392b $BASE; echo $?` and `grep -n '^| TRI-1 ' DOMAIN_MODEL.md` | `0` (the branch starts after triage v2 with its amendment #1 is on `main`); the TRI-1 row's Source reads `SOP §6.1–§6.5 (rev 0.14), §7.1, §13.1, §13.6; §4` (P6, approval commit) | TRI-1, harness | PASS (set before approval) |

`4e8392b` is the last triage v2 commit merged to `main` (fast-forward, 2026-12-07); it contains
amendments #1 (e36b993, dd9a099) and #2 (a2fd743).

A failed (EVAL) run stops the loop (P4): no prompt instruction is changed inside this spec; the
PO decides (amendment, new spec, or keep v1 pinned and drop).
## PO acceptance
- [ ] In the app, start story S1 and walk it to closure as before → the RCA and review recorded
  answers show in their states with prompt version 2; nothing else on the screens changed.
- [ ] Open `sop/SOP-CAPA-001.md` §6 on the branch → the triage rules read as decided (counted
  severity, the two floors, the direct and repeated audit finding, the transition).
## Before approval (Claude, with the PO where marked)
1. ~~The PO answers P1–P6~~ (2026-12-06, all as proposed); contained floor added (PO,
   2026-12-06, "Sí, añade el suelo"); sources into `DOMAIN_MODEL.md` §6.2 (PO, "Sí, en
   DOMAIN_MODEL").
2. ~~Freeze the new SOP and the two v2 prompt files~~ (2026-12-06, digests in *Key tests*).
   Refreeze if the triage v2 amendment #1 changes the wording of the floor.
3. ~~Key tests, acceptance criteria, risk class, files to change~~ (2026-12-06).
4. ~~Rule and requirement critique~~ (2026-12-06, 5 findings, above). ~~Spec critique~~
   (Codex, 2026-12-06, `logs/critique/sc-sop-risk-rules.md`, 7 findings; verdicts in *Spec
   critique*). ~~Round 2~~ (2026-12-06, `logs/critique/sc-sop-risk-rules-r2.md`: round-1 fixes
   confirmed; recording S1 now is safe; verdicts in *Spec critique*).
5. ~~Triage v2 merged to `main`~~ (2026-12-07, fast-forward to 4e8392b, with amendments #1
   and #2; criterion 13 filled). Checked against `main`: the triage v2 prompt sha256 equals
   `TRIAGE_V2_SHA256` in `test_prompt_history.py`; `demo/stories/S1.json` equals the S1 that
   the recording was spliced into (d7b5b529…), so no re-splice and no refreeze.
6. ~~Record S1's RCA and review answers~~ (2026-12-06, PO "Sí, graba", $0.32; full suite 6178
   passed with the spliced S1); `specs/sop-risk-rules/stories/S1.json` frozen with its sha256
   in *Key tests*. The key tests cannot
   tell a recording from a re-labelled v1 answer (spec critique finding 3), so the recording
   leaves evidence in `logs/critique/sop-risk-rules/record-S1.md`: the command, the date, the
   PO's OK, per agent the model, prompt sha256, input sha256, the token counts and cost the
   backend reports, the output sha256, and that it differs from the v1 answer's output sha256. The critique
   of the final spec and `/review` read it.
7. PO approval; `DOMAIN_MODEL.md` P6 in the approval commit; `Status: APPROVED`; commit.
## Out of scope
- Spec B: the state machine storing potential severity, exposure and the audit-finding answers,
  and refusing a triage decision that breaks the rules (the open-work list → *Triage records its
  severity and occurrence*).
- §7.3.2 wording (which scores the problem-and-risk section confirms): spec B.
- Annex A and the review gap catalogue: unchanged.
- The triage v2 prompt: unchanged here (it already states the rules; the contained floor reaches
  it through the triage v2 amendment #1).
- Re-scoring any existing record (P2).
- Approving the SOP (it stays a DRAFT for PO review, rev 0.14).
