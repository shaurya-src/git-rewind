# git-rewind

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

## What is new in 0.2.0
- Reviews are dated by **when you reviewed**, and count toward active days; bot and dependency-bump PRs are flagged and
  kept out of the narrative. These change some numbers compared with 0.1.x ([changelog](CHANGELOG.md)).
- `compare --a 2024 --b 2025`: a deltas table between two years (or ranges) from `stats.json`.
- An agent-neutral skill, a narrative template and example for weaker models, and a
  [compatibility table](docs/compatibility.md) with a harness to test other agents.

## What you get

- **Glimpse first:** contribution heatmap, commits per year, authored vs reviewed PRs, tech mix, project timeline, top repos.
- **One page per year:** key numbers, daily activity calendar, top repos, highlights.
- **Detail behind it:** per-year narrative, repository tables, notable PRs, review activity, repo glossary, methodology.
- **Formats:** PDF, self-contained HTML, Markdown.
- **Private and org work included** (your own `gh` login), with `--public-only` and `--redact` when you need them.
- **Major work (optional):** detects the biggest pieces of work (feature clusters across repos, migrations, new projects) with evidence, lets you confirm or edit them, and adds them to the report. It shows scope and effort, never impact.
- **Refreshable:** re-run later and only changed repos are re-fetched.
- **Resume, LinkedIn and portfolio text (optional, separate skill):** [`git-rewind-profile`](#resume-linkedin-and-portfolio-text-optional) turns the confirmed major work into text, with impact only from your own answers.

## Install (Claude Code)

```
/plugin marketplace add shaurya-src/git-rewind
/plugin install git-rewind@git-rewind
```

Or copy the skill manually: `cp -r skills/git-rewind ~/.claude/skills/`. Other agents: see
[`docs/compatibility.md`](docs/compatibility.md) for install paths and what has actually been tested.

Requirements: [`gh`](https://cli.github.com) logged in (`gh auth login`; for private repos the token needs the `repo`
scope), Python 3.9+, and optionally Chrome, Chromium or Edge for the PDF. No Python packages to install.

## Use

Just ask Claude:

> Make a report of my GitHub work for the last 5 years.

The skill asks everything it needs up front (period, private repos, narrative or stats only), shows a counts-only
plan, collects the data, and shows a **Data Flow Card** (what the model would read, public vs private) and
**asks you to choose before it reads anything that goes to the model**. Then it writes the narrative and renders the
report into `./git-rewind-data/report/`.

Other prompts: "refresh my GitHub report", "redact my private repos and rebuild", "show me a demo report".

Want to look before touching your account? `python3 skills/git-rewind/scripts/rewind.py demo` renders a report
from built-in synthetic data.

## Resume, LinkedIn and portfolio text (optional)

`git-rewind-profile` is a second skill, installed and used separately; the report never depends on it. Ask for example
"turn my major work into resume bullets and a LinkedIn About". It reads only `git-rewind-data/highlights.json` and
`stats.json` (so run the report and its **Major work** step first), writes only under `git-rewind-data/profile/`, collects nothing
and uses no network.

- **You choose:** targets (resume bullets, LinkedIn, portfolio cards, GitHub profile README, self-review), tone and length,
  which items, and the name policy. The default is **generalised** ("a payments integration for a banking partner"): real private
  repository, organisation and project names appear only if you explicitly ask and confirm.
- **Git shows scope and effort, never impact.** Every statement is tagged `git` (supported by the item's evidence) or `you`
  (from your answers). Numbers and outcomes can only come from `you`; `check` rejects any that do not. Impact questions are
  asked **at the end**, per item, and every one can be skipped.
- **Still needs your review.** The checks are pattern based. Read the text for confidentiality and accuracy before posting it.

```
python3 skills/git-rewind-profile/scripts/profile.py demo     # a fully synthetic example, no data of yours
python3 skills/git-rewind-profile/scripts/profile.py status | items | questions | impact | template | check | build | share-check
```
Install: with the plugin both skills come together; to use it on its own copy `skills/git-rewind-profile` (see
[`docs/compatibility.md`](docs/compatibility.md)). It needs only Python 3.9+. Example output:
[`examples/sample-profile`](examples/sample-profile) (fictional). Details: [`skills/git-rewind-profile/references/`](skills/git-rewind-profile/references).

## Command line

```
python3 skills/git-rewind/scripts/rewind.py doctor
python3 skills/git-rewind/scripts/rewind.py collect --plan --years 5     # counts only
python3 skills/git-rewind/scripts/rewind.py collect --years 5 --background
python3 skills/git-rewind/scripts/rewind.py aggregate [--level 0|1|2] [--redact] [--public-only]
python3 skills/git-rewind/scripts/rewind.py privacy                      # the Data Flow Card (--json for the raw summary)
python3 skills/git-rewind/scripts/rewind.py consent --accept --level 2   # record your choice; narrative steps need it
python3 skills/git-rewind/scripts/rewind.py render                       # statistics and charts, no narrative
python3 skills/git-rewind/scripts/rewind.py refresh                      # later: fetch only what changed
python3 skills/git-rewind/scripts/rewind.py narrative-template           # blanks and allowed evidence for the narrative
python3 skills/git-rewind/scripts/rewind.py compare --a 2024 --b 2025    # deltas; years or YYYY..YYYY ranges
python3 skills/git-rewind/scripts/rewind.py share-check [--strict]       # before sharing a report
python3 skills/git-rewind/scripts/rewind.py clean --yes                  # delete the data folder
python3 skills/git-rewind/scripts/rewind.py harden --print               # experimental extra settings (prints only)
```

Without an agent you get the full statistical report; the agent adds the narrative.

## How it works

```
gh login -> collect -> raw/ -> aggregate -> stats.json + digest/ -> (agent writes narrative.json) -> render -> PDF / HTML / MD
```

Everything numeric is deterministic and testable. Only the prose depends on a model, and it is validated: every
highlight must cite repos or PRs that exist in your data, so invented projects are rejected.

## Security and privacy

Short version: collection talks only to GitHub, read-only, through your own `gh` login; everything after that is local;
the only step where data reaches a model is the narrative, and you decide what that step may see.

- **Read-only toward GitHub.** Only `gh api` runs; REST calls are GET and GraphQL must be a single query (checked by a
  tokenizer before any process starts). For the strictest setup use a fine-grained read-only token (`GH_TOKEN`).
- **Offline after collection.** `aggregate`, `render` and `share-check` have no network code (a test checks), the PDF
  browser runs with networking off, and the HTML carries a Content-Security-Policy that allows nothing external.
- **You choose what the model sees.** `aggregate --level 0|1|2` limits what is written to `stats.json` and `digest/`
  (numbers only; plus names and dates; plus scrubbed commit headlines, PR titles and README excerpts). `--redact` and
  `--public-only` work at every level. `privacy` shows a Data Flow Card, and `consent` records your choice; the narrative
  steps refuse to run without it, or if the digest changed afterwards.
- **Cleaned text.** Secrets, emails and IP addresses become `[redacted]`; invisible characters and markup are removed;
  text that tries to instruct an agent is dropped, and the narrative validator rejects links, markup and commands.
- **Local files are private.** Everything stays in one folder (`0700`, files `0600`, git-ignored), writes are confined to
  it, and `clean --yes` removes it.
- **Before you share.** Reports that show private repo names carry a banner; `share-check` scans for private names,
  emails, local paths and secrets and fails for reports meant to be public.
- **Honest limits.** An agent with file access can read what you can read, and instructions are not enforcement. The
  optional [hardened mode](docs/v2/hardened-mode.md) (`harden --print`, experimental) adds an enforced layer, not a guarantee.

Read [SECURITY.md](SECURITY.md) for exactly what is guaranteed by the tool, what is enforced only by the skill's
instructions, and what is not covered. Details: [`skills/git-rewind/references/privacy.md`](skills/git-rewind/references/privacy.md).

The optional profile skill has its own note: [`skills/git-rewind-profile/references/privacy.md`](skills/git-rewind-profile/references/privacy.md).

## Limits

- Counts activity, not impact or quality. Please do not use it to rank people.
- Default-branch commits only; merge commits are included. Unmerged branches, deleted or inaccessible repos and
  commits under unlinked emails are not captured. Empty repos and repos blocked by SSO are listed as skipped.
- PDF needs a Chromium-family browser; HTML and Markdown always work.
- Tested with Claude Code only. The skill follows the open Agent Skills format and is written without agent-specific
  tool names, but other agents are not yet verified; see [`docs/compatibility.md`](docs/compatibility.md).
- Reviews are dated by review time, but a PR you reviewed more than 50 times counts only its first 50 reviews.

## Development

```
python3 -m unittest discover -s tests -v
```

Tests run offline (a fake `gh`, synthetic data). See [CONTRIBUTING.md](CONTRIBUTING.md) and [AGENTS.md](AGENTS.md).
To try another agent on the synthetic demo data, see [`tests/agent_matrix/`](tests/agent_matrix/README.md). Planned work
lives on the `docs/v2-plan` branch.

MIT licensed.
