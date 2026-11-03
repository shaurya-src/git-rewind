"""Environment checks, each with a concrete fix."""
from __future__ import annotations

import shutil
import sys

from . import ghapi
from .render import pdf


def check():
    results = []

    def add(name, ok, detail, fix=""):
        results.append({"check": name, "ok": ok, "detail": detail, "fix": fix})

    add("python", sys.version_info >= (3, 9), sys.version.split()[0], "Install Python 3.9 or newer.")
    gh_path = shutil.which(ghapi.GH)
    add("gh installed", bool(gh_path), gh_path or "not found", "Install the GitHub CLI: https://cli.github.com")
    login = None
    if gh_path:
        try:
            login = ghapi.rest("user")["login"]
            add("gh authenticated", True, f"logged in as {login}")
        except ghapi.GhError as e:
            add("gh authenticated", False, str(e)[:120], "Run `gh auth login` (choose HTTPS or SSH, web browser flow).")
        if login:
            try:
                scopes = [l for l in ghapi.rest_headers("user").splitlines() if l.lower().startswith("x-oauth-scopes")]
                have = scopes[0].split(":", 1)[1].replace(" ", "").split(",") if scopes else []
                need_repo = "repo" in have
                add("private repo access", need_repo or not scopes,
                    "token scopes: " + (", ".join(have) or "unknown (fine-grained token?)"),
                    "To include private repositories run `gh auth refresh -s repo -s read:org`, or use --public-only.")
            except ghapi.GhError:
                add("private repo access", True, "could not read token scopes (skipped)")
    b = pdf.find_browser()
    add("pdf browser", bool(b), b or "none found (HTML and Markdown still work)",
        "Install Google Chrome, Chromium or Edge, or set GIT_REWIND_BROWSER to its path.")
    return results


def format_results(results):
    lines = []
    for r in results:
        mark = "ok  " if r["ok"] else "FAIL"
        lines.append(f"[{mark}] {r['check']}: {r['detail']}")
        if not r["ok"] and r["fix"]:
            lines.append(f"        fix: {r['fix']}")
    return "\n".join(lines)
