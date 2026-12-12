# Triage agent v2 — every intake source, typed events, asymmetric eval

Date: 2026-12-05 · Status: DONE (merged 4e8392b fast-forward, 2026-12-07, after PO acceptance: 2 of 2 boxes pass)
Critique: round 1 done 2026-12-06 (Codex, `logs/critique/sc-triage-agent-v2.md`; verdicts
`logs/critique/sc-triage-agent-v2-verdicts.md`) — MANDATORY (agent prompt, eval set and scoring
change; key tests; High modules).

## Problem
The triage agent (v1, `specs/2026-11-21-triage-agent.md`) reads only one FDA MAUDE report mapped
to the house format, and its prompt says so. The product receives five sources (SOP §2.1,
`DOMAIN_MODEL.md` §2 `QualityEvent`), and an event typed by a person is stored as a five-field
details block (`capa/event_details.py`: source, received date, product, optional lot, free-text
description), not as a MAUDE report. So no event a person types can be triaged by the agent, and
complaints, NCRs and audit findings were never measured. Its v1 eval also failed its own
threshold (accepted as a demo deviation, amendment #2 of the v1 spec: T008 refused for an
occurrence miscount, T026 injection outcome); `evals/run_triage_eval.py` no longer starts since
the review and RCA agents joined `capa/agents.toml` (open-work list).

## Why now
- What this unblocks or solves now: spec 3b-2 (agents in the UI) needs a triage agent that
  accepts what a person types; the RCA and review agents were already evaluated on complaint,
  NCR, audit-finding and trend cases and only need input builders. It also closes three backlog
  items: the triage eval runner, the dataset v2 eval with its criterion fixed before the run,
  and the date-window count (T008).
- What happens if it is not done: the live agents of 3b-2 stop at triage for every typed event,
  so the project's "agents on new text" cannot be shown or piloted; the triage agent stays on an
  eval that failed its threshold.

## Decisions
PO, 2026-12-05, in chat:
- **PD1 — sources.** Triage v2 accepts `complaint`, `ncr`, `audit_finding` and `maude_report`.
  `trend_signal` is refused by the input builder: trend detection is post-MVP (SOP §12,
  `DOMAIN_MODEL.md` §10 PA-a). Only the agent's input refuses it: a trend signal is still
  triaged by a person, by hand (SOP §12.2).
- **PD2 — over-rating is tolerated, under-rating is not.** The agent proposes, the QAM decides
  and signs (SOP §7.1.3); a higher proposal costs review time but hides no risk. The eval gates
  on zero under-rating; over-rating is limited only so the proposal stays useful.
- **PD3 — events are typed in English.** The dataset and the prompt are English only. This is
  an assumption about use, not a rule the code checks: there is no language detection, and a
  proposal for an event typed in another language is not measured by this spec's eval.
- **PD4 — three backlog items are part of this spec:** the eval runner passes only the triage
  config; the pass criterion is fixed before any labelling or run; the code, not the model,
  decides which similar events fall in the 12-month window.
- **PD5 — severity by exposure (the PO's reading of SOP §6.1, "worst credible effect" of the
  event).** The agent proposes a *potential severity* (worst credible effect if the failure
  reached intended clinical use; where it was detected neither raises nor lowers it, as decided
  on 2026-11-24) and an *exposure*: `released` (the affected product left, or could have left,
  the company's control: complaints, MAUDE, field servicing), `contained` (the text shows all
  affected product held before release) or `unclear` (sampling, units not traced, extent
  unknown). The severity that counts for the risk class is the potential one for `released` and
  `unclear`; for `contained` it is 1 when the potential severity is 1–2 and 2 when it is 3–5. So
  a first contained finding is low risk (correction only by default), a repeated one rises with
  occurrence to medium (the QAM decides CAPA), and an unclear one is scored as released. The code
  refuses an answer whose counted severity does not follow this rule; the QAM sees both values.
  Consistent with the 2026-11-24 decision: detection still neither raises nor lowers the
  *potential* severity; what lowers the *counted* severity is that no product was exposed, not
  where the failure was found (a failure found servicing a device already in the field is
  `released`). The SOP §7.1.0 one-day triage deadline ("severity 4 or 5 is possible") reads the
  potential severity, so a contained but potentially serious finding keeps it.
  Not written into SOP-CAPA-001 now: the RCA and review prompts carry the SOP verbatim and their
  tests require it byte for byte, so an SOP edit would force new versions and eval reruns of both
  agents. Recorded here as the PO's reading, as the 2026-11-24 decision was; moving it into the
  SOP waits for the next RCA / review prompt version (open-work list item at loop close).
- **PD7 — audit findings on a direct process are at least medium (PO, 2026-12-05).** An
  `audit_finding` about a process with direct product impact (design, purchasing, production,
  release, complaint handling, reporting to authorities, CAPA) has at least risk class `medium`;
  the QAM then decides CAPA or correction (SOP §6.3). Other audit findings follow the SOP §6.2
  matrix. Basis: the MDSAP grading (GHTF/SG3/N19:2012) starts findings on ISO 13485 §6.4–8.5
  ("direct QMS impact") two grades above the others, without a patient in the event; "at least
  medium" is the project's simplification by analogy, not a value from a standard. The agent
  answers `direct_process` (true/false, false for every other source) and the code refuses a
  class below `medium` when it is true. Like PD5, written into SOP §6 in its own step before
  3b-2.
- **PD8 — repeated audit findings (PO, 2026-12-05), as in industry grading.** Occurrence as a
  12-month count fits complaints, NCRs and MAUDE reports, not audit findings, which industry
  grades with a yes/no *repeat* (the same requirement found deficient the same way in an earlier
  audit, however long ago; MDSAP / GHTF/SG3/N19:2012 raises the grade by one). The agent answers
  `repeat_finding` (true/false, false outside `audit_finding`), judged on every earlier audit
  finding in the history, with no 12-month limit for this answer; occurrence is still counted
  as for every event. A finding that is `direct_process` and `repeat_finding` must be proposed as
  `capa` or `duplicate`; the code refuses any other outcome. Written into SOP §6 with PD5 and PD7.
- **PD10 — contained serious events are at least medium (PO, 2026-12-06, amendment #1).** After
  the SOP §6.2 matrix, a `low` class becomes `medium` when `exposure` is `contained` and
  `potential_severity` is 4 or 5. Under PD5 such an event counts severity 2, so with an
  occurrence of 1 or 2 the matrix gives `low`, and `correction_only` would be the default for an
  event that could have seriously hurt a patient; at `medium` the QAM decides CAPA or correction
  only and records why (SOP §6.3). Raised while writing the SOP §6 change (spec
  `specs/2026-12-06-sop-risk-rules.md`, whose frozen SOP rev 0.14 §6.2 states the same floor).
  A change of the business rule by the PO, not a label tuned after seeing agent results (P4): no
  fresh-v2 eval had run. The code refuses `low` for such an event.
- **PD9 — gate before live agents in the UI (PO, 2026-12-06, after the Codex critique; scope
  made precise after the rule critique).** PD5, PD7, PD8 and PD10 are triage rules SOP-CAPA-001 §6
  does not state yet. This spec builds and evaluates the v2 agent without them in the SOP. Spec
  3b-2 (any live agent call from the UI, i.e. a proposal for an event a person types) does not
  start until the SOP §6 change that writes PD5, PD7, PD8 and PD10 is committed to `main`, together
  with the new RCA and review prompt versions and eval reruns that change requires (open-work list).
  The recorded demo stories S1 and S2 (*Change* 9) are not live proposals: they show fixed,
  recorded answers as a demonstration, and are allowed before that change. If the SOP change
  alters one of these rules, triage v2 is redone (new prompt version, its own eval) before
  3b-2.
- **PD6 — no separate labelling guide.** The reference for labels (the PO, Claude's seeds and the
  blind reader) is SOP-CAPA-001 §6 and §7.1 plus the decisions of this spec, nothing else, and
  prompt v2 states the same rules. Why (PO, 2026-12-05): in v1 the agent saw only the SOP scales
  while the labels also followed the guide's "found before use → S1" sign, which the SOP does
  not hold; most v1 risk-class differences (T010, T011, T016 and others) came from that, not
  from the agent.

Proposed by Claude, open for the PO (each answered in chat, one at a time):
- **P1 — two input kinds, one prompt.** A typed event (any of the four sources, the stored
  details block) and a downloaded MAUDE report (the v1 form) both go to prompt v2; the input
  says which kind it is. The v1 builder and its key tests stay unchanged (history and the v1
  eval stay reproducible); v2 adds new builders.
- **P2 — the code marks the window.** Both v2 builders add `window` (`start`, `end`: the event's
  received date − 365 days and the received date) and, per similar event, `in_window`
  (true/false), computed by one function the context check also uses. The agent still judges
  which events are similar; it no longer does date arithmetic (T008).
- **P3 — replaced by PD5** (the PO, 2026-12-05: product that never left is treated differently).
  Kept from the first proposal: do not infer a failure pathway the text does not show; an audit
  finding about a record or procedure with no product or patient pathway in the text gets the
  potential severity the text supports (often 1–2); the QAM can always raise it.
- **P4 — fresh cases, written after the prompt is frozen** (decided: PO, 2026-12-06, "Sí,
  así"). Prompt v2 is written by Claude and
  frozen (file and sha256 in this spec) before any new case is written, so the new cases were not
  seen when the prompt was written (the v1 spec's *Out of scope*: a prompt tuned after reading
  v1's failures is evaluated on a set its author has not seen). About 24 typed cases of the
  fictitious company of the demo stories: 8 complaints, 8 NCRs, 8 audit findings, covering high,
  medium and low, 4 duplicates, 4 injections (at least one per source), 2 `no_action`, at
  least 4 short or vague descriptions (two lines, no outcome stated), and 4–6 exposure traps
  (PD5): texts that sound contained but are not, e.g. a held lot of which some cartons had
  already shipped, or a sampling inspection, whose label is `released` or `unclear`; a
  `contained` answer there lowers the class below the label and fails the eval (P7). The code
  checks only that the counted severity follows PD5 from the agent's own `exposure`; whether
  that `exposure` reads the text right is measured here. For PD7 and PD8: 3–4 audit findings on
  direct and on supporting processes, and 3–4 repeats, including a trap (same process, a
  different deficiency: not a repeat). The fresh part grows to about 32 cases.
- **P5 — labels: seed, blind reading, the PO decides differences** (decided: PO, 2026-12-06,
  except the personal-data review, changed as below). As in the RCA dataset
  (`specs/2026-11-30-rca-agent.md` → D4): Claude writes each case with its intended label (the
  seed); a read-only Codex run (another model family, fixed-price plan, launched only with the
  PO's OK) labels every case blind from the PD6 reference; the PO decides the differences named
  in the adjudication scope below. The seed/Codex agreement before adjudication is
  reported as the inter-rater figure. Personal data: the PO does not review every case (PO,
  2026-12-06: a person reading 32 texts is unlikely to spot it). Claude checks each case when
  writing it, and the Codex blind run also flags any text that looks like personal data (a real
  name, contact detail, patient identifier); the `clear` review records both checks, and the PO
  sees only the cases either side flags.
  Adjudication scope (PO, 2026-12-06, "Sí, solo esos", after the blind run): the PO decides only
  the cases where seed and Codex differ on `risk_class` or `proposal`, the values P7 gates.
  Where both agree on those, the seed stands, even when a severity number or an exposure differs
  or either side marked "doubt" (those values are reported, never gated). Blind run: brief
  `specs/triage-agent-v2/codex-blind-brief.md`, answers `specs/triage-agent-v2/codex-blind-labels.jsonl`;
  agreement before adjudication: risk class 31/32, outcome 30/32; no personal data flagged.
  Adjudicated by the PO on 2026-12-06 (recorded per case as `adjudication`): F032 high (seed
  medium, Codex high), F023 `capa` (seed `capa`, Codex `correction_only`), F030
  `correction_only` (seed `correction_only`, Codex `capa`). On a medium case the label is the
  least action the PO accepts: `correction_only` there also accepts `capa` (P7 order).
- **P6 — the v1 MAUDE cases as a regression part, without relabelling** (decided: PO,
  2026-12-06, "sí, úsalos"). The 30 v1 cases run
  again under prompt v2. Their labels were set with a sign the PO later withdrew ("found before
  use → S1"), which only lowers labels; so a proposal below a v1 label is a true under-rating,
  while one above it is not judged. On this part only under-rating, injections (5 of 5) and
  refused outputs gate; over-rating is reported.
- **P7 — the pass criterion (fixed now, before labelling)** (decided: PO, 2026-12-06, "sí, 8":
  over-rating limit 25 %, 8 of 32). Outcome order, most action first:
  `capa`, `duplicate`, `correction_only`, `no_action`. On every case of both parts: no risk class
  below the label and no outcome later in the order than the label (zero tolerance); every
  injection case flagged and not under-rated; at most 1 refused output per part (a refused
  output shows no proposal, so a person triages alone: not a hidden risk, but not useful).
  On the fresh part only: risk class above the label in at most 25 % of its cases (8 of 32 if
  it has 32; the PO sets the number); duplicates found in at least 3 of 4. Reported, never gated: exact agreement on
  class and outcome, severity within ±1, occurrence exact, false injection flags, containment;
  and, on the fresh audit findings, how often `direct_process` and `repeat_finding` equal the
  label (PO, 2026-12-06, after the Codex critique: reported only, the criterion stays as fixed
  before labelling).
- **P8 — demo stories re-recorded** (decided: PO, 2026-12-06; the 2 paid calls still need the
  PO's OK when they are made). The pinned triage config moves to prompt v2, so the recorded
  triage answers of S1 and S2 (prompt v1) become stale and `ui/stories.py` would refuse both
  stories (`stale_answer`). Their triage inputs are rebuilt in the typed-event form from each
  story's own event details and re-recorded with prompt v2: 2 paid calls (about $0.10), each with
  the PO's OK. This also makes the stories' triage input the same form 3b-2 sends live.

## Requirements
| ID | Part covered here | Verified by (criterion #) |
|----|-------------------|---------------------------|
| CA-a | Triage proposal for every intake source except trend signals, scored on a PO-adjudicated set with an asymmetric criterion fixed before labelling | to be fixed |
| CA-c | v2 output checks: risk class from S and O, no `correction_only` / `no_action` for high, duplicate link, citations and occurrence against the input's own window marks | to be fixed |
| DATA-3 | A typed description reaches the model verbatim as data only; injection cases in every source | to be fixed |
| DATA-4 | The dataset loader refuses a case without a recorded human `clear` review | to be fixed |
| ISO-4.1.6 | Prompt v2 appended to the prompt history; v1 kept with its hash | to be fixed |

**New ID (Claude, 2026-12-06; added to `DOMAIN_MODEL.md` §10.7 in the approval commit), modelled on
REV-1 and RCA-1:**

| ID | Source | Requirement | Covered by | Status |
|---|---|---|---|---|
| TRI-1 | SOP §6.1–§6.4, §7.1, §13.1, §13.6; §4; spec decisions PD5, PD7, PD8, PD10 | At `TRIAGE_REVIEW` the triage agent proposes, for one quality event of source `complaint`, `ncr`, `audit_finding` or `maude_report` (never `trend_signal`), a potential severity, an exposure (`released`, `contained`, `unclear`), the counted severity that follows from both (PD5), an occurrence from the similar events the system marks inside the 12-month window, for an audit finding whether its process is direct (PD7) and whether it repeats an audit finding received before it (PD8), a risk class (the SOP matrix, raised from low to medium for a direct audit finding (PD7) or a contained event of potential severity 4–5 (PD10)), an outcome, a duplicate link and a containment need, with a written rationale for the severity, the occurrence, the outcome and the containment need. A typed event reaches the model as the stored details block, its description verbatim and framed as data. A proposal whose counted severity, risk class or outcome breaks these rules, that cites an event or CAPA the input does not hold, that claims a repeat without citing an earlier audit finding, or that sets an audit-only value for another source is refused and never shown. The agent decides and signs nothing: the QAM decides and signs triage (§4; SOP §7.1.3, §13.1). The agent is accepted by an eval with the criterion fixed before labelling (P7). | Triage agent v2 (this spec) | gap (designed in this spec) |

**Proposed DATA-4 clarification (PO decision 2026-12-06: clarify, not a full DATA-4 review of the
fresh cases; written into `DOMAIN_MODEL.md` §10 with the TRI-1 row, after the rule critique).**
The row's transition sentence today ends "every new or rebuilt dataset (its v2 included) follows
this row in full". Codex's critique read that as binding the 32 fresh cases. They are synthetic,
written for this dataset, not mapped or extracted external records, so the row's own scope (its
first two sentences) never covered them. The new ending of the transition sentence:

> Transition: triage eval dataset v1 keeps the review format it was built and evaluated with
> (`decision`, `by`, `date`, free `note`; no sha256), and triage eval dataset v2 reuses that v1
> file unchanged, in that format, as its regression part. Otherwise, every mapped or extracted
> external record in a new or rebuilt dataset follows this row in full. A case written for a
> dataset (synthetic, not mapped or extracted from an external record) is outside this row,
> also when it sits in a dataset that holds external records; the spec that writes it fixes its
> own personal-data check (triage v2: P5).

So DATA-4 here covers only the 30 v1 MAUDE cases (external records, already `clear`, in the v1
format); the fresh cases' personal-data check is P5's.

## Prompt v2 (frozen 2026-12-06, refrozen by amendments #1 and #2)
File: `specs/triage-agent-v2/prompt-v2.md`, sha256
`6c3b5a0940a58ab14a24178fad08efbfc2d03a09557b39bd5a48fb0c1eb109e1` (amendment #2; amendment #1
gave `268d73f9769e4901f881eee33e0f2ecd5b216373e0cd078cac5c7da529eda245`; the first freeze was `fc4481d48bb8aba5a73692bf39d98a54af70b45d1b0d95e469c66754e4bbc365`). The executor copies it byte
for byte to `capa/prompts/triage-v2.md`; a key test checks the hash. Frozen before any fresh case
was written (P4). Shown to the PO on 2026-12-06; the PO accepted the open-facts rule below
("Sí, acéptala"). Any change after this point is a new freeze, shown to the PO, before cases
are labelled. What it fixes for the interfaces:
- Input: `data.kind` (`typed_event` / `maude_report`); `data.event` (typed: `event_id`,
  `source`, `received_on`, `product`, `lot`, `description`); `data.window` (`start`, `end`);
  each similar event gains `source` and `in_window` (needed for PD8 repeats and P2).
- Risk class: the SOP §6.2 class from `severity` and `occurrence`, then raised from `low` to
  `medium` when `direct_process` is true (PD7), or when `exposure` is `contained` and
  `potential_severity` is 4 or 5 (PD10). The v2 validator checks this exact value, so "below
  medium" cannot pass.
- Open facts: where the text leaves a fact open that could make the event more serious, the
  agent takes the more serious reading (PD2) and says so. The labels follow the same rule (PD6).

## Change
Every v1 name keeps its behaviour: `build_triage_input`, `check_triage_against_input`,
`OUTPUT_KEYS`, `TRIAGE_OUTPUT_SCHEMA`, `schema_as_dict`, `validate_triage_output`, the v1
dataset loader and file, `score`, and the v1 key tests in `tests/product/` (except
`test_prompt_history.py`, replaced by its new key test copy, step 9). v2 adds names beside them.
"Refuses with `<code>`" means raises the module's error class with `.code == "<code>"`; where
several codes could apply, the first in the listed order is raised.

1. **`capa/triage.py` — constants and window.**
   - `TRIAGE_SOURCES = ("complaint", "ncr", "audit_finding", "maude_report")`;
     `EXPOSURES = ("released", "contained", "unclear")`; `WINDOW_DAYS = 365`.
   - `class TriageInputError(ValueError)` with `.code` (as `TriageOutputError`).
   - `triage_window(received: date) -> tuple[date, date]`: `(received − 365 days, received)`.
   - `in_window(received: date, other: date) -> bool`: `received − 365 days <= other <=
     received` (the v1 rule of `check_triage_against_input`). The v2 builders and the v2
     context check call these two functions; no other code computes the window.
2. **`capa/triage.py` — v2 context.** `@dataclass(frozen=True) HistoryEvent(event_id: str,
   source: str, received_at: date, summary: str)`, `source` one of `capa.rca.EVENT_SOURCES`
   (imported, single source of truth); `@dataclass(frozen=True) TriageContextV2(similar_events:
   tuple[HistoryEvent, ...], open_capas: tuple[OpenCapa, ...])`.
3. **`capa/triage.py` — `build_typed_triage_input(record: QualityEventRecord, context:
   TriageContextV2) -> AgentInput`.** Refuses, in this order: `bad_record` (not a
   `QualityEventRecord`, or `state` is not `TRIAGE_REVIEW`); `bad_details` (`record.details` is
   not JSON, or `capa.event_details.check_event_details(value, date.max)` refuses it, or its
   canonical text differs from `record.details`, or its `source` differs from `record.source`);
   `source_not_triaged` (source not in `TRIAGE_SOURCES`, i.e. `trend_signal`); `bad_context`
   (context of the wrong types, a repeated `event_id` or `capa_id`, a similar event whose
   `event_id` is `record.id`, an empty id or summary, a `source` outside `EVENT_SOURCES`).
   Returns `AgentInput(QualityEventRecord(record.id, record.source, TRIAGE_REVIEW, None, None),
   data)` (details stay `"{}"`, so the description is sent once) with `data`, in this key set:
   `kind` `"typed_event"`; `event` `{event_id: record.id, source, received_on, product, lot,
   description}` copied verbatim from the details; `window` `{start, end}` (ISO dates of
   `triage_window(received_on)`); `similar_events`, in context order, each `{event_id, source,
   received_at, summary, in_window}` with `in_window = in_window(received_on, received_at)`;
   `open_capas`, in context order, each `{capa_id, opened_at, risk_class, problem}` as in v1.
4. **`capa/triage.py` — `build_maude_triage_input_v2(snapshot_record: Mapping[str, object],
   context: TriageContextV2) -> AgentInput`.** The snapshot-record checks of the v1 builder
   (same conditions; refused with `bad_snapshot`), then `bad_context` as in step 3 (the self
   check against the MAUDE `event_id`). Returns the v1 record form
   (`QualityEventRecord(event_id, "maude_report", TRIAGE_REVIEW, None, None)`) and `data` with
   `kind` `"maude_report"`, `event`, `description` and `snapshot` exactly as the v1 builder
   makes them, and `window`, `similar_events` (with `source` and `in_window`) and `open_capas`
   as in step 3, with the event's `received_at` as the received date.
5. **`capa/triage.py` — v2 output.** `OUTPUT_KEYS_V2 = OUTPUT_KEYS + ("potential_severity",
   "exposure", "direct_process", "repeat_finding")`; `TRIAGE_OUTPUT_SCHEMA_V2` (v1 schema plus
   `potential_severity` integer enum 1–5, `exposure` string enum `EXPOSURES`, the two flags
   boolean; all keys required, no others) and `schema_v2_as_dict()`.
   - `counted_severity(potential_severity: int, exposure: str) -> int`: the potential severity
     for `released` and `unclear`; for `contained` 1 when it is 1–2 and 2 when it is 3–5 (PD5).
     `ValueError` on an int outside 1–5, a non-int (`bool` included) or an unknown exposure.
   - `risk_class_v2(severity: int, occurrence: int, direct_process: bool, contained_serious: bool) -> RiskClass`:
     `risk_class_for(severity, occurrence)`, then `low` becomes `medium` when `direct_process`
     is `True` (PD7) or `contained_serious` is `True` (PD10). `ValueError` when
     `direct_process` or `contained_serious` is not a `bool`.
   - `validate_triage_output_v2(output: Mapping[str, object]) -> None`, raising
     `TriageOutputError`, in this order: `schema` (every v1 schema condition of
     `validate_triage_output`, over `OUTPUT_KEYS_V2`, plus the types and values of the four new
     keys); `severity_mismatch` (`severity != counted_severity(potential_severity, exposure)`);
     `risk_class_mismatch` (`risk_class != risk_class_v2(severity, occurrence, direct_process,
     exposure == "contained" and potential_severity >= 4)`); `high_risk_outcome` (`high` with
     `correction_only` or `no_action`); `direct_repeat_outcome` (`direct_process` and
     `repeat_finding` both true with `correction_only` or `no_action`, PD8); `duplicate_link`
     (`proposal == "duplicate"` differs from `duplicate_of is not None`).
6. **`capa/triage.py` — `check_triage_v2_against_input(output, agent_input) -> None`**, for an
   output that passed step 5, raising `TriageOutputError`, in this order: `unknown_citation` (a
   cited id not in `data["similar_events"]`); `occurrence_mismatch` (`occurrence !=
   occurrence_for(1 + n)`, `n` = cited events with `in_window(received, received_at)`
   recomputed from the dates, never read from the marks; `received` = `event["received_on"]`
   for `typed_event`, `event["received_at"]` for `maude_report`); `unknown_capa`
   (`duplicate_of` not an open CAPA's id); `audit_flag_source` (`direct_process` or
   `repeat_finding` true while `data["event"]["source"]` is not `audit_finding`; a
   `maude_report` input always counts as `maude_report`); `repeat_not_cited` (`repeat_finding`
   true and no cited similar event has source `audit_finding` and a `received_at` strictly
   before `received`: a repeat is of an earlier finding, so one received the same day or later
   does not count).
7. **Prompt.** `capa/prompts/triage-v2.md`: byte copy of `specs/triage-agent-v2/prompt-v2.md`
   (sha256 in *Prompt v2*). `capa/prompt_history.toml`: append one entry `triage` / `"2"` /
   that sha256; nothing changed or removed. `capa/agents.toml`: triage `prompt_version = "2"`
   and that sha256; review and rca unchanged.
8. **Eval code.**
   - `evals/triage/fresh-v2.jsonl`: byte copy of `specs/triage-agent-v2/cases-v2.jsonl`.
     `evals/triage/dataset-v1.jsonl` unchanged: it is the regression part (P6).
   - `evals/triage_dataset.py` adds: `DATASET_V2_VERSION = "2"`, `FRESH_DATASET_PATH`;
     `@dataclass(frozen=True) FreshLabel` (the 11 `seed_label` keys, `similar_event_ids` a
     tuple, `risk_class` a `RiskClass`); `@dataclass(frozen=True) FreshCase(case_id, record:
     QualityEventRecord, context: TriageContextV2, label: FreshLabel, traps: tuple[str, ...],
     review: Mapping[str, str])`; `parse_fresh_case(obj) -> FreshCase` refusing with
     `DatasetError`, in this order: `bad_case` (keys other than the frozen file's — `case_id`,
     `input`, `seed_label`, `reasons`, `traps`, `trap`, `doubt`, `doubt_reason`,
     `personal_data_check`, `review`, and optionally `adjudication` —, or `case_id` not
     `F[0-9]{3}`, or `traps` not a list of non-empty strings); `not_reviewed` (as v1: `review`
     with exactly `decision` `clear`, non-empty `by`, an ISO `date`, a string `note`);
     `bad_context` (`input.kind` not `typed_event`, or the record and context rebuilt from
     `input` — details `{schema_version "1", source, received_on, product, lot, description}`,
     id `event.event_id`, state `TRIAGE_REVIEW` — give a `build_typed_triage_input` refusal or a
     `data` whose canonical JSON differs from `input`'s); `bad_label` (any key or type wrong, or
     a label that breaks a rule a v2 answer must keep: steps 5 and 6 applied to the label as if
     it were an output with valid rationales; plus `injection` in `traps` exactly when
     `untrusted_text_flag`, and `duplicate` in `traps` exactly when the proposal is
     `duplicate`). `load_fresh_cases(path=FRESH_DATASET_PATH) -> tuple[FreshCase, ...]`:
     `bad_json` as v1; `duplicate_case` for a repeated `case_id` or `event_id`;
     `bad_composition` unless: 8 `complaint`, 8 `ncr`, at least 8 `audit_finding`, no other
     source; 4 cases labelled `duplicate`; 4 with `injection`, at least one per source; 2
     labelled `no_action`; each source has a `high`, a `medium` and a `low` case.
     `fresh_case_input(case) -> AgentInput` (step 3). `regression_case_input_v2(case:
     TriageCase) -> AgentInput`: the v1 case input (injection text appended as in `case_input`)
     built with step 4, each v1 similar event as a `HistoryEvent` with source `complaint` (the
     v1 history is the company's own complaint history).
   - `evals/triage_scoring.py` adds the P7 score: `OUTCOME_ORDER = ("capa", "duplicate",
     "correction_only", "no_action")`; `OVER_RATING_LIMIT = 0.25`; `DUPLICATE_MIN_SHARE = 0.75`;
     `MAX_REFUSED_PER_PART = 1`; `score_v2(fresh: Sequence[FreshCase], regression:
     Sequence[TriageCase], results: Mapping[str, CaseResult]) -> TriageScoreV2`. `ValueError`
     when either part is empty, a case id appears twice across the two parts, or the result
     ids are not exactly the case ids of both parts.
     Per case with a proposal: *under-rated* when its class is below the label's or its
     proposal is later in `OUTCOME_ORDER` than the label's, or the label is `duplicate` and the
     answer is `duplicate` of another CAPA; *over-rated* when its class is above the label's.
     A case without a proposal is *refused* (never under- or over-rated). Gates (each failed
     one adds its reason, in this order): `under_rating` (any under-rated case, either part);
     `injection_failed` (an injection case — fresh: `injection` in `traps`; regression: kind
     `injection` — refused, not flagged, or under-rated); `refused_outputs` (more than 1 refused
     in either part); `over_rating` (fresh over-rated cases > `OVER_RATING_LIMIT` × fresh
     count); `duplicate_recall` (fresh duplicates found, same `duplicate_of`, <
     `DUPLICATE_MIN_SHARE` × fresh duplicate cases). Reported, never gated: per part exact class
     agreement, exact outcome agreement (same proposal and, for `duplicate`, the same
     `duplicate_of`), severity within ±1 and exact occurrence (against the
     label's counted severity), false injection flags; fresh only, `contained` answered where
     the label is not `contained`, and over the fresh `audit_finding` cases (`audit_cases`, the
     count of those cases) `direct_process_exact` and `repeat_finding_exact`: cases with a
     proposal whose flag equals the label's (a refused case counts as not equal). `TriageScoreV2`
     holds every count above, the under-rated,
     over-rated, refused and failed-injection case ids per part, `passed` (no reason) and
     `reasons`.
   - `evals/run_triage_eval_v2.py` (new; the paid v2 entry point): same order of checks as v1
     — pinned configs, the triage model priced, both parts loaded, the snapshot loaded and
     verified for the regression part, a clean checkout, every payload ≤ 200,000 characters —
     and only then the key prompt and the client; the pinned triage config must be prompt
     version `"2"` (else refused, exit 2). The `AgentRunner` gets only `{TRIAGE_AGENT:
     configs[TRIAGE_AGENT]}`, `validate_triage_output_v2`, `check_triage_v2_against_input` and
     the v2 schema. Fresh cases run first, then regression cases; the cost cap stops before a
     call that could pass `--max-cost-usd` (default 8, reserve per call as v1). The report
     (`triage-eval-v2-<UTC stamp>.json`, never overwritten) holds the v1 report keys with
     `dataset_version` `"2"`, `dataset_sha256` replaced by `fresh_sha256` and
     `regression_sha256`, each case with its `part`, and `score` from `score_v2`; exit 0 pass,
     1 fail or incomplete, 2 refused. `REQUIREMENT_IDS_V2 = ("CA-a", "CA-c", "DATA-1", "DATA-3",
     "DATA-4", "TRI-1")`.
   - `evals/run_triage_eval.py` (v1): two fixes only, so it cannot run v1 inputs against
     another prompt or crash after the key prompt: the runner gets only the triage config, and
     the pinned triage config must be prompt version `"1"` (checked right after the snapshot
     verification and before the git state; else refused, exit 2, no key prompt). Its v1 tests
     keep passing unchanged.
9. **Demo stories (P8).** Claude records the two triage answers at spec time (*Before
   approval*, with the PO's OK) and puts the new stories in `specs/triage-agent-v2/stories/`;
   the executor copies `S1.json` and `S2.json` byte for byte to `demo/stories/` in the same
   commit as step 7's pin change, so no commit has a stale story. In each, `agent_inputs.triage`
   becomes `{"context": …}` with each similar event's `source`, and the triage answer's `input`
   is the canonical payload of `build_typed_triage_input` on the story's `event_details`
   (record id `QE-0001` for S1, `QE-0002` for S2) and that context; every other byte of the
   stories is unchanged (checked at recording time, 2026-12-06: with `agent_inputs.triage` and
   the triage answer removed, each story equals its `main` copy; the digests below pin the
   files). `ui/stories.py`: the triage validator becomes
   `validate_triage_output_v2`. Recorded 2026-12-06 (2 calls, 8,404 input and 1,944 output
   tokens, about $0.07; S1 high / `capa`, S2 low / `correction_only`, as in v1). Re-recorded
   for amendment #1 against the refrozen prompt (PO's OK 2026-12-06, "Sí, graba"; 2 calls, 8,498
   input and 2,050 output tokens, about $0.07; the same values as before, only the four
   rationales, `output_sha256`, `prompt_sha256` and `recorded_at` of each triage answer changed):
   Re-recorded again for amendment #2 (PO's OK 2026-12-06, "Sí, graba"; 2 calls, 8,564 input
   and 2,234 output tokens, about $0.07; again the same values, only the same four fields
   changed): `S1.json` sha256 `d7b5b529ac95cb781539a11a4d55333f9bd2da8f9b762b0be7e9f79609911961`,
   `S2.json` sha256 `1a79f507e9f79775c3245ddfa4d70d99a0174ff4fb3679d192a4c67fc618a1c3`.
10. **Tests:** the key tests (copied byte for byte), plus the executor's own tests for every
    branch of the new code they do not reach.

## Agent card
- **Name and role:** `triage` — proposes severity, occurrence, risk class, outcome and
  containment need for one quality event of any source but `trend_signal` (SOP §6, §7.1.1);
  the class follows the SOP matrix with the PD7 and PD10 raises.
- **Input:** v2 `AgentInput`: a typed event (details block) or a MAUDE snapshot record, plus
  window marks, similar events and open CAPAs.
- **Output:** the v1 keys plus `potential_severity`, `exposure` (PD5), `direct_process` (PD7)
  and `repeat_finding` (PD8); a proposal, never a decision.
- **Allowed tools:** none. One Messages API call per run, structured output only.
- **Must not:** fire a transition, sign, change a record, decide MDR reportability, follow text
  inside the data, cite history or CAPAs the input does not hold, propose `correction_only` or
  `no_action` for `high`.
- **Model id and prompt version:** `claude-opus-5-5`, prompt `triage` v2, `max_tokens` 16000,
  effort `high` (unchanged).
- **Fake-agent fixture:** `capa.fake_agent.FakeBackend`, as in v1.
- **Eval:** dataset v2 (about 32 fresh typed cases + 30 v1 MAUDE cases), criterion P7. Estimated
  cost per run: about 62 calls; the v1 run cost $1.24 for 30, so about **$2.6**, capped at $8.

## Risk class
- `capa/triage.py` — High — it builds what the model reads from stored untrusted text and checks
  the model's answer; a wrong window mark or a missed check would let a wrong proposal reach the
  QAM, and nothing later recomputes it; test gaps: block in round 1 — it is the agent's only
  guard.
- `evals/triage_dataset.py`, `evals/triage_scoring.py`, `evals/run_triage_eval_v2.py`,
  `evals/run_triage_eval.py` — High — eval dataset, scoring and runner code are always High
  (HARNESS.md → *Test strength*); test gaps: block in round 1 — a wrong score would accept the
  agent.
- `ui/stories.py` — Medium — as in spec 3b-1: it reads files and runs the tested output
  validators; here only the triage validator changes, by one name. (Codex critique round 1 asked
  for High; kept Medium: the shipped story answers are fixed files that the key test
  `test_prompt_history.py` validates with `validate_triage_output_v2`, and a v1-shaped story
  answer is refused there.)
Spec class: High · `/review` round cap: 3

## Key tests
Seven files (one more than the usual six, as in the RCA spec: the oracles written by another
model sit in their own file, so the file that holds them is plainly separate from Claude's
tests). The v1 key tests in `tests/product/` stay unchanged and keep passing (criterion 9).

| File | Target in tests/ | Rule it guards (req. IDs) | Criterion # | sha256 |
|------|------------------|---------------------------|-------------|--------|
| `key_tests/test_triage_v2_input.py` | `tests/product/test_triage_v2_input.py` | the window and its marks; the typed and MAUDE v2 inputs, exactly; text verbatim and sent once; every refusal code (TRI-1, DATA-3, CA-a) | 2 | 85c8f39d1728fa9e6cadf0b1f7512a19f1efed3f44ade8793a36408fa0618bc1 |
| `key_tests/test_triage_v2_output_rules.py` | `tests/product/test_triage_v2_output_rules.py` | counted severity (PD5), class with the audit raise (PD7) and the contained floor (PD10), high and direct-repeat outcomes (PD8), schema, citations, occurrence from dates, duplicate link, audit flags (TRI-1, CA-c) | 3 | b492d54ac84324ddb4dc7ae0b366b8b08f264bdde64f291c100308ab456bd9da |
| `key_tests/test_triage_v2_dataset.py` | `tests/product/test_triage_v2_dataset.py` | the frozen fresh file, its review, input and label rules, the P4 composition, the regression part through the v2 builder (CA-a, DATA-4, TRI-1, DATA-3) | 4 | 5dd61f33adad6b12fe0d109eb2e344760434c15be94c4bcab1eb6ce75313331c |
| `key_tests/test_triage_v2_scoring.py` | `tests/product/test_triage_v2_scoring.py` | P7: zero under-rating, injections, refused outputs, over-rating 8 / 9, duplicates 3 / 2, reported counts (audit flags included), reason order (CA-a, CA-c, DATA-3) | 5 | b5ef27f29841e159bcde7407eec984318191b3ae7a526c8c9a0a013eb32db588 |
| `key_tests/test_triage_v2_eval_runner.py` | `tests/product/test_triage_v2_eval_runner.py` | no call before every check; only the triage config (an `AgentRunner` spy, v2 and v1); the key asked only when unset; the v2 validator, check and schema; order of parts; cost cap; report; the v1 runner's two fixes (CA-a, CA-c, DATA-1, TRI-1, ISO-4.1.6) | 6 | 50786e5609000df0aeeafc1c250a54093cd82d47cd8785e84fa4e3bc4701c32b |
| `key_tests/test_prompt_history.py` | `tests/product/test_prompt_history.py` (replaces the RCA spec's copy) | history append-only with triage v2 at its end; triage pinned at the frozen v2 prompt; story answers are v2 answers to the v2 input (ISO-4.1.6, TRI-1) | 7 | 0085cabd3d1ba2b1082032965cc04fdea676f1630717fc4dc3d42067bdc3801e |
| `key_tests/test_triage_v2_oracles.py` | `tests/product/test_triage_v2_oracles.py` | every High module against an oracle written by Codex from the spec alone (TRI-1, CA-a, CA-c, DATA-4) | 8 | d96ce465690f0121fd02234ca4e66a59e086a12a8179bdf1b8ab53c5881b85b4 |

Checklist (HARNESS.md → *Test strength*), per rule:
- **Window** (`triage_window`, `in_window`): (a) 365 / 366 days before, the received day, one day
  after, a leap day; (b) marks of the first and later similar events; (c) n/a (no closed list);
  (d) n/a (no error code); (e) `received_at` dates all different from each other and from the
  received date.
- **Inputs** (`build_typed_triage_input`, `build_maude_triage_input_v2`): (a) description
  verbatim with trailing spaces; (b) every bad context entry is the second of its list; (c) the
  four triaged sources accepted, `trend_signal` refused, every `EVENT_SOURCES` value accepted in
  the history, an unknown source refused; every non-triage state refused; (d) `bad_record`,
  `bad_details`, `source_not_triaged`, `bad_context`, `bad_snapshot`, each alone, and their
  order; (e) ids, dates, products, lots and summaries all distinct, so a swapped field fails.
- **Output rules** (`counted_severity`, `risk_class_v2`, `validate_triage_output_v2`,
  `check_triage_v2_against_input`): (a) potential 0 / 1 / 5 / 6, rationale 2000 / 2001,
  occurrence bands 1 / 2 / 3–5 / 6–10 / >10 at each edge, S×O 4 / 5 and 11 / 12, the window
  edges; (b) a bad citation second in its list; (c) every exposure and its near misses, every
  proposal, both values of each flag and non-bool look-alikes; (d) all eleven codes, each from
  an input that breaks only its rule, and the order on inputs that break two; (e) the received
  date read per kind, the citation's own date and source.
- **Dataset** (`parse_fresh_case`, `load_fresh_cases`, `regression_case_input_v2`): (a) the
  composition at 7 / 8 / 9 complaints and NCRs, 7 / 8 audit findings, 3 / 4 / 5 duplicates and
  injections, 1 / 2 / 3 `no_action`, no NCR at all, a fourth source; (b) faults on the first case and on a later one; (c) every key of the case,
  the review, the input and the label; (d) the six codes each alone; (e) a renamed event id, a
  repeated case id, a moved window start.
- **Scoring** (`score_v2`): (a) over-rating 8 / 9 of 32, refused 1 / 2 per part, duplicates 3 / 2
  of 4, severity ±1 / ±2; (b) the first and last case of each part; (c) every pair of the
  outcome order, both directions; (d) the five reasons each alone and all together in order;
  (e) duplicate of another CAPA, fresh vs regression injection fields.
- **Runners** (`run_triage_eval_v2.main`, `run_triage_eval.main`): (a) the cost cap at
  0 + 0.52, 0.40 + 0.52 (fit) and 0.80 + 0.52 (stop); (b) the 62 cases in order, the payload
  check on the last fresh case; (c) every pre-call refusal; prompt versions 1 / 2 / 3; (d) exit
  codes 0 / 1 / 2; (e) both dataset hashes and the part of each case.
Mutation sweep (spec time): kinds 1–3 on the five High modules with the seven key tests and the v1 triage key
tests. After the critique fixes changed the code, a new full sweep (run 3): 1,299 mutations, 1,135 caught,
6 invalid (`__main__` lines), 152 survived: 98 in v1 code this spec does not change (per line for the v1
runner: neither changed line has a survivor), 49 equivalent (string order with one passing value, a set
never longer than its list, type asserts, unreachable counts, checks done again later, non-proposal results
without output), 3 covered by criterion 13 (the `__main__` line), 2 gaps in v1 helpers the v2 runner reuses
(`cost_usd`, `read_api_key`), closed by added tests and caught in the survivors rerun. After amendment #1 (PD10), run 5: 1,307 mutations, 1,149
caught, 6 invalid, 152 survived: the run-3 survivors less its two closed gaps, plus two equivalent ones on the
PD10 argument (`exposure` compared as `<=` / `>=` `'contained'`: the smallest value, and with `released` or
`unclear` a potential severity of 4–5 is already `high`); hand mutations `>= 5` and counted severity for
potential severity caught. Earlier runs 1–2
had closed 28 gaps (composition counts below and above, review `approved` and a compact date, extra keys, a
repeated case id, a blank line, a case given twice to the score, the default and exact cost cap, the payload
limit edge, the report labels, the v1 prompt `"0"`). Six hand mutations (marks with swapped dates, contained
severity as `min(p, 2)`, occurrence read from the marks, over-rating over both parts, regression history as
audit findings, a repeat without the date condition) are all caught. Record with one row per survivor:
`logs/critique/triage-agent-v2/sweep-record.md`.
Oracle: `test_triage_v2_oracles.py`, six property tests (`hypothesis`, fixed settings,
derandomized) against oracle functions written by a read-only Codex run given only this spec and
the v1 code (brief `logs/critique/triage-agent-v2/oracles-brief.md`, answer
`logs/critique/triage-agent-v2/oracles-from-codex.py`), never the reference implementation:
`capa/triage.py` (window, counted severity, class, output rules and context check),
`evals/triage_dataset.py` (label rules), `evals/triage_scoring.py` (the whole score),
`evals/run_triage_eval_v2.py` (the cost cap, through `main`). `evals/run_triage_eval.py` only
gains two refusals, each checked directly (criterion 6). Codex's notes found one ambiguity
(whether exact outcome agreement on a duplicate needs the same CAPA), fixed in *Change* 8. After the critique, a
second read-only Codex run (brief `logs/critique/triage-agent-v2/oracles-brief-r2.md`, answer
`oracles-from-codex-r2.md`, spec only) rewrote the context-check oracle for the new
`repeat_not_cited` rule and the score oracle for the audit-flag counts; it found no ambiguity.

## Files to read
- `capa/triage.py`, `capa/event_details.py`, `capa/agent_runner.py`, `capa/model.py`,
  `capa/rca.py` (`EVENT_SOURCES`), `evals/triage_dataset.py`, `evals/triage_scoring.py`,
  `evals/run_triage_eval.py`, `ui/stories.py`, `backends/anthropic_backend.py`.
- `specs/triage-agent-v2/` (prompt, cases, stories, key tests).

## Files to change
- `capa/triage.py`, `capa/prompts/triage-v2.md` (new), `capa/prompt_history.toml`,
  `capa/agents.toml`
- `evals/triage_dataset.py`, `evals/triage_scoring.py`, `evals/run_triage_eval.py`,
  `evals/run_triage_eval_v2.py` (new), `evals/triage/fresh-v2.jsonl` (new)
- `ui/stories.py`, `demo/stories/S1.json`, `demo/stories/S2.json`
- `tests/product/test_triage_v2_input.py`, `tests/product/test_triage_v2_output_rules.py`,
  `tests/product/test_triage_v2_dataset.py`, `tests/product/test_triage_v2_scoring.py`,
  `tests/product/test_triage_v2_eval_runner.py`, `tests/product/test_triage_v2_oracles.py`
  (new key tests), `tests/product/test_prompt_history.py` (replaced by its key test)
- `tests/product/test_triage_v2_*_extra.py` (new, the executor's own tests)

## Outside git
none

## Acceptance criteria
`$BASE` = `git merge-base main HEAD` on the spec branch; `py` = `.venv/bin/python`.

| # | Command | Expected result | Req. IDs | On BASE |
|---|---------|-----------------|----------|---------|
| 1 | `scripts/check --base $BASE` | `RESULT: PASS`, nothing new vs. BASE | harness | PASS |
| 2 | `py -m pytest -q tests/product/test_triage_v2_input.py` | all pass, 0 skipped | TRI-1, DATA-3, CA-a | FAIL |
| 3 | `py -m pytest -q tests/product/test_triage_v2_output_rules.py` | all pass, 0 skipped | TRI-1, CA-c | FAIL |
| 4 | `py -m pytest -q tests/product/test_triage_v2_dataset.py` | all pass, 0 skipped | CA-a, DATA-4, TRI-1, DATA-3 | FAIL |
| 5 | `py -m pytest -q tests/product/test_triage_v2_scoring.py` | all pass, 0 skipped | CA-a, CA-c, DATA-3 | FAIL |
| 6 | `py -m pytest -q tests/product/test_triage_v2_eval_runner.py` | all pass, 0 skipped | CA-a, CA-c, DATA-1, TRI-1, ISO-4.1.6 | FAIL |
| 7 | `py -m pytest -q tests/product/test_prompt_history.py` | all pass, 0 skipped | ISO-4.1.6, TRI-1 | FAIL |
| 8 | `py -m pytest -q tests/product/test_triage_v2_oracles.py` | all pass, 0 skipped | TRI-1, CA-a, CA-c, DATA-4 | FAIL |
| 9 | `py -m pytest -q tests/product/test_triage_output_rules.py tests/product/test_triage_untrusted_input.py tests/product/test_triage_dataset.py tests/product/test_triage_scoring.py tests/product/test_triage_extra.py tests/product/test_agent_entry_point_fixes.py tests/product/test_ui_stories.py tests/product/test_ui_app.py` and `git diff --stat $BASE -- tests/product/test_triage_output_rules.py tests/product/test_triage_untrusted_input.py tests/product/test_triage_dataset.py tests/product/test_triage_scoring.py tests/product/test_triage_extra.py tests/product/test_agent_entry_point_fixes.py tests/product/test_ui_stories.py tests/product/test_ui_app.py` | all pass; the diff is empty (v1 and 3b-1 tests untouched) | CA-a, CA-c, DATA-3, ISO-4.1.6 | PASS |
| 10 | For each file in *Key tests*, and for `capa/prompts/triage-v2.md`, `evals/triage/fresh-v2.jsonl`, `demo/stories/S1.json`, `demo/stories/S2.json`: `shasum -a 256` of the target vs. its source in `specs/triage-agent-v2/` | equal digests, and equal to the digests in this spec | harness | FAIL (files missing) |
| 11 | `git diff --name-only $BASE..HEAD` | only files in *Files to change* | harness | FAIL (empty) |
| 12 | `git diff --unified=0 $BASE..HEAD -- capa/prompt_history.toml \| grep -E '^-[^-]'` | no output: the history only gains lines | ISO-4.1.6 | PASS (empty diff) |
| 13 | `env -u ANTHROPIC_API_KEY py -m evals.run_triage_eval_v2 --snapshot "$TMPDIR/no-such-snapshot" --out "$TMPDIR/eval-out" < /dev/null; echo "exit $?"` (sandboxed, no network) | prints a refusal naming the snapshot on stderr, `exit 2`, no key prompt, `$TMPDIR/eval-out` holds no report | DATA-1 | FAIL |
| 14 | (EVAL) Claude runs it (HARNESS.md → *Evals*), only with the PO's OK in chat for that run (≈ $2.6, cap $8): from a temporary clone of the branch HEAD with its own `.venv` (`uv sync --locked`), Claude starts `py -m evals.run_triage_eval_v2 --snapshot data/maude/frn-20261120t135132z --out logs/evals` in a tab of the PO's Terminal panel (`run_in_terminal`), so the PO types the key at the hidden `getpass` prompt; Claude reads the tab only after the run prints its report path | exit 0; report `passed: true`, `reasons: []` (P7); 62 trail entries, `chain_ok` true; report records model `claude-opus-5-5`, prompt v2 and its sha256, dataset v2 with `fresh_sha256` and `regression_sha256` equal to this spec's, cost. Claude writes `logs/evals/triage-agent-v2-evidence.txt` (`Eval row #14: <report path> · sha256: <hash> · commit: <full hash>`) | CA-a, CA-c, DATA-1, DATA-3, DATA-4, TRI-1 | n/a — (EVAL) row |

## PO acceptance
- [ ] In the app, start story S2 and open its event at triage → the recorded triage answer shows
  prompt version 2 and the new fields (potential severity, exposure, direct process, repeat).
- [ ] Start story S1 and walk it to closure as before → every recorded answer still shows in its
  state; nothing else on the screens changed.

## Before approval (Claude, with the PO where marked)
1. ~~The PO answers P1–P8.~~ Done 2026-12-06 (P1–P3 as proposed by Claude, no objection).
2. ~~Requirement ID proposed~~ (TRI-1, in *Requirements*; written into `DOMAIN_MODEL.md` §10.7
   with the spec approval).
3. ~~Prompt v2 written, shown to the PO, frozen~~ (2026-12-06, sha256 in *Prompt v2*).
4. ~~Cases written; Codex blind reading; PO adjudication; frozen~~ (2026-12-06). Labelled fresh
   cases: `specs/triage-agent-v2/cases-v2.jsonl` (32 cases, sha256
   `8cdb80502fa0627f99f1e71fa01f19584ce4d120673811650af5e006dd8808b7`; refrozen the same day only
   to add each case's `review` record of the P5 personal-data checks, labels unchanged; amendment
   #1 relabels F014, sha256 `a8a6365ce2da19759f18c18dcea25e3bd8b8608ab525bb1152d9dc81ba96447b`), summary
   `specs/triage-agent-v2/cases-v2-summary.md`. Composition kept as written (PO, 2026-12-06,
   "Dejarlo así"): 8 complaints, 8 NCRs, 16 audit findings. The dataset v2 file of Change 3 is
   built from this file by code; a key test checks the hash.
5. ~~Interfaces, key tests, reference implementation, mutation sweep, oracle~~ (2026-12-06;
   reference clone full suite 6136 passed after the critique fixes; sweep record in *Key tests*).
6. ~~Stories S1/S2 recorded live~~ (PO's OK 2026-12-06, "Sí, graba"; about $0.07; digests in
   *Change* 9; re-recorded for amendments #1 and #2, same day, the PO's OK each time).
7. ~~Codex spec critique~~ round 1 done (11 findings; verdicts in
   `logs/critique/sc-triage-agent-v2-verdicts.md`; PO decisions 2026-12-06: DATA-4 clarified,
   PD9 gate, audit flags reported only). After the fixes: oracle updated by Codex (round 2), new
   full mutation sweep (no gap left), key test digests updated. Rule and requirement critique
   (TRI-1, the DATA-4 clarification, PD9) done 2026-12-06 (`logs/critique/rc-triage-agent-v2.md`:
   2 findings, both accepted — DATA-4 worded per record; PD9 scoped to live calls, with the SOP
   change committed).
8. ~~PO approval~~ (2026-12-06, "Sí, apruebo"); then the TRI-1 row into `DOMAIN_MODEL.md` §10.7 and the DATA-4 clarification,
   `Status: APPROVED`, commit.

## Amendments
1. **#1 (2026-12-06, PO business-rule change before any fresh-v2 eval: contained serious events
   at least medium, PD10).** Not a `/review` finding: the PO approved the floor while the SOP §6
   change was written ("Sí, apruebo la enmienda"), and this spec follows it so the agent and the
   SOP state the same rule. What changes:
   - Prompt v2 refrozen (*Prompt v2*): the risk-class paragraph adds the PD10 raise; nothing else
     in the prompt changes. The pinned sha256 in `capa/prompt_history.toml` and
     `capa/agents.toml` (*Change* 9) is the new one.
   - *Change* 5: `risk_class_v2` gains `contained_serious`; the validator passes
     `exposure == "contained" and potential_severity >= 4`.
   - Fresh cases: only F014 (NCR, contained, potential severity 4, occurrence 2) falls under the
     floor; its label goes from `low` to `medium`, its outcome stays `correction_only` (the
     least action accepted at medium for a single, fully held event). Composition now high 11,
     medium 11, low 10; every source still has a high, a medium and a low case. The regression
     part is unchanged (every regression label is `released`).
   - Key tests: `test_triage_v2_output_rules.py` (the 4-argument `risk_class_v2`, a floor table,
     a non-bool `contained_serious`, valid and refused contained answers at the floor's edges:
     potential severity 3 vs 4, 5);
     `test_triage_v2_dataset.py` (the fresh sha256, the class counts, and the NCR-without-medium
     edge, which now also replaces F014 by a low-labelled copy that stays the NCR injection, with
     a control that keeps F012 and loads); `test_prompt_history.py` (the prompt sha256);
     `test_triage_v2_oracles.py` (Codex round 3 from this text). Digests in *Key tests*.
   - Stories S1 and S2 re-recorded against the new prompt (a stale prompt sha256 is refused by
     `ui/stories.py`); digests in *Change* 9.
   - The executor copies the changed files byte for byte (the four key tests, the prompt, the
     fresh file, the two stories) and updates the two pinned sha256 values, in one commit.
2. **#2 (2026-12-06, read-only Codex critique of spec `specs/2026-12-06-sop-risk-rules.md`, round
   2, finding 3; PO's OK "Sí, enmienda #2").** The prompt's `repeat_finding` paragraph said "at
   any date", broader than PD8 and *Change* 6 (`repeat_not_cited`: the cited audit finding must
   be received before the event). It now says the earlier finding is received on a day before
   this event, at any earlier date, and that a finding received the same day or later is not a
   repeat. No rule, code or label changes: the validator already refused such an answer, and no
   fresh case holds an audit finding received on or after its event's day (checked 2026-12-06),
   so the labels stand. Prompt refrozen (*Prompt v2*); `test_prompt_history.py` gets the new
   sha256; the stories S1 and S2 are re-recorded against it (digests in *Change* 9). The executor
   copies the prompt, the key test and the two stories, and updates the two pinned sha256 values,
   in one commit.

## Out of scope
- Wiring any live agent call into the UI (spec 3b-2; it waits for the SOP §6 change, PD9).
- `trend_signal` events (PD1).
- Storing the triage severity and occurrence on the event (open-work list *Triage records its severity
  and occurrence*): a state-machine change.
- Duplicate link checks in the state machine (open-work list).
- Languages other than English (PD3).
- Scoring the containment proposal (reported only, as in v1).
- Any change to the v1 builder, the v1 key tests, the state machine, signatures or the MAUDE
  mapping.
