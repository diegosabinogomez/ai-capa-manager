# UI: screen fixes from the PO acceptance of 3b-1

Date: 2026-12-05 · Status: DONE (merged ec7fa8e, 2026-12-05, after PO acceptance: all 10 boxes pass)
Critique: round 1 done (Codex, 2026-12-05, `logs/critique/ui-screen-fixes/sc-ui-screen-fixes.md`: 3
marked blocking, 4 should fix; 5 accepted, 1 accepted in part, 1 decided by the PO; see *Critique*)

## Problem
In the browser acceptance of spec 3b-1 the PO, walking a CAPA alone, could not tell which field
was which (every field labelled "Value"), approved two sections while trying to return them (all
actions stacked with one identical "Sign and submit" button), saved one section four times (the
"Draft saved" message vanished on reload), and could not tell where they were or who acted next
(`logs/critique/streamlit-ui/po-acceptance-findings.md`). The screens work; they are not yet usable
by a person on their own.

## Why now
- What this unblocks or solves now: the weekend demo (2026-12-05/06) is walked by a person in
  front of others; the PO's order of work is this spec, then the short state-machine spec (D and
  co-signature), both before the demo (PO, chat, 2026-12-05, "Lista completa").
- What happens if it is not done: the demo repeats the acceptance mistakes (a section approved
  instead of returned, sections saved several times), and the audience sees field codes and
  error codes instead of words.

## Decisions
- **PO (chat, 2026-12-05):** the full list of the acceptance findings, screen only, no
  state-machine rule change; page "Records" renamed "Dashboard" (no dashboard content added; the
  page's internal value stays `"Records"`, shown as "Dashboard", so 3b-1's key tests stay
  byte-identical), "Record" stays; D (no approval of an empty section) and co-signature from the co-signer's own
  screen go to the next spec, so this one only says, where a co-signer is picked from a list,
  that the co-signature is simulated in the demo.
- **PO (side chat, 2026-12-05): Medium kept, with one reinforcement** ("Sí, revisión media con
  ese refuerzo"). `ui/app.py` stays Medium (round cap 2), no High review; the one decision-level
  risk of this round is a button wired to the wrong transition, so (1) a key test clicks each
  named button and checks that it fires exactly its own transition (the trail's new action names
  and the new state): "Return with comment" never approves, "Approve section" never returns; and
  (2) a *PO acceptance* box does the same by hand in the browser, because `AppTest` does not
  drive the screen exactly like a browser. The state machine (High, unchanged), the trail and the
  unchanged text rule cover the rest; demo data only; raising the UI to High stays in the
  backlog, before real data.
- **C1 — the text rule stays as it is** (Claude). Spec 3b-1's text rule (DATA-13 (b), key test
  `test_ui_text_rule.py`) lets only string literals reach labels, headings and messages. The new
  words that depend on the record (field names, record and section, who acts, refusal words,
  confirmations) are shown with `st.text`, beside a literal heading or a widget whose literal
  label is hidden (`label_visibility="collapsed"`). Button labels are a closed list of literals
  (step 3). Not chosen: widening the checker to accept labels from a constant table (a weaker
  DATA-13 check right before the demo).
- **C2 — one decision at a time** (Claude, from finding C). A record's available actions are no
  longer stacked: a chooser "What do you want to do?" starts empty, and only the chosen action's
  inputs, signatures and its one named button are shown. Approve and return can never share a
  button label.
- **C3 — "who acts now" is read from the state machine** (Claude): `who_may_act` asks
  `available_transitions` for each demo user (the state machine's `_may_fire`), plus the section
  author of an open section. The UI still decides nothing (3b-1 C4).
- **C4 — refusal words before the call** (Claude, from finding 5): `invalid_params` carries no
  detail for blank or unchosen values, so before calling the state machine the screen checks that
  every value of the chosen action and the draft's Reason are filled; a missing one is refused
  as `missing_input` naming the fields in words, and nothing is called. Every other refusal keeps
  coming from the state machine, shown in words with its code below.
- **C5 — the run command:** a small script `scripts/run_ui` starts the app the way that works
  (`.venv/bin/python -m streamlit run ui/app.py`, from the repo root, bound to `127.0.0.1`, usage
  statistics off); plain `streamlit run ui/app.py` fails with `ModuleNotFoundError: capa`. The
  merged 3b-1 spec (DONE) is history and is not edited.

## Requirements
| ID | Part covered here | Verified by (criterion #) |
|----|-------------------|---------------------------|
| CA-r | Each action chosen alone, with its own named button that fires exactly its own transition; a return never approves; a refused click (each missing value, wrong role, bad date, unconfirmed second start) says why in words and saves nothing; "who acts now" from the state machine; viewing a past section changes nothing | 2, 3, 5, 8 |
| FDA-11 | The signatures an action needs grouped and named before signing; the co-signer picked from a list marked as simulated | 3, 8 |
| ISO-4.2.5 | Every section field named in the form; record, section "n of 6" and state named; the CAPA file downloads named by the CAPA id; the record list says event or CAPA and its state | 2, 3, 5, 8 |
| CA-a, RCA-1, REV-1 | A recorded agent answer shown as a readable report with every value, the raw answer kept below; still inert (3b-1 C2) | 2, 3, 5 |
| DATA-13 | The text rule unchanged (3b-1's key test byte-identical) and checked on the new screens, with hostile text in the chosen actions and the viewed sections | 4, 5 |

## Change
Names and signatures below are the public interface the key tests use; keep them exactly.

1. **`ui/labels.py`** (new, no Streamlit import; standard imports and `capa` only). All tables
   are read-only (`types.MappingProxyType`), with exactly the entries the key test
   `test_ui_labels.py` lists:
   - `SECTION_NAMES: Mapping[Section, str]` ("Problem and risk", "Containment", "Investigation",
     "Action plan", "Implementation", "Effectiveness").
   - `STATE_NAMES: Mapping[str, str]`, one entry per `EventState` and `CapaState` value; the state
     of the n-th section reads `"Section <n> of 6: <section name>"`.
   - `TRANSITION_NAMES: Mapping[str, str]`: one plain name per transition the UI offers (every
     transition but `cancel` and `assign_section_author`); every section approval is "Approve this
     section", `return_section` is "Return this section to its author, with a comment". A name
     holds "Return" exactly for the `return_*` transitions and "Approve" exactly for the
     `approve_*` ones except `approve_effectiveness_fail`.
   - `WRITE_SECTION = "write_section"`; `ACTION_NAMES = {WRITE_SECTION: "Write and save this
     section", **TRANSITION_NAMES}`.
   - `PARAM_NAMES: Mapping[str, str]`: the transition parameters' labels as the screen shows them
     (`risk_class` "Risk class", `owner_id` "Owner", …).
   - `CODE_WORDS: Mapping[str, str]`: one plain sentence per refusal code raised in `capa/` or
     `ui/` (`TransitionRejected`, `UiError`, `FormError`, `EventDetailsError`, found by the key
     test from the source) and `missing_input`.
   - `humanize(name) -> str` (underscores to spaces, first letter upper case);
     `field_label(name) -> str`: a form field's label, `FIELD_OVERRIDES` first, else `humanize`;
     a nested field `"<object>.<field>"` as `"<object label> — <field label>"`.
   - `refusal_words(code: str, detail: str = "") -> str`: `CODE_WORDS[code]`; for
     `invalid_params` whose detail is an event-details code, that code's words; for
     `missing_input`, `"Fill in first: "` and the comma-separated detail names in words
     (`PARAM_NAMES`, else `field_label`); an unknown code, `"The action was refused."`.
   - `plain_value(value) -> str`: `None` "—", `True` "yes", `False` "no", a list joined with
     `"; "`, an object as `"<Key>: <value>"` pairs joined with `"; "`, anything else `str`.
   - `answer_report(output: Mapping) -> tuple[tuple[str, object], ...]`: one block per output key,
     in order: `("table", (<Key>, rows))` for a non-empty list of objects (one row per object, keys
     humanized, values `plain_value`), else `("line", "<Key>: <plain_value>")`.

2. **`ui/workflow.py`:** add `who_may_act(machine, record_id: str) -> tuple[tuple[str, str],
   ...]`: for each demo user in `DEMO_USERS` order, `(user, "write_section")` when the record is a
   CAPA in a section state whose current revision is open and the user is that section's author
   (`section_authors`, else the owner), then `(user, transition)` for each of
   `available_transitions(machine, record_id, user)`; `()` for an unknown record. It reads only.

3. **`ui/app.py`:**
   - **Pages:** `st.sidebar.selectbox("Page", ("Records", "New event", "Record"), key="page",
     format_func=…)` with `"Records"` shown as "Dashboard" (the values stay 3b-1's).
     *Dashboard* (value `"Records"`): one `st.dataframe` with exactly the columns `Kind` ("Event" /
     "CAPA"), `Id`, `State`, `Risk class` ("—" for an event not yet triaged), events first; an empty
     store shows the column names. *Record*: the record chooser shows each id as
     `"<id> — event|CAPA — <state>"` (`format_func`; the value stays the id).
   - **Confirmation after reload (E):** a successful save, signed action or received event puts
     its message in `st.session_state["flash"]` before `st.rerun()`; the next run shows it once at
     the top of the page and removes it: `st.success("Draft saved.")` + `st.text("<capa id>:
     <section name>, revision <n>")`; `st.success("Signed and recorded.")` + `st.text("<record
     id>: <transition name>. Now: <state name>")`; `st.success("Event received.")` +
     `st.text("<event id>")`.
   - **"Where you are"** on every record: `st.subheader("Where you are")`; `st.text("<id> — CAPA,
     <risk> risk")` or `st.text("<id> — quality event")`; `st.text(STATE_NAMES[state])`; then
     from `who_may_act`: `"You may: <action names joined by '; '>"` for the current user,
     else `"Nothing for you to do here. Waiting for: <user label>: <action name>; …"`, else
     `"Nothing left to do on this record."`.
   - **Section navigator** (CAPA only, view only):
     `st.sidebar.selectbox("Section to view", (None, <the six sections>), key="view-<capa id>")`,
     shown as `"Current step"` and `"<n> of 6 <section name> (<now | approved | started | not
     reached>)"`. Choosing a section other than the current one shows `st.subheader("Viewing a
     section (read only)")`, its current revision (number, status, signers) and its content as a
     `Field` / `Value` table (`field_label`, `plain_value`), and nothing else below the header: no
     form, no action, no button. The order of work stays the state machine's.
   - **Named fields (B):** each section form field shows `st.text(field_label(<field>))` above its
     widget, whose literal label "Value" is hidden (`label_visibility="collapsed"`); each table
     shows its label above its editor; nested object fields show `"<object> — <field>"`.
   - **One decision at a time (C):** when the user has available transitions,
     `st.subheader("Decide")` and `st.selectbox("What do you want to do?", (None, *available),
     key="action-<record id>-<state>")`, shown as `"— choose one —"` and `TRANSITION_NAMES`; no
     submit button until an action is chosen; then only that action's parameters (keys unchanged:
     `param-<record id>-<transition>-<name>`), its signatures, its pending checks and exactly one
     button, `key="submit-<record id>-<transition>"`, labelled: "Approve section" (section and
     effectiveness-pass approvals), "Return with comment" (`return_section`,
     `return_from_closure`), "Approve closure", "Record as not effective", "Start effectiveness
     review", "Submit for closure approval", "Sign: correction verified", "Sign triage decision"
     (the four triage decisions).
   - **Signatures and checks grouped:** `st.markdown("**Signatures needed**")`, then one `st.text`
     per slot, numbered, with role, meaning and the signer (or "pick the signer" and the signer
     list); under a picked co-signer, `st.caption("Co-signature simulated in the demo: here the
     co-signer is picked from a list; in real use each person signs from their own screen.")`.
     The stub guards (3b-1 D6) inside one `st.expander("Checks not yet automated: check them by
     hand")`: `st.text("<n> check(s) pending")` and one `st.text` per guard name.
   - **Refusals in words:** every refusal shows `st.error("Refused")`, `st.text(refusal_words(code,
     detail))` and `st.code("<code> <detail>")`. Before any call, a chosen action with an unchosen
     or blank value, or a draft with a blank Reason, is refused as `missing_input` (C4) and
     nothing is called.
   - **Recorded agent answer:** under `st.subheader("Recorded agent answer")`, the 3b-1 caption and
     provenance line, then `answer_report(output)`: each line with `st.text`, each table with
     `st.text(<label>)` and `st.dataframe(rows)`; the raw output stays in
     `st.expander("Full answer (JSON)")` with `st.json`. Still no button, no trail entry.
   - **Downloads:** `file_name="<capa id>.json"` and `"<capa id>.html"`; keys and labels unchanged.
   - **Second start of a story:** when an event of that story already exists (`story_for`), the
     story shows `st.warning("This story has already been started.")`, `st.text("Started as:
     <event ids>")` and `st.checkbox("Start it again anyway", key="again-<story id>")`; *Start this
     story* without the tick shows a warning and receives nothing.
   - Everything else of 3b-1 step 6 holds: only a click acts, the text rule, no network, the
     store is the truth.

4. **`scripts/run_ui`** (new, executable, bash): from the repo root,
   `exec .venv/bin/python -m streamlit run ui/app.py --server.address 127.0.0.1
   --browser.gatherUsageStats false "$@"`; a comment says why plain `streamlit run` fails.

5. **Key tests:** copy the three files of *Key tests* byte for byte to their targets (all new).
   The 3b-1 key test copies (`tests/product/test_ui_app.py`, `test_ui_text_rule.py`,
   `test_ui_workflow.py`, `test_ui_stories.py`, `test_ui_forms.py`) stay byte-identical.

6. **Executor tests:** `tests/product/test_ui_app_extra.py` and `tests/product/test_ui_walk_extra.py`
   drive the old screens (no action chooser). Update them to choose the action first
   (`action-<record id>-<state>`), keeping every case and every assertion; a case removed or an
   assertion relaxed is a weakening (*Stop, never weaken silently*). New executor tests only as
   new files `tests/product/test_ui_*_extra.py`.

7. No other file changes. Every existing test other than the two files of step 6 passes unchanged.

## Agent card
none — no agent, prompt, model id, schema or tool changes; recorded answers are only shown
differently.

## Risk class
- `ui/app.py` — Medium (kept by the PO, *Decisions*) — as 3b-1 D7: the screen; here the risk is a
  button wired to the wrong transition or a person firing the wrong action (finding C), or stored
  text reaching Markdown. Each action is still checked by the High
  state machine (role, signers, guards) and recorded in the trail and *History* under its own
  name; the one-decision chooser, each named button's own transition (clicked one by one) and the text
  rule each have key tests, and a *PO acceptance* box checks the buttons by hand.
- `ui/labels.py` — Medium — the words shown for each action: a return named as an approval would
  mislead a decision, as in finding C. The table is pinned entry by entry by a key test, and the
  trail records the transition's own name.
- `ui/workflow.py` — Medium — unchanged class; `who_may_act` only reads, from the state machine.
- `scripts/run_ui` — Low — a start command; a wrong one fails at once in the PO's terminal.
Spec class: Medium · `/review` round cap: 2

## Key tests
Three new files, 35 test functions (12, 22, 1 in table order; with parameters, 93 collected
tests). Not required for Medium, done to check the tests: a throw-away reference implementation in
a temporary clone of `main` `0788ce0` (scratchpad, not committed), on which all three pass with
3b-1's key tests unchanged, and 17 hand mutations, all caught (*Spec-time record*).

| File | Target | Rule it guards (req. IDs) | Criterion # | sha256 |
|------|--------|---------------------------|-------------|--------|
| `key_tests/test_ui_labels.py` | `tests/product/test_ui_labels.py` | every refusal code in `capa/` and `ui/` (found in the source) has its own words; event-detail and missing-input details in words; the transition names pinned, approve and return never confused; section and state names ("n of 6"); every form field labelled, none "Value", unique per section; `plain_value`; the four recorded answers as reports holding every value, review gaps one row each; `who_may_act` along S1, equal to `available_transitions` per user, the assigned section author and not the owner, reading only (CA-r, FDA-11, ISO-4.2.5, CA-a, RCA-1, REV-1) | 2 | `7c6aaa94a22bdaffd40e50117a4c6c1c2d674d74cabf1f31581c06699fc38664` |
| `key_tests/test_ui_screens.py` | `tests/product/test_ui_screens.py` | the running app: every field of all six sections named; no submit button before a choice; each chosen action shows only its own named button (sections, effectiveness, closure, triage, correction); a return with a blank comment refused in words, then returned and never approved; approve moves on and confirms after the reload; each named button clicked fires exactly its own transition (trail actions, new state, and for a return a new open revision, for an approval the section signed): every section approval, `return_section` in each of the six sections, the effectiveness, closure and start buttons, the four triage decisions and the correction check; each required value left empty (13 cases) refused in words before any call, store unchanged; each signature line and pending check compared with `signature_slots` and `TRANSITIONS`; "Draft saved." after the reload, once; a blank Reason refused in words; wrong role and future date in words; the header (record, "n of 6", "You may", "Waiting for", "Nothing left"); the navigator view only, store unchanged; signatures grouped, co-signature note only on a picked co-signer, pending checks counted; the review answer as a report; downloads named by CAPA id; a second story start only after the tick; Dashboard columns and record list kinds and states (CA-r, FDA-11, ISO-4.2.5, CA-a, REV-1) | 3 | `ae1337b15c5ce1e82f8a778ccae9c33aea4e1316cd38e5b4fe61598ce3cbab5e` |
| `key_tests/test_ui_text_rule_screens.py` | `tests/product/test_ui_text_rule_screens.py` | hostile stored text (3b-1's `hostile_store`, imported from `test_ui_text_rule.py`) never in markup on the event, through both actions offered on the hostile CAPA's problem section, three users, and three navigator choices; still shown as text (DATA-13) | 4 | `9c4c6222fb2a27ea1b33a4a724f4bb6489fae62c37d1b0e25345614af5e0d9bf` |

Checklist (HARNESS.md → *Test strength*), per rule:
- **One decision at a time; approve and return never confused** (`app`, `labels`): (a) no
  choice vs. one choice; a blank comment vs. a filled one; (b) every action of every state the
  walk reaches, not only the first; (c) every button label of the closed list, every transition
  name, approve and return each in two places (section, closure); (d) `missing_input` and the
  state machine's own refusals, each from its own input; (e) each button's key and label checked
  together; the trail's new action names read, not only the state, after a click on each of the
  named buttons in every state that offers it (PO reinforcement; critique finding 1).
- **Words, not codes** (`labels`, `app`): (a) not applicable (no limit); (b) every code found in
  the source, every field of every section, every key of every recorded answer, every user;
  (c) every code, every event-detail code as detail, one and several missing values, each
  required value of each kind (choice, person, yes/no, text) left empty in the app; (d) the
  unknown code's fallback; (e) review gap rows checked by their own code, severity and location.
- **Where am I; navigator view only** (`workflow`, `app`): (a) the current section vs. the one
  before and after; (b) a later section (investigation) and a later user; (c) each of "You may",
  "Waiting for", "Nothing left"; each navigator status; (d) not applicable; (e) the section author
  set apart from the owner; the store compared byte for byte.
- **Confirmation once; second start needs a tick** (`app`): (a) the run after the action and the
  run after that; (b) a second story after the first; (c) saved, signed, received; (d) not
  applicable; (e) the started event ids by value.
Mutation sweep (spec time): none — no High module.
Oracle: none — no High module.

## Spec-time record
- Reference implementation (scratchpad clone of `0788ce0`; its `ui/` files and the mutation script
  kept in `logs/critique/ui-screen-fixes/reference/`, git-ignored): the three key tests pass (93
  tests), and so do 3b-1's key tests, unchanged. The full suite on it fails only in the executor
  tests of *Change* step 6, which drive the old screens: 5744 passed, 4 failed (`test_ui_app_extra.py` 1, `test_ui_walk_extra.py` 3, all on
  the missing action chooser).
- 17 hand mutations, each applied alone, all caught (`reference/hand_mut.py`): the return button
  labelled "Approve section"; the chooser without its empty first option; no flash message; the
  navigator still showing actions; a second start without the tick; `return_section` named
  "Approve this section"; `who_may_act` using the owner instead of the section author (first a
  survivor; the test now assigns another author); downloads named `capa.html`; blank text values
  not caught before the call; event-detail words dropped; the co-signature note reworded; field
  names not shown; the button firing the first available transition instead of the chosen one;
  "Approve section" at investigation firing a return (the critique's example); "Return with
  comment" at implementation firing an approval; unchosen values not caught before the call;
  only the first pending check listed. One more, on an earlier version of the tests: the "Return
  with comment" click doing nothing.

## Critique
Codex, read-only, round 1 (`logs/critique/ui-screen-fixes/sc-ui-screen-fixes.md`; prompt
`sc-ui-screen-fixes-prompt.md`). The PO's reinforcement (*Decisions*) was already in the draft.
1. Blocking — the button test did not click `approve_investigation`, `approve_action_plan`,
   `approve_implementation`, nor `return_section` outside three sections; code that swaps one of
   those would pass: accepted. Every section approval and `return_section` in all six sections
   are clicked; a return must open a new revision, an approval must sign the section. The
   critique's example (approve at investigation firing a return) is now caught.
2. Blocking — `ui/app.py` (and `ui/labels.py`) should be High, since the state machine cannot
   see a valid but wrong transition: decided by the PO before the critique (Medium kept with the
   reinforcement: every named button clicked and checked against the trail, and a browser box).
   Shown to the PO again with this finding at approval.
3. Blocking — the executor may replace a key-test copy only after an amendment, so step 5's
   replacement of two 3b-1 copies could not be followed: accepted, solved without a rule
   change. The page keeps its value `"Records"` and is only shown as "Dashboard"; 3b-1's
   `test_ui_app.py` and `test_ui_text_rule.py` stay byte-identical, and the new hostile-text case
   is its own key test, `test_ui_text_rule_screens.py`.
4. Should fix — C4 promises every empty value is refused before the call, tested only for a
   comment and the Reason: accepted; 13 cases, one per required value of each kind.
5. Should fix — signature lines and guard names only counted; `scripts/run_ui` untested:
   accepted for the first (each line compared with `signature_slots`, each name with
   `TRANSITIONS`); rejected for the script (class Low; the PO starts the app with it in criterion
   8, where a wrong command fails at once).
6. Should fix — "every other existing test passes unchanged" ambiguous next to step 6; criterion
   7's wording: accepted; step 7 names the exception, criterion 7 says it prints only `exit 1`
   (as in 3b-1: `grep -v` with no line left exits 1).
7. Minor (in the DATA-13 answer) — the hostile test claimed "every chosen action": accepted; it
   now says what it covers (both actions on the hostile CAPA, three users, three navigator
   choices) and checks it chose two actions.

## Files to read
- `CLAUDE.md` → *Product rules*; `specs/2026-12-04-streamlit-ui.md` (3b-1, Change step 6, C2, C4,
  D6, D7)
- `logs/critique/streamlit-ui/po-acceptance-findings.md`
- `ui/app.py`, `ui/workflow.py`, `ui/forms.py`, `ui/stories.py`; `capa/state_machine.py`
  (`TRANSITIONS`, `TransitionRejected`), `capa/event_details.py`, `capa/model.py`
- `specs/ui-screen-fixes/key_tests/`

## Files to change
- `ui/labels.py` (new), `ui/workflow.py`, `ui/app.py`
- `scripts/run_ui` (new)
- `tests/product/test_ui_labels.py`, `tests/product/test_ui_screens.py`,
  `tests/product/test_ui_text_rule_screens.py` (new, copies)
- `tests/product/test_ui_app_extra.py`, `tests/product/test_ui_walk_extra.py` (step 6); new
  `tests/product/test_ui_*_extra.py` files, if any
- `specs/ui-screen-fixes/` is this spec's own folder: never edited by the executor

## Outside git
none

## Acceptance criteria
`$BASE` = the merge base with `main`; `py` = `.venv/bin/python`.

| # | Command | Expected result | Req. IDs | On BASE |
|---|---------|-----------------|----------|---------|
| 1 | `scripts/check --base $BASE` | `RESULT: PASS`, nothing new vs. BASE | harness | PASS |
| 2 | `py -m pytest -q -p no:cacheprovider tests/product/test_ui_labels.py` | all pass, 0 skipped | CA-r, FDA-11, ISO-4.2.5, CA-a, RCA-1, REV-1 | FAIL (no file) |
| 3 | `py -m pytest -q -p no:cacheprovider tests/product/test_ui_screens.py` | all pass, 0 skipped | CA-r, FDA-11, ISO-4.2.5, CA-a, REV-1 | FAIL (no file) |
| 4 | `py -m pytest -q -p no:cacheprovider tests/product/test_ui_text_rule_screens.py` | all pass, 0 skipped | DATA-13 | FAIL (no file) |
| 5 | `py -m pytest -q -p no:cacheprovider tests/product/test_ui_app.py tests/product/test_ui_text_rule.py`, and `git diff --quiet $BASE..HEAD -- tests/product/test_ui_app.py tests/product/test_ui_text_rule.py` | all pass, 0 skipped; the diff command exits 0 (3b-1's key tests unchanged) | CA-r, CA-a, ISO-4.2.5, DATA-13 | PASS |
| 6 | For each row of *Key tests*: `shasum -a 256` of the target | equal to the digest in *Key tests* | harness | FAIL (targets missing) |
| 7 | Block 7 below | prints only `exit 1` (no file outside the list) | harness | PASS |
| 8 | (PO) *PO acceptance* below, on the branch, `scripts/run_ui` with `CAPA_UI_DB` set to a new file | every box ticked | CA-r, FDA-11, ISO-4.2.5, CA-a | n/a — PO check |

Block 7 (scope: every changed file is in *Files to change*, or is this spec and its files):
```
git diff --name-only $BASE..HEAD | grep -v -x -E 'ui/(labels|workflow|app)\.py|scripts/run_ui|tests/product/test_ui_(labels|screens|text_rule_screens)\.py|tests/product/test_ui_[a-z_]+_extra\.py|specs/2026-12-05-ui-screen-fixes\.md|specs/ui-screen-fixes/key_tests/test_[a-z_]+\.py'; echo "exit $?"
```

## PO acceptance
Started with `CAPA_UI_DB="$PWD/data/po-screens-<date>.sqlite3" scripts/run_ui` from the repo root.
- [ ] Page list shows *Dashboard*, *New event*, *Record*; on an empty store the Dashboard shows its
  column names.
- [ ] Start story S1 twice → the second time the page says it was already started and starts it
  only after "Start it again anyway" is ticked.
- [ ] As `U01`, triage S1 (choose "Open a CAPA", owner `U02`) → only one button, "Sign triage
  decision"; after it, a green "Signed and recorded." stays visible.
- [ ] As `U02`, the problem-and-risk form names every field (Problem statement, Severity (1-5),
  …); *Save draft* with no Reason → "Fill in first: Reason"; with a Reason → "Draft saved." stays
  visible.
- [ ] As `U01` on the same CAPA → "Where you are" names the CAPA, "Section 1 of 6: Problem and
  risk" and what `U01` may do; choose "Return this section…" → only "Return with comment"; return
  with a comment → the section is back with `U02`, not approved; then approve it → "Approve
  section" moves it to "Section 2 of 6: Containment".
- [ ] Each button does what it says (PO reinforcement), on a new S1 CAPA as `U01`: at containment
  choose "Return this section…", type a comment, press "Return with comment" → *History*'s last
  line is `return_section` and the page still says "Section 2 of 6: Containment"; then, once
  `U02` has saved the draft again, choose "Approve this section", press "Approve section" →
  *History*'s last line is `approve_containment` and the page says "Section 3 of 6:
  Investigation". Never the other way round.
- [ ] In the sidebar, "Section to view" → *1 of 6 Problem and risk (approved)* shows its content
  read only, with no buttons; back to "Current step".
- [ ] At investigation (S1), the recorded RCA answer reads as lines and a table; the full JSON is
  folded below.
- [ ] Download JSON and HTML → files named `CAPA-0001.json` and `CAPA-0001.html` (the id of the
  CAPA).
- [ ] At closure approval (S1, high risk) choose "Approve closure" → "Signatures needed" lists
  each signature, the co-signer list carries the "Co-signature simulated in the demo" note, and
  the pending checks are folded in one box.

## Out of scope
- D (no approval of an empty section) and the co-signature from the co-signer's own screen: the
  next spec, *State machine: no approval of an empty section; co-signature from the co-signer's
  own screen* (the open-work list).
- "Press Enter to apply" under text inputs (Streamlit's own hint); a button to copy the agent's
  triage proposal into the form; the order of revisions in the sections table; grey ticked
  checkboxes (the open-work list *Small UI items from the 3b-1 acceptance*).
- The stale return with two browser tabs (the open-work list *UI: stale return with two tabs*): the
  new chooser key carries the state, but this spec claims and tests no fix.
- A user manual; dashboard content beyond the record list.
