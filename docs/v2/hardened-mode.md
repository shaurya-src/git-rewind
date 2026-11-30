# Hardened mode for Claude Code (experimental)

> **Status: experimental. The print-only `rewind.py harden --print` command exists and prints the settings below (a test keeps
> the two identical); the settings themselves are not yet verified end to end.** They follow the official Claude Code docs, but
> we have not tested them against git-rewind. Treat them as a starting point, and see "Open points to verify" before relying on them.

## What this is for
git-rewind's privacy gate relies on the agent following instructions. The realistic risk is **prompt injection**: text in a
README, commit message or PR title that tells the agent to do something else, such as send your data somewhere.
Hardened mode turns some of those instructions into settings that Claude Code enforces.

## What it can and cannot do
| Control | Stops | Does not stop |
|---|---|---|
| Permission `deny` rules (`WebFetch`, `WebSearch`, `Read(path)`) | The agent's web tools and file-read tool, and recognised file commands such as `cat`, `head` | Commands that read without naming files (`grep -r`, a Python one-liner) |
| Sandbox (`sandbox.enabled`) with a network allow-list | Shell commands and their child processes reaching hosts that are not allowed. **This is the control that matters against exfiltration.** | Anything done through an allowed host. With `api.github.com` allowed, a manipulated agent could still use your own `gh` login to write data to GitHub (for example a gist). |
| Sandbox filesystem deny (`sandbox.filesystem.denyRead`) | Any process in a sandboxed command reading those paths, including `grep -r` | Nothing outside the sandbox; and it also blocks git-rewind's own Python from reading what you deny |

Hardened mode is an extra layer, **not a guarantee**. No tool can fully stop an agent that has file access and ignores its
instructions.

## Why there are phases
Only collection needs the network, and only collection and aggregation need `raw/`. Validating and rendering need
`stats.json` but not `raw/`. So:

| Phase | Network | Agent may read `raw/` |
|---|---|---|
| 1. collect, aggregate | `api.github.com` only | the tool yes (agent should not) |
| 2. narrate, validate, render | none | **denied** |

Do not deny `stats.json`: the validator and renderer read it. That is why `stats.json` is level-limited by design.

## Settings (project-local `.claude/settings.local.json` in the folder where you run git-rewind)
Phase 1:
```json
{
  "permissions": { "deny": ["WebFetch", "WebSearch"] },
  "sandbox": { "enabled": true, "network": { "allowedDomains": ["api.github.com"] } }
}
```
Phase 2:
```json
{
  "permissions": {
    "deny": [
      "WebFetch",
      "WebSearch",
      "Read(./git-rewind-data/raw/**)",
      "Read(./git-rewind-data/redaction_map.json)"
    ]
  },
  "sandbox": {
    "enabled": true,
    "network": { "allowedDomains": [] },
    "filesystem": { "denyRead": ["./git-rewind-data/raw", "./git-rewind-data/redaction_map.json"] }
  }
}
```
Apply by pasting into the file yourself (`harden --print` only prints; it never edits anything). Undo by deleting the keys.

## Open points to verify before recommending
1. Does the Read deny block the Read tool for `raw/` and `redaction_map.json`?
2. Does the sandbox close `grep -r` on `raw/` while the tool still works in phase 2?
3. Is `curl` to another host blocked while `gh api` to GitHub works in phase 1? (`gh` reading its stored credentials from
   inside a sandbox is a known doubt.)
4. Can headless Chrome produce the PDF inside the sandbox, or must rendering run outside it?
5. Exact behaviour of an empty `allowedDomains` list.

## Sources
- Permissions: https://code.claude.com/docs/en/permissions
- Sandboxing: https://code.claude.com/docs/en/sandboxing
- Settings reference and examples: https://code.claude.com/docs/en/settings-reference, https://code.claude.com/docs/en/settings-example
