# UI fixes from the agents-in-ui acceptance: the store's folder, and the agent's proposal after the decision

Date: 2026-12-09 · Status: DONE (merged `--ff-only` at `60ceef8`, PO, chat, 2026-12-09, "Sí,
fusiona"; `/review` round 1 APPROVE MERGE). Approved: PO, chat, 2026-12-09, "Sí, apruebo"; P1 and
P2 decided, UI-2 shown in full; critique done
Critique: done (Codex, read-only, 2026-12-09, launched with the PO's OK; key tests, reference
implementation, hand mutations and the UI-2 text; 7 answers: 3 accepted, 1 partly, 2 rejected, 1
agreement; `logs/critique/ui-acceptance-fixes/sc-r1.md`, verdicts in *Critique*). One round
(Medium: round cap 2).

## Critique (Codex, 2026-12-09)
Numbered as in `logs/critique/ui-acceptance-fixes/sc-r1.md`.
- *1 — criterion 1 passes on BASE, so it does not exercise the change.* **Rejected:** criterion 1
  is the harness gate (whole suite, ruff, secrets) every spec carries; the change is exercised by
  criteria 2, 3 and 5, all failing on BASE.
- *2 — "newest first" by timestamp instead of by `seq` passes: the test clock moves time and
  order together.* **Accepted:** the three-asks test now gives later entries earlier times and
  checks the order by `seq`; a hand mutation sorting by time is caught (*Spec-time findings* 2).
- *3 — UI-2's "the signed decision is shown as signed" is not tested.* **Partly accepted:** the
  phrase meant only that this rule changes nothing in how the decision is shown; UI-2 now says
  so. The signed triage line next to the earlier proposal is checked (the PO's case); the signed
  sections of a CAPA are shown by existing, unchanged code.
- *4 — `ui/app.py` should be High (it shows untrusted stored text).* **Rejected:** the PO set
  `ui/app.py` to Medium in 3b-1 (D7) and kept it in agents-in-ui (P10), with the text rule
  (DATA-13 (b)) guarded by the key test `tests/product/test_ui_text_rule.py`, which this spec
  leaves unchanged and which checks every `ui/` call; the new section uses only the components
  that rule allows and is checked with hostile text. The PO may still raise it.
- *5 — the survivor verdict.* Agreement: equivalent (`append_agent` writes one state into both
  `before_state` and `after_state`).
- *6 — UI-2 "made in that step" is unclear after a return to the same step.* **Accepted:** UI-2
  and *Change* 2 now say it: the latest proposal whose step is the current step, also from an
  earlier visit (today's behaviour of the live panel, unchanged), shown with its time and step.
- *7 — DATA-13 / LIVE-1.* No contradiction found. **Accepted** the preventive check: the PO's-case
  test now also requires that showing the page made no backend and imported no `anthropic`.

## Problem
Two problems came up in the PO's browser acceptance of spec `agents-in-ui` (2026-12-09):
1. In a checkout without a `data/` folder (a fresh clone, an executor worktree), `scripts/run_ui`
   fails on "Receive event" with a traceback, `StoreError: schema_mismatch`. The UI's default
   store is `data/ui-demo.sqlite3`, relative to the working directory (`ui/workflow.py`,
   `DEFAULT_DB`); sqlite cannot create a file in a missing folder, and `capa/store.py` reports
   any open failure as `schema_mismatch` (by its spec), which points at the wrong cause.
2. After the PO signed the triage with occurrence 2 (the agent had proposed 1), the agent's
   proposal could no longer be seen in the UI: `ui/app.py` shows a stored proposal only while the
   record is in that agent's step, and History lists only the action name `agent_proposal`. The
   difference "agent 1, person 2", the point of a human decision on an agent proposal, could be
   seen only in the store.

## Why now
- What this unblocks or solves now: the clean screen recording of the live agents for the demo
  (the open-work list → *Clean demo recording of the live agents*), which must show the agent's proposal
  next to the person's different decision; and every future executor worktree, where the UI
  should start without a manual `mkdir data`.
- What happens if it is not done: the recording cannot show the main point (a person decides,
  and may decide otherwise); each new checkout fails on its first click with a misleading error.

## Decisions (decided by the PO in chat on 2026-12-09, one at a time)
Each says what Claude recommends and why, and the main alternative.

- **P1 — The UI creates the store's folder when it first saves; the store is unchanged.**
  *(decided: PO, chat, 2026-12-09, "sí, que la cree sola")* `ui/workflow.py` saves through one helper that first creates the store
  file's missing parent folders (all levels; an existing folder is left as it is), then calls
  `CapaStore.save` as today. Only a save creates a folder: loading, showing a page and a refused
  action create nothing. A folder that cannot be created (for example a file where the folder
  should be) raises its `OSError` unchanged: nothing is hidden behind another code.
  *Why:* the fix sits in the UI layer (Medium) and needs no change to `capa/store.py`, a High
  module (the only check of stored data) whose key test
  `tests/product/test_store_tamper.py::test_unopenable_path_and_non_database_refused_on_load_and_save`
  requires `schema_mismatch` for a path that cannot be opened. *Not chosen:* a new store code for
  "cannot open the file" (clearer for other causes too, but a High module change: its key tests,
  a reference implementation, a mutation sweep and an oracle, and a change to an approved key
  test); proposed as a backlog item (*Out of scope*).

- **P2 — Earlier proposals in one collapsed section, "Earlier agent proposals".** *(decided: PO,
  chat, 2026-12-09, "Sí, cerrado")* On a record's page, below the live agent panel, one expander "Earlier agent proposals",
  collapsed until the person opens it, lists every `agent_proposal` entry of that record's audit
  trail except the one the live agent panel shows (P3), newest first. Each is shown with the same
  view as the live proposal: the caption "Agent proposal: a person decides (SOP-CAPA-001
  §13.3).", the line "<agent> <model id> <prompt version> <timestamp>", a new line "Asked at:
  <step in words>" (the entry's `before_state` through `STATE_NAMES`), every field in words
  (`answer_report`), and the expander "What the agent received" with the exact input. With no
  such entry the section is not shown. *Why:* the person's signed decision stays where it is (the
  event page's "Triaged under rev 0.14: …" line; the signed sections of a CAPA), and the agent's
  proposal is one click away from it; collapsed, the page of a record with many proposals stays
  short. *Not chosen:* the section shown open (longer pages; the recording can open it with one
  click); only the latest proposal of each agent (hides a repeated ask, which the trail keeps).

Claude's choices, open at approval:
- **C1 — In the agent's step, the latest proposal is shown also without an API key.** Today the
  live panel stops at "Live agents not available: no API key" and shows no stored proposal. With
  P2's rule ("every proposal except the one the live panel shows") that proposal would be shown
  nowhere. The panel now shows it in both cases; only "Ask" needs the key (LIVE-1 unchanged:
  showing calls nothing). It also lets the recording's store be shown on a machine without a key.
- **C2 — A record's page shows only its own proposals.** The triage proposal is on the event's
  page, next to the signed triage; the CAPA page does not repeat it (the CAPA and its event are
  separate records, and the event page is one choice away). Rejected answers
  (`agent_output_rejected`) and failed runs (`agent_run_failed`) are not proposals and are not
  listed (they stay in History and in the trail).
- **C3 — History is unchanged.** It keeps listing every trail entry of the record by action name.

## Requirements
UI-2 is new, written into `DOMAIN_MODEL.md` §10.9 (working tree; committed with the approval).
Text as written there:

| ID | Source | Requirement |
|---|---|---|
| UI-2 | SOP §13.3, §13.4, §14.1; PO's browser acceptance of the agents-in-ui spec, 2026-12-09 (box 3) | A record's page keeps showing every proposal an agent made for that record (its `agent_proposal` audit trail entries), also after the record has left the agent's step and after a person signed a decision that differs from it. While the record is in an agent's step, the latest proposal of that agent whose step (the trail entry's state) is the record's current step is shown in the live agent panel, with or without an API key, also when it was made on an earlier visit to that step (after a return; its time and step are shown); every other proposal of the record is listed under "Earlier agent proposals", newest first. Each is shown with the line that a person decides, its agent, model id, prompt version and time, the step it was asked at, every field of the output in words, and the exact input the agent received. Rejected answers and failed runs are not shown as proposals (they stay in the trail and in History). A record's page lists only that record's own proposals. Showing them calls no agent, needs no API key and changes nothing, and it changes nothing in how the person's own decision is shown |

| ID | Part covered here | Verified by (criterion #) |
|----|-------------------|---------------------------|
| UI-2 | The whole requirement | 3, 4, 7 |
| CA-r | A received event is kept in a checkout without the store's folder; the later saves of a walk go on there | 2, 7 |
| CA-a, RISK-1 | The agent's proposal stays a proposal, shown next to the person's different signed triage | 3, 7 |
| LIVE-2 | The exact input is shown next to every proposal, earlier ones included | 3 |
| RCA-1, REV-1 | The RCA and review proposals stay visible after their step is signed | 3 |
| DATA-13 | Agent output and input in the new section only as text | 3, 4 |

## Change
1. **`ui/workflow.py`:** a private helper `_save(path, machine)` runs
   `path.parent.mkdir(parents=True, exist_ok=True)` and then `CapaStore(path).save(machine)`.
   `receive`, `save_draft` and `fire_signed` save only through it, at the place where they save
   today (after the state machine accepted the action), so a refused action creates nothing.
   `load`, `db_path` and `DEFAULT_DB` (`Path("data/ui-demo.sqlite3")`) are unchanged; nothing else
   creates a folder (P1).
2. **`ui/app.py`:**
   - The stored-proposal view of `_live_proposal` (caption, provenance line, `answer_report`,
     "What the agent received") moves into one function used by the live panel and by the new
     section; it gains the line `Asked at: <STATE_NAMES[entry.before_state]>` after the
     provenance line. The provenance line names the entry's own agent (`actor_id`).
   - The proposal the live panel shows: on a record in an agent's step (`live_calls.AGENT_STATES`),
     except a `trend_signal` event, the latest `agent_proposal` entry of that agent for that record
     whose `before_state` is the record's state (as today; after a return to that step, this can be a proposal from the earlier visit, shown with its time and step: UI-2). It is shown with and without an API
     key (C1): without a key, after the line "Live agents not available: no API key"; with a key,
     after the Ask / Confirm / Cancel controls (as today).
   - New section after the live panel, before the CAPA's revision table: when the record's trail
     holds at least one `agent_proposal` entry (`record_id` = the record's id) other than the one
     the live panel shows, `st.expander("Earlier agent proposals", expanded=False)` with each such
     entry, newest first (highest `seq` first), in the view above (P2). No other entry kind (C2).
   - Unchanged: the Ask / Confirm / Cancel flow and its keys, the sidebar, History (C3), and the
     text rule (DATA-13 (b)): stored text only through `st.text`, `st.dataframe`, `st.json`,
     `st.code`; every label, the expander's included, a literal.
3. **Key tests:** copy the files of *Key tests* byte for byte to their targets.
4. No change to `capa/` (the store included), `ui/live_calls.py`, `ui/labels.py`, `scripts/`,
   agents, prompts, schemas, configs or eval sets.

## Agent card
none — no agent, prompt, model id, output schema or tool changes.

## Risk class
- `ui/workflow.py` — Medium — as in 3b-1 (`specs/2026-12-04-streamlit-ui.md`); the change only
  creates a missing folder before the unchanged store save; a wrong folder rule fails visibly on
  the first save, and the store's own checks are untouched.
- `ui/app.py` — Medium — as in 3b-1 D7; the new section shows stored entries only, writes nothing;
  the text rule has its key test (`tests/product/test_ui_text_rule.py`, unchanged).
Spec class: Medium · `/review` round cap: 2.

## Key tests
Three files, target `tests/product/`. Cases on the reference implementation: 11, 2 and 8 (one
file each for the folder rule through `ui.workflow`, the same rule through the running app from an
empty working directory, and the proposals view).

| File | Target in tests/ | Rule it guards (req. IDs) | Criterion # | sha256 |
|------|------------------|---------------------------|-------------|--------|
| `test_ui_store_folder.py` | `tests/product/test_ui_store_folder.py` | `receive` creates one or three missing folder levels and keeps the event; the default path from a working directory without `data/`; loading and the waiting box create nothing; a refused receive (`unknown_user`, `invalid_params` with `bad_description`, with `future_date`) creates nothing; an existing folder, its other file and the store are kept and appended to; the later saves of a walk (triage, draft) go on there; a parent that is a file raises `OSError` and changes nothing; `CapaStore.save` itself still refuses a missing folder with `schema_mismatch` (CA-r) | 2 | `62fe03bcc24c5aecd8ef226010abf56844f7ac58d4322eac0cfd0a8bd08e220f` |
| `test_ui_store_folder_app.py` | `tests/product/test_ui_store_folder_app.py` | the running app from an empty working directory, no `CAPA_UI_DB`: the pages create nothing; "Receive event" and "Start this story" work and create exactly `data/ui-demo.sqlite3` (CA-r) | 2 | `ef1fa46353daf1d2661007f49f08c0f71bd160f64f848783b74611c789cb9ce7` |
| `test_ui_earlier_proposals.py` | `tests/product/test_ui_earlier_proposals.py` | the PO's case (agent occurrence 1, signed 2): the proposal in "Earlier agent proposals", collapsed, with the "a person decides" line, provenance, step, every line in words and the exact input, next to the signed triage line, with and without a key, no call; three asks: in the step the latest in the live panel and the two others listed newest first, after the decision all three; without a key in the step, the latest shown in the live panel and no section; the RCA and review proposals after their step is signed; the event's triage proposal not on the CAPA page; only this record's proposals, never rejected answers or failed runs; hostile text in an earlier proposal only as text (UI-2, CA-a, CA-r, LIVE-2, RISK-1, RCA-1, REV-1, DATA-13) | 3 | `c57ce67e794585e63a2ac6ca259a082aa5a406201d6a9e1da7f29af3a6621561` |

Checklist (HARNESS.md → *Test strength*), per rule; `folder` = `test_ui_store_folder.py`, `app` =
`test_ui_store_folder_app.py`, `earlier` = `test_ui_earlier_proposals.py`:
- **Folder rule, P1** (`folder`, `app`): (a) zero missing levels (existing folder), one and three
  missing levels; (b) the first save creates the folder, later saves append (QE-0001 then
  QE-0002; a triage and a draft after the receive); (c) every way the UI receives an event: the
  form and "Start this story" (`app`), `receive` directly (`folder`); `save_draft` and
  `fire_signed` cannot be the first save of a store (they need a record), so they are checked
  only after the folder exists; (d) each refusal that can come before a save (`unknown_user`,
  `invalid_params` / `bad_description`, `invalid_params` / `future_date`) creates nothing; the
  `OSError` of a file parent; the store's own `schema_mismatch`, unchanged; (e) another file in
  the folder kept; two events with different descriptions, read back in order.
- **Proposals view, P2 / C1 / C2** (`earlier`): (a) no earlier proposal (no section), one, two
  and three; (b) three proposals with different rationales and inputs, newest first, the first
  and the later ones; (c) the three agents; the steps: in the agent's step with a key, without a
  key, and after the decision (`CAPA_OPENED`, `ACTION_PLANNING`, `CLOSURE_APPROVAL`); the entry
  kinds: `agent_proposal` listed, `agent_output_rejected` (two ways: not JSON, an unknown
  citation) and `agent_run_failed` left out; the event page versus the CAPA page; (d) does not
  apply: the view refuses nothing and has no error code; (e) provenance (model id, prompt version,
  timestamp) of each entry, inputs compared in order, another record's proposal with another
  rationale, the step in words from the entry's own `before_state`.

Mutation sweep (spec time): none — no High module. Oracle: none — no High module.
Hand mutations (not required for Medium; done as a check of the key tests): see *Spec-time
findings* 2.

## Spec-time findings (reference implementation, 2026-12-09)
A throw-away reference implementation of *Change* 1–2 in a temporary clone of `main` `7f120a9`
(never committed; `logs/critique/ui-acceptance-fixes/reference-implementation.patch`) passes the
three key tests (21 cases) and the whole suite (`scripts/check --base 7f120a9`: `RESULT: PASS`, 6474 passed).
1. **The PO's failure reproduced** on `main`: `receive(Path("data/ui-demo.sqlite3"), …)` from an
   empty working directory raises `StoreError("schema_mismatch", "unable to open database
   file")`. `CapaStore.load` returns an empty machine for a missing file, so only the first save
   fails.
2. **Hand mutations** (`logs/critique/ui-acceptance-fixes/hand_mutations.py`, results
   `hand-mutations-r1.txt`, after the critique `hand-mutations-r2.txt`): 14, 13 caught — `load` creates the folder; the folder made before
   the action is checked; one folder level only; the `OSError` swallowed; the live panel's
   proposal not left out of the section; oldest first; other records' proposals listed; the
   section open; no "Asked at" line; without a key the latest proposal not shown; only the first
   earlier proposal; the section shown only after the step; newest first by time instead of by
   `seq` (added after critique 2). The survivor (the step taken from the
   entry's `after_state` instead of `before_state`) is equivalent: an agent entry is state-neutral
   (CA-r), so both fields hold the same state.
3. **Nested expanders work** in the pinned Streamlit (1.68.0), so each earlier proposal keeps its
   own "What the agent received" expander inside "Earlier agent proposals".
4. **The PO's acceptance store already holds the case** (`data/po-acceptance-agents-in-ui-20261209.sqlite3`,
   read on a copy): QE-0001 with a triage proposal of occurrence 1 and a signed triage of
   occurrence 2; CAPA-0001 at `CLOSURE_REVIEW` with an RCA proposal (made at `INVESTIGATION`) and
   a review proposal. The PO acceptance below uses a copy of it: no paid call is needed.

## Files to read
- `CLAUDE.md` (*Product rules*), `DOMAIN_MODEL.md` §10 (UI-2, CA-a, CA-r, LIVE-1, LIVE-2, DATA-13).
- `ui/app.py`, `ui/workflow.py`, `ui/labels.py`, `ui/live_calls.py`, `capa/store.py`.
- `specs/2026-12-08-agents-in-ui.md` (C3, C4 and *Change* 3: the live panel).

## Files to change
- `ui/workflow.py`, `ui/app.py`
- `tests/product/test_ui_store_folder.py`, `tests/product/test_ui_store_folder_app.py`,
  `tests/product/test_ui_earlier_proposals.py` (new key-test copies)
- executor tests only as the new file `tests/product/test_ui_acceptance_fixes_extra.py`

## Outside git
none

## Acceptance criteria
`$BASE` = the merge base with `main`; `py` = `.venv/bin/python`. *On BASE*: run on a clean clone
of `main` `7f120a9` with the three key-test files copied to their targets (2026-12-09).

| # | Command | Expected result | Req. IDs | On BASE |
|---|---------|-----------------|----------|---------|
| 1 | `scripts/check --base $BASE` | `RESULT: PASS`, nothing new vs. BASE | harness | PASS (no change yet; the gate for the change is 2–4) |
| 2 | `py -m pytest -q -p no:cacheprovider tests/product/test_ui_store_folder.py tests/product/test_ui_store_folder_app.py` | all pass, 0 skipped | CA-r | FAIL as expected: 7 failed, 6 passed (the 6 are guards: nothing created on load or refusal, an existing folder kept, the store unchanged) |
| 3 | `py -m pytest -q -p no:cacheprovider tests/product/test_ui_earlier_proposals.py` | all pass, 0 skipped | UI-2, CA-a, CA-r, LIVE-2, RISK-1, RCA-1, REV-1, DATA-13 | FAIL as expected: 7 failed, 1 passed |
| 4 | `py -m pytest -q -p no:cacheprovider tests/product/test_ui_live.py tests/product/test_ui_text_rule.py tests/product/test_ui_app.py tests/product/test_ui_screens.py` | all pass, 0 skipped | UI-2, LIVE-1, DATA-13 | PASS (non-regression of the live panel and the text rule) |
| 5 | For each row of *Key tests*: `shasum -a 256` of the target | equal to the digest in *Key tests* | harness | FAIL as expected: three targets missing |
| 6 | `git diff --name-only $BASE..HEAD` | only files in *Files to change*, plus this spec file, changed only by `spec: amend #<N>` commits (amendment #2) | harness | PASS (empty diff on BASE: no file outside the list; amendment #1) |
| 7 | (PO) *PO acceptance* below | every box ticked | UI-2, CA-r, CA-a | n/a — PO check |

## PO acceptance
- [ ] In the executor's worktree (it has no `data/` folder), `scripts/run_ui` without
  `CAPA_UI_DB` → "New event", type a complaint, "Receive event" → "Event received.", no error;
  the worktree now has `data/ui-demo.sqlite3`.
- [ ] `scripts/run_ui` with `CAPA_UI_DB` set to a copy of
  `data/po-acceptance-agents-in-ui-20261209.sqlite3`, without `ANTHROPIC_API_KEY` (no call can
  happen) → record QE-0001 → the line "Triaged under rev 0.14: … occurrence 2 …" and, below it, a
  closed "Earlier agent proposals"; open it → "Agent proposal: a person decides", "Asked at:
  Triage review", "Occurrence: 1", and "What the agent received" with the input.
- [ ] Same store → record CAPA-0001 (at closure review) → the review agent's proposal under
  "Live agent proposal" (no "Ask" button: no key), and in "Earlier agent proposals" the RCA
  agent's proposal with "Asked at: Section 3 of 6: Investigation".
- [ ] Same store → record QE-0002 (still in triage review, one proposal) → the proposal under
  "Live agent proposal", no "Earlier agent proposals".

## Before approval (Claude, with the PO where marked)
1. The PO decides P1 and P2, one at a time (both decided 2026-12-09).
2. UI-2 written into `DOMAIN_MODEL.md` §10.9 (done in the working tree, 2026-12-09); its
   rule-and-requirement critique (HARNESS.md *Who changes what*) ran with the spec critique (5, findings 3 and 6);
   shown to the PO in full in the approval commit.
3. ~~Key tests written (checklist (a)–(e))~~ (2026-12-09).
4. ~~Throw-away reference implementation; *On BASE* filled on a clean clone of `main`~~
   (2026-12-09, *Spec-time findings*); whole suite on the reference: `scripts/check --base 7f120a9` `RESULT: PASS`, 6474 passed, ruff and secrets OK (2026-12-09).
5. ~~Codex critique (mandatory: key tests; launched with the PO's OK); findings fixed~~
   (2026-12-09, *Critique*). ~~PO approval; `Status: APPROVED`; commit~~ (2026-12-09, "Sí, apruebo").

## Amendments
- **#1 (2026-12-09, PO OK in chat):** criterion 6 had "On BASE" `n/a — no diff on BASE`, but a row
  without a prefix must have `PASS` or `FAIL` (`.claude/commands/review.md` → *Row types vs. "On
  BASE"*); the first `/review` run stopped the process for it (no round counted) (`logs/critique/ui-acceptance-fixes/reviews.md`,
  `stop`). On BASE the command gives an empty list, which meets the expected result, so the cell is
  now `PASS`. No other row, criterion, key test or code changes.
- **#2 (2026-12-09, PO OK in chat):** the second `/review` run stopped the process (no round
  counted) because amendment #1 came after the consolidation run, so the run manifest's last
  branch HEAD (`39c3cba`) was no longer the branch HEAD; it also noted that criterion 6, read
  literally, would fail on the amendment's own change to this spec file. Criterion 6 now allows
  this spec file in `spec: amend` commits (as `.claude/commands/review.md` → *Scope* does). A new
  consolidation run follows on the amended HEAD. No other criterion, key test or code changes.

## Out of scope
- A distinct store code for a file that cannot be opened (P1, not chosen): a change to
  `capa/store.py` (High) and its key tests. **Proposed backlog item at close (Claude, 2026-12-09):**
  *Store: a distinct code for a file that cannot be opened* — today `capa/store.py` reports every
  open failure as `schema_mismatch` (by its spec); a code such as `cannot_open` would name the
  cause; High module, its own spec. Not needed for the demo.
- Store errors shown in words in the UI: a `StoreError` (a corrupt or foreign file) still shows
  Streamlit's traceback, as on `main`. **Proposed backlog item at close (Claude, 2026-12-09):**
  *UI: store errors in words* — catch `StoreError` in the UI and show "Refused" with its code's
  words. Not needed for the demo (the demo store is the PO's own).
- The triage proposal repeated on the CAPA page (C2); a copy-to-form button (backlog *Small UI
  items from the 3b-1 acceptance*); a cost line per call.
- The fixed demo store and where `scripts/run_ui` points by default (backlog *One fixed demo
  store*): its own item.
