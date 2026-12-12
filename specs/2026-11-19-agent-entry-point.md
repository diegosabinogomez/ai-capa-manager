# Agent entry point and fake agent

Date: 2026-11-19 · Status: DONE
Critique: 2026-11-20, 15 findings (13 accepted, 2 partly accepted); report
`logs/critique/sc-agent-entry-point.md` (git-ignored)

## Problem
No product agent can be built yet. There is no single entry point for agent calls, no pinned
config for model id and prompt version, and no fake backend for `scripts/check`. The audit trail
can record only human actors (`actor_kind` is always `"human"`), so an agent output cannot be
kept with the model and prompt that produced it (SOP §13.5, §14.1; `DOMAIN_MODEL.md` §2
`AuditTrailEntry`).

## Why now
- What this unblocks or solves now: the first product agent spec (triage, `CONTEXT.md` →
  *Agents*), which plugs into this entry point. *Domain fixes … product spec* comes after this
  item in the open-work list.
- What happens if it is not done: each agent spec would invent its own call path and record
  format. The rules "agents propose, humans decide" and "no real API calls in `scripts/check`"
  would stay checked by `/review` only (`CLAUDE.md` → *Product rules*, "Not enforced yet").

## Requirements
A *run* starts once `run_agent` has accepted the agent name and the record type (*Change* step 5
(a)–(b)). A call refused before that is not a run: it raises, calls no backend and writes no
entry.

| ID | Part covered here | Verified by (criterion #) |
|----|-------------------|---------------------------|
| CA-c | An agent result is a proposal only. It changes no record, carries no signature and has no field or method that acts, and the agent identity of a proposal cannot fire a transition (SOP §13.1; of §13.3 only "the proposal cannot decide": marking each statement until a human confirms it comes with the first agent and its proposal record) | 4, 6 |
| CA-r | Every run (proposal, rejected output, failed call) leaves exactly one hash-chained trail entry that changes no state. The entry keeps the agent's output: the parsed output of a proposal, the raw answer of a rejected output (SOP §14.1) | 3, 4, 6 |
| FDA-11 | Agent entries are told apart from human ones (`actor_kind`), and their model, prompt and output fields are covered by the entry hash | 3, 4, 6 |
| ISO-4.1.6 | Only the pinning and recording sub-rule of SOP §13.5: model id and prompt version pinned in a versioned config; a prompt edited without a new version is refused at load and at runner start; every agent entry records model id, prompt version and prompt hash. Controlled change and the eval rerun stay phase 2 | 2, 3, 6 |

SOP §13.6 (external text is data) is covered only in part. Exception text from the backend or the
validator never reaches the trail; the agent's own answer is kept as data (`params`), never
acted on. Separating instructions from data in the model call comes with the real backend.

`ISO-4.1.6` is `out` in §10.3 today ("Model / prompt change control (SOP §13.5) not implemented;
phase 2"). At loop close Claude proposes the new status, `partial` (pinning and recording only),
as a Level 2 change with its own rule-and-requirement critique.

## Change
Names and signatures below are the public interface the key tests use; keep them exactly.

1. **`capa/agent_config.py`** (new):
   - `CONFIG_SCHEMA_VERSION = 1`; `DEFAULT_CONFIG_PATH = Path(__file__).with_name("agents.toml")`;
     `DEFAULT_PROMPTS_DIR = Path(__file__).with_name("prompts")`.
   - `class AgentConfigError(ValueError)`.
   - `@dataclass(frozen=True) class AgentConfig` with fields in this order: `name: str`,
     `model_id: str`, `prompt_version: str`, `prompt_sha256: str`, `max_tokens: int`,
     `prompt_text: str`.
   - `check_pinned(model_id, prompt_version, prompt_sha256) -> None` raises `AgentConfigError`
     unless all of these hold: `model_id` is a string matching `^claude-[a-z0-9]+(-[a-z0-9]+)*$`
     and not ending in `-latest`; `prompt_version` is a string matching `^[1-9][0-9]*$`;
     `prompt_sha256` is a string of 64 lowercase hex characters.
   - `validate_agent_config(config: AgentConfig) -> None` raises `AgentConfigError` unless:
     `name` matches `^[a-z][a-z0-9_]*$`; `check_pinned` passes; `max_tokens` is an `int` ≥ 1
     and not a `bool`; `prompt_text` is a string whose UTF-8 sha256 equals `prompt_sha256`.
   - `load_agent_configs(config_path: Path, prompts_dir: Path) -> Mapping[str, AgentConfig]`
     reads a TOML file (`tomllib`) and returns a read-only mapping name → config (writing to it
     raises `TypeError`). It raises `AgentConfigError`, and never another exception type, when:
     (a) the file cannot be read, is not UTF-8 or is not valid TOML;
     (b) the top-level keys are not exactly `schema_version` and `agents`;
     (c) `schema_version` is not the integer `CONFIG_SCHEMA_VERSION` (a string, a boolean or
     another number is refused);
     (d) `agents` is not a table, or an agent's value is not a table;
     (e) an agent's keys are not exactly `model_id`, `prompt_version`, `prompt_sha256` and
     `max_tokens`;
     (f) the prompt file `prompts_dir / f"{name}-v{prompt_version}.md"` cannot be read or is not
     UTF-8;
     (g) the sha256 of the prompt file's bytes differs from `prompt_sha256` (a prompt edited
     without a new version);
     (h) the built `AgentConfig` fails `validate_agent_config`.
     `prompt_text` is the decoded file content. With no agents, `prompts_dir` is not read and
     need not exist.
2. **`capa/agents.toml`** (new): one comment line naming `capa/agent_config.py` as its schema,
   then `schema_version = 1` and an empty `[agents]` table. No agent and no `capa/prompts/`
   folder in this spec.
3. **`capa/audit_trail.py`**:
   - `AuditTrailEntry` gets three fields, `model_id: str | None`, `prompt_version: str | None`
     and `prompt_sha256: str | None`. They go right after `revisions_opened` and before
     `prev_hash`, and the entry hash covers them like every other field except `hash`.
   - `append(...)` keeps its keyword signature and behaviour. Its entries have
     `actor_kind == "human"` and `None` in the three new fields.
   - New `AGENT_ACTIONS = ("agent_proposal", "agent_output_rejected", "agent_run_failed")`.
   - New method `append_agent(*, timestamp: datetime, agent: AgentActor, prompt_sha256: str,
     record_kind: str, record_id: str, action: str, state: str, reason: str,
     params: tuple[tuple[str, str | bool | None], ...]) -> AuditTrailEntry`. It raises
     `ValueError` (an `AgentConfigError` counts) and appends nothing when `action` is not in
     `AGENT_ACTIONS`, when `agent.name` does not match `^[a-z][a-z0-9_]*$`, or when
     `check_pinned(agent.model_id, agent.prompt_version, prompt_sha256)` fails. Otherwise it
     appends one entry with `actor_id = agent.name`, `actor_kind = "agent"`,
     `before_state = after_state = state`, `signatures = ()`, `revisions_opened = ()` and the
     three new fields from `agent` and `prompt_sha256`. `seq`, `prev_hash` and `hash` follow the
     same chain rule as `append`.
4. **`capa/fake_agent.py`** (new): `FakeBackend(answers: Mapping[str, str | BaseException])`
   with a public `calls: list[tuple[AgentConfig, str]]` and
   `complete(config: AgentConfig, payload: str) -> str`. `complete` first appends
   `(config, payload)` to `calls`. If `config.name` has no answer, it raises `LookupError` (it
   never makes one up); if the answer is an exception instance, it raises it; otherwise it
   returns the string. No network, no clock, no randomness.
5. **`capa/agent_runner.py`** (new):
   - `class AgentBackend(Protocol)`: `def complete(self, config: AgentConfig, payload: str) -> str`.
   - `@dataclass(frozen=True) class AgentInput`: `record: QualityEventRecord | CapaRecord`,
     `data: Mapping[str, object]`.
   - `@dataclass(frozen=True) class Proposal` with exactly these fields, in this order:
     `agent_name`, `model_id`, `prompt_version`, `prompt_sha256`, `record_kind`, `record_id`,
     `input_sha256`, `output_sha256` (all `str`), `output: Mapping[str, object]` (a read-only
     mapping: writing to it raises `TypeError`), `trail_seq: int`,
     `status: str = "agent_proposal"`. It has no other public attribute or method.
   - `class AgentRunError(Exception)` with a `code: str` attribute: `unknown_agent`,
     `backend_error` or `invalid_output`.
   - `AgentRunner(configs: Mapping[str, AgentConfig], backend: AgentBackend, trail: AuditTrail,
     clock: Callable[[], datetime], validators: Mapping[str, Callable[[Mapping[str, object]], None]])`.
     In this order: every config must pass `validate_agent_config`, and each key must equal its
     config's `name` (otherwise `AgentConfigError`); the key sets of `configs` and `validators`
     must be equal (otherwise `ValueError`). It holds no reference to a `StateMachine` and has
     no way to fire a transition or sign.
   - `run_agent(name: str, agent_input: AgentInput) -> Proposal`, in this order:
     (a) `name` not in `configs` → `AgentRunError("unknown_agent")`;
     (b) `record_kind` is `"capa"` for a `CapaRecord` and `"event"` for a `QualityEventRecord`;
     any other type → `TypeError`. Neither (a) nor (b) calls the backend or writes an entry.
     `payload = canonical_json({"record": agent_input.record, "data": agent_input.data})` (from
     `capa/signatures.py`); `input_sha256` = sha256 hex of the payload's UTF-8 bytes;
     (c) `backend.complete(config, payload)`. On any `Exception`: one entry with action
     `agent_run_failed`, reason `"backend_error"`, params `(("input_sha256", <hash>),)`, then
     `AgentRunError("backend_error")`;
     (d) the answer must be a `str` that `json.loads` parses to a `dict`, and the agent's
     validator must return without an exception. Otherwise: one entry with action
     `agent_output_rejected`, reason `"invalid_output"`, params
     `(("input_sha256", <hash>), ("raw_output", <the answer if it is a str, else None>))`, then
     `AgentRunError("invalid_output")`;
     (e) `output_sha256` = sha256 hex of `canonical_json(output)`. One entry with action
     `agent_proposal`, reason `""`, params `(("input_sha256", …), ("output",
     canonical_json(output)), ("output_sha256", …))`. Return the `Proposal`, with
     `trail_seq` = that entry's `seq`.
     Every entry uses `AgentActor(config.name, config.model_id, config.prompt_version)`,
     `config.prompt_sha256`, `timestamp = clock()` and `state = agent_input.record.state.value`.
     The text of a backend or validator exception is never written to the trail: the reason is
     the code only (SOP §13.6).
6. **`tests/conftest.py`** (new; the root conftest, so it covers `tests/product` and
   `tests/harness`): one autouse fixture. It uses `monkeypatch` to replace
   `socket.socket.connect`, `socket.socket.connect_ex` and `socket.create_connection` with a
   function that raises `RuntimeError("network disabled in tests")`, and it removes
   `ANTHROPIC_API_KEY` and `ANTHROPIC_AUTH_TOKEN` from the environment (`raising=False`).
7. **Key tests:** copy the four files of *Key tests* byte for byte to their targets.
8. No other file changes. Existing tests stay as they are, and must keep passing;
   `tests/product/test_guards.py::test_capa_package_has_no_network_or_sdk_imports` now also
   covers the new `capa/*.py` modules. No new dependency.

### Mutations
Each mutation was run by Claude against a reference implementation in a scratch copy (not
committed). The four key-test files failed for every one. Where the reference checks a rule in
two places, the mutation removes both. `/review` runs them on HEAD (criterion 6) and adds at
least 3 of its own, written in the review before running.

| # | File | Mutation (behaviour) |
|---|------|----------------------|
| M1 | `capa/agent_config.py` | no prompt-hash check anywhere (load and `validate_agent_config`) |
| M2 | `capa/agent_config.py` | a `model_id` ending in `-latest` is accepted |
| M3 | `capa/agent_config.py` | `max_tokens = true` is accepted everywhere |
| M4 | `capa/audit_trail.py` | `append_agent` accepts any `action` |
| M5 | `capa/audit_trail.py` | `append` writes a non-`None` `model_id` on human entries |
| M6 | `capa/agent_runner.py` | an invalid output returns a `Proposal` instead of raising |
| M7 | `capa/agent_runner.py` | an unknown agent name reaches the backend |
| M8 | `tests/conftest.py` | `connect_ex` is not blocked |
| M9 | `capa/agent_runner.py` | the runner skips `validate_agent_config` |
| M10 | `capa/agent_runner.py` | the proposal entry does not keep `output` |
| M11 | `capa/agent_runner.py` | a backend failure writes the exception text as reason |
| M12 | `capa/agent_runner.py` | a rejected entry does not keep `raw_output` |
| M13 | `capa/agent_config.py` | `load_agent_configs` returns a mutable `dict` |
| M14 | `capa/agent_runner.py` | `Proposal.output` is a mutable `dict` |
| M15 | `capa/audit_trail.py` | `append_agent` skips `check_pinned` |
| M16 | `capa/fake_agent.py` | `FakeBackend` returns `"{}"` for an agent it has no answer for |

## Agent card
none. This spec builds the entry point only: no prompt, no output schema, no real model call.
The first agent spec fills an Agent card and its (EVAL) row.

## Key tests
Four files, each guarding one rule from `CLAUDE.md` → *Product rules*.

| File | Target in tests/ | Rule it guards (req. IDs) | Criterion # | sha256 |
|------|------------------|---------------------------|-------------|--------|
| `specs/agent-entry-point/key_tests/test_agent_config.py` | `tests/product/test_agent_config.py` | Model id and prompt version pinned, in a loaded or a hand-built config; a prompt edited without a new version is refused (ISO-4.1.6) | 2 | `f685e43cc7ee9a0636b56faf604f09924c19c4ef21c87181e0dd43cc4e71822c` |
| `specs/agent-entry-point/key_tests/test_agent_trail_entries.py` | `tests/product/test_agent_trail_entries.py` | One entry per run, with model id, prompt version and prompt hash, hash-protected, keeping the output and never exception text; human entries have none; unpinned configs and entries refused (CA-r, FDA-11, ISO-4.1.6) | 3 | `51ed67a0c4009bb0eb4cc7da06cf7443ec6b8e763b6c547658ec9ac19e3dcd8e` |
| `specs/agent-entry-point/key_tests/test_agent_proposes_only.py` | `tests/product/test_agent_proposes_only.py` | Agents propose: no record change (compared by value), no signature, an inert immutable proposal, the agent identity cannot fire; refused calls and failed runs change nothing (CA-c, CA-r, FDA-11) | 4 | `af7d153acede9f0c6697c3f207eb7fcc576aa404c2e36690457d38fe893c3d58` |
| `specs/agent-entry-point/key_tests/test_no_real_api_in_tests.py` | `tests/product/test_no_real_api_in_tests.py` | No real API call in `scripts/check`: network blocked, no credentials, no network or process-launch code in `capa/`, the fake answers only what it was given (harness) | 5 | `c0d961a721340edaa6ce0d109515f71facd10fd1404d154cf441c93649b31b88` |

## Files to read
- `CONTEXT.md` → *Guiding principle*, *Technical decisions*
- `DOMAIN_MODEL.md` §2 (`AuditTrailEntry`), §4 (decision rights)
- `sop/SOP-CAPA-001.md` §13, §14
- `capa/audit_trail.py`, `capa/model.py`, `capa/signatures.py`, `capa/state_machine.py`
- `tests/product/conftest.py`, `tests/product/test_audit_trail.py`, `tests/product/test_guards.py`
- `specs/agent-entry-point/key_tests/` (all four files)

## Files to change
- `capa/agent_config.py` (new)
- `capa/agents.toml` (new)
- `capa/agent_runner.py` (new)
- `capa/fake_agent.py` (new)
- `capa/audit_trail.py`
- `tests/conftest.py` (new)
- `tests/product/test_agent_config.py` (new, key test copy)
- `tests/product/test_agent_trail_entries.py` (new, key test copy)
- `tests/product/test_agent_proposes_only.py` (new, key test copy)
- `tests/product/test_no_real_api_in_tests.py` (new, key test copy)

## Outside git
none

## Acceptance criteria
`$KT` = the four key-test targets in *Key tests*. Every pytest command adds
`-p no:cacheprovider`. Rows 7 and 8 are process checks (copy integrity, scope); they run no new
behaviour.

| # | Command | Expected result | Req. IDs | On BASE |
|---|---------|-----------------|----------|---------|
| 1 | `scripts/check --base $BASE` | `RESULT: PASS`, nothing new vs. BASE; the HEAD suite passes: the BASE tests plus the 47 key-test cases | harness | PASS |
| 2 | `.venv/bin/python -m pytest tests/product/test_agent_config.py -q -p no:cacheprovider` | 32 passed | ISO-4.1.6 | FAIL (file missing) |
| 3 | `.venv/bin/python -m pytest tests/product/test_agent_trail_entries.py -q -p no:cacheprovider` | 5 passed | CA-r, FDA-11, ISO-4.1.6 | FAIL (file missing) |
| 4 | `.venv/bin/python -m pytest tests/product/test_agent_proposes_only.py -q -p no:cacheprovider` | 6 passed | CA-c, CA-r, FDA-11 | FAIL (file missing) |
| 5 | `.venv/bin/python -m pytest tests/product/test_no_real_api_in_tests.py tests/harness -q -p no:cacheprovider` | all pass: the 4 cases here and every harness test, now run with the network guard | harness | FAIL (file missing) |
| 6 | in a fresh clone of HEAD: first `$KT` must pass unmutated; then for each of M1–M16 and each of `/review`'s own mutations (at least 3), separately on a fresh copy of the file: apply it, run `.venv/bin/python -m pytest $KT -q -p no:cacheprovider` | exit code 1 for every mutation; `/review` notes the failing test ids and reports PASS / FAIL per mutation | CA-c, CA-r, FDA-11, ISO-4.1.6 | FAIL (files missing) |
| 7 | `shasum -a 256` of each key-test target | equals the sha256 in *Key tests*, row by row | harness | FAIL (files missing) |
| 8 | `git diff --name-only $BASE -- tests/ pyproject.toml uv.lock` | exactly `tests/conftest.py` and the four key-test targets; no existing test file, `pyproject.toml` or `uv.lock` change | harness | FAIL (empty) |
| 9 | `.venv/bin/python -c "from capa.agent_config import DEFAULT_CONFIG_PATH, DEFAULT_PROMPTS_DIR, load_agent_configs; print(dict(load_agent_configs(DEFAULT_CONFIG_PATH, DEFAULT_PROMPTS_DIR)))"` | prints `{}` | ISO-4.1.6 | FAIL (module missing) |
| 10 | `.venv/bin/python -m pytest tests/product/test_guards.py::test_capa_package_has_no_network_or_sdk_imports -q -p no:cacheprovider` | passes: no new `capa/*.py` module imports a network or SDK package | harness | PASS |
| 11 | `/review` reads `capa/agent_runner.py` and `capa/audit_trail.py` | as in *Change* steps 3 and 5: no `StateMachine` import or reference in `capa/agent_runner.py`, no call of `fire`, `receive_event` or `sign`; no backend or validator exception text in any trail field | CA-c, CA-r | FAIL (file missing) |

## PO acceptance
none

## Out of scope
- The real Anthropic backend, the `anthropic` SDK dependency and the API key with its spending
  limit (`CONTEXT.md` → *Technical decisions*). They come with the first agent spec, which also
  brings the first (EVAL) row and needs the PO's OK for every real call. That spec also changes
  the import checks in a controlled way, for the one backend module.
- Any real agent, prompt or output schema. Also out: a separate proposal record with
  per-statement marking and human confirmation (SOP §13.3), and Streamlit.
- Tokens and cost per call (SOP §13.5, phase 2); approval authority and baseline for a model or
  prompt change.
- Any change to the state machine, signatures or the existing tests.
