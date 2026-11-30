# Agent matrix harness

Checks whether an agent can do the model-dependent part of git-rewind (the narrative step) using only the synthetic demo
data. No GitHub account or network is needed by the harness itself.

```
python3 tests/agent_matrix/run.py --agent <name> --cmd '<your agent command with placeholders>' [--model <label>]
```

Placeholders in `--cmd`: `{prompt_file}` (the task text), `{skill_md}`, `{data_dir}`, `{rewind}`. They are shell-quoted for
you. The command runs through the shell in a temporary workspace, with no stdin, so use the agent's non-interactive mode.
Look up the right flags in that agent's own documentation; the harness deliberately ships no per-agent commands, because
none has been verified.

What happens:
1. A demo data directory is built (`wr/sample.py`, then `aggregate`).
2. Your command runs; the agent should read `SKILL.md` and write `narrative.json` (the privacy gate is pre-confirmed in the prompt).
3. `narrative.json` is checked with the real validator.
4. A record is written to `docs/compat-results/<agent>-<date>.json`: agent, model, date, pass or fail, validator error
   count, the first five errors, exit code and duration. Output of the agent is not stored.

The exit code is 0 on pass and 1 on fail. After a pass, update `docs/compatibility.md` by hand. Unit tests for the harness
use a fake agent (`tests/fake_agent.py`) and never call a real one.
