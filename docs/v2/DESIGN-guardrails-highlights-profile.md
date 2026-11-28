# Design: Highlights, an optional profile skill, and the security model

Status: design approved by the owner on 2026-11-30 (hardened-mode delivery decided: approach A). v2.1a (guardrails, section 8 step 1) is
implemented on branch `v2.1a/guardrails`; section 12 records where the build differs from this text. Highlights and the profile skill are not built.
Generic on purpose: no private examples. Build order is in section 8.

## 1. Decisions already made by the owner
1. The **report that is shared stays accurate**: only what git and GitHub data support. No inferred impact.
2. **Resume, LinkedIn and portfolio content is a separate, optional skill**, never the default.
3. The user stays **in control**: what to produce, how much to customise, what the model may see.
4. **Impact questions come at the end**, only inside the optional skill.
5. **Deep dive is configurable.** (My call: **off by default**, see 4.4.)
6. **Read-only and privacy are non-negotiable:** nothing leaks, nothing is written to GitHub or to the user's repos.

## 2. Product structure

```
git-rewind (core skill)                         git-rewind-profile (optional skill, working name)
  collect -> aggregate -> [detect Major Work]     reads: highlights.json + stats.json (never raw/)
  -> agent narrative + work-item descriptions     asks: targets, tone, name policy, then impact questions
  -> render PDF/HTML/MD  (git-accurate only)      writes: profile/ (resume bullets, LinkedIn text, portfolio cards)
  -> share-check                                  checks: provenance (git evidence vs user-provided), share-check
```

- **Core report** gains a "Major work" section: detected work items with a name, a plain description and **evidence**
  (repos, PRs, dates, files, lines, your commit share). Labelled "scope and effort signals, not value". No outcomes.
- **Profile skill** is installed and invoked separately. It never collects anything; it only reads the core outputs.

## 3. User-controlled workflow (core skill)

One intake, then stages that can each be skipped. Defaults in `git-rewind.config.json`; flags override; the skill asks
only for what is not already configured.

| Stage | User chooses | Default |
|---|---|---|
| Period | 1y / 3y / 5y / custom | 5y |
| Private work | include / redact / public only | include, after the gate |
| **Output depth** | (a) statistics only (no model reads data) / (b) + narrative / (c) + major work | (c) |
| **Deep dive** | off / on for top N items | **off** |
| Formats | PDF, HTML, MD | all |

Then: plan (counts only) -> collect -> aggregate -> **Data Flow Card (gate)** -> detect candidates -> **user confirms the
candidate list** (keep / drop / merge / rename) -> agent describes -> validate -> render -> share-check.

The candidate confirmation step is cheap and does double duty: it fixes detector mistakes and is our accuracy signal.

## 4. Privacy model

### 4.1 Data levels (enforced by what the tool writes, not just by instruction)
| Level | What the model can see | Written only if chosen |
|---|---|---|
| L0 | Aggregate numbers, no names | always |
| L1 | + repo names, languages, dates | default for narrative |
| L2 | + commit headlines, PR titles, README excerpts | default for narrative |
| L3 | + PR bodies, branch names, file-path samples (**deep dive**, top N items only) | opt-in |
| L4 | Diffs and source code | **never**; out of scope |

`aggregate --level N` produces a digest **and a `stats.json`** containing nothing above level N (for example, repo blurbs derived
from READMEs and descriptions exist only at L2). This matters because an agent may legitimately read `stats.json` later
(validation and rendering need it). A test asserts no higher-level fields exist.
`--redact` and `--public-only` apply at every level (aliases for private repos; paths, titles and branches dropped).

### 4.2 The Data Flow Card (the gate, in plain language)
Shown before anything is read by the model, generated from the real digest:
```
What the model will read                      Public     Private
Repo names                                       12          31
Commit headlines / PR titles / README text      410         890
Deep dive (PR bodies, file paths)             off (or: top 5 items)
Never read: your source code, diffs, tokens, emails, raw/ data

This text goes to the provider behind this agent. Choose:
  1) Continue   2) Redact private repos   3) Public only   4) Statistics only (model reads nothing)
```
The choice is written to `consent.json` (level, counts, timestamp, digest hash). Later steps refuse to run if the
digest changed since consent.

### 4.3 What is guaranteed versus what is only enforced by instruction
Honest limit: an agent with file access can read any file the user can. The tool cannot stop an agent that ignores its
instructions. So the model is layered:
- **Guaranteed by the tool:** read-only API use, no network after collection, level-limited digests, scrubbing,
  local file permissions, `share-check`.
- **Enforced by the skill (instruction):** order of steps, never reading `raw/` or `stats.json` before consent.
- **Hardened mode (optional, real enforcement in Claude Code):** a documented settings snippet that denies reads of the
  data folder until the digest exists and blocks network tools during the narrative step. To be verified when built.

### 4.4 Why deep dive is off by default
It widens exposure (PR bodies and file paths often name internal systems) and the core report is complete without it.
It is offered at intake with the card above and limited to the top N items (default 5). One switch turns it on.

## 5. Security requirements (acceptance criteria)

**Read-only**
- R1 Runtime guard in `ghapi`: only REST `GET` and GraphQL documents that are a single `query`; anything with
  `mutation`, `subscription` or a non-GET method raises before running. Tests include attempts to bypass it.
- R2 Only the `api` subcommand of `gh` is ever executed (allow-list), plus read-only `auth status` in `doctor`.
- R3 The tool never runs `git` against the user's repositories. (A later opt-in survival mode uses its own partial
  clones inside the data folder with read-only commands.)
- R4 Writes are confined to the data folder and the report folder; a path-confinement check refuses anything else,
  including symlink escapes. Deletion only inside the data folder (`clean` command, explicit path confirmation).
- R5 Docs recommend a **fine-grained, read-only token** via `GH_TOKEN` as the strictest setup, and `doctor` warns that a
  classic `repo` scope is write-capable even though the tool never writes. (Compatibility of every query with
  fine-grained tokens is untested and must be verified before we claim it.)

**Offline after collection**
- R6 `aggregate`, `detect`, `render` and `share-check` make no network calls; a test imports-scans the package for
  network modules.
- R7 PDF generation: headless browser with a throwaway profile, `--disable-background-networking`,
  `--host-resolver-rules="MAP * ~NOTFOUND"`, plus a Content-Security-Policy meta tag in the HTML
  (`default-src 'none'; style-src 'unsafe-inline'; img-src data:`); a test fails on any external URL in the output.

**Leak prevention**
- P1 **Scrubber** for every string that enters a digest, highlights file or report: API keys and tokens (GitHub,
  AWS, Slack, JWT-like, private-key blocks, high-entropy strings), emails, IP addresses, URLs with credentials.
  Replaced by `[redacted]`; counts shown at the gate. Tested with obviously fake secrets.
- P2 **Prompt-injection hardening:** digest text is sanitised (control, zero-width and bidi characters removed,
  markup flattened, lengths capped), delivered in JSON with an explicit "data, not instructions" field, and
  instruction-like strings ("ignore previous", "run", "curl", "export") cause the item to be filtered and counted.
  The narrative validator rejects URLs, shell fragments and HTML in model output. The skill states it as a hard rule.
- P3 **Data at rest:** data folder `0700`, files `0600`, `.gitignore *`, refusal to write into a folder tracked by git
  without the ignore rule. `clean` removes everything the tool wrote.
- P4 **`share-check`:** scans reports and profile outputs for private repo and org names, emails, local paths and
  secret patterns; exits non-zero if the report is meant to be shareable (public-only or redacted) and anything is found.
- P5 **Visible labelling:** unredacted reports that contain private names carry a banner and PDF metadata:
  "Contains private repository names. Do not publish."
- P6 No telemetry. Logs and error messages never contain repo names or text. Failure lists stay in the local manifest.
- P7 `plan` can hide owner names (`--no-owners`), because org names can be sensitive too.

**Process:** every guardrail has a unit test; a `SECURITY.md` threat model lists what is guaranteed and what is not.

## 6. Major-work detection (core)
Deterministic, from raw data already collected plus a few cheap fields (`headRefName`, commit count, label names,
`closingIssuesReferences`).
- **Sources:** PR clusters (rare shared title words within 75 days, across repos), large single PRs, branch-prefix
  groups, greenfield repos (new repo with sustained own commits).
- **Milestones, not items:** release and bundle PRs (broader patterns than the prototype: `v2.5 [PROD]`, `Dev to Master`,
  `Prod`, `base branch`) become shipping events attached to items.
- **Kinds:** feature, migration, infrastructure, tooling, learning, greenfield, maintenance (by keywords, file-path
  categories and size). Maintenance and "fix"-led titles are down-weighted; learning/training assignments are tagged.
- **Score parts** (shown to the user): size (bulk-corrected), changed files, code share, repos touched, PR count,
  duration, shipped-in-release count; flags: needed follow-up fixes, reverted.
- **Schema `highlights.json`:** `items[{id, year, kind, name, summary, evidence{prs, repos, dates, files, lines,
  your_commit_share}, score, score_parts, flags, user_edits}]`. Names and summaries come from the agent but must cite
  evidence ids; the validator rejects unknown ids, outcomes and numbers not present in the evidence.
- **Deep dive (opt-in):** for the top N confirmed items only, fetch PR bodies, file-path samples and diff stats.

## 7. Optional profile skill (working name `git-rewind-profile`)
1. **Inputs:** confirmed `highlights.json` and `stats.json`. It reads no raw data and collects nothing.
2. **Questions up front (control):** targets (resume bullets, LinkedIn About and experience, portfolio project cards,
   GitHub profile README, self-review), tone and length, **name policy** (public names only / generalised / real names),
   which items to include.
3. **Impact questions at the end,** per selected item, skippable, chosen by item kind (feature: who used it and how
   many; migration: what got faster, cheaper or safer; infrastructure: reliability; project: outcomes).
4. **Provenance rule:** every statement is tagged `git` (from evidence) or `you` (user-provided). Numbers and outcomes
   may only come from `you`. `profile-check` fails on any number or outcome without provenance.
5. **Name policy default: generalised** ("a payments integration for a banking partner"), real private names only on
   explicit request. `share-check` runs on the output.
6. **Outputs:** Markdown and plain text for pasting; optionally JSON Resume. Not part of the PDF report.

## 8. Phasing (start after the v2/dev agent finishes, to avoid conflicts in `ghapi`, `collect`, `aggregate`, `cli`, `SKILL.md`)
1. **v2.1a Guardrails:** R1 to R7, P1 to P7, levels, consent, Data Flow Card, hardened-mode snippet, threat model. Benefits
   the core product regardless of Highlights.
2. **v2.1b Major work:** detector, candidate confirmation, descriptions, report section, deep-dive option.
3. **v2.1c Profile skill.**

## 9. Accuracy plan for detection
1. Owner verifies the prototype top-8 per year (done in conversation) and lists missing items: recall@8 and false positives.
2. Fix known prototype gaps: release patterns, training assignments, fix-led titles, generic cluster names.
3. Re-measure; keep a synthetic golden set in the repo for regression tests (never real data).
4. Later: try public accounts with other habits (squash-only, conventional commits, direct-to-main).

## 10. Decisions and open questions
Decided (owner, 2026-11-30):
- Detection from git data is a good starting point but shallow; the optional profile skill lets users add depth. Accepted for now.
- Optional skill name: **`git-rewind-profile`** (covers resume, LinkedIn and portfolio text; owner delegated the call).
- Candidate confirmation is **skippable with "accept all"** (default prompt shows the list; one reply accepts everything).
- Deep dive default **off**; guardrails, levels and Data Flow Card as written above.

- **Hardened mode ships as approach A:** documentation plus a print-only `harden` command that never writes or reads any
  settings file (details in section 11 and `hardened-mode.md`). A command that edits settings is explicitly out of scope
  until the behaviour has been verified.

Open:
1. JSON Resume export: first profile release or later?

## 11. Hardened mode (Claude Code): approach A, print-only
Goal: turn "the skill asks the agent not to" into enforced settings. Findings from the Claude Code docs:
- Permission `deny` rules (`Read(./git-rewind-data/raw/**)`, `WebFetch`, `WebSearch`) block those *tool* uses in every mode.
  Read denies also cover recognised file commands (`cat`, `head`, ...), but **not** commands that read without naming files
  (`grep -r`, a Python one-liner). They are a speed bump for the agent, not a wall.
- The **sandbox** (`/sandbox`) is the real OS-level wall for Bash and child processes: it can limit network egress to a list
  of domains. That is the control that matters against exfiltration after a prompt injection.
- Conflict: the sandbox also turns Read denies into OS-level `denyRead`, which would block **our own Python tool** from reading
  `raw/`. So filesystem denies and the sandbox cannot simply be combined for the data folder.
- Two-phase need: `collect` needs `api.github.com`; the narrative step needs no network. Settings are static per session, so the
  clean setup is two profiles (collect, narrate) or a documented restart between them.
- Even an allowed `api.github.com` leaves a path for a misled agent to write data to GitHub using the user's own login (for
  example a gist). Deny rules for write-capable `gh` subcommands help but cannot be exhaustive.
Conclusion: valuable, but it needs to be verified experimentally before we promise anything, and it must never be sold as
airtight.


### Decision and scope (approach A)
- **Documentation:** `docs/hardened-mode.md` explains the threat, what each control does and does not stop, and gives
  copy-paste settings per phase.
- **Command:** `rewind.py harden --print [--phase collect|narrate]` prints the settings JSON plus a short explanation and
  removal steps. It writes nothing, reads no settings files, and needs no network. Tested for valid JSON and for making
  no filesystem writes.
- **Phases** (because only collection needs the network and only collection/aggregation need `raw/`):
  1. *collect* (and aggregate): network limited to `api.github.com`; `raw/` readable by the tool.
  2. *narrate* (and validate, render): no network; the agent's reads of `raw/` and `redaction_map.json` denied.
     `stats.json` must stay readable (the validator and renderer need it), which is why it is level-limited (section 4.1).
- **Verify before we call it recommended** (experiments in a scratch project, results recorded in the docs):
  Read deny blocks the Read tool; `grep -r` is closed only by the sandbox; the sandbox blocks `curl` to other hosts yet
  lets `gh api` reach GitHub (credential-store access under the sandbox is a known doubt); the Python tool still works
  inside the sandbox; headless Chrome for the PDF may need to run outside it. Until then the guide says "experimental".

## 12. v2.1a build notes and deviations
This design stays the spec. Where the implementation does something different, or something extra, it is recorded here.

Deviations (closest correct thing, with the reason):
1. **`aggregate --public-only` was added.** The gate's choice 3 ("public only") has to work after collection without a new
   `collect --public-only`, so aggregate can now drop private repos and all their activity before computing anything.
2. **`narrative-template` also needs consent**, not only `narrative-check` and `render`. It writes the allowed-evidence lists
   (repo names, PR ids) that an agent reads, so leaving it open would bypass the gate.
3. **Level 0 is stricter than the table suggests.** "Aggregate numbers, no names" is built as: every repo aliased (`repo-NN`),
   and also no per-repo language, dates or timeline rows, and no organisation or exclude-pattern names. Level 1 has no PR
   evidence ids either (they would be ids without titles), so narratives at level 1 and 0 cite repos only.
4. **R2:** `auth status` is not allowed because `doctor` does not need it (it uses `gh api user`). Only `gh api` can run.
5. **R5 is documentation only.** The docs recommend a fine-grained read-only token and say its compatibility with every
   query is unverified; `doctor` does not warn about classic `repo` scopes yet (not in the v2.1a task list).
6. **P3:** instead of "refuse to write into a folder tracked by git without the ignore rule", the data folder always gets its
   own `.gitignore` with `*`, and a non-empty folder that git-rewind did not create is refused (the `clean` marker must never
   land in someone's project).
7. **P5:** the banner is on the cover, in the cover footer, in the page footer of the PDF (via `@page`), at the end of the HTML,
   in the HTML `<title>` (which becomes the PDF title) and in the Markdown. There is no separate PDF metadata field.
8. **P7:** `plan --no-owners` also hides `--orgs` and `--exclude` values in the printed options. With `--redact`, or at level 0,
   `stats.json` hides those same values (`meta.filters_hidden`).
9. **Consent is checked against the digest.** The accepted level must equal the level written, and `redact` / `public-only`
   are refused if the digest still contains private names or repos. `stats-only` blocks every narrative step. The hash covers
   `digest/` only; `stats.json` is rewritten by the same `aggregate` run.
10. **share-check sources and rules.** Private names come from `stats.json`, `redaction_map.json` and `raw/` (local files), so
    it still works after `--public-only` or `--redact`. An organisation counts as private only if it owns no public repo
    that appears in the data. Names shorter than 3 characters are not matched. A report with private names and no banner
    always fails; level 0, redacted and public-only reports count as "claims to be shareable". PDFs are not scanned.
11. **Scrubber details.** Whole items are dropped, not sentences (a README excerpt with "you must" is dropped). Base64 blobs are
    filtered only when they decode to mostly printable text; random-looking ones are redacted as secrets instead. The same
    patterns also reject secrets and emails in the model's narrative.
12. **Extras not in the design:** unexpected exceptions print only their type (`GIT_REWIND_DEBUG=1` for a traceback), failure
    reasons from `gh` are generic with GitHub's wording kept in the manifest, `harden` requires `--print` and accepts `--dir`.

Not verified here: the browser flags were checked on one Chrome version on macOS only; the hardened-mode settings were not run
against any agent (see `hardened-mode.md`); fine-grained token compatibility is untested; Windows file permissions are not
enforced by the modes.
