# Agent compatibility

git-rewind is one skill folder (`skills/git-rewind/`) in the open Agent Skills layout, plus a plain command line tool.
Any agent that can read a file and run `python3` could in principle follow it. **Only the rows marked "tested" have
actually been run.** Everything else is an expectation until a run is recorded.

| Agent | Tested | Expected | Install path | Notes |
|---|---|---|---|---|
| Claude Code | yes (v1 flow run end to end by the author; v2 additions covered by unit tests, not yet re-run in the agent) | works | `/plugin marketplace add shaurya-src/git-rewind` then `/plugin install git-rewind@git-rewind`, or copy `skills/git-rewind` to `~/.claude/skills/` | Reference environment. |
| Codex CLI | not yet tested | should load the skill | `~/.codex/skills/git-rewind/` (copy the skill folder), or `npx skills add shaurya-src/git-rewind` | Expectation only. A Codex plugin manifest has not been written. |
| opencode | not yet tested | should load the skill | `~/.config/opencode/skills/git-rewind/`, or `npx skills add shaurya-src/git-rewind` | Expectation only. |
| Gemini CLI | not yet tested | should load the skill | `~/.gemini/skills/git-rewind/` | Expectation only. Skill support in Gemini CLI has not been checked against its current docs. |
| Cursor | not yet tested | should load the skill | `.cursor/skills/git-rewind/` in the project | Expectation only. |
| Others (no skill loading) | not yet tested | usable through plain instructions | Paste [`docs/agents/AGENTS-snippet.md`](agents/AGENTS-snippet.md) into the agent's instruction file | The agent must be able to run shell commands. |

"Install path" entries come from the v2 plan and each agent's documented conventions as we understand them; they are
not verified here.

## The optional profile skill

`skills/git-rewind-profile/` is a second, independent skill folder in the same layout (install paths as above, with
`git-rewind-profile` in place of `git-rewind`). It needs only Python 3.9+, and the core skill's `highlights.json` and
`stats.json`. It has unit tests (including the whole command flow on synthetic data) but **has not been run inside any
agent yet**, so no row above covers it.

## What a pass means

A run passes when, on the synthetic demo data (no GitHub account involved), the agent follows the narrative step of
`SKILL.md` and writes a `narrative.json` that `rewind.py narrative-check` accepts. This measures the part that depends
on the model. It does not cover installation, the question flow or the PDF step; those need a manual check, noted in
the table.

## Recording a run

Use the harness in [`tests/agent_matrix/`](../tests/agent_matrix/README.md). It writes one record per run to
`docs/compat-results/<agent>-<date>.json`. Change a row above from "not yet tested" to "tested" only after such a record
exists, and mention the model used.
