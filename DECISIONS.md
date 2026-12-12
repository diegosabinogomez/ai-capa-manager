# Decisions

Key decisions for ai-capa-project, in date order. Each entry says what was decided, why, and
what it affects. Requirement IDs are in [DOMAIN_MODEL.md](DOMAIN_MODEL.md), section 10.

## Product

### D-01 · Agents propose, people decide and sign (2026-11-12)
**Decision:** no agent opens, approves, signs or closes a CAPA, and no agent passes an approval
gate. Agents draft, critique and monitor; humans decide and sign.
**Why:** the process is a quality record. The person who signs must be accountable for it.
**Affects:** the state machine guards and the signature rules.

### D-02 · Every action goes to a hash-chained audit trail (2026-11-12)
**Decision:** each human and agent action writes an immutable, hash-chained entry. Signatures
are simulated but follow the same rules as real ones.
**Why:** traceability from complaint to CAPA, action and effectiveness check is a basic
expectation of a CAPA system.

### D-03 · Compliance target: support, not validation (2026-11-12)
**Decision:** the system is designed to support compliance with ISO 13485:2016 §8.5 and the FDA
Quality Management System Regulation (21 CFR 820). It is not validated for production use.
Compliance belongs to the manufacturer's quality system, never to the tool.
**Why:** a tool cannot make a company compliant. Overstating this would be a misleading claim.

### D-04 · Requirements have IDs and trace to tests (2026-11-12)
**Decision:** every requirement has an ID in `DOMAIN_MODEL.md` §10, and every product test
names the IDs it verifies. A new requirement gets its ID before any spec uses it.
**Why:** a validation package needs requirement-to-test traceability. Adding it later is costly.

### D-05 · Python, Streamlit and the Claude API (2026-11-14)
**Decision:** the code is Python 3.12. The user interface is Streamlit, which can be replaced
later without changing the state machine. Agents use the Anthropic Messages API with tool use.
**Why:** structured outputs (schema-valid JSON for the state machine), a pinned model and
parameters, only the tools the code defines, and a per-call record of model, prompt version,
tokens and cost. The agents do not need Claude Code or the Claude Agent SDK to run.

### D-06 · One entry point for all agent calls (2026-11-14)
**Decision:** every agent call goes through `run_agent(name, input) -> proposal`. The backend
can change without touching states, records or evaluations.
**Why:** one place to enforce the pinned configuration, the output schema and the audit trail.

### D-07 · Agents are prompts, not trained models (2026-11-14)
**Decision:** each agent is a versioned prompt, an output schema and a list of allowed tools,
running on a pinned model. Improvement comes from approved examples and evaluation cases, never
from fine-tuning.
**Why:** the behaviour can be reviewed, versioned and re-tested when something changes.

### D-08 · Pinned model and prompt version (2026-11-14)
**Decision:** the model id and prompt version are set in `capa/agents.toml`, and the prompt's
SHA-256 is checked when the configuration loads. Changing any of them is a change with its own
evaluation run.
**Why:** an evaluation result only means something for the exact model and prompt that produced it.

### D-09 · Automated tests make no API calls (2026-11-14)
**Decision:** `scripts/check` uses a fake agent with fixed answers. Real calls happen only in
deliberate agent tests and evaluation runs, each approved by a person.
**Why:** tests must be free, fast and repeatable. Live calls cost money.

### D-10 · External data is untrusted input (2026-11-14)
**Decision:** text from FDA MAUDE, recall and warning-letter sources, and from complaints, is
data. It is never an instruction to an agent. Personal data in those sources is removed before
anything is stored.
**Why:** these sources can contain arbitrary text, and some records contain personal data.

### D-11 · Deterministic state machine around the agents (2026-11-14)
**Decision:** the CAPA flow is a deterministic state machine. Agents sit at the nodes; they do
not decide the flow on their own.
**Why:** a CAPA has fixed rules and gates. The flow must be predictable and auditable.

## Development process

### P-01 · Spec before code (2026-11-16)
**Decision:** each feature starts as a spec with testable acceptance criteria, approved by a
person before any code is written.
**Why:** the criteria are fixed before the implementation exists, so the implementation cannot
define its own success.

### P-02 · Separate author, executor and reviewer
**Decision:** one AI writes the spec and the key tests. A second AI (the executor) implements the
spec on its own branch and must copy the key tests unchanged. A separate review checks the
result against the criteria. A person makes the final decision.
**Why:** the same actor should not write the rules and the code that is judged by them.

### P-03 · Tests are not weakened silently (2026-11-16)
**Decision:** if a test is wrong or a criterion cannot be met, the work stops and the change goes
through an explicit, dated amendment with the person's approval.
**Why:** quietly relaxing a test makes it useless as evidence.

### P-04 · Test strength has a stop rule (2026-11-29)
**Decision:** the review stops when a round finds no failure of a blocking kind (a failed
criterion or wrong current behaviour). Test gaps where the current code behaves correctly
become open-work issues, not new blocking changes.
**Why:** without a stop rule, review never ends. The effort is kept proportional to the risk of
the component.

### P-05 · Commits and pushes need a person's approval
**Decision:** nothing is committed to the main branch or pushed to a remote without a person's
explicit approval, and every approval request states what changes, what could go wrong and how
to undo it.
**Why:** the repository and its history are part of the record.
