# The draft (`profile/draft.json`)

The agent writes `git-rewind-data/profile/draft.json`; `check` validates it and `build` renders it. `template` writes a
skeleton (`draft.template.json`) with the evidence and the numbers each item allows. Keys starting with `_` are ignored.

## Shape

| Key | Meaning |
|---|---|
| `version` | `1` |
| `name_policy` | `generalised` (default), `public_only` or `real_names` |
| `real_names_confirmed` | `true` only after the user explicitly asked for real names and confirmed. Required for `real_names`. |
| `tone`, `length`, `role_context` | What the user chose, in their words. Guides the writing; not rendered. |
| `items` | Object keyed by item id (from `items`). Each has a `label` and a list of `statements`. |
| `targets` | Which statements each requested target uses. Only the targets present are built. |

### Statements

One sentence each, one line, plain text. Ids are unique across the whole draft (letters, digits, `.`, `-`, `_`; up to 40).

| `provenance` | Required field | Rules |
|---|---|---|
| `git` | `evidence`: list of ids from the item (`owner/repo` or `owner/repo#N`) | Every number must be in the item's evidence (`_allowed_git_numbers` in the template: counts of PRs, repos, files, lines, your commits, releases, the years, PR numbers, numbers in titles). Number words count (`two`, `twelve`; the word `one` is ignored). No outcome language: percentages, money, revenue, savings, "resulting in", "led to", "reduced", "faster", "used by", "impact" and similar. |
| `you` | `impact_ref`: a question id, or a list of ids, with a stored answer for that item (`impact.json`, status `answered`) | Every number and every outcome word in the statement must appear in the referenced answer (`40%` and `40 percent` match; `2k` needs `2k`). It may not have `evidence`: put git facts in their own `git` statement. |

A statement that mixes both is the usual cause of an error: split it.

### Item `label`
A short generalised heading (max 60 characters), checked like a git statement (no numbers beyond the evidence, no outcome words,
no real names under the generalised policy).

### Targets

| Target | Shape | Limits (characters per statement, statements, total) | Output |
|---|---|---|---|
| `resume` | `{"statements": [ids]}` | 200, 24 (max 4 per item), 4000 | `resume-bullets.md`, bullets under each item label |
| `linkedin` | `{"about": [ids], "experience": [ids]}` (either may be omitted) | about 600, 5, 2000; experience 300, 10, 2000 | `linkedin.md` |
| `portfolio` | `{"cards": [{"item": id, "title": text, "statements": [ids]}]}` | title 60; per card 300, 3, 600; max 8 cards | `portfolio.md` |
| `github_readme` | `{"statements": [ids]}` | 250, 10, 1500 | `github-readme.md` |
| `self_review` | `{"statements": [ids]}` | 400, 30, 6000 | `self-review.md`, grouped by item |

A portfolio card may only use statements of its own item.

## What `check` rejects

provenance missing or unknown; a `git` statement that cites evidence outside its item, carries a number or outcome word the
evidence does not support, or has an `impact_ref`; a `you` statement without an answered `impact_ref`, with a number or outcome word
absent from the answer, or with `evidence`; real repository, organisation or project names (including verbatim item names and PR
titles) under `generalised`, and private ones under `public_only`; `real_names` without `real_names_confirmed: true`; URLs, domain
names, markup, backticks, shell fragments, instruction-like text, line breaks, control or zero-width characters; emails, local
paths and secret-like strings; length limits; unknown items, targets or statement ids. Each message says how to fix it.
`check` cannot tell whether a claim is true.

## Complete example (fictional)

This is exactly the draft that `demo` builds from its synthetic data (a fictional developer, fictional repositories). The `you`
statements rest on fictional answers stored in `impact.json`: `who_used` and `how_many` for the first item, `improved` for
the second, `time_saved` for the last. The item with no `you` statement had its impact skipped.

```json
{
 "version": 1,
 "name_policy": "generalised",
 "real_names_confirmed": false,
 "tone": "plain",
 "length": "short",
 "role_context": "Software engineer on a small product team.",
 "items": {
  "w-2024-a1b2c3": {
   "label": "Payout integration for business partners",
   "statements": [
    {
     "id": "a1",
     "text": "Built a payout flow for business partners across two services: request form, status tracking and scheduling",
     "provenance": "git",
     "evidence": [
      "sample-corp/payout-service#41",
      "sample-corp/partner-portal#112"
     ]
    },
    {
     "id": "a2",
     "text": "Delivered across five pull requests touching 62 files during 2024",
     "provenance": "git",
     "evidence": [
      "sample-corp/partner-portal#115"
     ]
    },
    {
     "id": "a3",
     "text": "Used by finance staff at partner companies, with about 300 partners onboarded in the first quarter",
     "provenance": "you",
     "impact_ref": [
      "who_used",
      "how_many"
     ]
    }
   ]
  },
  "w-2024-d4e5f6": {
   "label": "Framework upgrade for a partner-facing web app",
   "statements": [
    {
     "id": "b1",
     "text": "Moved a web app to the next major version of its UI framework in three pull requests",
     "provenance": "git",
     "evidence": [
      "sample-corp/partner-portal#130"
     ]
    },
    {
     "id": "b2",
     "text": "Page load time dropped by about 35% on the main screens, and the app no longer depended on an unsupported library",
     "provenance": "you",
     "impact_ref": "improved"
    }
   ]
  },
  "w-2025-0a1b2c": {
   "label": "Automatic scaling and alert rules as code",
   "statements": [
    {
     "id": "c1",
     "text": "Set up automatic scaling and alert rules for production services as infrastructure code",
     "provenance": "git",
     "evidence": [
      "sample-corp/ops-terraform#20"
     ]
    },
    {
     "id": "c2",
     "text": "Changed 17 files in two pull requests during 2025",
     "provenance": "git",
     "evidence": [
      "sample-corp/ops-terraform#23"
     ]
    }
   ]
  },
  "w-2025-3d4e5f": {
   "label": "Personal note-taking web app",
   "statements": [
    {
     "id": "d1",
     "text": "Designed and built a small note-taking web app from scratch as a personal project, with 140 commits during 2025",
     "provenance": "git",
     "evidence": [
      "sample-dev/pixel-notes"
     ]
    }
   ]
  },
  "w-2025-6a7b8c": {
   "label": "Release notes automation",
   "statements": [
    {
     "id": "e1",
     "text": "Wrote a command-line tool that drafts release notes from merged pull requests",
     "provenance": "git",
     "evidence": [
      "sample-dev/release-notes-cli#3"
     ]
    },
    {
     "id": "e2",
     "text": "Saved the team about two hours on every release",
     "provenance": "you",
     "impact_ref": "time_saved"
    }
   ]
  }
 },
 "targets": {
  "resume": {
   "statements": [
    "a1",
    "a3",
    "b1",
    "b2",
    "c1",
    "d1",
    "e1",
    "e2"
   ]
  },
  "linkedin": {
   "about": [
    "a1",
    "a3"
   ],
   "experience": [
    "b1",
    "b2",
    "c1",
    "e1",
    "e2"
   ]
  },
  "portfolio": {
   "cards": [
    {
     "item": "w-2024-a1b2c3",
     "title": "Payout integration for business partners",
     "statements": [
      "a1",
      "a3"
     ]
    },
    {
     "item": "w-2025-6a7b8c",
     "title": "Release notes automation",
     "statements": [
      "e1",
      "e2"
     ]
    },
    {
     "item": "w-2025-3d4e5f",
     "title": "Personal note-taking web app",
     "statements": [
      "d1"
     ]
    }
   ]
  },
  "github_readme": {
   "statements": [
    "d1",
    "e1",
    "c1"
   ]
  },
  "self_review": {
   "statements": [
    "a1",
    "a2",
    "a3",
    "b1",
    "b2",
    "c1",
    "c2",
    "d1",
    "e1",
    "e2"
   ]
  }
 }
}
```

## `impact.json`

```json
{"version": 1,
 "items": {"w-2024-d4e5f6": {"provided_by": "user", "status": "answered",
                              "answers": {"improved": "the user's words, exactly as given"}},
           "w-2025-0a1b2c": {"provided_by": "user", "status": "skipped", "answers": {}}}}
```
Written by `impact set` and `impact skip` only. Answers are kept verbatim (max 600 characters each).
