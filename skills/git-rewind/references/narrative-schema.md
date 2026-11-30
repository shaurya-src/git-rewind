# narrative.json schema (version 1)

Written by the agent into `git-rewind-data/narrative.json`. Checked by `rewind.py narrative-check`.
Everything is optional except `version`; whatever is missing falls back to plain statistics.

```json
{
  "version": 1,
  "summary": "Two or three sentences on the overall arc. Max 500 characters.",
  "arc": ["Flutter mobile", "Go services", "TypeScript web"],
  "years": {
    "2024": {
      "theme": "Short label, max 60 characters",
      "highlights": [
        {"text": "What was built or changed, in plain words. Max 240 characters.",
         "evidence": ["owner/repo", "owner/repo#123"]}
      ],
      "narrative": "A short paragraph (max 1500 characters). Blank line separates paragraphs."
    }
  },
  "repos": {"owner/repo": "One line on what it is, max 180 characters."},
  "patterns": [{"text": "A cross-year observation. Max 240 characters.", "evidence": ["owner/repo"]}]
}
```

## Template and example
- `rewind.py narrative-template` writes `narrative.template.json`: every year of the window with empty fields, plus
  `_allowed_evidence` with the exact repo names and PR ids that validate. Fill the blanks and save it as
  `narrative.json`. Keys that start with an underscore are ignored by the validator and the renderer.
- `narrative-example.json` (next to this file) is a complete, valid narrative for the fictional demo data. Copy its
  shape and tone, never its content.
- `narrative-check` explains every problem with the fix (exact limits, the closest valid evidence names).

## Rules the validator enforces
- `version` is `1`. `arc` has at most 4 items of at most 30 characters.
- Each year key must be a year inside the collected window. `highlights` has 2 to 5 items, each with `text` and at
  least one `evidence` entry.
- **Evidence must exist.** A repo name must be a key of `stats.json -> repos`; a PR id (`repo#number`) must be listed
  in `digest/index.json -> allowed_evidence.prs`. Anything else is rejected, so invented projects cannot slip in.
- `repos` keys must be real repo names (use the names exactly as they appear in the digest, including any
  `private-repo-NN` alias).
- Years with activity but no entry only produce a warning.

## Style guidance
- Say what was built or changed. Do not restate counts; the report prints them.
- No performance judgement and no guesses about employers, products or partners.
- Prefer the digest's own words for names; do not expand acronyms the digest does not explain.
- Short and concrete beats impressive.
