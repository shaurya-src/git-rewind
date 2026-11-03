# Contributing

Small, focused changes are welcome.

1. Keep the tool dependency-free (Python 3.9+ standard library) and offline-testable.
2. Add or update tests in `tests/` (`python3 -m unittest discover -s tests -v`).
3. Fixtures and examples must be synthetic (see `wr/sample.py`); never include real account data.
4. Changes to what the narrative may claim go through `wr/narrative.py` and `references/narrative-schema.md`.
5. If you change SKILL.md, keep it under ~500 lines and keep the privacy gate intact.

Open an issue before large changes. Out of scope for v1: hosted services, direct LLM calls, team dashboards or
anything that scores people.
