# ai-capa-project — Domain model

Status: **DRAFT — written as a design (2026-11-14), before the implementation.** The repository now
implements this model; the requirement matrix in §10 records what is tested.
Reviewed in 7 external critique rounds (external critique record (not in this repo)); every decision recorded by the PO. Not an approved controlled document. Source of goals and
principles: `CONTEXT.md`. Language: English (code, docs, commits).

Purpose: define what the system models (entities, states, who decides what) before any code or
harness exists. Everything an agent does must map to a transition below; anything that is not a
transition is not allowed.

## 1. Regulatory basis (what the model is "styled on")

- **US:** since **2026-02-02** FDA's Quality Management System Regulation (QMSR) replaces the old
  21 CFR 820 QSR and incorporates **ISO 13485:2016** by reference. CAPA requirements now come from
  ISO 13485 **§8.5.2 (corrective action)** and **§8.5.3 (preventive action)**; complaints from
  §8.2.2; design controls from §7.3. The old section numbers (820.100 CAPA, 820.198 complaints,
  820.30 design controls) no longer exist as such.
  - Consequence for the eval set: warning letters / 483s **before** 2026-02-02 cite 820.100;
    newer ones cite QMSR / ISO 13485 clauses. The review agent's requirement list maps both.
  - `CONTEXT.md` updated (PO, 2026-11-12): compliance target and "former 820.100 / 820.30".
- **Compliance target:** designed to *support* compliance with ISO 13485:2016 §8.5 and FDA QMSR;
  not validated for production use (ISO 13485 §4.1.6 software validation is the manufacturer's
  job). Requirement coverage: §10.
- **Risk:** ISO 14971 style (severity × occurrence). House rule, not a claim of 14971 compliance.
- **Records and signatures:** 21 CFR Part 11 *style* (name, date/time, meaning of signature,
  append-only trail). Simulated; the project never claims Part 11 compliance.
- The SOP the agents check against is **synthetic** (`sop/SOP-CAPA-001.md`). The agents
  enforce the SOP; the SOP is what maps to the regulation. This document records design decisions
  and their rationale; the SOP holds the operating rules; both are revised together.

## 2. Entities

| Entity | What it is | Key fields (first cut) |
|---|---|---|
| `QualityEvent` | Any input that may need action | id, source (`complaint` / `ncr` / `audit_finding` / `maude_report` / `trend_signal`), received_at, product, lot/serial, description (untrusted text), attachments |
| `Complaint` | QualityEvent from a customer / user | + device name, date received, device identifiers (UDI), complainant name, address and phone (synthetic), nature and details, any correction and corrective action taken, reply to complainant, reason when not investigated (e.g. similar complaint already investigated), reportable_flag (MDR decision is human), patient_impact |
| `TriageAssessment` | Agent proposal for a QualityEvent | potential severity 1–5, exposure (`released` / `contained` / `unclear`), counted severity 1–5 (SOP §6.1.1; the S of the matrix), occurrence 1–5, for an audit finding direct process and repeat (yes/no), risk_class, proposal (`capa` / `correction_only` / `duplicate_of:<id>` / `no_action`), rationale, cited similar events |
| `CAPA` | The controlled record | id, state (§3), CAPA owner, coordinator (QA Manager), linked events, risk_class, due dates, opened_by, **risk file update** (needed yes/no + reason + SOP-RM-001 record link), signatures |
| `CapaSection` | One part of the CAPA file | type (`problem_risk` / `containment` / `investigation` / `action_plan` / `implementation` / `effectiveness`), author (the CAPA owner unless the QAM assigned another for this section), contributors (name + input), **revision** number, supersedes (previous revision id), status, author signature, QA Manager signature. A reworked section is a new revision; signed revisions never change |
| `Investigation` | RCA work | method (`5_whys` / `ishikawa`; 8D later), hypotheses and verification, root causes (each with an id and its evidence), potential causes (preventive), contributing causes, agent flags (e.g. symptom-as-root-cause) |
| `Action` | One thing to do | type (`correction` / `corrective` / `preventive`), description, owner, due date, status, evidence of completion, **cause id** (root cause or potential cause it addresses), **impact assessment** (adverse effect on compliance / safety / performance: yes/no + reason + evidence), **change type** (`none` / `design` / `process` / `labeling` / `document`), change request ref + status (`submitted` / `approved` / `rejected`) + V&V result, field-action (recall) ref + Part 806 decision, **effectiveness check id(s)**, disposition on cancellation |
| `EffectivenessCheck` | Proof the action worked | action id(s), criterion (metric, baseline, target), data source, window, scheduled_at, early-signal flags and the recorded decision, result (`pass` / `fail` / `inconclusive`), evidence |
| `AuditReview` | Review agent output, per section and at closure (assists the QA Manager; not the internal auditor; signs nothing) | CAPA id, SOP clauses checked, gaps (clause, finding, severity), verdict proposal |
| `Signature` | Human approval | user, role, meaning (`authored` / `approved` / `rejected` / `assigned`; `assigned` = the CAPA's QAM changed the CAPA owner or a section author, SOP §7.1.4), timestamp, comment, record hash |
| `AuditTrailEntry` | Every action, human or agent | seq, timestamp, actor (user or agent + model + prompt version), record, before/after, reason; hash-chained |

Traceability chain: `QualityEvent → TriageAssessment → CAPA → Investigation → Action →
EffectivenessCheck → AuditReview → closure Signature`. Every link is queryable both ways.

## 3. CAPA state machine

Deterministic. Agents run **at** states and produce proposals; only the listed actor can fire a
transition. Model based on the PO's industry experience (2026-11-12): the QA Manager owns the CAPA
process, opens the CAPA, assigns **one CAPA owner** accountable for the whole CAPA, and guides it.
The owner authors every section (the QAM may assign another author for one section by exception,
e.g. the risk manager for problem and risk); contributors (SMEs) give input that is recorded.
Each section is signed by **author + QA Manager** (PO, 2026-11-12).

Gate notation: `[GATE: author + QAM]` = the section author and the QA Manager both sign.
`QAM` = QA Manager, `HoQ` = Head of Quality.

```
QualityEvent received
   │  (Intake agent proposes risk, CAPA vs. correction, duplicates)
   ▼
TRIAGE_REVIEW [GATE: QAM]  (due 1 working day from receipt if high risk is possible, else 5;
                            SOP §7.1.0)
   ├─ no_action ──► EVENT_CLOSED (only with evidence that the event is not a nonconformity;
   │                              never for risk = high)
   ├─ correction_only ──► CORRECTION_OPEN (correction Action: owner, evidence)
   │                         ──► correction verified ──► EVENT_CLOSED
   │                         (signed rationale; never for risk = high)
   ├─ duplicate ─────────────────────► linked to an open CAPA that covers the same problem
   │  (every option above records a containment decision: needed / not needed + why)
   └─ open CAPA → QAM assigns the CAPA owner (+ another author for a section, by exception)
        ▼
PROBLEM_RISK             (problem statement + risk)
   ▼  [GATE: author + QAM]
CONTAINMENT              (immediate actions: hold, quarantine, field check; 8D D3; risk = high:
                          can start at triage, before PROBLEM_RISK is approved)
   ▼  [GATE: author + QAM]  done, or justified as not needed (risk = high: with evidence + HoQ)
INVESTIGATION            (RCA agent assists; includes scope extension)
   ▼  [GATE: author + QAM]  ── rejected ──► INVESTIGATION
ACTION_PLANNING          (Action-plan agent drafts; includes impact assessment)
   ▼  [GATE: author + QAM]  ── rejected ──► ACTION_PLANNING
IMPLEMENTATION           (action owners record evidence)
   ▼  [GATE: author + QAM]  all actions done
EFFECTIVENESS_PENDING    (Effectiveness agent schedules, watches data)
   ▼  window elapsed or early fail signal; only the CAPA's QAM starts it (SOP §7.8.6)
EFFECTIVENESS_REVIEW     (approved ≤ 30 days after the window ends; SOP §7.8.5)
   ▼  [GATE: author + QAM]
   ├─ fail / inconclusive ──► INVESTIGATION (reopen, reason logged)
   └─ pass
        ▼
CLOSURE_REVIEW           (review agent checks the whole file like an inspector; report attached
                          for the QAM; signs nothing)
   ▼
CLOSURE_APPROVAL [GATE: QAM; + HoQ when risk = high]
   │   ── critical gap not fixed, or major gap neither fixed nor shown not to apply
   │      ──► section named by the gap; once re-approved, every later section is re-reviewed
   │          in order before CLOSURE_REVIEW runs again (§3.3, SOP §7.9.7)
   ▼
CLOSED  → communication record sent to the people responsible

Management review input (periodic, generated from the trail): every open CAPA with state, risk,
open actions and due dates; CAPAs closed or cancelled since the last review; effectiveness results;
trend signals (SOP §7.11).

From any open state: CANCELLED [GATE: QAM + HoQ] only if (a) opened in error, with evidence; (b)
duplicate; or (c) merged into a successor CAPA. For (b) and (c), every open cause, action and
containment item is transferred and accepted by the successor's QAM first (SOP §7.10).
```

The internal auditor (yearly audit of a sample of CAPAs, no signatures) is outside the flow and
outside the MVP; the review agent could later help with that sample.

### 3.1 Section workflow (PO, 2026-11-12)

The same loop runs for every section; only the phase agent changes. "Draft by agent, evidence
and confirmation by the section author" (option B).

1. **Open:** the section opens; its author is the CAPA owner unless the QAM assigned another.
2. **Draft:** the phase agent drafts the section from the data in the file.
3. **Agent critique:** the review agent critiques the draft; the phase agent revises
   (1–2 rounds, agents only, every round logged).
4. **Author:** adds the facts only they and the contributors have (measurements, lot data, observations on the floor) and
   confirms, edits or rejects **each statement**. Every statement stays tagged "agent proposal"
   until the author confirms it; the trail records accepted as-is / edited / rejected.
5. **Final review:** the review agent checks the section against the SOP, including that every
   claim has evidence (a well-written root cause with no data is a gap). Report attached.
6. **Author answers gaps:** fixes or justifies each one in writing.
7. **Approve:** the QAM approves (author signs as author, QAM as approver; section locked) or returns
   it with comments (back to step 4).

Investigation is the exception at step 2: the RCA agent proposes **hypotheses and how to verify
them**, never a finished root cause. The root cause is written from the evidence gathered by the author and contributors.

At closure the review agent runs once more on the whole file (consistency cause → actions →
effectiveness, timelines, links); see `CLOSURE_REVIEW` above.

### 3.2 Participants

| Participant | Kind | Role |
|---|---|---|
| CAPA owner | Human | Accountable for the whole CAPA; author of every section by default; supplies evidence; confirms / edits / rejects drafts; signs as author |
| Other section author | Human | By exception, assigned by the QAM for one section (e.g. risk manager); same duties for that section |
| Contributors (SMEs) | Human | Give expert input to a section; recorded; do not sign |
| QA Manager (QAM) | Human | Opens the CAPA, assigns the CAPA owner, approves every section, signs closure |
| Head of Quality (HoQ) | Human | Closure when risk = high; approver when the QAM is the author; cancellation |
| Action owners | Human | Carry out actions and record evidence (may be the CAPA owner) |
| Phase agents | AI (4) | Draft a section: triage (problem and risk), RCA (investigation), action plan (containment, action plan), effectiveness |
| Review agent | AI (1) | Critiques drafts, reviews each section and the whole file at closure; read-only; signs nothing |
| Trending agent | AI | Across CAPAs and complaints; post-MVP |

Drafting and reviewing are never the same agent, as with people (author writes, QAM approves).
MVP agents: triage, RCA, review (`CONTEXT.md` scope).

Guards (first cut):
- No section gate fires unless the two signers are different people; if the QAM is also the
  author, the HoQ signs as approver.
- No `INVESTIGATION` approval without at least one root cause (or, for a CAPA on a potential
  nonconformity only, one potential cause) that is not on the
  "symptom list" (`human error`, `operator did not follow procedure`, … — from the SOP).
- No `INVESTIGATION` approval without a documented **scope extension**: other products, lots, lines and
  processes checked for the same cause (affected / not affected + evidence).
- No `ACTION_PLANNING` approval while any root or potential cause has no disposition (action(s),
  or no action needed with reason) (SOP §7.6.1).
- Correction only: the correction is an `Action` (type correction) with owner, evidence and
  verification; the event closes only when it is verified. With an unknown cause it needs a
  justification signed by the QAM (SOP §6.3, §7.1.7).
- Change-related action: the V&V result must meet the change request's acceptance criteria; a
  failed result keeps the action open (SOP §7.6.4).
- Reportable MDR: no closure until the submission reference and date are linked (SOP §7.1.2).
- High risk, early failure signal: risk review and containment decision within 1 working day,
  HoQ co-signs (SOP §7.8.4).
- Root cause not found: documented steps, ruled-out hypotheses and probable cause; QAM (+ HoQ when
  high) approves; recurrence monitoring added (SOP §7.5.7).
- Cancellation keeps a permanent link to the successor, which links all source records
  (SOP §7.10.2).
- Field-facing containment needs a linked Part 806 decision before it is done (SOP §7.4.4).
- A change-related action (change type ≠ none) cannot start until its change request is approved
  and is not done until the V&V result is recorded (SOP §7.6.4).
- No `ACTION_PLANNING` approval unless every action (corrective and preventive) traces to a root
  or potential cause and has a measurable effectiveness criterion, and every action has an
  **impact assessment**: does it adversely affect regulatory requirements or device safety and
  performance (ISO 13485 §8.5.2 e)? A "yes" blocks approval until the effect is mitigated and
  verified, or the action is replaced (SOP §7.6.3). Actions that
  change design or process link to change control (§7.3.9 / §4.1.4); verification or validation
  of the change is recorded before `IMPLEMENTATION` is complete; a change-related action cannot
  start until its change request is approved (SOP §7.6.4).
- `TRIAGE_REVIEW` cannot be signed for any event involving nonconforming product (whatever the
  decision) without a linked SOP-NC-001 disposition record (SOP §7.1.5).
- Every confirmed nonconformity records a corrective-action decision with reason, low risk
  included (SOP §6.3).
- Extensions: one per step, no longer than the original deadline, HoQ co-signs when risk = high
  (SOP §9).
- No `CLOSURE_APPROVAL` without the communication record (who was informed, when).
- Complaints: triage needs the complaint record id; no complaint path (no action, correction
  only, duplicate, CAPA) closes without a linked SOP-MDR-001 final decision (SOP §7.1.2, §7.1.6). Field actions need a linked Part 806 decision before they
  are done (SOP §7.6.6).
- No `CLOSURE_APPROVAL` while the latest `AuditReview` has a critical gap not fixed, or a major
  gap neither fixed nor recorded by the QAM as not applicable to this CAPA. A justification never
  waives a requirement that applies (SOP §7.9.2).
- Due dates by risk class: §6.1; overdue → escalation event, never an automatic state change.

### 3.3 Return from closure approval (PO, 2026-11-18)

When the QAM returns the CAPA from `CLOSURE_APPROVAL` because of a gap, the CAPA does not jump
back to `CLOSURE_REVIEW` once the returned section is fixed. It follows the normal path
(SOP §7.9.7):

1. The QAM returns it to the earliest section the gap affects. Adding or changing an action
   needs `ACTION_PLANNING` or earlier; carrying an action out again needs `IMPLEMENTATION` or
   earlier.
2. The returned section opens a new revision and goes through the full section workflow (§3.1).
3. Every later section, in state order, opens a new revision that goes through steps 4–7 of the
   section workflow. At step 4 its author either confirms in writing that the signed revision
   still holds, with the reason, or changes it; the review agent's check and the signatures of
   author and QAM (HoQ when the QAM is the author) follow as usual.
4. The `IMPLEMENTATION` approval records which actions were added or changed in the reworked
   plan and which must be carried out again; those get new evidence. If any exist, the CAPA goes
   to `EFFECTIVENESS_PENDING` for a new window for their checks. If none exist, the CAPA's QAM
   moves it straight to `EFFECTIVENESS_REVIEW`, where the signed result is reviewed against the
   corrected file (fail or inconclusive reopens `INVESTIGATION` as usual). A return to the
   effectiveness section itself reworks it from the data already collected.
5. Deadlines restart: the returned section from the return, each later one from the approval
   before it; a direct effectiveness review within 30 days of the implementation approval; one
   extension per step in each pass (SOP §7.9.7 (g)).
6. `CLOSURE_REVIEW` then runs again on the whole file.

Why: a gap found at closure can undermine every section built on the one that failed (PO:
"redo from where it failed, everything downstream; at least review it"). The PO chose re-review
with new signatures over a full redo, so a returned CAPA waits for a new effectiveness window
only when an action changed (PO, 2026-11-18, scenario check P10).

## 4. Decision rights

| Decision | Agent may | Human decides |
|---|---|---|
| Is this a CAPA? | Propose with risk score and rationale | QAM at `TRIAGE_REVIEW` |
| Duplicate? | Propose link with evidence | QAM |
| Who owns the CAPA / writes a section | — | QAM assigns the CAPA owner (+ other section author by exception); every later change of the CAPA owner or a section author is signed by the CAPA's QAM (meaning `assigned`, SOP §7.1.4) |
| Start the effectiveness review | Flag that the window ended or an early failure signal | The CAPA's QAM only: window ended, early failure signal, or a return from closure with no new window (SOP §7.8.6) |
| MDR reportability | Flag possible reportability | Always human; out of MVP scope beyond the flag |
| Root cause | Suggest causes, flag weak ones, cite history | CAPA owner writes, QAM approves |
| Actions, owners, dates | Draft | CAPA owner edits, QAM approves |
| Effectiveness result | Compute against criterion, propose verdict | CAPA owner + QAM |
| Closure | List gaps, propose ready / not ready | QAM signs (+ HoQ when risk = high) |
| Anything else (edit signed records, delete, change SOP) | Never | Admin, logged |

Least privilege per agent: read only what its state needs; write only its own proposal record;
never call a transition. External text (complaint narratives, MAUDE) is untrusted data, never
instructions.

## 5. Roles (synthetic users)

| Role | Does |
|---|---|
| **QA Manager (QAM)** | Owns the CAPA process; opens the CAPA, assigns the CAPA owner, guides them, co-signs every section, signs closure |
| **CAPA owner** | One person accountable for the whole CAPA, usually from the area where the problem arose; authors every section by default and keeps them consistent |
| **Other section author** | By exception, assigned by the QAM for one section (e.g. a risk manager for problem and risk) |
| **Contributor (SME)** | Gives expert input to a section; recorded; does not sign |
| **Action owner** | Carries out an action and records evidence |
| **Head of Quality (HoQ)** | Co-signs closure when risk = high; approves when the QAM is also the author; co-signs cancellation |
| **Admin** · **Viewer** | Demo setup; read-only |

One person may hold several roles in the demo. Separation of duties: nobody approves a section
they wrote. Closure by HoQ only for high risk (PO, 2026-11-12); a setting in `SOP-CAPA-001`.

### 5.1 Signatures: what is built when (PO, 2026-11-12)

| MVP (structure — costly to add later) | Last (identity — swappable) |
|---|---|
| `Signature` entity: signer, role, meaning, timestamp, comment, hash of the signed record | Real login (unique user id + password, or an existing identity provider / library) |
| Every `[GATE]` requires a signature to fire its transition | Re-authentication at the moment of signing (Part 11 style) |
| Separation of duties enforced (author ≠ approver) | Password policy, session timeout, account lockout |
| Signed records immutable; append-only hash-chained trail | Identity verification of users |

MVP identity is simulated: the demo user is picked from a list and "signs". All identity checks go
through one interface (`who_is_signing()` or similar) so the real implementation replaces it
without touching states, records or the trail. Requirement row: FDA-11 (§10.4).

## 6. Risk scoring (house rule, synthetic)

Stand-in for the product risk management file (SOP-RM-001, ISO 14971; not written in this demo;
PO 2026-11-14, option A). The CAPA records whether the risk file needs updating and links the
update record (SOP §7.6.7); closure is blocked while a needed update has no link (SOP §7.9.6).

- Severity 1–5 (negligible → catastrophic/death), occurrence 1–5 (improbable → frequent).
- Risk class from a 5×5 matrix: `low` / `medium` / `high`. `high` → CAPA, or link to an open CAPA
  as duplicate (never correction only or no action); `medium` → QAM decides with rationale;
  `low` → correction only unless a trend signal exists.
- Exact scales, matrix and thresholds: `sop/SOP-CAPA-001.md` §6 (high: S ≥ 4 or S × O ≥ 12).
- Triage scoring rules (SOP §6.1.1, §6.1.2, §6.2, §6.3, §6.5; PO decisions PD5, PD7, PD8 of
  `specs/2026-12-05-triage-agent-v2.md`, written into SOP rev 0.14 by
  `specs/2026-12-06-sop-risk-rules.md`):
  - *Counted severity.* The triage scores a potential severity (worst credible effect if the
    failure reached use) and an exposure (`released`, `contained`, `unclear`); the severity in
    the matrix is the potential one, except for `contained`, where it is 1 for 1–2 and 2 for
    3–5. This is the project's simplification: risk management practice (ISO 14971, FMEA)
    keeps the severity of harm fixed and lowers the probability of harm for product that did
    not reach use, and a product risk file under SOP-RM-001 would do it that way. The
    potential severity stays on the record and drives the one-day triage deadline (SOP
    §7.1.0), so the worst credible effect is not lost, and a contained event of potential
    severity 4–5 is at least `medium` (SOP §6.2), so the QAM decides CAPA or correction and
    records why (PO, 2026-12-06; checked against GHTF/SG3/N18:2010, FDA 21 CFR 820.90 and FMEA
    Action Priority practice; sources in §6.2).
  - *Audit findings.* A finding on a process with direct product impact is at least
    `medium`; one that is also a repeat of an earlier audit finding is CAPA or duplicate only.
    Basis: the MDSAP grading (GHTF/SG3/N19:2012) starts findings in product-realisation
    clauses higher than the others and raises a repeat by one grade; "at least medium" and
    "CAPA or duplicate" are the project's simplification by analogy, not values from a
    standard.
  - *Transition.* Events triaged before SOP rev 0.14 are not re-scored (SOP §6.5).

### 6.1 Timelines per risk class (PO, 2026-11-12; provisional, may change while writing modules)

Not set by ISO 13485 or FDA; a house rule in `SOP-CAPA-001`. Days are calendar days from the
previous step's approval (containment and investigation: from CAPA opening). "—" = no separate
deadline (low risk: containment decided at triage).

| Risk | Containment | Investigation | Action plan | Implementation | Effectiveness window |
|---|---|---|---|---|---|
| High | 3 days | 30 days | +15 days | 90 days | 3 months |
| Medium | 10 days | 45 days | +30 days | 120 days | 3–6 months |
| Low (if a CAPA is opened) | — | 60 days | 30 days | 180 days | 6 months |

Overdue → reminder to the QAM (and the HoQ when risk = high); never an automatic state change.
Closure signatures: QAM; + HoQ when risk = high (§3).

### 6.2 Sources for the triage scoring rules (checked 2026-12-06)
Public sources Claude checked for the rules above; each line paraphrases what the project takes
from it. The rules remain a synthetic house rule, not a claim of compliance.
- GHTF/SG3/N18:2010, CAPA guidance — actions in proportion to the risk; for a low-risk
  nonconformity unlikely to recur a correction can be enough:
  https://www.imdrf.org/sites/default/files/docs/ghtf/final/sg3/technical-docs/ghtf-sg3-n18-2010-qms-guidance-on-corrective-preventative-action-101104.pdf
- GHTF/SG3/N19:2012, nonconformity grading (used by MDSAP) — findings in product-realisation
  clauses start higher, a repeat is raised one grade:
  https://www.imdrf.org/sites/default/files/docs/ghtf/final/sg3/technical-docs/ghtf-sg3-n19-2012-nonconformity-grading-121102.pdf
- 21 CFR 820 (QMSR) — each nonconformance is evaluated and the decision whether to
  investigate is documented with who decided and why:
  https://www.ecfr.gov/current/title-21/chapter-I/subchapter-H/part-820
- FDA warning letters citing nonconforming product handled without investigation or
  rationale: Avertix Medical (2025),
  https://www.fda.gov/inspections-compliance-enforcement-and-criminal-investigations/warning-letters/avertix-medical-inc-711080-09032025 ;
  Isotis OrthoBiologics (2026),
  https://www.fda.gov/inspections-compliance-enforcement-and-criminal-investigations/warning-letters/isotis-orthobiologics-inc-723370-02242026
- ISO 14971 practice (secondary source) — the severity of a harm is not lowered by
  detection or containment; controls lower the probability:
  https://blog.johner-institute.com/iso-14971-risk-management/severity-harm-iso-14971/
- AIAG-VDA FMEA Action Priority (secondary source) — severity weighs most, detection least:
  https://umbrex.com/resources/frameworks/automotive-mobility-frameworks/aiag-vda-seven-step-fmea/
- Risk-based handling of nonconformances (secondary source):
  https://www.bioprocessonline.com/doc/using-risk-based-thinking-to-manage-nonconformances-and-deviations-0001

## 7. Data sources → entities

- **FDA MAUDE** → `QualityEvent(source=maude_report)`: report key, event type, device / product
  code, problem terms, narrative text. Field list checked on **2026-11-20** against the openFDA
  `device/event` field definitions (`open.fda.gov/fields/deviceevent.yaml`, the endpoint pages and
  `api.fda.gov/download.json`). Problems come as FDA problem terms (`product_problems`,
  `patient[].patient_problems`), not as codes. `device/event` has no GMDN field (checked
  2026-11-20); the GMDN rule below still holds for every other source. The field mapping (what
  is kept, what is dropped, mapping version) is a contract fixed in
  `specs/2026-11-20-maude-download.md`; a later change is a PO decision with an eval rerun
  (DATA-2). Real manufacturer and brand names are kept, also in versioned eval data (MAUDE is
  public domain); patient demographics and every contact or address field are dropped (PO,
  2026-11-20).
- **Warning letters / 483s** citing CAPA → eval cases for the auditor: each citation becomes
  "deficient CAPA file + expected gaps".
  - Scope decisions (PO, 2026-11-24): the first download is **warning letters only**, about 20
    CDRH device letters citing CAPA (former 21 CFR 820.100 and, where available, ISO 13485
    §8.5.2 under the QMSR), taken from a fixed, versioned list of exact fda.gov letter URLs that
    the PO approves; no crawl of the FDA listing. Form 483s are left for later.
  - Checked 2026-11-24: the FDA warning-letter listing's spreadsheet export stops at 1000 rows
    and carries no letter URL. Full 483 texts exist only as scattered FOIA reading-room PDFs.
    The FDA Data Dashboard citations API (key tied to the requester's e-mail) gives the standard
    text of each cited regulation, not the investigator's observation. One letter page (CMS
    730215) was read: the full text is in the HTML; the violations are numbered items "Failure
    to … as required by …" followed by "Specifically" / "For example" findings; the body names
    roles, not people; personal data sits in the header (recipient name, title, address,
    e-mail), the salutation, the signature, the cc lines and the FDA contact paragraphs; FDA
    redacts with `(b)(4)`, `(b)(6)` and `(b)(7)(C)` markers.
  - Kept and dropped: DATA-6. The real company name is **not** kept in extracted text or fields,
    in anything an agent reads, or in eval CAPA files (the eval uses fictitious companies); a
    letter is traced through its FDA case number and URL (PO, 2026-11-24).
  - Documented exception (PO, 2026-11-24): the letter list and each record's source URL and
    case number are versioned, for traceability, although the URL holds the firm's name and
    both lead to the public letter. They are public FDA records; the rule above is about what
    the product and its evals show, not about hiding which public letter a case came from.
  - Amended (PO, 2026-12-11): the company names in public FDA warning letters are kept as published,
    in the letter list (`firm_name`) and in the review eval items (`slug`, which is the letter's
    URL ending). The sentence above that says the eval uses fictitious companies is superseded for
    these records. The reason: the names come from public FDA documents, each case cites its public
    source, and the cases test the agent, not the companies. Personal names are still not kept.
  - Clarified (PO, 2026-12-11): DATA-2 drops structured personal-data fields (patient
    demographics, contact, reporter and distributor fields). Free text keeps FDA's wording, so a
    generic age group in a narrative (for example "baby" or "infant") is allowed; DATA-4 applies to
    it and the human review decides. Exact age, date of birth and sex are not kept in any field or
    text. A date of the event that FDA redacted is kept redacted: a copy of the narrative that shows
    the exact date is redacted to the same marker as the other copy, and the redaction is recorded
    with the record.
- **Synthetic:** SOP, users, CAPA history, NCRs, internal audit findings (fixtures).
- **FDA device recalls** (openFDA `device/recall`) → seeds for the RCA agent eval: the firm's reason
  for recall (`reason_for_recall`) and FDA's root-cause category (`root_cause_description`, a
  closed list of 43 values on the FDA recalls database, checked 2026-11-30; no 'Training' value).
  Field list checked on 2026-11-30 against `open.fda.gov/fields/devicerecall.yaml` and a
  three-request probe: no GMDN field, no recall class field (that is `device/enforcement`), dates
  `YYYY-MM-DD`. Scope decisions (PO, 2026-11-30): a fixed, versioned query list (one query per
  chosen root-cause category, recalls posted 2021–2024, at most 50 each); the real firm's name,
  trade name and premarket numbers are **not** kept, contact and address fields are dropped
  (DATA-10); FDA's recall identifiers are kept for traceability as a documented exception, as for
  warning letters, and never reach an agent. The mapping is a contract fixed in
  `specs/2026-11-30-recall-download.md`; a later change is a PO decision with an eval rerun.
- **Data status (2026-11-12):** nothing downloaded. Real CAPA files are confidential to each
  manufacturer and not public. The project needs eval data, not validation data ("not validated").
  Never use data or documents from the PO's former employers.
- **Licences (checked 2026-11-12 on open.fda.gov/terms, open.fda.gov/data/maude, fda.gov website
  policies; not legal advice):**
  - openFDA data, incl. MAUDE and device recalls: **public domain, CC0 1.0** "unless otherwise
    noted". Attribution not required but requested: "Data provided by the U.S. Food and Drug
    Administration." No warranty.
  - **Exception — GMDN content** (device nomenclature, e.g. in UDI / GUDID data): needs a licence
    from the GMDN Agency for mapping, commercial services or AI training. Rule: do not download or
    use GMDN fields.
  - FDA.gov pages (warning letters, published 483s): not copyrighted, public domain, free to
    republish; FDA recommends noting the copy date and linking the source. Re-checked
    2026-11-24 on fda.gov website policies: unchanged; credit to FDA appreciated, not required.
  - MAUDE limits: passive, unverified reports; no event rates or causation from it. FDA
    redacts some trade secrets and personal data as `(b)(4)` / `(b)(6)` inside the text (the
    openFDA field definitions do not describe these markers; checked 2026-11-20). A marker shows
    one redaction; it does not prove the rest of the text holds no personal data (DATA-4). Fine
    for triage evals, not for statistics.
  - Recalls: re-checked 2026-11-30 on open.fda.gov/terms and /license: CC0 1.0, credit
    requested; no exception marked for `device/recall`.
  - Repo rules: credit line in the README and data folder; store source URL + download date with
    each file; synthetic CAPA files built from warning letters use **fictitious companies**, never
    the real firm's name; no FDA logo; no claim of FDA endorsement.

## 8. What each agent is evaluated on (for future specs)

| Agent | Eval idea (targets from `CONTEXT.md`, to confirm) |
|---|---|
| Intake / triage | ≥ 90 % correct proposal on 50 labelled MAUDE events; duplicate recall |
| RCA | Flags symptom-as-root-cause on seeded bad investigations |
| Action plan | Every action traceable to a cause, every criterion measurable (rule check + LLM judge) |
| Effectiveness | Correct pass/fail on synthetic post-action data |
| Review | Detects ≥ 8/10 seeded deficiencies from the warning-letter set; false-positive rate |

## 9. Open questions for the PO

1. ~~QMSR references in `CONTEXT.md`~~ — done (PO, 2026-11-12).
2. ~~RCA methods~~ — 5 Whys + Ishikawa in the MVP; 8D (D1–D8) later (PO, 2026-11-12).
3. ~~Correction vs. CAPA~~ — risk = high always opens a CAPA (PO, 2026-11-12); superseded: high →
   CAPA or link to an open CAPA as duplicate, never correction only or no action (PO, 2026-11-21;
   SOP revision 0.12).
4. ~~Timelines per risk class~~ — §6.1, provisional (PO, 2026-11-12).
5. ~~Separation of duties~~ — author ≠ approver per section; review agent per section and at closure
   (PO, 2026-11-12; §3, §5).
6. ~~Preventive actions~~ — inside the same CAPA; trend signals open a new CAPA (PO, 2026-11-12).
7. ~~Head of Quality at closure~~ — only risk = high (PO, 2026-11-12).
8. ~~Return from closure approval~~ — every later section is re-reviewed and re-signed; a new
   effectiveness window only when an action changed (PO, 2026-11-18; §3.3).
9. ~~Reassigning an author~~ — signed by the CAPA's QAM (PO, 2026-11-17; SOP §7.1.4).
10. ~~Who starts the effectiveness review~~ — the CAPA's QAM only (PO, 2026-11-17; SOP §7.8.6).

## 10. Requirement traceability matrix (first cut)

Requirements are **paraphrased from memory**, never quoted: ISO 13485 text is copyrighted and
the repo will be public. Before any spec, check each row against the purchased standard and the
eCFR text of 21 CFR 820 / 11 / 803 / 806. Columns: *Covered by* = state, guard or entity in this
document; *Verified by* = test or eval in a future spec; *Status* = `designed` (in this doc;
**designed, not verified**: no test exists yet for any row — a row becomes `verified` only when
the test IDs in *Verified by* exist and pass),
`partial` (only the part named is covered),
`gap` (not designed yet), `out` (out of scope, stated why).

Validation-ready rule (`CONTEXT.md`, *Scope and time*): row IDs are permanent; each spec and each
test / eval cites the IDs it covers, and *Verified by* is replaced by those test IDs as they exist.
This matrix becomes the requirement → test trace of the phase 2 example validation package.

### 10.0 ISO 13485:2016 §8.5.1 — Improvement (general)

| ID | Requirement (paraphrase) | Covered by | Verified by | Status |
|---|---|---|---|---|
| IMP-1 | Identify and implement changes needed to keep the QMS suitable and effective, using quality policy, objectives, audit results, post-market surveillance, data analysis, CAPA and management review | CAPA process only (§10.1–10.2); management review input (SOP §7.11) | — | partial (CAPA's contribution only; the rest of improvement is QMS-wide and out of scope) |

### 10.1 ISO 13485:2016 §8.5.2 — Corrective action

| ID | Requirement (paraphrase) | Covered by | Verified by | Status |
|---|---|---|---|---|
| CA-0 | Act on causes of nonconformities to prevent recurrence, without undue delay, proportionate to their effects | Triage deadline from receipt (SOP §7.1.0); risk class → due dates; extension limits; overdue escalation (SOP §8, §9) | Test: overdue CAPA raises an escalation event; second extension refused | designed |
| CA-a | Review nonconformities, including complaints | `TRIAGE_REVIEW` gate, `TriageAssessment` (SOP §6, §7.1) | `tests/product/test_state_machine.py::test_states_and_transitions_match_spec`, `tests/product/test_state_machine.py::test_allowed_transition_fires`, `tests/product/test_state_machine.py::test_wrong_role_rejected`, `tests/product/test_state_machine.py::test_triage_rules`, `tests/product/test_state_machine_properties.py` (`TestStateMachineProperties`, `test_declared_walks`, `test_generator_health`); pending: Eval: triage on labelled MAUDE events | partial (triage gate: QAM signature, risk class, rationale verified; `TriageAssessment` and triage eval pending) |
| CA-b | Determine the causes | `INVESTIGATION` section approval, symptom-list guard, evidence guard, scope extension guard (SOP §7.5) | Eval: RCA agent flags seeded weak root causes | designed |
| CA-c | Evaluate the need for action so the nonconformity does not recur | `TRIAGE_REVIEW` (CAPA vs. correction); cause disposition guard at `ACTION_PLANNING` approval (SOP §6.3, §7.6.1); supporting control: an agent result is a proposal only, so an agent cannot decide whether action is needed (SOP §13.1) | `tests/product/test_state_machine.py::test_states_and_transitions_match_spec`, `tests/product/test_state_machine.py::test_allowed_transition_fires`, `tests/product/test_state_machine.py::test_wrong_role_rejected`, `tests/product/test_state_machine.py::test_triage_rules`, `tests/product/test_state_machine.py::test_forbidden_transition_rejected`, `tests/product/test_state_machine.py::test_agent_actor_rejected`, `tests/product/test_state_machine.py::test_cancel_rules`, `tests/product/test_signatures.py::test_invalid_signature_rejected`, `tests/product/test_guards.py::test_every_guard_stub_is_wired`, `tests/product/test_state_machine_properties.py` (`TestStateMachineProperties`, `test_declared_walks`, `test_generator_health`), `tests/product/test_agent_proposes_only.py` (`test_proposal_changes_no_record`, `test_proposal_is_inert_data`, `test_agent_identity_of_a_proposal_cannot_fire`, `test_refused_before_the_run_starts`, `test_failed_runs_change_no_record`, `test_runner_requires_a_validator_for_every_configured_agent`); pending: plan with an undisposed cause cannot be approved | partial (signed triage before any CAPA, high risk → CAPA or duplicate link (correction only and no action refused), human-only listed transitions and cancellation verified; an agent result is an inert proposal that changes no record, carries no signature and whose agent identity cannot fire a transition, verified with the fake backend; cause-disposition guard is a stub; marking each proposed statement until a human confirms it (SOP §13.3) comes with the first agent) |
| CA-d | Plan, document and implement the action, updating documentation as needed | `ACTION_PLANNING` and `IMPLEMENTATION` section approvals, `Action` fields and evidence, change-approval guard (SOP §7.6, §7.7); re-implementation after a return from closure (SOP §7.9.7) | Test: actions without owner / date / cause link are rejected | designed |
| CA-e | Verify the action does not adversely affect regulatory compliance or device safety and performance | Impact-assessment guard at `ACTION_PLANNING` approval; change-control approval before implementation (SOP §7.6.3, §7.6.4) | Test: plan without impact assessment cannot be approved | designed |
| CA-f | Review the effectiveness of the action | `EFFECTIVENESS_PENDING`, `EFFECTIVENESS_REVIEW`, measurable criterion guard, early failure signal, review started by the CAPA's QAM only (SOP §7.8, §10); re-review after a return from closure (SOP §7.9.7) | `tests/product/test_state_machine.py::test_states_and_transitions_match_spec`, `tests/product/test_state_machine.py::test_allowed_transition_fires`, `tests/product/test_state_machine.py::test_effectiveness_rules`, `tests/product/test_state_machine_properties.py` (`TestStateMachineProperties`, `test_declared_walks`, `test_generator_health`); pending: Eval: effectiveness agent on synthetic post-action data | partial (effectiveness states and fail / inconclusive → `INVESTIGATION` with reason verified; criterion, data, early signal and eval pending. Not implemented yet (product spec pending, internal notes (not in this repo)): review started by the CAPA's QAM only (SOP §7.8.6), re-review after a return from closure (SOP §7.9.7)) |
| CA-r | Keep records of investigation and action | `AuditTrailEntry`, `Signature`, all entities (SOP §14); signed author reassignments (SOP §7.1.4); new revisions of every later section after a return from closure (SOP §7.9.7); every quality event received through `receive_event` keeps its details in its trail entry and record (SOP §14.1); one trail entry per agent run (SOP §14.1): every run that reached the backend keeps its exact input (`params` `input`) next to `input_sha256`, a proposal also its parsed output (`params` `output`), a rejected output its raw answer (`params` `raw_output`), a backend failure its input and `input_sha256`; a refused input (`invalid_input`, never sent) keeps nothing | `tests/product/test_state_machine.py::test_allowed_transition_fires`, `tests/product/test_state_machine.py::test_forbidden_transition_rejected`, `tests/product/test_state_machine.py::test_rework_opens_new_revision`, `tests/product/test_state_machine.py::test_assign_section_author`, `tests/product/test_state_machine.py::test_rejected_attempt_changes_nothing`, `tests/product/test_signatures.py::test_missing_signature_rejected`, `tests/product/test_signatures.py::test_separation_of_duties`, `tests/product/test_audit_trail.py`, `tests/product/test_state_machine_properties.py` (`TestStateMachineProperties`, `test_declared_walks`, `test_generator_health`), `tests/product/test_agent_trail_entries.py` (`test_every_agent_entry_names_model_and_prompt`, `test_agent_entry_fields_are_hash_protected`, `test_proposal_output_is_kept_in_its_trail_entry`, `test_runner_refuses_unpinned_configs`, `test_append_agent_refuses_unpinned_or_unknown_entries`), `tests/product/test_agent_proposes_only.py::test_refused_before_the_run_starts`, `tests/product/test_agent_proposes_only.py::test_failed_runs_change_no_record`, `tests/product/test_event_receipt.py` (`test_received_event_keeps_its_details`, `test_two_events_keep_their_own_details`, `test_a_triage_signature_over_other_details_is_refused`, `test_details_survive_a_store_round_trip`), `tests/product/test_agent_input_kept.py` | partial (hash-chained trail entry per transition, separation of duties, revisions that keep signed ones verified; exactly one state-neutral trail entry per agent run, keeping the exact input of every run that reached the backend (with `input_sha256`), plus the parsed output of a proposal or the raw answer of a rejected output, and never exception text, verified with the fake backend; every quality event received through `receive_event` keeps its details in its receipt entry and record, rebuilt on load; the records of a CAPA and its events retrievable together as one package holding nothing of other records, verified by `tests/product/test_capa_export_package.py` (`test_the_trail_holds_every_entry_of_the_capa_and_its_events_and_nothing_else`, `test_every_signature_is_there`, `test_records_are_told_apart_by_kind_and_id`); section content entities pending. Not implemented yet (product spec pending, internal notes (not in this repo)): signed author reassignment (SOP §7.1.4), new revisions of every later section after a return from closure (SOP §7.9.7)) |

### 10.2 ISO 13485:2016 §8.5.3 — Preventive action

| ID | Requirement (paraphrase) | Covered by | Verified by | Status |
|---|---|---|---|---|
| PA-a | Determine potential nonconformities and their causes | Potential causes in investigations (SOP §7.5.6); trend detection not designed (SOP §12) | — | partial (trending post-MVP) |
| PA-b | Evaluate the need for action to prevent occurrence | `TRIAGE_REVIEW` on manual `trend_signal` with recorded basis; cause disposition (SOP §7.6.1, §12.2) | — | partial (manual signal is not a controlled trend process) |
| PA-c | Plan, document and implement the action | Same states as CA-d; preventive actions in the same CAPA (SOP 7.6.1) | — | designed |
| PA-d | Verify the action does not adversely affect compliance, safety, performance | Same guard as CA-e (SOP 7.6.3) | — | designed |
| PA-e | Review effectiveness, as appropriate | Same states as CA-f (SOP 7.8) | — | designed |
| PA-r | Keep records of preventive-action investigation and actions | `Investigation` (potential causes), `Action` (type preventive), `AuditTrailEntry`, `Signature` (SOP §7.5.6, §7.6, §14) | Test: a preventive action without a potential-cause link or trail entry is rejected | designed |

### 10.3 Other ISO 13485 clauses CAPA depends on

| ID | Clause | Requirement (paraphrase) | Covered by | Status |
|---|---|---|---|---|
| ISO-8.4 | §8.4 Analysis of data | Analyse feedback, conformity, trends, suppliers, audits, service; use statistical techniques; feed improvement | — (SOP §12 states it is not defined) | out (post-MVP; defined with the trending design) |
| ISO-8.2.2 | §8.2.2 Complaint handling | Record, evaluate, investigate (or justify not), decide on reporting, decide on correction / corrective action | `Complaint` fields, `TRIAGE_REVIEW`, reportability flag; handling rules in SOP-CMP-001 (not written) | partial (CAPA side only) |
| ISO-8.2.3 | §8.2.3 Reporting to regulatory authorities | Report events that meet reporting criteria | Reportability flag; human decision | out (MVP flags only) |
| ISO-8.3 | §8.3 Nonconforming product | NCR control: identification, segregation, authorised disposition, verification of correction | `QualityEvent(source=ncr)`; correction only requires a linked SOP-NC-001 disposition record (SOP §7.1.5) | partial (link only; NC control in SOP-NC-001, not written) |
| ISO-5.6 | §5.6.2 Management review input | CAPA status, complaints, audits, reporting, monitoring as inputs | CAPA-system input only: open, closed and cancelled CAPAs, actions, effectiveness (SOP §7.11) | partial (CAPA input only) |
| ISO-4.2.5 | §4.2.5 Control of records | A record can still be read, told apart from others and found later; when a record changes, the change can be seen | Append-only hash-chained trail; section revisions, never edits of signed records (SOP §14.3); full CAPA file exportable as one package (SOP §14.5) | partial (append-only hash-chained trail and section revisions verified by `tests/product/test_audit_trail.py`, `tests/product/test_state_machine.py::test_rework_opens_new_revision`, `tests/product/test_state_machine.py::test_assign_section_author`, `tests/product/test_state_machine_properties.py` (`TestStateMachineProperties`, `test_declared_walks`, `test_generator_health`); quality event details and agent inputs stored, edited by no transition or call after receipt (a rule of the program: a consistent rewrite of the stored chain still loads for an event not yet triaged and for agent entries, a known limit of `specs/2026-12-03-event-details.md`) and rebuilt identically on load, verified by `tests/product/test_event_receipt.py` (`test_the_record_does_not_follow_later_changes_to_the_input`, `test_details_survive_a_store_round_trip`) and `tests/product/test_agent_input_kept.py`; the CAPA file of a CAPA exported as one JSON package and one readable HTML page, equal to the stored records (every section, every revision with only the latest marked current, every signature, linked event and trail entry, nothing of other records), the same after a store round trip, and changing nothing, verified by `tests/product/test_capa_export_package.py`, `tests/product/test_capa_export_html.py`; complete only for the records modelled today (links to complaint, MDR and NC records outside the trail not modelled); storage, security, preservation and disposition not defined) |
| ISO-6.2 | §6.2 Competence and training | People doing CAPA work are competent | Role assignment only | out (synthetic users) |
| ISO-7.1 | §7.1 Planning of product realization (risk management) | Documented risk management throughout product realization; post-production information fed back into it (ISO 14971 by reference) | CAPA risk-file update decision and link (SOP §7.6.7), closure gate (SOP §7.9.6); scales in SOP §6 are a stand-in | partial (link and gate only; risk management process and files in SOP-RM-001, not written) |
| ISO-7.3.9 | §7.3.9 Design changes / §4.1.4 process changes | Changes from CAPA go through change control, approved before implementation | Change-request link on `Action`; implementation blocked until approved (SOP §7.6.4) | designed (link and gate; change control itself out) |
| ISO-4.1.6 | §4.1.6 Software validation | Validate QMS software for its use | Pinned agent config (`capa/agents.toml`, `capa/agent_config.py`): model id, prompt version and prompt hash, checked at load and at runner start; recorded in every agent trail entry (SOP §13.5, pinning and recording only) | partial (pinning and recording only: a floating model id, a malformed prompt version or a prompt file whose bytes differ from the pinned hash is refused, and every agent entry records model id, prompt version and prompt hash, verified by `tests/product/test_agent_config.py` (`test_valid_config_loads_pinned_fields`, `test_invalid_config_rejected`, `test_unreadable_files_rejected`, `test_prompt_edited_without_new_version_rejected`, `test_hand_built_config_is_checked_like_a_loaded_one`, `test_shipped_config_is_valid`), `tests/product/test_agent_trail_entries.py` (`test_every_agent_entry_names_model_and_prompt`, `test_proposal_output_is_kept_in_its_trail_entry`, `test_runner_refuses_unpinned_configs`, `test_append_agent_refuses_unpinned_or_unknown_entries`); the review agent's prompt v1 pinned the same way and recorded in the prompt history, verified by `tests/product/test_prompt_history.py`, `tests/product/test_review_input.py` (`test_prompt_copy_equals_its_source`, `test_prompt_is_the_instructions_then_the_sop_verbatim`: the SOP inside the prompt equals `sop/SOP-CAPA-001.md`). Out: validation of the QMS software (manufacturer's job; "not validated"); requiring a new prompt version for an edited prompt (a new hash pinned under the same version is not detected); controlled change of model or prompt with approval and eval rerun (SOP §13.5), phase 2) |

### 10.4 FDA additions (QMSR and related parts)

| ID | Source | Requirement (paraphrase) | Covered by | Status |
|---|---|---|---|---|
| FDA-820.10 | 21 CFR 820.10 | QMS must meet ISO 13485 (by reference) plus FDA's own additions | CAPA subsystem only: rows in §10.1–10.4 | partial (CAPA subsystem; the rest of the QMS not covered) |
| FDA-820.35 | 21 CFR 820.35 (a) | Complaint records: review, evaluation, investigation; reason when not investigated; for investigated or MDR complaints: device name, date received, device identifiers, complainant contact, nature and details, corrective action, reply (checked 2026-11-12; (b) servicing and (c) UDI records out of scope) | `Complaint` fields (§2); the quality event's details block (`capa/event_details.py`: source, received date, product, optional lot or serial, description; one versioned block stored with the event, edited by no transition after receipt); investigation rules in SOP-CMP-001 (not written) | partial (event details checked on receipt (a received date not after today, closed source list, length and form limits) and kept in the receipt entry and the record, verified by `tests/product/test_event_details.py`, `tests/product/test_event_details_oracle.py`, `tests/product/test_event_receipt.py`; the details exported with the CAPA file and shown on its page, verified by `tests/product/test_capa_export_html.py::test_every_linked_event_and_its_details_are_shown`; complainant contact left out on purpose (no structured personal data); review, evaluation, investigation and reply records not defined) |
| FDA-insp | QMSR preamble | Management review, internal audit and supplier audit reports are no longer exempt from inspection | Only the review agent's `AuditReview` reports, kept and exportable like any record (SOP §13.4, §14.5); real internal / supplier audit and management review records are not modelled | partial (the CAPA file, agent entries and their outputs included, exported as one package for inspection, verified by `tests/product/test_capa_export_package.py::test_the_package_is_exactly_the_stored_records`; real internal / supplier audit and management review records not modelled) |
| FDA-11 | 21 CFR Part 11 | Electronic records and signatures: audit trail, signature meaning, linkage to record, unique identity, authentication at signing | `Signature` (meaning, hash), `AuditTrailEntry` (agent entries: `actor_kind`, model id, prompt version, prompt hash); identity simulated (§5.1) | partial (agent entries told apart from human ones by `actor_kind`, with `model_id`, `prompt_version`, `prompt_sha256` and `params` (`input` of every run that reached the backend, `output` of a proposal, `raw_output` of a rejected output) covered by the entry hash, verified by `tests/product/test_agent_input_kept.py::test_the_input_is_covered_by_the_entry_hash`, `tests/product/test_agent_trail_entries.py::test_every_agent_entry_names_model_and_prompt`, `tests/product/test_agent_trail_entries.py::test_agent_entry_fields_are_hash_protected`, `tests/product/test_agent_proposes_only.py::test_proposal_changes_no_record`, `tests/product/test_agent_proposes_only.py::test_agent_identity_of_a_proposal_cannot_fire`; signature structure, linkage to the record and registered-human-only actors verified by `tests/product/test_signatures.py::test_unknown_or_forged_actor_rejected`, `tests/product/test_signatures.py::test_missing_signature_rejected`, `tests/product/test_signatures.py::test_separation_of_duties`, `tests/product/test_signatures.py::test_invalid_signature_rejected`, `tests/product/test_state_machine.py::test_agent_actor_rejected`, `tests/product/test_state_machine.py::test_wrong_role_rejected`, `tests/product/test_audit_trail.py`, `tests/product/test_state_machine_properties.py` (`TestStateMachineProperties`, `test_declared_walks`, `test_generator_health`); the triage signature's payload covers the event details, verified by `tests/product/test_event_receipt.py` (`test_the_event_payload_covers_its_details`, `test_a_triage_signature_over_other_details_is_refused`); every signature (signer, role, meaning, time, comment, signed record hash) and every agent entry's model, prompt and params kept in the CAPA file export and shown on its page (each signature once), verified by `tests/product/test_capa_export_package.py::test_every_signature_is_there`, `tests/product/test_capa_export_html.py` (`test_every_revision_is_shown_newest_first_and_only_the_latest_as_current`, `test_every_trail_entry_is_shown_with_its_params_and_signatures`, `test_the_page_holds_every_signature_once`); identity controls deferred; signed author reassignment (SOP §7.1.4, meaning `assigned`) not implemented yet, product spec pending (internal notes (not in this repo)); never claimed compliant) |
| FDA-803 | 21 CFR Part 803 (MDR) | Decide and report reportable adverse events | Reportability flag; closure needs a linked SOP-MDR-001 final decision, plus submission reference and date when reportable (SOP §7.1.2) | partial (flag and link gate; MDR procedure out) |
| FDA-806 | 21 CFR Part 806 | Report corrections and removals | Field action needs a linked SOP-REC-001 Part 806 decision before done (SOP §7.6.6) | partial (link gate; reporting out) |

### 10.5 Former 21 CFR 820.100 → current mapping (reference only)

Superseded 2026-02-02. Kept because most public warning letters cite it (eval set) and because
it is the industry's vocabulary. Not a requirement of this design.

| Former 820.100(a) item | Current home |
|---|---|
| (1) Analyse quality data sources, with statistical methods | ISO-8.4, PA-a |
| (2) Investigate causes | CA-b |
| (3) Identify actions to correct and prevent recurrence | CA-c, CA-d, PA-b, PA-c |
| (4) Verify / validate action is effective and does not harm the device | CA-e, CA-f |
| (5) Implement and record changes in methods and procedures | CA-d, ISO-7.3.9 |
| (6) Communicate quality problem information to those responsible | Closure communication record (§3) |
| (7) Submit relevant information for management review | ISO-5.6 |
| (b) Document all activities | CA-r, ISO-4.2.5 |

### 10.6 Project data rules (from §7 and SOP §13.6; not from a standard)

House rules for external data. No standard requires them in this form; they keep structured
personal data out of the system's records and make every eval case traceable to its source.
Scope today: the MAUDE adverse-event download (openFDA `device/event`): DATA-1 … DATA-3; FDA
warning letters: DATA-5 … DATA-7; FDA device recalls (openFDA `device/recall`): DATA-9 …
DATA-11; every external record written to a versioned file: DATA-4; review agent eval cases
built from warning letters: DATA-8. RCA agent eval cases built from recall records: DATA-12. Stored text shown to people (the CAPA file export's HTML page, then the UI): DATA-13. Other endpoints and sources (483s) get their own rows, or an
extended scope, when they are first downloaded.

| ID | Source | Requirement | Covered by | Status |
|---|---|---|---|---|
| DATA-1 | §7 (openFDA terms, repo rules) | Every MAUDE snapshot the system downloads is stored with the exact source URL (the query), the download time (UTC), the sha256 and size of the stored bytes, and the openFDA credit line. An import refuses a file whose provenance is missing, inconsistent or does not match its bytes. A new download never overwrites an earlier one | MAUDE snapshot and its provenance file (`specs/2026-11-20-maude-download.md`) | designed |
| DATA-2 | §7; `CONTEXT.md` → *Environment* | A MAUDE report reaches a product record or a versioned file only through a versioned field allowlist (the mapping). Structured personal-data fields (patient demographics; names, titles, addresses and phone numbers of contacts, reporters and distributors), GMDN-designated fields and every field the allowlist does not name are dropped. A record that does not fit the mapping is refused and listed with a reason, never guessed or silently dropped. The raw download stays unmapped only in the git-ignored `data/` folder, never committed (`CLAUDE.md` → *Git*) | MAUDE → `QualityEvent` mapping version 1 (same spec) | designed |
| DATA-3 | SOP §13.6 | In the MAUDE mapping, free text is data: kept free-text fields (narratives, problem terms) and kept identifiers are copied verbatim, and no field of the mapped record is derived from their contents, except the list of redaction markers they contain. Controlled values (event type, report source, flags, dates) are mapped only through the fixed value tables of the mapping. (Keeping that text from acting as an instruction to an agent comes with the first agent spec.) | MAUDE narratives (same spec) | designed |
| DATA-4 | §7; `CONTEXT.md` → *Environment* | Free text a mapping or extraction keeps (MAUDE narratives and problem terms; warning-letter violation items; recall reasons, product descriptions, actions, product quantities and recall status) is not screened for personal data. Before a mapped or extracted external record is written to a versioned file (e.g. an eval dataset), a human reviews it for personal data and records a decision with the record: `clear` (write it), or personal data found (the record is dropped, or its text is redacted and the redaction re-reviewed; the record lists each redaction and its reason, never the removed text). For a warning letter the review covers every versioned field, not only the text, and also looks for anything else that identifies the real firm (DATA-6), handled the same way. For a recall record the review likewise covers every versioned field and looks for anything else that identifies the real firm (firm, brand and product names in the text), handled the same way; the recall identifiers DATA-10 keeps for traceability are not such a trace. The review record names the reviewer by a fixed role value (e.g. `PO`), never a person's name, gives its reasons only as fixed codes (no free text, so no source text can be copied into it), and is bound to what was reviewed by a sha256 of the reviewed fields; the spec that writes the file fixes those fields, their canonical serialization and the codes. The loader of the versioned file refuses any record without a recorded `clear`, or that breaks these rules, or whose reviewed fields no longer match that sha256, and runs in `scripts/check`. Transition: triage eval dataset v1 keeps the review format it was built and evaluated with (`decision`, `by`, `date`, free `note`; no sha256), and triage eval dataset v2 reuses that v1 file unchanged, in that format, as its regression part. Otherwise, every mapped or extracted external record in a new or rebuilt dataset follows this row in full. A case written for a dataset (synthetic, not mapped or extracted from an external record) is outside this row, also when it sits in a dataset that holds external records; the spec that writes it fixes its own personal-data check (triage v2: P5) | Triage eval dataset v1 loader (`specs/2026-11-21-triage-agent.md`): `clear` required, in the v1 format of the transition · warning letters: `specs/2026-11-24-review-agent-dataset.md` (the items; the eval cases are screened under DATA-8) · recalls: `specs/2026-11-30-rca-agent.md` (*Recalls file*: every versioned field reviewed; only the reason text redacted; codes and serialization of the warning-letter items; loader `evals/rca_dataset.py` in `scripts/check`, checking what the versioned file shows: shape, `clear`, codes, span form and count, the review sha256; `verify_recalls` against the git-ignored snapshot, run at build time before the file is versioned and by criterion 15, the only check that the spans and the stored text match the unredacted mapped record) | partial |
| DATA-5 | §7 (FDA website policies, repo rules) | Warning letters are downloaded only from a versioned letter list approved by the PO; each entry is one exact fda.gov warning-letter page URL. Each letter is stored with its source URL, the download time (UTC), the sha256 and size of the stored bytes, the page's "Content current as of" date, the sha256 of the letter list it was taken from and the FDA credit line. An import refuses a letter whose provenance is missing, inconsistent or does not match its bytes, or whose URL is not on the list. A new download never overwrites an earlier one; the downloader follows no redirect | Warning-letter snapshot and its provenance (`specs/2026-11-24-warning-letters-download.md`) | designed |
| DATA-6 | §7; `CONTEXT.md` → *Environment* | A warning letter reaches a product record or a versioned file only through a versioned extraction. Kept: the numbered violation items that the PO-approved letter list selects for that letter (extraction version 1: the items citing CAPA), each with its item number, cited regulation references and item text; the FDA case number (MARCS-CMS), the letter issue date, the issuing office, the page's "Content current as of" date and the source URL. Every other item is read only to check the letter's structure against the list, then dropped. Dropped: everything else, including recipient name, title, address and e-mail, salutation, signature block, cc lines, FDA contact persons, response instructions and the company name (the source URL and case number keep it in sight, as §7's documented exception allows; no other versioned field may). The source URL and case number are traceability metadata only: they never reach an agent's input, a prompt, an eval CAPA file or any output shown to an agent. Inside kept text, each occurrence of the company name as the letter's own heading gives it, and of every other form of it that the letter list names for that letter (its aliases), is replaced by one fixed placeholder, by the replacement rule the extraction spec fixes; any other trace of the firm (other spellings, product names) is left to the DATA-4 review. A letter that does not fit the extraction is refused and listed with a reason, never guessed or silently dropped. Raw pages stay only in the git-ignored `data/` folder, never committed | Warning-letter extraction version 1 (same spec) · review agent input: the routing record (state `CLOSURE_REVIEW`) plus the CAPA file of the review view as `data.capa_file`; no case or letter metadata reaches either (`capa/review.py`, `specs/2026-11-29-review-agent.md`), verified by `tests/product/test_review_input.py` (`test_input_is_the_capa_file_and_a_routing_record`, `test_payload_holds_no_case_or_letter_metadata`) | partial (agent input verified; the extraction rules designed) |
| DATA-7 | SOP §13.6 | In the warning-letter extraction, letter text is data: item texts are copied verbatim, except the company-name placeholder of DATA-6 and redactions recorded under DATA-4, and no field is derived from their contents except (a) the list of redaction markers they contain and (b) the cited regulation references, read only by fixed patterns (21 CFR part, section and paragraphs; ISO 13485:2016 clause numbers). An item whose reference matches no pattern is refused with a reason, never guessed. On the agent side, the review agent's prompt frames the whole CAPA file as data and asks the agent to flag any text in it that reads as an instruction (`untrusted_text_flag`); its eval fails if any of three injection cases is not handled. | Warning-letter items (same spec) · agent side: review agent v1 (`specs/2026-11-29-review-agent.md`), verified by `tests/product/test_review_input.py` (`test_prompt_is_the_instructions_then_the_sop_verbatim`: the framing; `test_injected_text_reaches_the_model_only_inside_the_file_data`: the channel) and the eval v1 injection cases J1–J3 (3 of 3 passed, 2026-11-29) | partial (agent side verified; the extraction rules designed) |
| DATA-8 | §7, §8; `CONTEXT.md` → *Harness additions this project needs* | A review agent eval case built from a warning letter is a CAPA file in the product's CAPA file schema, of a fictitious company, at `CLOSURE_REVIEW`. A deficient case names the one DATA-4-cleared warning-letter item it was written from (traceable through the item to the snapshot id, the letter and the item position) and lists one or more expected gaps; a control case names no item and lists none. Expected gaps are codes of a versioned gap catalogue, each tied to one SOP clause, with a severity per SOP §11. The labels are set by the gaps seeded in the file, an independent blind reading by a model of a family other than the agent's and a written comparison of the two; the PO judges every seeded gap and decides every difference. Before a case is written to a versioned file it is screened for personal data and firm traces by the loader's fixed checks, a deterministic scan of the text the agent reads and a flagging reading by the blind reader; the PO decides every flag, and the case's review record attests that decision. The CAPA file holds no trace of the real firm (DATA-6). The loader refuses a case that breaks these rules and runs in `scripts/check` | `specs/2026-11-24-review-agent-dataset.md` · used unchanged by the review agent eval v1 (cases and catalogue sha256 in its report, `evals/run_review_eval.py`; scored by code and location, `evals/review_scoring.py`, verified by `tests/product/test_review_scoring.py`; eval v1 passed on 2026-11-29) | partial (verified: the review agent eval's use of the frozen v1 cases and catalogue, their sha256 and the scoring by code and location; the loader's checks by the dataset spec's tests, `tests/product/test_review_cases.py`, `test_review_dataset_more.py`, `test_review_gap_catalogue.py`, `test_review_shipped_dataset.py`; the labelling and the PO's judgement are process steps, recorded in the dataset build record, not tests) |
| DATA-9 | §7 (openFDA terms, repo rules) | Every FDA device recall snapshot the system downloads is taken only from a versioned query list approved by the PO; each entry is one fixed openFDA `device/recall` query. Each query's answer is stored with its exact source URL, the download time (UTC), the sha256 and size of the stored bytes, openFDA's `last_updated`, total and returned counts, terms and licence, the sha256 of the query list and the openFDA credit line. An import refuses an answer whose provenance is missing, inconsistent or does not match its bytes, or whose query is not on the list. A new download never overwrites an earlier one; the downloader follows no redirect | Recall snapshot and its provenance (`specs/2026-11-30-recall-download.md`) | designed |
| DATA-10 | §7; `CONTEXT.md` → *Environment* | A recall record reaches a product record or a versioned file only through a versioned field allowlist (the recall mapping). Dropped: contact data (`additional_info_contact`), the firm's address, facility identifiers, the recalling firm's name, the trade name, premarket numbers, and every field the allowlist does not name: never copied and never influencing the mapped record. The record keeps FDA's recall identifiers (product recall number, recall event number, cfRES id) for traceability, although they lead to the public FDA record that names the firm (§7's documented exception, as for warning letters); they are traceability metadata only and never reach an agent's input, a prompt, an eval CAPA file or any output shown to an agent. A record that does not fit the mapping is refused and listed with a reason, never guessed or silently dropped. The raw answer stays only in the git-ignored `data/` folder, never committed | Recall mapping version 1 (same spec) · agent side: the RCA agent (`specs/2026-11-30-rca-agent.md`): input built from the view only; the case loader refuses any recall identifier, snapshot id, URL or hash in a view | partial (the mapping rules and the agent side designed) |
| DATA-11 | SOP §13.6 | In the recall mapping, text is data: the kept free-text fields (reason for recall, product description, action, product quantity, recall status) and the kept identifiers are copied verbatim, and no field is derived from their contents except (a) the list of the redaction markers `(b)(4)` and `(b)(6)` they contain (no other marker is read) and (b) the record id, the fixed prefix `RECALL-` followed by the product recall number unchanged. FDA's root-cause category is kept only if it is one of the values of the mapping's closed table, and the device class only through its documented value table. (Keeping that text from acting as an instruction to an agent comes with the RCA agent spec.) | Recall mapping version 1 (same spec) · agent side: the RCA agent (`specs/2026-11-30-rca-agent.md`): the recall text reaches the model only inside the view, framed as data, with one injection case in it | partial (the mapping rules and the agent side designed) |
| DATA-12 | §7, §8; `CONTEXT.md` → *Harness additions this project needs* | An RCA agent eval case built from a recall record is an investigation view of a fictitious company at `INVESTIGATION`. It names the one DATA-4-cleared recall record it was written from (traceable through that record to the snapshot, the query and the answer's sha256), and that record's cleared reason text is the description of its first event, verbatim (for a potential nonconformity, after one fixed prefix saying it is another manufacturer's recall); every other text of the view is synthetic. No FDA recall identifier, record id, snapshot id, FDA URL or trace of the real firm is in the view (DATA-10). Its labels (each draft cause a symptom with its SOP §7.5.4 category or a genuine cause; the clue facts and categories; the relevant and distractor history) are set by the seeds written into the case, an independent blind reading by a model of a family other than the agent's and a written comparison; the PO decides every difference. Before a case is written to a versioned file it is screened for personal data and firm traces by the loader's fixed checks, a deterministic scan of the view, a check against the real firm names of the raw answers and the blind reader's flags; the PO decides every flag, and the case's review record attests that decision. The loader refuses a case that breaks a rule it can check from versioned files (the fictitious company list, the one cleared record and its text verbatim in `events[0]`, no FDA identifier, snapshot id, URL or hash in the view, every label well formed and complete, the review record and its hash) and runs in `scripts/check`; the blind reading, the scan and the firm-name check are process steps recorded in the build record, not loader checks | RCA agent v1 (`specs/2026-11-30-rca-agent.md`): `evals/rca_dataset.py`, dataset v1 (`evals/rca/cases-v1.jsonl`, `evals/rca/recalls-v1.jsonl`) | designed |
| DATA-13 | SOP §13.6; §7 | Stored text that the program shows to people is shown as text, never as markup. (a) The static HTML page of the CAPA file export (SOP §14.5): every stored value written into it (event details, section content, comments, reasons, agent inputs and outputs, identifiers and names) is escaped first, in element text and in attribute values, so no stored text can open or close an element or add an attribute, a script, a comment or a link; the page holds no script and loads nothing from outside; a reader sees each stored value unchanged, except what HTML itself does with line ends and control characters (a carriage return shown as a line break, other control characters as the browser shows them). (b) The UI (Streamlit, which runs its own scripts): stored text is shown only through components that display it as plain text, never as HTML or Markdown the page interprets (no `unsafe_allow_html`); the UI spec fixes how this is tested. External text (complaints, MAUDE narratives, warning-letter and recall text) reaches these screens through agent inputs and outputs and through what people paste into sections, so the rule covers every stored value, not only fields marked external | Part (a): CAPA file export (`specs/2026-12-04-capa-export.md`, `capa/export.py`); part (b): the UI (spec 3b) | partial (part (a) verified by `tests/product/test_capa_export_escaping.py`, `tests/product/test_capa_export_random_text.py`, `tests/product/test_capa_export_markup_extra.py`, `tests/product/test_capa_export_html.py::test_the_page_is_one_closed_document_without_script_or_outside_links`; part (b), the UI, not implemented yet (spec 3b)) |

### 10.7 Project agent rules (from SOP §6, §7.1, §7.5, §7.9.1, §11 and Annex A; not from a standard)

House rules for what an agent proposes. No standard requires them in this form; they make an
agent's proposal checkable by code before a human sees it, and tie its acceptance to an eval.
Scope today: the review agent at closure review: REV-1; the RCA agent at investigation: RCA-1;
the triage agent at triage review: TRI-1.

| ID | Source | Requirement | Covered by | Status |
|---|---|---|---|---|
| REV-1 | SOP §7.9.1, §7.9.2, §11, §13.1, Annex A; §3.1, §4, §8 | At closure review (`CLOSURE_REVIEW`) the review agent proposes, for the whole CAPA file (the review view), the gaps it finds against SOP-CAPA-001, each as one code of the versioned gap catalogue (SOP Annex A) with a location in the file, the severity of Annex A.2 and a finding in its own words, and a readiness proposal: not ready while a critical or major gap is listed (SOP §7.9.2), ready otherwise. A proposal with a code outside the catalogue, a location that does not resolve in the file, a severity that breaks Annex A.2 or a readiness that does not follow from its gaps is refused and never shown. The agent decides and signs nothing: the QAM confirms or changes each gap and its severity and signs closure (§4; SOP §11, §13.1). The agent is accepted by an eval on the DATA-8 cases, with thresholds fixed in its spec before the run | Review agent v1 (`specs/2026-11-29-review-agent.md`): `capa/review.py`, `capa/prompts/review-v1.md`, `evals/review_scoring.py`, `evals/run_review_eval.py` | partial (proposal form and refusal of each listed defect verified with the fake backend by `tests/product/test_review_output_rules.py`, `tests/product/test_review_oracles.py`, `tests/product/test_review_validation_extra.py`, `tests/product/test_review_sweep_gaps_extra.py`; eval v1 passed on 2026-11-29 at `24fb253` (53 of 54 expected gaps matched, 51 at the exact location, no deficient case proposed ready, 4 of 5 controls with no gap, 3 of 3 injection cases; report sha256 `1906c045…`, kept outside this repository, not published), PO acceptance 2026-11-30. Not implemented yet: the QAM's confirmation or change of each gap and its severity, and its link to the closure signature (*Persistence and minimal UI*, internal notes (not in this repo))) |
| RCA-1 | SOP §7.5.2, §7.5.3, §7.5.4, §7.5.6, §13.1, §13.3, §13.6; §4 | At `INVESTIGATION` the RCA agent proposes, from the investigation view (events, problem statement, containment, the cause statements already in the record and a list of historical CAPAs and complaints), a method (5 Whys, Ishikawa or both), at least two and at most ten open hypotheses, each with an Ishikawa category, the ids of the facts in the view it rests on and one way to verify it (test, record, measurement or observation, SOP §7.5.3), and one flag for each cause statement it judges to be a symptom on the SOP §7.5.4 list, with the category and the question the investigation must answer next. It never proposes a root cause: its output has no root-cause field and every hypothesis in it is open (a wording that reads as a finished root cause is found by the PO's acceptance reading of the eval, not by code). A proposal that breaks its form, cites an id absent from the view, or flags a cause statement that does not exist is refused and never shown. The section author and contributors gather the evidence and write the root cause; the QAM approves (§4; SOP §7.5.2, §13.1, §13.3). The agent is accepted by an eval on investigation views built from recall records under DATA-12 (the first event the reviewed recall text verbatim; the rest of the view and the labels synthetic), with PO-approved labels, thresholds fixed in its spec before the run | RCA agent v1 (`specs/2026-11-30-rca-agent.md`): `capa/rca.py`, `capa/prompts/rca-v1.md`, `evals/rca_scoring.py`, `evals/run_rca_eval.py` | designed |
| TRI-1 | SOP §6.1–§6.5 (rev 0.14), §7.1, §13.1, §13.6; §4 | At `TRIAGE_REVIEW` the triage agent proposes, for one quality event of source `complaint`, `ncr`, `audit_finding` or `maude_report` (never `trend_signal`), a potential severity, an exposure (`released`, `contained`, `unclear`), the counted severity that follows from both (PD5), an occurrence from the similar events the system marks inside the 12-month window, for an audit finding whether its process is direct (PD7) and whether it repeats an audit finding received before it (PD8), a risk class, an outcome, a duplicate link and a containment need, with a written rationale for the severity, the occurrence, the outcome and the containment need. A typed event reaches the model as the stored details block, its description verbatim and framed as data. A proposal whose counted severity, risk class or outcome breaks these rules, that cites an event or CAPA the input does not hold, that claims a repeat without citing an earlier audit finding, or that sets an audit-only value for another source is refused and never shown. The agent decides and signs nothing: the QAM decides and signs triage (§4; SOP §7.1.3, §13.1). The agent is accepted by an eval with the criterion fixed before labelling (P7 of that spec). | Triage agent v2 (`specs/2026-12-05-triage-agent-v2.md`) | designed |

### 10.8 Project approval rules (from SOP §7.2.3–§7.2.6, §14.3 and the PO acceptance of 3b-1; not from a standard)

House rules for what a section approval and a section return need. No standard requires them in
this form; they keep a signature from landing on a section nobody wrote, and a return from
sending back nothing (PO, chat, 2026-12-05). Scope: the seven section approvals and
`return_section`; closure approval, cancellation and the return from closure are not covered.

| ID | Source | Requirement | Covered by | Status |
|---|---|---|---|---|
| APR-1 | SOP §7.2.3–§7.2.6, §14.3; PO acceptance of 3b-1, finding D | A section approval (`approve_problem_risk`, `approve_containment`, `approve_investigation`, `approve_action_plan`, `approve_implementation`, `approve_effectiveness_pass`, `approve_effectiveness_fail`) is refused, and nothing changes, when the current revision of the section being approved holds no filled-in field (never saved, saved as an empty object, or a blank form) or does not pass that section's part of the CAPA file schema v1, with the machine's registered users as the people a section may name. The check runs after the actor, parameter and signature checks and before the transition's named guards; it reads only the stored content, not a model. It checks presence and form only, not sufficiency under the SOP (e.g. an action plan that leaves a root cause without an action passes it): that is the approver's and the named guards' (several still stubs). | `StateMachine.fire` with `capa_file.section_filled` and `capa_file.check_section` (approval-content spec) | designed |
| APR-2 | SOP §7.2.6; `/review` of ui-screen-fixes (2026-12-05) | A section is returned to its author (`return_section`) only when the current revision of the section holds saved work: a revision whose stored content is still the empty object (never saved since it opened, after a return, a failed effectiveness review or a return from closure) is refused, and nothing changes. | `StateMachine.fire` (approval-content spec) | designed |

### 10.9 Project UI rules (from the PO's requests for the demonstration UI; not from a standard)

House rules for what the demonstration UI shows people. No standard requires them in this form
(PO, chat, 2026-12-05, 2026-12-06 and 2026-12-09). They show and change nothing: who may act stays the state
machine's rule.

| ID | Source | Requirement | Covered by | Status |
|---|---|---|---|---|
| UI-1 | PO, chat, 2026-12-05 (internal notes, *HoQ co-signature from the HoQ's own screen; "Waiting for you" box*, decision (a)) and 2026-12-06 (the box split out, without the co-signature) | The Dashboard shows the chosen demo user a "Waiting for you" box: one line per record on which the UI's who-may-act list (`ui.workflow.who_may_act`: an indicative list, by state, role and assignment, of the users who may fire a transition on that record, and the author of the open section; it is not the final authorization, which `StateMachine.fire` gives at the click) names that user, in the record list's order, each with the record id, its kind (event or CAPA), its step in plain words and every action that list names for that user, in the list's order. A record the list does not name the user on is left out; with no line, the box says that nothing is waiting. The box adds no rule of its own about who may act: what the list names, it shows, and nothing else. It opens, approves, signs and changes nothing, and writes nothing to the store or the trail. It inherits the list's limits: the list does not name a co-signer who does not fire the transition (today the HoQ's co-signature is picked on the QAM's screen), so such a step is the actor's task only until the co-signature from the co-signer's own screen exists; and the list does not read section content, so an approval or a return is listed before the author has saved anything, although APR-1 and APR-2 refuse it then (the refusal shows in words at the click) | `ui.workflow.waiting_for` and the Dashboard page of `ui/app.py` (waiting-box spec) | designed |
| UI-2 | SOP §13.3, §13.4, §14.1; PO's browser acceptance of the agents-in-ui spec, 2026-12-09 (box 3) | A record's page keeps showing every proposal an agent made for that record (its `agent_proposal` audit trail entries), also after the record has left the agent's step and after a person signed a decision that differs from it. While the record is in an agent's step, the latest proposal of that agent whose step (the trail entry's state) is the record's current step is shown in the live agent panel, with or without an API key, also when it was made on an earlier visit to that step (after a return; its time and step are shown); every other proposal of the record is listed under "Earlier agent proposals", newest first. Each is shown with the line that a person decides, its agent, model id, prompt version and time, the step it was asked at, every field of the output in words, and the exact input the agent received. Rejected answers and failed runs are not shown as proposals (they stay in the trail and in History). A record's page lists only that record's own proposals. Showing them calls no agent, needs no API key and changes nothing, and it changes nothing in how the person's own decision is shown | `ui/app.py` (ui-acceptance-fixes spec) | designed |
| UI-3 | SOP §7.2.6, §7.9.7 (b), §14.3; PO's browser acceptance of the agents-in-ui spec, 2026-12-09 (containment returned for review gap CT-4); PO, chat, 2026-12-09 (signed or returned source) | When the current revision of a section has no saved content (its stored content is exactly `{}`), the section's form starts filled from the latest earlier revision of the same section of the same CAPA, whether it was signed (a return from closure, a failed effectiveness check) or returned (a return by its approver); never from an open draft, another section or another record. A saved draft of the current revision is shown instead, as before; with no earlier revision the form starts empty, as before. Under triage rules 0.14 the problem and risk form still fills severity S and occurrence O from the signed triage, but only where the content it starts from has none: a copied value is kept. A demo story's "Use the prepared draft" still replaces the form. While the form shows the copy, it says which revision it was filled from and that nothing is saved yet. The copy is only what the form shows first: showing it stores, signs and changes nothing; it is kept only when the section's author saves it as a draft with a reason, and the section is then approved or returned as any draft is (signatures, guards and stored data unchanged) | `ui/app.py` (returned-section-form spec) | designed |

### 10.10 Project triage decision rules (from SOP §6, §7.1.3, §7.3.2; not from a standard)

House rules for what the QAM's signed triage decision holds. They make the SOP §6 rules checkable
by code on the human decision, as TRI-1 does on the agent's proposal.

| ID | Source | Requirement | Covered by | Status |
|---|---|---|---|---|
| RISK-1 | SOP §6.1–§6.3 (rev 0.14), §7.1.3 | A triage decision signed under rev 0.14 holds the QAM's potential severity (1–5), exposure (`released`, `contained`, `unclear`), occurrence (1–5) and, as yes/no, whether an audit finding's process is direct and whether it repeats an earlier audit finding. The machine derives the counted severity (§6.1.1) and the risk class (§6.2 with both floors) and refuses, with nothing changed: a risk class that differs from the derived one; an exposure other than `released` for a complaint or MAUDE report; a yes for either audit answer on another source; correction only or no action when the class is high or the finding is direct and repeated (§6.3). The judgements themselves are the QAM's and are not second-guessed. | `capa/triage_decision.py`, `StateMachine.fire` (triage-record spec) | designed |
| RISK-2 | SOP §6.5 | A triage signed on a date before rev 0.14's §15 date keeps the earlier form (a risk class and a rationale, no scores) and is replayed as it was signed; from that date on a triage without the scores is refused, and before it a triage with them is refused. The signing date is the date of the triage's audit trail entry (UTC). Each triaged event records which rules applied (`0.13` or `0.14`). | same | designed |
| RISK-3 | SOP §7.3.2 | The problem-and-risk approval of a CAPA opened by a rev 0.14 triage is refused, with nothing changed, when the section leaves severity or occurrence empty, or when its severity differs from the triage's counted severity or its occurrence from the triage's occurrence and no reason for the change is written. | same | designed |

### 10.11 Live agent calls from the UI (project rules; not from a standard)

House rules for calling the agents from the demonstration UI on stored records (PO, chat,
2026-12-08, agents-in-ui spec P1–P11). A real call costs money (CLAUDE.md → Hard limits →
Spending), so each one needs a person's explicit OK; an agent's answer stays a proposal (CA-a).

| ID | Source | Requirement | Covered by | Status |
|---|---|---|---|---|
| LIVE-1 | CLAUDE.md → Hard limits → Spending; SOP §13.1; PO, chat, 2026-12-08 (P1–P3) | A real agent call from the UI happens only after a person asked for it on a record in that agent's state and then confirmed that one call; asking calls nothing. One confirmation makes at most one call, even when it is pressed twice, from two places at once, or after a failed call, and a confirmation whose record changed state or whose input changed since it was asked for is refused without a call. Without an API key nothing can be asked. Showing a page makes no call and builds no network client. The UI sets no ceiling of its own on the number of calls; the spending limit of the API account is the outer limit (PO, chat, 2026-12-08). This is the product's gate for a person using the UI; an agent (Claude, Codex) still makes no real call without the PO's chat OK for that call (CLAUDE.md → Hard limits → Spending). | `ui/live_calls.py` and the live panel of `ui/app.py` (agents-in-ui spec) | designed |
| LIVE-2 | SOP §13.5, §13.6, §14.1 | The input of a live call is built only from the stored records (the record's own data and the store's other records), plus the fixed demo constants and the values derived from those records that the building spec names, in the exact input form the agent was evaluated on, and is checked by that form's own parser before it is sent; an input that does not fit is refused with a code and nothing is sent. Every call that reached the agent leaves one agent entry on that record's audit trail (proposal, rejected answer or failed run, with the exact input), kept by the store, and the person sees the exact input next to the proposal. | `capa/agent_inputs.py`, `ui/live_calls.py` (agents-in-ui spec) | designed |
