"""Small shared helpers: JSON/JSONL IO, logging, formatting."""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys

from . import safeio

__version__ = "0.2.0"
RAW_SCHEMA_VERSION = 2  # raw/ layout written by `collect`; 1 (no schema_version in the manifest) = git-rewind 0.1.x

_KNOWN_BOTS = {"dependabot", "renovate", "renovate-bot", "github-actions", "snyk-bot", "greenkeeper", "pre-commit-ci",
               "mergify", "imgbot", "allcontributors", "depfu", "whitesource-bolt-for-github"}
_BUMP_TITLE = re.compile(
    r"^(bump\s+\S+.*\s+from\s+\S+\s+to\s+\S+|bump\s+the\s+.+\s+(group|updates?)|bump\s+\S+\s+and\s+\S+$"
    r"|(chore|build|fix|ci)\((deps|deps-dev|dependencies)\)|update\s+dependency\s|update\s+.+\s+action\s+to\s"
    r"|lock\s+file\s+maintenance|pin\s+dependencies|configure\s+renovate)", re.I)


def log(*parts):
    print(*parts, file=sys.stderr, flush=True)


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def write_json(path, obj):
    """Deterministic JSON (sorted keys) so identical data gives identical files."""
    safeio.write_text(path, json.dumps(obj, indent=1, sort_keys=True, ensure_ascii=False) + "\n")


def read_jsonl(path):
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                yield json.loads(line)


def write_jsonl(path, rows):
    safeio.write_text(path, "".join(json.dumps(r, sort_keys=True, ensure_ascii=False) + "\n" for r in rows))


def safe_name(full_name):
    return full_name.replace("/", "__")


def short(full_name):
    return full_name.split("/")[-1]


def fmt(n):
    return f"{int(n):,}"


def today():
    return dt.date.today()


def parse_date(s):
    return dt.date.fromisoformat(s[:10])


def utcnow_iso():
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def ensure_private_dir(path):
    """Create or adopt the data dir (0700), register it as the write root and make git ignore everything in it."""
    try:
        return safeio.ensure_data_dir(path)
    except safeio.PathError as e:
        raise SystemExit(f"error: {e}")


def is_bot_pr(author=None, author_type=None, title=""):
    """True for PRs opened by a bot account or that look like automated dependency bumps."""
    login = (author or "").lower()
    if author_type == "Bot" or login.endswith("[bot]"):
        return True
    login = login.replace("[bot]", "")
    if login.startswith("app/"):
        login = login[4:]
    return login in _KNOWN_BOTS or bool(_BUMP_TITLE.match((title or "").strip()))
