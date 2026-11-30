# Data layout

Default directory: `./git-rewind-data/` (contains its own `.gitignore` with `*`).

```
git-rewind-data/           (mode 0700; files 0600)
  .git-rewind-data         marker the tool creates; `clean` deletes the folder only if it is there
  .gitignore               "*", so git never sees any of this
  raw/                       output of `collect` (never leaves the machine)
    manifest.json            schema_version, login, options, per-repo state, failures (with GitHub's own wording), counts
    repos.json               per-repo metadata: description, languages, README excerpt, visibility
    commits/<owner>__<repo>.jsonl   {oid,date,headline,additions,deletions,files,merge}
    prs.jsonl  issues.jsonl  {repo,private,number,title,state,merged,created,closed,merged_at,url,body,...}
                             PR rows also have author (login) and bot (see below)
    reviews.jsonl            one row per review event: the PR fields above plus reviewed_at, review_state
  stats.json                 everything the renderer needs (deterministic), limited by the data level
  digest/                    what an agent reads for the narrative, limited by the data level
    index.json               level, totals, repos to describe, allowed_evidence, data_notice
    <year>.json              headline numbers, top repos, sampled commit headlines and PR titles (level 2), data_notice
    privacy.json             what the digest exposes and what was scrubbed (shown by `privacy`), data_notice
  consent.json               written by `consent --accept`: level, choice, counts, timestamp, digest hash
  narrative.template.json    written by `narrative-template` (blanks and allowed evidence)
  narrative.json             written by the agent, validated by `narrative-check`
  redaction_map.json         with --redact or level 0: real repo name -> alias (local use only, never read by the agent)
  report/                    report.html, report.md, report.pdf, compare-*.md
  status.json, collect.log   background collection progress
```

## Data levels and what each file contains
`aggregate --level N` (default 2) writes `meta.level` into `stats.json` and `level` into `digest/index.json` and
`digest/privacy.json`. Fields that need a higher level than the one chosen are empty or absent (never filled and hidden).

| Field | L0 | L1 | L2 |
|---|---|---|---|
| repo names (`repos` keys, `years.*.repos[].name`, `review_repos`) | `repo-NN` aliases for every repo | real names (`private-repo-NN` for private ones with `--redact`) | same |
| `repos.*.language`, `repos.*.years`, `repos.*.first/last`, `years.*.repos[].first/last`, `timeline.rows` | `""` / `[]` | present | present |
| `repos.*.blurb`, `years.*.notable_prs` | `""` / `[]` | `""` / `[]` | present, scrubbed |
| digest `top_repos[].commit_headlines`, `sample_pr_titles`, `describe_repos[].github_description` and `readme_excerpt` | absent | absent | present, scrubbed |
| digest `describe_repos`, `top_repos[].active` and `language` | absent | present | present |
| `allowed_evidence.prs` | `[]` | `[]` | PR ids with titles |
| `meta.orgs_filter`, `meta.excluded` | hidden (`meta.filters_hidden`) | shown | shown (hidden with `--redact`) |

Aggregate numbers (totals, per-year counts, calendars, language mix by commits) are present at every level. `--public-only`
removes private repos and all their activity before anything is computed; `meta.public_only` is then true.

Other `stats.json -> meta` fields added with the guardrails: `level`, `private_names_visible` (true when a private
repo's real name appears; the report then carries the banner), `filters_hidden`.

`digest/privacy.json` has: `level`, `level_description`, `redacted`, `public_only`, `private_repos_total`,
`public_repos_total`, `private_repo_names_visible_in_digest`, `repo_names_in_digest` and `free_text_items_in_digest`
(each `{public, private}`), `owners` (only organisations whose names the digest shows), `deep_dive` (`off`),
`scrubbing` (below) and `data_notice`. `scrubbing` holds counts only: `items_checked`, `secrets_redacted` (per category:
github_token, aws_key, slack_token, google_api_key, stripe_key, private_key, jwt, url_credentials, secret_assignment,
email, ipv4, high_entropy), `secrets_redacted_total`, `filtered_instruction_like`, `filtered_reasons`,
`invisible_characters_removed_in_items`, `markup_flattened_in_items`. Each count is per distinct string.

`consent.json`: `version`, `accepted_at`, `tool_version`, `level`, `choice`
(`continue|redact|public-only|stats-only`), `digest_sha256` (over the names and bytes of every file in `digest/`),
`redacted`, `public_only`, `counts`, and `synthetic_demo_data` for the demo.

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
