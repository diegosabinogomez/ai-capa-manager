# Development process

This page explains how the project is built and tested: who does what, and the steps a change
goes through. The full rules are in [HARNESS.md](../HARNESS.md), and the rules the AI assistants
follow are in [CLAUDE.md](../CLAUDE.md) and [AGENTS.md](../AGENTS.md). The results of the AI agent
evaluations are in [EVALUATIONS.md](EVALUATIONS.md).

## Roles

- **Product Owner (PO):** sets priorities and decides. Approves every spec, every merge to the main
  branch and every commit. Decides when an evaluation deviation is accepted.
- **Claude (Claude Code):** writes the specs and their key tests, reviews the executor's work,
  writes the process documents, and runs the evaluations when the PO approves each run. Claude does
  not implement product code, except for a specific task the PO asks for.
- **Codex (the executor):** implements an approved spec on its own branch, in its own working copy,
  and runs the project checks. The executor is not allowed to edit the process documents or
  the agent rules.

The point of the split is that the same actor never writes the rules and the code that is judged
by them. Claude writes the criteria; Codex must meet them; a separate review checks the result.

## The spec loop

Every product feature follows the same steps.

1. **Spec.** Claude writes a spec from the template in `specs/_TEMPLATE.md`. The spec states the
   requirements it covers, the acceptance criteria, and the key tests. It starts as a draft.
2. **Critique and approval.** For changes that affect agent rules or product requirements, a
   read-only critique by a second model runs before the PO sees the change. Each finding is shown
   to the PO as accepted or rejected, with the reason. The PO approves the spec.
3. **Implement.** The executor implements the spec on a branch named `spec/<topic>`. It must copy
   the key tests unchanged. It must not weaken a test. If a test is wrong, the executor stops and
   reports; the spec is then amended by Claude, approved by the PO, and dated.
4. **Review.** A review, run in a new session, checks each acceptance criterion and returns PASS or
   FAIL. It also checks the test strength of the work (see below) and whether the executor changed
   anything outside the spec's scope.
5. **Fix or accept.** After a FAIL, the executor fixes the problem on the same branch with new
   commits. The history is not rewritten.
6. **Decision.** The PO decides to merge, to fix again, or to drop the change.
7. **Close.** The change is merged. The spec is marked done, and a log entry records the commit,
   the review result and any open items.

## Test strength

Passing tests are not enough on their own. Each review also checks whether the tests would catch
real mistakes:

- The review changes the code on purpose (a *mutation*), runs the tests, and checks that they fail.
  A mutation that the tests do not catch is a test gap.
- The effort is proportional to the risk of the component. A component that decides a CAPA's
  state gets more checks than a display label.
- A review stops when a round finds no failure of a blocking kind: a failed criterion, or behaviour
  of the current code that is wrong. A test gap where the current code behaves correctly becomes a
  open-work issue, not a new blocking change. Without this rule, review never ends.

## Project checks

`scripts/check` runs the test suite and the project's checks, with no API calls. The automated
tests use a fake agent with fixed answers. Real agent calls happen only in the evaluation runs and
in a small number of deliberate live tests, each approved by the PO.

Other safeguards:
- A pre-commit hook runs the checks and a scan for secrets before each commit.
- Every product test names the requirement IDs it verifies (`DOMAIN_MODEL.md`, section 10).
- The agent configuration pins the model and the prompt version, and the prompt's hash is checked
  when the configuration loads.

## Evaluations

Agent behaviour is evaluated separately from the tests. An evaluation runs an agent on a fixed,
labelled dataset, compares its output with the expected results, and applies fixed gates. Each run
is recorded with its date, model, prompt version, dataset version and cost. A run that fails its
gates is recorded as a failure. Any deviation is decided by the PO and written down with a reason.

The results are in [EVALUATIONS.md](EVALUATIONS.md).

## Commits and approvals

Nothing is committed to the main branch without the PO's approval. Each approval request states
what changes, what could go wrong, and how to undo it. Every commit contains one validated change.
Pushing to a remote is done only on the PO's explicit order.
