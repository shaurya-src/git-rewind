# Changelog

## Unreleased

Security and privacy guardrails (design: `docs/v2/DESIGN-guardrails-highlights-profile.md`, "v2.1a").

### Changed behaviour (read this if you script the tool or follow the skill by hand)
- **Consent is enforced.** `narrative-template`, `narrative-check` and `render` (when a `narrative.json` exists) refuse to
  run until `consent --accept --level N` has recorded the user's choice for the current digest. Running `aggregate` again
  with different output voids it. `render --no-narrative` and `demo` need nothing.
- `privacy` now prints a plain-language **Data Flow Card**; the previous JSON is `privacy --json` (it gained fields).
- The digest no longer has a `note` field; every digest file has a `data_notice` instead.
- Free text is scrubbed before it enters `stats.json`, the digest or a report, and instruction-like items are replaced by a
  placeholder, so some blurbs, PR titles and README excerpts that used to appear are blank or redacted.
- `redaction_map.json` is written whenever aliases exist (with `--redact` or level 0) and removed when they do not; it maps
  real name to alias (the old documentation said the reverse).
- A non-empty folder that git-rewind did not create is refused as `--dir`; previously a `.gitignore` was written into it.
- Unexpected exceptions print only their type; set `GIT_REWIND_DEBUG=1` for a traceback.

### Added
- **Read-only guard** in the `gh` wrapper: only `gh api`, GET for REST, a single `query` for GraphQL (tokenized check, runs
  before any process starts).
- **Path confinement** for every write, `clean [--yes]` (deletes the data folder only if it has the `.git-rewind-data`
  marker), data directory `0700` and files `0600`, umask `077`.
- **Offline after collection**: browser flags that disable networking and name resolution, a Content-Security-Policy in the
  HTML, and tests for network imports and external URLs.
- **Scrubber and instruction filter** (`wr/scrub.py`) with per-category counts in `digest/privacy.json`; `narrative-check`
  rejects links, HTML, shell commands, instruction-like phrases and secrets in model output.
- **Data levels**: `aggregate --level 0|1|2` (default 2) limits both `stats.json` and `digest/`; level 3 is reserved.
  `aggregate --public-only` leaves private repos out without a new collection. Reports drop the description column and the
  notable-PR list when there is no text.
- `consent`, `share-check [--strict]`, the "Contains private repository names. Do not publish." banner, `collect --plan
  --no-owners`, and `harden --print` (experimental, print-only).
- `SECURITY.md` is now a threat model: guaranteed by the tool, enforced by the skill's instructions only, not covered.
- **Major work (Highlights).** `highlights detect | list | confirm | template | check | build` finds the biggest pieces of work
  (PR clusters across repos, large single PRs, new projects), sets release PRs aside as milestones, and adds a "Major work" section to
  the report. Detection is deterministic and offline; names and summaries are written by the agent and validated against the
  evidence (no unsupported numbers, no impact claims). Confirmation can be skipped with `--accept-all`. It follows the same rules
  as the rest of the tool: level 2 data only, `--redact` and `--public-only` honoured, titles scrubbed, consent required before
  anything an agent reads is written. See `references/highlights.md`.
- **`git-rewind-profile` (optional second skill).** Turns confirmed major work into resume bullets, LinkedIn text, portfolio cards,
  a GitHub profile README and self-review text. Reads only `highlights.json` and `stats.json`, writes only under
  `git-rewind-data/profile/`, no network. Statements are tagged `git` or `you`; numbers and outcomes may only come from the user's
  answers, asked at the end and skippable. Default name policy is generalised. `status | items | questions | impact | template |
  check | build | share-check | demo`. It installs on its own and shares no code with the core skill.
- Collected PR rows now include the branch name, commit count and labels.

### Fixed
- **Major work detection no longer joins unrelated repositories.** Found by running it on a real five-year history: a personal app
  was merged with PRs from an unrelated work repository, and a dotfiles repo with an unrelated tool, because generic words that happened to be rare linked
  them. PRs in different repositories now link only when the repositories are related, the titles clearly match, or the repositories
  share an organisation and the word is specific. Big clusters are split at long pauses and re-clustered, and plural and singular
  titles match.
- **New projects in your own repositories are found however many PRs they have** (previously a project with more than three PRs, such
  as a tool you built with many pull requests, was missed).
- **Fix-heavy clusters are recognised** wherever "fix" appears in the titles (and only when half the changed lines are fixes too), and
  maintenance items rank after features. A clear kind such as a migration is no longer mislabelled because its follow-ups say "fixes".
- **The profile skill's default name policy allows third-party public technology names** (for example the framework you build with);
  your own, your employer's and its private repositories' names are still blocked.

## 0.2.0

### Changed numbers (read this before comparing with a 0.1.x report)
- **Reviews are dated by when you reviewed**, not by when the PR was opened. A PR counts once per calendar year in which
  you reviewed it. Review days now count as active days and appear in the contribution calendar.
- Raw data gets a `schema_version` (now 2). Version 1 data still aggregates, with creation-date review dating and a notice;
  run `refresh` then `aggregate` to upgrade (`refresh --force` is only needed to re-fetch commits too).
- Bot and dependency-bump PRs are flagged. They stay in totals, are counted separately per year, and are excluded from
  notable pull requests and from the narrative digest.

### Added
- `compare --a 2024 --b 2025` (years or `YYYY..YYYY` ranges): deltas table from `stats.json` only, written to
  `report/compare-<a>-vs-<b>.md`.
- `narrative-template`, `references/narrative-example.json`, and validator messages that state the exact fix.
- `docs/compatibility.md` and an agent test harness (`tests/agent_matrix/run.py`) that records results to
  `docs/compat-results/`. Only Claude Code is marked tested.
- `AGENTS.md` (contributor notes, imported by `CLAUDE.md`) and a paste-in snippet for agents without skill support.
- Plugin icon (`.claude-plugin/icon.png`, generated by `tools/make_icon.py`) and a manual CI trigger.

### Changed
- `SKILL.md` no longer names any agent-specific tool; it asks questions through whatever mechanism the agent has or as a
  numbered list.

## 0.1.0
First public version: collect, aggregate, narrative with validation, and PDF, HTML and Markdown reports.
