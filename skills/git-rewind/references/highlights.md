# Major work ("Highlights")

Finds the biggest pieces of work in the collected data and lists them with evidence. It reports **scope and effort
signals** (PRs, repos, files, lines, duration, releases), never value or impact. Names and descriptions are written by the
agent from that evidence; impact can only come from the user and does not belong in this report.

## What the detector does (deterministic, offline, no model)
- **Sources of work items:** clusters of merged PRs about the same topic (shared rare words in titles or branch names within
  75 days; plural and singular forms match; a word used by only 3 to 6 PRs in a burst of under 45 days also groups them); single
  large PRs (1,500+ lines across 8+ files, or a feature-tagged PR with 500+ lines across 5+ files); and **new projects** (a
  repository created in the window with sustained own commits, which absorbs the PRs inside it).
- **Across repositories** PRs link only when the repositories are related (same owner and a shared meaningful word in their
  names, such as a product prefix), or the titles clearly say the same thing (two or more shared words and high similarity), or
  both repositories belong to one shared organisation and the shared word is specific (used by at most four PRs). A single rare
  word is not enough on its own, since generic words are rare by accident, and your own repositories are treated as
  independent projects.
- **Big clusters** (more than 12 PRs) are split at pauses of more than four weeks and then re-clustered on direct similarity, so
  a long run of loosely related PRs becomes several items instead of one.
- **New projects** in your own repositories count however many PRs they have (all of them belong to the project); in shared
  repositories only repositories with at most three of your PRs count, because a busy shared repository is a set of features,
  which are detected on their own.
- **Milestones, not items:** release and bundle PRs (`Dev to Master`, `base branch`, `v2.5 [PROD]`, `Release ...`, `Bump ...`)
  are set aside. Their count shows as "in N releases" on the items they shipped.
- **Kinds:** feature, migration, infrastructure, tooling, learning, greenfield (new project), maintenance. A clear kind
  (migration, infrastructure, tooling, learning) wins; otherwise a cluster is maintenance when half or more of its titles are
  fixes (the word anywhere in the title) and half of its changed lines are in those PRs. Maintenance items rank after features
  within a year, so the list is not led by fixes; learning items are ranked lower.
- **Flags:** `bulk_or_data` (many lines, few files: probably generated or data), `needed_followup_fixes` (a same-topic fix PR
  within 14 days), `learning`.
- **Score:** size, changed files, repos touched, PR count, duration and releases, with penalties for bulk, maintenance and
  learning. The parts are stored in `score_parts`.

## Same rules as the rest of the tool
- **Data level:** needs level 2 (PR titles). `highlights detect` refuses at levels 0 and 1.
- **`--redact` and `--public-only`:** honoured. Redacted private repos appear under their aliases with no titles (size-based
  detection only); with public-only, private work is not considered at all. Item ids are derived from the aliased names.
- **Scrubbing:** every PR title, branch word and label passes through the same scrubber as the digest. Secrets and emails are
  redacted; instruction-like titles are dropped, not shown.
- **Consent:** `list`, `confirm`, `template`, `check` and `build` refuse without a valid consent record, and `render` refuses
  model-written text without it. `digest/highlights.json` is not part of the consent hash: it only repeats level-2 text the
  Data Flow Card already counted, and writing it requires consent.
- **Staleness:** candidates, confirmed items and `highlights.json` remember the level, redaction and public-only settings they were
  built for. After a new `aggregate` with other settings they are refused and not rendered; run `highlights detect` again.

## Workflow
1. `highlights detect` writes `highlights/candidates.json` (prints counts only).
2. `highlights list` shows the ranked candidates for the user to review (it prints PR titles).
3. `highlights confirm --accept-all` keeps the top ones (`--top N`, default 8 per year). Or choose: `--keep ID...`, `--drop ID...`,
   `--merge A,B` (repeatable), `--rename ID=NAME` (repeatable). It also writes `digest/highlights.json`, the evidence the agent reads.
4. `highlights template` writes `highlights/described.template.json`; the agent fills it into `highlights/described.json`.
5. `highlights check` validates it; `highlights build` writes `highlights.json`; `render` adds the Major work section.
   `render --no-narrative` keeps the detected items but drops all model-written text.

## described.json
```json
{"version": 1,
 "items": {"w-2024-ab12cd": {"name": "Short name, max 80 characters",
                              "summary": "What it is, from the evidence only. Max 400 characters.",
                              "your_role": "Optional. Max 200 characters.",
                              "evidence": ["owner/repo", "owner/repo#123"]}}}
```
The validator rejects: evidence that is not part of the item; **numbers that are not in the evidence** (counts, dates, PR numbers
and numbers in the titles are allowed); impact language (percentages, money, users, customers, revenue, latency...); URLs,
markup, shell fragments and instruction-like text; missing names or summaries.

## Limits
- Detection is only as good as the PR titles. Terse titles ("fix stuff") and squash-only histories find less; direct-to-main
  personal work is only found as new projects. It looks at titles, sizes and dates, not at what the code does, so depth comes
  from you adding context. It was tuned on one account and is not proven to generalise.
- Only merged PRs by the user are used; your commits inside those PRs are not attributed separately.
- The ranking is a starting point. Always let the user confirm, edit or drop items.
