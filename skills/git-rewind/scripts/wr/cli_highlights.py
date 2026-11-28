"""`highlights` commands. Kept apart from cli.py; registered with `register(sub)`."""
from __future__ import annotations

import json
import os

from . import consent, highlights as hl
from .util import ensure_private_dir, read_json, write_json


def _dir(args):
    ensure_private_dir(args.dir)  # registers the data directory with safeio before anything is written
    return args.dir


def cmd_detect(args):
    doc = hl.run_detect(_dir(args), top=args.keep_per_year)
    per_year = {}
    for it in doc["items"]:
        per_year[it["year"]] = per_year.get(it["year"], 0) + 1
    print(f"Detected {len(doc['items'])} candidate work items ({len(doc['milestones'])} release PRs set aside as milestones).")
    print("Candidates per year: " + ", ".join(f"{y}: {n}" for y, n in sorted(per_year.items())))
    print("Next: `highlights list` to review them, then `highlights confirm --accept-all` (or choose).")
    return 0


def cmd_list(args):
    consent.require(_dir(args))
    doc = hl.load_candidates(_dir(args))
    rows = [i for i in doc["items"] if (not args.year or i["year"] == args.year) and (args.all or i["rank"] <= args.top)]
    if not rows:
        print("No candidates for that selection.")
        return 0
    print("Scope and effort signals detected from git data. Not a measure of value or impact.\n")
    cur = None
    for it in rows:
        if it["year"] != cur:
            cur = it["year"]
            print(f"== {cur} ==")
        e = it["evidence"]
        title = (e["titles"][0] if e["titles"] else e["repos"][0])[:56]
        flags = (" [" + ", ".join(it["flags"]) + "]") if it["flags"] else ""
        print(f"  {it['id']}  #{it['rank']:<2} {it['kind']:<14} {e['pr_count']:>2} PRs {len(e['repos'])} repos {e['files']:>4} files "
              f"{e['lines']:>6} lines  {title}{flags}")
    return 0


def _kv(items):
    out = {}
    for x in items or []:
        if "=" not in x:
            raise SystemExit(f"--rename expects ID=NAME, got: {x}")
        k, v = x.split("=", 1)
        out[k.strip()] = v.strip()
    return out


def cmd_confirm(args):
    consent.require(_dir(args))
    merge = [[x.strip() for x in g.split(",") if x.strip()] for g in (args.merge or [])]
    items = hl.confirm(_dir(args), accept_all=args.accept_all, keep=args.keep, drop=args.drop, merge=merge,
                       rename=_kv(args.rename), top=args.top)
    path = hl.write_digest(_dir(args))
    print(f"Confirmed {len(items)} work items. Evidence for the agent written to {os.path.relpath(path)}.")
    return 0


def cmd_template(args):
    consent.require(_dir(args))
    print(hl.template(_dir(args)))
    return 0


def cmd_check(args):
    consent.require(_dir(args))
    conf = hl.load_confirmed(_dir(args))
    described = read_json(os.path.join(_dir(args), "highlights", "described.json"))
    if described is None:
        print("No highlights/described.json found.")
        return 1
    errors = hl.validate(described, conf["items"])
    hard = [e for e in errors if "missing (the report" not in e]
    for e in errors:
        print(("error: " if e in hard else "warning: ") + e)
    print("described.json is valid." if not hard else f"{len(hard)} error(s): fix described.json and run this check again.")
    return 1 if hard else 0


def cmd_build(args):
    consent.require(_dir(args))
    doc = hl.build(_dir(args))
    print(f"highlights.json written with {len(doc['items'])} items (descriptions from the agent: "
          f"{sum(1 for i in doc['items'] if i['described_by_agent'])}).")
    return 0


def register(sub):
    sp = sub.add_parser("highlights", help="detect, confirm and describe the major pieces of work")
    hs = sp.add_subparsers(dest="hcmd", required=True)

    def common(p):
        p.add_argument("--dir", default="git-rewind-data", help="data directory")

    p = hs.add_parser("detect", help="find candidate work items in the collected data (prints counts only)")
    common(p)
    p.add_argument("--keep-per-year", type=int, default=hl.KEEP_PER_YEAR)
    p.set_defaults(fn=cmd_detect)
    p = hs.add_parser("list", help="show the candidates (this prints PR titles: for you to review)")
    common(p)
    p.add_argument("--year")
    p.add_argument("--top", type=int, default=8)
    p.add_argument("--all", action="store_true", help="include candidates below the top ones")
    p.set_defaults(fn=cmd_list)
    p = hs.add_parser("confirm", help="record your decisions; --accept-all keeps the top ones")
    common(p)
    p.add_argument("--accept-all", action="store_true")
    p.add_argument("--top", type=int, default=8)
    p.add_argument("--keep", nargs="+")
    p.add_argument("--drop", nargs="+")
    p.add_argument("--merge", action="append", help="comma-separated ids to merge into the first (repeatable)")
    p.add_argument("--rename", action="append", help="ID=NAME (repeatable)")
    p.set_defaults(fn=cmd_confirm)
    p = hs.add_parser("template", help="write highlights/described.template.json for the agent to fill")
    common(p)
    p.set_defaults(fn=cmd_template)
    p = hs.add_parser("check", help="validate highlights/described.json against the evidence")
    common(p)
    p.set_defaults(fn=cmd_check)
    p = hs.add_parser("build", help="merge confirmed items and descriptions into highlights.json for the report")
    common(p)
    p.set_defaults(fn=cmd_build)
