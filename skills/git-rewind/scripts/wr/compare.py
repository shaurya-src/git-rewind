"""Compare two periods (a year or a range of years) using only stats.json.

Reading stats.json (never raw data) keeps this usable after the privacy gate without touching private text.
"""
from __future__ import annotations

import datetime as dt
import re
import statistics

from .util import fmt

CAVEAT = ("Activity is not impact or quality. These numbers count commits, pull requests and reviews; they say nothing "
          "about how important or how good the work was, and they depend on team size, role, project phase and how "
          "work is split into commits and PRs.")


def parse_side(spec, stats):
    """'2024' or '2022..2024' -> (label, [year strings]). Raises SystemExit with a fix-it message on bad input."""
    m = re.fullmatch(r"\s*(\d{4})(?:\s*\.\.\s*(\d{4}))?\s*", spec or "")
    if not m:
        raise SystemExit(f"Cannot read period '{spec}': use a single year like 2024 or a range like 2022..2024.")
    lo, hi = m.group(1), m.group(2) or m.group(1)
    if lo > hi:
        raise SystemExit(f"Period '{spec}' runs backwards: write the earlier year first, e.g. {hi}..{lo}.")
    years = stats["year_list"]
    missing = [str(y) for y in range(int(lo), int(hi) + 1) if str(y) not in years]
    if missing:
        raise SystemExit(f"No data for {', '.join(missing)}: the collected window has {years[0]} to {years[-1]}.")
    label = lo if lo == hi else f"{lo}-{hi}"
    return label, [str(y) for y in range(int(lo), int(hi) + 1)]


def summarize(stats, years):
    ys = [stats["years"][y] for y in years]
    commits = sum(y["commits"] for y in ys)
    lang = {}
    for y in ys:
        for k, n in y["langs"].items():
            lang[k] = lang.get(k, 0) + n
    hours = [h for y in ys for h in y.get("merge_hours", [])]
    if hours:
        median = round(statistics.median(hours), 1)
    elif len(ys) == 1:
        median = ys[0]["median_hours_to_merge"]  # stats written before merge_hours was stored
    else:
        median = None
    days = sum((dt.date.fromisoformat(y["span"][1]) - dt.date.fromisoformat(y["span"][0])).days + 1 for y in ys)
    return {
        "commits": commits, "prs_opened": sum(y["prs_opened"] for y in ys), "prs_merged": sum(y["prs_merged"] for y in ys),
        "reviews": sum(y["reviews"] for y in ys), "active_days": sum(y["active_days"] for y in ys),
        "repos_committed": len({r["name"] for y in ys for r in y["repos"] if r["commits"]}),
        "median_hours_to_merge": median, "days_covered": days, "partial": [y for y, v in zip(years, ys) if v["partial"]],
        "lang_share": {k: 100.0 * n / commits for k, n in lang.items()} if commits else {}}


def _delta(a, b, unit=""):
    if a is None or b is None:
        return "n/a", "n/a"
    d = b - a
    pct = "n/a" if not a else f"{100.0 * d / a:+.0f}%"
    return f"{d:+,.1f}{unit}" if isinstance(d, float) else f"{d:+,}{unit}", pct


def build(stats, a_spec, b_spec):
    """Return (markdown, file_stem)."""
    la, ya = parse_side(a_spec, stats)
    lb, yb = parse_side(b_spec, stats)
    A, B = summarize(stats, ya), summarize(stats, yb)
    rows = [("Commits", "commits", fmt), ("PRs authored", "prs_opened", fmt), ("PRs merged", "prs_merged", fmt),
            ("PRs reviewed", "reviews", fmt), ("Active days", "active_days", fmt),
            ("Repositories committed to", "repos_committed", fmt)]
    out = [f"# Comparison: {la} vs {lb}", "",
           f"_{stats['meta']['login']} · computed from stats.json by git-rewind; no raw data was read_", "",
           f"> {CAVEAT}", ""]
    notes = []
    for label, side in ((la, A), (lb, B)):
        if side["partial"]:
            notes.append(f"{label} is a partial period (partial year: {', '.join(side['partial'])}; {side['days_covered']} days covered "
                         "in all), so raw counts are not comparable with a full year; use the per-30-days rows.")
    if set(ya) & set(yb):
        notes.append("The two periods overlap, so some activity is counted on both sides.")
    if stats["meta"].get("review_dates") == "pr_created":
        notes.append("Reviews in this data are dated by PR creation (older data); run `refresh` and `aggregate` for review dates.")
    out += [f"> **Note:** {n}" for n in notes] + ([""] if notes else [])
    out += [f"| Metric | {la} | {lb} | Change | % |", "|---|--:|--:|--:|--:|"]
    for name, key, f in rows:
        d, p = _delta(A[key], B[key])
        out.append(f"| {name} | {f(A[key])} | {f(B[key])} | {d} | {p} |")
    ma, mb = A["median_hours_to_merge"], B["median_hours_to_merge"]
    d, p = _delta(ma, mb, " h")
    show = lambda v: "n/a" if v is None else f"{v:,.1f} h"
    out.append(f"| Median time to merge (PRs you authored) | {show(ma)} | {show(mb)} | {d} | {p} |")
    if A["partial"] or B["partial"]:
        for name, key in (("Commits per 30 days", "commits"), ("Active days per 30 days", "active_days")):
            va, vb = 30.0 * A[key] / A["days_covered"], 30.0 * B[key] / B["days_covered"]
            d, p = _delta(va, vb)
            out.append(f"| {name} | {va:,.1f} | {vb:,.1f} | {d} | {p} |")
    langs = [k for k in stats["langs"] if A["lang_share"].get(k) or B["lang_share"].get(k)]
    if langs:
        out += ["", "## Language mix", "", "Share of commits by each repository's primary language (percentage points for the change).", "",
                f"| Language | {la} | {lb} | Change |", "|---|--:|--:|--:|"]
        for k in langs:
            sa, sb = A["lang_share"].get(k, 0.0), B["lang_share"].get(k, 0.0)
            out.append(f"| {k} | {sa:.1f}% | {sb:.1f}% | {sb - sa:+.1f} pp |")
    out += ["", "## Reading this", "",
            "- Reviews are counted once per year by review date; bot and dependency-bump PRs are included in these counts.",
            "- Median time to merge uses only your merged PRs, from opening to merge.",
            f"- {CAVEAT}", ""]
    return "\n".join(out), f"compare-{la}-vs-{lb}"
