# git-rewind: notes for contributors (and the agents helping them)

`CLAUDE.md` imports this file, so Claude Code and agents that read `AGENTS.md` see the same notes.

- The product is one skill: `skills/git-rewind/` (SKILL.md + `scripts/` + `references/`). The Python tool lives inside
  the skill folder on purpose, because installers copy only that folder. Keep it standard-library only and
  compatible with Python 3.9.
- Pipeline: `collect` -> `aggregate` -> (agent narrative) -> `render`. Numbers are deterministic; only
  `narrative.json` comes from a model and is validated in `wr/narrative.py`.
- Never use real accounts, names, emails or repos in tests, fixtures, examples or docs. Use `wr/sample.py`
  (fictional persona, seeded RNG).
- The data directory (`git-rewind-data/`) can contain private work data. Never commit it or print its contents.
- Run `python3 -m unittest discover -s tests` before committing. Tests must not touch the network.
- `skills/git-rewind/SKILL.md` must stay agent-neutral (no tool names or commands of a specific agent). Agent-specific
  install and usage notes belong in the README and `docs/compatibility.md`.
- Only mark an agent as tested in `docs/compatibility.md` after a recorded run (see `tests/agent_matrix/`).
