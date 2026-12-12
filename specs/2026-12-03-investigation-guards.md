# INVESTIGATION approval guards read the stored investigation

Date: 2026-12-03 · Status: DONE (merged `17a5d62`, 2026-12-03; approved by the PO in chat, 2026-12-03)
Critique: round 1 done (Codex, 2026-12-03, `logs/critique/investigation-guards/sc-investigation-guards.md`:
3 marked blocking, 2 should fix, 3 minor; 5 accepted, 2 not, 2 turned into PO decisions D6, D7; *Spec-time record*)

## Problem
The `INVESTIGATION` approval passes whatever the investigation says: its guards
(`capa/guards.py`) are stubs that always return `None`. Since spec 1 of *Persistence and minimal
UI* (`specs/2026-12-02-capa-store.md`) each section revision stores its content and the
signatures bind it, so the gate can now read what is signed. Without these guards a CAPA can move
to action planning with no root cause, no evidence and no scope extension (SOP §7.5.3, §7.5.5,
§7.5.7), and only a model (the review agent) would notice.

## Why now
- What this unblocks or solves now: spec 2 of *Persistence and minimal UI* (the open-work list, the
  required part: "the `INVESTIGATION` approval guards in code, reading the stored, signed
  investigation section"); then spec 3 (the minimal UI), whose investigation page saves this
  form; then *Remaining gate guards in code*, which reuses the pattern.
- What happens if it is not done: an investigation without causes, evidence or scope extension
  can be signed and approved; the RCA agent v1 does not propose the scope extension and the review
  agent's IN-4 check depends on a model (RCA spec D5).

## Decisions of the PO (chat, 2026-12-03)
- **D1 — one form:** the stored investigation content has the form of the `investigation` part of
  the CAPA file schema v1 (`capa/capa_file.py`, the review agent's view); the guards import that
  parser, no copy.
- **D2 — checked at approval only:** saving a section stays free (spec 1: any content that passes
  `canonical_content`), so drafts may be incomplete; the form and the rules are checked by the
  guards when the investigation is approved.
- **D3 — a new guard** `cause_evidence_documented` for "every cause has evidence" (SOP §7.5.3,
  §7.5.6; review gap codes IN-2, IN-6). `root_cause_not_symptom` stays a stub: it needs a
  recorded check of the RCA agent's symptom flags (*Remaining gate guards in code*).
- **D4 — probable causes point to hypotheses:** `probable_cause_ids` are ids of hypotheses of
  the same investigation that are not ruled out.
- **D5 — existing tests store a valid investigation** before each approval that must pass,
  instead of turning the guards off in tests.
- **D6 — affected scope items to containment: backlog** (Codex critique, finding 1): SOP §7.5.5's
  second sentence is not checked here; no link exists between a scope item and a containment
  action, and the containment section is already signed when the investigation is approved, so the
  design (link, reopening containment, or actions recorded in the investigation) is its own item.
- **D7 — the potential-cause basis limited to potential nonconformities: backlog** (Codex
  critique, finding 2): the record does not keep whether the CAPA addresses a detected
  nonconformity, so the guards cannot refuse a potential-cause basis on one (SOP §7.5.6). Fixing it
  means recording that at triage (triage transition, model, replay). The basis is chosen and signed
  by the QAM, a behaviour older than this spec; the review agent flags a detected nonconformity
  without a root cause. Before production: fix.

Claude's choice, open at approval: `root_cause_not_found.approved_by` must be `null` in the stored
investigation (the approval to continue is the approval signature, and the HoQ co-signature for a
high risk, which the state machine already requires; spec 3's CAPA file export fills the field
from the signatures). The guards pass an empty set of people to the parser, so any name there
makes the content malformed.

## Requirements
| ID | Part covered here | Verified by (criterion #) |
|----|-------------------|---------------------------|
| CA-b | `INVESTIGATION` approval refused unless the stored investigation has the CAPA file form; a root cause (basis `root_cause`) and evidence for every listed cause (SOP §7.5.3); a scope extension with every item marked affected / not affected, with evidence (SOP §7.5.5); for a root cause not found, the steps, open probable hypotheses and evidence for every ruled-out hypothesis (SOP §7.5.7). Symptom-list guard not covered (stub) | 2, 3, 4, 8 |
| PA-a | a CAPA approved on a potential-cause basis has at least one potential cause, each with evidence (SOP §7.5.6) | 2, 3, 4 |
| CA-r, ISO-4.2.5 | a store keeps replaying under the real guards: an investigation approved without them no longer replays (spec 1, D2); the store key tests run on histories with valid investigations | 3, 5 |

Not covered: the symptom list (SOP §7.5.4, `root_cause_not_symptom`); "affected items are added
to containment" (SOP §7.5.5, second sentence; D6); a potential-cause basis on a CAPA that
addresses a detected nonconformity (SOP §7.5.6; D7); a missing method (SOP §7.5.1, IN-1: a minor
gap, which SOP §11 says does not block); the quality of a cause or of its evidence (the review
agent and the QAM).

## Change
Names and signatures below are the public interface the key tests use; keep them exactly.

1. **`capa/capa_file.py`**: rename `_investigation` to `parse_investigation` (same parameters
   `(value: object, people: set[str]) -> None`, same body, raises `CapaFileError` as today) and
   update its one call in `parse_capa_file`. Nothing else changes in the file.

2. **`capa/guards.py`**:
   - Imports `parse_investigation` from `capa.capa_file` (the same object:
     `capa.guards.parse_investigation is capa.capa_file.parse_investigation`), and `CapaRecord`,
     `Section` from `capa.model`.
   - New function `investigation_content(record: object) -> dict | None`: `None` when `record` is
     not a `CapaRecord`, or when it has no `INVESTIGATION` revision; otherwise it takes the
     `INVESTIGATION` revision with the highest `number` (whatever its position in `revisions` and
     its status), parses its `content` with `json.loads` into `value`, and calls
     `parse_investigation(value, set())` to validate it (that call returns `None`). Any
     `ValueError` (a `CapaFileError` or a JSON error) gives `None`; otherwise it returns `value`. Content of another section is never
     read. With the empty people set, a `root_cause_not_found.approved_by` other than `null`
     raises `unknown_person`, so it gives `None`.
   - Three guards, each `(record: object, params: dict[str, object]) -> str | None`, returning
     `None` (pass) or the first failing code of its list, checked in the order given. Each reads
     `params["cause_basis"]` (one of `root_cause`, `probable_cause`, `potential_cause`: `fire`
     validates it before the guards run) and the content `c = investigation_content(record)`.
     "Empty" means an empty list.
     - `cause_evidence_documented` — docstring exactly
       `SOP §7.5.3, §7.5.6: a root or potential cause basis lists such a cause; every listed root and potential cause has evidence.`
       1. `c is None` → `investigation_malformed`;
       2. basis `root_cause` and `c["root_causes"]` empty → `no_root_cause`;
       3. basis `potential_cause` and `c["potential_causes"]` empty → `no_potential_cause`;
       4. any entry of `c["root_causes"]` or of `c["potential_causes"]` (whatever the basis) with
          an empty `evidence` → `cause_without_evidence`.
     - `scope_extension_documented` — docstring exactly
       `SOP §7.5.5: at least one scope item; each marked affected or not affected, with evidence.`
       1. `c is None` → `investigation_malformed`;
       2. `c["scope_extension"]` empty → `no_scope_extension`;
       3. any item whose `affected` is `None` → `scope_item_undecided`;
       4. any item with an empty `evidence` → `scope_item_without_evidence`.
       Checks 3 and 4 each look at every item: an undecided later item wins over a first item
       without evidence. The basis is not used.
     - `root_cause_not_found_documented` — docstring exactly
       `SOP §7.5.7: a probable-cause basis records the steps, probable hypotheses not ruled out, and evidence for each one ruled out.`
       Let `b = c["root_cause_not_found"]`.
       1. `c is None` → `investigation_malformed`;
       2. basis other than `probable_cause`: `b` not `None` → `not_found_unexpected`, else pass
          (nothing more is checked);
       3. `b is None` → `not_found_missing`;
       4. `b["probable_cause_ids"]` empty → `no_probable_cause`;
       5. an id listed twice → `probable_cause_duplicate`;
       6. any id that is not the `id` of an entry of `c["hypotheses"]` → `probable_cause_unknown`;
       7. any id of a hypothesis whose `outcome` is `"ruled_out"` → `probable_cause_ruled_out`;
       8. any hypothesis whose `outcome` is `"ruled_out"` with an empty `evidence` →
          `ruled_out_without_evidence`.
       A hypothesis with outcome `open`, `confirmed` or `null` may be a probable cause, and needs
       no evidence here. `steps` is checked by the parser only (a non-blank text).
     Guards never change the record or the params.
   - `root_cause_not_symptom` stays the stub it is (docstring unchanged). The other 21 stubs are
     unchanged.
   - `DEFAULT_GUARDS` gains `"cause_evidence_documented"` right after `"root_cause_not_symptom"`
     (25 names; the order of the others unchanged).
   - Module docstring: free.

3. **`capa/state_machine.py`**: the guards of `approve_investigation` become exactly
   `("root_cause_not_symptom", "cause_evidence_documented", "scope_extension_documented",
   "root_cause_not_found_documented")`. Nothing else changes. `fire` already runs them in this
   order after the signature check and raises `TransitionRejected("guard_failed", <name>)` for
   the first that returns non-`None`, changing nothing.

4. **Key tests:** copy the six files of *Key tests* byte for byte to their targets (three are new;
   three replace the copies of spec 1's key tests: their histories now save a valid investigation
   before each investigation approval, and one assertion of `test_section_content.py` allows the
   investigation saved on the way).

5. **Existing tests:** from the repo root, `git apply specs/investigation-guards/test_updates.patch`,
   and change nothing else in those six files. The patch adds to `tests/product/conftest.py`
   `investigation_content(cause_basis)` (a valid investigation per basis) and
   `save_investigation(machine, identities, capa, cause_basis)` (saves it as the section author),
   calls it in `advance` and `record_for_pair` before an investigation approval, and in the other
   five files only (a) saves the investigation before each investigation approval that must pass,
   (b) adds `section_content_saved` to the one expected trail in `test_audit_trail.py`, (c) adds
   the new guard to `GUARD_PAIRS` in `test_guards.py` and to the guard table of
   `test_state_machine_properties.py`, and (d) gives the three real guards their docstrings in
   `test_guard_docstrings_name_their_sop_sections`. No case is removed and no other assertion
   changes. If the patch does not apply, stop and report (*HARNESS.md* → *Spec loop* step 2).

6. No other file changes. No new dependency. Every other existing test passes unchanged, including
   `tests/product/test_store_tamper.py`, `test_machine_rules.py`, `test_capa_file_schema.py` and
   the executor tests of spec 1 (`tests/product/test_store_*_extra.py`).

## Agent card
none

## Risk class
- `capa/guards.py` — High — the guards are the only code check of the investigation gate; a
  guard that passes a missing cause, evidence or scope extension lets a wrong approval through,
  and nothing later re-checks it (the review agent is a model); test gaps: block in round 1 — it
  guards an approval gate (CA-b).
- `capa/state_machine.py` — High — the transition table decides which guards run; one tuple
  changes; test gaps: backlog — the rest of the file is unchanged and its survivors were judged
  in spec 1 (`logs/critique/capa-store/sweep-record.md`).
- `capa/capa_file.py` — High — `parse_investigation` now decides whether an investigation has
  the form the gate requires; a rename only; test gaps: backlog — the parser's rules are covered
  by the review-agent-dataset key tests (`tests/product/test_capa_file_schema.py`).
Spec class: High · `/review` round cap: 3

## Key tests
Written 2026-12-03: 235 cases (counted by `pytest`: guards 106, approval 18, oracle 3 property
tests, section content 90, round trip 13, store oracles 5). Six files, in
`specs/investigation-guards/key_tests/`. On the reference implementation `scripts/check` gives
`RESULT: PASS`. Three files replace spec 1's copies; their digests change, their rules do not
(below).

| File | Target in tests/ | Rule it guards (req. IDs) | Criterion # | sha256 |
|------|------------------|---------------------------|-------------|--------|
| `test_investigation_guards.py` | `tests/product/test_investigation_guards.py` | each guard's rules and codes, called directly: the form from the current investigation revision, every code alone, check order, both edges of every list rule, ids matched by value; the single parser; `DEFAULT_GUARDS` (CA-b, PA-a) | 2 | `61950c28728783bcbbff3bc58213ac7596d636a27fb8d450e3ec9d2e19c37464` |
| `test_investigation_approval.py` | `tests/product/test_investigation_approval.py` | through `fire`: the guard tuple and its order, the failing guard named and nothing changed, approval and signature with each basis and risk, the assigned author, re-entry after effectiveness failure and return from closure, approval after a store reload, a store approved without the guards refused on load (CA-b, PA-a, CA-r, ISO-4.2.5) | 3 | `8711a19752358d6f06f647e751188bc95fc18bf530d1a273371184ef8e6d3502` |
| `test_investigation_oracle.py` | `tests/product/test_investigation_oracle.py` | the three guards against an oracle written from this spec alone; broken forms fail every guard; the generator reaches every code (CA-b, PA-a) | 4 | `50e555393792e5d12f26688f2adda894a0083322c92dce8617fd8c9a2431ca6f` |
| `test_section_content.py` | `tests/product/test_section_content.py` (replaces spec 1's copy) | spec 1's rules; two tests now save valid investigations, and "a save writes only its own section" compares every other revision with the record before the save (CA-r, ISO-4.2.5, FDA-11) | 5 | `66a675a62e287255bda19a1d0d3ab48c68fb53e147ea4db393dae92d0d4ba1a4` |
| `test_store_roundtrip.py` | `tests/product/test_store_roundtrip.py` (replaces spec 1's copy) | spec 1's rules; the shared history (also used by `test_store_tamper.py` and the `_extra` tests) saves a valid investigation for the probable basis, the root basis and a reworked root basis with a potential cause (CA-r, ISO-4.2.5, FDA-11) | 5 | `3897eed27564d0097981787eabfd31365213468be2b81e5a4bc6564812ee0bf2` |
| `test_store_oracles.py` | `tests/product/test_store_oracles.py` (replaces spec 1's copy) | spec 1's oracles (oracle functions unchanged); the walk saves a valid investigation before each investigation approval (CA-r, ISO-4.2.5, FDA-11) | 5 | `ab36540e42ad2d437637ce963d3fa94fe6d78eb6f49a972c569945e2b341362a` |

Checklist (HARNESS.md → *Test strength*), per rule; file names without `test_investigation_` / `.py`:
- **Form, read from the current revision** (`investigation_content`; `guards`, `oracle`): (a) 50 /
  51 scope items, a text of 4000 / 4001 characters, evidence lists of 0 / 1 entries (in each rule
  below); (b) a bad id, a blank evidence and an undecided item each as a later entry after a good
  first one; (c) every `method` value and `null` accepted, `8d` and a non-text refused; every
  `outcome` value and `null` accepted, `likely` refused; `affected` true / false accepted, a text
  refused; a missing key, an extra key, a non-list, a named `approved_by`, a not-found block with
  a missing key, a record that is not a CAPA, a CAPA with no investigation revision, a never-saved
  `{}` — each `investigation_malformed` from all three guards; the parser's full rule set stays
  with `test_capa_file_schema.py` (single source: `parse_investigation is`); (d) one code;
  (e) the highest-numbered revision read whatever its tuple position, a returned revision 1 and
  an open revision 2, the investigation's content never another section's (each of the five).
- **`cause_evidence_documented`** (`guards`, `approval`, `oracle`): (a) zero / one root cause, zero
  / one potential cause, zero / one evidence; (b) the first and the second root cause and potential
  cause without evidence, for each basis; (c) each basis; (d) `no_root_cause`,
  `no_potential_cause`, `cause_without_evidence`, each alone, and the count before the evidence;
  (e) a root-cause basis with only potential causes and the reverse.
- **`scope_extension_documented`** (`guards`, `approval`, `oracle`): (a) zero / one item; (b) the
  first and the second item undecided, and without evidence; (c) affected true, false, null; each
  basis; (d) the three codes each alone, undecided before evidence across items; (e) the decision
  and the evidence of the same item read.
- **`root_cause_not_found_documented`** (`guards`, `approval`, `oracle`): (a) zero / one id, one /
  two equal ids; (b) a second id unknown or ruled out; a first and a later ruled-out hypothesis
  without evidence; (c) each basis with and without the block; every outcome as a probable cause;
  (d) the eight codes each alone, and their order on inputs that break two; (e) ids matched by
  value among `H10`, `H2`, `H7`, `H1` (not by position); a root cause id is not a hypothesis id.
- **Wiring** (`approval`, `guards`): the transition's guard tuple and order exactly; the new name in
  `DEFAULT_GUARDS` after `root_cause_not_symptom`; the failing guard named, the record and trail
  unchanged; the basis taken from the approval's params; the first failing guard reported when two
  fail; approval and signed content for each basis, low and high risk (HoQ co-sign for a high-risk
  probable basis); a store approved with permissive guards refused on load (`replay_failed`).

Mutation sweep (spec time), record `logs/critique/investigation-guards/sweep-record.md`: reference
implementation `logs/critique/investigation-guards/reference-implementation.patch` (sha256
`3b369ea67f5e0e525f027d7004b5ef3c28975562c11f69c5de7fe74b4a1e3f88`) on a temporary clone of
`main` `d23a9b5`, plus the later key test case for a CAPA without an investigation revision;
files `capa/guards.py`, `capa/state_machine.py`, `capa/capa_file.py` (whole files); suite: the six
key tests plus `test_store_tamper.py`, `test_machine_rules.py`, `test_capa_file_schema.py`
(existing key test copies of the same modules). Full sweep `sweep-1`: kind 1 (guard removed) 88,
caught 61, survived 27; kind 2 (comparison) 527, caught 457, survived 70; kind 3 (integer ±1) 56,
caught 50, survived 6; no invalid. Kinds not covered: every kind other than 1–3. One gap (the
`if not revisions` check of `investigation_content` removed: `ValueError` instead of `None`),
closed by a key test case checked to fail on its mutant. The 103 survivors on the whole suite
(`sweep-2-full`, after that case): 51 caught, **52 survive, every one judged: 51 equivalent, 1
`unspecified`, 0 gaps.** The 46 `state_machine.py` survivors are exactly spec 1's full-suite
survivors in functions this spec does not change; their verdicts are copied from
`logs/critique/capa-store/sweep-record.md` (45 equivalent, 1 `unspecified`: the index of an error
message). The 6 others are equivalent comparisons over the closed lists of bases and fields, or a
set never longer than its list.
Hand mutations (`hand-mutations-1.json`): 14 (a wrong revision read twice, only root causes
checked, only the first scope item checked twice, probable ids matched against root causes,
ruled-out evidence checked only for listed ids, the record's people given to the parser, a
not-found block accepted on a found basis, a fixed basis, the guard order swapped, the new guard
dropped, a malformed investigation passing, another section read): all 14 caught.
Oracle: `test_investigation_oracle.py`, three property tests (`hypothesis`, `max_examples` 2000 /
150 / 2000, `derandomize=True`) against `oracle_guards`, written by a read-only Codex run given only
this spec's *Change* step 2 (`logs/critique/investigation-guards/oracle-from-codex.md`, prompt
`oracle-prompt.md`), copied without changing its logic. Its notes found two unclear docstrings
(fixed: *Spec-time record*). One property test checks that the generator reaches all fourteen
results (`None` and the thirteen codes other than `investigation_malformed`); the malformed forms
come from a fixed list of seven breaks.

## Spec-time record
Oracle notes (Codex, 2026-12-03), both accepted: (1) the docstring of `cause_evidence_documented`
read as if a probable basis needed a listed cause: reworded ("a root or potential cause basis
lists such a cause"); (2) the docstring of `root_cause_not_found_documented` said "open probable
hypotheses" while the rule allows `open`, `confirmed` and `null`: reworded ("probable hypotheses
not ruled out").

Codex critique, round 1 (`logs/critique/investigation-guards/sc-investigation-guards.md`; prompt
`sc-investigation-guards-prompt.md`):
1. Marked blocking — an affected scope item is not checked against containment (SOP §7.5.5):
   real, out of this spec's scope; the PO chose a backlog item (D6); *Requirements* and *Out of
   scope* say so.
2. Marked blocking — a potential-cause basis is accepted on a CAPA that addresses a detected
   nonconformity (SOP §7.5.6): real, needs a triage field; the PO chose a backlog item (D7).
3. Marked blocking — `method: null` is accepted, so IN-1 passes: not accepted. IN-1 is a minor gap
   (Annex A) and SOP §11 says a minor gap is recorded and does not block; *Out of scope* now says
   so.
4. Should fix — the key tests never call `parse_capa_file`, so a missed call update would pass
   them: not accepted. Criterion 1 runs `tests/product/test_capa_file_schema.py`, which calls
   `parse_capa_file` on valid files; a stale name fails there (`NameError`).
5. Should fix — "returns the parsed dict" was ambiguous (the parser returns `None`): accepted;
   *Change* step 2 now says it validates `value` and returns `value`.
6. Minor — criterion 5 passes on BASE: accepted; its IDs now say "regression only".
7. Minor — the other stubs were not checked as unchanged: accepted; a key test case checks the 22
   stubs' names, docstring form and `None` result.
8. Minor — `DOMAIN_MODEL.md` §5 is roles, not guards: accepted; *Files to read* now names §3.2,
   §10.1, §10.2.
Answers without a finding: no module class too low; no survivor verdict wrong; copying spec 1's
verdicts for the 46 unchanged `state_machine.py` survivors acceptable; the fixed patch and the
replaced key-test copies consistent with *HARNESS.md*, no hunk weakens a check.
No round 2: the changes after round 1 are one added test case and wording (stop rule agreed with
the PO for spec 1: no further round without a blocking finding).

Done: the reference implementation, the sweep and its record, the hand mutations, the oracle;
every row run on a clean clone of `main` (*On BASE*); the key test digests; the critique and its
fixes. Ready for the PO's approval.

## Files to read
- `CLAUDE.md` → *Product rules*; `sop/SOP-CAPA-001.md` §7.5, Annex A (IN-1 … IN-6);
  `DOMAIN_MODEL.md` §2 (`Investigation`), §3.2 (*Guards (first cut)*), §10.1 (CA-b), §10.2 (PA-a)
- `capa/guards.py`, `capa/capa_file.py`, `capa/state_machine.py`, `capa/model.py`, `capa/store.py`
- `specs/2026-12-02-capa-store.md` (spec 1)
- `specs/investigation-guards/key_tests/` (all six files), `specs/investigation-guards/test_updates.patch`

## Files to change
- `capa/capa_file.py`
- `capa/guards.py`
- `capa/state_machine.py`
- `tests/product/test_investigation_guards.py` (new, key test copy)
- `tests/product/test_investigation_approval.py` (new, key test copy)
- `tests/product/test_investigation_oracle.py` (new, key test copy)
- `tests/product/test_section_content.py` (key test copy, replaced)
- `tests/product/test_store_roundtrip.py` (key test copy, replaced)
- `tests/product/test_store_oracles.py` (key test copy, replaced)
- `tests/product/conftest.py`, `tests/product/test_audit_trail.py`, `tests/product/test_guards.py`,
  `tests/product/test_signatures.py`, `tests/product/test_state_machine.py`,
  `tests/product/test_state_machine_properties.py` (by the patch only, step 5)
- Executor tests only as new files `tests/product/test_investigation_*_extra.py`, if it adds any.

## Outside git
none

## Acceptance criteria
`$BASE` = the merge base with `main`; `py` = `.venv/bin/python`. Commands that need a pipe are in
the blocks under the table. *On BASE*: every row run on a clean clone of `main` `d23a9b5` on
2026-12-03. Every row also run on the reference implementation's clone (committed on that base):
rows 1–5 pass (`scripts/check`: 5139 passed, `RESULT: PASS`), row 6 digests equal, row 7 `exit 1`,
row 8 the expected line, row 9 `ok`.

| # | Command | Expected result | Req. IDs | On BASE |
|---|---------|-----------------|----------|---------|
| 1 | `scripts/check --base $BASE` | `RESULT: PASS`, nothing new vs. BASE | harness | PASS (`5011 passed`, ruff 0 files, `RESULT: PASS`) |
| 2 | `py -m pytest -q -p no:cacheprovider tests/product/test_investigation_guards.py` | all pass, 0 skipped | CA-b, PA-a | FAIL (no file: exit 4) |
| 3 | `py -m pytest -q -p no:cacheprovider tests/product/test_investigation_approval.py` | all pass, 0 skipped | CA-b, PA-a, CA-r, ISO-4.2.5 | FAIL (no file: exit 4) |
| 4 | `py -m pytest -q -p no:cacheprovider tests/product/test_investigation_oracle.py` | all pass, 0 skipped | CA-b, PA-a | FAIL (no file: exit 4) |
| 5 | `py -m pytest -q -p no:cacheprovider tests/product/test_section_content.py tests/product/test_store_roundtrip.py tests/product/test_store_oracles.py tests/product/test_store_tamper.py tests/product/test_machine_rules.py` | all pass, 0 skipped | CA-r, ISO-4.2.5, FDA-11 (regression only: no evidence for CA-b or PA-a) | PASS (`333 passed` with BASE's copies; the new copies also give `333 passed` on BASE's code: a regression guard, the rules of spec 1 unchanged) |
| 6 | For each file in *Key tests*: `shasum -a 256` of the target | equal to the digest in *Key tests* | harness (integrity of the key test copies only) | FAIL (three targets missing: `No such file`; three differ) |
| 7 | Block 7 below | prints nothing, `exit 1` | harness | PASS (nothing listed, `exit 1`) |
| 8 | Block 8 below (sandboxed) | `ok cause_evidence_documented scope_extension_documented ACTION_PLANNING` | CA-b | FAIL (the empty investigation is approved, the next approval raises `forbidden_transition`) |
| 9 | Block 9 below | prints `ok` | harness (the patch applied exactly) | FAIL (`differ`: no change) |

Block 7 (scope: every changed file is in *Files to change*):
```
git diff --name-only $BASE..HEAD | grep -v -x -E 'capa/(capa_file|guards|state_machine)\.py|tests/product/test_investigation_(guards|approval|oracle)\.py|tests/product/test_(section_content|store_roundtrip|store_oracles)\.py|tests/product/(conftest|test_audit_trail|test_guards|test_signatures|test_state_machine|test_state_machine_properties)\.py|tests/product/test_investigation_[a-z_]+_extra\.py'; echo "exit $?"
```

Block 8 (the gate outside pytest: an empty investigation refused, one without scope extension
refused, a documented one approved):
```
py - <<'EOF'
from datetime import datetime, timezone
from capa.model import Meaning, RiskClass, Role, User
from capa.signatures import SimulatedIdentity, sign, signed_payload_hash
from capa.state_machine import StateMachine, TransitionRejected
users = {"qam": User("qam", "QAM", frozenset({Role.QAM})), "owner": User("owner", "Owner", frozenset())}
clock = lambda: datetime(2026, 12, 3, tzinfo=timezone.utc)
ids = {k: SimulatedIdentity(v) for k, v in users.items()}
m = StateMachine(users, clock)
e = m.receive_event(ids["qam"], "E-1", "audit")
p = {"risk_class": RiskClass.LOW, "rationale": "r", "owner_id": "owner"}
m.fire("E-1", "triage_open_capa", ids["qam"], (sign(ids["qam"], Role.QAM, Meaning.APPROVED, signed_payload_hash(e, "triage_open_capa", p), clock),), **p)
def approve(t, **q):
    c = m.capas["CAPA-0001"]; h = signed_payload_hash(c, t, q)
    return m.fire(c.id, t, ids["qam"], (sign(ids["owner"], Role.SECTION_AUTHOR, Meaning.AUTHORED, h, clock), sign(ids["qam"], Role.QAM, Meaning.APPROVED, h, clock)), **q)
approve("approve_problem_risk"); approve("approve_containment", containment_needed=True)
out = []
inv = {"method": "5_whys", "hypotheses": [], "root_causes": [{"id": "RC1", "text": "worn die", "evidence": ["test T-1"]}],
       "potential_causes": [], "scope_extension": [], "root_cause_not_found": None}
for content in (None, inv):
    if content is not None:
        m.save_section_content("CAPA-0001", ids["owner"], content, "written")
    try:
        approve("approve_investigation", cause_basis="root_cause")
    except TransitionRejected as error:
        out.append(error.detail)
inv["scope_extension"] = [{"item": "lot 2", "affected": False, "evidence": ["inspection I-2"]}]
m.save_section_content("CAPA-0001", ids["owner"], inv, "scope added")
out.append(approve("approve_investigation", cause_basis="root_cause").state.value)
print("ok" if len(out) == 3 else "bad", *out)
EOF
```

Block 9 (the six existing test files are exactly `main` plus the patch):
```
git diff $BASE..HEAD -- tests/product/conftest.py tests/product/test_audit_trail.py tests/product/test_guards.py tests/product/test_signatures.py tests/product/test_state_machine.py tests/product/test_state_machine_properties.py > "$TMPDIR/c9.patch"; git diff --no-index --quiet specs/investigation-guards/test_updates.patch "$TMPDIR/c9.patch" && echo ok || echo differ
```

## PO acceptance
none (no user-visible change; the UI is spec 3)

## Out of scope
- `root_cause_not_symptom` (SOP §7.5.4) and the other 21 stubs: *Remaining gate guards in code*.
- Linking affected scope items to containment actions (SOP §7.5.5, second sentence; D6) and
  limiting the potential-cause basis to potential nonconformities (SOP §7.5.6; D7): one backlog item
  each at close.
- Refusing an approval without a method (SOP §7.5.1): IN-1 is minor, and SOP §11 says a minor gap
  does not block.
- Checking the form when a section is saved (D2); a non-blocking form hint belongs to spec 3's UI.
- The CAPA file export and filling `approved_by` from the signatures (spec 3).
- Migration of stores written before this spec: they no longer replay when an investigation was
  approved without these guards; demo data is rebuilt (spec 1, D2).
- Level 2 updates at loop close (*Verified by* and status of CA-b and PA-a in `DOMAIN_MODEL.md`
  §10): Claude, with their own critique.
