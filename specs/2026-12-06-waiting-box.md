# "Waiting for you" box on the Dashboard (without the co-signature)

Date: 2026-12-06 · Status: DONE (merged aff3825 fast-forward, 2026-12-06, after PO acceptance: 6 of 6 boxes pass)
Critique: round 1 done (Codex, 2026-12-06, `logs/critique/waiting-box/sc-waiting-box.md`, spec and
requirement critique in one run: 3 marked blocking, 1 should fix, 2 minor; 3 accepted, 3 not — *Critique
findings* below)

## Problem
To find out whose turn it is, a person has to open every record on the Record page and read its
"Where you are" header. The Dashboard lists all records but says nothing about what the chosen
user should do. In a demo with five users and several records, nobody sees their own to-do list.

## Why now
- What this unblocks or solves now: the weekend demo (2026-12-05/06): each demo user opens the
  Dashboard and sees what is theirs to do. The PO split the box out of the co-signature item to
  have it before the demo: "hacer solo esto? * un recuadro "Waiting for you" en el Dashboard de
  cada usuario, con lo que le toca hacer" (chat, 2026-12-06).
- What happens if it is not done: during the demo the presenter opens record after record, user
  after user, to find who acts next; the box waits for the co-signature spec, after the demo.

## Decisions
PO (chat): **D1 — box only:** the box comes now; the HoQ co-signature from the HoQ's own screen
("Co-sign", "Refuse co-signature") stays in its the open-work list item, after the demo (2026-12-06,
quoted above). **D2 — content of the box** (decision (a) of that item, 2026-12-05): on the
Dashboard of every user, each record and what that user may do now (write, approve, return…).
Here "may do" is indicative (C1): who the state machine lets act by state, role and assignment;
the click is still checked in full by `StateMachine.fire`.

Claude's choices, open at approval:
- **C1 — the box is `who_may_act` filtered to one user, nothing else.** `ui.workflow.who_may_act`
  already gives, per record, the users the state machine lets act now and the author of the open
  section; the "Where you are" header (spec ui-screen-fixes) reads it too, so the box and the
  header can never disagree. A new function `ui.workflow.waiting_for` filters it to one user; the
  screen only writes its lines. When the co-signature spec adds "co-sign" to `who_may_act` (and
  its plain name to `ui.labels.ACTION_NAMES`), the box shows it with no change here.
- **C2 — co-signature steps are the QAM's task until the co-signature spec.** `who_may_act` names
  only the user who fires a transition; a co-signer is picked on that user's screen. So at a step
  that needs the HoQ's co-signature (closure of a high-risk CAPA, for example) the box shows the
  task to the QAM only, not to the HoQ. The HoQ does see the approvals the HoQ fires (a section
  whose author is the QAM).
- **C3 — lines of text, not a table.** One plain-text line per record, above the record list.
  Plain text keeps stored values out of markup (DATA-13), and a table above the record list would
  move it from the first table of the page, which a key test of ui-screen-fixes reads
  (`test_the_dashboard_and_record_list_say_kind_and_state`, `at.dataframe[0]`).
- **C4 — no button.** A line does not open the record (choose it on the Record page, as today) and
  carries no decision button, so Loop 21's click-to-trail key test has nothing to click here; the
  walk key test checks the box after every signed step instead.
- **C5 — order:** the record list's (events, then CAPAs, each in store order); within a line, the
  actions in `who_may_act`'s order.

**Open question for the PO (Q1).** `who_may_act` reads roles and assignments, not what a section
holds. Right after a CAPA opens, the QAM's box already says "Approve this section; Return this
section to its author, with a comment", although nothing is written yet and the state machine
refuses both until the author saves (APR-1, APR-2, Loop 22; the refusal shows in words). The
"Where you are" header says the same today. This spec keeps it (the box shows exactly what the
header shows). The alternative, listing an approval or a return only once there is saved content,
changes `who_may_act`, the header and two key tests of ui-screen-fixes: a larger spec.

## Critique findings
Codex, read-only, 2026-12-06 (`logs/critique/waiting-box/sc-waiting-box.md`):
1. *Blocking — UI-1 says "may act now", APR-1/APR-2 refuse some of those actions.* Accepted: UI-1
   and D2 now call the list indicative (state, role, assignment), not the final authorization;
   the content question stays Q1 for the PO.
2. *Blocking — `ui/app.py` should be High (a module takes its highest part's class).* Not accepted:
   the PO kept `ui/app.py` Medium with its decision controls (3b-1 D7, kept in ui-screen-fixes);
   this spec adds only a display and touches no control. The PO may decide otherwise here.
3. *Blocking — a button added to the Dashboard would pass.* Accepted: the screen key test now
   checks that the main area holds only subheaders, text and the one table, and no widget.
4. *Should fix — an early `()` for an unknown user would pass.* Accepted: the key test checks that
   `who_may_act` is asked about every record, once, in order, for each unknown id; Change step 1
   says so.
5. and 6. *Minor — criteria 6 and 7 do not exercise the change.* Not changed: both are already
   marked `harness` (integrity and scope), not counted as UI-1 coverage.

## Requirements
| ID | Part covered here | Verified by (criterion #) |
|----|-------------------|---------------------------|
| UI-1 | All of it: the box per user, built only from `who_may_act`; empty box text; order; reads only; co-signature step shown to the actor only | 2, 3, 4, 8 |
| DATA-13 | Part (b): the box's lines are shown as plain text (`st.text`), never as markup | 1, 3 |
| ISO-4.2.5 | The record list stays the same table under the box | 3, 5 |

## Change
1. `ui/workflow.py`: add the public function
   `waiting_for(machine, user_id: str) -> tuple[tuple[str, tuple[str, ...]], ...]`.
   For each record id in `tuple(machine.events) + tuple(machine.capas)` (the record list's order),
   it calls `who_may_act(machine, record_id)` once per record, in that order, also for an id that
   is not a demo user. `who_may_act` is the module-level name of `ui.workflow`, looked up when
   `waiting_for` runs, so a test can replace it with `monkeypatch.setattr(ui.workflow,
   "who_may_act", …)`. It keeps, in the order given, every action of a pair whose user is
   `user_id`. A record with at least one kept action gives one entry `(record_id, actions)`; a
   record with none gives nothing. No other rule: no role, state, content or user check of its
   own; an id that is not a demo user gives `()`. It reads only: it saves nothing, fires nothing
   and changes neither the machine nor the store. `who_may_act` and `available_transitions` stay
   as they are.
2. `ui/app.py`, Dashboard page (the page value `"Records"`, shown as "Dashboard"): right after
   `st.subheader("Dashboard")`:
   - `st.subheader("Waiting for you")`;
   - call `waiting_for(machine, user_id)` exactly once per render, with the chosen demo user;
     `waiting_for` is imported by name from `ui.workflow` in the existing import line, like the
     other functions (so a test can replace it with `monkeypatch.setattr(ui.workflow,
     "waiting_for", …)`);
   - no entry: one `st.text("Nothing is waiting for you.")`;
   - otherwise one `st.text` per entry, in the order given:
     `f"{record_id} — {kind} — {STATE_NAMES[record.state.value]} — you may: {actions}"`, where
     `record` is `machine.events.get(record_id) or machine.capas.get(record_id)`, `kind` is
     `"CAPA"` for a `CapaRecord` and `"event"` otherwise, `actions` is the actions' plain names
     `ui.labels.ACTION_NAMES[action]` joined by `"; "`, and each `—` is U+2014 with one space on
     each side;
   - then `st.subheader("All records")`, then the existing record table, unchanged.
   The page writes no other `st.text` in the main area (a flash message after a click elsewhere
   excepted), no markup with a stored value, and no new widget or button. The Record and New
   event pages do not change.
3. Copy the key tests byte for byte (*Key tests*).
4. Optional: own extra tests in `tests/product/test_waiting_*_extra.py`, each marked
   `@pytest.mark.req("UI-1", …)`.
Nothing else changes: no file under `capa/`, `ui/labels.py`, `ui/forms.py`, `ui/stories.py`,
`scripts/`, or an existing test.

## Agent card
none

## Risk class
- `ui/workflow.py` (`waiting_for`) — Medium — it reshapes `who_may_act`'s output per user; a wrong
  line (a missing, extra or wrong task) is caught later: the state machine refuses any action the
  user may not take, and the record's "Where you are" header shows `who_may_act` directly. It
  decides, signs and records nothing. Not Low, because a missing task in a demo is a silent miss
  (in doubt, the higher class).
- `ui/app.py` (the box) — Medium — the same reason: it writes `waiting_for`'s entries as text and
  adds no widget. The module also holds the decision controls; the PO kept it Medium with them
  (3b-1 D7, ui-screen-fixes *Decisions*, 2026-12-05), and this spec does not touch them.
Spec class: Medium · `/review` round cap: 2

## Key tests
| File | Target in tests/ | Rule it guards (req. IDs) | Criterion # | sha256 |
|------|------------------|---------------------------|-------------|--------|
| `specs/waiting-box/key_tests/test_waiting_for.py` | `tests/product/test_waiting_for.py` | `waiting_for` = `who_may_act` filtered to one user, in record-list order, nothing else; reads only (UI-1) | 2 | `06d7b6af06198131a6c8f54207972b78d4096bb9135244612489467337f114d4` |
| `specs/waiting-box/key_tests/test_waiting_box_screen.py` | `tests/product/test_waiting_box_screen.py` | The box writes exactly `waiting_for`'s entries for the chosen user, as plain text, above the unchanged record list; empty text; rendering changes nothing (UI-1, DATA-13, ISO-4.2.5) | 3 | `19a73630d15048564b264167feed40e47f46c62edb5a5fd5e8430652dc7b9098` |
| `specs/waiting-box/key_tests/test_waiting_box_walk.py` | `tests/product/test_waiting_box_walk.py` | Through a whole CAPA (story S1), after each signed step or saved draft, every user's box equals `who_may_act` for that user; a step with the HoQ's co-signature is the QAM's task only (UI-1) | 4 | `7310e2f8365d1a45104d2c66d7d6ae4d3cf545913815347438433ce76fc7a0c9` |

Checklist: rule UI-1 (both modules) — (a) no numeric limit; the edges are zero, one and several:
an empty store (`test_an_empty_store_has_nothing_waiting_for_anyone`,
`test_an_empty_store_says_nothing_is_waiting_once`), a record with no pair (QE-0002 in the fake),
a record with pairs for other users only (QE-0003 for U01 in the fake; CAPA-0002 for U02 in the
real store), one action (U02), several (U01: four triage decisions) · (b) the user's record first
and later (fake: QE-0001 first for U01 and U03, CAPA-0001 later for U01; real: CAPA-0002 last for
U03), the user's pair first and after another user's pair (fake: U03 at positions 1 and 3 of
QE-0001 around U01; U01 at 1 and 3 of CAPA-0001 around U05) · (c) every demo user U01–U05, each
with a different result (fake and real tests); near-miss ids `U06`, `u01`, `U0`, `""`, `"U01 "`
give `()` and still ask `who_may_act` about every record, once, in order; both kinds (event, CAPA); every one of the 17 transitions' and "write" plain names
reached on screen (walk: triage, six approvals, both effectiveness results, return, start, submit,
closure approval and return from closure; screen fake: correction verified) · (d) no error code:
`waiting_for` and the box refuse and raise nothing; an unknown user gives `()` (tested in (c)) ·
(e) the record id differs from its position (screen fake: CAPA-0002 first, QE-0001 second); the
user asked for is the chosen one, not the default U01 (screen fake asks only for U04); two records
in different states on one screen, so a swapped state name fails (screen fake: CAPA-0002 and
QE-0001); kind per record (event and CAPA lines side by side). No widget: the Dashboard's main area holds
only subheaders, text lines and the one table (`test_the_box_comes_before_the_record_list_which_stays_the_same`). Single source of truth: the fake
`who_may_act` (pairs the state machine would never give) and the fake `waiting_for` check that
each layer uses the one below it and adds nothing; the plain names come from `ui.labels`
(`STATE_NAMES`, `ACTION_NAMES`, imported by the walk test; literal strings in the screen test).
Mutation sweep (spec time): none — no High module. Eight hand mutations on Claude's throw-away
reference implementation (temporary clone of `main` at `67e1eef`, never committed; key tests 10
of 10 pass on it, and with the 105 existing UI tests 115 of 115): only the first action per record;
`available_transitions` instead of `who_may_act`; the screen computing its own list instead of
calling `waiting_for`; CAPAs before events; the raw state value instead of its plain name; the
QAM seeing every action; after the critique, an early `()` for an unknown user and a button on
the Dashboard — all eight caught. On `main` the three files fail (import error; 4 of 5
fail, the "changes nothing" test passes; 1 of 1 fails).
Oracle: none — no High module.

## Files to read
- `CLAUDE.md` → *Product rules*; this spec; `DOMAIN_MODEL.md` §10.9 (UI-1)
- `ui/workflow.py` (`who_may_act`, `available_transitions`), `ui/app.py` (`main`, `_where_you_are`),
  `ui/labels.py` (`STATE_NAMES`, `ACTION_NAMES`)
- `specs/waiting-box/key_tests/`; `tests/product/test_ui_screens.py` (helpers, Dashboard test)

## Files to change
- `ui/workflow.py`, `ui/app.py`
- `tests/product/test_waiting_for.py`, `tests/product/test_waiting_box_screen.py`,
  `tests/product/test_waiting_box_walk.py` (new, copies)
- `tests/product/test_waiting_*_extra.py` (new, optional, step 4)
- `specs/waiting-box/` is this spec's own folder: never edited by the executor

## Outside git
none

## Acceptance criteria
`$BASE` = the merge base with `main`; `py` = `.venv/bin/python`.

| # | Command | Expected result | Req. IDs | On BASE |
|---|---------|-----------------|----------|---------|
| 1 | `scripts/check --base $BASE` | `RESULT: PASS`, nothing new vs. BASE | harness, DATA-13 | PASS |
| 2 | `py -m pytest -q -p no:cacheprovider tests/product/test_waiting_for.py` | all pass, 0 skipped | UI-1 | FAIL (no file) |
| 3 | `py -m pytest -q -p no:cacheprovider tests/product/test_waiting_box_screen.py` | all pass, 0 skipped | UI-1, DATA-13, ISO-4.2.5 | FAIL (no file) |
| 4 | `py -m pytest -q -p no:cacheprovider tests/product/test_waiting_box_walk.py` | all pass, 0 skipped | UI-1 | FAIL (no file) |
| 5 | `py -m pytest -q -p no:cacheprovider tests/product/test_ui_app.py tests/product/test_ui_text_rule.py tests/product/test_ui_labels.py tests/product/test_ui_screens.py tests/product/test_ui_text_rule_screens.py`, and `git diff --quiet $BASE..HEAD -- 'tests/product/test_ui_*.py'` | all pass, 0 skipped; the diff command exits 0 (the earlier UI key tests unchanged) | ISO-4.2.5, CA-r, DATA-13 | PASS |
| 6 | For each row of *Key tests*: `shasum -a 256` of the target | equal to the digest in *Key tests* | harness | FAIL (targets missing) |
| 7 | Block 7 below | prints only `exit 1` (no file outside the list) | harness | PASS |
| 8 | (PO) *PO acceptance* below, on the branch, `scripts/run_ui` with `CAPA_UI_DB` set to a new file | every box ticked | UI-1 | n/a — PO check |

Block 7 (scope: every changed file is in *Files to change*, or is this spec and its files):
```
git diff --name-only $BASE..HEAD | grep -v -x -E 'ui/(workflow|app)\.py|tests/product/test_waiting_(for|box_screen|box_walk)\.py|tests/product/test_waiting_[a-z_]+_extra\.py|specs/2026-12-06-waiting-box\.md|specs/waiting-box/key_tests/test_[a-z_]+\.py'; echo "exit $?"
```

## PO acceptance
Start the app from the branch's worktree with a new database in your home folder (Loop 22: the
worktree's `data/` could not be created), for example
`CAPA_UI_DB="$HOME/waiting-box-check.sqlite3" scripts/run_ui`. Change the user with "Demo user"
in the sidebar.
- [ ] Dashboard, every demo user (U01 to U05) → a "Waiting for you" heading with "Nothing is
      waiting for you."; below it "All records" with the usual table.
- [ ] As U01, "New event" → "Start this story" for S1 → back on the Dashboard, U01 sees one line
      `QE-0001 — event — Triage review — you may: …` with the four triage decisions; U02 to U05
      see "Nothing is waiting for you."
- [ ] As U01, on the Record page, QE-0001: open a CAPA (risk class high, a rationale, owner U02)
      and sign → Dashboard: U02 sees `CAPA-0001 — CAPA — Section 1 of 6: Problem and risk — you
      may: Write and save this section`; U01 sees the same CAPA with "Approve this section; Return
      this section to its author, with a comment" (see Q1); U03, U04 and U05 see nothing waiting.
- [ ] As U02, CAPA-0001: "Use the prepared draft", a reason, "Save draft"; as U01 approve the
      section → Dashboard: the CAPA's lines now say "Section 2 of 6: Containment".
- [ ] For one user and one record, open the record on the Record page: the "Where you are" header
      ("You may: …") names the same actions as that user's line on the Dashboard.
- [ ] The box has no button; looking at the Dashboard as every user adds no line to the record's
      History.

## Out of scope
- The HoQ co-signature from the HoQ's own screen ("Co-sign", "Refuse co-signature", the pending
  step) — the open-work list item, after the demo; it adds the co-signature to `who_may_act` and its
  plain name to `ui.labels.ACTION_NAMES`, and the box then shows it with no change here.
- Listing an approval or a return only once the section holds saved content (Q1).
- A link or button from a line to its record; a count, a badge or a notification.
- Charts, overdue and soon-due items (the open-work list, *CAPA dashboard*).
- The Record page's "Where you are" header and every other page: unchanged.
