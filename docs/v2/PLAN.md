# git-rewind v2: plan

Status: planning only. Nothing here is implemented. This file lives on the `docs/v2-plan` branch so the intent for v2
is not lost while v1 stabilises. Written at the end of v1 implementation (2026-11-30).

## Where v1 ends (baseline)

- One skill, `skills/git-rewind/`, tested with **Claude Code** only. Standard-library Python 3.9+, uses the user's `gh` login.
- Pipeline: `collect` -> `aggregate` -> (agent writes `narrative.json`, validated) -> `render` (PDF, HTML, Markdown).
- Intake questions and a mandatory privacy gate happen before the agent reads any data.
- Refresh re-fetches only repos whose `pushed_at` changed. Redaction (`--redact`) and `--public-only` exist.
- Synthetic demo (`demo`) and offline tests (fake `gh`) exist. 28 tests at the time of writing.

## v2 goals, in priority order

### 1. Multi-agent and multi-model support (the original headline goal, deliberately deferred)
v1 was built and verified for Claude first. v2 makes "plug and play with any coding agent" true and *proven*.
- Test matrix with a pass/fail record per agent: Codex CLI, opencode, Gemini CLI, Cursor, plus any agent the owner can run.
  A README table distinguishes **tested** from **expected**; no claim without a recorded run.
- Install paths per agent: `npx skills add shaurya-src/git-rewind` (Vercel skills CLI), manual copy paths
  (`~/.codex/skills`, `~/.gemini/skills`, `~/.config/opencode/skills`, `.cursor/skills`), and `AGENTS.md` for agents without
  skill loading. Add a one-line `CLAUDE.md` import of `AGENTS.md` if needed.
- Codex plugin manifest (`.codex-plugin/plugin.json`); check whether a generated multi-format manifest is worth it.
- Remove Claude-specific wording in `SKILL.md` (question tool names, plugin commands) behind a small "how to ask the
  user" paragraph that works when no question tool exists (plain numbered questions).
- Model-quality guard: run the narrative step with a small/cheap model and a large one; compare validator pass rate.
  Tighten the schema or add few-shot examples in `references/` where weaker models fail.
- Decision to revisit: an **MCP server** wrapper. Only if a target agent cannot run shell commands; otherwise the CLI stays.

### 2. Resume and promotion packet export
- Per-year and per-project **impact bullets** (STAR-style optional), grouped by project, each citing evidence.
- Output: `packet.md` and a one-page PDF. Same evidence validation as the narrative (no invented claims).
- A "what to leave out" step (confidential projects) before anything is written.

### 3. Period comparison and goals
- `compare --a 2024 --b 2025`: deltas for commits, PRs merged, reviews, languages, repos, with the "activity is not impact" caveat.
- Optional rolling "last 90 days" mode and a lightweight monthly snapshot for people who want a recurring recap.

### 4. Better data fidelity
- Real **review dates** (review events, not PR creation date) via the reviews GraphQL connection; review comments count.
- Optional **PR size and cycle-time** metrics (time to first review, time to merge), median not mean.
- Commits on non-default branches that were merged via PRs (use PR commit lists) and squash-merge attribution checks.
- Detect and separate bot-authored and dependency-bump PRs.
- Smarter "bulk change" detection using file paths (lockfiles, vendored, generated) instead of line heuristics.
- Handle very large accounts: per-repo caps, resumable partial runs, rate-limit budget display.

### 5. Other sources (adapter interface)
- Local git repositories (no network) as a source; GitLab and Bitbucket adapters behind the same raw-data format.
- Keep the raw schema (`references/data-format.md`) as the contract; adapters only produce `raw/`.

### 6. Report quality
- Themes (light and dark), a compact one-page summary variant, an A4/Letter switch.
- Optional share card image (PNG) from the first page for people who want something postable.
- Accessibility pass on the PDF (tagged headings, alt text for charts).
- Localisation of labels (English first, structure ready for more).

### 7. Distribution and trust
- GitHub Release workflow with a tagged zip of `skills/git-rewind/`; changelog.
- Submission to the Claude Code plugin directory (needs an icon; the validator flagged `ICON_MISSING`) and other skill catalogs.
- Signed releases or checksums; a short threat model in `SECURITY.md` (what a malicious repo README could try via the digest).
- Optional GitHub Action that runs `collect`/`aggregate`/`render --no-narrative` on a schedule into a private repo.

## Explicit non-goals (carried over, still true)
- A hosted web app, accounts, or any server.
- Direct LLM API calls or API keys inside the tool (the agent is always the model).
- Team dashboards, rankings, or scoring people. Counts show activity, not impact or quality.
- Code-quality or "impact" scoring.

## Open questions for v2 kickoff
1. Which agents can the owner actually run for the test matrix, and who validates the ones they cannot?
2. Is resume export (goal 2) more valuable than multi-agent proof (goal 1) once v1 has real users? Order is a recommendation, not a decision.
3. Should compare/snapshot (goal 3) store history inside `git-rewind-data/` or stay stateless by diffing two `stats.json` files? Leaning stateless.
4. Is a plugin-directory submission wanted, and under which name/owner?
5. How much weaker-model support is acceptable before narrative quality drops below a useful floor?

## Known v1 limitations that feed v2
- Only Claude Code verified. `SKILL.md` assumes Claude Code's question tool and plugin commands.
- Review dates use PR creation date; active days exclude reviews.
- Tech mix uses each repo's GitHub-detected primary language, which misattributes monorepos.
- Bulk-change flag is heuristic (line counts, single dominant commit).
- No icon for the plugin listing; no release automation; CI is offline-only (no live GitHub test).
- Windows is untested (Chrome path detection exists; shell quoting in `--background` is untested there).

## Suggested v2 milestones
1. Agent matrix harness (script that runs the demo flow per agent and records results) and `AGENTS.md` fallback.
2. SKILL.md de-Claude-ification and weaker-model narrative hardening.
3. Review-event data fidelity (goal 4, first half) because it changes the numbers users see.
4. Resume packet export (goal 2).
5. Compare mode (goal 3) and release/distribution work (goal 7).
