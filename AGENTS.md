# AGENTS.md

<!-- Harness: generic. -->

For executor agents (Codex, Cursor).

- **Rules** (stack, git, language, product rules): [CLAUDE.md](CLAUDE.md) — they apply to every
  agent.
- **Hard limits:** [CLAUDE.md → Hard limits](CLAUDE.md) — they override any task instruction.
  Never make a real Claude API call or run a real eval: tests use the fake agent.
- Web search is disabled for the executor. In your final report, list every time you would have
  needed it: what you were looking for, why, and whether it blocked you.
- Long commands: when a command returns a `session_id` and no `exit_code`, it is still running,
  not failed or timed out. Keep polling that session (`write_stdin` with empty input) until a
  result has an `exit_code`. If there is still none after 15 minutes, stop the command and report
  it.
- Keep command output short (`| tail -n 40`, `grep -m <n>`) unless the spec or your report needs
  the full output.
- **Roles and handoff:** [HARNESS.md](HARNESS.md) → "Roles" and "Spec loop".
- Project context: [CONTEXT.md](CONTEXT.md).
