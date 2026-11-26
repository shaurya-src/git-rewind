"""Validate narrative.json, the only part of the report written by a model.

The schema is documented in references/narrative-schema.md. Validation is strict about evidence:
every highlight must cite repos (or PRs) that exist in the collected data, so invented projects are rejected.
Every message says what to change, because the author may be a small model that needs the exact fix.
"""
from __future__ import annotations

import difflib
import json
import os

from . import scrub

LIMITS = {"summary": 500, "arc_items": 4, "arc_len": 30, "theme": 60, "highlight": 240, "narrative": 1500,
          "repo_line": 180, "pattern": 240}
KNOWN_KEYS = {"version", "summary", "arc", "years", "repos", "patterns"}


class NarrativeFormatError(ValueError):
    pass


def path(data_dir):
    return os.path.join(data_dir, "narrative.json")


def template_path(data_dir):
    return os.path.join(data_dir, "narrative.template.json")


def load(data_dir):
    """Return the parsed narrative, None if the file does not exist, or raise NarrativeFormatError on broken JSON."""
    try:
        with open(path(data_dir), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return None
    except json.JSONDecodeError as e:
        raise NarrativeFormatError(
            f"narrative.json is not valid JSON ({e.msg} at line {e.lineno}, column {e.colno}). Fix that spot "
            "(check for a missing comma, an unescaped double quote inside text, or a trailing comma) and run narrative-check again.")


def _s(v, name, limit, errors, required=True, example=""):
    if not isinstance(v, str) or (required and not v.strip()):
        hint = f" For example: {example}" if example else ""
        errors.append(f"{name}: must be a non-empty string of at most {limit} characters.{hint}")
        return False
    if len(v) > limit:
        errors.append(f"{name}: {len(v)} characters, limit is {limit}. Shorten it by {len(v) - limit} characters or more.")
        return False
    return _plain(v, name, errors)


def _plain(v, name, errors):
    """The narrative is written by a model that read untrusted text: refuse links, markup, commands and instructions."""
    problems = scrub.model_output_problems(v)
    if problems:
        errors.append(f"{name}: contains {' and '.join(problems)}. Rewrite it as plain prose that describes what was built: "
                      "no links, HTML or markdown links, shell commands, instructions to a reader, or secrets and email addresses.")
        return False
    return True


def _evidence(ev, name, allowed_repos, allowed_prs, errors, required=True):
    if not isinstance(ev, list) or (required and not ev):
        errors.append(f"{name}.evidence: must be a list with at least one exact repo name or PR id, copied from "
                      "narrative.template.json -> _allowed_evidence (or digest/index.json -> allowed_evidence).")
        return
    pool = sorted(allowed_repos | allowed_prs)
    for e in ev:
        if isinstance(e, str) and (e in allowed_repos or e in allowed_prs):
            continue
        close = difflib.get_close_matches(str(e), pool, n=3, cutoff=0.6)
        hint = f" Did you mean: {', '.join(close)}?" if close else " Pick one from the allowed evidence list."
        errors.append(f"{name}.evidence: '{e}' is not a repo or PR in the collected data. Use an exact repo name "
                      f"(owner/repo) or PR id (owner/repo#number) from the allowed evidence list; do not invent or shorten names.{hint}")


def validate(narr, stats, index):
    errors, warnings = [], []
    if not isinstance(narr, dict):
        return ["narrative.json: the top level must be a JSON object like {\"version\": 1, \"years\": {...}}"], warnings
    if narr.get("version") != 1:
        errors.append(f"version: must be the number 1 (found {json.dumps(narr.get('version'))}). Set \"version\": 1 at the top level.")
    for k in narr:
        if k not in KNOWN_KEYS and not k.startswith("_"):
            warnings.append(f"{k}: unknown top-level key, it is ignored. Allowed keys: {', '.join(sorted(KNOWN_KEYS))}.")
    allowed_repos = set(stats["repos"])
    allowed_prs = set(index["allowed_evidence"]["prs"])
    if "summary" in narr:
        _s(narr["summary"], "summary", LIMITS["summary"], errors)
    arc = narr.get("arc", [])
    if not isinstance(arc, list) or len(arc) > LIMITS["arc_items"] or any(not isinstance(a, str) or len(a) > LIMITS["arc_len"] for a in arc):
        errors.append(f"arc: must be a list of at most {LIMITS['arc_items']} short strings of up to {LIMITS['arc_len']} characters "
                      "each, for example [\"Flutter mobile\", \"Go services\"]. Use [] to leave it out.")
    else:
        for i, item in enumerate(arc):
            _plain(item, f"arc[{i}]", errors)
    years = narr.get("years", {})
    if not isinstance(years, dict):
        errors.append("years: must be an object keyed by year, like {\"2024\": {\"theme\": ..., \"highlights\": [...], \"narrative\": ...}}")
        years = {}
    for y, doc in years.items():
        if y not in stats["years"]:
            errors.append(f"years.{y}: not a year in the collected window. Use only: {', '.join(stats['year_list'])} (as quoted strings), or delete this entry.")
            continue
        if not isinstance(doc, dict):
            errors.append(f"years.{y}: must be an object with theme, highlights and narrative.")
            continue
        _s(doc.get("theme"), f"years.{y}.theme", LIMITS["theme"], errors, example="\"Payments and infrastructure\"")
        hl = doc.get("highlights")
        if not isinstance(hl, list) or not 2 <= len(hl) <= 5:
            n = len(hl) if isinstance(hl, list) else 0
            errors.append(f"years.{y}.highlights: must be a list of 2 to 5 items (found {n}). Each item looks like "
                          "{\"text\": \"What was built.\", \"evidence\": [\"owner/repo\"]}.")
        if isinstance(hl, list):
            for i, h in enumerate(hl):
                if not isinstance(h, dict):
                    errors.append(f"years.{y}.highlights[{i}]: must be an object like {{\"text\": \"...\", \"evidence\": [\"owner/repo\"]}}.")
                    continue
                _s(h.get("text"), f"years.{y}.highlights[{i}].text", LIMITS["highlight"], errors,
                   example="\"Built the checkout flow and its tests.\"")
                _evidence(h.get("evidence"), f"years.{y}.highlights[{i}]", allowed_repos, allowed_prs, errors)
        if "narrative" in doc:
            _s(doc["narrative"], f"years.{y}.narrative", LIMITS["narrative"], errors)
    for y in stats["year_list"]:
        yy = stats["years"][y]
        if (yy["commits"] or yy["prs_opened"]) and y not in years:
            warnings.append(f"years.{y}: missing, so the report falls back to plain statistics for that year. "
                            "Add an entry (see narrative.template.json) if you want a narrative for it.")
    repos = narr.get("repos", {})
    if not isinstance(repos, dict):
        errors.append("repos: must be an object of repo name -> one-line description, like {\"owner/repo\": \"What it is.\"}.")
        repos = {}
    for r, line in repos.items():
        if r not in allowed_repos:
            close = difflib.get_close_matches(r, sorted(allowed_repos), n=3, cutoff=0.6)
            hint = f" Did you mean: {', '.join(close)}?" if close else ""
            errors.append(f"repos.{r}: not a repo in the collected data. Use the exact name from the allowed evidence list or delete this entry.{hint}")
        else:
            _s(line, f"repos.{r}", LIMITS["repo_line"], errors)
    patterns = narr.get("patterns", [])
    if not isinstance(patterns, list):
        errors.append("patterns: must be a list of {\"text\": ..., \"evidence\": [...]} objects. Use [] to leave it out.")
        patterns = []
    for i, p in enumerate(patterns):
        if not isinstance(p, dict):
            errors.append(f"patterns[{i}]: must be an object like {{\"text\": \"...\", \"evidence\": [\"owner/repo\"]}}.")
            continue
        _s(p.get("text"), f"patterns[{i}].text", LIMITS["pattern"], errors)
        if "evidence" in p:
            _evidence(p["evidence"], f"patterns[{i}]", allowed_repos, allowed_prs, errors, required=False)
    return errors, warnings


def template(stats, index):
    """Blank narrative with every year of the window and the exact evidence names that will validate."""
    years = {}
    for y in stats["year_list"]:
        years[y] = {"theme": "", "highlights": [{"text": "", "evidence": []}, {"text": "", "evidence": []}], "narrative": ""}
    return {
        "_how_to_use": ("Fill the blanks and save the result as narrative.json (keys that start with an underscore are ignored). "
                        "Each year needs a theme (max 60 characters), 2 to 5 highlights (text max 240 characters, evidence "
                        "copied exactly from _allowed_evidence) and a short narrative (max 1500). Years without activity may be "
                        "deleted. Do not repeat statistics; describe what was built. See references/narrative-example.json."),
        "_allowed_evidence": index["allowed_evidence"],
        "version": 1, "summary": "", "arc": [], "years": years, "repos": {}, "patterns": []}
