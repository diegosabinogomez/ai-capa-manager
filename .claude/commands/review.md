---
description: Review an executor's spec branch — PASS/FAIL per acceptance criterion, requirement IDs, scope, full diff, verdict
argument-hint: <path to spec> <path to executor report> <report sha256> [<eval evidence file>]
model: opus
---

<!-- Harness: generic. Adapted 2026-11-16 from the earlier harness /review (V3): no shared DB,
     no harness_check (not copied yet), no minor amendments; adds requirement IDs and (EVAL) rows. -->

# /review — spec branch review

Arguments: `$ARGUMENTS` (spec path, executor report path, report SHA-256, and — when the spec
has (EVAL) rows — the eval evidence file, `HARNESS.md` → *Evals*)

Chat with the user in Spanish. Rules: `CLAUDE.md`; roles and loop: `HARNESS.md`.

**Read-only review.** Do not edit any tracked file, do not commit, merge or push, do not change
the spec's `Status`. The only writes allowed are inside the `mktemp -d` directory `$RT` of
step 2, outside the repo: the two temporary clones and any transient file under `$RT` (own
mutations' notes, the uv cache). **Never
switch branches or detach HEAD in the shared
checkout.** Make no real API call and run no (EVAL) row without the PO's OK in chat
(CLAUDE.md → Hard limits → Spending).

**Process stop vs. REJECT.** REJECT sends the fix to the executor, so use it only for what the
executor can fix with new commits on top. A defect of the spec or of Claude's launch (wrong
author, mandatory critique skipped, no "On BASE" column, a row whose "On BASE" is `FAIL` but
that passes on BASE, a row type that does not match its "On BASE" value, a missing (EVAL) row
for an agent change, missing or invalid eval evidence, a changed report, a merge commit) is a
**process stop**: stop, give no verdict, and tell the PO
what is wrong and the options.

## 1. Identify the branch, commits, report and critique
- Read the spec. If its "Outside git" section is not `none`, list each change, who does it and
  when, and whether it was done before this review.
  Topic = spec filename without the date prefix and `.md`; branch = `spec/<topic>`. Confirm with
  `git branch --list 'spec/*'`. No match or more than one: stop and ask.
- `HEAD_HASH=$(git rev-parse spec/<topic>)`, `BASE=$(git merge-base main spec/<topic>)`. The
  verdict applies to the full `HEAD_HASH` only.
- **Commits and author:** `git log --format='%h %an <%ae> | %s' $BASE..$HEAD_HASH` and
  `git log --merges --oneline $BASE..$HEAD_HASH`. Every commit's author must be
  `Codex Executor <codex-executor@local>`, except `spec: amend #<N> — <reason>` commits by the
  PO's identity (`git config user.name` / `user.email`). Any other author, or any merge commit =
  **process stop** (options for the PO: redo the branch, or accept with an internal loop log note).
- **Executor report:** missing = stop and ask. It must list (i) every command run, (ii) the
  files committed, (iii) every file written outside the committed diff, or "none", (iv) web-search
  needs. (i)–(iii) missing = REJECT; (iv) missing = a Note.
- **Report hash:** `shasum -a 256 <report>` must equal the third argument; missing or different
  = process stop.
- **Run manifest** (`HARNESS.md` → *Spec loop* step 2): `logs/executor/<topic>-runs.md` must
  exist, every report and log it lists must exist and match its sha256, the last row's report
  must be the report under review and its branch HEAD must equal `HEAD_HASH`. Missing manifest,
  missing file or mismatch = process stop. With more than one row, the report must carry, for
  every earlier run, items (i)–(iii), and for every criterion without a `(PO)` or `(EVAL)`
  prefix, its literal output, each naming its source run; compare each block with that run's
  archived report or log. Missing, altered or unlabelled although the archive has it = REJECT;
  not in any archived report or log = process stop.
- **Key tests** (`HARNESS.md` → *Spec loop* step 1): a spec with product behaviour or a High or
  Medium module and *Key tests* `none`, or without the section = process stop (spec defect). On HEAD, the files in
  `specs/<topic>/key_tests/` must be exactly the rows of the section, 3–6 of them unless the
  section gives a reason, each target under `tests/`; otherwise = process stop. For each row:
  `shasum -a 256 specs/<topic>/key_tests/<file> | awk '{print $1}'` must equal its sha256
  (different = process stop), and its target on HEAD must be byte-identical to it (`cmp`;
  different or missing = REJECT). Each row's criterion must run its target (no row number, or a
  command that does not run it = process stop). With key
  tests, a `Critique:` line that is `skipped` or missing = process stop.
- **Risk classes and test strength** (`HARNESS.md` → *Test strength*): judge by the diff, not
  only by the spec text. A spec without a *Risk class* section; a module of deterministic code
  in the diff (any executable source file outside tests: product code, `evals/`, `scripts/`)
  without a line; a class lower than the definition
  gives (eval scoring and eval dataset code are always High; in doubt, the higher class); a
  High line without `test gaps:` and its reason; or a wrong spec class or round cap = process
  stop (spec defect). With key tests: a rule of a High or Medium module without its per-rule
  checklist (a)–(e) in *Key tests*, or a High module without a spec-time coverage statement or
  an oracle key test = process stop (spec defect).
- **Round** (`HARNESS.md` → *Test strength* → *Stop condition*): read
  `logs/critique/<topic>/reviews.md` (missing = no earlier run; Claude writes it, never
  `/review`). This run's round N = the number of lines that start with exactly `round ` + 1;
  a line in none of the formats of that section = process stop. N above the spec's round
  cap without a `PO OK beyond cap | <date> | "<quote>"` line as the file's last line = process
  stop (Claude's step). Say "Round N of cap M".
- **Pre-review sweep** (`HARNESS.md` → *Spec loop* step 2): for a spec with a High module,
  `logs/critique/<topic>/pre-review-<HEAD short hash>.md` must exist for `HEAD_HASH` and be
  either a full sweep (kinds 1–3 on every High module) or a survivors-only rerun that the
  *Survivors-only reruns* rule allows, naming the full sweep's record and commit and rerunning
  all its survivors; it must judge every survivor and show no gap that blocks;
  otherwise = process stop (Claude's step). Check each verdict; one you judge wrong is a Note
  (or, for a gap that blocks, a process stop).
- **Critique:** read the `Critique:` line. If the spec changes the state machine, approval gates,
  audit trail, signatures, eval sets or scoring, an agent's prompt, model id, output schema or
  allowed tools, or deletes files, the critique is MANDATORY: `skipped` or no line = **process
  stop**. Judge by the diff, not only by the spec text: a diff that touches any of these under a
  spec that skipped the critique is also a process stop.
- **Requirement IDs:** every ID in the spec's "Requirements" table must exist in
  `DOMAIN_MODEL.md` §10 (on HEAD), and every acceptance criterion must name ≥ 1 ID (or
  `harness`). Missing or unknown ID = process stop (spec defect).
- **Eval row:** a spec whose "Agent card" is not `none`, or whose diff adds or changes an agent's
  prompt, model id, output schema or allowed tools, must have ≥ 1 (EVAL) row. None = process
  stop (spec defect).
- **Row types vs. "On BASE":** a row with no prefix has `PASS` or `FAIL`; a `(PO)` or `(EVAL)`
  row has `n/a — <reason>`. The `scripts/check --base $BASE` row has no prefix and `PASS`. Any
  other combination, or no `scripts/check` row = process stop (spec defect).

## 2. Run every acceptance criterion on HEAD and on BASE
- `git status --porcelain --untracked-files=no` in the checkout must be empty; otherwise stop
  and ask. Record it, and record `git status --porcelain` (untracked files included) to compare
  at the end.
- **Two temporary clones, never the checkout:**
  ```
  REPO=$(git rev-parse --show-toplevel); RT=$(mktemp -d "${TMPDIR:-/tmp}/review.XXXXXX")
  for P in "head:$HEAD_HASH" "base:$BASE"; do
    W="$RT/${P%%:*}"
    git init -q "$W"
    echo "$REPO/.git/objects" > "$W/.git/objects/info/alternates"
    git -C "$W" checkout -q --detach "${P#*:}"
    git -C "$W" branch main "$BASE"
    ln -s "$REPO/.venv" "$W/.venv"
  done
  ```
  The clone has no remote (never add one). If `uv.lock` or `pyproject.toml` changed in the diff,
  the shared `.venv` matches neither side for sure: say so and, in **both** clones, remove only
  the symlink (`rm "$W/.venv"`) and build an own environment:
  `cd "$W" && UV_PROJECT_ENVIRONMENT="$W/.venv" UV_CACHE_DIR="$RT/uv-cache" uv sync --locked`.
  If the clone fails, do not fall back to switching branches: stop and show the error.
- **Rows by type** (the prefix of the Command cell): rows with no prefix are run exactly as
  written, from inside the HEAD clone and then the BASE clone, with `PATH="$W/.venv/bin:$PATH"`.
  (PO) and (EVAL) rows are never run here (see below). Result: **PASS / FAIL / NOT RUN**, with
  the relevant output (trimmed).
- **On BASE:** `FAIL` = the BASE result must not meet the expected result (if it does: **FAIL
  (passes on BASE)**, process stop); `PASS` = must pass on BASE too (if it fails there, say so);
  `n/a — <reason>` = not run. No "On BASE" column or empty cell = process stop.
- **`scripts/check --base $BASE`** (the mandatory unprefixed row): report both summaries. A new
  failure, error, XPASS, ruff violation or secret finding is a FAIL.
- **Requirement markers:** in the HEAD clone, every new or changed product test carries
  `@pytest.mark.req(...)` with IDs from the spec; harness tests `@pytest.mark.harness`. Missing =
  REJECT.
- **(PO) rows:** ask the PO to run them in a fresh session and paste the result. Verified by
  equivalent evidence = **PASS\*** (name the evidence).
- **(EVAL) rows:** read the eval evidence file (fourth argument; `HARNESS.md` → *Evals*). It
  must have exactly one line per (EVAL) row:
  `Eval row #<N>: <report path> · sha256: <hash> · commit: <full hash>`. For each row check the
  report's `shasum -a 256`, that `commit` = `HEAD_HASH`, and the report's date, model id, prompt
  version, dataset version, score vs. the row's threshold and requirement IDs. Re-run only on the
  PO's OK in chat. No evidence file, a missing line, a wrong hash or another commit = **process
  stop** (Claude's step, not the executor's). A score below the threshold = FAIL (REJECT).
- **Own mutations** (after the rows, HEAD clone only: `W="$RT/head"`, and
  `PATH="$W/.venv/bin:$PATH"`). Code = the diff's executable source files: product code,
  `evals/` and `scripts/`; not tests, fixtures, specs, docs, dependency or tool settings,
  lockfiles or data. Never mutate tests. `/review` runs no mutation sweep of its own (the
  pre-review record covers High modules). First, on the unmutated clone, record
  `git -C "$W" status --porcelain` and run the whole suite (`python -m pytest -q` from inside
  `$W`); a failing test there = process stop (the rows should have caught it). Then write at
  least 3 mutations the spec does not list, of kinds the sweep does not cover (a wrong field
  read, only the first entry checked, a rule inverted across functions, a record field not
  written), at least 3 in total: High modules first, then Medium, then Low. Each mutation is one
  small change to code the diff adds or changes that breaks a rule the spec names (the key
  tests' rules first, then the diff's guards). For each, name the rule it breaks and the
  behaviour it changes. One at a time: apply the mutation, run the whole suite, record caught
  (a test fails on an assertion or an expected error; name it) or uncaught, then restore with
  `git -C "$W" checkout -- .` and `git -C "$W" clean -fd -e .venv`; the status must equal the
  record before the next (different = process stop). A mutation that changes no behaviour, or
  that fails at import, syntax or collection, does not count: replace it. Key test = a target copied from
  `specs/<topic>/key_tests/`; any other test is an executor test. An uncaught mutation on code
  that behaves right is a test gap (`HARNESS.md` → *Test strength* → *Stop condition*): a
  proposed backlog item (module, class, change, why the code is right), not blocking. Only in
  round 1, in a High module whose *Risk class* line says `test gaps: block in round 1`, it
  blocks: the rule has an executor test in a file listed in *Files to change* = REJECT (the
  executor extends that test; give the mutation as the failing case); the rule has only key
  tests, or no test in a file the executor may change = process stop (spec defect: Claude
  amends the spec with the PO's OK — the key tests, or for a spec without product behaviour a
  criterion and *Files to change* naming the test to add). A rule named by no criterion or key
  test = a Note (spec gap) and a backlog item. Wrong behaviour you find on the way (a concrete
  input the spec allows, a result it forbids) = REJECT, in every round. No code in the diff:
  `n/a — no code change`. Fewer than 3 possible: do those there are, and for each missing one
  give `n/a —` the changed code considered and why it allows no other mutation.
- **Always at the end, even after a failure:** `rm -rf "$RT"`, then `git status --porcelain` and
  `git branch --show-current` in the checkout — report any change against the record.

## 3. Scope
- `git diff --name-status $BASE..$HEAD_HASH` vs. the spec's "Files to change". Any file not
  listed = out of scope. Always out of scope: `CLAUDE.md`,
  `AGENTS.md`, `.env`, `data/`, `logs/`, `*.sqlite3*`. The spec file,
  `specs/<topic>/key_tests/` are in scope only in
  `spec: amend #<N>` commits touching nothing else, approved by the PO. Check it per commit: `git show --name-only --format= <commit>` for
  every commit in `$BASE..$HEAD_HASH`; an amend commit with another path, or another commit
  touching the spec or `key_tests/` = process stop.
- Listed files not touched: report them.
- **Report vs. diff:** committed files (ii) must equal the diff's list (a difference = a Note).
  Each write outside the diff (iii) must be explained by the spec or harmless; unexplained = REJECT.

## 4. Read the full diff
- `git diff $BASE..$HEAD_HASH` — all of it, not a summary.
- **Weakened checks** (`HARNESS.md` → *Spec loop* step 2, *Stop, never weaken silently*): read
  `git log -p $BASE..$HEAD_HASH` commit by commit, not only the final diff, for tests, fixtures,
  test settings (`pyproject.toml`, `conftest.py`, generator settings) and `scripts/`. Compare
  each changed check with its version in the commit's parent. A change that makes it accept
  more than before (fewer examples, steps or cases; a narrower input or a parameter fixed to
  one value; a check deleted, skipped, `xfail`ed or filtered; a relaxed assertion or
  tolerance; a raised maximum or a lowered minimum), on a check that exists on BASE or that an
  earlier branch commit added, and that the spec does not ask for (it names the check and its
  new behaviour, in *Change* or in an amendment) = REJECT, even when the report names it.
  Not weakening: a rename, a move or a refactor that keeps every case; a check replaced in the
  same commit by one that accepts no more. A key-test weakening in a `spec: amend` commit that
  the amendment does not name (check and new behaviour) = process stop (spec defect); a named
  one, and the executor's byte-for-byte copy of it, are asked for by the spec. Give the commit
  and file:line. Product guards are not checks here: a weakened guard is an unrequested
  behaviour change (next bullet).
- Flag behaviour changes the spec did not ask for: defaults, thresholds, signatures, state
  transitions, guards, audit-trail fields, prompts, model ids, error handling, deleted code.
- **Product rules (CLAUDE.md → Project):** flag any path where an agent can change CAPA state,
  sign or pass a gate; any real API call reachable from `scripts/check`; any model id or prompt
  not pinned in config; external data used as instructions. Each = REJECT.
- Each "Change" step done? Anything from "Out of scope" done?
- **PO acceptance:** `none` → nothing. Checkboxes → list them as PENDING with the commands to do
  them in a HEAD clone (own `mktemp -d`, `.venv` symlink) and the cleanup.

## 5. Verdict
```
Spec: <path> · Branch: spec/<topic> · Commit: <HEAD_HASH> (base <BASE short>)
Report: <path> · Critique: <spec's line> · Authors: <OK | hashes>
Spec class: <High | Medium | Low> · Round: <N> of cap <M>

| # | Criterion | Req. IDs | HEAD | BASE (expected → got) | Evidence |
|---|-----------|----------|------|-----------------------|----------|

Out-of-scope files: <none | list>
Report vs. diff: <match | differences>
Unrequested behaviour changes: <none | file:line — what>
Unrequested weakened checks: <none | commit file:line — what>
Pre-review sweep: <record path — coverage statement; verdicts checked: OK | file:line — why not | n/a — no High module>
Own mutations: <N counted, K caught | n/a — no code change>; each: file:line — rule — change — caught by <test> | uncaught (test gap | REJECT | process stop — round 1 block); missing: <none | n/a — code considered, why>; replaced: <none | file:line — why it did not count>
Test gaps → backlog: <none | file:function — class — change — why the code is right — before production: fix | justify>
Product rules: <OK | file:line — what>
PO acceptance: <none | PENDING — steps>
Notes: <…>

VERDICT: APPROVE MERGE | REJECT
Reasons: <for REJECT, each blocking issue with what the executor must fix>
```
APPROVE MERGE only if every criterion is PASS or PASS\* on HEAD and against its "On BASE"
expectation, authors are correct, and there are no out-of-scope files, unexplained writes,
unrequested behaviour changes, unrequested weakened checks, product-rule findings, wrong
current behaviour, or uncaught own mutations that block (round 1 only, `HARNESS.md` → *Test
strength* → *Stop condition*), and own mutations has at least 3 counted mutations or an
`n/a — <reason>` for each missing one. Test gaps alone never give REJECT. A REJECT in round
N ≥ cap adds: `Cap reached: the PO decides — one more round, or rework the spec.` A process
stop gives no verdict line:
`PROCESS STOP: <what is wrong> · options for the PO: <…>`. The merge is the PO's decision.
