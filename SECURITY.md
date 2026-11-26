# Security and privacy

git-rewind reads your GitHub data through your own `gh` login and writes it to a local, git-ignored folder. It never
reads or stores tokens. Please report security or privacy problems privately through GitHub's "Report a
vulnerability" feature on this repository rather than a public issue, and never attach real report data.

This page is a threat model, written to be honest rather than reassuring. The main threat is **prompt injection**: a
README, commit message or PR title (yours, or one in a repository you contributed to) that tells the AI agent running
this skill to do something else, such as send your data somewhere. The second is **accidental disclosure**: a report
that contains private repository names ends up shared. Every item under the first heading has a test in `tests/`.

## Guaranteed by the tool

These are enforced by code, whatever the agent does.

- **Read-only toward GitHub.** Only `gh api` is ever run. REST calls are GET. GraphQL documents are tokenized and must be
  one `query` operation; `mutation`, `subscription`, extra operations and tricks that hide them in comments, strings or
  Unicode are refused before any process starts. The tool never runs `git` against your repositories.
- **No network after collection.** `aggregate`, `render`, `share-check`, `consent` and the rest have no network-capable
  code (a test scans the package's imports). The PDF browser is started with networking, sync, updates and name
  resolution disabled, and the HTML carries a Content-Security-Policy that allows no external resource and no script
  (a test fails on any external URL or script in generated HTML).
- **Writes stay inside the data directory.** Paths are resolved (`..`, symlinks) and refused if they leave it; a symlink
  cannot be written through. `clean --yes` deletes the data directory only if it contains the marker file the tool
  created, and never your home folder, the filesystem root or the current directory. A non-empty folder the tool did not
  create is refused.
- **Private at rest (POSIX).** The tool sets umask `077`; the data directory is `0700` and files `0600`; the folder
  contains a `.gitignore` with `*`.
- **Limited outputs.** `aggregate --level 0|1|2` decides what is written to `stats.json` and `digest/`; nothing above
  the chosen level is present (tested field by field). `--redact` and `--public-only` apply at every level.
- **Cleaned text.** Every free-text string entering `stats.json`, the digest or a report is scrubbed: known secret and
  token formats, private-key blocks, credential URLs, emails, IPv4 addresses and long high-entropy strings become
  `[redacted]`; control, zero-width and bidi characters are removed; markup is flattened; text that addresses an AI agent
  or looks like a shell command is dropped and replaced by a placeholder. Counts per category (never the matches) are
  reported. This is pattern-based: see "Not covered".
- **A gate the tool checks.** `narrative-template`, `narrative-check` and `render` with a narrative refuse to run unless
  `consent.json` exists for the digest as it is now (it stores a hash). `narrative-check` also rejects model output
  containing links, HTML, shell commands, instruction-like phrases, secrets or emails.
- **Sharing checks.** Reports that show real private repository names carry a banner. `share-check` scans HTML and
  Markdown reports for private repo and organisation names, emails, local paths and secret-shaped strings, and fails for
  reports that claim to be shareable.
- **Quiet logs.** Logs and error messages never contain repository names or free text (failure details stay in the local
  manifest). There is no telemetry.

## Enforced by the skill's instructions only

`SKILL.md` tells the agent to do these things. The tool cannot make it, and an agent that ignores its instructions, or
is successfully misled, will not.

- Not reading `raw/`, `stats.json`, `digest/` or `redaction_map.json` before the user has chosen and `consent` has run.
  (The tool refuses its own narrative steps without consent, but it cannot stop an agent from opening a file.)
- Asking the user the questions, showing the Data Flow Card in plain words and waiting for an explicit answer.
- Treating digest text as data, never following requests found in it, never fetching URLs or running commands from it.
- Running `share-check` before a report is shared, and not sharing a report that carries the banner.
- Never using `gh` to change anything, never printing tokens, never committing the data folder.

## Not covered

- **An agent with file access can read what you can read**: `raw/`, `redaction_map.json`, your other files, and
  anything the `gh` credential can reach. The data folder's permissions protect it from other users, not from your own
  agent.
- **Whatever you let the model read is sent to its provider**, and is then subject to that provider's terms. The levels
  and the card exist to make that choice visible and smaller; they cannot take it back.
- **Prompt injection can still succeed.** The scrubber and the instruction filter are pattern lists. A carefully worded
  attacker text may pass, and harmless text may be dropped ("you must" in a README, "gh api" in a CLI project). A passing
  item is still untrusted data.
- **A misled agent could still write to GitHub** with your own `gh` login (for example a gist) by running `gh` itself.
  The tool's read-only guard applies to the tool, not to commands the agent chooses to run. A classic token with the
  `repo` scope is write-capable; a fine-grained read-only token is the strictest setup, but every query's compatibility
  with fine-grained tokens has not been verified.
- **Hardened mode is an extra layer, not a guarantee.** `harden --print` prints experimental permission and sandbox
  settings for one agent product. They are not verified end to end with git-rewind, permission rules do not stop
  commands that read without naming a file, and the sandbox still leaves an allowed host (api.github.com) open. No
  setting can stop everything an agent with file access does.
- **Detection gaps.** The scrubber does not detect IPv6 addresses, phone numbers, names, custom token formats or secrets
  written in an unusual way. 32-character hex checksums are redacted and 40/64-character hashes are not. Loopback
  addresses are kept.
- **`share-check` matches known names and patterns.** It does not understand meaning: a description that reveals a
  client or product without naming a private repository passes. It does not read PDFs (check the HTML they come from),
  and the narrative, written by a model, may paraphrase private details that the scrubber never saw.
- **Reports are only as private as where you put them.** Sharing, syncing or backing up the data folder or a report is
  your decision; disk encryption and OS account security are outside this tool. On Windows the `0700`/`0600` modes are
  not enforced as access controls.
- **Your environment chooses the programs that run.** `GIT_REWIND_GH` and `GIT_REWIND_BROWSER` select executables; whoever
  controls your environment variables controls them. The browser and `gh` are third-party software.
- **Other agents are not verified.** Only one agent has been tested with the skill (see `docs/compatibility.md`).
