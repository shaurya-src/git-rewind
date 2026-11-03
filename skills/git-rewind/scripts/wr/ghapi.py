"""Thin wrapper over the `gh` CLI. Auth, SSO and tokens stay entirely in gh; we never see them."""
from __future__ import annotations

import json
import os
import subprocess
import time

from .util import log

GH = os.environ.get("GIT_REWIND_GH", "gh")
_RETRY_HINTS = ("rate limit", "secondary rate", "abuse", "502", "503", "504", "timeout",
                "stream error", "connection reset", "eof", "temporarily unavailable")


class GhError(RuntimeError):
    pass


def run(args, stdin=None, retries=4):
    """Run gh, retrying transient failures (rate limits, 5xx) with exponential backoff."""
    last = ""
    for attempt in range(retries + 1):
        try:
            p = subprocess.run([GH] + args, input=stdin, capture_output=True, text=True, timeout=180)
        except FileNotFoundError:
            raise GhError("GitHub CLI `gh` was not found. Install it from https://cli.github.com and run `gh auth login`.")
        except subprocess.TimeoutExpired:
            last = "timeout"
            p = None
        if p is not None:
            if p.returncode == 0:
                return p.stdout
            last = (p.stderr or p.stdout or "").strip()
        transient = any(h in last.lower() for h in _RETRY_HINTS)
        if not transient or attempt == retries:
            raise GhError(last[:500] or "gh failed")
        delay = min(60, 2 ** (attempt + 1))
        log(f"  transient GitHub error, retrying in {delay}s: {last[:80]}")
        time.sleep(delay)


def _split_json_stream(text):
    """`gh api --paginate` prints one JSON document per page; yield each."""
    dec = json.JSONDecoder()
    i, n = 0, len(text)
    while i < n:
        while i < n and text[i].isspace():
            i += 1
        if i >= n:
            break
        obj, i = dec.raw_decode(text, i)
        yield obj


def rest(path, paginate=False):
    """GET a REST path (put query params in the path). Paginated array responses are flattened."""
    args = ["api", path]
    if paginate:
        args.append("--paginate")
    out = run(args)
    if not paginate:
        return json.loads(out)
    items = []
    for page in _split_json_stream(out):
        if isinstance(page, list):
            items.extend(page)
        else:
            items.append(page)
    return items


def rest_headers(path):
    """Return raw response headers (used to read token scopes)."""
    return run(["api", "-i", path])


def graphql(query, variables=None):
    body = json.dumps({"query": query, "variables": variables or {}})
    out = run(["api", "graphql", "--input", "-"], stdin=body)
    data = json.loads(out)
    if data.get("errors") and not data.get("data"):
        raise GhError("; ".join(e.get("message", "?") for e in data["errors"])[:500])
    return data
