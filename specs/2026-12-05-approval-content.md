# Section approval needs written content; a return needs new work

Date: 2026-12-05 · Status: DONE (merged 51e2b3d, 2026-12-06, after PO acceptance: 4 of 5 boxes pass, 1 not testable from the UI — a guide error)
Critique: round 1 done (Codex, 2026-12-05, `logs/critique/approval-content/sc-approval-content.md`:
2 marked blocking, 4 should fix, 1 minor; 4 accepted, 3 not); sweep pass done (Codex, `sc-approval-content-sweep.md`: 1
marked blocking, a wording error, accepted; no verdict wrong; *Spec-time record*)

## Problem
A section can be approved with nothing in it. Content is checked only when its author saves it
from the UI (`ui/forms.check_content`), never when it is approved: in the acceptance of 3b-1 an
approver moved a fresh CAPA to `CONTAINMENT` with problem-and-risk content `{}` (finding D,
`logs/critique/streamlit-ui/po-acceptance-findings.md`). Only `approve_investigation` reads the
section (its guards), and only for its own rules. Of the same kind: a section can be returned a
second time with no new work in between (after "Return with comment" a second click returns the
new, untouched revision; `/review` of ui-screen-fixes).

## Why now
- What this unblocks or solves now: the weekend demo (2026-12-05/06): the PO called D "un hueco
  importante, hay que taparlo" and put this spec right after the UI fixes, before the demo.
- What happens if it is not done: a signed, approved section with no content (or a blank form)
  goes into the CAPA file and its export; a double click on "Return with comment" opens empty
  revisions and adds signed returns of nothing to the trail.

## Decisions of the PO (chat, 2026-12-05)
- **D1 — split:** this spec covers only D (no approval of an empty, blank or invalid section) and
  the return rule. The co-signature from the co-signer's own screen and the "Waiting for you" box
  go to a later spec after the demo (*Out of scope*, with the decisions already taken for it).
- **D2 — blank forms are empty:** an approval is refused when the section was never saved, when it
  fails its schema check, **and** when it was saved with no field filled in (a blank form, which
  passes the schema in five of the six sections).
- **D3 — fresh database:** stores written before this rule are not migrated and no longer replay
  (`replay_failed`); the PO acceptance and the demo use a new, empty database and start the demo
  stories again; old databases are kept untouched (PO: "Sí, base de datos nueva").

Claude's choices, open at approval:
- **C1 — one check in the state machine, not a named guard.** The check runs inside
  `StateMachine.fire` for the seven section approvals, so it cannot be swapped out through the
  `guards` argument (tests and `CapaStore.load` replace named guards), and it can use the machine's
  registered users as the people a section may name (a named guard receives only the record and the
  params). Its refusal codes are its own (`section_empty`, `section_invalid`), not `guard_failed`.
- **C2 — "new work" for a return = the current revision is no longer `{}`.** A new revision opens
  with content `{}` and keeps it until its author saves; any save, also an incomplete or invalid
  one, counts (a return sends back what was written). A save of the empty object `{}` (possible
  through the API, not from the UI forms) does not count.
- **C3 — "filled in" is recursive:** a field counts when it holds a non-blank text, any integer
  (0 included) or a yes / no (`false` included); a list or an object counts when one of its items
  does; `null`, `""`, blank texts, `[]` and `{}` do not.

## Requirements
| ID | Part covered here | Verified by (criterion #) |
|----|-------------------|---------------------------|
| APR-1 | every section approval refused when the current revision is never saved, `{}`, a blank form or fails its schema check (registered users as people); order of the checks; nothing changes on a refusal | 2, 3, 4, 8, 10 |
| APR-2 | `return_section` refused while the current revision is `{}` (first revision, after a return, after a failed effectiveness review, after a return from closure); nothing changes | 3, 4, 8, 10 |
| CA-r, ISO-4.2.5, FDA-11, CA-b | regression only: the store, export, signature and investigation key tests replayed on histories that now write every section before its approval | 5 |

New IDs APR-1 and APR-2 are added in `DOMAIN_MODEL.md` §10.8 with this spec (critiqued with it).

## Change
Names and signatures below are the public interface the key tests use; keep them exactly.

1. **`capa/capa_file.py`** — add, after `_effectiveness` and before `parse_capa_file`:
   - `check_section(section: str, value: object, people: set[str]) -> None`: checks `value`
     against the part of schema v1 for the section named `section` (one of `problem_risk`,
     `containment`, `investigation`, `action_plan`, `implementation`, `effectiveness`) by calling
     the existing function for it, unchanged: `_problem(value)`, `_containment(value, people)`,
     `parse_investigation(value, people)`, `_action_plan(value, people)`,
     `_implementation(value)`, `_effectiveness(value)`. It raises the `CapaFileError` that function
     raises, and returns `None` otherwise. Any other `section` raises `CapaFileError("bad_value")`.
   - `section_filled(value: object) -> bool`: `True` for a `bool` or an `int` (any value); for a
     `str`, `True` when `value.strip()` is not empty; for a `list`, `True` when
     `section_filled` is `True` for at least one item; for a `dict`, the same over its values (keys
     do not count); `False` for anything else (`None` included).
   Nothing else in the file changes (`ui/forms.SECTION_CHECKS` keeps pointing at the same
   functions).

2. **`capa/state_machine.py`**:
   - Import `CapaFileError`, `check_section`, `section_filled` from `capa.capa_file`.
   - New module constant, right after `_BY_NAME`:
     `SECTION_APPROVALS = ("approve_problem_risk", "approve_containment", "approve_investigation",
     "approve_action_plan", "approve_implementation", "approve_effectiveness_pass",
     "approve_effectiveness_fail")`.
   - In `fire`, right after `self._validate_signatures(...)` and before the loop over
     `spec.guards`, two checks, in this order:
     1. when `transition` is in `SECTION_APPROVALS`: take the section of the record's state, its
        current revision (the one with the highest `number`, wherever it sits in `revisions`),
        and `value = json.loads(revision.content)`. If `section_filled(value)` is `False`, raise
        `TransitionRejected("section_empty")` (detail `""`). Otherwise call
        `check_section(section.value, value, set(self.users))`; a `CapaFileError` becomes
        `TransitionRejected("section_invalid", <its code>)`.
     2. when `transition == "return_section"`: if the current revision (same rule) has
        `content == "{}"`, raise `TransitionRejected("nothing_to_return")` (detail `""`).
     A refusal changes no record and adds no trail entry (as every refusal of `fire`). The actor,
     parameter, high-risk triage and signature checks keep running before, with their own codes;
     the named guards run after, unchanged. Nothing else changes: `save_section_content` still
     accepts any content that passes `canonical_content`; closure approval, cancellation and
     `return_from_closure` are not affected.

3. **`ui/labels.py`**: three new entries at the end of `CODE_WORDS`, exactly:
   - `"section_empty": "Nothing is written in this section yet: its author must fill it in and save it first."`
   - `"section_invalid": "The saved section is incomplete or not valid: its author must correct it and save it first."`
   - `"nothing_to_return": "Nothing new was saved since this section was opened, so there is nothing to return."`
   Nothing else in `ui/` changes (the screens already show `refusal_words(code)` for a refused
   action).

4. **Key tests:** copy the nine files of *Key tests* byte for byte to their targets (three new; six
   replace copies of earlier specs' key tests whose histories approved or returned sections that
   were never written).

5. **Existing tests:** from the repo root, `git apply specs/approval-content/test_updates.patch`,
   and change nothing else in those six files. The patch adds to `tests/product/conftest.py`
   `SECTION_CONTENT` (one complete content per section other than investigation) and
   `save_section(machine, identities, capa, cause_basis="root_cause")` (saves the complete content
   of the current section as its author), calls it in `advance` before every section approval and
   in `record_for_pair` before a section approval or a return; in the other five files it only
   (a) saves complete content before each approval or return that must pass, (b) adds the
   `section_content_saved` entries to the one expected trail in `test_audit_trail.py`, and (c) in
   `test_state_machine_properties.py` saves complete content into a never-saved current section,
   as its author through `save_section_content` (one `section_content_saved` trail entry), before
   a section approval or a return step (those properties are about
   transitions, signatures and guards). No case is removed and no other assertion changes. If the
   patch does not apply, stop and report (`HARNESS.md` → *Spec loop* step 2).

6. No other file changes. No new dependency. Every other existing test passes unchanged.

## Agent card
none

## Risk class
- `capa/state_machine.py` — High — the approval and return gates; a check that lets an empty or
  invalid section through puts a signature on nothing, and no later step re-reads it; test gaps:
  block in round 1 — it is an approval gate (APR-1), the finding the PO called important.
- `capa/capa_file.py` — High — `section_filled` and `check_section` decide whether a section may be
  approved; test gaps: block in round 1 — same reason; the schema functions it calls are unchanged
  and covered by `tests/product/test_capa_file_schema.py`.
- `ui/labels.py` — Low — words only; a missing word shows the generic refusal, and the existing key
  test `test_every_refusal_code_in_the_code_has_its_own_words` covers every code.
Spec class: High · `/review` round cap: 3

## Key tests
Cases on the reference implementation: 86, 15 and 2 in the three new files; 18, 90, 13, 199, 9 and
18 in the six replaced copies (347, the same number as BASE's copies: no case removed).

Nine files instead of 3–6: three new files carry this spec's rules; six are earlier specs' key
tests that must be replaced because their histories approved or returned sections that were never
written (they would fail on the new rule, not on a rule of theirs). Their own rules are unchanged:
they now save complete content first. The PO approves the number with the spec.

| File | Target in tests/ | Rule it guards (req. IDs) | Criterion # | sha256 |
|------|------------------|---------------------------|-------------|--------|
| `test_approval_content.py` | `tests/product/test_approval_content.py` | APR-1 through `fire`: every section approval refused on never saved / `{}` / blank form (`section_empty`) and on invalid content (`section_invalid` + schema code), registered users as people, the current revision only, check order, nothing changed; `section_filled` cases; `check_section` single source with `ui.forms.SECTION_CHECKS`; `SECTION_APPROVALS` (APR-1) | 2 | `9e1f0c5a8862bec6d1039d837457808737b39f648ee8fb6b824ecc04b6f180a5` |
| `test_return_needs_new_work.py` | `tests/product/test_return_needs_new_work.py` | APR-2 through `fire`: first revision, second return, any non-`{}` save, every section state, reopened revisions, check order; through `ui.workflow` the double click and the empty approval save nothing; the three words (APR-2, APR-1) | 3 | `787512eea90c453f5816393b4dcd904eb747410173557dee78981800d2a8f1e8` |
| `test_approval_content_oracle.py` | `tests/product/test_approval_content_oracle.py` | both rules against an oracle written from this spec alone (APR-1, APR-2) | 4 | `970f51a36fcb72816ba5260cf90cf53018fd8f12c9bd8fb28a72183fba249cfd` |
| `test_investigation_approval.py` | same (replaces investigation-guards' copy) | its rules; a never-written investigation is now refused as `section_empty` before the guards; the permissive-guards store test saves a complete investigation that fails a guard (CA-b, CA-r, APR-1) | 5 | `07229d469e39b157fcccf9064d78ef54dca4d3175d1eebe959e9a7a814316ae8` |
| `test_section_content.py` | same (replaces event-details' copy) | its rules; walks save complete content; "every later section is still empty" (CA-r, FDA-11) | 5 | `63e4fcb42de745de661e5e8b73046d2628f48dd2c60c664d760bf62e6b27835d` |
| `test_store_roundtrip.py` | same (replaces event-details' copy) | its rules; the shared history writes each section in the CAPA file form before its approval (CA-r, ISO-4.2.5, FDA-11) | 5 | `e61e69e2b570719fa9332346ff725bc855a4824978fd41d84440d4a01d728ab8` |
| `test_store_tamper.py` | same (replaces event-details' copy) | its rules; the known-limit history saves a problem statement in the schema form (CA-r, ISO-4.2.5, FDA-11) | 5 | `25d457e10fa4708ed9ec3aa8b82f8aeceac72e4fc412a5a55f6cadda8c34fa18` |
| `test_store_oracles.py` | same (replaces event-details' copy) | its oracles unchanged; the walk saves complete content before each approval (CA-r, FDA-11) | 5 | `49ea6960ba3d786ccd12f8ec3a70a7eb1a1570c9b9e6ed3177aa68eccceede59` |
| `test_capa_export_package.py` | same (replaces capa-export's copy) | its rules; the history saves complete content before each approval (ISO-4.2.5, CA-r) | 5 | `f3f56e8a7034c104513fdba4d040a3e2a18a4e88caff751bdfa28aed39efcba0` |

Checklist (HARNESS.md → *Test strength*), per rule; `content` = `test_approval_content.py`,
`return` = `test_return_needs_new_work.py`, `oracle` = `test_approval_content_oracle.py`:
- **"Filled in"** (`section_filled`, C3; `content` `test_section_filled`,
  `test_blank_forms_and_complete_content_are_told_apart`): (a) each side of "empty": `""` / `" x "`,
  `[]` / `[None, "x"]`, `{}` / `{"a": None, "b": "y"}`, a nested `null` / a nested `false`; (b) a
  list whose first item is empty and a later one filled (`[None, "x"]`, `["", 0]`, nested lists in
  objects); (c) every kind of value: texts (space, tab and newline only), integers `0`, `5`, `-1`,
  `true` and `false`, `null`, lists, objects, nesting three deep, and the six blank forms against the
  six complete contents; (d) does not apply (it returns yes / no, no code); (e) keys do not count:
  `{"a": None, "b": ""}` has non-blank keys and is not filled.
- **APR-1, the approval check in `fire`** (`content`, `oracle`, the UI case in `return`): (a) the
  limits are those of schema v1, unchanged and tested in `test_capa_file_schema.py`; here the first
  refused value past each problem-and-risk limit (severity 6, occurrence 0) next to the accepted
  complete content (4, 2); (b) a bad later containment action after a good first one
  (`unknown_person` on `C2`, `duplicate_id`), a blank later evidence entry, and the oracle's
  "repeat" mode on every list; (c) all seven approvals (both effectiveness ones) with each of never
  saved, `{}`, the blank form and complete content; `SECTION_APPROVALS` equal to the seven and to
  the `approve_` transitions other than `approve_closure`; the four wrong section names for
  `check_section`; (d) `section_empty` (detail `""`), `section_invalid` with each schema code the
  six sections give (`bad_shape`, `bad_value`, `unknown_person`, `duplicate_id`), each from an
  input that gives only that code; the codes that come before (`missing_signature`, `wrong_role`)
  and after (`guard_failed`) from one CAPA in that order, and `wrong_role` and `invalid_params`
  (a bad and a missing `containment_needed`) before `section_empty` and before `section_invalid`; (e) the current revision is the one with
  the highest number (a complete returned revision 1 next to an empty revision 2; revisions stored
  in reverse order), the people are the machine's registered users (`sme` accepted on one machine,
  refused on a machine without it, for each of the three sections that name people: containment
  action owner, action-plan action owner, investigation `root_cause_not_found.approved_by`, with
  every named guard passing), `check_section` is the schema `ui.forms.SECTION_CHECKS` uses
  (same results on 20 samples, single source).
- **APR-2, the return check in `fire`** (`return`, `oracle`): (a) each side of "new work": `{}`
  refused, `{"anything": null}` accepted; (b) first revision, then a second and a third return,
  each needing a save in between; (c) every section state (all six), a revision reopened after a
  failed effectiveness review and after a return from closure, the blank form, an invalid and a
  complete save; (d) `nothing_to_return` (detail `""`), after `wrong_role` and `missing_signature`;
  (e) the current revision only (the returned revision 1 holds content, revision 2 is `{}`), and
  the HoQ returning a QAM-written section is held to the same rule.
- **Words** (`return` `test_the_three_refusals_have_their_own_words`): each of the three texts
  exactly, also with a detail; (a), (b), (e) do not apply.

Mutation sweep (spec time), record `logs/critique/approval-content/sweep-record.md`: reference
implementation `logs/critique/approval-content/reference-implementation.patch` (sha256
`03e816ad0610a2f532f9f1454cce2594627294d60b895fb701b81b344ca3a6e1`) on a temporary clone of
`main` `47ea335`, with the key tests and test updates after critique round 1; files
`capa/capa_file.py` and `capa/state_machine.py`; full sweep (run 2; run 1 superseded because a test
changed). Suite: the nine key tests plus `test_investigation_guards.py`,
`test_investigation_oracle.py`, `test_machine_rules.py` and `test_capa_file_schema.py`; then every
survivor rerun with the whole suite (each surviving mutant: `5851 passed`).
Kind 1 (guard removed): 77 total, 71 caught, 0 invalid, 6 survived; kind 2 (comparison): 497
total, 457 caught, 0 invalid, 40 survived; kind 3 (integer ±1): 56 total, 52 caught, 0 invalid, 4
survived. No gap: of the 50 survivors, 49 are in code this spec does not change (verdicts of the
capa-store, event-details and investigation-guards records), and the one in new code
(`_check_something_to_return`, `== '{}'` → `>= '{}'`) is equivalent (stored content is always an
object's canonical JSON, `{}` or starting with `{"`). Kinds not covered: every kind other than 1–3.

Hand mutations (`logs/critique/approval-content/hand_mutations.py`, results `hand-mutations.json`),
all killed by the key tests: H1 the first revision read instead of the current one; H2 person ids
checked against an empty set; H3 `approve_effectiveness_fail` left out of `SECTION_APPROVALS`; H4 a
saved blank form treated as nothing to return; H5 `section_filled` ignoring integers and yes / no;
H6 the two checks moved after the named guards; H7 the schema code dropped from `section_invalid`;
H8 a whitespace-only text counted as filled; from Codex round 1: H9 registered users passed only
for containment (a fixed set with `sme` elsewhere), H10 the content check moved before the
parameter check.

Oracle: `test_approval_content_oracle.py`, one property test (`hypothesis`, `max_examples` 400,
`derandomize=True`) against `oracle_outcome`, written by a read-only Codex run given only this
spec's *Change* steps 1 and 2 and choices C2, C3 (`logs/critique/approval-content/oracle-from-codex.md`,
prompt `oracle-prompt.md`; it opened no file), copied without changing its logic. The machine is
built with every named guard passing, so the oracle covers the two built-in checks only. A second
test checks that the generator reaches `None` and the six refusals (`section_empty`,
`nothing_to_return`, `section_invalid` with `bad_shape`, `bad_value`, `unknown_person`,
`duplicate_id`). Codex's two notes: invalid JSON content (cannot happen: `save_section_content`
stores only canonical JSON) and whether the approval must match the section (it does: the state
decides both); no change to the spec.

## Files to read
- `CLAUDE.md` → *Product rules*; `DOMAIN_MODEL.md` §3.1, §10.8 (APR-1, APR-2); `sop/SOP-CAPA-001.md`
  §7.2, §14.3
- `capa/state_machine.py`, `capa/capa_file.py`, `ui/labels.py`, `ui/forms.py`
- `specs/approval-content/key_tests/` (all nine files), `specs/approval-content/test_updates.patch`

## Files to change
- `capa/capa_file.py`
- `capa/state_machine.py`
- `ui/labels.py`
- `tests/product/test_approval_content.py` (new, key test copy)
- `tests/product/test_return_needs_new_work.py` (new, key test copy)
- `tests/product/test_approval_content_oracle.py` (new, key test copy)
- `tests/product/test_investigation_approval.py`, `tests/product/test_section_content.py`,
  `tests/product/test_store_roundtrip.py`, `tests/product/test_store_tamper.py`,
  `tests/product/test_store_oracles.py`, `tests/product/test_capa_export_package.py` (key test
  copies, replaced)
- `tests/product/conftest.py`, `tests/product/test_audit_trail.py`,
  `tests/product/test_signatures.py`, `tests/product/test_state_machine.py`,
  `tests/product/test_state_machine_properties.py`, `tests/product/test_ui_app_extra.py` (by the
  patch only, step 5)
- Executor tests only as new files `tests/product/test_approval_content_*_extra.py`, if it adds any.

## Outside git
none

## Acceptance criteria
`$BASE` = the merge base with `main`; `py` = `.venv/bin/python`. Commands that need a pipe are in
the blocks under the table. *On BASE*: every row run on a clean clone of `main` `47ea335` on
2026-12-05. Every row also run on the reference implementation's clone (uncommitted on that base,
the three new files marked with `git add -N`): row 1 passes (`5851 passed`, ruff 18 files, `RESULT: PASS`), rows 2–5 pass, row 6 digests equal,
row 7 `exit 1`, row 8 the expected line, row 9 `ok`.

| # | Command | Expected result | Req. IDs | On BASE |
|---|---------|-----------------|----------|---------|
| 1 | `scripts/check --base $BASE` | `RESULT: PASS`, nothing new vs. BASE | harness | PASS (`5748 passed`, ruff 0 files, `RESULT: PASS`) |
| 2 | `py -m pytest -q -p no:cacheprovider tests/product/test_approval_content.py` | all pass, 0 skipped | APR-1 | FAIL (no file: exit 4) |
| 3 | `py -m pytest -q -p no:cacheprovider tests/product/test_return_needs_new_work.py` | all pass, 0 skipped | APR-2, APR-1 | FAIL (no file: exit 4) |
| 4 | `py -m pytest -q -p no:cacheprovider tests/product/test_approval_content_oracle.py` | all pass, 0 skipped | APR-1, APR-2 | FAIL (no file: exit 4) |
| 5 | `py -m pytest -q -p no:cacheprovider tests/product/test_investigation_approval.py tests/product/test_section_content.py tests/product/test_store_roundtrip.py tests/product/test_store_tamper.py tests/product/test_store_oracles.py tests/product/test_capa_export_package.py` | `347 passed`, 0 skipped | CA-r, ISO-4.2.5, FDA-11, CA-b (regression only) | PASS (`347 passed` with BASE's copies) |
| 6 | For each row of *Key tests*: `shasum -a 256` of the target | equal to the digest in *Key tests* | harness | FAIL (three targets missing, six differ) |
| 7 | Block 7 below | prints nothing, `exit 1` | harness | PASS (nothing listed, `exit 1`) |
| 8 | Block 8 below (sandboxed) | `9 section_empty: nothing_to_return: section_empty: section_invalid:bad_value PROBLEM_RISK nothing_to_return: CONTAINMENT` | APR-1, APR-2 | FAIL (`11 CONTAINMENT CONTAINMENT forbidden_transition: …`: the empty section is approved) |
| 9 | Block 9 below | prints `ok` | harness (the patch applied exactly) | FAIL (`differ`: no change) |
| 10 | (PO) *PO acceptance* below, on the branch | every box ticked | APR-1, APR-2 | n/a — PO check |

Block 7 (scope: every changed file is in *Files to change*, or is this spec and its files):
```
git diff --name-only $BASE..HEAD | grep -v -x -E 'capa/(capa_file|state_machine)\.py|ui/labels\.py|tests/product/test_approval_content(_oracle)?\.py|tests/product/test_return_needs_new_work\.py|tests/product/test_(investigation_approval|section_content|store_roundtrip|store_tamper|store_oracles|capa_export_package)\.py|tests/product/(conftest|test_audit_trail|test_signatures|test_state_machine|test_state_machine_properties|test_ui_app_extra)\.py|tests/product/test_approval_content_[a-z_]+_extra\.py|specs/2026-12-05-approval-content\.md|specs/approval-content/.*'; echo "exit $?"
```

Block 8 (outside pytest, one low-risk CAPA: approval of a never-saved section, return of it, a
blank form, an invalid severity, a return, a second return with no save, then a complete save
approved; the first number is the trail length):
```
py - <<'EOF'
from datetime import datetime, timezone
from capa.model import Meaning, RiskClass, Role, User
from capa.signatures import SimulatedIdentity, sign, signed_payload_hash
from capa.state_machine import StateMachine, TransitionRejected
users = {"qam": User("qam", "QAM", frozenset({Role.QAM})), "owner": User("owner", "Owner", frozenset())}
clock = lambda: datetime(2026, 12, 5, tzinfo=timezone.utc)
ids = {k: SimulatedIdentity(v) for k, v in users.items()}
m = StateMachine(users, clock)
e = m.receive_event(ids["qam"], "E-1", {"schema_version": "1", "source": "audit_finding", "received_on": "2026-11-01", "product": "Pump", "lot": "L-1", "description": "Alarm did not sound."})
p = {"risk_class": RiskClass.LOW, "rationale": "r", "owner_id": "owner"}
m.fire("E-1", "triage_open_capa", ids["qam"], (sign(ids["qam"], Role.QAM, Meaning.APPROVED, signed_payload_hash(e, "triage_open_capa", p), clock),), **p)
def act(t, **q):
    c = m.capas["CAPA-0001"]; h = signed_payload_hash(c, t, q)
    if t == "return_section":
        s = (sign(ids["qam"], Role.QAM, Meaning.REJECTED, h, clock, q["comment"]),)
    else:
        s = (sign(ids["owner"], Role.SECTION_AUTHOR, Meaning.AUTHORED, h, clock), sign(ids["qam"], Role.QAM, Meaning.APPROVED, h, clock))
    try:
        return m.fire(c.id, t, ids["qam"], s, **q).state.value
    except TransitionRejected as error:
        return f"{error.code}:{error.detail}"
def save(content):
    m.save_section_content("CAPA-0001", ids["owner"], content, "written")
good = {"statement": "The alarm did not sound.", "severity": 4, "occurrence": 2, "risk_change_reason": None}
out = [act("approve_problem_risk"), act("return_section", comment="write it")]
save({"statement": " ", "severity": None, "occurrence": None, "risk_change_reason": None}); out.append(act("approve_problem_risk"))
save(dict(good, severity=9)); out.append(act("approve_problem_risk"))
save(good); out.append(act("return_section", comment="name the lot")); out.append(act("return_section", comment="again"))
save(good); out.append(act("approve_problem_risk"))
print(len(m.trail.entries), *out)
EOF
```

Block 9 (the six existing test files are exactly `main` plus the patch):
```
git diff $BASE..HEAD -- tests/product/conftest.py tests/product/test_audit_trail.py tests/product/test_signatures.py tests/product/test_state_machine.py tests/product/test_state_machine_properties.py tests/product/test_ui_app_extra.py > "$TMPDIR/c9.patch"; git diff --no-index --quiet specs/approval-content/test_updates.patch "$TMPDIR/c9.patch" && echo ok || echo differ
```

## PO acceptance
- [ ] Start a fresh story S1 (`scripts/run_ui` with a new `CAPA_UI_DB`), open the CAPA as U01 and
      click "Approve section" before U02 writes anything → refused with "Nothing is written in this
      section yet: …"; the History table has no new line.
- [ ] As U02 save the problem-and-risk form with every field empty → saved; as U01 approve → the
      same refusal.
- [ ] As U02 use the prepared draft and save; as U01 "Return with comment" → returned; click the
      same button again → refused with "Nothing new was saved since this section was opened, so
      there is nothing to return."; History shows one return.
- [ ] As U02 save again, as U01 approve → approved; the CAPA moves to Containment.

## Out of scope
- **Co-signature from the co-signer's own screen and the "Waiting for you" box** (D1): a later spec,
  after the demo. Decisions already taken by the PO for it (chat, 2026-12-05): (a) the HoQ sees a
  pending co-signature on the Dashboard in a "Waiting for you" box that every user gets (each
  record and what that user may do now: write the section, approve, return, co-sign), and on the
  CAPA page two buttons, "Co-sign" and "Refuse co-signature" (with a comment); (b) a refusal cancels
  the pending approval, nothing is signed, the CAPA stays at the same step and the QAM decides
  (return to the author or approve again); (c) while the co-signature is pending the CAPA is frozen
  and only the HoQ acts: the QAM cannot withdraw. Claude's design notes for it are in
  `logs/critique/approval-content/cosign-design-notes.md`.
- The general "each person signs from their own screen, for every gate" item and real login.
- Checking content when a section is saved (saving stays free: drafts may be incomplete).
- A new revision after a return starts blank in the form (the author re-enters or reuses the
  prepared draft): existing behaviour, not changed here.
- Whether the approved content is *right* or *sufficient* under the SOP (APR-1 checks presence
  and form only: e.g. an action plan with no action for a listed root cause passes it; the
  approver, the review agent and the named guards judge that); the other stub
  guards (*Remaining gate guards in code*); effectiveness pass checked against the written results
  (D2 of the 3b-1 acceptance, its own backlog item).
- Migration of stores written before this spec (D3): a store with an approval of an empty section
  no longer replays (`replay_failed`); demo data is rebuilt in a new database.
- Level 2 updates at loop close (*Verified by* and status of APR-1, APR-2 in `DOMAIN_MODEL.md`
  §10.8): Claude, with their own critique if the rows change.

## Spec-time record
- Critique split in two (PO OK, chat 2026-12-05: "Sí, pásale las cuatro propuestas"): round 1
  (Codex, read-only) covers everything except the mutation sweep, launched while the sweep ran; a
  short second Codex pass covers only the sweep's coverage statement, the survivor verdicts and the
  risk classes. A deviation from HARNESS.md (the critique normally gets the sweep with the rest),
  approved for this spec only; to be noted in the internal loop log entry at close.
- Critique round 1 (Codex, read-only, 2026-12-05; prompt `sc-approval-content-prompt.md`):
  1. *Blocking* — stores written before this rule no longer replay (`replay_failed`). Not
     accepted as a change: known and stated in *Out of scope* (migration); the PO chose a fresh
     database for the acceptance and the demo (D3). Signed trails are never rewritten.
  2. *Blocking* — the patch filled sections in `test_state_machine_properties.py` outside the trail
     (content without a `section_content_saved` entry). Accepted: it now saves through
     `save_section_content` as the author; the property tests pass (3 passed); patch regenerated.
  3. *Should fix* — registered users tested for containment only (a fixed set elsewhere would
     pass). Accepted: the case is parametrized over containment, investigation and action plan;
     hand mutation H9 is killed.
  4. *Should fix* — the order actor → parameters → content not tested. Accepted: new case
     `test_the_actor_and_parameter_checks_come_before_the_content_check`; H10 is killed.
  5. *Should fix* — the oracle uses `ui.forms.SECTION_CHECKS` (functions of `capa/capa_file.py`).
     Not accepted: those schema functions are unchanged by this spec and are the single source the
     spec names; the oracle re-implements what is new (`section_filled`, the order, the return
     rule), and `check_section` is checked against the same table separately.
  6. *Should fix* — APR-1 checks presence and form, not sufficiency under the SOP (an action plan
     with no action passes). Accepted as wording: APR-1 in `DOMAIN_MODEL.md` §10.8 and *Out of
     scope* now say so; sufficiency stays with the approver, the review agent and the named guards.
  7. *Minor* — criteria 6 and 9 do not exercise the change; 8 covers one section. Not accepted:
     6 and 9 are marked harness checks, rows 2–4 carry the functional evidence.
- Critique sweep pass (Codex, read-only, 2026-12-05; prompt `sc-approval-content-sweep-prompt.md`):
  1. *Blocking* — the record and this spec described the survivors' rerun as "every test file that
     imports the module", not the whole suite HARNESS.md asks for; the first suite was abbreviated.
     Accepted as a wording error: the confirm step of `sweep.py` runs pytest with no file list (the
     whole suite; each result is `5851 passed`, field `suite: full`); record and spec reworded,
     the four extra files named. No rerun needed.
  No survivor verdict found wrong; the copied `fire` verdicts hold (those checks run before the
  new ones); no risk class too low.
