# CAPA state machine skeleton

Date: 2026-11-16 · Status: DONE
Critique: 2026-11-16, 16 findings (15 accepted, 1 partly accepted)
Amendment 1 (PO, 2026-11-16, before the spec branch): C3 needs an HoQ signature when risk = high
and the root cause was not found (gap found by comparing with `docs/CAPA_PROCESS.md`).
Critique of amendment 1: 2026-11-16, 4 findings (3 accepted, 1 partly accepted).

## Problem
No product code exists. Every later spec (agents, UI, guards, persistence) needs a deterministic
CAPA state machine that only humans can move, that checks gate signatures, and that records every
change in a tamper-evident trail. Without it, agent proposals have nothing safe to attach to.

## Why now
- What this unblocks or solves now: the agent entry point + fake agent spec, the finer guard
  specs (investigation, action plan, closure) and the Streamlit UI all build on these states,
  signatures and trail entries (the open-work list → *Now*, *Next*).
- What happens if it is not done: agents or the UI would be built first and the state rules
  would be scattered across them, which is the failure mode the domain model forbids
  ("anything that is not a transition is not allowed", `DOMAIN_MODEL.md` preamble).

## Requirements
| ID | Part covered here | Verified by (criterion #) |
|----|-------------------|---------------------------|
| CA-a | `TRIAGE_REVIEW` gate: each of the four triage decisions needs a QAM signature, a valid risk class and a written rationale (review content and the `TriageAssessment` are later specs) | 2, 3, 7, 8 |
| CA-c | No CAPA, correction or closed event without a signed triage decision; risk = high always opens a CAPA; only listed transitions fire, only by humans; cancellation reasons, successor and signatures. **Not covered:** the cause-disposition guard at `ACTION_PLANNING` (stub only) | 2, 3, 4, 5, 7, 8, 9, 15, 18 |
| CA-f | Effectiveness states; fail / inconclusive reopens `INVESTIGATION` with a reason (criterion, data and early-signal rules are later specs) | 2, 3, 10 |
| CA-r | One hash-chained trail entry per transition with the operation's real values; rejected attempts change nothing; separation of duties at gates; reworked sections are new revisions that keep the signed ones | 3, 4, 11, 12, 13, 14, 16, 17 |
| ISO-4.2.5 | Append-only hash-chained trail with immutable entries; changes identifiable (actor, before / after, reason, params, signatures); section revisions with `supersedes` instead of edits (storage, retention and export are later specs) | 11, 12, 17 |
| FDA-11 | `Signature` structure (signer, role, meaning, timestamp, comment, hash of the signed record) and its linkage to the record; only registered human actors and signers; identity simulated behind one interface the machine always uses (§5.1) | 5, 6, 7, 13, 14, 15, 17 |

Not covered here (stated so they are not assumed): CA-0 (deadlines, escalation), CA-b, CA-d,
CA-e, PA-*, ISO-7.3.9, FDA-803, FDA-806 — their guards exist only as named stubs (Change step 7).
For CA-b this spec builds only the signature mechanics of SOP §7.5.7 (HoQ co-signature when the
root cause is not found and risk = high); the §7.5.7 content checks are the CA-b spec's.

## Change

### Interpretations of `DOMAIN_MODEL.md` §3 (the PO confirms them by approving this spec)
`DOMAIN_MODEL.md` §3 is a diagram; these points are not stated there and are decided here:
- **I1 — two records.** A `QualityEvent` and a `CAPA` are different records with their own
  states. Event states: `TRIAGE_REVIEW`, `CORRECTION_OPEN`, `EVENT_CLOSED`, `LINKED_TO_CAPA`
  (duplicate, §3 "linked to existing CAPA"), `CAPA_OPENED`. Terminal: exactly `EVENT_CLOSED`,
  `LINKED_TO_CAPA`, `CAPA_OPENED`. `TRIAGE_REVIEW` and `CORRECTION_OPEN` are not terminal.
  Opening a CAPA moves the event to `CAPA_OPENED` and creates the CAPA in `PROBLEM_RISK`.
- **I2 — return with comments at every section.** §3.1 step 7 lets the QAM return any section
  (§3 draws it only for `INVESTIGATION` and `ACTION_PLANNING`). A return keeps the state and opens
  a new revision of that section (SOP §14.3).
- **I3 — closure-gap rework.** `CLOSURE_APPROVAL` → the state of the section named by the gap.
  Approving that reworked section goes straight back to `CLOSURE_REVIEW`; later sections keep
  their signed revisions. Exception: an effectiveness section reworked and approved as fail /
  inconclusive goes to `INVESTIGATION` as usual.
- **I4 — non-gated moves are fired by a human.** `EFFECTIVENESS_PENDING → EFFECTIVENESS_REVIEW`
  when the window has elapsed, and `CLOSURE_REVIEW → CLOSURE_APPROVAL` (review report attached),
  are fired by the CAPA owner or the CAPA's QAM, never by an agent or a timer. The **early
  failure signal** (SOP §7.8.4: owner + QAM decision with reason; for high risk a risk review,
  containment decision and HoQ co-signature within 1 working day) is out of scope: no transition
  for it exists in this spec.
- **I5 — the CAPA's QAM** is the QAM who signed the open-CAPA triage decision (`CAPA.qam_id`).
  Section approval, returns, closure, cancellation and author assignment use that QAM. Changing
  the CAPA's QAM is a later spec.
- **I6 — high-risk containment at triage** (§3 "can start at triage") is about containment
  *actions*, not the section gate; actions are not modelled here, so it is out of scope.
- **I7 — cancellation** applies to CAPAs only (states `PROBLEM_RISK` … `CLOSURE_APPROVAL`); an
  event in triage is closed through a triage decision instead.
- **I8 — events are received by a QAM** in this spec (SOP §5.1: the QAM reviews quality events).
  Intake from complaints / MAUDE is a later spec. Admin and Viewer fire nothing.

### Steps
1. **Package `capa/`** (stdlib only; Python ≥ 3.12; no new dependency). No module in `capa/`
   imports `anthropic`, `requests`, `httpx`, `urllib`, `http`, `socket` or any other network or
   SDK module.
2. **Model (`capa/model.py`).**
   - Enums: `EventState` (I1), `CapaState` (`PROBLEM_RISK`, `CONTAINMENT`, `INVESTIGATION`,
     `ACTION_PLANNING`, `IMPLEMENTATION`, `EFFECTIVENESS_PENDING`, `EFFECTIVENESS_REVIEW`,
     `CLOSURE_REVIEW`, `CLOSURE_APPROVAL`, `CLOSED`, `CANCELLED`), `Section` (`problem_risk`,
     `containment`, `investigation`, `action_plan`, `implementation`, `effectiveness`; each maps
     to one state: `PROBLEM_RISK`, `CONTAINMENT`, `INVESTIGATION`, `ACTION_PLANNING`,
     `IMPLEMENTATION`, `EFFECTIVENESS_REVIEW`), `RiskClass` (`low`, `medium`, `high`), `Role`
     (`QAM`, `HOQ`, `ADMIN`, `VIEWER`, `SECTION_AUTHOR`), `Meaning` (`authored`, `approved`,
     `rejected`), `RevisionStatus` (`open`, `signed`, `returned`).
   - Frozen dataclasses, with tuples (never lists or dicts) for every collection field so they
     are deeply immutable:
     - `User(id, name, roles: frozenset[Role])` (global roles: `QAM`, `HOQ`, `ADMIN`, `VIEWER`;
       `SECTION_AUTHOR` is never a global role, it comes from the CAPA);
     - `AgentActor(name, model_id, prompt_version)`;
     - `QualityEventRecord(id, source, state, risk_class | None, capa_id | None)`;
     - `SectionRevision(section, number, supersedes: int | None, status, author_id: str | None,
       signatures: tuple[Signature, ...])` — `author_id` and `signatures` are set when the
       revision is signed or returned and never change after;
     - `CapaRecord(id, state, risk_class, qam_id, owner_id, event_ids: tuple[str, ...],
       section_authors: tuple[tuple[Section, str], ...], revisions: tuple[SectionRevision, ...],
       closure_rework: Section | None)`.
   - Records are replaced, never mutated. `revisions` only grows, except that the current `open`
     revision of a section is replaced by its `signed` or `returned` form; a `signed` or
     `returned` revision is never replaced or removed.
   - Creating a CAPA creates revision 1 (`open`, `supersedes=None`) of every section. The
     current revision of a section is its highest number.
   - **Re-entry rule:** when the CAPA enters a section state whose current revision is not
     `open`, the machine adds revision n + 1 (`open`, `supersedes=n`). C9 (return) marks the
     current revision `returned` and adds n + 1 in the same way.
   - Open CAPA states: every `CapaState` except `CLOSED` and `CANCELLED`.
   - Section author of section S = the user assigned to S in `section_authors`, else `owner_id`.
     An assignment applies to the open and later revisions only; a signed or returned revision
     keeps the `author_id` it was signed with.
3. **Signatures and identity (`capa/signatures.py`).**
   - `Signature(signer_id, role, meaning, timestamp, comment, record_hash)`, frozen.
   - `Identity` protocol with one method `who_is_signing() -> User`; `SimulatedIdentity(user)`
     returns the demo user it was built with (`DOMAIN_MODEL.md` §5.1). `sign(identity, role,
     meaning, record_hash, clock, comment="")` builds a `Signature` with `signer_id =
     identity.who_is_signing().id`.
   - `signed_payload_hash(record, transition, params)` = SHA-256 hex of canonical JSON (step 5)
     of: record kind, record id, state, risk class, owner id, section authors, the number and
     status of every current section revision, the transition name and its params. A signature
     is valid for a transition only if its `record_hash` equals this value at the moment the
     transition fires (so it cannot be reused for another transition, other params, another
     revision or another state).
4. **State machine (`capa/state_machine.py`).**
   - `StateMachine(users: Mapping[str, User], clock: Callable[[], datetime], guards:
     Mapping[str, Guard] | None = None)` holds the event and CAPA records in memory and one
     `AuditTrail`. `clock` returns an aware UTC datetime; tests inject a fixed clock. CAPA ids are
     `CAPA-0001`, `CAPA-0002`, … in creation order.
   - **Actors are identities.** Every operation takes `actor: Identity | AgentActor`, never a
     `User`. The machine calls `actor.who_is_signing()` and uses the user registered under that
     id in `users`; if no user is registered under it, or the returned `User` is not equal to the
     registered one (e.g. extra roles), the call is rejected with `unknown_actor`. Signers are
     always looked up in `users` by `signer_id`.
   - `receive_event(actor, event_id, source)` creates a `QualityEventRecord` in `TRIAGE_REVIEW`
     (actor: a user with `QAM`; duplicate `event_id` → `invalid_params`) and writes one trail
     entry (before state `None`). Its checks: `agent_not_allowed`, `unknown_actor`, `wrong_role`,
     `invalid_params`.
   - `fire(record_id, transition, actor, signatures=(), **params)` returns the new record or
     raises `TransitionRejected(code, detail)`. A rejected call changes no record and writes no
     trail entry. Checks run in this order and the first failing one sets `code`:
     1. unknown record id → `unknown_record`;
     2. actor is an `AgentActor` → `agent_not_allowed`;
     3. identity not registered or not matching → `unknown_actor`;
     4. transition not allowed from the record's current state (table below) → `forbidden_transition`;
     5. actor not allowed to fire it (table) → `wrong_role`;
     6. params missing, of the wrong type, out of range or referring to a missing record
        (table) → `invalid_params`;
     7. `triage_no_action` or `triage_correction_only` with `risk_class=high` →
        `risk_high_requires_capa`;
     8. signatures (*Signature rules* below) → `missing_signature`, `invalid_signature` or
        `separation_of_duties`;
     9. guards (step 7) → `guard_failed`, `detail` names the guard.
   - The table is data in the code (`TRANSITIONS`: one entry per transition with name, record
     kind, from states, target(s), who may fire, params, required signatures), so step 8 can draw
     it.

   **Transition table.** "CAPA QAM" = the user `capa.qam_id`; "approver" = the CAPA QAM, or a
   user with `HOQ` when the section author is the CAPA QAM; "author" = the section author of the
   section of the current state. "Rationale" = a non-empty string. "Risk class" = a `RiskClass`
   value.

   | # | Transition | From | To | Fired by | Params (all required unless noted) | Signatures |
   |---|---|---|---|---|---|---|
   | E1 | `triage_no_action` | `TRIAGE_REVIEW` | `EVENT_CLOSED` | user with `QAM` | `risk_class`, `rationale` | QAM `approved` |
   | E2 | `triage_correction_only` | `TRIAGE_REVIEW` | `CORRECTION_OPEN` | user with `QAM` | `risk_class`, `rationale` | QAM `approved` |
   | E3 | `correction_verified` | `CORRECTION_OPEN` | `EVENT_CLOSED` | user with `QAM` | `rationale` | QAM `approved` |
   | E4 | `triage_duplicate` | `TRIAGE_REVIEW` | `LINKED_TO_CAPA`; event `capa_id` = `duplicate_of` | user with `QAM` | `risk_class`, `rationale`, `duplicate_of` (id of an existing CAPA) | QAM `approved` |
   | E5 | `triage_open_capa` | `TRIAGE_REVIEW` | `CAPA_OPENED`; creates CAPA in `PROBLEM_RISK` with `qam_id` = actor, the event's id in `event_ids`, event `capa_id` = new id | user with `QAM` | `risk_class`, `rationale`, `owner_id` (registered user) | QAM `approved` |
   | C1 | `approve_problem_risk` | `PROBLEM_RISK` | `CONTAINMENT` (`CLOSURE_REVIEW` if `closure_rework`) | approver | — | author `authored` + approver `approved` |
   | C2 | `approve_containment` | `CONTAINMENT` | `INVESTIGATION` (`CLOSURE_REVIEW` if `closure_rework`) | approver | `containment_needed` (bool) | author + approver; **+ HoQ `approved`** when `risk_class=high` and `containment_needed=False` |
   | C3 | `approve_investigation` | `INVESTIGATION` | `ACTION_PLANNING` (`CLOSURE_REVIEW` if `closure_rework`) | approver | `cause_basis` ∈ {`root_cause`, `probable_cause`, `potential_cause`} | author + approver; **+ HoQ `approved`** when `risk_class=high` and `cause_basis=probable_cause` (root cause not found, `DOMAIN_MODEL.md` §3.2, SOP §7.5.7) |
   | C4 | `approve_action_plan` | `ACTION_PLANNING` | `IMPLEMENTATION` (`CLOSURE_REVIEW` if `closure_rework`) | approver | — | author + approver |
   | C5 | `approve_implementation` | `IMPLEMENTATION` | `EFFECTIVENESS_PENDING` (`CLOSURE_REVIEW` if `closure_rework`) | approver | — | author + approver |
   | C6 | `start_effectiveness_review` | `EFFECTIVENESS_PENDING` | `EFFECTIVENESS_REVIEW` | CAPA owner or CAPA QAM | `trigger` = `window_elapsed` (the only value) | none |
   | C7 | `approve_effectiveness_pass` | `EFFECTIVENESS_REVIEW` | `CLOSURE_REVIEW` | approver | — | author + approver |
   | C8 | `approve_effectiveness_fail` | `EFFECTIVENESS_REVIEW` | `INVESTIGATION` (re-entry rule opens a new investigation revision) | approver | `result` ∈ {`fail`, `inconclusive`}, `reason` (rationale) | author + approver |
   | C9 | `return_section` | each of the 6 section states | same state; current revision `returned`, new revision opened | approver | `comment` (rationale) | approver `rejected`, comment = `comment` |
   | C10 | `submit_for_closure_approval` | `CLOSURE_REVIEW` | `CLOSURE_APPROVAL` | CAPA owner or CAPA QAM | — | none |
   | C11 | `approve_closure` | `CLOSURE_APPROVAL` | `CLOSED` | CAPA QAM | — | CAPA QAM `approved`; **+ HoQ `approved`** when `risk_class=high` |
   | C12 | `return_from_closure` | `CLOSURE_APPROVAL` | state of `target_section` (re-entry rule opens its new revision); `closure_rework = target_section` | CAPA QAM | `target_section` (`Section`), `comment` (rationale) | CAPA QAM `rejected`, comment = `comment` |
   | C13 | `cancel` | each open CAPA state (9) | `CANCELLED` | CAPA QAM | `reason` ∈ {`opened_in_error`, `duplicate`, `merged`}; `successor_id` for `duplicate` / `merged` = id of an existing CAPA, not this one, in an open state; absent for `opened_in_error` | CAPA QAM `approved` + HoQ `approved` |
   | C14 | `assign_section_author` | each open CAPA state (9) | same state; `section_authors` updated | CAPA QAM | `section` (`Section`), `author_id` (registered user) | none |

   `closure_rework` is cleared by C1–C5, C7 and C8. Allowed (state, transition) pairs: 40
   (E: 5; C1–C8: 8; C9: 6; C10–C12: 3; C13: 9; C14: 9).

   **Signature rules** (checked for every transition with signatures):
   - each required signature is present, with the listed meaning; a missing one →
     `missing_signature`;
   - the signer is a registered user who holds the claimed role (`QAM` / `HOQ` from the
     registered `User.roles`; `SECTION_AUTHOR` only for the section author); the "CAPA QAM"
     signature is by `capa.qam_id`; the QAM signature of E1–E5 and the approver / CAPA QAM
     signature of C-rows are by the actor who fires the transition; `record_hash` equals
     `signed_payload_hash(...)`; no extra or repeated signature; otherwise → `invalid_signature`;
   - all signers of one transition are different people; an approver who is the section author →
     `separation_of_duties` (SOP §5.5).
   - **HoQ co-signature when the HoQ is already the approver** (C2, C3): when the section author
     is the CAPA QAM, the approver is an HoQ, and that one HoQ `approved` signature also meets the
     HoQ co-signature rule. The transition then needs exactly two signatures (author + HoQ); a
     second HoQ signature is an extra signature → `invalid_signature`.
   - `cause_basis` (C3): `root_cause` = root cause determined; `probable_cause` = root cause not
     found, probable cause recorded (SOP §7.5.7); `potential_cause` = CAPA on a potential
     nonconformity only (SOP §7.5.6). This spec checks only the value and the signatures; the
     content rules behind each value (evidence, ruled-out hypotheses, recurrence monitoring) are
     the guard stubs `root_cause_not_symptom` and `root_cause_not_found_documented`, for the CA-b
     spec.
   - On C1–C5, C7, C8 the current revision of the section becomes `signed` with the author id
     and the signatures; on C9 / C12 the returned or superseded revision keeps its signatures.
5. **Audit trail (`capa/audit_trail.py`).**
   - `AuditTrailEntry`, frozen: `seq` (1, 2, …), `timestamp` (ISO 8601, UTC), `actor_id`,
     `actor_kind` (`human`), `record_kind` (`event` / `capa`), `record_id`, `action` (transition
     name, `event_received` or `capa_created`), `before_state` (or `None`), `after_state`,
     `reason` (the rationale / comment / reason param, or `""`), `params` (tuple of (key, value)
     pairs sorted by key; values are str, bool or None), `signatures` (tuple of `Signature`),
     `revisions_opened` (tuple of (section, number) added by this transition), `prev_hash`,
     `hash`.
   - `hash` = SHA-256 hex of the canonical JSON (`json.dumps(..., sort_keys=True,
     separators=(",", ":"), ensure_ascii=False)`, UTF-8) of every other field, `prev_hash`
     included. The first entry's `prev_hash` is 64 zeros.
   - `AuditTrail` has `append(...)` (used only by the machine), `entries` (a tuple) and
     `verify()`; module function `verify_chain(entries) -> ChainCheck(ok: bool, first_bad_seq:
     int | None)` checks seq order, each `prev_hash` and each `hash`. No method edits or deletes
     an entry.
   - Writes: `receive_event` → 1 entry; every successful `fire` → 1 entry; `triage_open_capa` →
     2 entries (the event's transition, then `capa_created` for the new CAPA, before state
     `None`, after state `PROBLEM_RISK`).
6. **Values written:** `actor_id` = the registered user id of the actor; `before_state` /
   `after_state` = the record's states around the transition; `params` = exactly the params
   passed; `signatures` = exactly the signatures accepted.
7. **Guard stubs (`capa/guards.py`).** `Guard = Callable[[record, params], str | None]`: `None`
   = allowed, a string = the reason it blocks. One named function per finer guard, each with its
   SOP reference in the docstring, each returning `None` for now. `DEFAULT_GUARDS` maps each name
   to its function; the machine runs the guards listed for a transition, in the table's order,
   after the signature check. `StateMachine(guards=...)` **merges by name** over
   `DEFAULT_GUARDS` (a test replaces one guard and keeps the others); an unknown name raises
   `ValueError` at construction.

   | Transition(s) | Guard stubs (SOP) |
   |---|---|
   | E1, E2, E4, E5 | `nc_disposition_linked` (§7.1.5), `complaint_record_linked` (§7.1.6), `containment_decision_recorded` (§3) |
   | E1 | `not_a_nonconformity_evidence` (§3), `mdr_final_decision_linked` (§7.1.2) |
   | E3 | `correction_verified_with_evidence` (§7.1.7), `unknown_cause_justified` (§6.3), `mdr_final_decision_linked` (§7.1.2) |
   | E4 | `mdr_final_decision_linked` (§7.1.2) |
   | C2 | `field_containment_part806_linked` (§7.4.4), `high_risk_no_containment_evidence` (§7.4.3) |
   | C3 | `root_cause_not_symptom` (§7.5), `scope_extension_documented` (§7.5), `root_cause_not_found_documented` (§7.5.7) |
   | C4 | `causes_disposed` (§7.6.1), `actions_traced_and_measurable` (§7.6), `impact_assessment_done` (§7.6.3) |
   | C5 | `change_requests_approved_and_verified` (§7.6.4), `field_action_part806_linked` (§7.6.6) |
   | C6 | `effectiveness_window_elapsed` (§7.8) |
   | C10 | `review_report_attached` (§7.9.1) |
   | C11 | `no_blocking_review_gaps` (§7.9.2), `communication_record_linked` (§7.9.3), `mdr_final_decision_linked` (§7.1.2), `risk_file_update_linked` (§7.9.6) |
   | C13 | `cancellation_transfers_accepted` (§7.10.2), `opened_in_error_evidence` (§7.10.2) |
8. **Diagram from the code (`capa/diagram.py`; PO, 2026-11-16).** `render_markdown(table=
   TRANSITIONS)` builds a Markdown page with two Mermaid `stateDiagram-v2` blocks (event, CAPA)
   from the given table: one arrow per (from state, transition, target) triple, labelled with the
   transition name and who fires it; the C1–C5 rework targets are labelled `<name> (closure
   rework)`; `[*]` for creation; terminal states to `[*]`. 50 arrows in total (event 5, CAPA 45:
   C1–C5 10, C6–C8 3, C9 6, C10–C11 2, C12 6, C13 9, C14 9). The output is deterministic (sorted
   order, no timestamp). All text and labels are in English (PO, 2026-11-16).
   `.venv/bin/python -m capa.diagram` writes it to
   `docs/capa-state-machine.md`; the executor runs it once and commits the file. The page says in
   its first line that it is generated and must not be edited by hand.
9. **Tests (`tests/product/`).** Every test carries `@pytest.mark.req(...)` with the IDs of its
   criterion, except the import check (criterion 19) and the diagram test (criterion 22), which
   carry `@pytest.mark.harness`. The expected transition table and diagram triples in the tests
   are written out literally from this spec, never imported from `capa/`, so a wrong table in
   the code fails. Fixtures (`conftest.py`): users `qam` (QAM), `qam2` (QAM), `hoq` (HOQ),
   `owner` (no global role), `sme` (no global role), `viewer` (VIEWER), `admin` (ADMIN), each
   wrapped in a `SimulatedIdentity`; a fixed clock; helpers that drive a record to any state with
   valid signatures made with `sign(...)`.

## Agent card
none

## Files to read
- `DOMAIN_MODEL.md` §2, §3 (incl. 3.1, 3.2), §4, §5 (incl. 5.1), §10.1, §10.3, §10.4
- `sop/SOP-CAPA-001.md` §5, §7.1, §7.2, §7.4, §7.8, §7.9, §7.10, §14
- `CONTEXT.md` → *Technical decisions*
- `pyproject.toml` (pytest markers), `scripts/check.py`

## Files to change
- `capa/__init__.py` (new)
- `capa/model.py` (new)
- `capa/signatures.py` (new)
- `capa/audit_trail.py` (new)
- `capa/guards.py` (new)
- `capa/state_machine.py` (new)
- `capa/diagram.py` (new)
- `docs/capa-state-machine.md` (new, generated by `capa/diagram.py`)
- `tests/product/__init__.py` (new)
- `tests/product/conftest.py` (new)
- `tests/product/test_state_machine.py` (new)
- `tests/product/test_signatures.py` (new)
- `tests/product/test_audit_trail.py` (new)
- `tests/product/test_guards.py` (new)
- `tests/product/test_diagram.py` (new)

## Outside git
none

## Acceptance criteria
All pytest commands run from the repo root; "passes" means exit code 0 with the stated number of
collected cases and none skipped. On BASE the test files do not exist, so pytest exits non-zero.

| # | Command | Expected result | Req. IDs | On BASE |
|---|---------|-----------------|----------|---------|
| 1 | `scripts/check --base $BASE` | `RESULT: PASS`, nothing new vs. BASE | harness | PASS |
| 2 | `.venv/bin/python -m pytest tests/product/test_state_machine.py::test_states_and_transitions_match_spec -q` | passes: the code's states (5 event + 11 CAPA), terminal states, its 40 allowed (state, transition) pairs, targets, who may fire, params and required signatures equal the literal table in the test | CA-a, CA-c, CA-f | FAIL |
| 3 | `.venv/bin/python -m pytest tests/product/test_state_machine.py::test_allowed_transition_fires -q` | passes, 40 cases (one per allowed pair): with a valid actor, params and signatures the record ends in the listed state, the listed side effects hold (E4 / E5 `capa_id`, E5 new CAPA, C9 / C12 / C8 revisions, C14 assignment) and exactly one trail entry is added (two for E5) | CA-a, CA-c, CA-f, CA-r | FAIL |
| 4 | `.venv/bin/python -m pytest tests/product/test_state_machine.py::test_forbidden_transition_rejected -q` | passes, 264 cases (every other (state, transition) pair of the 16 states × 19 transitions, terminal states included): `forbidden_transition`, record and trail unchanged | CA-c, CA-r | FAIL |
| 5 | `.venv/bin/python -m pytest tests/product/test_state_machine.py::test_agent_actor_rejected -q` | passes, 41 cases: an `AgentActor` firing each of the 40 allowed pairs (with otherwise valid signatures), and calling `receive_event` → `agent_not_allowed` | CA-c, FDA-11 | FAIL |
| 6 | `.venv/bin/python -m pytest tests/product/test_signatures.py::test_unknown_or_forged_actor_rejected -q` | passes: an identity whose user id is not registered, and one that returns a `User` with a registered id but other roles (e.g. `owner` claiming `QAM`), → `unknown_actor` for `receive_event`, E5 and C11; a `Signature` built by hand for an unregistered signer → `invalid_signature` | FDA-11 | FAIL |
| 7 | `.venv/bin/python -m pytest tests/product/test_state_machine.py::test_wrong_role_rejected -q` | passes, 41 cases: each allowed pair fired by a registered user the table does not allow (e.g. `viewer`, `admin`, `sme`, or `qam2` where the CAPA QAM is required), and `receive_event` by `admin` → `wrong_role` | CA-a, CA-c, FDA-11 | FAIL |
| 8 | `.venv/bin/python -m pytest tests/product/test_state_machine.py::test_triage_rules -q` | passes: E1 and E2 with `risk_class=high` → `risk_high_requires_capa`; E4 and E5 with `high` fire; for each of E1, E2, E4, E5: empty or missing `rationale`, missing or invalid `risk_class` → `invalid_params`; E4 with an unknown `duplicate_of`, E5 with an unknown `owner_id` → `invalid_params`; E5 creates `CAPA-0001` in `PROBLEM_RISK` with `qam_id` = actor, 6 open revisions numbered 1, and the event linked both ways | CA-a, CA-c | FAIL |
| 9 | `.venv/bin/python -m pytest tests/product/test_state_machine.py::test_cancel_rules -q` | passes: cancel fires from each of the 9 open states with CAPA QAM + HoQ; `duplicate` / `merged` with no `successor_id`, an unknown one, this CAPA's own id or a `CLOSED` / `CANCELLED` CAPA, `opened_in_error` with a `successor_id`, or an unknown reason → `invalid_params`; HoQ signature missing → `missing_signature`; from `CLOSED` or `CANCELLED` → `forbidden_transition` | CA-c | FAIL |
| 10 | `.venv/bin/python -m pytest tests/product/test_state_machine.py::test_effectiveness_rules -q` | passes: C8 with `fail` and with `inconclusive` → `INVESTIGATION` with a new open investigation revision that supersedes the signed one, `reason` in the trail entry; empty `reason` or `result=pass` → `invalid_params`; C6 with `trigger=early_fail_signal` or any value other than `window_elapsed` → `invalid_params` | CA-f | FAIL |
| 11 | `.venv/bin/python -m pytest tests/product/test_state_machine.py::test_rework_opens_new_revision -q` | passes: C9 marks the current revision `returned` (with the rejected signature) and adds n + 1 `open` with `supersedes=n`; C12 to each of the 6 sections enters its state, keeps the signed revision byte-for-byte equal (same `author_id`, signatures) and adds n + 1 with `supersedes=n`; approving the reworked section goes to `CLOSURE_REVIEW` (C8 still goes to `INVESTIGATION`); after C8, re-entering `ACTION_PLANNING`, `IMPLEMENTATION` and `EFFECTIVENESS_REVIEW` opens new revisions for them; signatures made for the old revision → `invalid_signature`; no `signed` or `returned` revision is ever replaced or removed in a full run | CA-r, ISO-4.2.5 | FAIL |
| 12 | `.venv/bin/python -m pytest tests/product/test_state_machine.py::test_assign_section_author -q` | passes: after C14 assigns `sme` to a section, approving it needs `sme`'s `SECTION_AUTHOR` signature and the `owner`'s → `invalid_signature`; a section already signed keeps its old `author_id`; the trail entry holds `section` and `author_id`; unknown `author_id` or section → `invalid_params` | CA-r, ISO-4.2.5 | FAIL |
| 13 | `.venv/bin/python -m pytest tests/product/test_signatures.py::test_missing_signature_rejected -q` | passes: for every transition with signatures, removing each required signature in turn → `missing_signature`; HoQ is required for C11 when risk = high, for C2 when risk = high and `containment_needed=False`, and for C3 when risk = high and `cause_basis=probable_cause`, and not required otherwise (C11, C2 and C3 fire with low and medium risk without HoQ; C2 with high risk and `containment_needed=True`, and C3 with high risk and `cause_basis` = `root_cause` or `potential_cause`, fire without HoQ); C3 without `cause_basis` or with another value → `invalid_params` | CA-r, FDA-11 | FAIL |
| 14 | `.venv/bin/python -m pytest tests/product/test_signatures.py::test_separation_of_duties -q` | passes: author signing as approver → `separation_of_duties`; when the section author is the CAPA QAM, a QAM approver signature → `separation_of_duties` and an HoQ approver signature fires; the same person signing twice in C11 / C13 → `separation_of_duties`; with risk = high and the CAPA QAM as section author, C2 (`containment_needed=False`) and C3 (`cause_basis=probable_cause`) fire with exactly author + one HoQ signature, and a second HoQ signature → `invalid_signature` | CA-r, FDA-11 | FAIL |
| 15 | `.venv/bin/python -m pytest tests/product/test_signatures.py::test_invalid_signature_rejected -q` | passes: role not held, `SECTION_AUTHOR` by someone who is not the section author, CAPA QAM signature by `qam2`, approver signature by someone other than the actor, wrong meaning, `record_hash` for another transition / other params / an earlier state, an extra signature → `invalid_signature` | CA-c, FDA-11 | FAIL |
| 16 | `.venv/bin/python -m pytest tests/product/test_state_machine.py::test_rejected_attempt_changes_nothing -q` | passes: for one case of each rejection code of step 4 the record (all fields, all revisions) and the trail (length and last hash) are unchanged | CA-r | FAIL |
| 17 | `.venv/bin/python -m pytest tests/product/test_audit_trail.py -q` | passes: for each of E1–E5 and C1–C14 the new entry's `actor_id`, `record_kind`, `record_id`, `action`, `before_state`, `after_state`, `reason`, `params`, `signatures` and `revisions_opened` equal the values of that call (step 6); a full run receive → triage → … → `CLOSED` gives the expected action sequence and `verify()` is ok; changing any field of any entry, deleting, inserting, reordering an entry, or changing a `prev_hash` → `ok=False` with the right `first_bad_seq`; entries are frozen, every collection field is a tuple, and `entries` is a tuple | CA-r, ISO-4.2.5, FDA-11 | FAIL |
| 18 | `.venv/bin/python -m pytest tests/product/test_guards.py::test_every_guard_stub_is_wired -q` | passes, one case per (transition, guard) pair of step 7: merging a failing version of that one guard makes that transition → `guard_failed` with the guard's name in `detail`, while the other guards stay the defaults; with `DEFAULT_GUARDS` it fires; an unknown guard name → `ValueError` | CA-c | FAIL |
| 19 | `.venv/bin/python -m pytest tests/product/test_guards.py::test_capa_package_has_no_network_or_sdk_imports -q` | passes: an AST scan of every `capa/*.py` finds no import of the modules listed in step 1 | harness | FAIL |
| 20 | `.venv/bin/python -m pytest tests/product -q --collect-only -m "not req and not harness"` | exit code 5, all tests deselected: every product test has a `req` or `harness` marker | harness | FAIL |
| 21 | `git diff --exit-code $BASE -- pyproject.toml uv.lock` | exit code 0: no new dependency | harness | PASS |
| 22 | `.venv/bin/python -m pytest tests/product/test_diagram.py -q` | passes: `docs/capa-state-machine.md` equals `render_markdown()` byte for byte; `render_markdown()` has exactly the 50 arrows of the literal triple list in the test; `render_markdown(changed_table)` with one transition removed from a copy of `TRANSITIONS` differs from it and lacks that arrow | harness | FAIL |

## PO acceptance
none

## Out of scope
- Agents, the agent entry point and the fake agent; the UI; any API call.
- Persistence (database, files): records and the trail live in memory in this spec.
- Content of sections, actions, investigations, effectiveness checks, review reports; the finer
  guards (only named stubs here), including the transfer and acceptance of open items before a
  duplicate / merged cancellation (stub `cancellation_transfers_accepted`).
- The early failure signal path (I4); deadlines, reminders, escalation (CA-0); extensions;
  changing the CAPA owner or the CAPA's QAM.
- Real identity, login, re-authentication at signing (FDA-11 identity part, `DOMAIN_MODEL.md`
  §5.1 "Last").
- Logging rejected attempts in the trail.
- The requirement-marker check in `scripts/check` (the open-work list → *Next*); criterion 20 covers
  this spec's tests until then, and `/review` checks the IDs by hand.
- Updating `DOMAIN_MODEL.md` §10 *Verified by* / *Status*: Claude does it at loop close.
