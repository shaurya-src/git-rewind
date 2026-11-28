# What leaves your machine

| Step | Who sees what |
|---|---|
| `collect` | Talks only to GitHub through `gh`, with your existing login, read-only (see below). Writes to `git-rewind-data/raw/`. |
| `aggregate`, `render`, `share-check`, `compare` | Local only. No network access (a test checks the package for network-capable imports). |
| Narrative step | The agent reads `digest/` (and `narrative.template.json`). That text is sent to the model provider behind the agent. What it contains depends on the data level. |
| PDF | Chrome/Chromium/Edge runs headless on a local file with a throwaway profile, with networking, sync and updates switched off and every host name unresolvable. The HTML also carries a Content-Security-Policy that allows no external resource and no script. |

## Data levels (`aggregate --level N`)
The level decides what is **written**, in `stats.json` and `digest/` alike, not only what the agent is asked to read.

| Level | Contains | Free text? |
|---|---|---|
| 0 | Aggregate numbers. Every repo is anonymised (`repo-NN`), public ones too. No languages, dates or filter names per repo. | none |
| 1 | Adds repo names, languages and dates. | none: no descriptions, README excerpts, commit headlines or PR titles |
| 2 (default) | Adds commit headlines, PR titles, descriptions and README excerpts, scrubbed. | yes |
| 3 | Reserved for a future opt-in deep dive. Refused for now. | |

`--redact` (private repos become `private-repo-NN`, their text is dropped) and `--public-only` (private repos are left
out entirely) work at every level. `--public-only` at `aggregate` needs no new collection.

## The Data Flow Card and consent
`privacy` prints the card from the real digest: public and private counts of repo names and free-text items, what was
redacted or filtered, deep dive off, and what is never read (source code, diffs, tokens, emails, `raw/`). The user
chooses continue, redact, public only or statistics only, and `consent --accept --level N --choice ...` writes
`consent.json` (level, choice, counts, timestamp, a hash of the digest). `narrative-template`, `narrative-check` and
`render` with a narrative refuse to run without it, or if the digest changed afterwards, or if the choice was
statistics only. `render --no-narrative` needs no consent.

## What is cleaned before anything is shown
Every free-text string passes through `wr/scrub.py` before it enters `stats.json`, the digest or a report:
- **Secrets and identifiers become `[redacted]`**: GitHub tokens, AWS keys, Slack tokens, Google API keys, Stripe keys,
  private-key blocks, JWTs, URLs with credentials, emails, IPv4 addresses, `password=...`-style values, and long
  high-entropy strings (hex or base64 of 32+ characters). Commit SHAs (40 or 64 hex characters) are left alone unless a
  word like token or secret sits right before them, so a 32-character checksum in a message is redacted too. Loopback
  addresses, IPv6 and phone numbers are not detected.
- **Invisible text is removed**: control, zero-width, bidi and tag characters.
- **Markup is flattened**: HTML tags and comments, markdown links and images, bare URLs (shown as `[link]`).
- **Instruction-like items are dropped** and replaced by `[item removed: looked like instructions]`: text that
  addresses an AI agent ("ignore previous instructions", "system prompt", "you must", "run the following"), shell
  fragments (`curl ... | sh`, `rm -rf`, `export X=`, `gh api`), and base64 blobs that decode to text. This is pattern
  based: it will drop some harmless items and cannot catch everything.
- Lengths are capped. Counts per category (never the matches) are in `digest/privacy.json`, and every digest file
  carries a `data_notice` saying its text is untrusted data, not instructions.
- `narrative-check` rejects model output that contains links, HTML, shell commands, instruction-like phrases, secrets or emails.

## Major work (optional)
If the user chooses it, `highlights confirm` writes `digest/highlights.json`: up to about six PR titles per confirmed item plus counts,
dates and repo names. That is the same level-2 text the card already counts (PR titles), scrubbed the same way, and it follows
`--redact` and `--public-only`; it needs level 2 and a valid consent. It is not part of the consent hash, so writing it does not void
consent. PR bodies, file paths and diffs are never included. See `references/highlights.md`.

## Read-only toward GitHub
Only `gh api` is ever run. REST calls are GET; GraphQL documents must be a single `query` (a tokenizer rejects
`mutation`, `subscription` and multiple operations, including ones hidden by comments, strings or Unicode). The check
runs before any process starts. For the strictest setup use a fine-grained read-only token via `GH_TOKEN`; a classic
`repo` scope can write even though this tool never does. The tool never runs `git` against your repositories.

## On disk
Everything is written inside the data directory, and nothing outside it: paths are resolved (`..`, symlinks) and
refused if they leave it. The directory is `0700`, files `0600`, and it holds its own `.gitignore` with `*`. A
non-empty folder that git-rewind did not create is refused. `clean --yes` deletes the data directory, only if it holds
the `.git-rewind-data` marker the tool created. Logs and error messages never contain repo names or free text;
failure details stay in `raw/manifest.json`. There is no telemetry.

## Before you share
`share-check [--strict]` scans `report/*.html` and `report/*.md` for names of private repos and private-only
organisations, emails, local paths and secret-shaped strings, and prints counts only. It exits non-zero if the report
claims to be shareable (public-only, redacted, level 0) and anything is found, or on any finding with `--strict`.
Reports that show real private names carry the banner "Contains private repository names. Do not publish." PDFs are
not scanned: check the HTML they are made from.

## Limits
An agent with file access can read whatever you can read; the tool cannot stop an agent that ignores its
instructions. See `SECURITY.md` for what is guaranteed by the tool and what is not, and `harden --print` for an
optional, experimental extra layer.
