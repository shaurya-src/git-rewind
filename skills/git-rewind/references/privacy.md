# What leaves your machine

| Step | Who sees what |
|---|---|
| `collect` | Talks only to GitHub through `gh`, with your existing login. Writes to `git-rewind-data/raw/`. |
| `aggregate`, `render` | Local only. No network access. |
| Narrative step | The agent reads `digest/`. That text (commit headlines, PR titles, README excerpts, repo names) is sent to the model provider behind the agent. |
| PDF | Chrome/Chromium/Edge runs headless on a local file with a throwaway profile. |

Controls
- `--public-only` at collect time: private repositories are never fetched.
- `--redact` at aggregate time: private repos become `private-repo-NN`; their descriptions, READMEs, commit
  messages and PR titles are dropped from both `stats.json` and `digest/`. The alias map stays in
  `redaction_map.json`, which the agent is told never to read.
- `--orgs` / `--exclude`: limit which organisations and repos are scanned.
- `privacy` prints exactly what the digest exposes before you decide.

The tool never reads, stores or prints tokens. The data directory is git-ignored by default.
Report outputs can still contain private repository names unless you redacted; check before sharing a report.
