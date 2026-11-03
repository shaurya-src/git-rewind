# narrative.json schema (version 1)

Written by the agent into `workrecap-data/narrative.json`. Checked by `workrecap.py narrative-check`.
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
