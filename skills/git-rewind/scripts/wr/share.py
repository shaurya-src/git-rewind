"""Before a report leaves the machine: the private-names banner and `share-check`.

share-check reads the finished HTML and Markdown reports and looks for what should not be published: names of private
repositories (and organisations that only own private ones), email addresses, local file paths and secret-shaped strings.
It prints counts per file and category and never the matched text, so its output is safe to show an agent.
PDFs are not scanned (the text inside is compressed): they are rendered from report.html, so check that file.
"""
from __future__ import annotations

import collections
import html
import os
import re

from . import scrub
from .util import read_json, read_jsonl

BANNER = "Contains private repository names. Do not publish."
_ALIAS = re.compile(r"^(?:private-)?repo-\d+$")
_PATHS = re.compile(r"(?:/Users/|/home/|\b[A-Za-z]:\\Users\\)[^\s<>\"']*")
_EMAIL_CATEGORIES = {"email"}


def private_names_visible(stats):
    """True when the report shows the real name of at least one private repository."""
    meta = stats["meta"]
    if "private_names_visible" in meta:
        return bool(meta["private_names_visible"])
    return bool(not meta.get("redacted") and any(i.get("private") for i in stats["repos"].values()))


def claims_shareable(stats):
    """A report that says it is public-only, redacted or anonymised promises that nothing private is in it."""
    meta = stats["meta"]
    return bool(meta.get("redacted") or meta.get("public_only") or meta.get("level", 2) == 0)


def private_names(data_dir, stats):
    """(full names, short names, organisations that own only private repos) known to be private, from local files only."""
    private, public = set(), set()
    for name, info in stats["repos"].items():
        (private if info.get("private") else public).add(name)
    mapping = read_json(os.path.join(data_dir, "redaction_map.json"), {}) or {}
    raw = os.path.join(data_dir, "raw")
    for m in read_json(os.path.join(raw, "repos.json"), []) or []:
        (private if m.get("private") else public).add(m["full_name"])
    for f in ("prs.jsonl", "reviews.jsonl", "issues.jsonl"):
        for r in read_jsonl(os.path.join(raw, f)):
            (private if r.get("private") else public).add(r["repo"])
    private |= {real for real in mapping if real not in public}
    private = {n for n in private if not _ALIAS.match(n) and n not in public}
    public_short = {n.split("/")[-1].lower() for n in public}
    login = (stats["meta"].get("login") or "").lower()
    shorts = {n.split("/")[-1] for n in private if len(n.split("/")[-1]) >= 3 and n.split("/")[-1].lower() not in public_short}
    public_owners = {n.split("/")[0].lower() for n in public if "/" in n}
    orgs = {n.split("/")[0] for n in private if "/" in n and n.split("/")[0].lower() not in public_owners and n.split("/")[0].lower() != login}
    return {n for n in private if "/" in n}, shorts, orgs


def _text_of(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    if path.endswith(".html"):
        text = re.sub(r"(?is)<style\b.*?</style>|<!--.*?-->", " ", text)
        text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    return text


def _word(name):
    return re.compile(r"(?<![A-Za-z0-9_-])" + re.escape(name) + r"(?![A-Za-z0-9_-])", re.I)


def scan_text(text, full, short, orgs):
    """Counter of finding categories in text (counts only)."""
    found = collections.Counter()
    for kind, names in (("private_repository_name", full | short), ("private_organisation_name", orgs)):
        for n in names:
            found[kind] += len(_word(n).findall(text))
    found["local_path"] += len(_PATHS.findall(text))
    for cat, n in scrub.find_secrets(text).items():
        found["email" if cat in _EMAIL_CATEGORIES else "secret_or_identifier:" + cat] += n
    return +found


def check(data_dir, strict=False):
    """Returns (exit code, report text)."""
    stats = read_json(os.path.join(data_dir, "stats.json"))
    if not stats:
        return 2, "No stats.json: run `aggregate` first."
    report_dir = os.path.join(data_dir, "report")
    files = sorted(os.path.join(report_dir, f) for f in os.listdir(report_dir) if f.endswith((".html", ".md"))) if os.path.isdir(report_dir) else []
    if not files:
        return 2, f"No report files (.html or .md) in {report_dir}. Run `render` first (a PDF alone cannot be scanned)."
    full, short, orgs = private_names(data_dir, stats)
    shareable, visible = claims_shareable(stats), private_names_visible(stats)
    lines, findings, failing = [], 0, False
    for f in files:
        text = _text_of(f)
        found = scan_text(text, full, short, orgs)
        banner = BANNER in text
        has_names = bool(found.get("private_repository_name") or found.get("private_organisation_name"))
        if has_names and not shareable and not banner:
            found["missing_banner"] = 1
        name = os.path.basename(f)
        if found:
            lines.append(f"{name}: " + ", ".join(f"{k} x{n}" for k, n in sorted(found.items())))
        else:
            lines.append(f"{name}: nothing found")
        findings += sum(found.values())
        if found.get("missing_banner"):
            failing = True
        elif found and (strict or shareable):
            failing = True
    if shareable:
        mode = "This report claims to be shareable (public-only, redacted or anonymised), so any finding is an error."
    elif visible:
        mode = f'This report contains private repository names by design and says so ("{BANNER}"). Do not publish it.'
    else:
        mode = "This report does not show private repository names."
    lines += ["", mode, "Checked: private repository and organisation names, emails, local paths, secret-shaped strings. "
              "Counts only; matched text is never printed. PDFs are not scanned: check the HTML they are made from."]
    if failing:
        lines.append(f"FAILED: {findings} finding(s). Fix the cause (redact, public-only, or a lower data level) and render again.")
    else:
        lines.append("OK." if not findings else f"{findings} finding(s) noted; not blocking for an unshared report (use --strict to block).")
    return (1 if failing else 0), "\n".join(lines)
