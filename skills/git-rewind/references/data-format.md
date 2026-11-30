# Data layout

Default directory: `./git-rewind-data/` (contains its own `.gitignore` with `*`).

```
git-rewind-data/
  raw/                       output of `collect` (never leaves the machine)
    manifest.json            schema_version, login, options, per-repo state, failures, counts
    repos.json               per-repo metadata: description, languages, README excerpt, visibility
    commits/<owner>__<repo>.jsonl   {oid,date,headline,additions,deletions,files,merge}
    prs.jsonl  issues.jsonl  {repo,private,number,title,state,merged,created,closed,merged_at,url,body,...}
                             PR rows also have author (login) and bot (see below)
    reviews.jsonl            one row per review event: the PR fields above plus reviewed_at, review_state
  stats.json                 everything the renderer needs (deterministic)
  digest/                    what an agent reads for the narrative
    index.json               totals, repos to describe, allowed_evidence
    <year>.json              headline numbers, top repos, sampled commit headlines and PR titles
    privacy.json             what the digest exposes (shown by `privacy`)
  narrative.json             written by the agent, validated by `narrative-check`
  redaction_map.json         only with --redact: alias -> real repo (local use only, never read by the agent)
  report/                    report.html, report.md, report.pdf
  status.json, collect.log   background collection progress
```

## Definitions
- **Commits:** authored by the authenticated user (or matching `--email`) on each repository's default branch.
  `merge` is true for commits with more than one parent.
- **Contributions / active days:** commits + PRs opened + issues opened + PRs reviewed, per UTC day (a PR reviewed
  several times on one day counts once for that day).
- **PRs reviewed:** PRs by other authors that the user reviewed. `reviews.jsonl` has one row per review event, dated
  by `reviewed_at` (the real review time from GitHub's review contributions); `created` is still the PR's creation
  date. In `stats.json` a PR counts once per calendar year in which it was reviewed, by review date. Reviews on your
  own PRs are dropped. Why not search `reviewed-by:`? It returns PRs but not when you reviewed them.
- **Bot and dependency-bump PRs:** the `bot` flag is true when the PR author is a bot account (GraphQL type `Bot`,
  a `[bot]` login, or a known bot such as dependabot or renovate) or the title looks like an automated dependency
  update (`Bump x from a to b`, `chore(deps): ...`, `Update dependency ...`). They still count in every total, are
  also reported separately (`bot_prs`, `bot_reviews` per year and in `totals`), and are left out of notable PRs and
  the narrative digest. Decision: they stay in the totals because they are real work and review load, but they are
  never offered to the narrative as achievements.
- **Raw schema version:** `manifest.json` has `schema_version` (2 for 0.2.0). Version 1 data (no field) has no
  `reviewed_at`, `author` or `bot`: `aggregate` still reads it, dates reviews by PR creation, does not add review days
  to active days, detects bots from titles only and prints a notice. `refresh` re-fetches PRs and reviews and
  upgrades the data; `refresh --force` also re-fetches every repository's commits (not needed for this change).
- **Own vs others:** a repo is "own" when its owner is the user's login, otherwise "other" (orgs and collaborations).
- **Bulk flag:** a repo-year with more than 20,000 changed lines where any one of these holds: 12 or fewer non-merge
  commits, over 2,500 lines per commit on average, or a single commit accounting for at least half of the lines.
