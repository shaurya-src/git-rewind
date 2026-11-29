# Privacy: what is read, written and seen

## Read
- `git-rewind-data/highlights.json`: confirmed major-work items (ids, kind, name, summary, evidence counts, dates, PR and repo ids, PR titles).
- `git-rewind-data/stats.json`: only the login and each repository's visibility (private or public), used to enforce the name policy.
- Nothing else. Never `raw/`, `digest/`, `narrative.json` or `redaction_map.json`. The tool contains no code that opens them.
- `impact set --answers FILE` reads the one answers file you name.

## Written
- Only under `git-rewind-data/profile/` (folder `0700`, files `0600`, a `.gitignore` that ignores everything). Writes through symbolic
  links are refused, and file names are fixed, so nothing can be written elsewhere.
  - `impact.json`: the user's answers, verbatim, `provided_by: user`
  - `draft.template.json`, `draft.json`: the working draft
  - `resume-bullets.md`, `linkedin.md`, `portfolio.md`, `github-readme.md`, `self-review.md`: the output
- `demo` writes synthetic inputs into a separate directory (default `./git-rewind-demo`) and refuses to overwrite real data.
- No network, no `gh`, no `git`, no subprocesses. Standard library only. No secrets are needed or stored.

## What the model sees
The agent reads the item list (names, summaries, counts, PR ids, and the text of anything the user types as an answer), and
whatever it writes into the draft. That text goes to the model provider behind the agent, just as in the core skill's narrative
step. The skill asks the user before reading it (step 2 of the workflow). The core skill's privacy gate and redaction choices
apply: if repositories were redacted there, the items only contain the aliases.
All text from the data files is untrusted: the skill tells the agent to treat it as data, and `check` rejects instruction-like
text, URLs and markup in anything that would reach the output. This reduces the risk; it cannot remove it for an agent that
ignores its instructions.

## Name policies
| Policy | Blocked in the output |
|---|---|
| `generalised` (default) | the user's own repository names, repositories of owners that hold a private repository and those owners, and the verbatim project name and PR titles of the items. Third-party public projects (an owner with only public repositories, such as a framework's own repository) are public technology names and may be used |
| `public_only` | private repositories, owners that hold a private repository, and the names and PR titles of items that touch one; public names may appear |
| `real_names` | nothing, but only with `real_names_confirmed: true` in the draft, which the agent sets only after the user asked for it and confirmed |

Matching ignores case and treats `-`, `_`, `.` and spaces alike. Names shorter than 4 characters and single generic words
(`docs`, `api`, `web`, `tools`...) are not matched, so ordinary prose is not blocked. A generic phrase that is also an item's name is blocked
when copied verbatim; reword it.

## Limits
- The checks are pattern based. They cannot know that a client, a product or an internal system name is sensitive. The user
  must read the result for confidentiality and accuracy before posting it anywhere.
- Git evidence supports scope and effort. Depth and impact exist only if the user supplies them. Nothing here is a measure of
  quality or productivity.
- `check` verifies that numbers and outcome words in `you` statements appear in the answer, not that the answer is true.
- Duplicated code: the leak patterns in `scripts/wprof/scan.py` are a deliberate small copy of the
  idea in the core skill's scrubber, so this skill installs on its own. Keep them in step by hand.
