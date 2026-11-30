"""Reads the two core outputs this skill is allowed to use: highlights.json and stats.json. Never raw/."""
from __future__ import annotations

import os
import re

from .util import ProfileError, clean_text, read_json

NEXT_STEP = ("Run the core git-rewind skill first: collect and aggregate your data, then detect major work "
             "(`highlights detect`), confirm it (`highlights confirm`) and build it (`highlights build`). "
             "That writes git-rewind-data/highlights.json.")


class Inputs(object):
    """Normalised, sanitised view of highlights.json and stats.json."""

    def __init__(self, items, repos, login, synthetic=False):
        self.items = items          # ordered list of item dicts
        self.by_id = {i["id"]: i for i in items}
        self.repos = repos          # full name -> {"private": bool}
        self.login = login
        self.synthetic = synthetic


def _as_list(v):
    return [x for x in v if isinstance(x, str)] if isinstance(v, list) else []


def _int(v):
    return v if isinstance(v, int) and not isinstance(v, bool) else 0


def _item(raw):
    ev = raw.get("evidence") if isinstance(raw.get("evidence"), dict) else {}
    return {
        "id": str(raw["id"]),
        "year": str(raw.get("year", "")),
        "kind": clean_text(raw.get("kind", "feature"), 30).lower() or "feature",
        "name": clean_text(raw.get("name_override") or raw.get("name") or "", 120),
        "summary": clean_text(raw.get("summary", ""), 400),
        "your_role": clean_text(raw.get("your_role", ""), 200),
        "evidence": {
            "prs": _as_list(ev.get("prs")), "repos": _as_list(ev.get("repos")),
            "first": str(ev.get("first", "")), "last": str(ev.get("last", "")),
            "pr_count": _int(ev.get("pr_count")), "files": _int(ev.get("files")), "lines": _int(ev.get("lines")),
            "your_commits_in_window": _int(ev.get("your_commits_in_window")),
            "shipped_in_releases": _int(ev.get("shipped_in_releases")),
            "titles": [clean_text(t, 200) for t in _as_list(ev.get("titles"))],
        },
    }


def load_inputs(data_dir):
    h_path = os.path.join(data_dir, "highlights.json")
    s_path = os.path.join(data_dir, "stats.json")
    missing = [n for n, p in (("highlights.json", h_path), ("stats.json", s_path)) if not os.path.exists(p)]
    if missing:
        raise ProfileError("Missing %s in %s. %s" % (" and ".join(missing), data_dir, NEXT_STEP))
    h, s = read_json(h_path), read_json(s_path)
    if not isinstance(h, dict) or not isinstance(h.get("items"), list):
        raise ProfileError("highlights.json has no `items` list. %s" % NEXT_STEP)
    if not isinstance(s, dict):
        raise ProfileError("stats.json is not an object; re-run `aggregate` in the core skill.")
    items = []
    for raw in h["items"]:
        if isinstance(raw, dict) and isinstance(raw.get("id"), str) and raw["id"]:
            items.append(_item(raw))
    if not items:
        raise ProfileError("highlights.json has no confirmed items. Confirm major work in the core skill first "
                           "(`highlights confirm --accept-all`, then `highlights build`).")
    repos = {}
    for full, meta in (s.get("repos") or {}).items():
        repos[str(full)] = {"private": bool(meta.get("private", True)) if isinstance(meta, dict) else True}
    meta = s.get("meta") if isinstance(s.get("meta"), dict) else {}
    return Inputs(items, repos, str(meta.get("login", "")), synthetic=bool(h.get("synthetic")))


def git_numbers(item):
    """The numbers a `git` statement may use for this item, labelled. Everything else must come from the user."""
    e = item["evidence"]
    pr_numbers, title_numbers = set(), set()
    for pid in e["prs"]:
        if "#" in pid:
            pr_numbers.add(pid.rsplit("#", 1)[1])
    for t in e["titles"]:
        title_numbers.update(re.findall(r"\d+", t))
    years = {d[:4] for d in (e["first"], e["last"]) if re.match(r"^\d{4}", d)}
    return {
        "prs": str(e["pr_count"]), "repos": str(len(e["repos"])), "files": str(e["files"]), "lines": str(e["lines"]),
        "your_commits": str(e["your_commits_in_window"]), "releases": str(e["shipped_in_releases"]),
        "years": sorted(years), "pr_numbers": sorted(pr_numbers), "title_numbers": sorted(title_numbers),
    }


def allowed_number_set(item):
    out = set()
    for v in git_numbers(item).values():
        out.update(v if isinstance(v, list) else [v])
    out.add(item["year"])
    return out


def allowed_evidence(item):
    return sorted(set(item["evidence"]["prs"]) | set(item["evidence"]["repos"]))
