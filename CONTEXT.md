# ai-capa-project — Context

Status: this file was first written as a design draft (2026-11-10). The repository now contains a
working prototype; the scope below is the design intent, and the code and tests show what is built.
Conversation in Spanish; code, docs and git commits in English.

## Origin and goal
- The idea: a system of agents that manage CAPAs in MedTech.
- Goal: a public portfolio project on GitHub.
- **Compliance target (PO, 2026-11-12):** "A CAPA system designed to support compliance with
  ISO 13485:2016 §8.5 and FDA QMSR (21 CFR 820), with a requirement-by-requirement traceability
  matrix. Not validated for production use." Compliance belongs to a manufacturer's QMS, never to
  the tool; the matrix lives in `DOMAIN_MODEL.md` §10.
- Why CAPA: inadequate CAPA (former 21 CFR 820.100; since 2026-02-02 ISO 13485 §8.5 via QMSR) is one of
  the most frequently cited FDA 483 / warning letter observations; the process is stateful, document-heavy and still largely manual.
- Credibility comes from the PO's own CAPA / 8D / NC experience in industry, not from the software alone.

## Guiding principle
Agents prepare, propose and monitor; **humans decide and sign**. No agent opens, approves or closes
a CAPA on its own. Every agent and human action is logged (immutable audit trail, simulated
e-signatures, traceability complaint → CAPA → action → effectiveness check).

## Agents (one per CAPA phase)
1. **Intake / Triage**: complaints, NCRs, audit findings → classify, risk (severity × occurrence,
   ISO 14971 style), propose CAPA vs. correction only, detect duplicates.
2. **Investigation / RCA**: guide 5 Whys / Ishikawa, search similar historical CAPAs and complaints,
   flag symptom-as-root-cause (e.g. "human error").
3. **Action plan**: draft corrective and preventive actions with owners, dates and measurable
   effectiveness criteria.
4. **Effectiveness check**: schedule checks, watch post-action data, escalate if the action failed.
5. **Review agent ("mock FDA inspector")**: helps the QA Manager; signs nothing; not the
   internal auditor. Critiques each draft, reviews each section and the whole file at closure
   against the SOP and requirements; lists gaps (`DOMAIN_MODEL.md` §3.1). Strongest demo piece.
6. **Trending (cross-cutting)**: signals across complaints and open CAPAs.

Orchestration: a **deterministic workflow** (CAPA state machine) with agents at the nodes, not
free-running autonomous agents. Pattern drafter → reviewer , least
privilege per agent, external data treated as untrusted.

## Data (public)
- **FDA MAUDE**: real device adverse-event reports → intake source.
- **FDA warning letters / 483s citing CAPA** → eval set for the review agent.
- A synthetic but realistic CAPA SOP as the house rules; synthetic CAPA history as fixtures.

## Two layers (keep them separate)
1. **Development harness (how it is built):** taken from the earlier harness — PO approves; Claude
   writes specs with testable acceptance criteria and runs `/review`; the executor (Codex)
   implements on `spec/<topic>` and runs `scripts/check`; the change log (not in this repo).
2. **Product agents (what is built):** in the project's code, on the Claude API (see *Technical
   decisions*), triggered by events (new complaint, due effectiveness check). Not `claude -p` +
   Claude Code subagents and not the Claude Agent SDK: a product must run
   without the developer's terminal and needs a deterministic flow and an audit trail under its
   own control.

## Harness additions this project needs
- **Eval-based acceptance criteria** for LLM components (output is not deterministic), e.g.
  "auditor detects ≥ 8/10 deficiencies in the warning-letter set", "triage ≥ 90 % correct on 50
  labelled MAUDE complaints".
- **Spec template for agents:** role, allowed tools, what it may / may not decide, output format, eval.
- **Fixtures:** synthetic complaints, CAPAs and SOP .
- Human approval gates that block the flow, and an immutable log.

## Generalized harness strategy
- The generalized harness does not exist yet. Do **not** abstract it up front.
- Start from a copy of the earlier harness, adapt it freely, and note for every change
  whether it is CAPA-specific or a limitation of the original design.
- After the MVP, extract the common core (orchestration, tools, state, logging, evals) and make both
  projects use it. The generalized harness = the earlier harness's governance + the agent architecture from the
  earlier projects.

## Scope
- **MVP:** intake + RCA + auditor, MAUDE data, simple UI, audit trail, auditor evaluated against
  warning letters → ~3–4 weeks.
- **Validation-ready from day 1 (PO, 2026-11-12)** — MVP rules, not a later phase:
  - Every requirement has an ID (`DOMAIN_MODEL.md` §10; new requirements get one before any spec).
  - Every test and eval names the requirement ID(s) it verifies; a requirement without a test is
    listed as a gap, never silently dropped.
  - LLM model version pinned in config; model id + prompt version written into every agent
    `AuditTrailEntry`. Changing either is a change with its own eval rerun.
  - Eval reports archived per run (date, model, prompt version, dataset version, score).
  - Change log per loop (the change log (not in this repo)).
- **Phase 2 — example validation package** (after the MVP, ~1–2 weeks, estimate): validation plan,
  user requirements, risk assessment (incl. LLM risks), requirement → test traceability, executed
  protocols with evidence, report — for a **hypothetical intended use**. Deterministic parts
  (state machine, gates, trail, signatures) by classic risk-based testing (FDA CSA approach); LLM
  parts by statistical acceptance criteria on eval sets plus revalidation triggers (model, prompt
  or dataset change).
- **Extract the generalized harness** and migrate the earlier harness to it → +1–2 weeks.
- Full version (6 phases, trending, dashboard) → later, optional.
- Most of the time goes into domain modelling and building evals, not code.

## Technical decisions (PO, 2026-11-14)
- **Language:** Python.
- **UI:** Streamlit. Replaceable later without touching the state machine.
- **Product agents:** Claude API (Anthropic Python SDK, Messages API with tool use; tool runner
  where a tool loop is needed). Not the Claude Agent SDK (built-in file / shell tools the agents
  must not have), not Managed Agents (not needed for the MVP), not `claude -p`.
  - Why: structured outputs (schema-valid JSON for the state machine), pinned model and
    parameters, only the tools the code defines (least privilege), per-call record of model,
    prompt version, tokens and cost (SOP §13.5, phase 2), runs without Claude Code installed.
  - All agent calls go through **one entry point** (e.g. `run_agent(name, input) -> proposal`);
    the backend can change (another model, `claude -p`) without touching states, records or
    evals.
  - **Agents are not trained:** each one is a versioned prompt + output schema + allowed tools
    on a pinned Claude model . Improvement =
    PO-approved examples and eval cases, never fine-tuning. Agent structure (how many, what
    each does) may change once the program runs; the state machine does not depend on it.
- **Cost control:** writing code uses the subscription (Claude Code / Codex), not the API.
  Automated tests (`scripts/check`) use a **fake agent** with fixed answers: no API calls, $0,
  deterministic. Real API calls only in deliberate agent tests and eval runs (Batch API where
  possible). Estimate (Claude, 2026-11-14, not measured): ~$1–2.50 per full CAPA with Opus 5.5,
  ~$1–2 per 50-case triage eval run, ~$30–100 for the whole MVP.
- **API key:** created only when the first agent is built. A key stored on a development machine
  can be read by tools running there, so it gets a **spending limit** in the Anthropic Console
  (e.g. $20–30 / month) before first use.

## Open questions
- Model per agent (default Opus 5.5; cheaper models only where an eval shows quality holds).
- How much synthetic data vs. real MAUDE records (licences checked: `DOMAIN_MODEL.md` §7).
- ~~Which parts of the earlier harness to copy first~~ — decided 2026-11-16: a
  minimum harness, in this repo, separable (`HARNESS.md` → *Generic vs. project files* and
  *Not copied yet*).
