"""Small shared helpers: JSON/JSONL IO, logging, formatting."""
from __future__ import annotations

import datetime as dt
import json
import os
import sys

__version__ = "0.1.0"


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
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1, sort_keys=True, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)


def read_jsonl(path):
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                yield json.loads(line)


def write_jsonl(path, rows):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, sort_keys=True, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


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
    """Create the data dir and make git ignore everything in it (it holds private work data)."""
    os.makedirs(path, exist_ok=True)
    gi = os.path.join(path, ".gitignore")
    if not os.path.exists(gi):
        with open(gi, "w") as f:
            f.write("# git-rewind data may contain private repo names and commit messages\n*\n")
