# Streamlit UI, part 2: the three agents live on stored records

Date: 2026-12-08 · Status: DONE (merged `--ff-only` at ac07b71 after PO acceptance, chat,
2026-12-09, "Sí, fusiona"; approved 2026-12-08, "Sí, apruebo", with the named
weakenings of Change 6 and Change 7 and DOMAIN_MODEL §10.11 shown in full; critique done; spec `triage-record` merged into `main`
at `59caace`, status `6ce6979`, and every place that depended on it re-checked, *Before approval*
1)
Critique: done (Codex, read-only, 2026-12-08, with key tests, reference implementation, hand
mutations and the LIVE-1 / LIVE-2 text; 24 findings, of which 4 repeat another: 13 accepted, 1
partly, 4 rejected, 2 "none", 1 agreement, 3 repeats; `logs/critique/agents-in-ui/sc-r1.md`,
verdicts in *Critique*). One round (Medium: round cap 2); no second round needed: every accepted
finding is fixed in the key tests or the text and checked on the reference.

## Critique (Codex, 2026-12-08)
Numbered question.finding in the order of `logs/critique/agents-in-ui/sc-r1.md`.
- *1.1 — criterion 1 passes on BASE, so it does not exercise the change.* **Rejected:**
  criterion 1 is the harness gate (the whole suite, ruff, secrets) that every spec carries; the
  change is exercised by criteria 2–4, 6 and 7, all failing on BASE.
- *1.2 — `review_input` is not in the "builders change nothing" test.* **Accepted:** the test now
  builds a CAPA at `CLOSURE_REVIEW` and calls `review_input` too.
- *1.3 / 3.4 — RCA is never confirmed or called; only the triage proposal is shown in the app.*
  **Accepted:** the gate's one-call test runs for all three agents (with an RCA answer citing only
  ids of the built view), and a new app test confirms the RCA and the review agent and checks
  the call, the trail entry, the "a person decides" line, the provenance, every line of the
  answer report and the exact input.
- *2.1 / 6.1 — the key tests and the reference had the review cost 0.12; the spec says 0.13.*
  **Accepted:** an error of the first draft; tests and reference now 0.13.
- *2.2 — a confirmation left usable after a rejected answer passes.* **Accepted:** the rejected
  cases now use the confirmation again and require `confirmation_used`.
- *2.3 — a stale check only for triage passes.* **Accepted:** new test: an RCA confirmation
  after the investigation draft changed, and a review confirmation after the CAPA was cancelled,
  both refused `confirmation_stale` with no call.
- *2.4 — a builder taking the first signed revision instead of the latest passes.* **Accepted:**
  new test: a CAPA that failed effectiveness and was signed again; the CAPA file carries
  revision 2 (content, approval date) of the four reworked sections and revision 1 of the other
  two, and another CAPA's RCA history carries the second root cause.
- *2.5 — a confirmation carries no store identity.* **Rejected:** `call` loads the store at the
  path the app gives it and refuses unless the record's state and the sha256 of the rebuilt input
  equal the confirmation's; a token used against another store with the same record sends
  exactly the input the person confirmed, at the cost shown. The app opens one store per process.
- *3.1 — `max_retries=0` is not in these key tests.* **Partly accepted:** P3 now names the
  existing check, `tests/product/test_triage_untrusted_input.py`, which this spec leaves
  unchanged; no new test.
- *3.2 — failed and rejected runs check only the input hash.* **Accepted:** the proposal,
  rejected and failed entries now must hold the exact payload; the one-call test also checks the
  payload the backend received.
- *3.3 — "no ceiling" is tested with two calls only.* **Accepted:** new test, 25 confirmations,
  25 calls, 25 trail entries.
- *4.1 / 4.2 — `ui/live_calls.py` and `capa/agent_inputs.py` should be High.* **Rejected:** the
  PO set every module to Medium (P10, chat, 2026-12-08) knowing that `ui/live_calls.py` is the
  spending gate; one wrong call costs about 0.05–0.15 USD, the account limit bounds the total,
  and every rule of the gate has a key test and a hand mutation. The PO kept Medium (chat,
  2026-12-08, "Sí, medio").
- *5.1 — the survivor verdict.* none (Codex agrees it is equivalent).
- *6.2 — LIVE-1 lets a UI click stand in for the PO's chat OK required of agents.* **Accepted:**
  LIVE-1 now says it is the product's gate for a person using the UI, and that an agent still
  needs the PO's chat OK for every real call.
- *6.3 — LIVE-2 says "only from stored records", but fixed demo constants are added.*
  **Accepted:** LIVE-2 now adds "the fixed demo constants and the values derived from those
  records that the building spec names".
- *6.4 — "higher id first" is unclear across `CAPA-…` and `QE-…`.* **Accepted:** P6 now says
  compared as text (what the reference does; `QE-…` first).
- *6.5 / 9.1 — Change 7 is a weakening: the floors are no longer checked in the process that ran
  the earlier tests.* **Accepted:** Change 7 is now a named weakening, approved with the spec;
  proposed backlog item to find the cause.
- *7.1 — `secrets` and `threading` were allowed in every `ui/` module.* **Accepted:** only
  `ui/live_calls.py` may import them.
- *8.1 — untrusted text as markup or instructions.* none.
- *9.2 — the diagnosis of Change 7.* Codex agrees: the fragility is on `main`.

## Problem
Spec 3b-1 (`specs/2026-12-04-streamlit-ui.md`, D4) shows the agents only as answers recorded once
for two prepared stories. An event typed by a person is walked without any agent: no code turns
a stored event or CAPA into the input an agent was evaluated on, the UI cannot call an agent, and
a real call costs money, so it must never happen by accident. The PO wants the agents working
live on text a person types ("one of the highlights of the project", the open-work list → *Live agents
block*).

## Why now
- What this unblocks or solves now: step 3, the last step, of the *Live agents block*
  (the open-work list), after triage agent v2, the SOP risk rules and the triage record (all done). It
  closes the 3b-1 split (D4).
- What happens if it is not done: the agents stay visible only as recorded answers to two
  fictitious stories; the eval-accepted agents are never used on a person's own event, which is
  the point of the project.

## Decisions (all decided by the PO in chat on 2026-12-08, one at a time)
Each proposal says what Claude recommended and why, and the main alternative. Decided ones say
so, with the PO's words. Details fixed after the decisions (selection order, exact sources of
each field) are Claude's, checked against the reference implementation and story S1 (*Spec-time
findings*); they are marked *(fixed at spec time)*.

- **P1 — No live switch: the per-call confirmation is the protection.**
  *(decided: PO, chat, 2026-12-08, "sí, quítalo"; this replaces the "live agent switch, off by
  default" of the open-work list → *Live agents block* step 3 and of 3b-1 D4)* There is no switch,
  neither in the sidebar nor as a start option: the "Ask the <agent> agent" button (P2) appears
  on every record in its agent's state. A real call still needs two clicks ("Ask", which calls
  nothing, then "Confirm", one call; P2); the PO's spending limit on the Anthropic account is
  the outer net (P3). When the app's environment has no `ANTHROPIC_API_KEY`, or an empty one
  (checked for presence only, never read into the page, printed or written), the button is
  replaced by the line "Live agents not available: no API key" and nothing can be called.
  Showing a page never calls an agent and never builds a network client; the module that reaches
  the network is imported only when a confirmed call makes its backend (C1).
  *Why (PO):* a switch adds a step and protects nothing the confirmation does not; the
  confirmation is the explicit OK per paid action (CLAUDE.md → Hard limits → Spending).
  *Not chosen:* a sidebar switch off by default; a start option `scripts/run_ui --live` plus the
  switch (Claude's first recommendation, "two keys").

- **P2 — A confirmation for every real call.** *(decided: PO, chat, 2026-12-08, "Sí, una por
  llamada")* In the agent's state (triage at `TRIAGE_REVIEW`, RCA at `INVESTIGATION`, review at
  `CLOSURE_REVIEW`), when the API key is present (P1), the record shows a button "Ask the triage
  agent", "Ask the RCA agent" or "Ask the review agent". Pressing it calls nothing: it builds the
  input (P5–P7), shows its size in characters and the estimated cost of one call (fixed per
  agent from the latest eval runs: triage 0.05, RCA 0.15, review 0.13 USD; *Spec-time findings*
  4) and two buttons, "Confirm: make one real call" and "Cancel". Only "Confirm" calls, once; the
  confirmation is used up by that call, whatever its result (a second call needs a new "Ask" and
  a new "Confirm"). A refused input (P5–P7) shows its code in words and offers no "Confirm".
  *Why:* CLAUDE.md → Hard limits → Spending wants an explicit OK for each paid action; in the UI
  the person's "Confirm" is that OK, one per call. *Alternative:* one confirmation per session
  (cheaper in clicks, but one click could then pay for many calls); not chosen.

- **P3 — No ceiling of calls in the app; the account's spending limit is the outer net.**
  *(decided: PO, chat, 2026-12-08, "sí, tengo un límite ya. Yo no pondría ningún límite más")*
  The app counts no calls and has no maximum. Against a fault in this code (one "Confirm" making
  several calls, a page rerun repeating a call, a retry loop), the protection is (a) the
  one-use confirmation of P2, checked by the key tests of `ui/live_calls.py` (exactly one
  backend call per confirmation, also from two threads at once; `AnthropicBackend` is built with
  `make_client()`, whose client has `max_retries=0`, so no automatic retry, checked by the
  existing `tests/product/test_triage_untrusted_input.py`, unchanged here), and (b) the spending
  limit the PO has already set on the Anthropic account, which holds even if this code fails
  entirely (*Outside git*). *Not chosen:* a ceiling of 10 calls per app run,
  `CAPA_LIVE_MAX_CALLS` (Claude's first recommendation; it needs a restart to go on, and repeats
  what the account limit does).

- **P4 — A live answer is written into the audit trail of the live record.** *(decided: PO,
  chat, 2026-12-08, "Sí, guardarla")* Unlike a recorded answer (3b-1 C2), a live answer is the
  model's answer to this record's own stored data, so it is recorded as the agent entry point
  already does (`capa/agent_runner.py`, `AgentRunner`): one trail entry per run that reached the
  backend — `agent_proposal` with its exact input and output, `agent_output_rejected` with the
  raw answer, `agent_run_failed` with the input (CA-r) — and the store is saved after the call,
  also after a failed one. The record shows the latest `agent_proposal` of that agent for that
  record in the record's current state, read from the trail, with its provenance (agent, model
  id, prompt version, timestamp) and the line "Agent proposal: a person decides (SOP-CAPA-001
  §13.3)." The panel has no button that fires, signs or saves anything; the person still types
  and signs their own decision. On a story record both panels may appear: "Recorded agent answer"
  (3b-1) and "Live agent proposal" (this spec), each named. *Why:* SOP §13.4 and §14 keep agent
  outputs as quality records; the trail entry is the record. *Not chosen:* show the answer
  without writing it (loses the record, and breaks CA-r for live runs).

- **P5 — Triage input from the store.** *(decided: PO, chat, 2026-12-08, "Sí, todos")* For an
  event in `TRIAGE_REVIEW` whose source is one of the four triaged sources (a `trend_signal`
  shows "The triage agent does not assess trend signals." and no button, TRI-1), the input is
  `capa.triage.build_typed_triage_input(record, context)` (the evaluated typed-event form,
  unchanged) with a context built from the store:
  - *similar events:* every other event in the store whose `received_on` is on or before this
    event's (any source, any state, inside the 365-day window or not), newest first and, on the
    same day, the higher event id first *(fixed at spec time)*, at most 50 (`MAX_SIMILAR`);
    `summary` = the event's product, `": "`, its description, the whole text cut to 300
    characters (`SUMMARY_CHARS`; the dataset's summaries are one or two sentences) *(the cut of
    the whole text fixed at spec time)*; `in_window` is marked by the existing builder;
  - *open CAPAs:* every CAPA not `CLOSED` or `CANCELLED`, in the order they were opened;
    `opened_at` = the date (UTC) of its `capa_created` trail entry (written at the same moment as
    the triage that opened it) *(fixed at spec time)*, `risk_class` = the CAPA's, `problem` = the
    `statement` of the current revision of its problem-and-risk section when that is a non-blank
    text, else its first event's description, cut to 300 characters.
  *Why:* the agent can only cite what the system holds (its validator refuses an unknown
  citation); the cuts keep the cost of a call near the eval's (*Spec-time findings* 4). *Not
  chosen:* only events of the same product (cheaper, but the agent then cannot see a similar
  failure in another product, which the SOP's occurrence rule allows it to count).

- **P6 — RCA input from the store.** *(decided: PO, chat, 2026-12-08, "sí, déjalo así. Apunta
  que hay que revisar este sistema, no lo tengo muy claro. Por ahora está bien"; the simple
  version below)* For a CAPA in `INVESTIGATION`, an investigation view of schema 1 built from the
  stored CAPA, then checked by `capa.rca.parse_rca_view` and passed to `build_rca_input` (both
  unchanged):
  - `company` = the demo company (P8); `product` = the first event's product; `risk_class`,
    `owner`, `qam` = the CAPA's; `nonconformity` = `"potential"` when the first event is a
    `trend_signal`, else `"detected"` (the mapping of the RCA dataset);
  - `events` = the CAPA's events (id, source, received on, description; today a CAPA holds only
    the event that opened it);
  - `problem_statement` = the `statement` of the latest signed revision of the problem-and-risk
    section;
  - `containment` = from the latest signed revision of the containment section, one text per
    action, in order: its description, then one space and its result when the result is a
    non-blank text (the form of S1's hand-written view); with no action, the "none needed" reason
    as the only text;
  - `draft_causes` = the texts of the current investigation revision's root causes, potential
    causes and hypotheses, in that order, skipping blank texts, as `DC1`… with source `author`, at
    most 10 (`capa.rca.MAX_DRAFT_CAUSES`); when there are more, the confirmation says "10 of <N>
    causes were sent to the agent" (Change 3); *known loss:* the store does not record who gave
    a cause, so a contributor's cause is sent as `author`, and cause statements written nowhere in
    the investigation draft (S1's DC1 and DC2) are not sent;
  - `history` = the other CAPAs of the store, in any state (kind `capa`, date = the date of its
    `capa_created` entry, product = its first event's product, problem as in P5, cause = the
    first non-blank root cause text of its latest signed investigation revision, cut to 300
    characters, or `null`), and the complaint events of the store not linked to this CAPA (kind
    `complaint`, date = received on, the product, problem = the description cut to 300
    characters, cause `null`), all together newest first and, on the same date, the higher id compared as text (so `QE-…` before
    `CAPA-…`; within a kind the four-digit numbers make text order the number order)
    first, at most 15 (`capa.rca.MAX_HISTORY`), read from the store at the moment of the call (so
    new CAPAs are included as they are added). The app does not judge which entries are similar
    (no product matching, no text search): the agent reads them and judges.
  A view that `parse_rca_view` refuses (a text over 4000 characters, e.g. a containment action
  whose description and result together are longer; too large; too many events) is refused with
  `bad_view` and the parser's code, and never sent.
  *Why:* every field comes from what a person wrote and signed in this CAPA or in earlier ones;
  nothing is invented; in a demo store there are fewer than 15 other records, so the agent sees
  them all. *Not chosen:* no history (the agent loses the "seen before" basis of SOP §7.5.2);
  same-product entries first (exact text match on the product field, fragile, and useless below
  15 records); an agent that searches the store itself (a new tool: an agent change with its
  own eval). *To review later (PO):* how the history is chosen once a store holds more than 15
  records — proposed backlog item at close (*Out of scope*).

- **P7 — Review input (the CAPA file) from the store.** *(decided: PO, chat, 2026-12-08, "Sí,
  con avisos")* For a CAPA in `CLOSURE_REVIEW`, a CAPA file of schema 1 built from the stored
  CAPA, checked by `capa.capa_file.parse_capa_file` and passed to `capa.review.build_review_input`
  (both unchanged):
  - company and product as in P6; `state` `"CLOSURE_REVIEW"`; `opened_on` = the date of the
    CAPA's `capa_created` entry; `owner`, `qam`, `risk_class` = the CAPA's;
  - `people` = the demo users `U01`–`U04` (not the viewer `U05`, whose role the file does not
    allow), with their role and the title S1's hand-written file gives them (a fixed table,
    `DEMO_PEOPLE`; the form of S1);
  - `events` as in P6, with `complaint_record`, `mdr_record`, `nc_record` = `null` (the store
    holds none);
  - `sections` = for each section its current revision: `revision` = its number, `author` = the
    signer of its `authored` signature, `approver` and `approved_on` = the signer and the date
    (UTC) of its first `approved` signature (all three `null` for an unsigned revision), and its
    content as stored *(fixed at spec time)*;
  - `extensions` = `[]` and `communication` = `null` (not stored yet);
  - the **triage block** from the opening event's signed triage (spec `triage-record`, merged):
    `severity` = the stored counted severity (`StateMachine.triage_scores[<event id>]
    .counted_severity`, not the potential severity), `occurrence` = the stored occurrence,
    `risk_class` and `rationale` = the parameters of its `triage_open_capa` trail entry,
    `decision` `"capa"`, `signed_by` = the signer of that entry's signature, `signed_on` = the date
    (UTC) of that entry, `containment_decision` = `null`.
  A CAPA whose opening triage was signed under rev 0.13 (rules `"0.13"`, no scores, RISK-2) is
  refused with `no_triage_scores`: the CAPA file needs both scores, and only old demo stores hold
  such CAPAs. A file that `parse_capa_file` refuses (e.g. a containment action owned by the viewer
  `U05`, who is a demo user but not a person of the file) is refused with `bad_capa_file` and the
  parser's code, and never sent. *Consequence to accept:* with the three records `null`, the
  review agent will rightly list the gaps their absence makes (e.g. a missing MDR decision); that
  is the store's real state, not an agent error. The review panel says so in a fixed line: "The
  CAPA file sent to the agent has no complaint, MDR or NC record numbers: the system does not
  store them yet." *Not chosen:* no review agent until the store holds those records (their own
  spec). *Not chosen either:* fill the triage block from the problem-and-risk section's scores
  when no triage scores exist (keeps old stores working, but sends the section's scores as the
  triage's).

- **P8 — One demo company.** *(decided: PO, chat, 2026-12-08, "Sí, una empresa")* The stored
  event has a product but no company, and the RCA view and the CAPA file require one. A constant
  `DEMO_COMPANY = "Calder Infusion Systems (fictitious)"` (the stories' company, 3b-1 C3) is used
  for every record. *Why:* the demo is one manufacturer's quality system; no form field is added.
  *Not chosen:* a company field in the new-event form (a change to the event details schema and
  to every story).

- **P9 — The MAUDE source in the RCA and review datasets.** *(decided: PO, chat, 2026-12-08,
  "sí, déjalo así y apúntalo en el backlog": allowed with the notice; the eval goes to the
  backlog)* The backlog says the RCA and review datasets "already cover every source"; checked
  on 2026-12-08 they hold events of source `complaint`, `ncr`, `audit_finding` and
  `trend_signal`, but **no `maude_report`** (`evals/rca/cases-v1.jsonl`,
  `evals/review/cases-v1.jsonl`). The RCA and review agents are allowed on such CAPAs anyway,
  since the input schema is the same and a MAUDE-based CAPA carries the same fields; the RCA and
  review panels of a CAPA with a `maude_report` event show the fixed line "This agent was not
  evaluated on CAPAs opened from a MAUDE report." *Not chosen:* refuse the RCA and review agents
  on such a CAPA until a dataset covers it. *Cost of that eval, estimated 2026-12-08* (last runs,
  2026-12-07: RCA 18 calls 2.63 USD, review 29 calls 3.70 USD): about 4 MAUDE-based cases per
  dataset, both evals rerun, about 8 USD (about 15 with one repeat), and about 2–3 days (a High
  dataset spec; `evals/rca_dataset.py` today accepts a `detected` case only from a complaint or
  NCR) — proposed backlog item at close.

- **P10 — Risk classes: everything Medium.** *(decided: PO, chat, 2026-12-08, "sí, todo
  medio")* The spending gate lives in one small module, `ui/live_calls.py` (no call without an
  API key and that call's one-use confirmation), so its rule has its own key tests, but it is
  classed **Medium**: a call it wrongly lets through is stopped later by the spending limit on
  the PO's Anthropic account (P3), so the harm is bounded. The input builders
  (`capa/agent_inputs.py`) are **Medium**: a wrong input gives a worse proposal that a person
  reads before signing their own decision, and `parse_rca_view` / `parse_capa_file` refuse any
  malformed input before it is sent. Known limit of that reasoning: the agents' validators check
  the output against the built input, not against the store, so a field put in the wrong place,
  or a similar event left out of the triage context (a lower proposed occurrence), is caught only
  by the key tests (field by field, the selection rules at their edges) and by the person
  reading the input (C4). `ui/app.py` stays Medium (3b-1 D7). Spec class Medium, `/review`
  round cap 2. *Not chosen:* the spending gate High (oracle, mutation sweep, round cap 3;
  Claude's first recommendation, about a day more), or the builders High.

- **P11 — The small live check.** *(decided: PO, chat, 2026-12-08, "Sí, las dos"; each run of
  it still needs the PO's OK in chat at the time)* Before `/review`, Claude makes, with the PO's
  OK in chat, three real calls through the branch's code path (`ui.live_calls.prepare` and
  `call`, not the browser) on a new demo store: a typed complaint → triage; story S1 walked to
  `INVESTIGATION` → RCA; S1 walked to `CLOSURE_REVIEW` → review. About 0.33 USD. Each answer
  must pass its validators, appear in the trail as `agent_proposal`, and survive a reload of the
  store. The PO's browser acceptance makes its own calls (about 0.33 USD more). *Why:* the tests
  use the fake backend only (CLAUDE.md → *No real API calls in `scripts/check`*); one real pass
  shows the real backend, schemas and key are wired. *Alternative:* the PO's browser acceptance
  alone (no evidence before `/review`).

Claude's choices, open at approval:
- **C1 — the network module is imported only when a confirmed call makes its backend.**
  `ui/live_calls.py` imports `backends.anthropic_backend` only inside its function
  `make_backend`, which `call` uses after every check has passed; no other `ui/` module imports
  `backends` or `anthropic`. The tests replace `ui.live_calls.make_backend` with a factory of
  `capa.fake_agent.FakeBackend`.
- **C2 — one entry point.** Every call goes through `AgentRunner.run_agent` with the pinned
  configs (`load_pinned_agent_configs`), the agent's output validator and its context validator,
  exactly as the eval runners do (`evals/run_triage_eval_v2.py`, `run_rca_eval.py`,
  `run_review_eval.py`), and the backend gets the same output schemas they give it. No new
  prompt, schema, model id or tool: no agent changes, so no eval rerun (CLAUDE.md → *Product
  rules*).
- **C3 — the live proposal is shown in words like a recorded answer**: every field of the output
  through `ui.labels.answer_report` (e.g. "Potential severity: 5", "Exposure: released"), the
  triage v2 fields included (the backlog's "new triage fields shown"), with the existing text
  rule. Once the QAM has signed, the event page already shows the QAM's own signed scores (spec
  `triage-record`, *Change* 4, merged); this spec adds no copy button (*Out of scope*).
- **C4 — "What the agent received"** *(accepted: PO, chat, 2026-12-08, "Sí, las dos")*. Under each
  live proposal, a collapsed section shows the exact input text of that run, read from its trail
  entry (`params` `input`), with `st.code` (text rule). The person who signs can see what the
  agent had in front of it: the cut texts, the similar events sent, the empty record numbers
  (P5–P7). It changes nothing.

## Requirement IDs
LIVE-1 and LIVE-2 are written into `DOMAIN_MODEL.md` as the new subsection *10.11 Live agent
calls from the UI (project rules; not from a standard)* (working tree; committed with the
approval, *Before approval* 3). Text as written there:

| ID | Source | Requirement |
|---|---|---|
| LIVE-1 | CLAUDE.md → Hard limits → Spending; SOP §13.1; PO, chat, 2026-12-08 (P1–P3) | A real agent call from the UI happens only after a person asked for it on a record in that agent's state and then confirmed that one call; asking calls nothing. One confirmation makes at most one call, even when it is pressed twice, from two places at once, or after a failed call, and a confirmation whose record changed state or whose input changed since it was asked for is refused without a call. Without an API key nothing can be asked. Showing a page makes no call and builds no network client. The UI sets no ceiling of its own on the number of calls; the spending limit of the API account is the outer limit (PO, chat, 2026-12-08). This is the product's gate for a person using the UI; an agent (Claude, Codex) still makes no real call without the PO's chat OK for that call (CLAUDE.md → Hard limits → Spending). |
| LIVE-2 | SOP §13.5, §13.6, §14.1 | The input of a live call is built only from the stored records (the record's own data and the store's other records), plus the fixed demo constants and the values derived from those records that the building spec names, in the exact input form the agent was evaluated on, and is checked by that form's own parser before it is sent; an input that does not fit is refused with a code and nothing is sent. Every call that reached the agent leaves one agent entry on that record's audit trail (proposal, rejected answer or failed run, with the exact input), kept by the store, and the person sees the exact input next to the proposal. |

## Requirements
| ID | Part covered here | Verified by (criterion #) |
|----|-------------------|---------------------------|
| LIVE-1 | One confirmation per call, one use, no API key → no call, no call on render, lazy network import | 2, 4, 6 |
| LIVE-2 | The three builders, their refusals, the trail entry per run, the input shown | 3, 4, 5 |
| CA-a, TRI-1 | Live triage proposal on a typed event, shown with its v2 fields, never deciding; no triage agent on a trend signal | 3, 4, 5 |
| RCA-1 | Live RCA proposal from the stored investigation view | 3, 4, 5 |
| REV-1 | Live review proposal from the stored CAPA file | 3, 4, 5 |
| CA-r, FDA-11 | One agent trail entry per run, with model id, prompt version and hash, saved and replayed | 2, 4, 5 |
| DATA-13 | Agent output (model text, partly from untrusted input) shown only as text | 4 |
| RISK-1, RISK-2 | The stored triage scores read into the CAPA file triage block; a rev 0.13 triage refused | 3 |

## Change
1. **`capa/agent_inputs.py`** (new, no Streamlit import):
   - Constants: `DEMO_COMPANY = "Calder Infusion Systems (fictitious)"` (P8); `SUMMARY_CHARS =
     300`; `MAX_SIMILAR = 50`; `DEMO_PEOPLE` (P7, the four people of S1's file); and, imported
     from `capa.rca` (*Single source of truth*): `MAX_DRAFT_CAUSES`, `MAX_HISTORY`.
   - Imported, not copied, and used: `capa.triage.build_typed_triage_input`,
     `capa.rca.parse_rca_view`, `capa.rca.build_rca_input`, `capa.capa_file.parse_capa_file`,
     `capa.review.build_review_input` (each a module attribute of `capa.agent_inputs` with the
     same name, checked with `is`).
   - `class AgentInputError(ValueError)` with `code` and `detail` (default `""`). Codes:
     `missing_record` (no event or CAPA with that id), `wrong_state`, `source_not_triaged` (a
     `trend_signal`), `no_triage_scores`, `bad_view` (detail = the `RcaViewError` code),
     `bad_capa_file` (detail = the `CapaFileError` code). Checks run in that order.
   - `triage_input(machine, event_id) -> AgentInput` (P5), `rca_input(machine, capa_id) ->
     AgentInput` (P6), `review_input(machine, capa_id) -> AgentInput` (P7), and
     `draft_causes(machine, capa_id) -> list[str]` (the non-blank cause texts of P6, in order,
     all of them, before the cut to 10; the same refusals as `rca_input` for a missing record or a
     wrong state). Each reads the machine only and writes nothing. Any other error from the
     existing builders propagates unchanged (it means a store the machine would not write).
   - `rca_input` and `review_input` accept a CAPA with a `maude_report` event (P9).
2. **`ui/live_calls.py`** (new, no Streamlit import; Medium, P10):
   - `AGENT_STATES` = `{"triage": "TRIAGE_REVIEW", "rca": "INVESTIGATION", "review":
     "CLOSURE_REVIEW"}`; `BUILDERS` = the three builders of Change 1 by agent name; `VALIDATORS`
     = by agent name, the pair (output validator, context validator), the same objects the eval
     runners use: `(validate_triage_output_v2, check_triage_v2_against_input)`,
     `(validate_rca_output, check_rca_against_input)`, `(validate_review_output,
     check_review_against_input)`; `COST_ESTIMATE_USD` = `{"triage": "0.05", "rca": "0.15",
     "review": "0.13"}` (strings). All read-only mappings.
   - `class LiveCallError(Exception)` with `code` and `detail` (default `""`).
   - `key_present() -> bool`: `bool(os.environ.get("ANTHROPIC_API_KEY"))` (P1; the value is
     never returned, shown or stored).
   - `@dataclass(frozen=True) class Confirmation`: `agent`, `record_id`, `state`,
     `input_sha256`, `input_chars`, `token` (in this order).
   - `prepare(machine, agent, record_id) -> Confirmation`: refuses `no_api_key` when
     `key_present()` is false, then `unknown_agent` for a name outside `AGENT_STATES`, then the
     builder's `AgentInputError` code and detail (as `LiveCallError`); else builds the input,
     takes the payload exactly as the runner will send it (`canonical_json({"record": …,
     "data": …})`), and returns its sha256 (hex) and its length in characters, the record's
     state, and a new random token (`secrets`), which it adds to the open tokens. It makes no
     backend and writes nothing.
   - `call(path, clock, confirmation) -> Proposal`, in this order: refuses `no_api_key`; then,
     under a lock, removes the token from the open tokens, refusing `confirmation_used` if it is
     not there (used, or never made by `prepare`); then loads the store (as `ui.workflow.load`)
     and refuses `confirmation_stale` when the record is missing, its state differs from the
     confirmation's, the builder refuses, or the rebuilt payload's sha256 differs; then calls
     `make_backend()` once and makes one `AgentRunner.run_agent` call (pinned config, the
     agent's `VALIDATORS` pair, the machine's trail, `clock`); then saves the store, also when
     the run failed (its trail entry is kept), and returns the proposal or raises
     `LiveCallError(<the runner's code>)` (`backend_error`, `invalid_output`, `invalid_input`).
     A refusal before `make_backend()` writes nothing. A used token stays used whatever happens
     after its removal.
   - `make_backend()`: `from backends.anthropic_backend import AnthropicBackend, make_client`
     inside the function (C1), and returns `AnthropicBackend(make_client(), {"triage":
     schema_v2_as_dict(), "rca": rca_output_schema(), "review":
     review_output_schema(load_gap_catalogue())})`.
   - The open tokens live in the process (module state guarded by a `threading.Lock`), not in
     the browser session, so a confirmation cannot be used again from a second browser tab.
3. **`ui/app.py`:**
   - Sidebar: the line "Demo: simulated identity, fictitious data, no agent calls." becomes
     "Demo: simulated identity, fictitious data." followed by "Agent calls cost money: each one
     asks for confirmation." when `key_present()`, else "Live agents not available: no API key".
     No switch (P1).
   - *Live agent proposal* panel (subheader "Live agent proposal") on a record in an agent's
     state (`AGENT_STATES`), after the recorded-answer panel. For a `trend_signal` event: only
     "The triage agent does not assess trend signals." Else, in order: the P9 line (RCA and
     review, a CAPA with a `maude_report` event); the P7 line (review); without a key, "Live
     agents not available: no API key"; with a key, the button "Ask the triage agent" / "Ask the
     RCA agent" / "Ask the review agent" (key `ask-<record id>-<agent>`). A pressed "Ask" calls
     `prepare` and keeps the confirmation in the session; a refusal shows "Refused" and the
     code's words (`refusal_words`). While a confirmation is kept: the line "Input: <chars>
     characters. Estimated cost of one call: about <cost> USD."; for RCA, when
     `len(draft_causes(...))` is over 10, the line "10 of <N> causes were sent to the agent" (PO,
     chat, 2026-12-08); the buttons "Confirm: make one real call" (key
     `confirm-<record id>-<agent>`) and "Cancel" (key `cancel-<record id>-<agent>`). "Confirm"
     drops the kept confirmation, then calls `call(db_path(), utc_now, confirmation)`; "Cancel"
     drops it. Then the latest `agent_proposal` entry of that agent for that record whose
     `before_state` is the record's state (P4): the caption "Agent proposal: a person decides
     (SOP-CAPA-001 §13.3).", the line "<agent> <model id> <prompt version> <timestamp>", the
     output through `answer_report` (C3), and an expander "What the agent received" with
     `st.code` of its `input` (C4).
   - Only a click calls (3b-1 "Only a click acts" extended): `prepare` only inside a pressed
     "Ask", `call` only inside a pressed "Confirm".
   - The text rule (DATA-13 (b)) unchanged: agent output only through `st.text`, `st.dataframe`,
     `st.json`, `st.code`; every label literal.
4. **`ui/labels.py`:** `CODE_WORDS` gains plain words, without `_`, for `wrong_state`,
   `source_not_triaged`, `no_triage_scores`, `bad_view`, `bad_capa_file`, `unknown_agent`,
   `no_api_key`, `confirmation_used`, `confirmation_stale`, `invalid_input`, `backend_error`,
   `invalid_output` (`missing_record` already has words). The words for `no_triage_scores` are
   checked through the app (`test_ui_live.py`); the others only for existing and being plain.
5. **`scripts/run_ui`:** unchanged (P1: no start option).
6. **Key-test change (a named weakening).** The 3b-1 key test `tests/product/test_ui_text_rule.py`
   forbids any `backends` / `anthropic` import under `ui/` (3b-1 C1). It is replaced by the copy
   in *Key tests*, which allows exactly one: `from backends.anthropic_backend import …` inside the
   function `make_backend` of `ui/live_calls.py`, and requires that it exists once; every other
   network import stays refused, and `ui/live_calls.py` alone may also import `secrets` and `threading`. **This is a
   named weakening of a check** (HARNESS.md → *Spec loop* step 2): the PO approves it with the
   spec. Every app test keeps refusing network connections.
7. **Generator health in a fresh interpreter (a named weakening).** `test_generator_health` in
   `tests/product/test_state_machine_properties.py` (spec `state-machine-invariants`) gives a
   result that depends on which tests ran before it in the same process (*Spec-time findings* 5).
   It is replaced by the copy in *Key tests*, which differs from `main` only in that the test
   re-runs itself in a fresh `python -m pytest` process (marked by the environment variable
   `CAPA_GENERATOR_HEALTH_CHILD=1`) and passes only if that process passes; settings, seed and the
   four floors are unchanged (PO, chat, 2026-12-08). **This is a named weakening of a check**
   (Codex critique 6.5): the floors are no longer checked in the process that ran the earlier
   tests; the PO approves it with the spec. The backlog item *Generator health depends on earlier
   tests* (proposed at close) looks for the cause in the interpreter, so the check can run in
   process again.
8. **Key tests:** copy the files of *Key tests* byte for byte to their targets.
9. No change to agents, prompts, schemas, configs, eval sets, the state machine, the store or the
   trail.

## Agent card
none — no agent, prompt, model id, output schema or tool changes (C2). The agents' inputs are
new builders over the evaluated schemas (P5–P7; P9 for the one source the RCA and review
datasets lack).

## Risk class
- `ui/live_calls.py` — Medium — the only gate between a click and a paid call; a call it wrongly
  lets through is bounded by the Anthropic account's spending limit (P3, P10).
- `capa/agent_inputs.py` — Medium — the parsers refuse malformed inputs; a wrong mapping gives a
  poorer proposal that a person reads before deciding, and the input is shown (C4, P10).
- `ui/app.py` — Medium — as in 3b-1 D7; the click-only rule and the text rule have key tests.
- `ui/labels.py` — Low — words, checked by the key tests of this spec and the existing label test.
Spec class: Medium · `/review` round cap: 2 (P10).

## Key tests
Six files, target `tests/product/`. Cases on the reference implementation: 21, 3, 20, 11, 5 and 3
(BASE's `test_ui_text_rule.py`: 4; the replacement keeps all four and adds one;
`test_state_machine_properties.py`: the same 3 as on BASE).

| File | Target in tests/ | Rule it guards (req. IDs) | Criterion # | sha256 |
|------|------------------|---------------------------|-------------|--------|
| `test_agent_inputs.py` | `tests/product/test_agent_inputs.py` | the three builders and `draft_causes` on stored records: every field from its own place, the selection and order rules, the cuts at 300 characters and at 50 / 15 / 10 items on both edges, later entries, the latest signed revisions of a reworked CAPA, each refusal code, nothing written by any of the three builders, the evaluated builders, parsers and limits imported (`is`) (LIVE-2, TRI-1, RCA-1, REV-1, RISK-1, RISK-2) | 3 | `8b49a1d507cbc8ca4793b27efefd031caba3d90d81d5739fc4e344213a48e2c3` |
| `test_agent_inputs_s1.py` | `tests/product/test_agent_inputs_s1.py` | story S1 walked in a new store through `ui.workflow` (prepared drafts, triage signed on 2026-12-07 with the scores and rationale of S1's hand-written triage block, RISK-2), no API call: each builder's input equals, field by field, the input of S1's recorded answer (`demo/stories/S1.json` → `answers.<agent>.input`, the exact payload sent) in every field that comes from the case itself; S1's recorded review answer passes the review agent's context check on the built file. Not compared, each named in the test with its reason: triage `similar_events` and `open_capas` (invented in S1); RCA `history` (invented) and `draft_causes` (P6 known loss); review `communication`, the three record numbers of each event and the triage `containment_decision` (not stored, P7), and the dates set by the walk's clock (`opened_on`, `signed_on`, `approved_on`, each checked against the clock instead) (PO, chat, 2026-12-08; LIVE-2, RCA-1, REV-1, RISK-1) | 3 | `2e1cb14a49ea29373b960ff78a828049e597739f402c380fb638729c89dcae41` |
| `test_live_calls_gate.py` | `tests/product/test_live_calls_gate.py` | `prepare` and `call` with `make_backend` replaced by a counting fake: no backend made and no call without a key (at ask and at call time), for an unknown agent, a used, forged or stale (state changed, input changed; triage, RCA and review) confirmation; exactly one call per confirmation for each of the three agents, with the exact payload sent and stored, also when used twice, from two threads at once, or after a failed run or a rejected answer; one confirmation leaves another usable; 25 calls in a row, no ceiling; each run's trail entry saved (proposal, rejected answer, failed run) with the confirmation's input hash, pinned provenance and a verified chain; the validators, states, costs and the real `make_backend`'s schemas by agent (LIVE-1, LIVE-2, CA-r, FDA-11) | 2 | `6cecfd8a41221dcccbb5cdd1823ca7f6ccf9a44e57d4a84486b308b17827bd19` |
| `test_ui_live.py` | `tests/product/test_ui_live.py` | the running app (AppTest) with every connection refused and `make_backend` replaced: no switch; without a key the "not available" line on every page and no "Ask", and the network modules never imported; with a key "Ask" calls nothing, "Cancel" calls nothing, "Confirm" calls once, the proposal of each of the three agents appears with its provenance, its words (every line of the answer report), the line "a person decides" and the exact input, hostile model text only as text, no further call on rerender; a refused ask shows its words and no "Confirm"; no triage agent on a trend signal; the 10-of-N line at 10 / 11 causes; the P7 and P9 lines; every new code has words (LIVE-1, LIVE-2, CA-a, CA-r, DATA-13, TRI-1, RCA-1, REV-1) | 4 | `72c3059677c163740d3e15547e66a2e272d4c5374f00e961b0e4e980a955c3fd` |
| `test_ui_text_rule.py` | same (replaces streamlit-ui's copy, Change 6) | as 3b-1, with the single allowed lazy import, which must exist once, and `secrets` / `threading` allowed in `ui/live_calls.py` only; a self-test of the import check on ten refused forms (DATA-13, CA-a, LIVE-1) | 4 | `a04053220a3e30e421950ccb826f07f63707512451836b6d04fd4248e1305e3a` |
| `test_state_machine_properties.py` | same (replaces state-machine-invariants' copy, Change 7) | as on `main`; `test_generator_health` checks its floors in a fresh process, so the result no longer depends on the tests run before it (CA-a, CA-c, CA-f, CA-r, ISO-4.2.5, FDA-11) | 1 | `77d75ee757adadaa4db625f09027f731bf19ffc828def019d9c5eaef1d88ac67` |

Checklist (HARNESS.md → *Test strength*), per rule; `inputs` = `test_agent_inputs.py`, `s1` =
`test_agent_inputs_s1.py`, `gate` = `test_live_calls_gate.py`, `ui` = `test_ui_live.py`:
- **Triage input, P5** (`inputs`, `s1`): (a) an event received the same day kept, the next day
  left out; 50 / 51 similar events (50 sent, the newest); summary of 300 characters whole, of
  301 cut; a problem statement of 301 cut, a description of 300 whole; (b) four similar events
  (the first and three later, same-day pair by id); two open CAPAs; (c) each of the four triaged
  sources accepted, `trend_signal` refused; open CAPA states: `PROBLEM_RISK` and
  `CLOSURE_REVIEW` kept, `CLOSED` and `CANCELLED` left out (the other open states are not each
  built: the rule names only the two that leave out); similar events of four sources (no source
  filter: `ncr`, `complaint`, `audit_finding`, `trend_signal`)
  kept, one outside the window kept with `in_window` false; (d) `missing_record`, `wrong_state`,
  `source_not_triaged`, each alone; (e) ids, sources, dates and products all different between
  neighbours; `opened_at` on different days from `received_on`; two CAPAs with different risk
  classes; the S1 event block field by field.
- **RCA input, P6** (`inputs`, `s1`): (a) 10 / 11 draft causes (with the count kept), 14 / 15 /
  16 history entries, a joined containment text over 4000 refused, a cause of 301 and a
  statement over 300 cut, complaint texts of 300 and 301; (b) two containment actions (the
  second without result); four draft causes across the three lists with a blank one skipped;
  five history entries of both kinds; (c) `detected` (complaint, ncr) and `potential`
  (`trend_signal`); actions versus the none-needed reason; history kinds `capa` (signed and
  unsigned investigation) and `complaint`, an `ncr` and this CAPA's own complaint left out; (d)
  `missing_record`, `wrong_state`, `bad_view` (`bad_value`), each alone; (e) owner `U04` versus
  QAM `U01`, product of the first event, a statement differing from the event description, the
  S1 view field by field.
- **Review input, P7** (`inputs`, `s1`): (a) does not apply (no limit of its own; the parser's
  are checked by `bad_capa_file`); (b) the six sections (first and later) each with meta and
  content, and after a failed effectiveness the four reworked sections at revision 2 next to two
  at revision 1 (the same CAPA gives another CAPA's RCA history its second root cause); (c) rules `"0.13"` refused, `"0.14"` used; (d) `missing_record`, `wrong_state`,
  `no_triage_scores`, `bad_capa_file` (`unknown_person`), each alone; (e) counted severity 2
  versus potential 4 and occurrence 5; triage signed on 2026-12-07, sections approved on
  2026-12-08; the people table; the S1 file field by field, and S1's review answer accepted on it.
- **Gate, LIVE-1** (`gate`, `ui`): (a) key `""` refused, `"x"` accepted; the first use of a
  confirmation accepted, the second refused (after a proposal, a failed run and a rejected
  answer); (b) two confirmations, the later used first, then the earlier; 25 in a row; (c) the three agents' validators, states, costs and schemas, an unknown agent
  refused; (d) `no_api_key` (ask, call), `unknown_agent`, `missing_record`, `confirmation_used`
  (used, forged), `confirmation_stale` (input, state; for triage, and input for RCA, state for review), `backend_error`, `invalid_output` (not
  JSON; an unknown citation), each alone; `invalid_input` cannot be reached from a built input
  (the builders give canonical JSON), so only its words are checked; (e) the confirmation's
  fields against the payload; a forged confirmation equal but for its token.
- **App panel** (`ui`): (a) 10 / 11 causes; (c) each agent's state and button key, trend signal,
  `complaint` versus `maude_report`; (d) a refused ask; every new code's words; (b), (e) the
  provenance line holds agent, model id, prompt version and timestamp of the entry.
- **Text rule** (`test_ui_text_rule.py`): as 3b-1, and the import check's own self-test: the
  allowed form, and refused forms at module level, as `import`, from `backends` as a package,
  another backend module, another function, a nested function, another file and a relative
  import.

Mutation sweep (spec time): none — no High module (P10). Oracle: none — no High module (P10).
Hand mutations (not required for Medium; done as a check of the key tests,
`logs/critique/agents-in-ui/hand_mutations.py`, results `hand-mutations-r1.txt`): 15, 14 caught —
a same-day event left out; the summary cut on the description only; no id tie-break; 49 similar
events; a cancelled CAPA kept open; the potential severity in the triage block; the containment
result dropped; draft causes in another order; history oldest first; the token never used up; no
input-hash check; a failed run not saved; an empty key counted as present; `prepare` on every
render. The survivor (`signed_on` taken from the CAPA's `capa_created` entry) is equivalent: that
entry and the triage entry are written with the same timestamp by the same `fire` call.

## Spec-time findings (reference implementation, 2026-12-08)
A throw-away reference implementation of *Change* 1–4 in a temporary clone of `main` `6ce6979`
(never committed; `logs/critique/agents-in-ui/reference-implementation.patch`, sha256
`ffd009e50354d9744911d3a933796ee9e0c820eb7a78dbb22794e7234d7acacd`) passes the six key tests and the whole suite
(`scripts/check --base 6ce6979`: `RESULT: PASS`, 6451 passed, 2026-12-08, after the critique).
1. **[TR] re-check (spec `triage-record`, merged at `59caace`):** `TriageScores` holds `rules`,
   `potential_severity`, `exposure`, `counted_severity`, `occurrence`, `direct_process`,
   `repeat_finding`, stored in `StateMachine.triage_scores` by event id and rebuilt by replay;
   the event page shows the signed scores (`ui/app.py`, "Triaged under rev 0.14: …" / "Triaged
   under rev 0.13, no scores."); the cut is `RULES_0_14_FROM = 2026-12-06` on the date (UTC) of
   the triage's trail entry. P7, C3, the requirement table and the key tests use these names; a
   test that signs a triage with the scores uses a clock on or after 2026-12-06.
2. **S1 matches the rules.** The six sections of S1's hand-written CAPA file equal S1's prepared
   drafts; its RCA view's problem statement equals the problem-and-risk draft's, and its
   containment texts equal "<description> <result>" of the containment draft's actions; S1's
   triage block (severity 4, occurrence 3, high) is what a triage with potential severity 4,
   `released`, occurrence 3 stores. S1's recorded RCA answer does not pass the RCA context check
   on the built view (it cites S1's invented history), so only the review answer is checked that
   way.
3. **The text rule caught the first reference panel**: a button label taken from a mapping and
   two `st.session_state.get` / `pop` calls. The panel now writes the three labels as literals
   and reads the session with `in` and `del` (*Change* 3).
4. **Cost and size (*Before approval* 6).** Latest eval runs (2026-12-07,
   `logs/evals/*-20261207*.json`): triage 2.78 USD for 62 calls = 0.045 per call; RCA 2.63 for
   18 = 0.146; review 3.70 for 29 = 0.128. Estimates: 0.05, 0.15 and 0.13 (review raised from
   0.12). Inputs built by the reference from a store with S1 (one CAPA at `INVESTIGATION`, one at
   `CLOSURE_REVIEW`), S2 and ten typed events: triage 6312 characters, RCA 7216, review 7802
   (S1's recorded inputs: 1361, 2447, 8123), well under the eval's average input (RCA 18 600
   tokens, review 19 900 tokens per call with the prompt). The largest triage input the caps
   allow (50 similar events, every description at its 4000-character maximum, cut to 300) is
   24 412 characters, about 6 000 tokens more than the eval's average triage call (5 100), about
   0.07 USD per call.
5. **`test_generator_health` depends on the tests run before it.** With the reference and the
   new test files, the whole suite failed it twice ("HEALTH scenarios 5 of 7 (floor 6), missing:
   scenario S5; scenario S6"); it passed alone, in its own file, and with any two of
   `tests/harness`, `test_rca_eval_runner.py`, `test_live_calls_gate.py` before it, but failed
   with all three. On a clean clone of `main` the generator ran 643 examples alone and 621, 663
   or 670 after other test files (same for any `PYTHONHASHSEED`; stable for the same files), so
   the fragility is on `main` already; its cause inside the interpreter was not found. Change 7
   runs the check in a fresh process: with it the failing combination and the whole suite pass,
   the file passes on BASE, and a floor raised to an impossible 8 of 7 still fails.

## Files to read
- `CLAUDE.md` (Hard limits → Spending; *Product rules*), `DOMAIN_MODEL.md` §10 (CA-a, CA-r,
  FDA-11, DATA-13, TRI-1, RCA-1, REV-1, RISK-1–3, LIVE-1–2), SOP §13, §14.
- `capa/agent_runner.py`, `capa/agent_config.py`, `capa/fake_agent.py`,
  `backends/anthropic_backend.py`, `capa/triage.py`, `capa/rca.py`, `capa/review.py`,
  `capa/review_gaps.py`, `capa/capa_file.py`, `capa/store.py`, `capa/state_machine.py`,
  `capa/model.py` (`TriageScores`), `capa/audit_trail.py`, `capa/signatures.py`.
- `evals/run_triage_eval_v2.py`, `evals/run_rca_eval.py`, `evals/run_review_eval.py` (how a
  runner is built).
- `ui/app.py`, `ui/workflow.py`, `ui/labels.py`, `ui/stories.py`; `demo/stories/S1.json`.

## Files to change
- `capa/agent_inputs.py` (new), `ui/live_calls.py` (new), `ui/app.py`, `ui/labels.py`
- `tests/product/test_agent_inputs.py`, `tests/product/test_agent_inputs_s1.py`,
  `tests/product/test_live_calls_gate.py`, `tests/product/test_ui_live.py` (new key-test copies);
  `tests/product/test_ui_text_rule.py` (replaced by its key-test copy, Change 6)
- `tests/product/test_state_machine_properties.py` (replaced by its key-test copy, Change 7)
- executor tests only as new files `tests/product/test_agent_inputs_extra.py`,
  `tests/product/test_live_calls_extra.py`, `tests/product/test_ui_live_extra.py`

## Outside git
- `ANTHROPIC_API_KEY` in the environment of the terminal that runs `scripts/run_ui` · the PO ·
  before the live check and the browser acceptance · undo: unset it (the app then offers no
  live call, P1). Claude never reads it.
- The spending limit on the Anthropic account (the outer net, P3) · the PO · already set
  (PO, chat, 2026-12-08); the PO checks it is still on before the live check · undo: in the
  console.

## Acceptance criteria
`$BASE` = the merge base with `main`; `py` = `.venv/bin/python`. *On BASE*: run on a clean clone
of `main` `6ce6979` with the six key-test files copied to their targets (2026-12-08; criterion 1
run before the copy).

| # | Command | Expected result | Req. IDs | On BASE |
|---|---------|-----------------|----------|---------|
| 1 | `scripts/check --base $BASE` | `RESULT: PASS`, nothing new vs. BASE | harness | PASS, 6395 passed (no change yet; the gate for the new code is 2–4 and 7) |
| 2 | `py -m pytest -q -p no:cacheprovider tests/product/test_live_calls_gate.py` | all pass, 0 skipped | LIVE-1, LIVE-2, CA-r, FDA-11 | FAIL as expected: collection error (`ui.live_calls` missing) |
| 3 | `py -m pytest -q -p no:cacheprovider tests/product/test_agent_inputs.py tests/product/test_agent_inputs_s1.py` | all pass, 0 skipped | LIVE-2, TRI-1, RCA-1, REV-1, RISK-1, RISK-2 | FAIL as expected: 2 collection errors (`capa.agent_inputs` missing) |
| 4 | `py -m pytest -q -p no:cacheprovider tests/product/test_ui_live.py tests/product/test_ui_text_rule.py tests/product/test_ui_app.py tests/product/test_ui_labels.py` | all pass, 0 skipped | LIVE-1, LIVE-2, CA-a, CA-r, DATA-13 | FAIL as expected: 2 failed, 10 errors, 40 passed |
| 5 | (EVAL) the small live check (P11), with the PO's OK: three real calls on a new store through `ui.live_calls`; report in `logs/evals/agents-in-ui-live-check.md` | 3 / 3 proposals accepted by their validators, 3 `agent_proposal` entries, the store reloads with the trail chain verified; cost ≤ 0.50 USD | TRI-1, RCA-1, REV-1, CA-r, FDA-11 | n/a — real calls |
| 6 | `grep -rnE 'backends\|anthropic' ui/` | exactly one match: the `from backends.anthropic_backend import` line inside `make_backend` in `ui/live_calls.py` | LIVE-1 | FAIL as expected: no match |
| 7 | For each row of *Key tests*: `shasum -a 256` of the target | equal to the digest in *Key tests* | harness | FAIL as expected: four targets missing, two differ |
| 8 | `git diff --name-only $BASE..HEAD` | only files in *Files to change* | harness | n/a — no diff on BASE |
| 9 | (PO) *PO acceptance* below | every box ticked | LIVE-1, CA-a, TRI-1, RCA-1, REV-1 | n/a — PO check |

## PO acceptance
- [ ] `scripts/run_ui` in a terminal without `ANTHROPIC_API_KEY` → the sidebar and the triage
  step say "Live agents not available: no API key"; no "Ask" button anywhere.
- [ ] `scripts/run_ui` with the key set → no switch anywhere; type a complaint; "Ask the
  triage agent" → the confirmation shows size and cost; "Cancel" → nothing called, no new
  History entry; "Ask" again, "Confirm" → one proposal with its v2 fields in words and the line
  "Agent proposal: a person decides"; History shows one agent entry; "What the agent received"
  shows the input.
- [ ] Sign the triage yourself with different scores → accepted; the proposal stays as it was.
- [ ] Walk the CAPA to `INVESTIGATION` → ask the RCA agent → hypotheses shown; nothing saved in
  the section until you save it.
- [ ] Walk to `CLOSURE_REVIEW` → ask the review agent → gaps and readiness shown, with the line
  about the missing record numbers.
- [ ] Type a description holding `<b>x</b> <script>y</script>`, ask the triage agent → any echo
  of it in the proposal is shown as typed, never bold, no pop-up.

## Before approval (Claude, with the PO where marked)
1. ~~**[TR]** Spec `triage-record` approved and merged into `main`; re-check every **[TR]**
   mark~~ (2026-12-08: merged at `59caace`; re-checked, *Spec-time findings* 1).
2. ~~The PO decides P1–P11, one at a time~~ (2026-12-08: all decided, and C4 accepted; P1 and
   P3 changed from Claude's first recommendation, P10 too, P6 in its simple form).
3. LIVE-1 and LIVE-2 written into `DOMAIN_MODEL.md` §10.11 (done in the working tree,
   2026-12-08); their rule-and-requirement critique (HARNESS.md *Who changes what*) runs with the
   spec critique (8); shown to the PO in the approval commit.
4. ~~Key tests written (checklist (a)–(e))~~ (2026-12-08, *Key tests*).
5. ~~Throw-away reference implementation~~ (2026-12-08, *Spec-time findings*).
6. ~~Cost per call and input size re-checked~~ (2026-12-08, *Spec-time findings* 4).
7. ~~*On BASE* filled on a clean clone of `main`~~ (2026-12-08).
8. ~~Codex critique (mandatory; the launch needs the PO's OK in chat, HARNESS.md *Auto mode*);
   findings fixed~~ (2026-12-08, launched with the PO's OK, *Critique*). ~~PO approval; `Status: APPROVED`;
   commit~~ (2026-12-08, "Sí, apruebo").

## Out of scope
- A button that copies the agent's triage proposal into the triage form (backlog *Small UI items
  from the 3b-1 acceptance*); the person types their own decision.
- Agents acting on their own (on receipt, on a state change): every call is a person's click.
- Showing the cost actually spent per call (the backend records token counts; a cost line is
  phase 2, SOP §13.5).
- Storing complaint, MDR and NC record links, extensions or the communication record, so the
  CAPA file can carry them (P7): their own spec.
- New eval cases (e.g. MAUDE-based CAPAs for RCA and review, P9) and any agent, prompt, schema or
  model change.
- Trend signals for the triage agent (TRI-1 excludes them).
- Real login, access control, real data (3b-1 *Out of scope*; backlog *UI: raise to High before
  real data*).
- **Proposed backlog item at close (Claude, 2026-12-08, Change 7; the PO confirms at close):** *Generator health depends on
  earlier tests* — on `main`, `test_generator_health` runs 621–670 examples depending on the test
  files run before it in the same process (*Spec-time findings* 5); find the interpreter state
  that changes the run, then decide whether the check can run in process again. Not needed for
  the demo.
- **Proposed backlog item at close (PO, 2026-12-08, P6):** *Review how agents get history* — the
  RCA history (and the triage similar events, P5) is chosen by a fixed rule (newest first, at
  most 15 / 50, texts cut to 300 characters); the PO wants the whole approach reviewed before
  stores grow: which records to send, whether to match by product, or whether the agent should
  search the store itself (a new tool, with its own eval). Also review the limits of the RCA
  agent's form, `MAX_HISTORY = 15` and `MAX_DRAFT_CAUSES = 10` in `capa/rca.py`: raising them is
  an agent input change and needs its eval rerun (PO, chat, 2026-12-08). Not needed for the
  demo.
- **Proposed backlog item at close (PO, 2026-12-08):** *Eval of the agents on inputs built by
  the translator (stored case → `capa/agent_inputs.py` → agent)*, as evidence for the phase 2
  validation package: today each agent is evaluated on hand-built inputs, and this spec checks
  the translator only against S1 (`test_agent_inputs_s1.py`). About 9 USD per pass, 2–4 days.
  Not for now.
- **Proposed backlog item at close (PO, 2026-12-08, P9):** *MAUDE-based CAPAs in the RCA and
  review evals, before real use* — neither dataset holds a CAPA opened from a MAUDE report; add
  about 4 cases to each (with expected labels; `evals/rca_dataset.py` must accept the source),
  rerun both evals (about 8 USD, each run with the PO's OK); until then the UI shows the P9
  notice.
