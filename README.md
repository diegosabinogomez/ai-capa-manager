# ai-capa-project

A prototype of a CAPA (Corrective and Preventive Action) system for medical device quality
management, built with AI agents on the Claude API.

> **Not validated for production use.** This is a personal project. It shows how an
> AI-assisted quality process can be designed, tested and traced. It is not a product for
> regulated use.
>
> Questions and feedback are welcome as [issues](https://github.com/diegosabinogomez/ai-capa-manager/issues).
> To report a security problem, see [SECURITY.md](SECURITY.md).

## What it does

A CAPA file moves through the phases of the process (intake, triage, investigation, action
plan, effectiveness check, closure). Three agents prepare work for some phases: triage classifies
events, the root-cause agent proposes causes, and the review agent checks the file at closure
against the procedure. **Agents only propose. People decide and sign.** No code path lets an agent
open, approve, sign or close a CAPA, or pass an approval gate.

Every action, human or agent, is written to a hash-chained audit trail. Each agent call
records the pinned model id and prompt version.

## Documents

| Document | What it is |
|---|---|
| [CONTEXT.md](CONTEXT.md) | Goal, agents, data sources and technical decisions |
| [DOMAIN_MODEL.md](DOMAIN_MODEL.md) | Domain rules and the requirement list with IDs (section 10) |
| [sop/SOP-CAPA-001.md](sop/SOP-CAPA-001.md) | The CAPA procedure used as the house rules (paraphrased, not a copy of any standard) |
| [docs/capa-state-machine.md](docs/capa-state-machine.md) | States and allowed transitions |
| [docs/CAPA_PROCESS.md](docs/CAPA_PROCESS.md) | Overview of the process |
| [docs/capa-swimlane.svg](docs/capa-swimlane.svg) | Who does what in the CAPA process |
| [docs/capa-section-workflow.svg](docs/capa-section-workflow.svg) | Workflow of one CAPA section |
| [DECISIONS.md](DECISIONS.md) | Key decisions, with dates and reasons |
| [specs/](specs/) | One specification per feature, with its acceptance criteria and key tests |
| [docs/DEVELOPMENT_PROCESS.md](docs/DEVELOPMENT_PROCESS.md) | The written rules of the development process: roles, specs, tests, checks, evaluations and approvals |
| [docs/2026-12-13-ai-capa-development-harness.pdf](docs/2026-12-13-ai-capa-development-harness.pdf) | A visual summary of the same process: roles, guardrails, risk classes, evaluations and the record of each change (PDF, download to read) |
| [docs/2026-12-13-ai-capa-test-and-quality-controls.pdf](docs/2026-12-13-ai-capa-test-and-quality-controls.pdf) | How the project is tested, and the results of the agent evaluations (PDF, download to read) |
| [docs/USER_MANUAL.md](docs/USER_MANUAL.md) | The user manual for the demo screens (draft) |

## Requirements

Each requirement has an ID in [DOMAIN_MODEL.md](DOMAIN_MODEL.md), section 10. Product tests
carry a `req` marker with the IDs they verify. A requirement without a test is listed as a
gap, never dropped silently.

## Running it

Requirements: Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
scripts/check        # runs the test suite and the project checks
scripts/run_ui       # starts the Streamlit demonstration UI at 127.0.0.1
```

The UI stores its data in `data/ui-demo.sqlite3`. Set `CAPA_UI_DB` to use another file.

The [user manual](docs/USER_MANUAL.md) walks through the demo screens, with screenshots. It is a
draft.

### Live agent calls

The tests use a fake agent and make no API calls. Live agent calls need an Anthropic API key
in the `ANTHROPIC_API_KEY` environment variable. They are billed by the API. Without a key the
UI runs offline.

## How it was built

The project is developed with a written process: each feature starts as an approved spec with
testable acceptance criteria. An AI executor implements the spec on its own branch, a separate
review checks the result against the criteria, and a person makes the final decision.
[CLAUDE.md](CLAUDE.md), [AGENTS.md](AGENTS.md) and [HARNESS.md](HARNESS.md) describe the
rules that the AI assistants follow. [DECISIONS.md](DECISIONS.md) records the decisions.
The full process is in [docs/DEVELOPMENT_PROCESS.md](docs/DEVELOPMENT_PROCESS.md), and the
evaluation results are in [docs/EVALUATIONS.md](docs/EVALUATIONS.md).
Some documents mention internal process records (backlog, review and evaluation logs) that are
not published in this repository.

## Data

These are the files that contain data taken from public sources:

- **FDA MAUDE adverse-event reports (real records):** `evals/triage/dataset-v1.jsonl`, and its identical
  copy `specs/triage-agent/dataset/dataset-v1.jsonl` (30 cases, one report each). Only the fields in
  the mapping contract are kept: patient demographics, and contact, address, reporter and distributor
  fields, are dropped. Free text (narratives) is copied verbatim, and manufacturer and brand names are
  kept. FDA's own redactions, such as `(b)(6)`, are preserved. Because the narratives keep FDA's
  wording, a generic age group such as "baby" can appear in the text; exact age, date of birth and
  sex are not kept. The project owner read every case in full before it was stored.
- **FDA warning letters:** 21 violation items, copied verbatim, from 18 public letters, in
  `evals/review/items-v1.jsonl` and `capa/warning_letter_list_v1.toml`. The letters are U.S.
  government documents, and each item keeps its FDA source URL. Data.gov lists the FDA
  warning-letter catalog under the ODbL license. For the current terms, see the FDA website.

The triage v2 cases (`evals/triage/fresh-v2.jsonl`, 32 cases) are not MAUDE records. They are
synthetic events, written by Claude and checked by Claude and by a blind Codex run. The owner
reviewed only the cases either check flagged and the label disagreements, not every case.

The demo stories the app uses are in `demo/stories/` (`S1.json` and `S2.json`). They are project
fixtures, not FDA records. The copies in `specs/streamlit-ui/stories/` differ: the copy of S1 there
also contains one event in the MAUDE report format, with an identifier the project made up. The
CAPA context around each triage report (similar events and open CAPAs) is synthetic.

Public sources (FDA MAUDE reports, recall and warning-letter records) are treated as untrusted
input, never as instructions.

## About this project

This is a personal project, built to learn and to show how an AI-assisted quality process could be
structured. It is a prototype for educational purposes. It has not been validated for regulatory use
and must not be used to make real CAPA decisions for a medical device.

The MAUDE records and warning letters in this repository are used only as test cases, to measure how
often the agents' proposals match a known answer. They are not an assessment of the manufacturers or
brands named in them, and the FDA may have updated them since publication.

The code is released under the MIT License, which provides the software without warranty. Any use of
this repository is at your own risk.

## License

MIT. See [LICENSE](LICENSE).
