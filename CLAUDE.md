# git-rewind: notes for contributors using Claude Code

- The product is one skill: `skills/git-rewind/` (SKILL.md + `scripts/` + `references/`). The Python tool lives inside
  the skill folder on purpose, because installers copy only that folder. Keep it standard-library only and
  compatible with Python 3.9.
- Pipeline: `collect` -> `aggregate` -> (agent narrative) -> `render`. Numbers are deterministic; only
  `narrative.json` comes from a model and is validated in `wr/narrative.py`.
- Never use real accounts, names, emails or repos in tests, fixtures, examples or docs. Use `wr/sample.py`
  (fictional persona, seeded RNG).
- The data directory (`git-rewind-data/`) can contain private work data. Never commit it or print its contents.
- Run `python3 -m unittest discover -s tests` before committing. Tests must not touch the network.
