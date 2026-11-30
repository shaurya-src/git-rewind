# workrecap

**A multi-year report of your own GitHub work, built by your coding agent.**
Ask for "my GitHub recap for the last 5 years" and get yearly statistics, charts, a narrative of what you built,
and a PDF. Your data stays on your machine; the agent you already use writes the narrative, so there are no extra
API keys.

![Overview page](docs/images/glance.png)

<p>
<img src="docs/images/year.png" width="48%" alt="A year page">
<img src="docs/images/timeline.png" width="48%" alt="Project timeline">
</p>

_Screenshots use synthetic data for a fictional developer. See [`examples/sample-report`](examples/sample-report)._

## What you get

- **Glimpse first:** contribution heatmap, commits per year, authored vs reviewed PRs, tech mix, project timeline, top repos.
- **One page per year:** key numbers, daily activity calendar, top repos, highlights.
- **Detail behind it:** per-year narrative, repository tables, notable PRs, review activity, repo glossary, methodology.
- **Formats:** PDF, self-contained HTML, Markdown.
- **Private and org work included** (your own `gh` login), with `--public-only` and `--redact` when you need them.
- **Refreshable:** re-run later and only changed repos are re-fetched.

## Install (Claude Code)

```
/plugin marketplace add shaurya-src/workrecap
/plugin install workrecap@workrecap
```

Or copy the skill manually: `cp -r skills/workrecap ~/.claude/skills/`.

Requirements: [`gh`](https://cli.github.com) logged in (`gh auth login`; for private repos the token needs the `repo`
scope), Python 3.9+, and optionally Chrome, Chromium or Edge for the PDF. No Python packages to install.

## Use

Just ask Claude:

> Make a report of my GitHub work for the last 5 years.

The skill asks everything it needs up front (period, private repos, narrative or stats only), shows a counts-only
plan, collects the data, and **asks you to confirm before it reads anything that goes to the model**. Then it writes
the narrative and renders the report into `./workrecap-data/report/`.

Other prompts: "refresh my GitHub report", "redact my private repos and rebuild", "show me a demo report".

Want to look before touching your account? `python3 skills/workrecap/scripts/workrecap.py demo` renders a report
from built-in synthetic data.

## Command line

```
python3 skills/workrecap/scripts/workrecap.py doctor
python3 skills/workrecap/scripts/workrecap.py collect --plan --years 5     # counts only
python3 skills/workrecap/scripts/workrecap.py collect --years 5 --background
python3 skills/workrecap/scripts/workrecap.py aggregate [--redact]
python3 skills/workrecap/scripts/workrecap.py render                       # statistics and charts, no narrative
python3 skills/workrecap/scripts/workrecap.py refresh                      # later: fetch only what changed
```

Without an agent you get the full statistical report; the agent adds the narrative.

## How it works

```
gh login -> collect -> raw/ -> aggregate -> stats.json + digest/ -> (agent writes narrative.json) -> render -> PDF / HTML / MD
```

Everything numeric is deterministic and testable. Only the prose depends on a model, and it is validated: every
highlight must cite repos or PRs that exist in your data, so invented projects are rejected.

## Privacy

Collection talks only to GitHub through `gh`. Aggregation and rendering are local. The one step where data reaches a
model is the narrative, when the agent reads `digest/` (repo names, commit headlines, PR titles, README excerpts).
The skill explains this and asks first; `--redact` replaces private repos with aliases and removes their text.
Details: [`skills/workrecap/references/privacy.md`](skills/workrecap/references/privacy.md). The data folder is git-ignored automatically.

## Limits

- Counts activity, not impact or quality. Please do not use it to rank people.
- Default-branch commits only; merge commits are included. Unmerged branches, deleted or inaccessible repos and
  commits under unlinked emails are not captured. Empty repos and repos blocked by SSO are listed as skipped.
- PDF needs a Chromium-family browser; HTML and Markdown always work.
- Tested with Claude Code. The skill follows the open Agent Skills format, but other agents are not yet verified.

## Development

```
python3 -m unittest discover -s tests -v
```

Tests run offline (a fake `gh`, synthetic data). See [CONTRIBUTING.md](CONTRIBUTING.md). Planned work lives on the
`docs/v2-plan` branch.

MIT licensed.
