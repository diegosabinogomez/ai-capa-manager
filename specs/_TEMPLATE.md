# <Title>

<!-- Harness: generic. "Requirements" and "Agent card" are optional sections: delete them in
     projects without requirement IDs or for specs that build no agent. -->

Date: YYYY-MM-DD · Status: DRAFT | APPROVED | DONE | DROPPED
Critique: <YYYY-MM-DD, N findings (N accepted) | skipped — reason (never for state machine,
approval gate, audit trail, signature, eval set or scoring changes; agent prompt, model id,
output schema or allowed-tools changes; specs whose Key tests is not "none"; or specs that
delete files)>

## Problem
<!-- 2–3 lines: what is wrong or missing, and why it matters. -->

## Why now
<!-- Mandatory: the PO does not approve a spec with either answer empty. Replace each <…>;
     a placeholder left in place counts as empty. -->
- What this unblocks or solves now: <next spec, loop, incident or task>
- What happens if it is not done: <consequence>

## Requirements
<!-- IDs from DOMAIN_MODEL.md §10 this spec covers (fully or in part) and how. A new requirement
     gets an ID in §10 before this spec uses it. Every acceptance criterion below names ≥ 1 ID
     (harness specs: write "harness"). Write "none" only for specs with no product behaviour. -->
| ID | Part covered here | Verified by (criterion #) |
|----|-------------------|---------------------------|
| | | |

## Change
<!-- What the executor does, as numbered steps. Behaviour, not prose. -->
1.

## Agent card
<!-- Only for specs that add or change a product agent. Otherwise write "none".
     - Name and role (one line):
     - Input (schema / record types) and output (schema; always a proposal, never a decision):
     - Allowed tools (exhaustive; the code defines them, least privilege):
     - May decide: nothing that changes CAPA state, signs or passes a gate. List what it may
       *propose*:
     - Must not: …
     - Model id and prompt version (pinned in config):
     - Fake-agent fixture for `scripts/check` (fixed answers, no API call):
     - Eval: dataset (path, version, size), scoring, threshold, requirement IDs, estimated cost per
       run; and its (EVAL) row in "Acceptance criteria" (mandatory). -->
none

## Risk class
<!-- HARNESS.md → Test strength → Risk classes. One line per module of deterministic code the
     Change adds or changes (product code, evals/ and scripts/), with the reason (would a later step
     catch a wrong output?); in doubt, the higher class. High lines also say whether a test gap
     blocks in round 1, with a reason for that module. LLM agents are not classed (Evals).
     Write "none — no code change" (spec class Low) when the Change has no code. -->
- <module> — <High | Medium | Low> — <reason>[; test gaps: <block in round 1 | backlog> — <reason>]
Spec class: <High | Medium | Low> · `/review` round cap: <3 | 2 | 1>

## Key tests
<!-- Written by Claude, approved by the PO with the spec (HARNESS.md → Spec loop step 1). One
     row per file in specs/<topic>/key_tests/; the executor copies it byte for byte to the
     target and never edits it. 3–6 files; another number needs a reason here. Every file in
     key_tests/ has a row; each target is also in "Files to change"; sha256 = the 64-hex digest.
     Write exactly "none" for specs with no product behaviour and no High or Medium
     module (Risk class). -->
| File | Target in tests/ | Rule it guards (req. IDs) | Criterion # | sha256 |
|------|------------------|---------------------------|-------------|--------|
| | | | | |

<!-- HARNESS.md → Test strength, by the class of the module each rule belongs to. High and
     Medium: per rule, where each checklist item (a)–(e) is tested, or why it does not apply.
     High: the last spec-time sweep's coverage statement with its survivors and verdicts (the
     record in logs/critique/<topic>/), and the oracle key test per High module. -->
Checklist: <rule — (a) … (b) … (c) … (d) … (e) … | none — no High or Medium module>
Mutation sweep (spec time): <coverage statement; survivors: verdict — reason | none — no High module>
Oracle: <High module — key test file and the context that wrote the oracle | none — no High module>

## Files to read
-

## Files to change
<!-- Exhaustive list. Any file not listed here is out of scope and must not be touched.
     Never backlogs or the internal loop log — Claude updates them at loop close. -->
-

## Outside git
<!-- Installed or live state a merge does not change: packages installed in `.venv` (after a
     `uv.lock` change), API keys, spending limits, hooks in `.git/hooks`, downloaded data in
     `data/`. Write exactly "none", or one line per change: what changes · who does it (Claude
     with the PO's OK, or the PO) · when (before `/review`, or after the merge) · undo. -->
none

## Acceptance criteria
<!-- Each criterion: a command → the expected result → the requirement ID(s) it verifies.
     Always include: `scripts/check --base $BASE` → RESULT: PASS, no new failure, error, XPASS,
     ruff violation or secret finding vs. BASE.
     Negative cases: cover every case the code handles (forbidden transitions, missing signature,
     wrong role, invalid input).
     "On BASE" column — /review runs every row on the merge base too:
       FAIL = the row tests the change, so it must fail on BASE;
       PASS = non-regression guard (e.g. the scripts/check row);
       n/a — reason = not run on BASE ((PO) row, (EVAL) row).
     Row type = prefix of the Command cell: no prefix = run by /review in both clones;
     "(PO) …" = needs a fresh session or an approval prompt, the PO runs it;
     "(EVAL) …" = calls the real API and costs money: Claude runs it with the PO's OK before
     /review (HARNESS.md → Evals); the expected result is a threshold on that report.
     (PO) and (EVAL) rows: "On BASE" = n/a. A spec with an Agent card needs ≥ 1 (EVAL) row. -->
| # | Command | Expected result | Req. IDs | On BASE |
|---|---------|-----------------|----------|---------|
| 1 | `scripts/check --base $BASE` | `RESULT: PASS`, nothing new vs. BASE | harness | PASS |

## PO acceptance
<!-- For user-visible changes (Streamlit pages, reports): one checkbox per check,
     "- [ ] <action> → <expected>". Invisible changes: write exactly "none". -->
none

## Out of scope
-
