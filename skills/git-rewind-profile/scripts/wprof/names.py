"""Name policy: which real names must not appear in the output text.

generalised (default)  none of the real names from the data: repositories (public and private), owners and organisations
                       other than the user's own login, and the project names and PR titles of the items
public_only            private repository names, owners that hold a private repository, and the names and titles of items
                       that touch a private repository; public names may appear
real_names             nothing is blocked, but the draft must record `real_names_confirmed: true`
"""
from __future__ import annotations

import re

POLICIES = ("generalised", "public_only", "real_names")
MIN_NAME = 4
MIN_TITLE = 6
# Single-word repository names that are ordinary words are not matched on their own (they would block normal prose).
GENERIC = frozenset("""docs doc tools tool test tests demo site blog core libs lib util utils config configs infra backend
frontend server client platform service services web app apps api sdk cli data scripts examples example sandbox
playground website admin common shared main""".split())


def _pattern(name):
    parts = [re.escape(p) for p in re.split(r"[-_.\s]+", name.strip()) if p]
    if not parts:
        return None
    body = r"[-_.\s]?".join(parts)
    return re.compile(r"(?<![A-Za-z0-9])" + body + r"(?![A-Za-z0-9])", re.I)


def _add(rules, label, name, min_len):
    name = (name or "").strip()
    if len(name) < min_len:
        return
    rx = _pattern(name)
    if rx is not None:
        rules[name.lower()] = (label, rx)


def name_rules(inputs, policy):
    """List of (name, kind, compiled regex) that must not appear in the output text under `policy`."""
    if policy == "real_names":
        return []
    rules = {}
    login = inputs.login.lower()
    private_owners = set()
    for full, meta in inputs.repos.items():
        owner, _, short = full.partition("/")
        if not short:
            owner, short = "", full
        if policy == "public_only" and not meta["private"]:
            continue
        if meta["private"]:
            private_owners.add(owner)
        _add(rules, "repository", full, MIN_NAME)
        if short.lower() not in GENERIC:
            _add(rules, "repository", short, MIN_NAME)
        if owner and owner.lower() != login and policy == "generalised":
            _add(rules, "owner or organisation", owner, MIN_NAME)
    if policy == "public_only":
        for owner in private_owners:
            if owner and owner.lower() != login:
                _add(rules, "organisation", owner, MIN_NAME)
    for item in inputs.items:
        repos = item["evidence"]["repos"]
        touches_private = any(inputs.repos.get(r, {"private": True})["private"] for r in repos)
        if policy == "public_only" and not touches_private:
            continue
        for r in repos:
            if policy == "public_only" and not inputs.repos.get(r, {"private": True})["private"]:
                continue
            _add(rules, "repository", r, MIN_NAME)
            short = r.split("/")[-1]
            if short.lower() not in GENERIC:
                _add(rules, "repository", short, MIN_NAME)
        _add(rules, "project name", item["name"], MIN_TITLE)
        for t in item["evidence"]["titles"]:
            _add(rules, "PR title", t, MIN_TITLE)
    return sorted((name, label, rx) for name, (label, rx) in rules.items())


def find_names(text, rules):
    return sorted({(name, label) for name, label, rx in rules if rx.search(text)})
