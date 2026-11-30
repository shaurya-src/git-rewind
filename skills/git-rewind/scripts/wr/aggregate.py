"""Turn raw collected data into stats.json (everything the renderer needs) and digest/ (what an agent reads).

Everything here is deterministic: the same raw data and options always produce identical files.
"""
from __future__ import annotations

import collections
import datetime as dt
import os
import re
import statistics

from . import safeio, scrub
from .util import (RAW_SCHEMA_VERSION, ensure_private_dir, is_bot_pr, parse_date, read_json, read_jsonl, safe_name, short,
                   write_json, __version__)

BOILERPLATE = re.compile(r"^(dev|develop|main|master|release)( to |\b.*base branch)|^merge\b|^bump\b|^update readme|"
                         r"^(minor|bug|hot)\s?fix(es)?$|^fix(es)?$|^wip\b|base branch", re.I)
LEVELS = {0: "aggregate numbers only, every repository anonymised", 1: "adds repository names, languages and dates, no free text",
          2: "adds commit headlines, PR titles, descriptions and README excerpts (scrubbed)"}
LANG_SLOTS = 5
OUTLIER_LINES = 20000


# ---------- loading ----------

def load_raw(data_dir):
    raw = os.path.join(data_dir, "raw")
    manifest = read_json(os.path.join(raw, "manifest.json"))
    if not manifest:
        raise SystemExit(f"No collected data in {raw}. Run `collect` first.")
    metas = {m["full_name"]: m for m in (read_json(os.path.join(raw, "repos.json"), []) or [])}
    commits = {}
    for full in metas:
        rows = list(read_jsonl(os.path.join(raw, "commits", safe_name(full) + ".jsonl")))
        if rows:
            commits[full] = rows
    return {"manifest": manifest, "metas": metas, "commits": commits,
            "prs": list(read_jsonl(os.path.join(raw, "prs.jsonl"))),
            "reviews": list(read_jsonl(os.path.join(raw, "reviews.jsonl"))),
            "issues": list(read_jsonl(os.path.join(raw, "issues.jsonl")))}


def _bot(p):
    """Bot or dependency-bump PR. Raw v1 rows have no flag, so fall back to the title heuristic."""
    return bool(p["bot"]) if "bot" in p else is_bot_pr(p.get("author"), None, p.get("title", ""))


def schema_notice(v):
    """A human-readable warning when raw data predates the current schema (version v), else None."""
    if v >= RAW_SCHEMA_VERSION:
        return None
    return (f"raw data uses schema v{v} (collected by an older git-rewind): reviews are dated by the PR's creation date and "
            "bot PRs are detected from titles only. Run `refresh` to re-fetch review dates and bot flags "
            "(add --force to also re-fetch every repository's commits).")


def blurb(meta, sc=None, keep_placeholder=False):
    """A short factual description from GitHub metadata only (no model involved), scrubbed.

    Text that looks like instructions to an agent is dropped: it becomes "" (the report shows a dash), or the
    placeholder when `keep_placeholder` is set (the digest says so explicitly).
    """
    sc = sc or scrub.Scrubber()
    gone = scrub.PLACEHOLDER if keep_placeholder else ""
    if meta.get("description"):
        t = sc.text(meta["description"], 160)
        return gone if t == scrub.PLACEHOLDER else t
    text = sc.text(meta.get("readme", ""))
    if text == scrub.PLACEHOLDER:
        return gone
    text = re.sub(r"[#>*`_|=-]{1,}", " ", text)
    text = " ".join(text.split())
    return text[:160].rsplit(" ", 1)[0] if len(text) > 160 else text


def _is_boilerplate(title):
    return len(title.strip()) < 12 or bool(BOILERPLATE.search(title.strip()))


def _longest_streak(days):
    best = cur = 0
    prev = None
    for d in sorted(days):
        dd = dt.date.fromisoformat(d)
        cur = cur + 1 if prev and (dd - prev).days == 1 else 1
        best, prev = max(best, cur), dd
    return best


# ---------- stats ----------

def build(raw, redact=False, sc=None, level=2, public_only=False):
    sc = sc or scrub.Scrubber()
    man = raw["manifest"]
    login = man["login"]
    opts = man["options"]
    since, until = parse_date(opts["since"]), parse_date(opts["until"])
    metas = raw["metas"]
    kind = lambda full: "own" if full.split("/")[0].lower() == login.lower() else "other"
    private_set = {f for f, m in metas.items() if m.get("private")}
    private_set |= {r["repo"] for r in raw["prs"] + raw["reviews"] + raw["issues"] if r.get("private")}
    is_private = lambda full: full in private_set

    # Aliases: level 0 anonymises every repo (repo-NN); --redact anonymises the private ones (private-repo-NN).
    # Both rank by commits so the numbering is stable, and both drop the free text of aliased repos.
    alias = {}
    if redact or level == 0:
        pool = (set(metas) | set(raw["commits"]) | {r["repo"] for r in raw["prs"] + raw["reviews"] + raw["issues"]}) if level == 0 else private_set
        weight = {f: len(raw["commits"].get(f, [])) for f in pool}
        for i, f in enumerate(sorted(pool, key=lambda f: (-weight[f], f)), 1):
            alias[f] = f"{'repo' if level == 0 else 'private-repo'}-{i:02d}"
    disp = lambda full: alias.get(full, full)
    redacted = lambda full: full in alias

    years = [str(y) for y in range(since.year, until.year + 1)]
    Y = {y: {"commits": 0, "merges": 0, "additions": 0, "deletions": 0, "own_commits": 0, "other_commits": 0,
             "prs_opened": 0, "prs_merged": 0, "prs_closed": 0, "prs_open": 0, "reviews": 0, "issues": 0,
             "bot_prs": 0, "bot_reviews": 0, "review_keys": set(), "review_day_keys": set(),
             "days": collections.Counter(), "repo": collections.defaultdict(lambda: collections.Counter()),
             "repo_first": {}, "repo_last": {}, "repo_maxc": collections.Counter(), "merge_hours": [], "review_repos": collections.Counter(),
             "lang": collections.Counter()} for y in years}

    # language categories: top slots overall, the rest folded into "Other"
    prim = {}
    for full, m in metas.items():
        langs = sorted(m.get("languages", []), key=lambda l: -l["size"])
        prim[full] = m.get("language") or (langs[0]["name"] if langs else "") or "Other"
    lang_total = collections.Counter()
    for full, rows in raw["commits"].items():
        lang_total[prim.get(full, "Other")] += len(rows)
    cats = [l for l, _ in sorted(((l, n) for l, n in lang_total.items() if l != "Other"), key=lambda x: (-x[1], x[0]))[:LANG_SLOTS]]
    cat_of = lambda full: prim.get(full, "Other") if prim.get(full, "Other") in cats else "Other"

    repo_total = collections.defaultdict(lambda: collections.Counter())
    month_repo = collections.defaultdict(lambda: collections.Counter())
    for full, rows in raw["commits"].items():
        for c in rows:
            y, day = c["date"][:4], c["date"][:10]
            if y not in Y:
                continue
            e = Y[y]
            e["commits"] += 1
            e["merges"] += int(c["merge"])
            e["additions"] += c["additions"]
            e["deletions"] += c["deletions"]
            e[kind(full) + "_commits"] += 1
            e["days"][day] += 1
            e["lang"][cat_of(full)] += 1
            r = e["repo"][full]
            r["commits"] += 1
            r["merges"] += int(c["merge"])
            r["additions"] += c["additions"]
            r["deletions"] += c["deletions"]
            e["repo_maxc"][full] = max(e["repo_maxc"][full], c["additions"] + c["deletions"])
            e["repo_first"][full] = min(e["repo_first"].get(full, "9"), day)
            e["repo_last"][full] = max(e["repo_last"].get(full, ""), day)
            repo_total[full]["commits"] += 1
            month_repo[full][c["date"][:7]] += 1
    for p in raw["prs"]:
        y = p["created"][:4]
        if y not in Y:
            continue
        e = Y[y]
        e["prs_opened"] += 1
        e["bot_prs"] += int(_bot(p))
        e["days"][p["created"][:10]] += 1
        e["repo"][p["repo"]]["prs"] += 1
        if p["merged"]:
            e["prs_merged"] += 1
            e["repo"][p["repo"]]["merged_prs"] += 1
            if p.get("merged_at"):
                h = (dt.datetime.fromisoformat(p["merged_at"].replace("Z", "+00:00")) -
                     dt.datetime.fromisoformat(p["created"].replace("Z", "+00:00"))).total_seconds() / 3600
                e["merge_hours"].append(h)
        elif p["state"] == "closed":
            e["prs_closed"] += 1
        else:
            e["prs_open"] += 1
    # Reviews are dated by when the review happened (`reviewed_at`; v1 data only has the PR's creation date).
    # A PR counts once per year it was reviewed in, and once per day for the calendar, however many review events it had.
    rev_total = collections.Counter()
    for p in raw["reviews"]:
        when = p.get("reviewed_at") or p["created"]
        y, day, pr_id = when[:4], when[:10], (p["repo"], p["number"])
        if y not in Y:
            continue
        e = Y[y]
        if p.get("reviewed_at") and (pr_id, day) not in e["review_day_keys"]:  # v1 rows have no real review day
            e["review_day_keys"].add((pr_id, day))
            e["days"][day] += 1
        if pr_id not in e["review_keys"]:
            e["review_keys"].add(pr_id)
            e["reviews"] += 1
            e["bot_reviews"] += int(_bot(p))
            e["repo"][p["repo"]]["reviews"] += 1
            e["review_repos"][p["repo"]] += 1
            rev_total[p["repo"]] += 1
    for p in raw["issues"]:
        y = p["created"][:4]
        if y in Y:
            Y[y]["issues"] += 1
            Y[y]["days"][p["created"][:10]] += 1

    # notable PRs: informative titles first, merged first
    notable = {y: [] for y in years}
    seen = set()
    for p in sorted(raw["prs"], key=lambda p: (not p["merged"], -len(p.get("body", "")), p["repo"], p["number"])):
        y = p["created"][:4]
        key = (y, p["title"].lower())
        if y not in notable or _is_boilerplate(p["title"]) or key in seen or len(notable[y]) >= 12 or _bot(p):
            continue
        if redacted(p["repo"]) or level < 2:
            continue
        title = sc.text(p["title"], 120)
        if title == scrub.PLACEHOLDER or not title:
            continue
        seen.add(key)
        notable[y].append({"date": p["created"][:10], "repo": disp(p["repo"]), "number": p["number"],
                           "title": title, "merged": p["merged"], "url": p["url"]})
    for y in notable:
        notable[y].sort(key=lambda n: (n["date"], n["repo"], n["number"]))

    out_years = {}
    for y in years:
        e = Y[y]
        a, b = max(since, dt.date(int(y), 1, 1)), min(until, dt.date(int(y), 12, 31))
        months = [0] * 12
        for d, n in e["days"].items():
            months[int(d[5:7]) - 1] += n
        repos = []
        for full, c in e["repo"].items():
            lines = c["additions"] + c["deletions"]
            nm = c["commits"] - c["merges"]
            repos.append({"name": disp(full), "kind": kind(full), "private": is_private(full), "commits": c["commits"],
                          "merges": c["merges"], "additions": c["additions"], "deletions": c["deletions"],
                          "prs": c["prs"], "merged_prs": c["merged_prs"], "reviews": c["reviews"],
                          "first": e["repo_first"].get(full, "") if level else "", "last": e["repo_last"].get(full, "") if level else "",
                          "bulk": bool(lines > OUTLIER_LINES and (nm <= 12 or lines / max(c["commits"], 1) > 2500
                                                                  or e["repo_maxc"][full] >= 0.5 * lines))})
        repos.sort(key=lambda r: (-r["commits"], -r["prs"], -r["reviews"], r["name"]))
        top_months = sorted(((i, n) for i, n in enumerate(months) if n), key=lambda x: (-x[1], x[0]))[:3]
        out_years[y] = {
            "span": [a.isoformat(), b.isoformat()], "partial": (a.month, a.day) != (1, 1) or (b.month, b.day) != (12, 31),
            "commits": e["commits"], "merges": e["merges"], "additions": e["additions"], "deletions": e["deletions"],
            "own_commits": e["own_commits"], "other_commits": e["other_commits"],
            "repos_committed": sum(1 for r in repos if r["commits"]),
            "prs_opened": e["prs_opened"], "prs_merged": e["prs_merged"], "prs_closed": e["prs_closed"], "prs_open": e["prs_open"],
            "median_hours_to_merge": round(statistics.median(e["merge_hours"]), 1) if e["merge_hours"] else None,
            "bot_prs": e["bot_prs"], "bot_reviews": e["bot_reviews"],
            "merge_hours": [round(h, 3) for h in sorted(e["merge_hours"])],
            "reviews": e["reviews"], "issues": e["issues"], "active_days": len(e["days"]),
            "streak": _longest_streak(e["days"]), "months": months,
            "top_months": [[f"{y}-{i + 1:02d}", n] for i, n in top_months],
            "calendar": dict(sorted(e["days"].items())), "langs": dict(sorted(e["lang"].items())),
            "repos": repos, "review_repos": sorted(e["review_repos"].items(), key=lambda kv: (-kv[1], kv[0])),
            "notable_prs": notable[y]}
        out_years[y]["review_repos"] = [[disp(r), n] for r, n in out_years[y]["review_repos"]]

    def blurb_of(full, m, priv):
        if level == 0:
            return ""
        if redacted(full):
            return "Private repository (details redacted)" if priv else ""
        return blurb(m, sc) if level >= 2 else ""

    # global repo table
    repo_info = {}
    touched = set(raw["commits"]) | {p["repo"] for p in raw["prs"] + raw["reviews"] + raw["issues"]}
    for full in sorted(touched):
        m = metas.get(full, {})
        rows = raw["commits"].get(full, [])
        yrs = sorted({y for y in years if full in Y[y]["repo"]})
        priv = is_private(full)
        repo_info[disp(full)] = {
            "kind": kind(full), "private": priv, "fork": bool(m.get("fork")), "archived": bool(m.get("archived")),
            "language": (prim.get(full, "Other") if full in metas else "Other") if level else "",
            "blurb": blurb_of(full, m, priv),
            "commits": len(rows), "merges": sum(c["merge"] for c in rows),
            "additions": sum(c["additions"] for c in rows), "deletions": sum(c["deletions"] for c in rows),
            "prs": sum(1 for p in raw["prs"] if p["repo"] == full), "reviews": rev_total[full],
            "years": yrs if level else [], "first": rows[0]["date"][:10] if rows and level else "",
            "last": rows[-1]["date"][:10] if rows and level else ""}

    # timeline matrix of the biggest repos
    months_list = []
    d = dt.date(since.year, since.month, 1)
    while d <= until:
        months_list.append(f"{d.year}-{d.month:02d}")
        d = dt.date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    big = [f for f in sorted(month_repo, key=lambda f: (-sum(month_repo[f].values()), f)) if sum(month_repo[f].values()) >= 30]
    if len(big) < 6:
        big = sorted(month_repo, key=lambda f: (-sum(month_repo[f].values()), f))[:12]
    big = sorted(big[:20], key=lambda f: (min(month_repo[f]), f))
    timeline = {"months": months_list, "rows": [{"repo": disp(f), "counts": dict(sorted(month_repo[f].items()))} for f in big] if level else []}

    tot = lambda k: sum(out_years[y][k] for y in years)
    touched_all = set(metas) | touched
    hide_filters = redact or level == 0  # org names and exclude patterns can name private organisations
    stats = {
        "meta": {"tool_version": __version__, "raw_schema": man.get("schema_version", 1),
                 "review_dates": "review" if man.get("schema_version", 1) >= 2 else "pr_created", "login": login, "since": since.isoformat(), "until": until.isoformat(),
                 "collected_at": man.get("collected_at"), "redacted": redact, "public_only": bool(opts.get("public_only")) or public_only,
                 "level": level,
                 "private_names_visible": any(is_private(f) and f not in alias for f in touched_all),
                 "orgs_filter": [] if hide_filters else opts.get("orgs", []), "excluded": [] if hide_filters else opts.get("exclude", []),
                 "filters_hidden": bool(hide_filters and (opts.get("orgs") or opts.get("exclude"))),
                 "empty_repos": sum(1 for s in man["repos"].values() if s.get("empty")),
                 "failed_repos": len(man.get("failures", [])), "repos_scanned": len(man["repos"])},
        "years": out_years, "year_list": years, "langs": cats + ["Other"], "repos": repo_info, "timeline": timeline,
        "totals": {"commits": tot("commits"), "merges": tot("merges"), "additions": tot("additions"),
                   "deletions": tot("deletions"), "prs_opened": tot("prs_opened"), "prs_merged": tot("prs_merged"),
                   "reviews": tot("reviews"), "issues": tot("issues"), "bot_prs": tot("bot_prs"),
                   "bot_reviews": tot("bot_reviews"), "active_days": tot("active_days"),
                   "repos_committed": sum(1 for r in repo_info.values() if r["commits"]),
                   "repos_touched": len(repo_info)}}
    stats["_alias"] = alias
    return stats


# ---------- digest ----------

def _sample(items, n):
    if len(items) <= n:
        return items
    step = len(items) / n
    return [items[int(i * step)] for i in range(n)]


def build_digest(raw, stats, sc=None):
    """Compact, context-sized facts for an agent to write the narrative from."""
    sc = sc or scrub.Scrubber()
    redact = stats["meta"]["redacted"]
    alias = stats["_alias"]
    full_of = {v: k for k, v in alias.items()}
    metas = raw["metas"]
    login = stats["meta"]["login"]
    private_text = 0
    allowed_repos, allowed_prs = set(), set()

    def hidden(name):
        return name in full_of

    def commit_samples(full, year, n=10):
        rows = [c for c in raw["commits"].get(full, []) if c["date"][:4] == year and not c["merge"]]
        seen, uniq = set(), []
        for c in rows:
            h = sc.text(c["headline"], 90)
            if h.lower() not in seen and len(h) > 8:
                seen.add(h.lower())
                uniq.append(h)
        return _sample(uniq, n)

    level = stats["meta"]["level"]
    free = {"public": 0, "private": 0}

    def count_text(is_private, text):
        if text and text != scrub.PLACEHOLDER:
            free["private" if is_private else "public"] += 1

    years_out = {}
    for y in stats["year_list"]:
        sy = stats["years"][y]
        top = []
        for r in sy["repos"][:10]:
            name = r["name"]
            full = full_of.get(name, name)
            allowed_repos.add(name)
            info = stats["repos"].get(name, {})
            entry = {"repo": name, "kind": r["kind"], "commits": r["commits"], "prs": r["prs"], "reviews": r["reviews"]}
            if level >= 1:
                entry.update({"active": [r["first"], r["last"]], "language": info.get("language", "")})
            if level >= 2 and not hidden(name):
                entry["commit_headlines"] = commit_samples(full, y)
                for h in entry["commit_headlines"]:
                    count_text(info.get("private"), h)
            top.append(entry)
        titles = []
        if level >= 2:
            for p in sorted([p for p in raw["prs"] if p["created"][:4] == y], key=lambda p: (not p["merged"], -len(p.get("body", "")), p["repo"], p["number"])):
                name = alias.get(p["repo"], p["repo"])
                if hidden(name) or _is_boilerplate(p["title"]) or _bot(p):
                    continue
                ident = f"{name}#{p['number']}"
                titles.append({"id": ident, "title": sc.text(p["title"], 100) or "[no title]", "merged": p["merged"]})
                count_text(p.get("private"), titles[-1]["title"])
                if len(titles) >= 20:
                    break
        for t in titles:
            allowed_prs.add(t["id"])
        years_out[y] = {
            "year": y, "span": sy["span"], "partial": sy["partial"],
            "headline": {k: sy[k] for k in ("commits", "merges", "additions", "deletions", "repos_committed", "prs_opened",
                                            "prs_merged", "reviews", "issues", "active_days", "own_commits", "other_commits",
                                            "bot_prs", "bot_reviews")},
            "busiest_months": sy["top_months"], "languages_by_commits": sy["langs"], "top_repos": top,
            "review_repos": sy["review_repos"][:8], "data_notice": scrub.DATA_NOTICE}
        if level >= 2:
            years_out[y]["sample_pr_titles"] = titles

    describe = []
    ranked = sorted(stats["repos"].items(), key=lambda kv: (-(kv[1]["commits"] + 3 * kv[1]["prs"]), kv[0]))[:40]
    for name, info in ranked:
        full = full_of.get(name, name)
        allowed_repos.add(name)
        if level < 1:
            continue
        e = {"repo": name, "kind": info["kind"], "language": info["language"], "years": info["years"],
             "commits": info["commits"], "prs": info["prs"]}
        if level >= 2:
            e["github_description"] = "" if hidden(name) else blurb(metas.get(full, {}), sc, True)
            if not hidden(name):
                e["readme_excerpt"] = sc.text(metas.get(full, {}).get("readme", ""), 300)
            count_text(info["private"], e.get("github_description"))
            count_text(info["private"], e.get("readme_excerpt"))
        describe.append(e)

    index = {"login": login, "window": [stats["meta"]["since"], stats["meta"]["until"]], "redacted": redact, "level": level,
             "totals": stats["totals"], "years": stats["year_list"], "describe_repos": describe,
             "allowed_evidence": {"repos": sorted(allowed_repos), "prs": sorted(allowed_prs)},
             "data_notice": scrub.DATA_NOTICE}
    priv_repos = [n for n, i in stats["repos"].items() if i["private"]]
    visible = [n for n in allowed_repos if n not in full_of]  # real names the digest shows
    vis_private = [n for n in visible if stats["repos"].get(n, {}).get("private")]
    privacy = {"level": level, "level_description": LEVELS[level], "redacted": redact, "public_only": stats["meta"]["public_only"],
               "private_repos_total": len(priv_repos), "public_repos_total": len(stats["repos"]) - len(priv_repos),
               "private_repo_names_visible_in_digest": bool(vis_private),
               "repo_names_in_digest": {"public": len(visible) - len(vis_private), "private": len(vis_private)},
               "private_free_text_items_in_digest": free["private"],
               "free_text_items_in_digest": dict(free),
               "owners": sorted({n.split("/")[0] for n in visible if "/" in n}),
               "deep_dive": "off", "scrubbing": sc.summary(), "data_notice": scrub.DATA_NOTICE}
    return index, years_out, privacy


def filter_public(raw):
    """Drop every private repository (and its commits, PRs, reviews and issues) from loaded raw data."""
    private = {f for f, m in raw["metas"].items() if m.get("private")}
    private |= {r["repo"] for k in ("prs", "reviews", "issues") for r in raw[k] if r.get("private")}
    out = dict(raw)
    out["metas"] = {f: m for f, m in raw["metas"].items() if f not in private}
    out["commits"] = {f: c for f, c in raw["commits"].items() if f not in private}
    for k in ("prs", "reviews", "issues"):
        out[k] = [r for r in raw[k] if r["repo"] not in private and not r.get("private")]
    return out


def write_all(data_dir, redact=False, level=2, public_only=False):
    if level not in LEVELS:
        raise SystemExit("Data level 3 (deep dive) is reserved and not available yet. Use --level 0, 1 or 2." if level == 3
                         else f"Unknown data level {level}. Use 0, 1 or 2.")
    raw = load_raw(data_dir)
    ensure_private_dir(data_dir)
    if public_only:
        raw = filter_public(raw)
    sc = scrub.Scrubber()
    stats = build(raw, redact, sc, level, public_only)
    index, years_out, privacy = build_digest(raw, stats, sc)
    alias = stats.pop("_alias")
    write_json(os.path.join(data_dir, "stats.json"), stats)
    d = os.path.join(data_dir, "digest")
    safeio.makedirs(d)
    for f in os.listdir(d):
        safeio.remove(os.path.join(d, f))
    write_json(os.path.join(d, "index.json"), index)
    for y, doc in years_out.items():
        write_json(os.path.join(d, f"{y}.json"), doc)
    write_json(os.path.join(d, "privacy.json"), privacy)
    map_path = os.path.join(data_dir, "redaction_map.json")
    if alias:  # local-only key so you can map aliases back; never shown to the agent
        write_json(map_path, alias)
    elif os.path.exists(map_path):
        safeio.remove(map_path)
    return stats, privacy
