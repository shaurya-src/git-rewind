"""Validate narrative.json, the only part of the report written by a model.

The schema is documented in references/narrative-schema.md. Validation is strict about evidence:
every highlight must cite repos (or PRs) that exist in the collected data, so invented projects are rejected.
"""
from __future__ import annotations

import os

from .util import read_json

LIMITS = {"summary": 500, "arc_items": 4, "arc_len": 30, "theme": 60, "highlight": 240, "narrative": 1500,
          "repo_line": 180, "pattern": 240}


def path(data_dir):
    return os.path.join(data_dir, "narrative.json")


def load(data_dir):
    return read_json(path(data_dir))


def _s(v, name, limit, errors, required=True):
    if not isinstance(v, str) or (required and not v.strip()):
        errors.append(f"{name}: must be a non-empty string")
        return False
    if len(v) > limit:
        errors.append(f"{name}: {len(v)} characters, limit is {limit}")
        return False
    return True


def _evidence(ev, name, allowed_repos, allowed_prs, errors, required=True):
    if not isinstance(ev, list) or (required and not ev):
        errors.append(f"{name}.evidence: list with at least one repo name (or repo#PR id)")
        return
    for e in ev:
        if not isinstance(e, str) or (e not in allowed_repos and e not in allowed_prs):
            errors.append(f"{name}.evidence: '{e}' is not a repo or PR in the collected data")


def validate(narr, stats, index):
    errors, warnings = [], []
    if not isinstance(narr, dict):
        return ["narrative.json must be a JSON object"], warnings
    if narr.get("version") != 1:
        errors.append("version: must be 1")
    allowed_repos = set(stats["repos"])
    allowed_prs = set(index["allowed_evidence"]["prs"])
    if "summary" in narr:
        _s(narr["summary"], "summary", LIMITS["summary"], errors)
    arc = narr.get("arc", [])
    if not isinstance(arc, list) or len(arc) > LIMITS["arc_items"] or any(not isinstance(a, str) or len(a) > LIMITS["arc_len"] for a in arc):
        errors.append(f"arc: list of at most {LIMITS['arc_items']} strings of up to {LIMITS['arc_len']} characters")
    years = narr.get("years", {})
    if not isinstance(years, dict):
        errors.append("years: must be an object keyed by year")
        years = {}
    for y, doc in years.items():
        if y not in stats["years"]:
            errors.append(f"years.{y}: not a year in the collected window ({', '.join(stats['year_list'])})")
            continue
        if not isinstance(doc, dict):
            errors.append(f"years.{y}: must be an object")
            continue
        _s(doc.get("theme"), f"years.{y}.theme", LIMITS["theme"], errors)
        hl = doc.get("highlights")
        if not isinstance(hl, list) or not 2 <= len(hl) <= 5:
            errors.append(f"years.{y}.highlights: 2 to 5 items")
        else:
            for i, h in enumerate(hl):
                if not isinstance(h, dict):
                    errors.append(f"years.{y}.highlights[{i}]: must be an object with text and evidence")
                    continue
                _s(h.get("text"), f"years.{y}.highlights[{i}].text", LIMITS["highlight"], errors)
                _evidence(h.get("evidence"), f"years.{y}.highlights[{i}]", allowed_repos, allowed_prs, errors)
        if "narrative" in doc:
            _s(doc["narrative"], f"years.{y}.narrative", LIMITS["narrative"], errors)
    for y in stats["year_list"]:
        yy = stats["years"][y]
        if (yy["commits"] or yy["prs_opened"]) and y not in years:
            warnings.append(f"years.{y}: missing (the report will fall back to plain statistics for that year)")
    repos = narr.get("repos", {})
    if not isinstance(repos, dict):
        errors.append("repos: must be an object of repo name -> one-line description")
        repos = {}
    for r, line in repos.items():
        if r not in allowed_repos:
            errors.append(f"repos.{r}: not a repo in the collected data")
        else:
            _s(line, f"repos.{r}", LIMITS["repo_line"], errors)
    for i, p in enumerate(narr.get("patterns", [])):
        if not isinstance(p, dict):
            errors.append(f"patterns[{i}]: must be an object")
            continue
        _s(p.get("text"), f"patterns[{i}].text", LIMITS["pattern"], errors)
        if "evidence" in p:
            _evidence(p["evidence"], f"patterns[{i}]", allowed_repos, allowed_prs, errors, required=False)
    return errors, warnings
