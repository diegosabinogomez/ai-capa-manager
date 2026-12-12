# State machine invariants with property-based tests

Date: 2026-11-16 · Status: DONE
Critique: 2026-11-16, 15 findings (13 accepted, 1 partly accepted, 1 rejected)
Amendment 1 (PO, 2026-11-17, after the `/review` of `6ff7d83`): criterion 5 "On BASE" was
`n/a`, which a row without prefix may not have; now `FAIL (file missing)`.
Amendment 2 (PO, 2026-11-17, after the same `/review`, REJECT): the executor met the coverage
registry with a single fixed walk (`max_examples=1`, `stateful_step_count=1`, no strategy) and
weakened I7 after a failure. Adds floors for the settings, a count of real calls, one drawn
operation per rule, rules for the registry, invariant-named failure messages, and a clearer
step 9. Critique of amendments 1–2: 2026-11-17, 6 findings (5 accepted, 1 partly accepted).
Amendment 3 (PO, 2026-11-17, after the `/review` of `56351a4`): criterion 3 could not be met,
because Hypothesis 6.170.15 always writes its git-ignored constants cache `.hypothesis/constants/`
(even with `database=None`), and only a global setting forbidden by step 2 avoids it; that
cache is now allowed. The review also found that the derandomized seed comes from the machine
class's source text, so any edit to the class changes every example, and that coverage and F6
held only for the committed seed (2 of 5 no-op variants missed a pair, 1 raised a false
`I8 F6: accepted`). Adds criterion 9 (seed robustness), fixes the class name, states that a fixed
literal or position counts as a one-value choice, makes F6's actor and F14's hash precise, and
asks the report for every file edit and every command, after the commit included. Critique of
amendment 3: 2026-11-17, 5 findings (5 accepted).
Amendment 4 (PO, 2026-11-17, after the `/review` of `7dbb4c2`): the 30 s limit left a margin of
0.7–1.6 s (28.38–29.34 s by pytest's total time, 6 runs at load ~4), too small to be reliable,
and it leaves no room for the extra examples that seed-robust coverage needs. Of 994 generated
examples, 494 were invalid: 26.8 % were aborted because no rule was enabled. The limit becomes
45 s by pytest's total time; the executor's report gives 5 consecutive runs with `uptime`, each
≤ 40 s; and invalid examples must be reduced before `max_examples` is raised. The review also
found that coverage depended on which other test modules ran in the same process: variant
N = 42 passed with the file alone and failed inside the full suite (S6 missing). Criterion 9 and
the executor's seed variants now run each variant both with the file alone and with the full
suite, and both must pass (for `test_generator_coverage` in a variant, replaced by
amendment 5). The floors and every other requirement are unchanged. Critique of
amendment 4: 2026-11-17, 4 findings (4 accepted).
Amendment 5 (PO, 2026-11-17, after the executor's sixth run stopped): with about 500 random
examples, a deep pair (e.g. `EFFECTIVENESS_REVIEW cancel`) can be missing for some seed even
when the generator reaches it often; runs 3–6 each fixed one seed and broke another. The two
goals of criterion 9 are separated. Invariants: `TestStateMachineProperties` must still pass for
every seed variant, file alone and full suite. Coverage: the committed file must still reach all
64 labels (40 pairs, F1–F17, S1–S7), file alone and full suite; in the seed variants each label
may be missing in at most 2 of the executor's 10 variants and at most 1 of `/review`'s 5,
counted separately for the file-alone and the full-suite runs. `test_generator_coverage` now
names every missing label in one message so the misses can be counted; the test may not look
at which variant it runs in; `/review` draws its 5 seeds at random after the commit and repeats
3 of the executor's 10. This is a practical robustness check, not a statistical proof of
reachability. Every other requirement is unchanged. Critique of amendment 5: 2026-11-17,
6 findings (3 accepted, 3 partly accepted).
Amendment 6 (PO, 2026-11-17, after the executor's eighth run stopped): run 8 found no invariant
failure, but deep pairs (`pair CLOSURE_APPROVAL assign_section_author`,
`pair CLOSURE_APPROVAL cancel`) were still missing in 3 of 5 seed variants: asking one random
run to reach all 64 labels for every seed makes the executor tune weights to seeds. The two
goals are now two kinds of test. (1) `TestStateMachineProperties` stays random and checks
I1–I8 after every step, in the committed run and in every seed variant; it no longer has to
reach every label. A renamed `test_generator_health` keeps a floor on the committed seed only
(≥ 36 of the 40 pairs, ≥ 16 of F1–F17, ≥ 6 of S1–S7, and ≥ 1000 public calls), a minimum
check of label variety that a generator stuck in shallow states fails.
(2) A new deterministic test, `test_declared_walks`, runs declared walks (literal data, no
randomness, no Hypothesis) that reach every one of the 64 labels at least once, through the
same step executor as the random test (one function: call builders, model, labelling and
I1–I8 checks; shared code, not copies), in ≤ 5 s. Seed variants check invariants only. Mutations M1–M12 must be caught by the
two tests together, by an invariant failure; `/review` adds at least 3 unlisted mutations. It
adds criterion 10; `tests/product/test_state_machine.py::test_allowed_transition_fires`
already fires each allowed pair once, but without the independent model, I1–I8, faults or
scenarios, which is what the walks add. Every other rule is unchanged (real F14 hash, per-fault
domains in the random test, labels only from the operation just made in the current example,
complete report, stop rule, floors, no code that reads the variant). Critique of
amendment 6: 2026-11-17, 8 findings (6 accepted, 2 partly accepted).

## Problem
The state machine's tests are hand-written examples. The `/review` rounds of the skeleton found
3 defects in code whose tests all passed (HoQ co-signer fixed to one user; cancel blocked when
the section author is the CAPA QAM; `separation_of_duties` where `invalid_signature` was due):
each needed a combination of users, risk and history nobody had written down. Random sequences
of operations, checked after every step against rules that must always hold, find such
combinations without anyone having to think of them.

## Why now
- What this unblocks or solves now: the agent entry point spec (the open-work list → *Next*) is the
  first code that calls the machine on behalf of agents; it should build on a machine whose
  core promises (only humans move it, rejected calls change nothing, signed records are never
  lost) are checked over thousands of sequences, not ~485 hand-picked cases.
- What happens if it is not done: rule combinations stay checked only where someone wrote an
  example; each later spec (finer guards, UI, persistence) adds paths and the chance of an
  unnoticed hole grows, and the defects would surface in `/review` rounds or not at all.

## Requirements
Tests only: no requirement changes, no product rule is added. The invariants restate rules the
skeleton spec (`specs/2026-11-16-capa-state-machine-skeleton.md`, step 4 and its tables) already
fixed.

| ID | Part covered here | Verified by (criterion #) |
|----|-------------------|---------------------------|
| CA-a | Valid triage decisions by a QAM are accepted and set the event state and risk class the table says, in any order with other operations (I7, I8) | 2, 3, 4 |
| CA-c | Only listed transitions fire, only by the actors the table allows, never by an agent; high-risk triage cannot end without a CAPA (I1, I3, I7, I8) | 2, 3, 4 |
| CA-f | Effectiveness pass / fail moves as the table says after any history, rework included (I7) | 2, 3, 4 |
| CA-r | Rejected attempts change nothing; signed and returned revisions are never lost or changed; separation of duties in every stored signature set (I2, I5, I6, I8) | 2, 3, 4 |
| ISO-4.2.5 | Trail stays a valid hash chain, append-only, one entry per accepted operation with its real values (I3, I4, I5) | 2, 3, 4 |
| FDA-11 | Every stored signature is by a registered human who holds the role; forged, unregistered, agent or mis-hashed signatures and actors are rejected with the right code (I1, I6, I8) | 2, 3, 4 |

`DOMAIN_MODEL.md` §10 *Verified by* is updated by Claude at loop close (out of scope here).

## Change

### Approach
One new test file, `tests/product/test_state_machine_properties.py`, with a Hypothesis
**stateful test** (`hypothesis.stateful.RuleBasedStateMachine`, run through its `.TestCase`).
Each example builds a fresh `StateMachine` and fires a random sequence of operations through the
public API only. The complete list of names it may use from `capa/`: `StateMachine`,
`TransitionRejected`, its `receive_event`, `fire`, `events`, `capas`, `trail.entries`,
`trail.verify()`; `capa.signatures.signed_payload_hash`, `sign`, `SimulatedIdentity`,
`Signature`; `capa.guards.DEFAULT_GUARDS` (its keys only); and the records and enums of
`capa.model`. It never calls a name starting with `_` in `capa/`, never patches `capa/`, and
never changes `capa/`, `conftest.py` or the other tests.

The file has three tests (amendment 6):
- `TestStateMachineProperties` = the machine's `.TestCase`: random sequences, the invariants of
  step 6 after every step of every example, in the committed run and in every seed variant.
- `test_generator_health`: runs the same machine with
  `hypothesis.stateful.run_state_machine_as_test(<machine class>, settings=<same settings>)`
  and asserts the call count and the coverage floor of step 5 (*Generator health*). So a
  generator that stops reaching most cases fails `scripts/check`, not only a reader.
- `test_declared_walks`: deterministic; runs the declared walks of step 5 (*Declared walks*)
  and asserts that together they reach every allowed pair, every fault and every scenario, with
  the same invariant checks after every step. So every case is checked on every run, whatever
  the random seed.

### Steps
1. **Dependency.** `hypothesis` is added to the `dev` dependency group of `pyproject.toml` as
   `"hypothesis==6.170.15"` (exact pin, so the lock is the same whenever it is resolved);
   `uv.lock` then also pins its only dependency `sortedcontainers 2.4.0` (checked on PyPI
   2026-11-16). No other entry of `pyproject.toml` or `uv.lock` changes; `dependencies` stays
   `[]`.
   **Deviation from HARNESS.md → *Spec loop* step 2 (iv)**, valid only once the PO approves this
   spec in chat, and recorded in this loop's the internal loop log entry: the executor has no
   network, so instead of `uv sync --locked` Claude runs, during worktree preparation,
   `cd "$WT" && UV_CACHE_DIR="$TMPDIR/uv-cache" uv add --dev "hypothesis==6.170.15"`.
   It installs the packages in the worktree's `.venv` and leaves `pyproject.toml` and `uv.lock`
   modified and uncommitted; Claude checks that diff against criterion 7 before the launch. The
   executor commits both files unchanged, together with or before the test file.
   (Rejected alternative: an offline uv cache for the executor; the executor profile is
   untested with an extra uv cache dir, the internal loop log Loop 4.)
2. **Settings, fixed in the file:** `derandomize=True` (same examples on every run and machine,
   so `scripts/check` and the mutation rows are reproducible), `database=None` (Hypothesis writes
   no example database; it still writes its git-ignored constants cache `.hypothesis/constants/`,
   which is allowed, amendment 3), `deadline=None`, and fixed `max_examples` and
   `stateful_step_count` chosen so `test_generator_health` passes and the file (all three
   tests) runs in ≤ 45 s
   (the total time pytest prints, not wall-clock time; amendment 4) when `/review` runs
   criterion 2 (on the PO's machine), with **`max_examples >= 100` and
   `stateful_step_count >= 30`** (amendment 2). One module-level `SETTINGS` object holds them
   and both Hypothesis tests use it; no other `settings` argument (e.g. `phases`,
   `suppress_health_check`) is set, and no test overrides `SETTINGS`. `test_declared_walks`
   uses no Hypothesis at all (amendment 6).
   No `print_blob`, no `@seed` other than via `derandomize`. The file does not call
   `set_hypothesis_home_dir` or change any other global Hypothesis setting.
   `test_generator_health` also counts the public calls (`receive_event` / `fire`) really
   made during its run and asserts the count is ≥ 1000 (amendment 2).
   Since the random test no longer has to reach every label for every seed, `max_examples` may
   also be lowered below its current value to make room for `test_declared_walks`, never below
   the floors above (amendment 6).
   If the floors, the health floor, the declared walks, the 45 s limit and the 40 s margin
   below cannot all hold, do not lower the floors, loop over tables inside a step of the random
   test, or drop coverage: stop and report (step 9).
   **Runtime margin (amendment 4).** 45 s is a ceiling, not a target. Before raising
   `max_examples` above the value of `7dbb4c2` (500), the executor first reduces invalid
   examples. Hypothesis aborts an example when no rule is enabled, so duplicated rules and rules
   whose precondition is almost always false are merged or removed; any weighting they carried
   moves into the strategies of the remaining rules (step 5), and every pair, fault and scenario
   stays drawable. The baseline is `7dbb4c2` with `max_examples=500`: 500 valid and 494 invalid
   examples of `TestStateMachineProperties`. `max_examples` may be raised above 500 only if the
   final file, still at 500, has fewer than 494 invalid examples. The report copies the full
   `--hypothesis-show-statistics` output of `TestStateMachineProperties` for the baseline and for
   the final commit. It also gives 5 consecutive runs of
   `.venv/bin/python -m pytest tests/product/test_state_machine_properties.py -q -p no:cacheprovider`
   on the final commit, as 5 literal, contiguous blocks, each with: the output of `uptime` run
   just before, the exact command, and pytest's final `… passed in …s` line. In every run,
   pytest's total time is ≤ 40 s.
3. **Fixtures inside the test** (copied, not imported from `conftest.py`, because stateful
   tests cannot use pytest fixtures): the 8 users of `tests/product/conftest.py` (`qam`, `qam2`,
   `hoq`, `hoq2`, `owner`, `sme`, `viewer`, `admin`) with the same roles; the same fixed UTC
   clock; one `AgentActor("test-agent", "fake-model", "v0")` (data only, no API); one
   unregistered identity (`ghost`, no roles); and forged identities (a registered id returning a
   `User` with an extra role). Guards: the machine is built with `guards=` mapping every name of
   `DEFAULT_GUARDS` to a wrapper that returns `None` unless the test has armed that one guard
   for the next call (fault F16), then returns a non-empty string.
4. **Model (oracle) kept by the test, independent of the machine's code.** For every record the
   test tracks: kind, state, risk class, `qam_id`, `owner_id`, section authors, `closure_rework`,
   the event's `capa_id`, and the ids of all records. It updates the model only from the rules
   of the skeleton spec's step 4 table (targets, closure rework I3, effectiveness fail →
   `INVESTIGATION`), never by reading them back from the machine. It may import the literal
   `EXPECTED_TRANSITIONS` table from `tests/product/test_state_machine.py` (written
   independently of `capa/`); it must not import `TRANSITIONS` or any helper from
   `capa/state_machine.py`.
5. **Rules (operations the random test fires).** Each step picks one rule, and **each rule fires
   exactly one operation** (one `receive_event` or one `fire`) on the machine built by the
   example's `@initialize`; the machine is never rebuilt or reset inside an example. Every call
   to `receive_event` or `fire` made by the random test, direct or through a helper, happens
   inside a `@rule`; `@initialize` only builds the machine and the model, and invariants and
   `teardown` only read. `test_declared_walks` makes its calls outside Hypothesis, only through
   the shared step executor of *Declared walks* (amendment 6). Every choice below (record, transition, actor, params, co-signer, fault, armed guard)
   is drawn with a Hypothesis strategy (e.g. `st.data()`, `st.sampled_from`, bundles) over all
   the values the rule allows in the current model state (never `st.just` or a one-value
   filter where the domain has more than one value), never taken in a fixed order or by a loop
   over `ALLOWED_PAIRS`, the fault list or the scenarios (amendment 2). Where the domain has more
   than one value, a fixed literal or a fixed position is a one-value choice too and is not
   allowed (e.g. always `viewer`, always the first or the last signature, always role `ADMIN`,
   always source `audit`); where the domain really has one value (e.g. C6 `trigger` =
   `window_elapsed`, the CAPA QAM for a `capa_qam` transition) a fixed value is fine. For a
   fault the domains are (amendment 3): F1 — the record id among ids not in the model, and the
   transition among all transitions; F5 — all transitions of either kind not allowed from the
   record's model state; F6 — as in step 7; F7 — for `fire`: one required param removed, an
   unknown param added, or `rationale` / `reason` / `comment` = `""` where the transition has
   one, and which param; for `receive_event`: an id already used with another source, an empty
   id, or an empty source; F9–F15, F17 — which signature, among those of the call the fault
   applies to; F13 — the role, among the roles its signer does not hold; F14 — the other
   transition or the other params. The machine class is named `StateMachineProperties` and its
   first statement is its docstring (criterion 9 relies on both). Strategies may depend on
   the model state and may be weighted toward pairs, faults and scenarios not yet seen, but no
   fixed list or replay of operations is allowed. Scenarios S1–S7 happen when the drawn
   sequence produces them; they are not scripted. The registry gets an entry only from the
   operation just made: a pair from that call's before state and transition, a fault from the
   one F applied to it, a scenario when the model's history shows it; nothing else writes to
   the registry. A scenario's history is that of the current example (in `test_declared_walks`:
   the current walk) only: every part of a scenario (e.g. both halves of S2 or S3) must happen
   in the same example, never combined across examples or walks (amendment 6).
   An R1 / R2 call that raises `TransitionRejected` fails with a message that starts with `I7`;
   an R3 / R4 call that does not raise, or raises another code, fails with a message that starts
   with `I8 <F-id>`.
   - **R1 valid receive:** `receive_event` by a user with `QAM`, a new id and a non-empty source.
   - **R4 receive fault:** a valid R1 call with one change from the faults that apply to
     `receive_event`: F2, F3, F4, F6 (actor without `QAM`), F7 (an id already used, with
     another `source`; or an empty id or source).
   - **R2 valid call:** pick an existing record and a transition allowed from its model state;
     build a fully valid call from the model: an allowed actor (any QAM for triage; the CAPA QAM;
     any HoQ as approver when the section author is the CAPA QAM; owner or CAPA QAM where the
     table allows either), valid params drawn at random from their allowed values
     (`risk_class` all three where allowed; `containment_needed` both; `cause_basis` all three;
     `result` both; `target_section` all six; `owner_id` and `author_id` any registered user,
     the CAPA QAM, HoQs and `qam2` included; cancel reasons all three, with a successor among the
     other open CAPAs when one exists), and the exact signatures the table requires, with the
     HoQ co-signer chosen at random among HoQs who are neither the actor nor the section author.
   - **R3 fire fault:** build a valid call as in R2, then change exactly one thing, chosen from
     the fault list (step 7) among the faults that apply to that call.
   It may weight R2 toward forward transitions so that deep states (`CLOSURE_APPROVAL`, rework
   after `return_from_closure`, `INVESTIGATION` after an effectiveness fail) are reached, and
   may steer choices (e.g. which HoQ co-signs) toward the scenarios below.

   **Coverage registry.** A set the test adds to **only after** the real call has
   returned (for an accepted call) or raised `TransitionRejected` with the expected code (for a
   fault): `("pair", <before state>, <transition>)` for every accepted R2 call;
   `("fault", <F-id>)` for every R3 / R4 fault; `("scenario", <S-id>)` when a scenario below
   has happened. `REQUIRED_LABELS` is a module-level set built explicitly from the 40 pairs of
   `ALLOWED_PAIRS` (imported from `tests/product/test_state_machine.py`), F1–F17 and S1–S7,
   with the registry's label strings (64 labels). The two Hypothesis tests and `test_declared_walks`
   each fill their own registry (each cleared at the start of its test), through the same
   labelling code (amendment 6). The random test also records `hypothesis.event(...)` with
   the same labels (for criterion 4; the events are a report, the registry is the check).

   **Generator health (amendment 6, replaces the full-coverage check of the random test).**
   `test_generator_health` runs the machine as in *Approach*, then asserts, in this order and
   as its last statements: the count of real public calls is ≥ 1000 (step 2); the registry
   holds ≥ 36 of the 40 pairs, ≥ 16 of F1–F17 and ≥ 6 of S1–S7. Each assertion message starts
   with `HEALTH` and the failing one names the counts and the missing labels of its group
   (e.g. `HEALTH pairs 34 of 40 (floor 36), missing: pair CLOSURE_APPROVAL cancel; …`). It
   checks the committed seed only; in a seed variant it may fail (*Seed variants*). The floors
   are fixed in the file as module-level constants; they may not be lowered. They are a minimum
   check of label variety, not a proof that the generator is not degenerate: `/review` still
   reads the strategies (criterion 2).

   **Declared walks (amendment 6).** `test_declared_walks` runs a fixed list of walks, declared
   as module-level literal data in the file (a named prefix, e.g. the steps that lead to
   `CLOSURE_APPROVAL`, may be declared once and reused by concatenation). Each walk starts from
   a fresh `StateMachine`, users, guards and model, built by the same code as the random
   test's `@initialize`, and is a list of steps. Each step is exactly one operation, an R1, R2,
   R3 or R4 call as defined above, written as a literal record with: the operation kind, the
   record (a reference to a record created earlier in the same walk), the transition, the
   actor id, the complete params, the complete signature choices (signers, roles, meanings,
   co-signer), and for a fault its F-id and every choice of that fault (which param or
   signature, the role, the armed guard, the other transition or params for F14). The walk
   runner may resolve only record references; it may not choose, fill in or infer any of these
   fields from a table or the machine. A step has no label field and no expected-code field.
   Walks are not computed from `ALLOWED_PAIRS`, `EXPECTED_TRANSITIONS`, the fault list, the
   scenarios or the machine, and use no randomness and no Hypothesis. The rule against fixed
   literals and one-value choices above applies to the random rules only; walks are literal by
   design.
   - **One step executor (shared code, not copies).** The file has exactly one function that
     executes a concrete step (e.g. `execute_step(context, step)`): it builds the call and its
     signatures (F14 with a real `signed_payload_hash`), makes the one public call, checks I2 /
     I3 around it and I8 for a fault (expected code from step 7, from the F-id), updates the
     model of step 4, writes the labels (pairs and faults from the real call, scenarios from
     the current example's model history), and then runs the one function that checks I1 and
     I4–I7, the same one the random test's `@invariant` runs. Every `receive_event` / `fire` in
     the file is inside this executor. The random rules only draw a concrete step and pass it
     to the executor; a walk only supplies its literal step. The executor takes no mode or
     caller argument and does not branch on which test calls it; a check of step 6 that exists
     in only one of the two paths, or in two copies, is not allowed.
   - **After every step of a walk**, the same I1–I8 checks therefore run as after every step of
     the random test. A declared valid step that is rejected fails with `I7`; a declared fault
     that is accepted or gets another code fails with `I8 <F-id>`.
   - **Coverage.** Together the walks reach all 64 labels: every pair, every fault with its
     expected code of step 7, every scenario (in one walk each, as above). The last statements
     of the test are exactly `missing = sorted(REQUIRED_LABELS - <walks registry>)` and
     `assert not missing, "COVERAGE missing: " + "; ".join(missing)`; no logic or assertion
     follows. A walk step whose label is already reached is allowed (walks need prefixes). At
     least 3 labels (for criterion 10) are each reached by exactly one step, that step is the
     last step of its walk, and the report names them.
   - **Runtime.** The test takes ≤ 5 s by pytest's `--durations=0` line for its call, and it
     is the same on every run (no Hypothesis, no seed).

   **Scenarios** (each is what one or more mutations need to be seen):
   - S1 — C3 with risk = high and `cause_basis=probable_cause`, approver = the CAPA QAM, accepted
     with a HoQ co-signature (M1).
   - S2 — an accepted call where `hoq2` is the HoQ co-signer, and another where `hoq` is (M3).
   - S3 — F6 with `qam2` firing a "CAPA QAM" or "approver" transition on a CAPA whose QAM is
     `qam`, and with `qam` on a CAPA whose QAM is `qam2` (M2).
   - S4 — an accepted `cancel` from a section state whose section author is the CAPA QAM (M4).
   - S5 — `return_from_closure` to a section other than `effectiveness`, then the accepted
     approval of that section, ending in `CLOSURE_REVIEW` (M10).
   - S6 — an accepted `return_section` while `closure_rework` is set, then the accepted approval
     of that section, ending in `CLOSURE_REVIEW` (M12).
   - S7 — entering a section whose current revision is `signed` (through C12 or C8 fail), which
     opens revision n + 1 (M6).
6. **Invariants**, checked after every step (`@invariant()` or inside the rule), each in a
   function or assertion message that names it (`I1` … `I8`):
   - **I1 only humans.** Every trail entry has `actor_kind == "human"` and an `actor_id` that is
     a registered user; no entry has the agent's name as actor or signer.
   - **I2 a rejected call changes nothing.** When a call raises `TransitionRejected`, `events`,
     `capas` (all fields, all revisions) and `trail.entries` equal their values before the call.
     Any other exception fails the test.
   - **I3 one entry per accepted call**, in three cases:
     (a) an accepted `receive_event` adds exactly one entry: `action "event_received"`, the new
     event id, `record_kind "event"`, `before_state None`, `after_state TRIAGE_REVIEW`, no
     signatures;
     (b) any other accepted `fire` except `triage_open_capa` adds exactly one entry with the
     call's `record_id`, `action` = the transition, actor id and signatures, `before_state` = the
     model's state before, `after_state` = the model's state after, and that (before, after)
     pair allowed for that transition by `EXPECTED_TRANSITIONS`;
     (c) an accepted `triage_open_capa` adds exactly two entries: first the event's, as in (b);
     then `action "capa_created"`, `record_kind "capa"`, the new CAPA id, `before_state None`,
     `after_state PROBLEM_RISK`, no signatures, and `revisions_opened` = revision 1 of all six
     sections.
   - **I4 the trail is a valid, append-only chain.** `trail.verify().ok` is true; the entries
     before the step are an exact prefix of the entries after it; `seq` is 1, 2, 3, …
   - **I5 revisions are never lost or changed.** Every revision that was `signed` or `returned`
     at an earlier step is still in the CAPA and equal to what it was. For each CAPA and section:
     numbers are 1 … n with no gap; revision 1 has `supersedes None`, revision k > 1 has
     `supersedes k - 1`; only revision n may be `open`, all others are `signed` or `returned`.
   - **I6 separation of duties in stored signatures.** Every `signed` revision has exactly one
     `authored` signature, by its `author_id` with role `SECTION_AUTHOR`, and no `approved`
     signature by its `author_id`; every `returned` revision's signer is not its `author_id`;
     in every revision and every trail entry no signer appears twice, and every signer is a
     registered user who holds the signature's role (`SECTION_AUTHOR` = that revision's
     author).
   - **I7 valid calls are accepted and the machine agrees with the model.** Every R1 and R2 call
     is accepted. After every step, the machine has exactly the model's record ids, and for each
     record its state, risk class, `qam_id`, `owner_id`, section authors, `closure_rework` and
     event `capa_id` equal the model's.
   - **I8 a single fault is rejected with its code.** Every R3 and R4 call raises `TransitionRejected`
     with the code of step 7 (and for F16 `detail` = the armed guard's name).
7. **Fault list** (one change to an otherwise valid call; codes from the skeleton spec, step 4
   check order; each checked on `0d28974` on 2026-11-16):

   | F | Change | Expected code |
   |---|---|---|
   | F1 | record id that does not exist | `unknown_record` |
   | F2 | actor is the `AgentActor` (`fire` and `receive_event`) | `agent_not_allowed` |
   | F3 | actor is the unregistered identity | `unknown_actor` |
   | F4 | actor is a forged identity (registered id, extra role) | `unknown_actor` |
   | F5 | a transition not allowed from the record's state, by an otherwise valid actor (params and signatures: any; this check runs before theirs) | `forbidden_transition` |
   | F6 | for `fire`: actor drawn among all the registered users the table does not allow for that transition on that record in its model state, so never the CAPA owner or the CAPA QAM where the table allows them; for `receive_event`: drawn among all the registered users without `QAM` (amendment 3; e.g. `qam2` for the CAPA QAM, a QAM as approver when the author is the CAPA QAM, `viewer` / `admin` for triage or `receive_event`) | `wrong_role` |
   | F7 | one required param removed, an unknown param added, or `rationale` / `reason` / `comment` = `""` (signatures made for the changed params); `receive_event` with an id already used | `invalid_params` |
   | F8 | `triage_no_action` / `triage_correction_only` with `risk_class=high` (signatures made for these params) | `risk_high_requires_capa` |
   | F9 | one required signature removed | `missing_signature` |
   | F10 | an exact copy of one valid signature added | `separation_of_duties` |
   | F11 | the section author's `authored` signature changed to `approved` (C1–C5, C7, C8) | `separation_of_duties` |
   | F12 | one extra signature, right hash, by a registered user who holds its role and does not sign this call already; or any signature on a transition that needs none (C6, C10, C14) | `invalid_signature` |
   | F13 | one signature's role changed to a role its signer does not hold | `invalid_signature` |
   | F14 | one signature's `record_hash` made with `signed_payload_hash` for another transition or other params (a real hash, not an arbitrary string; amendment 3) | `invalid_signature` |
   | F15 | one signature's meaning changed (`approved` / `authored` → `rejected`; `rejected` → `approved`), except the F11 case | `invalid_signature` |
   | F16 | one guard of the transition armed to fail (transitions with guards) | `guard_failed` |
   | F17 | one signature's `signer_id` replaced by an unregistered id (the agent's name) | `invalid_signature` |

8. **Markers.** The test class carries `@pytest.mark.req("CA-a", "CA-c", "CA-f", "CA-r",
   "ISO-4.2.5", "FDA-11")`.
9. **If an invariant fails on the current code:** do not change `capa/`, do not weaken,
   skip or `xfail` the invariant, and commit nothing that fails `scripts/check`.
   - If the cause is a defect in the test's own code (its model, builders or labels) and the fix
     makes the test check the spec's rule correctly, fix it and continue. *Weakening* means
     anything that makes a check accept more: removing or narrowing an assertion, exempting a
     transition, state, field or fault from it, or lowering a setting (amendment 2). A fix that
     needs weakening is not allowed: stop.
   - Otherwise (a suspected product defect, or a fix that needs weakening, or step 2's floors
     cannot hold): stop.
   - Either way, the report lists every invariant failure seen during the run: the invariant,
     the shrunk failing example Hypothesis printed, the diagnosis (code or test defect, and
     why), and what was changed. When stopping, Claude decides with the PO (a product fix is its
     own spec).
   - The report's command list has every command run, one per line, repeats included, and
     every edit to any file (temporary instrumentation included), also those after the commit
     (amendment 3).
   - Before committing, the executor runs the seed variants N = 1 … 10 on its working tree, as
     in *Seed variants* below, with its own `.venv` (no clone, no network), and reports each
     result, file alone and full suite (amendment 4), with the `HEALTH` message of each run, if
     any (amendment 6). A variant run that fails in any way other than the `HEALTH` assertion
     allowed in *Seed variants* is an invariant failure as above (amendment 3). A missing label
     in a variant is no longer a defect (amendment 6).
   - A declared walk that fails is handled the same way: an invariant failure on the current
     code is diagnosed as above (test defect: fix the walk or the shared code without
     weakening; product defect or a fix that needs weakening: stop). A walk may not be removed
     or shortened so that its label is no longer reached (amendment 6).

### Seed variants (criterion 9 and step 9, amendment 3)
With `derandomize=True`, Hypothesis seeds each run from the source text of the machine class
(comments ignored), so any edit to the class changes every example. A variant inserts one
no-op class attribute after the class docstring, which changes the seed and nothing else. From
the root of the tree under test, for one integer `N`:
```
cp tests/product/test_state_machine_properties.py "$TMPDIR/props.orig"
.venv/bin/python -I -c 'import ast, pathlib, sys
p = pathlib.Path(sys.argv[1]); lines = p.read_text().splitlines(True)
cls = [n for n in ast.parse("".join(lines)).body if isinstance(n, ast.ClassDef) and n.name == "StateMachineProperties"]
assert len(cls) == 1 and isinstance(cls[0].body[0], ast.Expr) and isinstance(cls[0].body[0].value, ast.Constant)
lines.insert(cls[0].body[0].end_lineno, "    _review_variant = %d\n" % int(sys.argv[2])); p.write_text("".join(lines))' tests/product/test_state_machine_properties.py N
[ ! -e .hypothesis/constants ] || find .hypothesis/constants -delete
.venv/bin/python -m pytest tests/product/test_state_machine_properties.py -q -p no:cacheprovider
[ ! -e .hypothesis/constants ] || find .hypothesis/constants -delete
.venv/bin/python -m pytest tests -q -p no:cacheprovider
cp "$TMPDIR/props.orig" tests/product/test_state_machine_properties.py
```
Each variant has two pytest runs: the file alone, and the full suite with the same variant in
place (amendment 4; the result must not depend on which other modules run in the same
process). Each run starts without Hypothesis's constants cache, so the second run inherits
nothing from the first (the cache is git-ignored and Hypothesis rebuilds it; the command above
removes exactly that folder and works where `rm -rf` is not allowed, amendment 5).
In each run (amendment 6, replaces the coverage allowance of amendment 5): I1–I8 must hold
after every step of every generated example, and the variants set no coverage or health
requirement. `TestStateMachineProperties` passes, `test_declared_walks` passes (it does not
depend on the seed), and every other test passes; `test_generator_health` still runs, so that
its result is visible, and may fail only with an assertion whose message starts with `HEALTH`.
Its message, if any, is reported; there is no threshold across variants. The variants sample
seeds; they show robustness, not that the invariants hold for every possible seed. The committed file, without a variant, gets no
allowance: all tests pass, file alone (criterion 2) and full suite (criterion 1).
The test may not depend on the variant: no code reads `_review_variant` (its presence or
value), the class's source text or hash, or anything else that tells a variant run from the
committed one (amendment 5).
The executor uses N = 1 … 10 and checks afterwards that the file is byte-for-byte as before
(`cmp` with its saved copy); these temporary edits go into its report. For each of the 20 runs
the report copies pytest's output from the summary line of failures to the end, unsummarized
(the full `HEALTH` message, or the pass line), then a table of each variant's result for both
runs (amendment 6). After the commit, `/review` draws its 5 values of
`N` at random: 5 distinct integers from 11 … 100000, e.g. with
`.venv/bin/python -c 'import random; print(sorted(random.SystemRandom().sample(range(11, 100001), 5)))'`,
and writes the command and the values in its review so the run can be repeated. `/review`
also repeats 3 of the executor's 10 variants, drawn the same way from 1 … 10, and compares
their results (pass, or the exact `HEALTH` message) with the report (amendments 5, 6).
Every label is checked on every run by `test_declared_walks`, not by the seed variants.

### Mutations used by `/review` (criterion 5)
Each is one exact text replacement in `capa/state_machine.py` at HEAD (old text occurs exactly
once; checked on `0d28974`). "\n" is a line break; leading spaces are part of the text.

| M | Defect it plants | Old text → new text | Expected to break |
|---|---|---|---|
| M1 | no HoQ co-signature for C3, high risk, probable cause | `or (transition == "approve_investigation" and record.risk_class == RiskClass.HIGH and params["cause_basis"] == "probable_cause")` → `` (empty) | I7 |
| M2 | any QAM may approve a section | `else user.id == record.qam_id` → `else Role.QAM in user.roles` | I8 (F6) |
| M3 | HoQ co-signer fixed to `hoq` | `"""Return the HoQ co-signer supplied for this transition, if it is eligible."""` → same text + `\n        return "hoq"` | I7 |
| M4 | author-approval check applied to every transition (blocks cancel when the author is the CAPA QAM) | `if transition in {\n            "approve_problem_risk",` → `if {\n            "approve_problem_risk",` | I7 |
| M5 | wrong code for a repeated signer | `raise TransitionRejected("separation_of_duties")\n        if transition in {` → `raise TransitionRejected("invalid_signature")\n        if transition in {` | I8 (F10) |
| M6 | re-entering a section drops its old revision | `revisions=record.revisions + (revision,)` → `revisions=tuple(r for r in record.revisions if r != current) + (revision,)` | I5 |
| M7 | guards run after the change is applied | the 5 lines from `        for guard_name in spec.guards:` to `        return self._apply(record, transition, user, signatures, params, now)` → `        now = self._now()\n        result = self._apply(record, transition, user, signatures, params, now)\n        for guard_name in spec.guards:\n            if self.guards[guard_name](record, params) is not None:\n                raise TransitionRejected("guard_failed", guard_name)\n        return result` | I2 |
| M8 | agents act as the QAM | `raise TransitionRejected("agent_not_allowed")` → `return self.users["qam"]` | I1, I8 (F2) |
| M9 | signature hash not checked | ` or signature.record_hash != signed_payload_hash(record, transition, params):` → `:` | I8 (F14) |
| M10 | closure rework never cleared | `            closure_rework = None\n` → `` (empty) | I7 |
| M11 | duplicate `receive_event` resets the existing event | `        if not isinstance(event_id, str) or not event_id or not isinstance(source, str) or not source or event_id in self.events:` → `        if isinstance(event_id, str) and event_id in self.events:\n            self.events[event_id] = QualityEventRecord(event_id, source, EventState.TRIAGE_REVIEW, None, None)\n` + the old text | I2 |
| M12 | a return during closure rework drops the rework | `            opened = ((section, next_revision.number),)\n` → same text + `            closure_rework = None\n` | I7 |

The existing tests already catch all twelve (checked 2026-11-16); the rows check that the new
file catches each **on its own**, so it is at least as sensitive as the hand-written suite and
not a test that passes on anything. "The new file" is its tests together (amendment 6): a
mutation is caught only when pytest reports `TestStateMachineProperties` or
`test_declared_walks` as failed and the `AssertionError` (or `TransitionRejected` turned into
an assertion) raised in that test has a message that starts with one of `I1` … `I8`;
`/review` records the failing test id and the exact message. A failure only of
`test_generator_health` (an invariant failure raised there included) or only of the walks'
`COVERAGE missing:` does not count.
**Unlisted mutations (amendment 6).** `/review` also writes at least 3 mutations of its own,
not in the table and not known to the executor, before running them: each one exact text
replacement in `capa/` (old text occurs exactly once at HEAD) that breaks a rule of step 6, with
the invariant it expects to break. Each is run like M1–M12 and must be caught the same way. An
uncaught one is a FAIL of criterion 5, unless `/review` shows that the rule it breaks is not
one of I1–I8 (then it is a finding for the open-work list).

## Agent card
none

## Files to read
- `capa/model.py`, `capa/state_machine.py`, `capa/signatures.py`, `capa/audit_trail.py`,
  `capa/guards.py`
- `specs/2026-11-16-capa-state-machine-skeleton.md` → *Change* step 4 (check order, transition
  table, signature rules) and step 2 (revisions, re-entry rule, section author)
- `tests/product/conftest.py`, `tests/product/test_state_machine.py` (`EXPECTED_TRANSITIONS`)
- Hypothesis web docs are not reachable (no network), but the package is installed in the
  worktree's `.venv` before the launch (step 1), so its source and docstrings
  (`hypothesis.stateful`, `hypothesis.settings`) are; say in the report if you needed more.

## Files to change
- `tests/product/test_state_machine_properties.py` (new)
- `pyproject.toml`, `uv.lock` — only as produced by Claude in step 1; the executor commits them
  unchanged.

## Outside git
- `hypothesis` 6.170.15 and `sortedcontainers` 2.4.0 installed in the worktree's `.venv` · Claude,
  during worktree preparation (step 1) · before the launch · undo: the worktree is removed at
  close.
- The same two packages in the main checkout's `.venv` · Claude runs `UV_CACHE_DIR="$TMPDIR/uv-cache"
  uv sync --locked` on `main` · right after the merge, before `scripts/check` on `main` · undo:
  `git revert` of the merge, then `uv sync --locked` again.
- `/review` builds each temporary clone's `.venv` with
  `UV_CACHE_DIR="$TMPDIR/uv-cache" uv sync --locked --python 3.12` (needs network for the two
  new packages; the executor never runs this) · `/review` · before running criteria · undo:
  none needed (temporary clones).

## Acceptance criteria
`$NEW` = `tests/product/test_state_machine_properties.py`. Every pytest command adds
`-p no:cacheprovider`. Clones get their `.venv` as in *Outside git*.

| # | Command | Expected result | Req. IDs | On BASE |
|---|---------|-----------------|----------|---------|
| 1 | `scripts/check --base $BASE` | `RESULT: PASS`, nothing new vs. BASE; the full HEAD suite passes (the 485 tests of BASE plus the new ones) | harness | PASS |
| 2 | `.venv/bin/python -m pytest $NEW -q -p no:cacheprovider -v` | 3 tests pass (`TestStateMachineProperties`, `test_generator_health` and `test_declared_walks`; amendment 6) in ≤ 45 s in total, by the total time pytest prints (amendment 4). `/review` also reads the executor's report: the 5 literal run blocks of step 2 (each with `uptime`, command and pytest's final line, each ≤ 40 s) and the two `--hypothesis-show-statistics` outputs (baseline `7dbb4c2` and final); a missing or incomplete block, or `max_examples` above 500 with 494 or more invalid examples, is a FAIL (amendment 4). `/review` also reads the file: I1–I8 of step 6 are each executable assertions named `I1` … `I8`; F1–F17 with the codes of step 7; S1–S7; the registry is filled only after the real call (step 5); it uses only the `capa/` names listed in *Approach*; one `SETTINGS` object as in step 2, with `max_examples >= 100` and `stateful_step_count >= 30`; no other settings and no override; `test_generator_health` asserts ≥ 1000 real public calls and the floors of step 5 with `HEALTH` messages, as its last statements; every rule fires one operation and draws its choices with non-degenerate strategies, no loop over tables or replay list, no machine reset inside an example, no `receive_event` / `fire` of the random test outside a `@rule`, every public call in the file only inside the one step executor of step 5, registry entries only from the operation just made in the current example (step 5); the model of step 4 is compared field by field in I7 (amendment 2); `test_declared_walks` as in step 5 (*Declared walks*): literal walks, no randomness or Hypothesis, the same builders, model, labelling and I1–I8 code as the random test (no second copy of a check), the same checks after every step, the exact `COVERAGE missing:` final assertion (amendment 6) | CA-a, CA-c, CA-f, CA-r, ISO-4.2.5, FDA-11 | FAIL (file missing) |
| 3 | run `.venv/bin/python -m pytest $NEW -q -p no:cacheprovider --hypothesis-show-statistics` twice, then `git status --porcelain --ignored` | both runs pass and print the same example counts and the same event list (timings may differ); no new file appears except Hypothesis's git-ignored constants cache `.hypothesis/constants/` (amendment 3): no `.hypothesis/examples/`, no other `.hypothesis/` subfolder, no other new file | CA-r, ISO-4.2.5 | FAIL (file missing) |
| 4 | the statistics output of #3 | a report, no threshold (amendment 6): `/review` lists which of the 64 labels are missing from the events of `TestStateMachineProperties`; the checks are `test_generator_health` (its own registry, floors of step 5) and `test_declared_walks` in #2 | CA-a, CA-c, CA-f, CA-r, FDA-11 | FAIL (file missing) |
| 5 | in a fresh clone of HEAD: first `$NEW` must pass unmutated; then, for each of M1–M12 and each of `/review`'s own unlisted mutations (at least 3, written in the review before running; *Mutations*, amendment 6) separately (fresh copy of the mutated file each time): apply the replacement (old text must occur exactly once), run `.venv/bin/python -m pytest $NEW -q -p no:cacheprovider` | exit code 1 for every mutation, and the mutation is caught as defined in *Mutations* (`TestStateMachineProperties` or `test_declared_walks` fails with a message that starts with the invariant listed for it or another of I1–I8; a failure of `test_generator_health` or a `COVERAGE missing:` alone does not count; amendment 6); `/review` notes the failing test id or ids and the exact message, and reports one PASS / FAIL per mutation | CA-c, CA-r, ISO-4.2.5, FDA-11 | FAIL (file missing) |
| 6 | `git diff --stat $BASE -- capa/ tests/product/conftest.py tests/product/test_state_machine.py tests/product/test_signatures.py tests/product/test_audit_trail.py tests/product/test_guards.py tests/product/test_diagram.py docs/` | empty: no product code, existing test or doc changes | harness | PASS |
| 7 | `git diff $BASE -- pyproject.toml uv.lock` | `pyproject.toml`: one added line `"hypothesis==6.170.15",` in `dev`; `uv.lock`: only the new `hypothesis` 6.170.15 and `sortedcontainers` 2.4.0 package entries and the project's dev-dependency lines for `hypothesis`; no other package's version or hash changes | harness | FAIL |
| 8 | `.venv/bin/python -m pytest tests/product -q -p no:cacheprovider --collect-only -m "not req and not harness"` | exit code 5, all deselected: the new test carries the `req` marker | harness | PASS |
| 9 | in a fresh clone of HEAD, the *Seed variants* procedure (step 9 section) for each of 5 values of `N` that `/review` draws at random after the commit from 11 … 100000, as *Seed variants* says, writing the command and values in its review (amendments 3, 5); plus 3 of the executor's variants 1 … 10, drawn the same way, compared with the report | for each of the 5 variants and each of its two runs (file alone, full suite with the variant in place; amendment 4): `TestStateMachineProperties`, `test_declared_walks` and every other test pass, except that `test_generator_health` may fail only with an assertion whose message starts with `HEALTH` (amendment 6); `/review` lists each variant's `HEALTH` message, if any; for the 3 repeated executor variants, the results match the report. Invariants hold in every variant run, file alone and with other modules loaded; coverage is checked by `test_declared_walks`, not here (no time limit for this row) | CA-a, CA-c, CA-f, CA-r, ISO-4.2.5, FDA-11 | FAIL (file missing) |
| 10 | run `.venv/bin/python -m pytest $NEW -q -p no:cacheprovider --durations=0 -k test_declared_walks` twice; then, for 3 labels that `/review` picks among those reached by exactly one step that is the last step of its walk (step 5, *Coverage*), each time in a fresh copy of `$NEW`: delete that one step from the walk data and run the same command (amendment 6) | both unmodified runs pass, with the test's call ≤ 5 s and the same passed / deselected counts; each modified run fails with exactly `COVERAGE missing: <that label>` and nothing else; fewer than 3 such labels is a FAIL; `/review` writes the 3 labels and the deleted lines in its review | CA-a, CA-c, CA-f, CA-r, ISO-4.2.5, FDA-11 | FAIL (file missing) |

## PO acceptance
none

## Out of scope
- Any change to `capa/` or to existing tests; any new product rule or requirement ID.
- Fully random calls (not one fault away from a valid call): accepting them would need a full
  validity predicate in the test; considered for a later spec if the fault list proves too
  narrow.
- Users with several global roles (e.g. QAM and HoQ at once): the domain model does not say
  whether one person may hold both; not generated here.
- Event / CAPA id collisions (the internal loop log Loop 5 note) and the early failure signal.
- Mutation testing tools (`mutmut`) and coverage (the open-work list → *Later*).
- `DOMAIN_MODEL.md` §10 *Verified by* updates (Claude at loop close, with the PO's OK).
