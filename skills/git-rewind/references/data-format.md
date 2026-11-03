# Data layout

Default directory: `./git-rewind-data/` (contains its own `.gitignore` with `*`).

```
git-rewind-data/
  raw/                       output of `collect` (never leaves the machine)
    manifest.json            login, options, per-repo state, failures, counts
    repos.json               per-repo metadata: description, languages, README excerpt, visibility
    commits/<owner>__<repo>.jsonl   {oid,date,headline,additions,deletions,files,merge}
    prs.jsonl  reviews.jsonl  issues.jsonl   {repo,private,number,title,state,merged,created,closed,merged_at,url,body,...}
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
- **Contributions / active days:** commits + PRs opened + issues opened per UTC day.
- **PRs reviewed:** PRs by other authors that the user reviewed, dated by PR creation.
- **Own vs others:** a repo is "own" when its owner is the user's login, otherwise "other" (orgs and collaborations).
- **Bulk flag:** a repo-year with more than 20,000 changed lines where any one of these holds: 12 or fewer non-merge
  commits, over 2,500 lines per commit on average, or a single commit accounting for at least half of the lines.
