"""Fully synthetic example: a fictional developer, fictional repositories, fictional impact answers.

Nothing here comes from any real account. `demo` writes these into a separate directory (default ./git-rewind-demo) and
refuses to overwrite real data. The draft below is also the worked example in references/draft-schema.md.
"""
from __future__ import annotations

import copy
import os

from .impact import FILE as IMPACT_FILE
from .util import ProfileError, dumps, read_json, write_demo_input, write_profile_file

DEFAULT_DIR = "git-rewind-demo"
LOGIN, ORG = "sample-dev", "sample-corp"


def _item(ident, year, kind, name, summary, repos, prs, files, lines, commits, shipped, first, last, titles):
    return {"id": ident, "year": year, "kind": kind, "name": name, "summary": summary, "your_role": "", "rank": 1,
            "evidence": {"prs": prs, "repos": repos, "first": first, "last": last, "pr_count": len(prs), "files": files,
                         "lines": lines, "your_commits_in_window": commits, "shipped_in_releases": shipped,
                         "followup_fix_prs": 0, "titles": titles},
            "flags": [], "score": 8.0, "score_parts": {}}


HIGHLIGHTS = {
    "schema": 1, "synthetic": True,
    "note": "Synthetic demo data for a fictional developer.",
    "items": [
        _item("w-2024-a1b2c3", "2024", "feature", "Partner payout flow",
              "Added partner payouts: a request form, status tracking and scheduling, across the payout service and the partner portal.",
              [ORG + "/payout-service", ORG + "/partner-portal"],
              [ORG + "/payout-service#41", ORG + "/payout-service#44", ORG + "/partner-portal#112",
               ORG + "/partner-portal#115", ORG + "/partner-portal#118"],
              62, 4210, 88, 2, "2024-02-05", "2024-04-18",
              ["Add payout request form", "Payout status tracking", "Schedule payouts"]),
        _item("w-2024-d4e5f6", "2024", "migration", "Framework upgrade for the partner portal",
              "Moved the portal to the next major version of its UI framework.",
              [ORG + "/partner-portal"], [ORG + "/partner-portal#130", ORG + "/partner-portal#134", ORG + "/partner-portal#139"],
              48, 3100, 41, 1, "2024-09-02", "2024-10-11", ["Upgrade to the next major framework version"]),
        _item("w-2025-0a1b2c", "2025", "infrastructure", "Autoscaling and alerting",
              "Defined autoscaling and alert rules for the production services as code.",
              [ORG + "/ops-terraform"], [ORG + "/ops-terraform#20", ORG + "/ops-terraform#23"],
              17, 1200, 19, 0, "2025-03-03", "2025-04-02", ["Add autoscaling policy", "Add alert rules"]),
        _item("w-2025-3d4e5f", "2025", "greenfield", "Pixel notes",
              "A new personal project built from scratch.", [LOGIN + "/pixel-notes"], [],
              0, 9200, 140, 0, "2025-06-01", "2025-11-20", []),
        _item("w-2025-6a7b8c", "2025", "tooling", "Release notes generator",
              "A command-line tool that drafts release notes from merged pull requests.",
              [LOGIN + "/release-notes-cli"], [LOGIN + "/release-notes-cli#3", LOGIN + "/release-notes-cli#5"],
              9, 640, 23, 0, "2025-07-14", "2025-08-02", ["Draft notes from merged pull requests"]),
    ],
}

STATS = {
    "meta": {"login": LOGIN, "synthetic": True},
    "repos": {
        ORG + "/payout-service": {"private": True}, ORG + "/partner-portal": {"private": True},
        ORG + "/ops-terraform": {"private": True},
        LOGIN + "/pixel-notes": {"private": False}, LOGIN + "/release-notes-cli": {"private": False},
    },
}

ANSWERS = {
    "w-2024-a1b2c3": {"who_used": "Used by finance staff at partner companies to request payouts and check their status.",
                      "how_many": "About 300 partners were onboarded in the first quarter after launch."},
    "w-2024-d4e5f6": {"improved": "Page load time dropped by about 35 percent on the main screens, and we stopped depending on an unsupported library."},
    "w-2025-6a7b8c": {"time_saved": "It saves the team roughly 2 hours on every release."},
}
SKIPPED = ["w-2025-0a1b2c"]


def _st(sid, text, prov, ref):
    d = {"id": sid, "text": text, "provenance": prov}
    d["evidence" if prov == "git" else "impact_ref"] = ref
    return d


PAYOUT, MIGR, INFRA, GREEN, TOOL = "w-2024-a1b2c3", "w-2024-d4e5f6", "w-2025-0a1b2c", "w-2025-3d4e5f", "w-2025-6a7b8c"

DRAFT = {
    "version": 1, "name_policy": "generalised", "real_names_confirmed": False,
    "tone": "plain", "length": "short", "role_context": "Software engineer on a small product team.",
    "items": {
        PAYOUT: {"label": "Payout integration for business partners", "statements": [
            _st("a1", "Built a payout flow for business partners across two services: request form, status tracking and scheduling",
                "git", [ORG + "/payout-service#41", ORG + "/partner-portal#112"]),
            _st("a2", "Delivered across five pull requests touching 62 files during 2024", "git", [ORG + "/partner-portal#115"]),
            _st("a3", "Used by finance staff at partner companies, with about 300 partners onboarded in the first quarter",
                "you", ["who_used", "how_many"])]},
        MIGR: {"label": "Framework upgrade for a partner-facing web app", "statements": [
            _st("b1", "Moved a web app to the next major version of its UI framework in three pull requests", "git",
                [ORG + "/partner-portal#130"]),
            _st("b2", "Page load time dropped by about 35% on the main screens, and the app no longer depended on an unsupported library",
                "you", "improved")]},
        INFRA: {"label": "Automatic scaling and alert rules as code", "statements": [
            _st("c1", "Set up automatic scaling and alert rules for production services as infrastructure code", "git", [ORG + "/ops-terraform#20"]),
            _st("c2", "Changed 17 files in two pull requests during 2025", "git", [ORG + "/ops-terraform#23"])]},
        GREEN: {"label": "Personal note-taking web app", "statements": [
            _st("d1", "Designed and built a small note-taking web app from scratch as a personal project, with 140 commits during 2025",
                "git", [LOGIN + "/pixel-notes"])]},
        TOOL: {"label": "Release notes automation", "statements": [
            _st("e1", "Wrote a command-line tool that drafts release notes from merged pull requests", "git", [LOGIN + "/release-notes-cli#3"]),
            _st("e2", "Saved the team about two hours on every release", "you", "time_saved")]},
    },
    "targets": {
        "resume": {"statements": ["a1", "a3", "b1", "b2", "c1", "d1", "e1", "e2"]},
        "linkedin": {"about": ["a1", "a3"], "experience": ["b1", "b2", "c1", "e1", "e2"]},
        "portfolio": {"cards": [
            {"item": PAYOUT, "title": "Payout integration for business partners", "statements": ["a1", "a3"]},
            {"item": TOOL, "title": "Release notes automation", "statements": ["e1", "e2"]},
            {"item": GREEN, "title": "Personal note-taking web app", "statements": ["d1"]}]},
        "github_readme": {"statements": ["d1", "e1", "c1"]},
        "self_review": {"statements": ["a1", "a2", "a3", "b1", "b2", "c1", "c2", "d1", "e1", "e2"]},
    },
}


def impact_doc():
    items = {i: {"provided_by": "user", "status": "answered", "answers": dict(a)} for i, a in ANSWERS.items()}
    items.update({i: {"provided_by": "user", "status": "skipped", "answers": {}} for i in SKIPPED})
    return {"version": 1, "items": items}


def run(data_dir):
    """Write the synthetic inputs, impact answers and draft into `data_dir` (never over real data)."""
    for name in ("highlights.json", "stats.json"):
        existing = read_json(os.path.join(data_dir, name))
        if existing is not None and not (isinstance(existing, dict) and existing.get("synthetic") or
                                         isinstance(existing, dict) and isinstance(existing.get("meta"), dict) and existing["meta"].get("synthetic")):
            raise ProfileError("%s in %s is not synthetic demo data; refusing to overwrite it. Use an empty directory with --dir." % (name, data_dir))
    write_demo_input(data_dir, "highlights.json", dumps(HIGHLIGHTS))
    write_demo_input(data_dir, "stats.json", dumps(STATS))
    write_profile_file(data_dir, IMPACT_FILE, dumps(impact_doc()))
    write_profile_file(data_dir, "draft.json", dumps(copy.deepcopy(DRAFT)))
