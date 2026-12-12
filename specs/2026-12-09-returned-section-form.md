# UI: a returned section's form starts from its earlier revision

Date: 2026-12-09 · Status: DONE (merged `--ff-only` at `0fc1053`, PO, chat, 2026-12-09, "Sí,
fusiona"; `/review` round 1 APPROVE MERGE). Approved: PO, chat, 2026-12-09, "Sí, apruebo"; P1
decided, UI-3 shown in full; critique done
Critique: done (Codex, read-only, 2026-12-09; key tests, reference implementation, hand mutations
and the UI-3 text; 7 answers: 4 accepted (one in three parts), 1 rejected, 1 agreement, 1 accepted
with 2–3; `logs/critique/returned-section-form/sc-r1.md`, verdicts in *Critique*). One round
(Medium: round cap 2).

## Critique (Codex, 2026-12-09)
Numbered as in `logs/critique/returned-section-form/sc-r1.md`.
- *1 — criterion 5 carries UI-3 but passes on BASE.* **Accepted:** criterion 5 is now a
  non-regression row with DATA-13 only; criteria 2–4 test the change.
- *2, 3 and 7 — no key test has two CAPAs, so a rule that looked at every CAPA's revisions would
  pass, and the checklist's claim (e) "another record" was not true.* **Accepted:** new key test
  `test_a_revision_of_another_capa_is_never_copied` (two CAPAs, each with containment returned
  once and its own mark, both shown); hand mutation M13 (any CAPA's revision) is caught.
- *4 — `ui/app.py` should be High: a wrong copy, once saved and signed, is a wrong record that no
  later step catches.* **Rejected:** the PO set `ui/app.py` to Medium in 3b-1 (D7) and kept it in
  `agents-in-ui` (P10) and `ui-acceptance-fixes` (critique 4). A copy becomes a record only after
  two people read it: the author sees every field in the form and must give a reason to save it,
  and the approver signs it after reading it (the read-only section view and the export show the
  stored content). "Use the prepared draft" already fills a form from data that is not the
  person's, under Medium. The rule that guards the record (only a saved draft is stored; the
  state machine's `section_empty`) is unchanged and checked by criterion 4. The PO may still
  raise it.
- *5 — M12 verdict.* Agreement: equivalent (an earlier revision is never open).
- *6a — after "Use the prepared draft" the "Filled in" line would still be shown.* **Accepted:**
  the line is shown only while the form shows the copy (*Change* 1, C2); the story test checks it
  is gone after the click; hand mutation M14 is caught.
- *6b — "no saved content" is not defined.* **Accepted:** UI-3 and P1 say it: the stored content
  is exactly `{}`; any other stored content is a saved draft.
- *6c — UI-3 cites SOP §7.9.7 (c), which this spec does not implement.* **Accepted:** UI-3 cites
  §7.9.7 (b); (c) stays with its backlog item (*Out of scope*).
- *6d — "Agents propose, humans decide and sign".* No contradiction found.

## Problem
In the PO's browser acceptance of spec `agents-in-ui` (2026-12-09) the QAM returned the
containment section from closure approval for review gap CT-4. The new revision of that section
opened empty, so `ui/app.py` `_section_form` showed an empty form and the PO retyped the whole
section to change one point (`data/po-acceptance-agents-in-ui-20261209.sqlite3`: containment
revision 1 signed, revision 2 signed after the retyping). The same happens after a return by the
section's approver (`return_section`) and after a failed effectiveness check (the investigation
opens again). The state machine is right to open an empty revision (SOP §14.3: the signed revision
stays unchanged, the new one references it); what is missing is a form that starts from the
earlier revision.

## Why now
- What this unblocks or solves now: the clean screen recording of the live agents
  (the open-work list → *Clean demo recording of the live agents*), whose scene "sections returned and
  fixed" would otherwise show an empty form and a full retyping; its frames also become the user
  manual screenshots.
- What happens if it is not done: every return makes the author retype a whole section, with the
  risk of losing or changing what was already signed; the demo shows that as the normal way.

## Decisions
- **P1 — The form starts from the latest earlier revision of the same section, signed or
  returned.** *(decided: PO, chat, 2026-12-09, "Firmada o devuelta")* When the current revision
  of the section has no saved content (its stored content is exactly `{}`; any other stored
  content is a saved draft), the form starts from the content of the latest
  earlier revision of that section of that CAPA (highest revision number below the current one)
  whose status is `signed` or `returned`. After a return from closure or a failed effectiveness
  check that revision is signed; after a return by the section's approver (`return_section`) it
  is returned: the section was never signed, and the rejected content is what the author must
  fix. Never an open revision (a draft), another section or another record. *Why:* the return
  from closure (the PO's case) and the approver's return are both fixed; copying only signed
  revisions would leave the approver's return with an empty form, as today. *Not chosen:* signed
  only.
  *Facts behind it (code on `main` `da9519d`):* an earlier revision is never open: the state
  machine opens a new revision only when the current one is signed or returned
  (`_open_revision`, `return_section`); and it is never empty: a section cannot be approved empty
  (`section_empty`) nor returned empty (`nothing_to_return`).

Points the PO heard before the spec (2026-12-09), settled here:
- **P2 — Triage S/O prefill (problem and risk, triage rules 0.14).** Today the form fills
  severity S (counted) and occurrence O from the signed triage when the current revision has
  none. With the copy, the check reads the content the form starts from: a copied S or O is kept;
  only an S or O that the copied content leaves empty comes from the triage. The line "From the
  signed triage: S …, O …. Change them only with a reason." is shown as today. Under rules 0.13
  nothing comes from the triage (as today).
- **P3 — "Use the prepared draft" (demo stories) works as today:** pressing it replaces the form,
  copied or not, with the story's draft; saving stores that draft.
- **P4 — Re-signing unchanged content.** With the copy, a person can save the earlier content
  unchanged and have it signed again. That was already possible by retyping it, so it is no new
  risk. The change is only what the form shows first: showing it stores, signs and changes
  nothing. The copy is kept only when the section's author presses "Save draft" with a reason
  (as for any draft; an empty reason is refused, as today). Until then the current revision stays
  empty, and its approval is refused with `section_empty` (unchanged state machine guard).
  Signatures, guards, transitions, the audit trail and stored data are unchanged. SOP §7.9.7 (c)
  already expects an author to "confirm in writing, with the reason, that the signed revision
  still holds, or change it": saving the copy unchanged with a reason is that confirmation.

Claude's choices, open at approval:
- **C1 — Every case that opens a section with an earlier revision gets the copy:** the approver's
  return, the return from closure, and the failed effectiveness check (the investigation opens
  again; when the effectiveness review comes again, it starts from the failed check's signed
  content). `_section_form` is generic; one rule for every section is simpler to explain and to
  test. The author changes what needs changing.
- **C2 — One line says where the form came from:** above the form's fields, only while the form
  shows the copy (not after "Use the prepared draft"): `Filled in from revision <N> (<signed | returned>). Not
  saved until you press Save draft.` It tells the author the content is a starting point, and
  that the approver will refuse an unsaved section.

## Requirements
UI-3 is new, written into `DOMAIN_MODEL.md` §10.9 (working tree; committed with the approval).
Text as written there:

| ID | Source | Requirement |
|---|---|---|
| UI-3 | SOP §7.2.6, §7.9.7 (b), §14.3; PO's browser acceptance of the agents-in-ui spec, 2026-12-09 (containment returned for review gap CT-4); PO, chat, 2026-12-09 (signed or returned source) | When the current revision of a section has no saved content (its stored content is exactly `{}`), the section's form starts filled from the latest earlier revision of the same section of the same CAPA, whether it was signed (a return from closure, a failed effectiveness check) or returned (a return by its approver); never from an open draft, another section or another record. A saved draft of the current revision is shown instead, as before; with no earlier revision the form starts empty, as before. Under triage rules 0.14 the problem and risk form still fills severity S and occurrence O from the signed triage, but only where the content it starts from has none: a copied value is kept. A demo story's "Use the prepared draft" still replaces the form. While the form shows the copy, it says which revision it was filled from and that nothing is saved yet. The copy is only what the form shows first: showing it stores, signs and changes nothing; it is kept only when the section's author saves it as a draft with a reason, and the section is then approved or returned as any draft is (signatures, guards and stored data unchanged) |

| ID | Part covered here | Verified by (criterion #) |
|----|-------------------|---------------------------|
| UI-3 | The whole requirement | 2, 3, 4, 8 |
| CA-r | A reworked section keeps the earlier revision unchanged and stores the new one only through a saved draft | 2, 4 |
| RISK-1 | The triage S/O stays the starting point only where the copied content has none | 3 |
| FDA-11, ISO-4.2.5 | Showing writes nothing; a saved copy is signed with the same signatures as any draft; every section's form | 2, 4 |
| DATA-13 | Copied stored text only inside form widgets | 2, 5 |

## Change
1. **`ui/app.py` `_section_form`:**
   - After reading the current revision's content: when it is `{}`, take the earlier revisions of
     the same section of this CAPA (`capa.revisions`, same `section`, `number` below the current
     one, status `RevisionStatus.SIGNED` or `RevisionStatus.RETURNED`); when there is one, the
     form starts from the content of the one with the highest number (P1). Otherwise the form
     starts as today (the current content, or `empty_content` when it is `{}`).
   - The triage S/O prefill (problem and risk, rules `"0.14"`) tests the content the form starts
     from, not the stored current content: it fills `severity` only when that content's
     `severity` is `None` or absent, and `occurrence` likewise (P2).
   - After the "Use the prepared draft" button (where a story has one) and before the fields, only
     when the form was filled from an earlier revision and no prepared draft replaced it (the
     session-state draft of this form is absent): `st.text(f"Filled in from revision {N}
     ({status}). Not saved until you press Save draft.")`, `status` being the earlier revision's
     `status.value` (C2).
   - Unchanged: the form, draft and widget keys (`form_key` still from the current revision's
     number and stored content), "Use the prepared draft" and its session-state draft (P3),
     "Save draft" and its reason check, `save_draft`, and the text rule (DATA-13 (b)): stored
     text only inside widgets or through `st.text`; every label a literal.
2. **Key tests:** copy the files of *Key tests* byte for byte to their targets.
3. No change to `capa/` (state machine, store, guards), `ui/workflow.py`, `ui/forms.py`,
   `ui/labels.py`, `ui/live_calls.py`, `ui/stories.py`, `scripts/`, agents, prompts, schemas,
   configs or eval sets.

## Agent card
none — no agent, prompt, model id, output schema or tool changes.

## Risk class
- `ui/app.py` — Medium — as in 3b-1 D7 and `ui-acceptance-fixes`; the change only chooses what a
  form shows first; storing still goes through the unchanged `save_draft` (`check_content`, the
  reason) and signing through the unchanged state machine, whose `section_empty` guard refuses a
  section whose copy was never saved.
Spec class: Medium · `/review` round cap: 2.

## Key tests
Three files, target `tests/product/`. Cases on the reference implementation: 19, 7 and 5. Each
reads the form the author is shown through the running app (`AppTest`), and reads it back by
pressing "Save draft" without changing anything: the stored draft is then exactly the form's
starting content, tables included.

| File | Target in tests/ | Rule it guards (req. IDs) | Criterion # | sha256 |
|------|------------------|---------------------------|-------------|--------|
| `test_ui_returned_form_source.py` | `tests/product/test_ui_returned_form_source.py` | which revision is copied: every section returned from closure (from its signed revision) and returned by its approver (from its returned revision); after two returns the latest, not the first; the investigation after a failed effectiveness check; a saved draft of the current revision wins; no earlier revision, an empty form; only the same section, only for its author; never another CAPA's revision (two CAPAs, both shown); the "Filled in from revision" line with the right number and status; hostile copied text only inside the form (UI-3, CA-r, ISO-4.2.5, DATA-13) | 2 | `7dd3046c75b8943279b15825b1b1839ceb112cc28f43929ab29e36f0b7649b50` |
| `test_ui_returned_form_triage.py` | `tests/product/test_ui_returned_form_triage.py` | problem and risk under rules 0.14: a copied S kept and a missing O from the triage (S 1 and 5), a copied O kept and a missing S from the triage (O 1 and 5), both copied after a return from closure (with the reason), neither copied (both from the triage); under rules 0.13 the copy as it is, no triage line (UI-3, RISK-1, CA-r) | 3 | `cf1a811a4ff0070d6d511c641657acb92d7411a49d8d43c3c45d89b2ec6cd48b` |
| `test_ui_returned_form_unchanged.py` | `tests/product/test_ui_returned_form_unchanged.py` | showing the copied form (two users, reruns) stores nothing and the empty revision's approval is refused with `section_empty`; saving the copy needs a reason, is recorded as the author's `section_content_saved`, and is then signed with the same signers and meanings as the earlier revision; "Use the prepared draft" still replaces the copied form, the "Filled in" line goes, and the draft is what is saved (UI-3, CA-r, FDA-11) | 4 | `9e32c3e4797faa6fff9a45a43022143341ccdc54bb21d125fc9c782d9f357801` |

Checklist (HARNESS.md → *Test strength*), per rule; `source`, `triage`, `unchanged` = the three
files:
- **Source rule, P1 / C1 / C2** (`source`, `unchanged`): (a) zero earlier revisions (empty
  form), one, two (the latest taken, revision 2 not 1); the current revision empty versus saved
  (the copy only when empty); (b) the first and a later revision of a section (second return);
  the first section (problem and risk) and the last (effectiveness), and every one between;
  (c) every section (all six, both return kinds); every status of the earlier revision (`signed`,
  `returned`; `open` cannot occur, *Spec-time findings* 2, M12); every way a section opens with an
  earlier revision (`return_section`, `return_from_closure`, `approve_effectiveness_fail`); the
  author and another user (no form); (d) the refusals the copy must not bypass: an empty reason
  (`missing_input`), an approval of the unsaved revision (`section_empty`); (e) each section and
  each revision with a mark of its own (`[signed <section>]`, `[returned]`, `[first]`,
  `[second]`, `[new draft]`), so a copy from another section, revision or story draft is seen;
  two CAPAs with candidate revisions of the same number and different marks, each shown, so a
  copy from another record is seen whichever one a wrong rule picks; the line's revision number
  and status word.
- **Triage prefill, P2** (`triage`): (a) the copied S and O each at 1 and 5 against triage values
  4 and 2, and `None`; (b) does not apply: no list; (c) rules `0.14` and `0.13`; copied S only,
  copied O only, both, neither; the opener `return_section` and `return_from_closure`; (d) does
  not apply: the prefill refuses nothing; (e) S and O of the copy different from the triage's and
  from each other, so a swapped or overwritten field fails; the copied `risk_change_reason` kept.
- **Story draft, P3** (`unchanged`): (c) problem and risk (text and scores) and containment (a
  table); the line before and after the click; (e) the copied mark versus the story's draft.

Mutation sweep (spec time): none — no High module. Oracle: none — no High module.
Hand mutations (not required for Medium; done as a check of the key tests): see *Spec-time
findings* 2.

## Spec-time findings (reference implementation, 2026-12-09)
A throw-away reference implementation of *Change* 1 in a temporary clone of `main` `da9519d`
(never committed; after the critique
`logs/critique/returned-section-form/reference-implementation-r2.patch`, sha256
`fabc67dd32e5d6d5dff32e9ad5153e40a303822f82ef8e92d981dc11f09bd943`, 9 lines added, 1 changed;
before it `reference-implementation.patch`) passes the three key tests (31 cases) and the whole
suite (`scripts/check --base da9519d`:
`RESULT: PASS`, ruff and secrets OK; before the critique 6504 passed, after it 6505 passed;
`logs/critique/returned-section-form/reference-check*.log`). No
existing test expected the empty form after a return.
1. **The PO's case is in the acceptance store:** a copy of
   `data/po-acceptance-agents-in-ui-20261209.sqlite3` holds CAPA-0001 at closure review with
   containment revision 1 signed and revision 2 signed (the retyped one). The PO acceptance below
   uses a copy of it; no API key and no paid call are needed.
2. **Hand mutations** (`logs/critique/returned-section-form/hand_mutations.py`, results
   `hand-mutations-r1.txt`, after the critique `hand-mutations-r2.txt`): 14, 13 caught — the oldest earlier revision; signed only; returned
   only; the copy over a saved draft; any section's revision; the triage check reading the stored
   revision; the triage overriding copied scores; no "Filled in" line; the copy over the prepared
   draft; the copy saved when shown; the status word of the current revision; any CAPA's revision
   (M13, after critique 2); the line kept after the prepared draft (M14, after critique 6a). The survivor (M12:
   any lower revision accepted, open included) is equivalent: a section never has an open
   revision below its current one (the state machine opens a new revision only after the current
   one is signed or returned), so no input the spec allows tells them apart.
3. **On BASE** (`main` `da9519d` with the three key-test files copied): 29 failed, 2 passed. The
   2 are guards that hold today: a saved draft of the current revision is shown; with no earlier
   revision the form is empty.

## Files to read
- `CLAUDE.md` (*Product rules*), `DOMAIN_MODEL.md` §10 (UI-3, CA-r, RISK-1, DATA-13).
- `ui/app.py` (`_section_form`), `ui/forms.py`, `ui/workflow.py`, `capa/model.py`
  (`SectionRevision`, `RevisionStatus`), `capa/state_machine.py` (`return_section`,
  `return_from_closure`, `_open_revision`, `section_empty`).
- `specs/2026-12-09-ui-acceptance-fixes.md` (the previous UI spec, same pattern).

## Files to change
- `ui/app.py`
- `tests/product/test_ui_returned_form_source.py`, `tests/product/test_ui_returned_form_triage.py`,
  `tests/product/test_ui_returned_form_unchanged.py` (new key-test copies)
- executor tests only as the new file `tests/product/test_ui_returned_form_extra.py`

## Outside git
none

## Acceptance criteria
`$BASE` = the merge base with `main`; `py` = `.venv/bin/python`. *On BASE*: run on a clean clone
of `main` `da9519d` with the three key-test files copied to their targets (2026-12-09).

| # | Command | Expected result | Req. IDs | On BASE |
|---|---------|-----------------|----------|---------|
| 1 | `scripts/check --base $BASE` | `RESULT: PASS`, nothing new vs. BASE | harness | PASS (no change yet; the gate for the change is 2–4) |
| 2 | `py -m pytest -q -p no:cacheprovider tests/product/test_ui_returned_form_source.py` | all pass, 0 skipped | UI-3, CA-r, ISO-4.2.5, DATA-13 | FAIL as expected: 17 failed, 2 passed (the 2 are guards: a saved draft shown; no earlier revision, an empty form) |
| 3 | `py -m pytest -q -p no:cacheprovider tests/product/test_ui_returned_form_triage.py` | all pass, 0 skipped | UI-3, RISK-1, CA-r | FAIL as expected: 7 failed |
| 4 | `py -m pytest -q -p no:cacheprovider tests/product/test_ui_returned_form_unchanged.py` | all pass, 0 skipped | UI-3, CA-r, FDA-11 | FAIL as expected: 5 failed (each also checks the new "Filled in" line) |
| 5 | `py -m pytest -q -p no:cacheprovider tests/product/test_ui_walk_extra.py tests/product/test_ui_app.py tests/product/test_ui_app_extra.py tests/product/test_ui_screens.py tests/product/test_ui_text_rule.py tests/product/test_ui_text_rule_screens.py tests/product/test_ui_forms.py` | all pass, 0 skipped | DATA-13 | PASS (non-regression only: the section form, the prepared draft and the text rule; the change is tested by 2–4) |
| 6 | For each row of *Key tests*: `shasum -a 256` of the target | equal to the digest in *Key tests* | harness | FAIL as expected: three targets missing |
| 7 | `git diff --name-only $BASE..HEAD` | only files in *Files to change*, plus this spec file, changed only by `spec: amend #<N>` commits | harness | PASS (empty diff on BASE: no file outside the list) |
| 8 | (PO) *PO acceptance* below | every box ticked | UI-3, CA-r | n/a — PO check |

## PO acceptance
Each on a copy of `data/po-acceptance-agents-in-ui-20261209.sqlite3`, through `scripts/run_ui`
with `CAPA_UI_DB` set to the copy, without `ANTHROPIC_API_KEY` (no call can happen).
- [ ] As U01 (QAM), record CAPA-0001 (closure review) → "Submit for closure approval", then
  "Return with comment" to Containment → as the containment author, record CAPA-0001 → the line
  "Filled in from revision 2 (signed). Not saved until you press Save draft." and the form
  filled with the containment you signed (the retyped version, revision 2), not empty.
- [ ] Same record, nothing saved, as U01 → "Approve section" with both signers → "Refused",
  `section_empty`; History has no new line.
- [ ] As the containment author, change one point, give a reason, "Save draft" → "Draft
  saved."; as U01, "Return with comment" → as the author again → the line "Filled in from
  revision 3 (returned). Not saved until you press Save draft." and the form shows the changed
  point.
"Use the prepared draft" (P3) is covered by criterion 4; it needs a story's record walked to a
returned section, too long for a box here.

## Before approval (Claude, with the PO where marked)
1. ~~The PO decides P1~~ (2026-12-09, "Firmada o devuelta").
2. UI-3 written into `DOMAIN_MODEL.md` §10.9 (done in the working tree, 2026-12-09); its
   rule-and-requirement critique (HARNESS.md *Who changes what*) runs with the spec critique;
   shown to the PO in full in the approval commit.
3. ~~Key tests written (checklist (a)–(e))~~ (2026-12-09).
4. ~~Throw-away reference implementation; *On BASE* filled on a clean clone of `main`~~
   (2026-12-09, *Spec-time findings*).
5. ~~Codex critique (mandatory: key tests; rule-and-requirement critique of UI-3 in the same
   run); findings fixed~~ (2026-12-09, *Critique*). ~~PO approval; `Status: APPROVED`; commit~~ (2026-12-09, "Sí, apruebo").

## Out of scope
- The re-review of every later section after a return from closure (SOP §7.9.7 (c)): today the
  reworked section's approval goes straight back to closure review. Already a backlog item
  (*Domain fixes from the PO's scenario check — product spec*, P10); when it lands, the copy of
  this spec is what each later section's author confirms or changes.
- A "start from empty" button, or a diff of the copy against the earlier revision.
- The approver's view of a returned section (unchanged: the approver sees no form).
