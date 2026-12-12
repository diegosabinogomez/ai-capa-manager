# HARNESS.md — development workflow

<!-- Harness: generic. Adapted 2026-11-16 from the earlier harness CONTEXT.md → "Workflow and
     roles" (state after Harness V3). This is the minimum version: what was left out is listed in
     "Not copied yet". -->

How the product is built (the development harness), not what it does. Project rules:
`CLAUDE.md` → *Project*; project context: `CONTEXT.md`.

## Roles
- **PO (user):** priorities, GO / NO-GO, rule changes; approves every spec, every merge to `main`
  and every commit Claude makes, except status-only commits (below), which Claude shows right
  after.
- **Claude Code:** specs and their key tests (*Spec loop* step 1), reviews, process documents,
  research. Edits product code only when the PO asks for a specific task. Exception: the
  throw-away reference implementation of *Test strength*, in a temporary clone, never
  committed and never copied to a branch.
- **Executor (Codex; Cursor as alternative):** implements approved specs on `spec/<topic>`, runs
  `scripts/check`. Never edits open-work issues, the internal loop log, `CLAUDE.md` or `AGENTS.md`.

## Who changes what (two levels)
- *Level 1 — can break things:* code, `scripts/`, tests, fixtures, eval sets, prompts, harness
  config (`.claude/settings.json`, `pyproject.toml`, `uv.lock`). Changed through the spec loop.
  Exception: agents cannot edit `.claude/settings.json` (denied in it, on purpose). A settings
  change is drafted by Claude in chat (full text), approved by the PO, and applied by the PO by
  hand; Claude then commits it on `main` with the PO's OK, outside the spec loop (no spec
  branch, no `/review`). If a spec needs it, it lands on `main` before the spec branch is cut.
- *Level 2 — process documents:* specs, the internal loop log, `HARNESS.md`,
  `CONTEXT.md`, `DOMAIN_MODEL.md`, `sop/`, `specs/_TEMPLATE.md`, `.claude/commands/`,
  `CLAUDE.md`, `AGENTS.md`. Claude edits them directly; the PO reviews the diff and OKs the
  commit. For `CLAUDE.md` / `AGENTS.md` see CLAUDE.md → Hard limits ("Agent rules").
- *Rule and requirement critique:* Claude runs a read-only Codex critique before showing the PO
  a Level 2 change that (a) adds, removes or changes a standing rule for agents (the content
  decides, not the file), or (b) changes a requirement of the product: `DOMAIN_MODEL.md`
  (states, transitions, guards, decision rights, roles, signatures, risk scoring, the §10
  matrix) or `sop/`. Not needed for status or fact updates (a DONE line, a hash, a path, a date,
  a typo) or the internal loop log entries. In doubt, run it; the PO cannot waive it. Launch from the
  repo root:
  `codex exec -s read-only -C <repo> -o "$TMPDIR/rc-<topic>.md" "<prompt>" < /dev/null
  > "$TMPDIR/rc-<topic>.log" 2>&1`. The prompt asks: "which change contradicts another rule, is
  ambiguous, or cannot be followed as written?" with file:line, problem, fix. Claude checks each
  finding, revises, and shows the PO every finding with accepted / rejected and why.

## Spec loop (Level 1)
1. *Spec:* Claude writes `specs/<date>-<topic>.md` from `specs/_TEMPLATE.md` (`Status: DRAFT`):
   requirement IDs, testable acceptance criteria (command + expected result + "On BASE").
   *Critique:* a read-only Codex critique ("which criterion does not exercise the change?").
   MANDATORY for changes to the state machine, approval gates, audit trail, signatures, eval sets
   or scoring; to an agent's prompt, model id, output schema or allowed tools; and for specs that
   delete files. Optional otherwise (Claude says why it skipped).
   *Key tests:* a spec that adds or changes product behaviour, or a High or Medium module
   (*Test strength* → *Risk classes*, `scripts/` included), has key tests: tests of the rules
   whose silent breaking would let a wrong decision, signature, record or check through (for
   this project: `CLAUDE.md` → *Product rules* and the requirements in `DOMAIN_MODEL.md` §10;
   for `scripts/`, harness tests marked `harness`), 3–6
   (another number only with a reason written in the section, approved by the PO), run only
   through the public interface that the spec's *Change* fixes (names and signatures). Claude
   writes them in `specs/<topic>/key_tests/` (outside `testpaths`, so they do not run on `main`)
   and lists every file there, with its target path under `tests/` and its sha256 digest (64 hex
   characters), in the spec's *Key tests* section; each target path is also in *Files to change*.
   The PO approves the list with the spec. The critique of a spec with key tests is MANDATORY and
   also asks: "which wrong code would pass these key tests?" and "which rule the spec names do
   they not test?". A spec with neither product behaviour nor a High or Medium module writes
   `none`.
   *Test strength:* before the spec goes to the PO, Claude classifies every changed module
   (*Test strength* → *Risk classes*) and checks the key tests as that section says per class:
   the checklist for High and Medium; for High also the reference implementation, its mutation
   sweep and hand mutations, an oracle, and the `test gaps:` line. The critique also gets the
   classification and the sweep's coverage statement with its verdicts, and asks: "which
   module's class is too low?" and "which survivor verdict is wrong?".
   PO approves in chat → `Status: APPROVED`, committed to `main`.
2. *Implement:* the executor works on `spec/<topic>` in its own git worktree
   `.worktrees/<topic>` and commits there without asking. Before every commit it runs
   `scripts/check`; never `--no-verify`. `<topic>` is the spec file name without date and
   `.md`, and must match `^[a-z0-9]+(-[a-z0-9]+)*$`. Shell variables below: `REPO` = absolute
   repo path, `T` = topic, `WT="$REPO/.worktrees/$T"`.
   - *Prepare (Claude, from the repo root):* (i) `git worktree add -b "spec/$T" "$WT" main`
     (`.worktrees/` is listed in `.git/info/exclude`). It writes `.git`, so it runs
     unsandboxed (*Sessions, tokens and models* → *Auto mode*). (ii) `ADMIN` = the last path
     part of the `gitdir:` line in `$WT/.git` (git uses `$T` unless that name is taken); stop if
     it is not a slug as above. (iii) `scripts/install_hooks` must print `already installed`;
     anything else stops the loop until the hook is installed (CLAUDE.md → *Git*). (iv) Build
     the worktree's own `.venv`: `cd "$WT" && UV_CACHE_DIR="$TMPDIR/uv-cache" uv sync --locked`.
     The executor has no network, so it cannot do this itself.
   - *Launch (Claude, unsandboxed, as in (i)):* the command below: `codex exec`,
     stdin closed, executor identity in the environment, and the `executor` permission
     profile. The profile keeps Codex's `:workspace` sandbox (the executor's commands write
     only in the worktree and temp dirs) and adds write access to what a commit on
     `spec/<topic>` needs: the shared object store `.git/objects`, the branch's ref, its `.lock`
     and its reflog, and the worktree's own `.git/worktrees/<ADMIN>`. Hooks, `.git/config`,
     `main`, every other branch and worktree, and the main checkout stay read-only for the
     executor's commands. Never add `-s` / `--sandbox`: either one turns the profile off, and
     commits fail again. Report and log go to the worktree's git-ignored `logs/executor/`.
     ```
     STAMP=$(date +%Y%m%d-%H%M%S); mkdir -p "$WT/logs/executor"
     # STAMP is the run id. If $T-$STAMP.md or .log exists in "$WT/logs/executor" or
     # "$REPO/logs/executor", stop: take a new STAMP before launching.
     PROFILE=$(printf 'permissions.executor={extends=":workspace",filesystem={"%s/.git"={"objects"="write","refs/heads/spec/%s"="write","refs/heads/spec/%s.lock"="write","logs/refs/heads/spec/%s"="write","worktrees/%s"="write"}}}' "$REPO" "$T" "$T" "$T" "$ADMIN")
     cd "$WT" && GIT_AUTHOR_NAME="Codex Executor" GIT_AUTHOR_EMAIL=codex-executor@local \
       GIT_COMMITTER_NAME="Codex Executor" GIT_COMMITTER_EMAIL=codex-executor@local \
       codex exec -C "$WT" -c "$PROFILE" -c 'default_permissions="executor"' \
       -o "$WT/logs/executor/$T-$STAMP.md" "<prompt>" < /dev/null \
       > "$WT/logs/executor/$T-$STAMP.log" 2>&1
     ```
   - *After the run (Claude, from the repo root):* copy the report and the log to
     `logs/executor/` (the worktree is removed at close); a copy whose destination already
     exists stops the loop (never overwrite an archived run). Take both copies'
     `shasum -a 256` and add one row to the run manifest `logs/executor/<topic>-runs.md`:
     `run | report | report sha256 | log | log sha256 | branch HEAD | complete (yes / no)`
     (`yes` = the run finished the task its prompt gave and its final report has items
     (i)–(iii) below; a run that hit a usage limit, was stopped, or left only a progress note
     is `no`, whatever its report holds). Then run
     `git fsck --no-dangling`. It reports missing or corrupt objects, the damage a writable
     shared object store allows; extra unreachable objects are harmless. A fsck error stops the
     loop until the PO decides.
   *Key tests (executor):* the executor copies each key test byte for byte to its target path.
   It never edits a key test or its copy; its only other change to a copy is to replace it,
   byte for byte, after an amendment changed the key test. If one looks wrong, it stops and
   reports, and Claude amends the spec (step 4).
   *Stop, never weaken silently:* a check is a test, a fixture, a test or generator setting, or
   a check in `scripts/`. A failure the executor can fix by changing the code it implements,
   within the spec, is ordinary work. When a check still fails, or a limit (time, examples,
   memory) is exceeded, and passing would need a weakening (below) or a change outside the
   spec, and the spec does not say what to do, the executor stops and reports what failed,
   with the command and its output. That is a valid result, but the task is not finished: the
   manifest marks the run `no`, and Claude decides the next step with the PO (fix, amendment or
   drop) before any new run or `/review`. The executor never makes a check accept more than
   before unless the spec asks for it, that is, names the check and its new behaviour (in
   *Change*, or in an amendment). Weakening: fewer examples, steps or cases; a narrower input
   generator or a parameter fixed to one value; a check deleted, skipped, marked `xfail` or
   filtered out; a relaxed assertion or tolerance; a raised maximum or a lowered minimum. Not
   weakening: a rename, a move or a refactor that keeps every case, or a check replaced in the
   same commit by one that accepts no more. This holds for checks on BASE and for checks an
   earlier commit on the branch added. A weakening the spec does not ask for = REJECT, even
   when the report names it; an executor that thinks one is right stops and proposes it.
   The prompt copies this paragraph verbatim, and asks the report to list (i) every command
   run, (ii) the files committed, (iii) every file written outside the committed diff (or
   "none"), and (iv) web-search needs.
   *Split deliveries:* a delivery may take several executor runs. A run marked `no` in the
   manifest (usage limit, progress note only, stopped) is unfinished, and the next run's prompt
   names what it left without a report. Before each `/review` (the first one and each one
   after a REJECT), the last run launched is the consolidation run. When the manifest has more
   than one row, its prompt asks its report to carry (a) for every earlier run in the manifest,
   items (i)–(iii), copied literally from that run's archived report or log; (b) for every
   acceptance criterion without a `(PO)` or `(EVAL)` prefix, the literal output it asks for,
   naming the run it came from. If an item cannot be recovered from any archived report or
   log, Claude does not launch `/review`: it stops and the PO decides. `/review` gets the
   consolidation report; it finds the manifest by the topic.
   *Pre-review sweep (Claude, specs with a High module):* after the consolidation run and
   before `/review`, Claude runs the mutation sweep (*Test strength*) on the High modules at the
   branch HEAD in a temporary clone, with the whole suite, and judges every survivor. A gap in a
   module whose *Risk class* line says `test gaps: block in round 1`, while no `/review` round
   has run yet: one that an executor test in *Files to change* should catch → a new executor
   run whose prompt gives the mutation as the failing case; one only key tests could catch → an
   amendment (step 4). Any other gap → a proposed open-work issue (*Test strength* → *Stop
   condition*); any other verdict → listed with its reason. Neither holds up `/review`. Claude
   writes the result (coverage statement, every survivor with its verdict and what follows) to
   `logs/critique/<topic>/pre-review-<HEAD short hash>.md`. `/review` starts only when the last
   pre-review sweep on that HEAD has every survivor judged and no gap that blocks.
   *Proposed open-work issues* (from pre-review records and `/review`) never change the HEAD under
   review: Claude opens a GitHub issue for each one at close (step 6).
3. *Review:* in a new session, `/review <spec> <report> <sha256> [<eval evidence>]`: PASS / FAIL per criterion on
   HEAD and BASE in temporary clones, the reviewer's own mutations, authors, scope, weakened
   checks, full diff, and the round against the cap (*Test strength* → *Stop condition*). After
   each `/review` run Claude, in its own session, appends its line to
   `logs/critique/<topic>/reviews.md`.
4. *After REJECT:* the executor fixes on the same branch with new commits (no history rewrite) →
   new `/review`, within the cap (*Test strength* → *Stop condition*). A wrong criterion is
   amended by Claude, approved by the PO in chat, committed on the spec branch as
   `spec: amend #<N> — <reason>` (spec file and its `key_tests/` only; the executor then copies
   a changed key test again). Every amendment needs the PO's OK first (no minor-amendment
   exception in this version).
5. *Merge decision (PO):* "PO acceptance" checks first, if any. Decline → fix (step 4) or drop
   (`Status: DROPPED`, branch kept).
6. *Close (Claude):* `git merge --ff-only spec/<topic>`; spec `Status: DONE`; a GitHub issue
   per proposed test gap (step 2, `/review`), in the format of *Test
   strength* → *Stop condition*;
   the internal loop log entry with the Handoff line; `git worktree remove "$WT"` (unsandboxed, as in
   step 2 (i)), branch kept. After a DROP, the worktree is removed the same way.
- **One agent at a time; git clean before switching agents.**

## Test strength (risk classes, key tests, stop condition)
Test effort follows the risk of the code: the more harm a silent failure does, the more is
tested. This follows the risk-based approach of FDA CSA and GAMP 5 for quality-system software
(paraphrased, not quoted); the three classes are similar in spirit to the IEC 62304 software
safety classes C / B / A, which do not apply here (this is not medical device software). The
goal is a prototype that works: wrong behaviour always blocks; a test that could be stronger on
code that behaves right becomes an open-work issue.
It applies to every spec approved from 2026-11-29 on; no spec was open that day.
- *Risk classes.* The spec's *Risk class* section gives one class per module of deterministic
  code its *Change* adds or changes (every executable source file outside tests: product code,
  `evals/` and `scripts/`), each with a one-line reason:
  - **High:** a wrong output would let a wrong decision, signature, record, score or check
    through, and no later step would catch it. Examples: the state machine, guards, approval
    gates, signatures, the audit trail, risk scoring, personal-data removal, the handling of
    untrusted input, `scripts/check` and the pre-commit hook. Eval scoring scripts, and code
    that builds or validates eval datasets and their expected labels, are always High.
  - **Medium:** it transforms data, and a later step would catch a wrong output (e.g. a parser
    whose result a High check validates, a mapping checked by a schema test).
  - **Low:** anything else (helpers, download plumbing, CLI formatting).
  The deciding question: would anything later in the flow catch a wrong output? In doubt, the
  higher class. A module takes the highest class of its parts; to test a part less, the spec
  splits the module. LLM agents are not classed: evals measure them (*Evals*); the deterministic
  code around them (output parsing, guards) is. The *spec class* is its highest module class; a
  spec with no code change is Low. The critique and `/review` check the classification.
- *Effort per class.* Key tests follow the class of the module whose rule they guard.

  | | High | Medium | Low |
  |---|---|---|---|
  | Key test checklist (a)–(e) | yes | yes | no |
  | Reference implementation, mutation sweep (kinds 1–3), ≥ 3 hand mutations at spec time | yes | no | no |
  | Pre-review mutation sweep (kinds 1–3) | yes | no | no |
  | Oracle key test | yes | no | no |
  | `/review` round cap (by spec class, *Stop condition*) | 3 | 2 | 1 |

  `/review` makes its own ≥ 3 hand mutations in total, on any class: High modules first, then
  Medium, then Low.
- *Key test checklist* (High and Medium modules). For each rule a key test guards, the key tests
  check: (a) both edges of every limit, on each side (the last value accepted and the first
  refused; for an overlap or a range, its start and its end, each by one); (b) the first entry
  *and* a later entry of every list (a bad later entry after a good first one); (c) every
  alternative of every pattern and every value of every closed list (each accepted, and a near
  miss of each refused); (d) every error code the rule can give, each from an input that gives
  only that code; (e) every field that a lookup, a comparison or a copy uses, with a value
  different from its neighbours' (e.g. an item number different from its position, a URL with
  the right end and another start), so a swapped field fails. The spec's *Key tests* section
  says, per rule, where each of (a)–(e) is tested, or why one does not apply.
- *Single source of truth* (every class). When a spec says "the pattern / list / rule of X",
  with X defined elsewhere in the repo, the code imports X instead of copying it, *Change* names
  the imported object as part of the public interface, and a key test checks it is the same
  object (`is`). Where the spec allows a derived form, the key test checks both agree on every
  case the spec lists and on the checklist's cases for X.
- *Reference implementation* (High). Claude implements the spec's *Change* in a throw-away
  temporary clone of `main` (never committed) and runs the key tests on it: all must pass. Its
  code and every sweep result go to `logs/critique/<topic>/` (git-ignored), so later sweeps can
  be compared.
- *Mutation sweep* (High modules only). An automatic run of mutations on the executable source
  files of the High modules (the reference implementation at spec time; the branch HEAD before
  `/review`). Three kinds, every time: (1) each guard removed (a check that raises, returns an
  error or refuses); (2) each comparison operator replaced by every other one (`<` `<=` `>`
  `>=` `==` `!=`, `in` / `not in`, `is` / `is not`); (3) each integer literal moved by +1 and by
  -1. Each mutation is applied alone, the suite runs, the code is restored. A mutation that
  fails at import, syntax or collection is invalid (counted, not judged). A survivor is a valid
  mutation that every test passes.
  - *Suite:* at spec time the key tests; before `/review` the whole suite. To save time, a
    mutation may run only the test files that import the mutated module, directly or through
    other repo modules, or name it in a string (e.g. a `-m package.module` subprocess call);
    each survivor is then rerun with the full suite, and only survivors of the full suite count.
  - *Survivors-only reruns:* a *full sweep* is all three kinds on every High module. When the
    change since the last full sweep only adds tests or test cases, a rerun of that sweep's
    survivors is enough; its record names the full sweep's record and commit. Any other change
    (code, or a test changed or removed) needs a full sweep.
  - *Judgement:* Claude judges every survivor: `gap` (a test could catch it, and the current
    code behaves right), `equivalent` (no input the spec allows gives a different result; say
    why), `covered — criterion #<N>` (an acceptance criterion outside the test suite catches it,
    e.g. a CLI run) or `unspecified` (no rule of the spec fixes this behaviour; name what is left
    open). At spec time a gap is fixed in the draft key tests and the survivors rerun; the spec
    goes to the PO only when the last sweep has no gap. Before `/review`, gaps follow the *Stop
    condition*. The sweep's record lists every survivor with its file, function, kind, exact
    change (original text → replacement) and occurrence in that function, its verdict and
    reason; the PO
    does not approve verdicts one by one, and the critique checks them.
  - *Hand mutations* (spec time): after the sweep, at least 3 mutations of kinds it does not
    cover (a wrong field read, only the first entry checked, a rule inverted across functions),
    judged the same way.
  - *Coverage statement:* every sweep result says the files and the commit (or the reference
    implementation's patch sha256) it ran on, the suite, full or survivors-only, per kind the
    mutations total / caught / invalid / survived, and that the kinds not covered are all kinds
    other than 1–3. A kind of 1–3 that the tool cannot apply to this code is named with the
    reason. The spec's *Key tests* section carries the last spec-time statement.
  - *Tool:* `scripts/mutation_sweep` (open-work issue), built through the spec loop with harness
    tests. Until it exists, Claude writes the sweep as a scratch script that implements kinds
    1–3, and keeps it with its results in `logs/critique/<topic>/`. A kind of 1–3 left out
    without a reason makes the sweep incomplete.
- *Oracle* (High). For each High module, one key test compares the real code's public function
  with an oracle on many random inputs (property-based, `hypothesis`). The oracle is a second,
  simplest-possible implementation written from the spec's text alone, in a context that has not
  seen the reference implementation or the executor's code: a subagent given only the spec, or a
  read-only Codex run given only the spec, whose answer Claude saves to a file; Claude then puts
  it into the key test without changing its logic (only imports, names and the test around it),
  and says which context wrote it. It never imports the code under test. Its input generator
  also builds the checklist's cases (values at and next to every limit, every value of every
  closed list). The test fixes its `hypothesis` settings (`max_examples`, `derandomize=True`), so
  every run is the same; fewer examples later is a weakening (*Spec loop* step 2). When oracle
  and code disagree, the spec's text decides which one is wrong; an ambiguous text is fixed in
  the spec. Not for LLM agents: they are measured by evals (*Evals*).
- *Stop condition.* Decided before the loop starts, by the spec's classes.
  - *Blocking,* in every round and beyond the cap: a failing acceptance criterion; wrong current
    behaviour, i.e. a concrete input the spec allows for which the current code gives a result
    the spec forbids (the finding names the input); a product-rule or hard-limit finding;
    out-of-scope files, unexplained writes, unrequested behaviour changes or weakened checks;
    anything `/review` calls a process stop. These give REJECT or a process stop as `/review`
    says.
  - *Test gap, not blocking:* a surviving or uncaught mutation, or a missing test case, where the
    current code gives the result the spec asks for. Behaviour that the spec does not fix is a
    spec gap, not a bug. Both become open-work issues, never an amendment or a new executor run.
    Exception: a High module whose *Risk class* line says `test gaps: block in round 1`, with a
    reason written for that module. There, a gap found by the pre-review sweep before the first
    `/review`, or by the first `/review`, is fixed as a blocking finding (*Spec loop* step 2,
    `/review`); later gaps become open-work issues. When Claude or the reviewer cannot tell a test gap
    from wrong behaviour, the PO decides.
  - *Open-work issue* per gap, titled `Test gap: <topic> — <file>:<function>`, with the body: class
    <High|Medium|Low>; the change (before → after) or the missing case; why the current code is
    right; before production: fix | justify (<record>, <date>)`. `fix` for High, `justify` (by
    risk, in a future validation report) for Medium and Low. Claude opens the issues at close
    (*Spec loop* step 6).
  - *Rounds and cap:* a round is a `/review` run that ends in a verdict (APPROVE MERGE or
    REJECT); a process stop is recorded but is no round. `/review` itself writes nothing in the
    repo: Claude, in its own session (never the `/review` session), appends one line per
    `/review` run (each line starts with exactly `round `, `stop ` or `PO OK beyond cap `) to
    `logs/critique/<topic>/reviews.md` once the run has reported:
    `round <N> | <date> | <HEAD short hash> | <APPROVE MERGE | REJECT>` or
    `stop | <date> | <HEAD short hash> | PROCESS STOP`. The cap is the spec class's (table
    above). When the round at the cap, or beyond it, ends in REJECT, Claude launches no further
    `/review` until the PO decides in chat: rework the spec (split, rewrite, or drop as step 5
    says), or one more round, recorded as its own line `PO OK beyond cap | <date> | "<the PO's
    words>"` right after that REJECT line. The cap never lets a blocking finding through.

## Evals (LLM components)
- An LLM component is accepted by an **eval**, not a single run: a versioned dataset with
  expected labels, a scoring script, and a threshold in the spec (e.g. "≥ 8 / 10").
- Every spec that adds or changes an agent (prompt, model id, output schema, allowed tools) has
  ≥ 1 (EVAL) acceptance row; `/review` stops the process if it is missing.
- Eval runs cost money: each run needs the PO's OK (CLAUDE.md → Hard limits → Spending). The
  executor never runs one. Claude runs it after the executor's run and before `/review`, on the
  branch's HEAD in a temporary clone, writes the report to `logs/evals/` (git-ignored) and an
  evidence file `logs/evals/<topic>-evidence.txt` with one line per (EVAL) row:
  `Eval row #<N>: <report path> · sha256: <hash> · commit: <full hash>`. The evidence file is the
  fourth `/review` argument (the checkout stays clean); `/review` checks it row by row and re-runs
  only on the PO's OK. At loop close the evidence lines go into the internal loop log entry.
  Versioning the reports themselves (for phase 2) is decided in the first eval spec.
- Every run writes an archived report: date, commit, model id, prompt version, dataset version,
  score, requirement IDs, cost. A change of model, prompt or dataset is a change with its own eval
  rerun.

## Status-only commits (Claude commits, then shows the PO)
A commit on `main` whose diff is only: (i) the internal loop log entry or additions to the current
loop's entry; (ii) a spec's `Status:` line set to what the PO decided.
Nothing else. Stage by name and show the full diff (`git show <hash>`) in the same turn. Never
for `CLAUDE.md`, `AGENTS.md`, code, settings or merges. In doubt, ask first.

## Sessions, tokens and models
- *One loop per session:* each loop (one open-work issue or spec) starts in a new session; `/review`
  runs in its own. If a session gets long (~100 tool calls, or three or more revision rounds),
  Claude proposes a new one once what is needed is in the repo.
- *Handoff note:* at each loop's close, one line in its the internal loop log entry, exactly
  `**Handoff:** Done: … · Pending: … · Watch out for: …`.
- *Read large documents by section:* `grep -n '^#' <file>`, then read only that range.
- *Model choice:* Sonnet (medium effort) for mechanical work: notes, status commits,
  reading / summarizing, small clear edits. Opus (high effort) for specs, `/review`, rule
  changes, hard or ambiguous decisions, and writing code. When categories overlap, Opus wins. If
  a Sonnet task turns into a judgment call, stop and suggest Opus; never switch silently.
- *Auto mode:* the PO may run sessions in auto mode. Unsandboxed calls
  (`dangerouslyDisableSandbox`, Codex launches included) need the PO's OK in chat first, for that
  exact command. If the classifier rejects an action, Claude does not retry it in another form.

## Generic vs. project files
What moves to the harness repo when it is extracted (after the MVP, `CONTEXT.md` → *Generalized
harness strategy*). Each generic file says so in its first lines.

| File | Kind |
|---|---|
| `HARNESS.md`, `AGENTS.md` | generic |
| `CLAUDE.md` | split: *Harness (generic)* / *Project* sections |
| `specs/_TEMPLATE.md` | generic (the *Requirements* and *Agent card* sections are optional) |
| `.claude/commands/review.md` | generic, with project checks to parametrize at extraction (requirement source `DOMAIN_MODEL.md` §10, CAPA product rules in step 4) |
| `.claude/settings.json` | generic structure; the deny list (the PO's folders and other projects) is per machine |
| `scripts/check`, `scripts/check.py`, `scripts/secret_scan.py`, `scripts/precommit.py`, `scripts/install_hooks`, `scripts/git_hooks/pre-commit` | generic |
| `tests/harness/` | generic |
| the internal loop log | per project (format generic) |
| `pyproject.toml` | split: dev tools and pytest markers generic; dependencies per project |
| everything else (`CONTEXT.md`, `DOMAIN_MODEL.md`, `sop/`, product code) | project |

## Not copied yet (from the earlier harness, add when needed)
- `scripts/harness_check` (isolation probes, guardrail checks): when an executor first works here.
- Minor spec amendments without prior PO OK; the auto-mode transcript review at loop close.
- `checkout_guard` / schema-only probes (they protect the earlier harness's shared DB).
- graphify: when the code passes ~30–40 files.
