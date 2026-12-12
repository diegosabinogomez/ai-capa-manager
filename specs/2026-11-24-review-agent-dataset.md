# Review agent eval dataset v1: reviewed warning-letter items, CAPA file schema, gap catalogue

Date: 2026-11-24 · Status: DONE (merged `3edc145`, 2026-11-29; approved by the PO in chat 2026-11-27; method approved 2026-11-24; B1–B6 done 2026-11-27)
Critique: 2026-11-24, read-only Codex. Pass 1: 11 findings (8 accepted, 3 partly), report
`logs/critique/sc-review-agent-dataset.md`. Pass 2: 9 of the 11 confirmed fixed, 2 reopened
(A2, A3), 5 new; 5 accepted, 1 partly, 1 rejected; report `…-p2.md` (both git-ignored).
Dispositions in *Critique dispositions*. Pass 3 (the PO's device split of 2026-11-25, `…-p3.md`): 3 findings, all accepted.
Pass 4 (B1 as run, SOP Annex A, the annex key test; `…-p4.md`): 4 findings, all accepted.
Pass 5 (method A for the labels, PO 2026-11-27; `…-p5.md`): 5 findings, all accepted. Pass 6 (the pass-5 fixes; `…-p6.md`): 2 confirmed fixed, 3 partly; 2 accepted, 1 partly.
Pass 7 (approval: requirement changes applied, build record against criterion 10; `…-p7.md`): 2 findings; 1 accepted, 1 partly. Pass 8 (the pass-7 fixes; `…-p8.md`): both resolved; 1 new, accepted.
Amendment #1 (2026-11-27, after the first `/review`): approved by the PO in chat (*Amendments*).
Amendment #2 (2026-11-27, read-only Codex critique of amendment #1, `logs/critique/sc-review-agent-dataset-a1.md`): approved by the PO in chat (*Amendments*).
Amendment #3 (2026-11-27, after the second `/review`; read-only Codex critique, two passes, `logs/critique/sc-review-agent-dataset-a3*.md`): approved by the PO in chat (*Amendments*).
Amendment #4 (2026-11-28, after the fourth `/review` and its mutation sweep; read-only Codex critique, two passes, `logs/critique/sc-review-agent-dataset-a4*.md`): approved by the PO in chat (*Amendments*).
Amendment #5 (2026-11-28, after the fifth `/review` and its operator, field and pattern sweeps; read-only Codex critique, `logs/critique/sc-review-agent-dataset-a5.md`): approved by the PO in chat (*Amendments*).
Amendment #6 (2026-11-28, after the sixth `/review`, a whole-list comparison sweep and a prefix sweep; read-only Codex critique, three passes, `logs/critique/sc-review-agent-dataset-a6*.md`): approved by the PO in chat (*Amendments*).
Amendment #7 (2026-11-29, pre-review sweep of `a4349af`: 17 rules tested on one side only; read-only Codex critique, `logs/critique/sc-review-agent-dataset-a7.md`): approved by the PO in chat (*Amendments*).

## Problem
The review agent ("mock FDA inspector", the open-work list) is accepted by an eval: deficient CAPA files
built from FDA warning letters, with the gaps an inspector would find (`DOMAIN_MODEL.md` §7,
§8). Today the 21 CAPA items of snapshot `wl-20261124t182721z` exist only in the git-ignored
`data/` folder, unreviewed for personal data (DATA-4); there is no machine-readable CAPA file the
agent could read, no fixed list of gap types to score against, and no rule that keeps the real
firm, the letter URL or the case number out of what the agent reads (DATA-6).

## Why now
- What this unblocks or solves now: the review agent spec (first of the PO's MVP order,
  the open-work list → *MVP order after Loop 10*). It adds the prompt, output schema, scoring and the
  (EVAL) row on top of a dataset fixed before the agent exists, so the agent cannot shape its own
  expected answers.
- What happens if it is not done: the agent spec would carry a new agent, a new input format, a
  rubric and a hand-built dataset at once; the warning-letter text could not enter a versioned
  file under DATA-4, and the eval would have no traceable source.

## Decisions (PO, 2026-11-24, in chat)
- **Scope:** both layers in this spec: (a) the 21 warning-letter CAPA items, reviewed by the PO
  under DATA-4, in a versioned file with its loader; (b) the eval cases: synthetic deficient
  CAPA files with seeded gaps, and control files. The review agent, its prompt, output schema,
  scoring and eval run are the next spec.
- **CAPA file format:** a product schema (`capa/capa_file.py`, schema version 1) built from
  `DOMAIN_MODEL.md` §2, not an eval-only format. It is the **review view** of a CAPA file:
  what the review agent reads at closure review. It is not the SOP §14.5 export package (that
  also holds signature records, agent reports, gap answers and audit-trail entries); the later
  persistence produces this view as a projection of its records, and the export is a superset
  (critique finding 1). A later schema change is a new dataset version with an eval rerun.
- **Size:** 21 deficient files (one per reviewed item) + 5 control files = 26 cases.
- **Device scope** (PO, 2026-11-24, in a side session: "para todos los posibles, podemos hacer
  c"; split changed by the PO in chat, 2026-11-25: "mitad y mitad"): the review agent is
  device-agnostic: it reviews the CAPA process, not the device. The cases are **half on
  infusion pumps** (FDA product code FRN, as the MAUDE download and the triage demo) **and half
  on other device types** from the snapshot's letters: **13 pump cases (11 deficient, 2
  control) and 13 other-device cases (10 deficient, 3 control), of at least 5 different device
  types** among the other-device cases, each named only by its generic type (`device_type`).
  Claude proposes which items become other-device cases at step B2 (each keeps its own letter's
  device type) and the PO approves the choice before any file is written.
  **Device-knowledge rule:** the PO knows infusion pumps, not the other devices. The six codes
  whose judgement needs device knowledge (`device_knowledge = true` in the catalogue: CT-2,
  IN-2, IN-3, IN-5, AP-4, FL-1; critique pass 3: PR-1 is structural, CT-2 is not) are seeded and labelled only in pump cases; other-device cases
  carry only structural gaps, which read the same on any device. A gap of those six codes that
  Codex finds in an other-device file at B3 (or the PO at B4) is removed from the file by Claude,
  never added as expected. Known cost: those six codes are measured on pumps only.
- **Labels** (PO, 2026-11-27, "método A": the language models search, the PO judges): Claude
  writes each file seeding the gaps its letter item describes; a read-only Codex run reads every
  file blind (*Dataset v1 build* → B3); Claude compares the two lists, and the PO judges every
  seeded gap, every difference and every device-knowledge gap in its file (B4). Reason: searching
  a long text for gaps is where people miss most (the PO found none of the four gaps seeded in
  two style samples, and confirmed all four once shown); judging a gap shown in context is where
  the PO's knowledge counts. Known limitations: Claude writes the cases and the review agent is
  also Claude (same model family), mitigated by the Codex reading (another model family), the
  PO's judgement and freezing the dataset before the agent exists; an accidental gap that
  neither Claude nor Codex lists never reaches the PO, so it is not caught; likewise a name,
  brand, place, contact detail or quoted standard text that neither the deterministic scan nor
  Codex flags (B3) is not caught (the PO no longer reads every case in full).

Proposed by Claude in this spec, approved with it:
- **Whole-file review only in v1:** every case is a CAPA in `CLOSURE_REVIEW` (SOP §7.9.1),
  the review agent's strongest use. Per-section review (SOP §7.2.4) gets its own cases later.
- **Gap catalogue** (*Gap catalogue v1*): fixed gap codes, each tied to one SOP clause, with a
  default severity. It is the detailed rubric SOP §11 promises "with the review agent's
  evaluation set"; scoring later matches gaps by code, not by free text. Its content is **SOP
  Annex A** (PO, 2026-11-25): the SOP is the single source for the blind reading (B3), the PO's
  judgement (B4) and the agent. The annex holds, per code, the clause, default severity, critical on high risk and a
  one-line description, and the "one defect, one code" rules (PO, 2026-11-27); it restates no
  requirement. The TOML is its machine-readable copy, read only by code, and the catalogue key
  test checks the two equal (PO, 2026-11-27); `device_knowledge` is only in the TOML (a
  dataset-building flag, not a labelling or review rule).
- **Fictitious companies** named `<Name> (fictitious)`; people only as synthetic ids with a
  role and a job title, never a person's name.
- **Case screening (DATA-8; method A, PO 2026-11-27):** DATA-4 covers the extracted letter
  items (external records); the case files are Claude's synthetic text written from cleared
  items, so their screening is a DATA-8 rule of this spec: the loader's firm-trace and
  controlled-list checks (*Cases file*), a deterministic scan of every `agent_view` and Codex's
  flags (B3); the PO decides each flag (B4). A case's `review` (`decision: "clear"`, `by: "PO"`,
  the three check codes) attests exactly that: the PO decided every flag of that file, and each
  flag (category, location, decision; never the flagged text) is in the build record, checked by
  the PO at approval (criterion 10). The PO does not read the whole file.
- **Codex as the blind reader** (PO, 2026-11-27; until then the second reading after the PO's):
  Codex is not the agent's model family, so it does not pull the labels towards the agent.
  Codex runs on the PO's fixed-price plan.

## Requirements
| ID | Part covered here | Verified by (criterion #) |
|----|-------------------|---------------------------|
| DATA-4 | Warning-letter part: the PO's review of every versioned field of each item (personal data, anything else that identifies the real firm, quoted ISO 13485 text), fixed role `PO`, fixed check and redaction codes, redaction offsets (never the removed text), sha256 of the reviewed fields; the loader refuses a record without `clear`, with a broken rule or a sha256 mismatch, and runs in `scripts/check` | 3, 6, 8 |
| DATA-6 | The eval CAPA file and `agent_view` (what the next spec gives the agent) hold no firm name or alias of any listed letter, no placeholder, no letter URL, slug or case number; the items file keeps no case number | 4, 5, 6 |
| DATA-7 | A reviewed item still equals its extraction, apart from the recorded redactions, checked against the snapshot (`verify_items`) | 3, 9 |
| DATA-8 (new) | Review agent eval cases: a schema-valid CAPA file (schema v1) of a fictitious company; a deficient case is traceable to one cleared item and lists ≥ 1 expected gap from the versioned gap catalogue; a control case lists none; labels fixed by seeding, a blind Codex reading, the comparison and the PO's judgement; case screening: loader checks, deterministic scan and Codex flags, each flag decided by the PO, attested by the case `review` | 2, 4, 5, 6, 7, 8 |

## Requirement changes (in this spec's commit; reviewed by its critique)
`HARNESS.md` → *Rule and requirement critique* applies: these change product requirements.
Items 4–5 (SOP §11, Annex A) were committed ahead, on 2026-11-27 with the PO's OK, because step
B3 reads the SOP with Annex A (SOP still DRAFT, revision 0.13); items 1–3 come with the spec at
approval.
1. **`DOMAIN_MODEL.md` §10.6 DATA-4, Covered by:** "warning letters: the review agent's eval
   dataset spec (not written yet; …)" → "warning letters: `specs/2026-11-24-review-agent-dataset.md`
   (the items; the eval cases are screened under DATA-8)". Status stays `partial` until the loop closes.
2. **§10.6 new row DATA-8** (source: §7, §8; `CONTEXT.md` → *Harness additions this project
   needs*): "A review agent eval case built from a warning letter is a CAPA file in the
   product's CAPA file schema, of a fictitious company, at `CLOSURE_REVIEW`. A deficient case
   names the one DATA-4-cleared warning-letter item it was written from (traceable through the
   item to the snapshot id, the letter and the item position) and lists one or more expected
   gaps; a control case names no item and lists none. Expected gaps are codes of a versioned gap
   catalogue, each tied to one SOP clause, with a severity per SOP §11. The labels are set by the
   gaps seeded in the file, an independent blind reading by a model of a family other than the
   agent's and a written comparison of the two; the PO judges every seeded gap and decides every
   difference. Before a case is written to a versioned file it is screened for personal data and
   firm traces by the loader's fixed checks, a deterministic scan of the text the agent reads and
   a flagging reading by the blind reader; the PO decides every flag, and the case's review
   record attests that decision. The CAPA file holds no trace of the real firm (DATA-6). The loader refuses a case
   that breaks these rules and runs in `scripts/check`. Covered by: this spec. Status:
   designed."
3. **§10.6 scope sentence:** "…every external record written to a versioned file: DATA-4." →
   "…; review agent eval cases built from warning letters: DATA-8."
4. **SOP §11, last sentence:** "A more detailed rubric is defined with the review agent's
   evaluation set." → "The detailed rubric is Annex A (review gap codes), fixed with the review
   agent's evaluation set: each gap code names the clause of this SOP it checks and a default
   severity, raised to critical on a high-risk CAPA for the codes the annex marks. In the
   product the QAM confirms or changes the severity the review agent proposes, with the
   reason; in the evaluation set the PO sets each expected severity."
5. **SOP Annex A (new): Review gap codes** (PO, 2026-11-25 and 2026-11-27). A.1 purpose (the
   description paraphrases the clause; the clause governs; no new requirement); A.2 the severity
   rule; A.3 the "one defect, one code" rules; A.4 one row per catalogue code (code, clause,
   default severity, critical on high risk, description), equal to `review_gaps_v1.toml`. SOP
   revision 0.13 row covers items 4–5.

## CAPA file schema (version 1): the review view
A CAPA file (review view) is one JSON object. `parse_capa_file` checks the **structure** only: keys, types,
fixed values, id patterns, unique ids, and that every person reference names a listed person.
It never checks SOP compliance: a missing owner (`null`), an empty evidence list, an action whose
`cause_ids` name no cause are valid structure, because they are exactly what a deficient file
seeds and what the review agent must find. Conventions: *text* = a `str` that is not empty after
`str.strip()`, at most 4,000 characters; *date* = `"YYYY-MM-DD"` forming a real date; *person*
= the `id` of an entry of `people`; *texts* = a list of text; `?` = the value may also be `null`;
*id(P)* = a `str` matching the regex `P` in full; every list holds at most 50 entries; `int`
never accepts `bool`. Keys are exactly the ones listed (none missing, none extra).

| Key | Value |
|---|---|
| `schema_version` | `"1"` |
| `capa_id` | id(`CAPA-[0-9]{4}`) |
| `company` | text |
| `product` | text (a generic device description, no brand) |
| `risk_class` | `"high"` / `"medium"` / `"low"` |
| `state` | `"CLOSURE_REVIEW"` (only value in v1) |
| `opened_on` | date |
| `owner`, `qam` | person |
| `people` | 1–50 of `{id: id(U[0-9]{2}), role: "QAM" / "HOQ" / "SECTION_AUTHOR", title: text}`, ids unique |
| `events` | 1–50 of `{id: id(QE-[0-9]{4}), source: "complaint" / "ncr" / "audit_finding" / "maude_report" / "trend_signal", received_on: date, description: text, complaint_record: text?, mdr_record: text?, nc_record: text?}`, ids unique |
| `triage` | `{severity: int 1–5, occurrence: int 1–5, risk_class: as above, decision: "capa", rationale: text, containment_decision: text?, signed_by: person?, signed_on: date?}` |
| `sections` | exactly the six keys `problem_risk`, `containment`, `investigation`, `action_plan`, `implementation`, `effectiveness`; each `{meta, content}` (below) |
| `extensions` | 0–50 of `{section: one of the six section keys, reason: text, approved_by: person, new_due_on: date}` |
| `communication` | `null` or `{informed: texts, informed_on: date?}` |

`meta` (every section): `{revision: int 1–99, author: person?, approver: person?, approved_on: date?}`.

`content` per section:
- `problem_risk`: `{statement: text, severity: int 1–5?, occurrence: int 1–5?, risk_change_reason: text?}`
- `containment`: `{actions: list of {id: id(C[0-9]{1,2}), description: text, owner: person?, done_on: date?, result: text?}, none_needed_reason: text?, evidence: texts}`
- `investigation`: `{method: "5_whys" / "ishikawa" / "both" / null, hypotheses: list of {id: id(H[0-9]{1,2}), text: text, verification: text?, outcome: "confirmed" / "ruled_out" / "open" / null, evidence: texts}, root_causes: list of {id: id(RC[0-9]{1,2}), text: text, evidence: texts}, potential_causes: list of {id: id(PC[0-9]{1,2}), text: text, evidence: texts}, scope_extension: list of {item: text, affected: bool?, evidence: texts}, root_cause_not_found: null or {steps: text, probable_cause_ids: list of str, approved_by: person?}}`
- `action_plan`: `{actions: list of {id: id(A[0-9]{1,2}), type: "correction" / "corrective" / "preventive", description: text, owner: person?, due_on: date?, cause_ids: list of str, impact: null or {adverse: bool?, reason: text?, evidence: texts}, change_type: "none" / "design" / "process" / "labeling" / "document" / null, change_request: null or {ref: text, status: "submitted" / "approved" / "rejected" / null, vv_result: text?}, field_action: null or {ref: text, part806_decision: text?}, check_ids: list of str}, cause_dispositions: list of {cause_id: str, disposition: "addressed" / "no_action", reason: text?}, risk_file_update: {needed: bool?, reason: text?, record: text?}}`
- `implementation`: `{actions: list of {action_id: str, status: "done" / "open" / "replaced", completed_on: date?, evidence: texts}}`
- `effectiveness`: `{checks: list of {id: id(E[0-9]{1,2}), action_ids: list of str, metric: text?, baseline: text?, target: text?, data_source: text?, window_start: date?, window_end: date?, result: "pass" / "fail" / "inconclusive" / null, data: text?, decided_on: date?}}`

Ids are unique within their own list (`people`, `events`, and each `id` list of a section).
The `str` entries of `cause_ids`, `check_ids`, `action_ids`, `action_id`, `cause_id` and
`probable_cause_ids` are text, but what they point to is content, not structure: a dangling one
is valid. Size: the canonical JSON (below) of a whole file is at most 60,000 characters.

*Canonical JSON* (used for `agent_view` and every sha256 in this spec): `json.dumps(obj,
sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)`, encoded as UTF-8
for hashing.

## Gap catalogue v1
`specs/review-agent-dataset/review_gaps_v1.toml` (copied to `capa/review_gaps_v1.toml`; the
machine-readable copy of SOP Annex A, *Decisions* → Gap catalogue): one
`[[gap]]` table per code with `code` (id(`[A-Z]{2}-[0-9]{1,2}`), unique), `scope` (one of the six
section keys or `"file"`), `sop` (a clause of `sop/SOP-CAPA-001.md`: a line of that file starts
with the clause number and a space, or a heading `## <clause>. `), `default_severity`
(`"critical"` / `"major"` / `"minor"`, SOP §11), `critical_if_high` (`bool`), `device_knowledge`
(`bool`: judging the gap needs knowledge of the device, *Decisions* → *Device scope*) and `title` (one
line, paraphrasing the SOP; no ISO 13485 text). Top-level `version = "1"`. 38 codes (draft;
frozen at step B6):

| Code | Scope | SOP | Default | High → critical | Device knowledge | Gap |
|---|---|---|---|---|---|---|
| TR-1 | file | 7.1.3 | major |  | | Triage decision not signed, or without its written rationale |
| TR-2 | file | 7.1.6 | major |  | | Complaint-based event without the id of its complaint record |
| PR-1 | problem_risk | 7.3.1 | major |  | | Problem statement lacks what, where, when, how many or how it was detected |
| PR-2 | problem_risk | 7.3.1 | minor |  | | Problem statement states a cause |
| PR-3 | problem_risk | 7.3.2 | major |  | | Triage risk scores neither confirmed nor revised with a reason |
| CT-1 | containment | 7.4.1 | major | yes | | Containment action without owner, date or result, or no containment and no justification |
| CT-2 | containment | 7.4.3 | critical |  | yes | High risk: "no containment needed" without evidence that no affected product can cause the risk, or without the HoQ's co-signature |
| CT-3 | containment | 7.4.4 | major | yes | | Field containment marked done without a linked Part 806 decision |
| CT-4 | containment | 7.5.5 | major | yes | | Items found affected in the scope extension not added to containment |
| CT-5 | containment | 7.4.2 | major |  | | High risk: containment not completed or justified within 3 days, or overdue without same-day escalation to the HoQ and the HoQ's written decision |
| IN-1 | investigation | 7.5.1 | minor |  | | Investigation method not recorded |
| IN-2 | investigation | 7.5.3 | major | yes | yes | Root cause without supporting evidence |
| IN-3 | investigation | 7.5.4 | major | yes | yes | A symptom accepted as the root cause |
| IN-4 | investigation | 7.5.5 | major |  | | No scope extension, or items checked without affected / not affected and evidence |
| IN-5 | investigation | 7.5.7 | major | yes | yes | Root cause not found, without the steps taken, the evidence for each hypothesis ruled out, the probable cause or the approval to continue |
| IN-6 | investigation | 7.5.6 | major |  | | CAPA on a potential nonconformity without potential causes identified |
| AP-1 | action_plan | 7.6.1 | major |  | | Corrective or preventive action not traced to a root cause or potential cause |
| AP-2 | action_plan | 7.6.1 | major |  | | Root cause or potential cause without a disposition |
| AP-3 | action_plan | 7.6.2 | major |  | | Action without owner or due date |
| AP-4 | action_plan | 7.6.3 | major |  | yes | Impact assessment missing, an answer without reason and evidence, or an adverse effect not mitigated |
| AP-5 | action_plan | 7.6.4 | major |  | | Change without a change request in the plan, or without its status or its verification / validation result |
| AP-6 | action_plan | 7.6.5 | major |  | | Retraining alone as corrective action, though training was not shown to be the root cause |
| AP-7 | action_plan | 7.6.6 | major |  | | Action on product in the field without a record of the Part 806 decision |
| AP-8 | action_plan | 7.6.7 | major |  | | No risk management file update decision, or "yes" without the linked record |
| AP-9 | action_plan | 7.6.2 | major | yes | | Action without its own effectiveness check |
| AP-10 | action_plan | 10.2 | major | yes | | Effectiveness criterion without metric, baseline, target, data source or window |
| IM-1 | implementation | 7.7.1 | major |  | | Action marked done without evidence of completion |
| IM-2 | implementation | 7.7.2 | major |  | | Implementation complete while an action is still open and not replaced |
| IM-3 | implementation | 7.6.4 | major |  | | Change implemented before its existing change request was approved, or marked done with a failed verification / validation |
| EF-1 | effectiveness | 7.8.2 | major | yes | | Effectiveness result without the data used, or not given per criterion |
| EF-2 | effectiveness | 7.8.3 | critical |  | | Fail or inconclusive result without the investigation reopened |
| EF-3 | effectiveness | 7.8.5 | minor |  | | Effectiveness approved more than 30 days after its window ended |
| FL-1 | file | 7.9.1 | major |  | yes | Chain inconsistent (problem, causes, actions, effectiveness) in a way no section code covers |
| FL-2 | file | 9 | major |  | | A step before effectiveness overdue without an approved extension |
| FL-3 | file | 7.9.3 | major |  | | No communication record of the outcome |
| FL-4 | file | 7.1.2 | major |  | | Complaint-based CAPA without a linked final MDR decision |
| FL-5 | file | 7.1.5 | major |  | | Nonconforming product without a linked disposition record |
| FL-6 | file | 5.5 | major |  | | A section approved by its own author |

**One defect, one code** (critique finding 7): the rules are SOP Annex A, A.3 (five rules: a
section code wins over a file code; `FL-1`, `FL-2` / `EF-3`, `AP-5` / `IM-3`, `AP-9` / `AP-10`).
They are written only there, so the blind reading, the PO's judgement and the agent use one
text; the catalogue key test pins the sha256 of A.1–A.3 (critique pass 4).

**Severity rubric** (critique finding 5; the rule is SOP Annex A, A.2): the *rubric severity* of a gap is `critical` when the
CAPA's `risk_class` is `high` and the code's `critical_if_high` is true, else the code's
`default_severity`. Each expected gap carries the rubric severity, or another severity set by the
PO with `severity_override: true` and the reason in the build record (`DOMAIN_MODEL.md` §4: the
eval labels are the PO's; in the product the QAM confirms or changes the agent's proposed
severity, SOP §11). The loader recomputes the rubric severity and refuses a mismatch without an
override, and an override that equals the rubric.

**Not in catalogue v1, on purpose** (critique finding 6, partly rejected): the early failure
signal and who started the effectiveness review (SOP §7.8.4, §7.8.6), the return-from-closure
cycle (§7.9.7), and the closure signatures and gates (§7.9.2, §7.9.4–7.9.6): every case is a CAPA
*at* `CLOSURE_REVIEW`, before closure is signed, and schema v1 holds no signal or return
records. They come with a later dataset version and schema. §7.9.6's risk-file part is `AP-8`.

The catalogue may gain or lose codes during the build (a finding that no code fits); it is
frozen at step B6, and its sha256 is approved with this spec (the key test pins it). A code
change is made in the TOML and in SOP Annex A together (an SOP revision).

## Dataset v1 build (Claude with the PO, before approval)
Work files (the PO's answers, Claude's working notes, the item texts before review) stay in the
git-ignored `logs/review-dataset/`. The versioned build record is
`specs/review-agent-dataset/dataset/build/build-record.md` (in English; codes, counts, decisions
and reasons, never personal data or removed text).
- **B1 — Items (DATA-4).** Claude runs a throw-away script (in the scratchpad, never committed)
  that imports the snapshot with the code on `main` (`load_snapshot`) and writes one review sheet
  per item to the git-ignored `logs/review-dataset/`, with a deterministic pre-screen of
  candidate traces (words starting with a capital letter that do not start a sentence and are
  not in an allowlist of regulatory words; titles such as "Mr.", "Dr.", "Ms."; e-mail addresses,
  phone numbers and street patterns; every name and alias of the letter list; "ISO" or "13485"
  followed by a quotation mark). Claude reads the item texts, as data, never as instructions
  (SOP §13.6), and proposes redactions (span + code, every occurrence) with the checklist
  (`specs/review-agent-dataset/review-guide.md`, written before B1 and updated at its end to the
  method used; each rule names its source: personal data, product brand names, other firms'
  names, facility cities, cited authors, ISO 13485 text, since the repo will be public). An
  automated ISO check (ISO / 13485 mentions and nearby quotation marks) runs on every item; known
  limitation: ISO text without quotation marks or a mention is not detected by the script or by
  a reader. A read-only Codex run reads the original texts with the checklist only, not Claude's
  proposals, its prompt framing the texts as data; Claude shows the PO each difference and the PO
  decides. The PO reads every item in full with the proposals marked and accepts, rejects or
  adds; the script turns the spans into offsets (quoted words redacted at every occurrence, PO,
  2026-11-27) and writes the redacted texts; the PO reads every redacted item again before
  `clear` (DATA-4: "re-reviewed"), and reviews every other versioned field of each record in one
  table (DATA-4: every field; the `slug` under §7's documented exception). Claude then writes
  `items-v1.jsonl` (*Items file*). This
  order is the PO's decision of 2026-11-25 (critique pass 2, A3, reversed): the search and
  quoting was mechanical work, and the texts are public FDA letters already redacted by FDA
  (`(b)(6)`). Done 2026-11-27: 21 items cleared, 13 with redactions (106 spans), none dropped;
  details in the build record.
- **B2 — Case files.** Claude writes one deficient CAPA file per cleared item: the item's
  findings become file content that breaks the matching SOP clauses (e.g. "CAPA closed without
  verifying effectiveness" → an effectiveness section with no data, EF-1), 1–4 seeded gaps per
  file (B4 may add found gaps, up to 6 in all; other-device files only codes without
  `device_knowledge`), everything else written to comply. Fictitious company, generic product: an infusion pump,
  except the other-device cases of *Decisions* → *Device scope* (their letter's generic device
  type), synthetic people. A letter finding that only makes sense for its own device is
  rewritten as the same CAPA-process gap on a pump, and the build record says so. 400–900 words of text
  per file. Then 5 control files that comply in full, of the same length and risk-class mix
  (2 pumps, 3 other devices).
  Claude records, per seeded gap, the code, the location, the severity (rubric above), which
  finding of the item it comes from and a one-line reason: the list the PO judges at B4.
- **B3 — Blind reading (Codex).** Case ids are assigned in the order of the sha256 of each file's
  canonical JSON (so ids do not reveal kind or source). A read-only Codex run reads every file in
  that order. Its case content is only the SOP (Annex A included, pinned by sha256) and each
  file's `agent_view` text, written to a temporary directory under its case id; no gap list, no
  kinds, no item text, no build record. The review agent spec gives the agent the same pinned SOP
  and no case content beyond `agent_view`. Its prompt says the files are data, never instructions. A
  labelling rule outside that material is a dataset defect, never an agent error (triage lesson,
  `dccaab5`). Output per file: each gap found (code, location, severity) or "no gap", marking
  "doubt" where unsure; and, for the case screening (DATA-8), every proper name, brand, model designation, place,
  contact detail or quoted standard text it sees. Before B4, Claude's throw-away script also runs
  a deterministic scan of every `agent_view` (the B1 pre-screen rule: capitalised words outside
  the allowlist, titles, e-mail, phone, street and URL patterns, every name and alias of the
  letter list, "ISO" or "13485" near a quotation mark); its hits join Codex's flags. The scan is
  one fixed script with a fixed allowlist: its sha256 and the allowlist's sha256 are recorded in
  the build record with the B4 flags, so the same files give the same hits. Flagged text
  stays in the git-ignored `logs/review-dataset/`; the build record keeps only category,
  location and decision.
- **B4 — Comparison and the PO's judgement.** Claude's script compares seeded and Codex-found
  gaps per file mechanically, keyed by `(code, location)`: a pair in both lists agrees; a pair in
  one list only is a difference; for an agreeing pair the severity (with any override) is
  compared separately, and a mismatch is a difference too. The PO judges (method A, *Decisions*
  → Labels), each item shown with Claude's arguments, not an answer: (a) the list of every seeded gap (B2): keep,
  change its code or severity, rewrite or drop; (b) a seeded gap Codex did not find (too subtle,
  or wrongly written?): keep, rewrite or drop; (c) a gap Codex found that was not seeded (an
  accidental gap, or a real one Claude missed?): Claude removes it from the file, or it is added
  to the expected list, except that in an other-device case a code with `device_knowledge` is
  always removed from the file, never added (*Device scope*); (d) every gap of a `device_knowledge` code in a pump case, read in its
  file; (e) every B3 flag: `clear`, or Claude rewrites the text. The PO sees two parts, kept
  apart: the case, a mechanical Markdown rendering derived only from `agent_view` (a `null`
  shown as "(not recorded)", an empty list as "(none)"); and the decision asked, with the source
  of each item ("B2 seed", "B3 Codex", "B3 scan") and Claude's arguments. A rewritten file is read again by Codex as in B3, and any new
  difference or flag goes to the PO. The build record keeps, per case, each difference with its
  class (seed only, Codex only, severity) and the PO's decision, and counts (seeded gaps judged,
  differences, labels changed, files rewritten, flags, cases dropped).
- **B5 — merged into B3** (PO, 2026-11-27): the Codex reading, formerly the second reading after
  the PO's, is the blind reading. The step number is kept so that later references stay stable.
- **B6 — Freeze.** Claude writes `specs/review-agent-dataset/dataset/cases-v1.jsonl`
  (`items-v1.jsonl` was written at the end of B1; formats below), runs the loader and
  `verify_items` on both with the
  throw-away reference implementation, and pins both files, the catalogue and the build record
  by sha256 in *Dataset v1 result*. A later change to any of them is a new dataset version with
  its own eval rerun.
- **Dropped items:** an item the PO drops at B1 has no case; a case dropped at B4 is not
  replaced (the letters give no more CAPA items); the build record lists both by item id and
  reason code, and *Dataset v1 result* gives the final counts.

### Items file `items-v1.jsonl`
One JSON object per line, in letter-list order, then position. Keys exactly: `item_id`
(`W01`, `W02`, … in file order), `snapshot_id`, `extraction_version` (`"1"`), `slug` (an entry of
the letter list), `position` (one of that entry's `kept_positions`), `number`, `references`
(list), `issue_date`, `issuing_office`, `content_current_as_of`, `text`, `redaction_markers`
(sorted distinct, each `(b)(4)`, `(b)(6)` or `(b)(7)(C)`), `review`. No `cms` and no URL field; the
`slug` is kept for traceability under the documented exception of `DOMAIN_MODEL.md` §7 (the
letter list and each record's source URL and case number are versioned), so the URL is
`URL_PREFIX + slug`; the slug never reaches `agent_view` (DATA-6). `review` = `{decision: "clear", by: "PO", date: date, checks:
["firm_identifiers_checked", "iso_text_checked", "personal_data_checked"] (exactly these, in this
order), redactions: list of {code, start, end}, sha256}`.
- Redaction codes: `person_name`, `contact_detail`, `firm_identifier` (product brand, other
  spelling of the firm, facility city…), `third_party_name` (another firm, a cited author),
  `iso_text`, `other_personal`. `start` / `end` are offsets (`int`, half-open) into the
  extracted text, sorted, non-empty, non-overlapping. `text` = the extracted text with each span
  replaced by `[REDACTED]`; the extracted text holds no `[REDACTED]` of its own; a span never
  overlaps a redaction marker or the `[FIRM]` placeholder.
- `sha256` = hex sha256 of the canonical JSON of `{"fields": <the record without "review">,
  "redactions": <review.redactions>}`.

### Cases file `cases-v1.jsonl`
One JSON object per line, ordered by `case_id` (`R01`, `R02`, … consecutive). Keys exactly:
`case_id`, `kind` (`"deficient"` / `"control"`), `device_group` (`"infusion_pump"` / `"other"`)
and `device_type` (one of `DEVICE_TYPES`; `"infusion_pump"` exactly when the group is
`"infusion_pump"`) — labels, never in `agent_view` — , `source_item` (an `item_id` for `deficient`,
`null` for `control`; each item used by at most one case), `capa_file` (schema v1; `company`
one of `COMPANY_NAMES`, each used by at most one case; every `people` `title` one of
`JOB_TITLES`), `expected_gaps` (`deficient`: 1–6, `control`: none; each
`{code: a catalogue code, location, severity: "critical" / "major" / "minor", severity_override:
bool}`, severity per *Severity rubric*, each `(code, location)` pair once per case; in an
`"other"` case no code with `device_knowledge` → `bad_value`), `review` (`{decision: "clear", by: "PO", date, checks: <the three codes above>, sha256}`,
no `redactions`: a case file is rewritten, never redacted). `sha256` = hex sha256 of the
canonical JSON of `{"fields": <the record without "review">}`.
- **Location** (critique finding 8): the code's `scope`, optionally followed by `/` and one id
  that exists in that scope: for a section, the `id` of an entry of one of its content lists
  (containment actions, hypotheses, root and potential causes, action-plan actions, effectiveness
  checks) or, for `implementation`, an `action_id` of its actions; for `file`, an event `id` or
  a section key. Examples: `action_plan/A2`, `investigation/RC1`, `file/QE-0003`, `containment`.
  A location that does not resolve → `bad_value`. The next spec's scorer matches by code and
  location.
- **Controlled lists** (critique pass 2, finding 6), fixed in `evals/review_dataset.py` and
  approved with this spec: `COMPANY_NAMES` = these 30, each followed by ` (fictitious)`: Alder
  Medical, Aspen Instruments, Beech Labs, Birch Instruments, Cedar Labs, Cypress Devices,
  Dogwood Devices, Elm Surgical, Fir Diagnostics, Ginkgo Health Systems, Hazel Medical, Ironwood
  Instruments, Juniper Labs, Kauri Devices, Larch Surgical, Laurel Surgical, Maple Diagnostics,
  Myrtle Medical, Oak Instruments, Poplar Labs, Quince Devices, Rowan Surgical, Spruce
  Diagnostics, Tamarack Medical, Teak Instruments, Umber Labs, Vine Devices, Willow Surgical, Yew
  Diagnostics, Zelkova Medical. `JOB_TITLES`: Quality assurance manager, Head of quality,
  Process engineer, Quality engineer, Design engineer, Manufacturing engineer, Test engineer,
  Software engineer, Service engineer, Supplier quality engineer, Complaint handling specialist,
  Regulatory affairs specialist, Production supervisor, Clinical specialist, Microbiologist.
  `DEVICE_TYPES`: `infusion_pump`, `implant`, `x_ray`, `endoscope`, `dialysis`,
  `in_vitro_diagnostic`, `surgical_instrument`, `patient_monitor`, `respiratory`, `other`.
  `product` stays free text: it is covered by the case screening (B3 scan and Codex flags, the
  PO's decision at B4; no brand), not by a list.
- **No firm trace (DATA-6):** no string value anywhere in `capa_file`, compared after
  `str.casefold()`, contains any `firm_name` or `firm_aliases` entry of **any** letter of the
  list, any slug, any `cms`, `[firm]`, `fda.gov` or `marcs-cms`.

## Change
1. **`capa/capa_file.py` (new).** `SCHEMA_VERSION = "1"`; `class CapaFileError(ValueError)` with
   `.code`; `parse_capa_file(obj: object) -> CapaFile` implementing *CAPA file schema*. Codes:
   `bad_shape` (not a dict / list where one is required, a missing or extra key, a wrong type),
   `bad_value` (a fixed value, pattern, range, empty text, too-long text, a date that is not a
   real date, a list over 50 or under its minimum), `duplicate_id`, `unknown_person`, `too_large`
   (canonical JSON over 60,000 characters). A value of the wrong JSON type (a `bool` where an `int`
   is required, a number where a text, date or id is required, `null` where none is allowed) is
   `bad_shape`; a value of the right type that breaks a rule is `bad_value`. Each refusal names
   one code; when several rules fail, any one of their codes may be raised. `CapaFile` is frozen, has `capa_id: str`, `risk_class: RiskClass`, and
   `json() -> dict`, which returns a new deep copy equal to the parsed object (changing it never
   changes the `CapaFile`). `canonical_json(obj: object) -> str` as defined above.
2. **`capa/review_gaps.py` (new) and `capa/review_gaps_v1.toml`** (copied byte for byte from
   `specs/review-agent-dataset/review_gaps_v1.toml`). `GAP_CATALOGUE_VERSION = "1"`,
   `GAP_CATALOGUE_PATH`, `SEVERITIES = ("critical", "major", "minor")`, `GAP_SCOPES` (the six
   section keys and `"file"`), `class GapCatalogueError(ValueError)` with `.code`, frozen
   `GapType(code, scope, sop, default_severity, critical_if_high, device_knowledge, title)`, frozen `GapCatalogue(version, sha256,
   gaps: Mapping[str, GapType])` (read-only mapping, in file order), and
   `load_gap_catalogue(path: Path = GAP_CATALOGUE_PATH) -> GapCatalogue`, refusing (`bad_catalogue`)
   a file that is not UTF-8 TOML, a wrong or missing version, a missing or extra key (top level:
   exactly `version` and `gap`; per gap: exactly the seven keys), a value of the wrong type (`critical_if_high` and
   `device_knowledge` `bool`, every other value a string), a title holding the word `ISO` (any case) or `13485` (titles paraphrase
   the SOP; critique pass 2, finding 7), a bad code pattern, a duplicate code, an unknown scope or severity, an empty title or a title on more than one line, a `sop` not
   matching `[0-9]+(\.[0-9]+)*`, or no gap at all. `GapCatalogue.sha256` = the hex sha256 of the
   file's bytes. (Clause existence in the SOP is checked by a key test, not by the loader.)
3. **`evals/review_dataset.py` (new).** `DATASET_VERSION = "1"`; `DEFAULT_ITEMS_PATH` and
   `DEFAULT_CASES_PATH` = `evals/review/items-v1.jsonl` / `cases-v1.jsonl`; `REVIEW_CHECKS`,
   `REDACTION_CODES`, `REDACTED = "[REDACTED]"`, `COMPANY_NAMES`, `JOB_TITLES`, `DEVICE_TYPES`
   (*Cases file* → *Controlled lists*; a value outside them, a company used twice, or a
   `device_type` that does not match its group → `bad_value`); `class ReviewDatasetError(ValueError)` with
   `.code`; frozen `ReviewedItem` (one attribute per key of the items file, `review` a read-only
   mapping) and `ReviewCase` (`case_id`, `kind`, `source_item`, `capa_file: CapaFile`,
   `device_group`, `device_type`, `expected_gaps: tuple[ExpectedGap, ...]` with frozen `ExpectedGap(code,
   location, severity, severity_override)`, `review`).
   - `load_items(path: Path = DEFAULT_ITEMS_PATH, letter_list: LetterList | None = None) ->
     tuple[ReviewedItem, ...]` (`None` = the versioned letter list) implementing *Items file*;
     every rule there, plus: no `firm_name` / alias of **any** letter of the list, compared after
     `casefold()`, in `text` (critique finding 3).
   - `load_cases(items: Sequence[ReviewedItem], path: Path = DEFAULT_CASES_PATH, letter_list:
     LetterList | None = None, catalogue: GapCatalogue | None = None) -> tuple[ReviewCase, ...]`
     implementing *Cases file*.
   - `verify_items(items, snapshot: SnapshotImport) -> None`: every item's `snapshot_id` equals
     `snapshot.snapshot_id`; its letter (by `source_url == URL_PREFIX + slug`) and item (by
     `position`) exist; `extraction_version`, `number`, `references`, `issue_date`,
     `issuing_office`, `content_current_as_of` and `redaction_markers` equal the extraction; the
     extracted text with the recorded redactions applied equals `text`.
   - `agent_view(case: ReviewCase) -> str` = `canonical_json(case.capa_file.json())`: the only
     thing the next spec may give the agent from a case.
   - Error codes: `bad_shape`, `bad_value`, `bad_sequence` (ids not consecutive / order),
     `bad_review` (missing or wrong decision, role, checks, a `redactions` key on a case),
     `review_mismatch` (sha256), `bad_redaction`, `unknown_letter`, `unknown_item`,
     `duplicate_source`, `firm_trace`, `unknown_gap`, `bad_capa_file`, `snapshot_mismatch`.
     Each error names one code; when several rules fail, any one of their codes may be raised.
     Except for `capa_file`, `review` and the redactions (below), a wrong JSON type of a field or
     of a list entry, at any depth (a top-level field, an entry of `references` or
     `redaction_markers`, a gap of `expected_gaps` or one of its values), → `bad_shape`, as in
     step 1; anything wrong with
     `capa_file` (its type included) → `bad_capa_file`; anything wrong inside
     `review` (not a dict, a missing or extra key, its values) → `bad_review`, except a
     redaction (not a list, an entry whose keys are not exactly `code`, `start`, `end`, an unknown
     code, an offset that is not an `int` or is a `bool`, the order, overlap or count rules) →
     `bad_redaction`; a slug not on the list or a position not among its `kept_positions` →
     `unknown_letter`. Each record is checked in full before the file-level rules (ids
     consecutive, order strictly increasing by letter-list index then position for items,
     sources unique for cases, one `snapshot_id` for all items → `bad_value`).
   - File format (both files): UTF-8; each line is one JSON object followed by `"\n"`; no blank
     line; at least one line; anything else → `bad_shape`. `item_id` matches `W[0-9]{2}`,
     `case_id` `R[0-9]{2}`, `snapshot_id` `wl-[0-9]{8}t[0-9]{6}z` (else `bad_value`).
     `references` is a non-empty list of non-empty strings. The loader does not recompute
     `redaction_markers` from the text: `verify_items` compares them with the extraction.
   - `verify_items` also refuses (`bad_redaction`) an extracted text that already holds
     `[REDACTED]`, a span that ends past the extracted text, and a span that overlaps a redaction
     marker (the pattern of the extraction contract, step 9) or `[FIRM]`; every other difference is
     `snapshot_mismatch`.
   - CLI `python -m evals.review_dataset verify --snapshot <dir>`: loads catalogue, items and
     cases, imports the snapshot with `load_snapshot`, runs `verify_items`; prints
     `OK: <n> items, <m> cases (<k> control)` and exits 0, or prints `error: <code>` and exits 1.
4. Copy byte for byte `specs/review-agent-dataset/dataset/items-v1.jsonl` and `cases-v1.jsonl` to
   `evals/review/` and each key test to its target. The executor may add its own tests in
   `tests/product/test_review_dataset_more.py`, each with `@pytest.mark.req`.

## Critique dispositions
Pass 1 (2026-11-24, `logs/critique/sc-review-agent-dataset.md`):
1. *Schema promised as the export* — accepted: renamed the **review view**; the SOP §14.5
   export is a superset (*Decisions*).
2. *Composition not reproducible* — accepted: `device_group` in each case; the shipped key test
   asserts the exact counts (21 + 5, then 20 / 6; now 13 / 13 by the PO's decision of 2026-11-25); a drop at B1–B5 changes those numbers by an edit
   of this DRAFT before approval, recorded in the build record, never after.
3. *Raw text before review; B5 framing; names* — partly: the items check every listed firm name
   and alias, not only the letter's own; B1 and B5 (now merged into B3) frame text as data; B5 gets only the
   `agent_view` texts. Rejected: keeping Claude out of B1. Claude's pre-screen is the help the
   PO asked for in triage (same rule, `specs/2026-11-21-triage-agent.md`); DATA-4 governs
   versioned files and agent inputs, and the PO still reads every item in full.
4. *No (PO) check of the build; files missing* — accepted: criterion 10; the Level 2 and build
   files are listed in *Files to change* as Claude's.
5. *Severity authority and rubric unchecked* — accepted: `critical_if_high` in the catalogue,
   the loader recomputes the rubric, `severity_override` for the PO's exceptions; SOP §11 text
   separates the product (QAM) from the eval labels (PO).
6. *Catalogue coverage* — partly: added `TR-1` (§7.1.3), `CT-5` (§7.4.2), `IN-6` (§7.5.6);
   `IN-5` now includes the approval to continue (schema: `approved_by`); `AP-4` includes an
   unmitigated adverse effect; `IM-3` a failed V&V. Rejected for v1, with the reason in *Gap
   catalogue v1* → *Not in catalogue v1*: §7.8.4, §7.8.6, §7.9.2, §7.9.4–7.9.7.
7. *Overlapping codes* — accepted: *One defect, one code* rules.
8. *No location* — accepted: `location` per expected gap, checked to resolve; `(code,
   location)` unique.
9. *`AP-9` mixes two clauses* — accepted: `AP-9` (§7.6.2) and `AP-10` (§10.2).
10. *Criterion 8 and catalogue test too weak* — accepted: the catalogue key test pins the
    catalogue's sha256 (updated at B6, before approval); criterion 8 compares with literal
    digests in *Dataset v1 result*, written at B6 and approved with the spec.
11. *1–4 vs 1–6 gaps* — partly: not a contradiction, but unclear; B2 now says 1–4 seeded and
    B4 may add found gaps up to 6 in all, the loader's limit.

Pass 2 (2026-11-24, `logs/critique/sc-review-agent-dataset-p2.md`):
- A: findings 1 and 4–11 confirmed fixed. *A3 reopened* (Claude reads raw text before DATA-4) —
  accepted now: B1 is rewritten so the PO reviews first with a deterministic pre-screen, and
  Claude reads only cleared text; the 150-character exposure while drafting is recorded.
  Reversed by the PO on 2026-11-25 for B1: Claude reads and proposes, an independent Codex
  reading checks, the PO decides and clears (*Dataset v1 build* → B1).
  *A2 reopened* (five other-device types not checked) — accepted: `device_type`, and the shipped
  key test asserts 5 distinct types.
- B1 = A3 above. B2. *Slug in the items file* — rejected: `DOMAIN_MODEL.md` §7's documented
  exception (PO, 2026-11-24) versions each record's source URL and case number for
  traceability; the slug is that URL's last part and never reaches `agent_view`. The spec's
  sentence "no URL" was misleading and now names the exception. B3. *`GapType` lacks
  `critical_if_high`, "five keys"* — accepted, fixed. B4 = A2. B5. *Copies not checked byte for
  byte* — accepted: the shipped key test compares each copy with its source. B6. *Fictitious
  content not enforceable* — partly: `COMPANY_NAMES`, `JOB_TITLES` and `DEVICE_TYPES` are fixed
  lists checked by the loader; `product` stays free text under the PO's DATA-4 reading (superseded
  by method A: the DATA-8 case screening of B3–B4) (a list
  of generic products would not stop a brand typed into another field either); "never
  redacted" is already tested (`review` with `redactions` → `bad_review`). B7. *ISO text in
  catalogue titles* — accepted: the loader refuses `ISO` / `13485` in a title.

Pass 8 (2026-11-27, `logs/critique/sc-review-agent-dataset-p8.md`: the pass-7 fixes): finding 2
fixed; finding 1 partly fixed, the rejection (Codex not named in DATA-8) judged sound; DATA-8
equals item 2; tables agree with the cases file and hold no personal or flagged text; pinned
digest matches. One new finding, accepted: "30 flags" against a table of 41 rows; the record and
*Dataset v1 result* now say 30 distinct flags in 41 rows over the two readings.

Pass 7 (2026-11-27, `logs/critique/sc-review-agent-dataset-p7.md`: approval: requirement changes
1–3 applied to `DOMAIN_MODEL.md`, the build record against criterion 10). Statuses, counts, pinned
digests and personal data: no finding.
1. *DATA-8 under-specifies the method ("a model of another family", "fixed checks and a flagging
   reading")* — partly accepted: the row now names the loader's fixed checks, a deterministic
   scan of the text the agent reads and a flagging reading by the blind reader, and says "a
   family other than the agent's". Rejected: naming Codex in the requirement; the tool is a
   method choice of this spec (*Decisions*), which the row's *Covered by* points to, and a
   change of reader would otherwise change the requirement.
2. *The build record does not meet criterion 10 literally (no per-case view, flags grouped)* —
   accepted: B4 gains a per-case table (seeded gaps, B3 Codex result, the PO's decision, Codex-only
   gaps) and one row per screening flag of both readings; the R06 reread's 2 new flags are now
   located correctly (both H2 verification). The PO's per-seed judgement stays as recorded: every
   seeded gap was on the decision sheet and the PO accepted the sheet in one answer.

Pass 6 (2026-11-27, `logs/critique/sc-review-agent-dataset-p6.md`: the pass-5 fixes): pass-5
findings 2 and 5 confirmed fixed; 1, 3 and 4 partly.
1. *Case flags still called "DATA-4" in B3 and the build record* — accepted: renamed the case
   screening (DATA-8). Rejected in part: that `DOMAIN_MODEL.md` still reads DATA-4 only is not a
   defect; *Requirement changes* are applied with the spec at approval.
2. *The `product` disposition still cites the PO's DATA-4 reading* — accepted: marked as
   superseded by the DATA-8 case screening.
3. *The scan is not deterministic as written* — partly: it is one fixed throw-away script with a
   fixed allowlist, whose sha256 values are recorded in the build record with the flags, so the
   same files give the same hits. Rejected: writing its regexes, tokenisation and allowlist into
   the spec; the scan only proposes candidates for the PO, and what it misses is a stated known
   limitation (as for the B1 pre-screen).

Pass 5 (2026-11-27, `logs/critique/sc-review-agent-dataset-p5.md`: method A for the labels):
1. *A case's `clear` no longer fits DATA-4's human review* — accepted: DATA-4 covers the letter
   items; case screening is a DATA-8 rule (*Decisions* → Case screening; DATA-8 text), with each
   flag and decision in the build record (criterion 10); the two case-only key tests are marked
   DATA-8, not DATA-4.
2. *No identity rule for the B3 / B4 comparison* — accepted: a mechanical diff keyed by
   `(code, location)`, severity compared separately; the device-knowledge removal rule overrides
   adding a Codex-only gap in an other-device case.
3. *Stale wording for the PO's former full reading* — accepted: `product` is covered by the case
   screening; old B5 mentions in dispositions marked as merged into B3.
4. *Missed names or brands not stated or guarded* — accepted: a deterministic scan of every
   `agent_view` (the B1 pre-screen rule) joins Codex's flags; the limitation is stated.
5. *"Exactly what the agent receives" and "adding nothing" too strong* — accepted: B3's case
   content is the pinned SOP and `agent_view` only, and the agent spec keeps the same boundary;
   B4 shows the rendered case and the decision with its sources as two separate parts.

Pass 4 (2026-11-27, `logs/critique/sc-review-agent-dataset-p4.md`: B1 as run, SOP Annex A, the
annex key test):
1. *`TR-1` cites §7.1.3 but also covers the complaint record of §7.1.6* — accepted: `TR-1` is the
   unsigned or unjustified triage decision (§7.1.3); new `TR-2` (§7.1.6), 38 codes.
2. *`CT-5` needs both a missed deadline and no escalation* — accepted, option A (PO, 2026-11-27):
   one code for either breach of §7.4.2 (not completed or justified within 3 days, or overdue
   without same-day escalation and the HoQ's written decision); not split.
3. *The annex test leaves A.1–A.3 unprotected* — accepted: the key test pins their sha256; the
   spec no longer restates the rules (one copy, in the SOP).
4. *DATA-4 covers every versioned field, not only the text* — accepted: the PO reviews the
   metadata of the 21 records (slug under the documented exception, number, references, dates,
   issuing office, markers), recorded in the guide and the build record.

Pass 3 (2026-11-25, `logs/critique/sc-review-agent-dataset-p3.md`, the 13 / 13 split only):
1. *PR-1 is structural, CT-2 needs device knowledge* — accepted: flags swapped.
2. *Criterion 10 still said 5 other-device items* — accepted: 10, of at least 5 types.
3. *The loader test rejected only IN-2* — accepted: the key test now tries every
   device-knowledge code of the shipped catalogue on an other-device case, and the same code on
   a pump case.

## Amendments
1. **#1 (2026-11-27, first `/review` of `14ebd61`: process stop).** The reviewer's mutation that
   removes the `kind` check (`"deficient"` / `"control"`) passed every test: the key test
   `test_review_cases.py` had no case with an unknown `kind` or a `kind` of the wrong JSON
   type. Three rows are added to its `CASE_RULES`: `kind unknown` (a control-shaped record, no
   source and no gaps, with `kind = "bogus"` → `bad_value`), `kind a number` (`5` →
   `bad_shape`) and `kind a list` (`["deficient"]` → `bad_shape`), as *Change* step 3 already
   requires (wrong JSON type of a top-level field → `bad_shape`). No rule of the spec changes.
   The executor replaces its copy byte for byte. Checked on `14ebd61`: the two wrong-type rows
   fail (the code gives `bad_value` for `5` and raises `TypeError` for a list); with the
   mutation, all three fail; with a type check added before the value check, all 52 cases pass.
2. **#2 (2026-11-27, read-only Codex critique of amendment #1).** Three more rows in
   `CASE_RULES` of `test_review_cases.py`: `kind null`, `kind a bool` (`True`) and
   `kind an object` (`{}`), each → `bad_shape`, so that a type check accepting `None`, `bool`
   or a dict is caught. *Change* step 3 now states that anything wrong with `capa_file`, its
   type included, is `bad_capa_file`: the key test row `capa file not a dict` already required
   it, and the general rule (wrong type of a top-level field → `bad_shape`) contradicted it.
   No other rule changes. Checked on `14ebd61`: the five wrong-type `kind` rows fail, the two
   wrong-value rows pass. Critique findings: near-valid `kind` strings (rejected: the test
   already has two unknown strings), "amendment after a process stop" (rejected: `/review`
   defines the process stop for a spec defect and step 4 amends a wrong criterion), more
   top-level fields with the wrong-type defect (executor work, no spec change).
3. **#3 (2026-11-27, second `/review` of `4cb0e15`: process stop).** Five reviewer mutations
   passed every test, all at a limit the key tests checked only far from the edge: a redaction
   overlap of one character, a date without dashes, a file of exactly 60,001 characters, a data
   file without its final newline, and seven expected gaps (the old "more than six gaps" row
   failed on its locations, not on the count). Two passes of a read-only Codex critique named
   more limits checked on one side only. The limits below are now checked at their exact edges
   (for a maximum: the largest value accepted and the next refused; for a fixed digit count: one
   digit more and one fewer refused):
   - `test_capa_file_schema.py`: date without dashes; `test_size_limit_is_exact` (60,000
     characters load, 60,001 → `too_large`); `test_limits_accept_their_maximum` (a 4,000-character
     text, a 50-entry list, 50 people); `test_top_level_lists_at_fifty` (50 `events` and 50
     `extensions` load, 51 → `bad_value`); `test_id_patterns_at_their_edge` (`CAPA-9999`, `U99`,
     `QE-9999`, `C99`, `H99`, `RC99`, `PC99`, `A99`, `E99` load; one digit more → `bad_value`);
     `test_ids_one_digit_short_refused` (`CAPA-999`, `U9`, `QE-999`, and `C`, `H`, `RC`, `PC`,
     `A`, `E` without a digit → `bad_value`); `test_integer_ranges_at_their_edge` (triage and problem severity and
     occurrence 1 and 5 load, 0 and 6 refused; revision 1 and 99 load, 0 and 100 refused);
     `test_one_person_is_enough_and_none_is_refused`.
   - `test_review_gap_catalogue.py`: `test_catalogue_edges` (one gap is a valid catalogue;
     `PR-99` loads, `PR-100` refused).
   - `test_review_items.py`: overlap by one character; issue date without dashes; `references`
     empty → `bad_value`; `W100` and `W2` → `bad_value`; a file without its final newline → `bad_shape`;
     `test_adjacent_spans_and_a_span_to_the_end_are_valid` (a one-character span, touching spans,
     a span ending at the last character load and verify); a span ending one past the text →
     `bad_redaction` (was five past); `test_line_rules_at_their_edge` (one item is a valid
     file; `W99` passes the record check; a snapshot id with one time digit more or fewer, on every
     item → `bad_value`; `"\r\n"` line ends → `bad_shape`; U+2028 or U+2029 inside a text is not
     a line end).
   - `test_review_cases.py`: `SEVEN_GAPS` (seven pairs that all resolve), the `more than six
     gaps` row rewritten on them, `test_six_gaps_are_the_maximum`; a file without its final
     newline → `bad_shape`; `test_line_rules_at_their_edge` (one case is a valid file; `R99`
     passes the record check, `R100` and `R2` → `bad_value`; `"\r\n"` → `bad_shape`).
   No rule of the spec changes: *Change* step 3 already says each line is one JSON object
   followed by `"\n"`. The executor replaces its four copies byte for byte. Checked on `4cb0e15`
   in a temporary clone: every new test passes except the two `"\r\n"` checks (the reader splits
   with `splitlines()`, which accepts `"\r\n"` and splits at U+2028 and U+2029: executor work);
   with that reader fixed (split at `"\n"` only, refuse `"\r"`), all 265 tests of the six review
   test files pass, and 45 of 46 mutations fail a key test (the reviewer's five; adjacent spans
   refused; the item date pattern removed; the size, gap, text and list limits moved by one;
   the span end moved by one either way; every id pattern widened or narrowed by one digit;
   the gap code pattern both ways; each integer range moved by one; every id pattern accepting
   one digit fewer; the snapshot time digits both ways; `"\r"` accepted; `splitlines()` restored;
   a split at U+2029). The one survivor, the final-newline check removed, is equivalent
   on that fixed reader (the last line then fails to parse) and is caught on the executor's
   reader.
4. **#4 (2026-11-28, fourth `/review` of `762804b`: process stop).** Five reviewer mutations
   passed every test (marker order, the issue date and the extraction version in `verify_items`,
   an empty gap list, the type of `source_item`). A sweep then removed, one at a time, each of the
   315 guards of `capa/capa_file.py`, `capa/review_gaps.py` and `evals/review_dataset.py` (each
   condition of a refusal, each validation call, each `_location` result, each firm-trace
   needle): 85 passed every test. A differential probe (thousands of altered inputs, outcome with
   and without the mutation), and a check by hand where it could not reach, found 72 that change
   behaviour, 12 that do not (a check another one repeats, a case that cannot occur, the slug
   needle: every slug holds its case number, also a needle) and the CLI entry point (`__main__`,
   run by criterion 9). The 72 fall in seven groups: optional values that accept
   any non-null value (23), objects whose keys or type are not checked (13), a duplicate
   containment action id (1), a wrong JSON type that gives another code or a crash (20), value
   rules (11), `verify_items` fields (3), the firm name as a trace (1). New tests go at the end of
   each file and new rows into the catalogue test's `BAD` list (so `test_bad_catalogue_refused`
   runs more cases); no existing line changes:
   - `test_capa_file_schema.py`: `full_file()` (every optional value set, every list with at
     least one entry); `test_optional_values_accept_null_and_refuse_a_wrong_value` (each `?` value and each
     "null or {...}" object: null loads; per kind, a wrong non-null value gives its code: text
     `7` or `[]` → `bad_shape`, blank or 4,001 characters → `bad_value`; date `7` → `bad_shape`,
     not a real date or no dashes → `bad_value`; person `7` → `bad_shape`, unlisted →
     `unknown_person`; score `"3"` or `true` → `bad_shape`, `0` or `6` → `bad_value`; bool `"no"`
     or `0` → `bad_shape`; choice `7` → `bad_shape`, unknown → `bad_value`; object `7`, `[]` or
     `"x"` → `bad_shape`); `test_every_optional_value_is_in_the_table` (no other value accepts
     null); `test_every_object_has_exactly_its_keys` (every object of `full_file()`: an extra key,
     each key removed, and `7`, `"x"` or `[]` in its place → `bad_shape`);
     `test_every_list_is_checked_whole` (every list: the container not a list → `bad_shape`; 50
     valid entries with distinct ids load, 51 → `bad_value`; after a valid first entry, a second
     one of the wrong type, `null`, or an object with a key missing or extra → `bad_shape`);
     `test_revision_range_in_every_section` (1 and 99 load, 0 and 100 → `bad_value`, in all six
     sections); `test_every_list_refuses_an_entry_of_the_wrong_type`;
     `test_every_id_list_refuses_a_duplicate_id` (all eight id lists).
   - `test_review_items.py`: `TYPE_CASES` (slug, number, references, dates, issuing office, text
     and markers of the wrong JSON type → `bad_shape`; an empty reference, a blank issuing office,
     a current-as-of date that is not real or has no dashes, markers unsorted or repeated →
     `bad_value`; a reference or marker that is not a string, first or second → `bad_shape`);
     `test_review_record_types` (review not an object, its sha256 not a string, its date a number
     → `bad_review`); `REDACTION_TYPE_CASES` (redactions not a list or null, an entry not an
     object, an offset that is text, a bool or a float, a code that is a number, and the second
     span's end a bool or the second span a number → `bad_redaction`);
     `test_lines_hold_objects_and_end_with_a_newline` (a line that is a number, `null` or a
     string, a last line without its newline that ends in a space, and bytes that are not UTF-8 →
     `bad_shape`); `test_firm_name_refused_even_without_an_alias_in_it` (a letter whose firm name holds none of
     its aliases); `test_verify_items_compares_every_named_field` (issue date and extraction
     version differ → `snapshot_mismatch`); `test_verify_items_refuses_a_redaction_mark_in_the_extracted_text`
     (the only rule broken → `bad_redaction`); `test_cli_reports_an_error_code_and_exits_1` (the
     CLI's error path: one `error: <code>` line, exit 1; criterion 9 runs its OK path).
   - `test_review_cases.py`: `TYPE_RULES` (device group and type, source, the gap list, a gap and
     its code, location and severity of the wrong JSON type, for the first and the second gap →
     `bad_shape`; an unknown device type in the other group and an unknown severity with the
     override → `bad_value`); `test_review_record_types` (as for items, with the review date);
     `test_lines_hold_objects_and_end_with_a_newline` (as for items, with bytes not UTF-8);
     `test_location_in_a_section_without_ids` (shipped catalogue, `PR-1`: `problem_risk` loads,
     `problem_risk/X1`, `/RC1` and `/statement` → `bad_value`); `test_every_listed_name_and_slug_is_a_trace`
     (a letter whose slug and firm name hold none of its aliases).
   - `test_review_gap_catalogue.py`: `BAD` gains an empty gap list, a gap list that is a string or
     holds numbers, a numeric version, a title on two lines, and a title, code, scope or default
     severity that is not a string; `test_catalogue_not_utf8_refused`.
   Two rules are stated: *Change* step 2 names the title on more than one line among the refusals
   (*Gap catalogue v1* already says "one line"; the loader and the shipped-catalogue test already
   hold it: no behaviour changes). *Change* step 3 now fixes the code for a wrong JSON type below
   the top level of an item or a case: `bad_shape`, as step 1 does for the CAPA file, except inside
   `capa_file`, `review` and the redactions, which keep their codes. This is a deliberate precision
   the PO approves with this amendment: step 3 named only the top level, and the current code gives
   `bad_value` for a reference or a marker that is not a string.
   Critique (read-only Codex, `logs/critique/sc-review-agent-dataset-a4.md`): 11 findings, 10
   accepted (lists checked only at their first entry, at their container and at 50 entries;
   `revision` in one section only; the second gap and the second span; the review date of a case;
   bytes not UTF-8; one code instead of two for a list entry of the wrong type, hence the step 3
   sentence; a docstring; the wording on where tests were added), 1 rejected at first (the header
   line said "approved") and accepted in pass 2. Pass 2 (`…-a4-p2.md`): 8 of the 11 fixed; 7
   findings, all accepted (50 and 51 entries with distinct ids on every list, so the id rule no
   longer hides the limit; a second entry wrong in more ways; the step 3 sentence now names its
   exceptions first and is presented as a precision; the header line pending until approval; a key
   test for the CLI's error path; the sweep counts; "one entry"). The executor replaces its four copies byte for byte
   and fixes the code where a new test fails. Checked on `762804b` in a temporary clone: every new
   test passes except six rows of `TYPE_CASES` (a reference or a marker that is not a string gives
   `bad_value`, and `[{}]` or a mixed marker list crashes with `TypeError` in the sort: executor
   work); with each entry type-checked first (`bad_shape`), all 2,081 tests pass, and the same
   sweep, run on that fixed code (317 guards: the two type checks of the fix added), leaves
   12 of 317 mutations passing, the 12 that change nothing (none of the 72, and the CLI entry
   point is now caught).
5. **#5 (2026-11-28, fifth `/review` of `a9e2283`: process stop).** The reviewer found that
   `verify_items` does not use the marker pattern of the extraction contract (warning-letter spec,
   *Change* step 9), as *Change* step 3 requires: its copy needs one more `)` after `(b)(7)(C)`, so
   a span over `(b)(7)(C)` is accepted; it is case-sensitive, so `(B)(4)` and `(b)(7)(c)` are not
   protected; and it has no look-behind, so a span over the paragraph in "803.50(b)(4)", which is
   not a marker, is refused. (The shipped dataset holds only `(b)(4)` markers and no span over
   one: criterion 9 and the frozen files are not affected.) The key test checked one marker,
   `(b)(6)`, with a span inside it, and `[FIRM]` with a span over all of it; four reviewer
   mutations that move an overlap edge by one character (start or end of a marker or of `[FIRM]`)
   passed every test. The guard-removal sweep of amendment #4 could not see this: each guard was
   present and tested, but on one side or one value only. Three sweeps then ran on the three code
   files: operators (every comparison flipped, every integer moved by one, `and`/`or`, `any`/`all`,
   `not` dropped, every error code swapped: 414 mutations); fields and patterns (every subscript
   key and attribute swapped with a neighbour of the same function, each key dropped from each
   literal set, and regex variants: a member of each character class dropped, each bound moved by
   one, each quantifier dropped or changed, each anchor, word boundary, look-behind or alternative
   removed: 864 mutations); and 41 by hand (a wrong field, only the first entry, a swapped code, an
   inversion, a pattern changed). They found, besides the marker and `[FIRM]` edges, these rules
   tested on one side or one value only:
   - an empty reference after a valid one is accepted if only the first is checked;
   - in `verify_items`, a letter whose URL ends with the slug but has another prefix, an item
     found by its number instead of its position, its number compared with the position, and an
     issuing office that differs only by a trailing space; and a loaded item whose number and
     position are swapped (in every test record they are equal);
   - in the schema, a value left out of any closed list (a valid file refused): no test loads
     every allowed value;
   - in the catalogue, a code without a number (`PR-`), a `sop` with a trailing dot, a `sop` level
     of two digits refused, and "iso" inside another word refused as the word ISO;
   - in the marker pattern, each part of the look-behind (after a digit, a letter of either case,
     or `)`, `(b)(4)` is not a marker).
   New tests go at the end of each file and new rows into the catalogue test's `BAD` list; no
   existing line changes (`test_review_cases.py` does not change):
   - `test_review_items.py`: `test_a_span_overlapping_a_marker_or_the_placeholder_by_one_character_is_refused`
     (for `(b)(4)`, `(b)(6)`, `(b)(7)(C)`, `(B)(4)`, `(b)(7)(c)` and `[FIRM]`: a span over all of
     it, over its first character only, over its last character only, and inside it →
     `bad_redaction`; a span that ends where it starts or starts where it ends verifies);
     `test_a_marker_after_a_digit_letter_or_bracket_is_not_a_marker` (`(b)(4)` after
     "21 CFR 803.50", `A`, `a` or `(a)`: a span over it verifies);
     `test_every_reference_must_be_non_empty` (`["21 CFR 820.100(a)(4)", ""]` → `bad_value`);
     `test_verify_items_finds_the_letter_by_url_and_the_item_by_position` (a letter URL with
     another prefix, an item at another position with the same number, an issuing office with a
     trailing space → `snapshot_mismatch`);
     `test_a_loaded_item_keeps_every_field_when_number_and_position_differ` (W03 with number 2 at
     position 3: every field kept as written, its review included; it verifies against a snapshot item with number 2
     and gives `snapshot_mismatch` against one with number 3).
   - `test_capa_file_schema.py`: `test_every_value_of_a_closed_list_loads` (each value of each of
     the 15 closed lists of *CAPA file schema* loads and is kept).
   - `test_review_gap_catalogue.py`: `BAD` gains a `sop` with a trailing dot, with an empty level
     (`7..3`) and starting with a dot, and a code without a number;
     `test_catalogue_accepts_long_clause_levels_and_iso_inside_a_word` (`sop = "7.10.12"`, and the
     titles "Proviso not checked" and "Isolation not checked", load).
   No rule of the spec changes: *Change* step 3 already names the contract's pattern, non-empty
   references, the letter by `source_url == URL_PREFIX + slug` and the item by `position`; step 1
   and *CAPA file schema* already list the closed values; step 2 already fixes the code and `sop`
   patterns and refuses only the word `ISO`. The executor replaces its three copies byte for byte
   and fixes the code where a new test fails. Checked on `a9e2283` in a temporary clone: every new
   test passes except seven cases of the marker pattern (the spans over `(b)(7)(C)`, `(B)(4)` and
   `(b)(7)(c)`, and the four look-behind cases: executor work); with a reference fix (the
   contract's pattern in `verify_items`; not part of the amendment), all 2,116 tests pass, and of
   the 1,319 mutations 15 still pass, none of them a gap: 9 change no behaviour (the default
   minimum of `_list`; the `TypeError` branch of the size check, which no parsed value reaches;
   the empty-result check of `_read_jsonl`; the start of the span order moved to -2 or 0, below
   the offsets already refused; `not all(parts)` in `_location`; the review date's type check,
   which `_date` repeats; the slug needle, which DATA-6 does not ask of items and the case number
   covers in cases; an upper-case review sha256, which breaks two rules and may give either
   code); 5 are the CLI's OK path (exit 0 and the control count), run by criterion 9; and 1 is
   the CLI's code for an error that carries none, which no rule fixes.
   Critique (read-only Codex, `logs/critique/sc-review-agent-dataset-a5.md`): 1 finding, accepted
   (the loaded-item test also compares the item's `review`); everything else confirmed (the new
   tests isolate their rule, the closed lists match the schema, the 15 survivors are judged
   right, the counts and the three sha256 values match, the diffs are additions only, no rule
   changes).
6. **#6 (2026-11-28, sixth `/review` of `b7c2945`: process stop).** Two reviewer mutations of
   `verify_items` passed every test: the references compared regardless of order, and only the
   first reference compared. Every test item had one reference, so a rule on a whole list was
   tested with one entry; none of the sweeps of amendment #5 changed how a whole list is compared.
   A sweep then wrapped each side of every `==` / `!=` of the three code files so that a list or
   tuple is compared on its first entry only, or regardless of order (110 mutations, on
   `b7c2945`): it found three rules on a list tested with one entry (the references and the
   redaction markers in `verify_items`, and the item ids in file order); its other survivors
   compare single values or sets, where both changes leave the result as it is. The critique then
   noted that a test with two entries still lets through code that checks only the first two.
   The rule adopted: every rule on a list is tested with at least three entries and a change to
   the last one. Its target is code that checks or compares only the first entry or the first two
   (the slips the sweeps model); code cut at the length of the test's own list is caught by no
   list of fixed length, so a longer list is not required. New tests go at the end of four key
   tests; no existing line changes:
   - `test_review_items.py`: `test_verify_items_compares_whole_lists_in_order` (an item with
     three references and one with three markers verify against the same lists; the last two
     swapped, or the last one different → `snapshot_mismatch`); `test_item_ids_are_checked_to_the_last`
     (`W01`, `W02`, `W04` and `W01`, `W03`, `W02` → `bad_sequence`); `test_review_checks_in_order_to_the_last`
     (the first two checks right and only the third wrong: repeated, or the first one again →
     `bad_review`); `test_every_reference_and_marker_is_checked_to_the_last` (two valid entries,
     then an empty reference or a marker that is not allowed → `bad_value`);
     `test_a_third_span_out_of_order_is_refused` (two valid spans and a third that starts inside
     the second → `bad_redaction`; the text keeps its two redaction marks and the review seals the
     three spans, so code that skipped the third span would fail on the review sha256, another
     code; the same three spans in order load); `test_verify_items_checks_the_third_span_placeholder_and_marker`
     (a text with three `[FIRM]` placeholders and three markers, two valid spans, then a third over
     the third placeholder, over the third marker or past the end → `bad_redaction`; a valid third
     span verifies); `test_the_type_of_the_third_reference_and_marker_is_checked` (a third
     reference or marker that is a number → `bad_shape`); `test_the_third_letter_item_and_alias_are_checked`
     (a letter listed third, with three items, the third one kept, and three aliases: its item
     loads and verifies against a snapshot that holds it as the third letter; its third alias in a
     text → `firm_trace`).
   - `test_capa_file_schema.py`: `test_every_list_checks_its_last_entry` (every list of the file:
     three valid entries load; a blank value in the third → `bad_value`);
     `test_every_id_list_refuses_a_third_id_repeating_the_first` (every id list: ids 1, 2, 1 →
     `duplicate_id`).
   - `test_review_cases.py`: `test_the_last_gap_and_the_last_person_are_checked` (a third gap with
     an unknown code → `unknown_gap`; a third person with a listed job title loads, with an
     unlisted one → `bad_value`); `test_a_trace_in_the_third_entry_of_a_list_is_refused` (a firm
     trace in the third entry of a text list or of a list of objects → `firm_trace`);
     `test_a_location_may_name_the_third_entry_of_every_id_list` (the events and every id list of
     the sections, potential causes included: with three entries, a gap located at the third one
     loads with the shipped catalogue, at a fourth → `bad_value`); `test_a_third_gap_repeating_the_first_is_refused`
     (R01's two gaps and the first one again, with the rubric severity or an override →
     `bad_value`). The case ids, sources and companies already have tests that change the third
     case (`test_one_case_per_item_and_consecutive_ids`, `test_controlled_lists`).
   - `test_review_gap_catalogue.py`: `test_a_third_gap_is_checked` (a third valid gap loads in
     order; the third wrong only in its last field, the title (an ISO title or a blank one), or
     repeating the first gap's code → `bad_catalogue`); `test_a_top_level_key_after_the_gaps_is_refused`
     (a catalogue with an inline `gap = [...]` array loads; a key after it → `bad_catalogue`).
   No product rule of the spec changes (the amendment adds a rule on how tests are written, not on
   what the code does): *Change* step 3 already says that `references` and `redaction_markers`
   equal the extraction, that the ids are consecutive, that the checks are the fixed list in order
   and that spans are ordered; step 1, *CAPA file schema* and *Gap catalogue v1* already validate
   every entry of every list, every gap of the catalogue and its keys, and already make ids, gap
   pairs and catalogue codes unique.
   Checked on `b7c2945` in temporary clones (scripts and results in `logs/critique/a6-p2/sweeps/`
   and `logs/critique/a6-p3/`): the new tests pass on the current code (707 tests in the six
   review-dataset test files, 2,169 in `tests/`; the executor only replaces its four copies byte
   for byte, and the code needs no change). With them the whole-list sweep catches the three list
   rules and the two reviewer mutations. A prefix sweep then cut each collection the three code
   files walk to its first two entries (113 mutations, `sweep_prefix.py`): 40 survived the pass-2
   tests and 28 survive the pass-3 tests, every one a set, a string, a fixed pair, a length
   already bounded by an earlier check, the CLI's output line, or an iterator that this sweep
   cannot cut; a variant that also cuts iterators (`sweep_prefix_iter.py`) leaves 17, all of the
   kinds before iterators. Thirty-one targeted mutations (`check_mutations.py`), each checking
   only the first two entries of a list or letting a third entry repeat the first, each fail the
   new test that names their rule; the nine of the pass-2 draft are among them (references,
   markers, item ids, checks, span order, list texts, containment actions, gaps, job titles).
   Critique (read-only Codex, `logs/critique/sc-review-agent-dataset-a6.md`): the tests and counts
   confirmed; findings accepted: two entries are not enough (three, the last changed, adopted
   for references, markers, item ids, review checks, spans, every list of the schema, gaps and
   people); "the other comparisons" reworded to the sweep's survivors; finding rejected: a fourth
   record to catch code that compares only the first three ids (with three entries and the last
   changed, code that checks only the first entry or the first two is caught; a longer list would
   only move the same edge), and new
   case-id tests (an existing test already changes the last case id).
   Critique pass 2 (read-only Codex, `logs/critique/sc-review-agent-dataset-a6-p2.md`): the three
   sha256 values, the test names and the additions-only diffs confirmed; findings accepted: the
   checks test changes only the third check; the third-span test isolated from the count rule; a
   third reference and marker validated (value and type); a third id repeating the first in every
   id list; a third gap repeating the first; a location naming the third entry of every id list;
   a third catalogue gap (valid, wrong in its last field, repeating a code); "no product-rule
   changes"; the evidence for the sweeps archived. The prefix sweep then added the third span,
   placeholder and marker in `verify_items`, the third letter of the letter list and of the
   snapshot, the third item of a letter, a firm's third alias, a trace in the third entry of a
   list and a top-level catalogue key after the gaps. Finding rejected again, with the target now
   stated in the rule: a fourth record to catch code that checks the first three ids. Finding on
   the schema test's comment (it named too few kinds of value) fixed in the comment.
   Critique pass 3 (read-only Codex, `logs/critique/sc-review-agent-dataset-a6-p3.md`; scope set by
   the PO: a finding of a new kind would go to the open-work list): every pass-2 finding fixed, each new
   test fails for the reason it names, the counts, the four sha256 values and the additions-only
   diffs confirmed, no list rule left untested at its third entry, no finding of a new kind;
   finding accepted: the pass-1 disposition said "any leading part is caught", reworded to the
   first entry or the first two.
7. **#7 (2026-11-29, pre-review sweep of `a4349af`: gaps before `/review`).** The pre-review
   sweep (*Spec loop* step 2; record `logs/critique/review-agent-dataset/pre-review-a4349af.md`)
   ran every kind of *Test strength* → *Mutation sweep* on the three code files at the branch
   HEAD with the whole suite: 7,074 mutations, 251 survivors. 29 of them, in 17 rules, are gaps
   only key tests can catch; each rule was tested on one side or with one value only:
   - a fixed value refused only when the wrong value sorts after it, or only before it:
     `schema_version`, the catalogue `version` and the items' `extraction_version` below `"1"`;
     a review `decision` that sorts before `"clear"` and a review `by` that sorts after `"PO"`;
     case ids below their sequence (`R00` first, or the last id repeating the one before);
   - in `verify_items`, `snapshot_id`, `extraction_version`, `number`, `issue_date`,
     `issuing_office`, `content_current_as_of` and the redacted text, each different on one side
     only (every test's snapshot value sorted after the item's); and the letter, which code that
     takes the first letter whose URL sorts at or after the item's finds as well, since no test
     lists the item's letter after another one;
   - a gap location in a scope that sorts after the gap's own scope, or naming an id that sorts
     before an existing one; and two gaps with different codes at the same location (a valid case
     refused by code that compares only the location);
   - a redaction entry with a key missing or renamed (a `KeyError` instead of `bad_redaction` in
     code that only refuses extra keys), a span whose end is before its start (only an end equal
     to the start was tested), and more `[REDACTED]` marks in the text than spans;
   - an item id or a case id in lower case (`bad_sequence` instead of `bad_value` from code that
     ignores case: *Change* step 3, "each record is checked in full before the file-level
     rules"); a snapshot id with seven or nine date digits, or in upper case; a catalogue code
     with one letter or three; and every id of the CAPA file in lower case.
   New tests go at the end of four key tests and new rows at the end of the catalogue test's
   `BAD` list; no existing line changes (`test_review_shipped_dataset.py` does not change):
   - `test_review_items.py`: `test_a_fixed_value_is_refused_on_either_side`
     (`extraction_version` `"0"` → `bad_value`; `decision` `"approved"` and `by` `"QA"` →
     `bad_review`); `test_redaction_rules_on_the_other_side` (a span without `end`, with `end`
     renamed `stop`, with its end one before its start, and a text with one `[REDACTED]` more
     than its spans → `bad_redaction`); `test_an_item_id_in_lower_case_is_a_bad_value` (`w01` →
     `bad_value`); `test_snapshot_id_date_digits_and_case_are_checked` (seven or nine date
     digits, or the valid id in upper case, on every item → `bad_value`);
     `test_verify_items_refuses_a_mismatch_on_the_other_side` (each of the seven values in the
     snapshot sorting before the item's: an earlier snapshot id, issue date or current-as-of date,
     extraction version `"0"`, an office that is a prefix of the item's, a lower number, a text
     with one letter in upper case → `snapshot_mismatch`);
     `test_verify_items_finds_the_letter_wherever_it_is_listed` (the snapshot lists the two
     letters in reverse order: the items verify).
   - `test_capa_file_schema.py`: `test_a_schema_version_below_one_is_refused` (`"0"` →
     `bad_value`); `test_ids_in_lower_case_are_refused` (for each of the nine id patterns, its
     largest id in lower case, e.g. `capa-9999`, `u99`, `pc99` → `bad_value`).
   - `test_review_gap_catalogue.py`: `BAD` gains `version = "0"`, a code with one letter
     (`P-1`) and a code with three (`PRR-1`).
   - `test_review_cases.py`: `test_a_case_id_in_lower_case_is_a_bad_value` (`r01` → `bad_value`);
     `test_case_ids_below_the_sequence_are_refused` (`R00`, `R01`, `R02` and `R01`, `R02`, `R02`
     → `bad_sequence`); `test_a_location_in_a_later_scope_or_at_a_lower_id_is_refused` (an
     investigation gap at `problem_risk`, at `problem_risk/RC1` and at `investigation/RC0`, an
     action-plan gap at `action_plan/A0`, a file gap at `file/QE-0006` → `bad_value`);
     `test_gaps_with_different_codes_may_share_a_location` (three investigation codes of the
     shipped catalogue at `investigation/RC1`: the case loads with all three).
   No rule of the spec changes: *CAPA file schema*, *Gap catalogue v1* and *Change* steps 1–3
   already fix each value, pattern and comparison; the uniqueness rule is on the pair (code,
   location); and *Change* step 3 already checks each record in full before the file-level
   rules. That last sentence is the one choice in this amendment: an older line of
   `test_one_case_per_item_and_consecutive_ids` accepts either `bad_value` or `bad_sequence` for
   `R1`, under "when several rules fail, any one of their codes may be raised"; the new
   lower-case tests ask for `bad_value` only, because the record rule runs first. The older line
   does not change.
   Checked on `a4349af` in a temporary clone (`logs/critique/a7/`): the new tests pass on the
   current code (741 tests in the six review-dataset test files, 2,203 in `tests/`; the executor only replaces its four copies byte for byte, and the
   code needs no change). Each of the 29 gap mutations makes a new test fail, the one that names
   its rule (`gap-mutations-failing-tests.json`). The survivors-only rerun of the 251 survivors
   with the whole suite (the amendment only adds tests, *Test strength* → *Survivors-only
   reruns*; `sweep-a4349af-a7-confirm.json`, 2,203 tests per run): 33 caught, every gap mutation
   of the record (the 29 open ones and the 4 that amendment #6 closed); 218 survive, each with
   its verdict in the record unchanged (200 equivalent, 12 covered by criterion 9, 6
   unspecified), so no gap is left. The transition rule of *Test strength* applies: these 218
   stay in the pre-review record, with no ledger rows.
   Critique (read-only Codex, `logs/critique/sc-review-agent-dataset-a7.md`): every new test closes
   its gap for the reason it names, no gap of the record left open and no other rule found
   tested on one side only, the record's verdicts, the counts, the four sha256 values, the
   additions-only diffs and "no rule of the spec changes" confirmed; the lower-case tests'
   `bad_value` follows the record-first rule. One finding, no change: the draft patch is
   evidence with the draft's own paths, not a patch to apply (the commit copies the files).

## Agent card
none (the review agent is the next spec).

## Key tests
5 files (the five rule groups of this spec: schema, catalogue, items, cases, shipped files).
Digests as drafted; they change if the critique changes a file.
*Check (2026-11-25, after critique pass 3):* a throw-away reference implementation of *Change*
(scratchpad clone, never committed) passes all five files: 192 cases, the fifth on a synthetic
stand-in dataset (21 placeholder items, 26 cases, never committed). 36 mutations of that
implementation were each caught (for `/review`): firm-trace refusal removed; `fda.gov` /
`marcs-cms` / slug / case number dropped from the needles; case sha256 check removed; item sha256
without the redactions; item firm-name check case-sensitive; item check on the own letter only;
span-overlap check removed; review checks compared as a set; control with a source accepted;
duplicate source accepted; `agent_view` adding the case id; `[REDACTED]` count check removed;
person check removed; `bool` accepted as `int`; size limit removed; list maximum removed;
`json()` returning a shared object; duplicate gap code in the catalogue accepted; equal item
order keys accepted; rubric check removed; override that equals the rubric accepted; rubric
without `critical_if_high`; location check removed; section id not resolved; file location not
resolved; duplicate `(code, location)` with another severity accepted; `device_group` unchecked;
ISO allowed in a catalogue title; company only suffix-checked; job titles unchecked; device type
not matched to its group; a company used twice; device-knowledge code accepted in an other-device
case; `device_knowledge` type unchecked; only `IN-2` refused on other devices.
On BASE every file fails at import.
*Check (2026-11-27, after the SOP Annex A change and critique pass 4):* the same reference
implementation, with the new SOP, catalogue (38 codes) and catalogue test, passes all five files
(194 cases). Nine changes to a copy of the annex were each caught by the annex tests: a default
severity changed, a "critical on high risk" flag flipped, one character of a description, a row
removed, a row added, two rows swapped, the annex heading renamed, an A.3 rule changed, the A.2
rule changed.

| File | Target in tests/ | Rule it guards (req. IDs) | Criterion # | sha256 |
|------|------------------|---------------------------|-------------|--------|
| `test_capa_file_schema.py` | `tests/product/test_capa_file_schema.py` | schema v1 accepts SOP-deficient structure, refuses malformed structure; `json()` round trip and isolation (DATA-8) | 2 | `1cb28cf5222a3fb30a5bc572b211f3264b8d659462c76b30c00db62e42241c1e` |
| `test_review_gap_catalogue.py` | `tests/product/test_review_gap_catalogue.py` | the shipped catalogue loads, its sha256 is the approved one; every `sop` clause exists in the SOP; SOP Annex A's table equals the catalogue (same codes in order; per code clause, default severity, critical on high risk, description) and its A.1–A.3 text is the approved one (sha256); bad catalogues refused (DATA-8) | 7 | `c95a2ca14ec62cf2611d3461029dedd3f7fbab3b0bd0dfb05d1a33a8f94bb13b` |
| `test_review_items.py` | `tests/product/test_review_items.py` | DATA-4 review record and redactions; no firm name; `verify_items` (DATA-4, DATA-6, DATA-7) | 3, 9 | `895d555df8c8629bb87841ff073d340472c38cf85d088aac49c4dd7bdd01f2e7` |
| `test_review_cases.py` | `tests/product/test_review_cases.py` | case rules, firm traces, gap codes, `agent_view` (DATA-6, DATA-8) | 4, 5 | `ded96a7e1b1cf708c0fbb612308313404b5bd4968166fbb752ee86dbd851e7b9` |
| `test_review_shipped_dataset.py` | `tests/product/test_review_shipped_dataset.py` | the shipped items and cases load; exactly 21 deficient + 5 control, 13 `infusion_pump` (2 control) + 13 `other` (3 control), at least 5 device types among the other cases, no device-knowledge code in them; the copies in `evals/review/` and `capa/` equal their sources in `specs/review-agent-dataset/` byte for byte; every case's source unique; severities follow the rubric; nothing traceable to the firm in `agent_view` (DATA-4, DATA-6, DATA-8) | 6, 8 | `8ccb8a63d65cf1afa29a3dc7acb3c9f695a576aae94988bdbb463af9c81f0c56` |

## Files to read
- `DOMAIN_MODEL.md` §2, §7, §10.6; `sop/SOP-CAPA-001.md` §5.5, §7.3–7.9, §9–§11, Annex A.
- `specs/2026-11-24-warning-letters-download.md` (*Extraction contract*, *Out of scope*).
- `capa/warning_letters.py`, `capa/model.py`, `evals/triage_dataset.py` (the pattern to follow).

## Files to change
- `capa/capa_file.py`, `capa/review_gaps.py`, `capa/review_gaps_v1.toml` (new)
- `evals/review_dataset.py`, `evals/review/items-v1.jsonl`, `evals/review/cases-v1.jsonl` (new)
- `tests/product/test_capa_file_schema.py`, `tests/product/test_review_gap_catalogue.py`,
  `tests/product/test_review_items.py`, `tests/product/test_review_cases.py`,
  `tests/product/test_review_shipped_dataset.py` (key-test copies),
  `tests/product/test_review_dataset_more.py` (optional, executor's own)

Not the executor's (critique finding 4): Claude commits on `main`, with the spec at approval,
the Level 2 changes of *Requirement changes* (`DOMAIN_MODEL.md`, `sop/SOP-CAPA-001.md` §11 and
Annex A) and the
build files `specs/review-agent-dataset/review-guide.md`,
`specs/review-agent-dataset/dataset/items-v1.jsonl`, `…/cases-v1.jsonl` and
`…/build/build-record.md`.

## Outside git
none (the snapshot under `data/warning_letters/` already exists and is not changed).

## Acceptance criteria
| # | Command | Expected result | Req. IDs | On BASE |
|---|---------|-----------------|----------|---------|
| 1 | `scripts/check --base $BASE` | `RESULT: PASS`, nothing new vs. BASE | harness | PASS |
| 2 | `.venv/bin/python -m pytest -q tests/product/test_capa_file_schema.py` | all pass | DATA-8 | FAIL |
| 3 | `.venv/bin/python -m pytest -q tests/product/test_review_items.py` | all pass | DATA-4, DATA-6, DATA-7 | FAIL |
| 4 | `.venv/bin/python -m pytest -q tests/product/test_review_cases.py` | all pass | DATA-6, DATA-8 | FAIL |
| 5 | `.venv/bin/python -m pytest -q tests/product/test_review_cases.py -k agent_view` | all pass, ≥ 1 selected | DATA-6, DATA-8 | FAIL |
| 6 | `.venv/bin/python -m pytest -q tests/product/test_review_shipped_dataset.py` | all pass | DATA-4, DATA-6, DATA-8 | FAIL |
| 7 | `.venv/bin/python -m pytest -q tests/product/test_review_gap_catalogue.py` | all pass | DATA-8 | FAIL |
| 8 | `shasum -a 256 evals/review/items-v1.jsonl evals/review/cases-v1.jsonl capa/review_gaps_v1.toml` | the digests in *Dataset v1 result* | DATA-4, DATA-8 | FAIL |
| 9 | (PO) In the main checkout (it has `data/`), at the branch HEAD: `.venv/bin/python -m evals.review_dataset verify --snapshot data/warning_letters/wl-20261124t182721z` (Claude runs it, read-only) | `OK: <n> items, <m> cases (5 control)` with the counts of *Dataset v1 result*, exit 0 | DATA-4, DATA-7 | n/a — needs the git-ignored snapshot |
| 10 | (PO) Read `specs/review-agent-dataset/dataset/build/build-record.md` at approval | for B1–B4, every decision with its reason: items cleared, redacted (count per code) or dropped; the 10 other-device items chosen and approved, of at least 5 device types; per case the seeded gaps and the PO's judgement of each, the gaps Codex found, each difference and the PO's decision, every screening flag (category, location, PO decision; never the flagged text); severity overrides; final counts equal to *Dataset v1 result*; no personal data or removed text in it | DATA-4, DATA-8 | n/a — PO check |

## Dataset v1 result
Frozen at B6, 2026-11-27 (details: build record, B1–B6).
- **Counts:** 21 items (all cleared; 13 with redactions, 106 spans); 26 cases: 21 deficient
  (11 pump, 10 other device), 5 controls (2 pump, 3 other device); other-device cases of 7
  device types. Expected gaps: 54 in the 21 deficient cases (31 codes; 8 critical, 46 major,
  0 minor; 0 severity overrides); controls: none. `verify` gives
  `OK: 21 items, 26 cases (5 control)`.
- **Dropped:** no item (B1), no case (B4).
- **Labels (method A):** B3 Codex blind reading found 50 gaps, 44 agreeing with the seeds by
  `(code, location)`, 0 severity differences; B4 the PO judged all 54 seeded gaps (all kept)
  and 13 differences: 0 labels changed, 2 files rewritten (R06, R08) and reread by Codex, 30
  distinct screening flags (41 rows over B3 and the R06 reread; all `clear`), 0 scan hits.
- **sha256** (the copies in `evals/review/` and `capa/` made in this spec's *Change* are byte
  for byte the same; acceptance criterion 8):
  - `items-v1.jsonl`: `bd40f57e28a7cdab9bc925fa2ccd68b36d673a647e9167410f01fb6d4460e326`
  - `cases-v1.jsonl`: `e58e8f02f997c27bb33f9c181cd09a18708ed8e6a7ab7408c422506603aa623c`
  - `review_gaps_v1.toml`: `3036da0c8ff3c9a77ecece60c77b18bbbdba03acac636f77e9cd4126989015d1`
  - `build/build-record.md`: `79de7aa89ee7b539660f593787d93fe238f42eb6af2e05a668f9867eedb0a6a9`

## PO acceptance
none (no user-visible change; the PO's review and judgement are part of the build, B1 and B4).

## Out of scope
- The review agent: prompt, output schema (`AuditReview`), allowed tools, scoring (recall of
  seeded gaps by code, false positives on controls, severity agreement), the "≥ 8/10" threshold
  (`DOMAIN_MODEL.md` §8) and the (EVAL) row. SOP §13.6 at the agent (letter-derived text framed
  as data) and DATA-6's agent-input rule beyond `agent_view` come with it. The agent receives the
  SOP with Annex A, pinned by sha256. A gap the agent reports that was not seeded is adjudicated
  with the PO: a real gap does not count against the agent, and the dataset is fixed in a new
  version, never silently.
- Per-section review cases (SOP §7.2.4); Form 483s; more letters.
- Persistence, export (SOP §14.5) and UI: they will produce schema v1 or raise its version.
- Any change to `capa/warning_letters.py`, the letter list, the snapshot, the state machine, the
  audit trail, the agent entry point or the triage dataset.
