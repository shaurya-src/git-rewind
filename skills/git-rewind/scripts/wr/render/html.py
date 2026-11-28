"""Assemble the self-contained HTML report (inline SVG + CSS, print-ready for A4)."""
from __future__ import annotations

import datetime as dt
import os
from html import escape as esc

from .. import share
from . import charts as C
from . import major_work
from .charts import fmt

_CSS = open(os.path.join(os.path.dirname(__file__), "style.css"), encoding="utf-8").read()
CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src data:"  # nothing external, no scripts, ever
_WORDS = {1: "A year", 2: "Two years", 3: "Three years", 4: "Four years", 5: "Five years", 6: "Six years"}


def _kpi(v, label, sub=""):
    return f'<div class="kpi"><div class="kv">{v}</div><div class="kl">{esc(label)}</div>' + (f'<div class="ks">{esc(sub)}</div>' if sub else "") + "</div>"


def _active(y):
    return bool(y["commits"] or y["prs_opened"] or y["reviews"] or y["issues"])


def _month_name(ym):
    return f"{C.MONTH_ABBR[int(ym[5:7]) - 1]} {ym[:4]}"


def _repo_line(stats, narr, name):
    return (narr.get("repos", {}).get(name) or stats["repos"].get(name, {}).get("blurb") or "—")


def _has_text(stats, narr, names):
    """False when no repository has a description (data level below 2 and no narrative): the column is left out."""
    return any(_repo_line(stats, narr, n) != "—" for n in names)


def _fallback_highlights(stats, y):
    yy, out = stats["years"][y], []
    if yy["repos"] and yy["repos"][0]["commits"]:
        r = yy["repos"][0]
        out.append(f"Most active repository: {r['name']} ({fmt(r['commits'])} commits).")
    if yy["prs_opened"]:
        out.append(f"{fmt(yy['prs_merged'])} of {fmt(yy['prs_opened'])} pull requests opened were merged.")
    if yy["reviews"]:
        out.append(f"Reviewed {fmt(yy['reviews'])} pull requests from others.")
    if yy["top_months"]:
        m, n = yy["top_months"][0]
        out.append(f"Busiest month: {_month_name(m)} ({fmt(n)} contributions).")
    return out


def _highlights(stats, narr, y):
    n = narr.get("years", {}).get(y)
    if n:
        return [h["text"] for h in n["highlights"]]
    return _fallback_highlights(stats, y)


def _theme(stats, narr, y):
    n = narr.get("years", {}).get(y)
    if n:
        return n["theme"]
    return ""  # no narrative: no theme line (the stats line already says it)


def _paras(text):
    return "".join(f"<p>{esc(p.strip())}</p>" for p in text.split("\n\n") if p.strip())


def _repo_table(stats, narr, y, kind):
    rows = [r for r in stats["years"][y]["repos"] if r["kind"] == kind and (r["commits"] or r["prs"])]
    if not rows:
        return '<p class="none">None in this period.</p>'
    what = _has_text(stats, narr, [r["name"] for r in rows])
    o = ('<table><thead><tr><th>Repository</th><th class="n">Commits</th><th class="n">Lines +/−</th><th class="n">PRs</th>'
         '<th class="n">Rev.</th>' + ("<th>What it is</th>" if what else "") + '</tr></thead><tbody>')
    for r in rows:
        flag = ' <span class="warn" title="mostly bulk/generated changes">⚠</span>' if r["bulk"] else ""
        o += (f'<tr><td><code>{esc(r["name"].split("/")[-1])}</code></td><td class="n">{r["commits"]}</td>'
              f'<td class="n">+{fmt(r["additions"])} / −{fmt(r["deletions"])}{flag}</td><td class="n">{r["prs"]}</td>'
              f'<td class="n">{r["reviews"]}</td>' + (f'<td>{esc(_repo_line(stats, narr, r["name"]))}</td>' if what else "") + '</tr>')
    return o + "</tbody></table>"


def _review_table(y):
    rr = y["review_repos"]
    if not rr:
        return '<p class="none">No reviews recorded.</p>'
    o = '<table class="slim"><thead><tr><th>Repository</th><th class="n">PRs reviewed</th></tr></thead><tbody>'
    for r, n in rr[:8]:
        o += f'<tr><td><code>{esc(r)}</code></td><td class="n">{n}</td></tr>'
    rest = rr[8:]
    if rest:
        o += f'<tr><td><i>{len(rest)} other repos</i></td><td class="n">{sum(n for _, n in rest)}</td></tr>'
    return o + "</tbody></table>"


def _prs_list(y, level=2):
    if not y["notable_prs"]:
        return ('<p class="none">No notable pull requests.</p>' if level >= 2
                else f'<p class="none">Pull request titles are not included at data level {level}.</p>')
    return '<ul class="prs">' + "".join(
        f'<li><span class="d">{esc(p["date"])}</span> <code>{esc(p["repo"].split("/")[-1])}</code> #{p["number"]} {esc(p["title"])}'
        f'{"" if p["merged"] else " <i>(not merged)</i>"}</li>' for p in y["notable_prs"]) + "</ul>"


def build(stats, narr=None, highlights=None):
    narr = narr or {}
    meta, T = stats["meta"], stats["totals"]
    years = [y for y in stats["year_list"] if _active(stats["years"][y])]
    since, until = dt.date.fromisoformat(meta["since"]), dt.date.fromisoformat(meta["until"])
    n_years = max(1, round((until - since).days / 365.25))
    title = (_WORDS.get(n_years, f"{n_years} years") + " of building.")
    cats = stats["langs"]
    cat_colors = C.CAT[:len(cats) - 1] + [C.OTHER]
    nz = sorted(v for y in years for v in stats["years"][y]["calendar"].values() if v > 0)
    q = [nz[int(len(nz) * f)] for f in (.25, .5, .75)] if nz else [1, 2, 3]
    level = lambda v: 0 if v == 0 else 1 if v <= q[0] else 2 if v <= q[1] else 3 if v <= q[2] else 4
    valid = set(stats["timeline"]["months"])
    def theme_html(cls, y):
        t = _theme(stats, narr, y)
        return f'<div class="{cls}">{esc(t)}</div>' if t else ""

    dense = len(stats["year_list"]) > 5  # six calendar years: tighten the glance page so it stays on one sheet
    own_lbl, oth_lbl = "Your repositories", "Others' repositories (orgs, collaborations)"
    days_in_window = (until - since).days + 1
    H = []
    a = H.append
    banner = share.BANNER if share.private_names_visible(stats) else ""
    page_css = (f'@page {{ @bottom-left {{ content: "git-rewind report · {banner}"; font: 8pt -apple-system, "Helvetica Neue", Arial, sans-serif; '
                f'color: #b42318; }} }} @page :first {{ @bottom-left {{ content: none; }} }}') if banner else ""
    a(f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="{CSP}">'
      f'<title>Work report — {esc(meta["login"])}{" — contains private repository names" if banner else ""}</title>'
      f'<meta name="viewport" content="width=device-width,initial-scale=1"><style>{_CSS}{page_css}</style></head><body>')

    note = ("All repository names are anonymised in this report." if meta.get("level", 2) == 0 else
            "Private repositories are anonymised in this report." if meta["redacted"] else (
                "Public repositories only." if meta["public_only"] else ""))
    a(f'''<section class="cover"><div><div class="eyebrow">Work report</div><h1>{esc(title)}</h1>
<p class="cv-sub">Commits, pull requests, reviews and projects of <b>{esc(meta["login"])}</b> — {esc(_month_name(meta["since"][:7]))} to {esc(_month_name(meta["until"][:7]))}.</p>
{f'<p class="cv-note">{esc(note)}</p>' if note else ""}{f'<p class="cv-banner">{esc(banner)}</p>' if banner else ""}</div>
<div class="cv-kpis"><div><b>{fmt(T["commits"])}</b><span>commits</span></div><div><b>{fmt(T["prs_opened"])}</b><span>pull requests</span></div>
<div><b>{fmt(T["reviews"])}</b><span>PRs reviewed</span></div><div><b>{fmt(T["repos_committed"])}</b><span>repositories</span></div></div>
<div class="cv-foot">Generated by git-rewind from GitHub data collected {esc((meta.get("collected_at") or "")[:10])}{f" · {esc(banner)}" if banner else ""}</div></section>''')

    # --- glance
    own_row = [stats["years"][y]["own_commits"] for y in years]
    oth_row = [stats["years"][y]["other_commits"] for y in years]
    cross = next((y for y in years if stats["years"][y]["reviews"] > stats["years"][y]["prs_opened"] > 0), None)
    cap = f"Reviews overtake authoring from {cross}." if cross else "Pull requests opened next to pull requests reviewed."
    tech_rows = [(y, stats["years"][y]["langs"]) for y in years]
    a(f'''<section class="page"><div class="sec-h"><div class="eyebrow">Part 1 · The glimpse</div><h2>At a glance</h2></div>
<div class="kpis">{_kpi(fmt(T["commits"]), "commits", f'+{fmt(T["additions"])} / −{fmt(T["deletions"])} lines')}{_kpi(fmt(T["prs_opened"]), "PRs authored", f'{fmt(T["prs_merged"])} merged')}{_kpi(fmt(T["reviews"]), "PRs reviewed", "others' work")}{_kpi(fmt(T["active_days"]), "active days", f"of {fmt(days_in_window)}")}</div>
<div class="card"><h3>Contributions per month</h3><p class="cap">Commits, PRs and issues opened. Darker is busier.</p>{C.monthheat([(y, stats["years"][y]["months"]) for y in stats["year_list"]], 688, valid, 24 if dense else 32)}</div>
<div class="two"><div class="card"><h3>Commits per year</h3><p class="cap">Your repos vs others' repos.</p>{C.vbars(years, [own_row, oth_row], [C.CAT[0], C.CAT[1]], 336, 170 if dense else 210, ["Yours", "Others'"])}</div>
<div class="card"><h3>Authored vs reviewed PRs</h3><p class="cap">{esc(cap)}</p>{C.gbars(years, [[stats["years"][y]["prs_opened"] for y in years], [stats["years"][y]["reviews"] for y in years]], [C.CAT[0], C.CAT[1]], 336, 170 if dense else 210, ["PRs authored", "PRs reviewed"])}</div></div>
<div class="card"><h3>Tech mix over time</h3><p class="cap">Share of commits by each repository's primary language.</p>{C.stack100(tech_rows, cats, cat_colors, 688, 24 if dense else 30)}</div></section>''')

    # --- story
    cards = ""
    for y in years:
        yy = stats["years"][y]
        small = yy["partial"] and yy["commits"] < 50
        hl = _highlights(stats, narr, y)[:3]
        sub = f'{fmt(yy["commits"])} commits · {yy["prs_opened"]} PRs · {yy["reviews"]} reviews'
        cards += (f'<div class="ycard{" small" if small else ""}"><div class="yc-y">{y}</div>{theme_html("yc-t", y)}'
                  f'<div class="yc-s">{esc(sub)}</div><ul>{"".join(f"<li>{esc(h)}</li>" for h in hl)}</ul></div>')
    arc = narr.get("arc") or []
    arc_html = ('<div class="arc">' + '<i>→</i>'.join(f"<span>{esc(x)}</span>" for x in arc) + "</div>") if arc else ""
    summ = f'<p class="summary">{esc(narr["summary"])}</p>' if narr.get("summary") else ""
    top = sorted(stats["repos"].items(), key=lambda kv: (-kv[1]["commits"], kv[0]))[:10]
    rev = sorted(stats["repos"].items(), key=lambda kv: (-kv[1]["reviews"], kv[0]))[:10]
    a(f'<section class="page"><div class="sec-h"><div class="eyebrow">Part 1 · The glimpse</div><h2>The story</h2></div>{summ}{arc_html}<div class="ycards">{cards}</div></section>')

    # --- timeline
    tl_rows = [(r["repo"], r["counts"]) for r in stats["timeline"]["rows"]]
    months_total = {}
    for y in years:
        for i, n in enumerate(stats["years"][y]["months"]):
            months_total[f"{y}-{i + 1:02d}"] = n
    best_m = max(months_total.items(), key=lambda kv: (kv[1], kv[0])) if months_total else ("", 0)
    share_other = round(100 * sum(stats["years"][y]["other_commits"] for y in years) / max(T["commits"], 1))
    callouts = ""
    if top and top[0][1]["commits"]:
        callouts += f'<div class="co"><b>{fmt(top[0][1]["commits"])}</b><span>commits in <code>{esc(top[0][0].split("/")[-1])}</code>, your biggest repository</span></div>'
    callouts += f'<div class="co"><b>{fmt(best_m[1])}</b><span>contributions in {esc(_month_name(best_m[0]) if best_m[0] else "-")}, your busiest month</span></div>'
    callouts += f'<div class="co"><b>~{share_other}%</b><span>of commits are in repositories you do not own (orgs and collaborations)</span></div>'
    a(f'''<section class="page"><div class="sec-h"><div class="eyebrow">Part 1 · The glimpse</div><h2>Project timeline</h2></div>
<div class="card"><h3>When each major repo was active</h3><p class="cap">Largest repositories, one cell per month, shaded by commits that month (1–4, 5–19, 20–59, 60+).</p>{C.timeline(tl_rows, stats["timeline"]["months"], 688) if tl_rows else '<p class="none">Per-repository dates are not included at data level 0.</p>'}</div>
<div class="callouts">{callouts}</div>
<div class="two"><div class="card"><h3>Top 10 repositories</h3><p class="cap">By commits.</p>{C.hbars([(n.split("/")[-1], i["commits"]) for n, i in top if i["commits"]], 336, C.CAT[0], 23, 150)}</div>
<div class="card"><h3>Where reviews went</h3><p class="cap">PRs reviewed per repository.</p>{C.hbars([(n.split("/")[-1], i["reviews"]) for n, i in rev if i["reviews"]], 336, C.CAT[1], 23, 150)}</div></div></section>''')

    if highlights:
        a(major_work.page_html(highlights, years))

    # --- year pages
    a('<div class="part-divider page"><div class="eyebrow">Part 2</div><h2>Year by year</h2><p>One page per year: key numbers, daily activity, where the time went, and the highlights.</p></div>')
    for y in years:
        yy = stats["years"][y]
        topr = [(r["name"].split("/")[-1], r["commits"]) for r in yy["repos"] if r["commits"]][:8]
        span = f'{yy["span"][0]} → {yy["span"][1]}' if yy["partial"] else ""
        a(f'''<section class="page year"><div class="yhead"><div class="yy">{y}</div>{theme_html("yt", y)}</div>
<div class="kpis five">{_kpi(fmt(yy["commits"]), "commits")}{_kpi(yy["prs_opened"], "PRs authored", f'{yy["prs_merged"]} merged' + (f' · {yy["bot_prs"]} bot' if yy.get("bot_prs") else ""))}{_kpi(yy["reviews"], "PRs reviewed", f'{yy["bot_reviews"]} bot' if yy.get("bot_reviews") else "")}{_kpi(yy["repos_committed"], "repos committed to")}{_kpi(yy["active_days"], "active days", f'longest streak {yy["streak"]}')}</div>
<div class="card"><div class="ch"><h3>Daily activity</h3>{C.calendar_legend()}</div>{C.calendar(y, yy["calendar"], level, since, until)}{f'<p class="cap">Partial year: {esc(span)}</p>' if span else ""}</div>
<div class="two"><div class="card"><h3>Contributions by month</h3>{C.vbars(list("JFMAMJJASOND"), [yy["months"]], [C.CAT[0]], 336, 190, None, False, pad=(34, 12, 22, 6))}</div>
<div class="card"><h3>Top repositories</h3><p class="cap">Commits in {y}.</p>{C.hbars(topr, 336, C.CAT[0], 21, 150)}</div></div>
<div class="card"><h3>Tech mix</h3><p class="cap">Share of {y} commits by repository primary language.</p>{C.stack100([(y, yy["langs"])], cats, cat_colors, 688)}</div>
<div class="card hl"><h3>Highlights</h3><ul>{"".join(f"<li>{esc(h)}</li>" for h in _highlights(stats, narr, y))}</ul></div></section>''')

    # --- details
    a('<div class="part-divider page"><div class="eyebrow">Part 3</div><h2>Detailed breakdown</h2><p>Narrative, repository tables, notable pull requests and review activity for every year, followed by a repository glossary and the methodology.</p></div>')
    prev_small = False
    for y in years:
        yy = stats["years"][y]
        n = narr.get("years", {}).get(y)
        body = ""
        if n:
            body += _paras(n.get("narrative", ""))
            body += "<ul>" + "".join(
                f'<li>{esc(h["text"])} <code>{esc(h["evidence"][0].split("/")[-1])}</code></li>' for h in n["highlights"]) + "</ul>"
        else:
            body += "<ul>" + "".join(f"<li>{esc(h)}</li>" for h in _fallback_highlights(stats, y)) + "</ul>"
        a(f'<section class="detail{" flow" if prev_small else ""}"><h2 class="dy">{y}</h2><div class="narr">{body}</div>{major_work.detail_html(highlights, y) if highlights else ""}'
          f'<h4>{esc(oth_lbl)}</h4>{_repo_table(stats, narr, y, "other")}<h4>{esc(own_lbl)}</h4>{_repo_table(stats, narr, y, "own")}'
          f'<h4>Notable pull requests</h4>{_prs_list(yy, meta.get("level", 2))}<h4>Code review activity</h4>{_review_table(yy)}</section>')
        prev_small = yy["partial"] and yy["commits"] < 50

    gl_what = _has_text(stats, narr, [n for n, i in stats["repos"].items() if i["commits"]])
    gl = ('<table><thead><tr><th>Repository</th><th>Owner</th><th>Vis.</th><th class="n">Commits</th>'
          + ("<th>What it is</th>" if gl_what else "") + '</tr></thead><tbody>')
    for name, i in sorted(stats["repos"].items(), key=lambda kv: (-kv[1]["commits"], kv[0])):
        if not i["commits"]:
            continue
        owner = "you" if i["kind"] == "own" else "other"
        gl += (f'<tr><td><code>{esc(name.split("/")[-1])}</code></td><td>{owner}</td><td>{"private" if i["private"] else "public"}</td>'
               f'<td class="n">{i["commits"]}</td>' + (f'<td>{esc(_repo_line(stats, narr, name))}</td>' if gl_what else "") + '</tr>')
    a(f'<section class="detail"><h2 class="dy" style="font-size:26px">Repository glossary</h2>{gl}</tbody></table></section>')

    lim = []
    if meta.get("review_dates") == "pr_created":
        lim.append("<b>Older data:</b> this data was collected before review dates were recorded, so reviews are dated by the pull request's creation date and are not part of active days. Run <code>refresh</code> and <code>aggregate</code> to fix this.")
    if meta["public_only"]:
        lim.append("<b>Public repositories only:</b> private work is excluded from every number in this report.")
    if meta["redacted"]:
        lim.append("<b>Redacted:</b> private repository names, descriptions, commit messages and PR titles are replaced by aliases.")
    if meta.get("filters_hidden"):
        lim.append("<b>Filters:</b> organisation and exclusion filters were applied; their names are hidden at this privacy setting.")
    if meta["orgs_filter"]:
        lim.append(f"<b>Organisation filter:</b> only your own repos and these orgs: {esc(', '.join(meta['orgs_filter']))}.")
    if meta["excluded"]:
        lim.append(f"<b>Excluded patterns:</b> {esc(', '.join(meta['excluded']))}.")
    if meta["empty_repos"] or meta["failed_repos"]:
        lim.append(f"<b>Skipped:</b> {meta['empty_repos']} empty repositor{'y' if meta['empty_repos'] == 1 else 'ies'} and {meta['failed_repos']} that could not be read (permissions or SSO).")
    a('''<section class="detail meth"><h2 class="dy" style="font-size:26px">Methodology and limits</h2>
<p><b>Source:</b> the GitHub API through the <code>gh</code> CLI, using your own login. Raw data stays on your machine.</p><ul>
<li><b>Commits:</b> authored by you on each repository's default branch within the period. Merge commits are included, so counts overstate hands-on work somewhat.</li>
<li><b>Lines +/−:</b> sum of additions and deletions per commit. ⚠ marks repositories dominated by bulk, generated or vendored changes.</li>
<li><b>PRs authored:</b> pull requests you opened, by creation date; "merged" counts only merged ones.</li>
<li><b>PRs reviewed:</b> pull requests by others that you reviewed, counted once per year by the date of your review (a PR you reviewed in two different years counts in both).</li>
<li><b>Contributions and active days:</b> commits + PRs opened + issues opened + PRs reviewed per day, derived from the data above.</li>
<li><b>Bots and dependency bumps:</b> PRs opened by bot accounts or titled like automated dependency updates still count in the totals, but are counted separately and left out of notable pull requests and the narrative.</li>
<li><b>Tech mix:</b> each repository's GitHub-detected primary language, so it is an approximation.</li>
<li><b>Not captured:</b> unmerged feature-branch commits, deleted repositories, repositories you can no longer access, and commits made under an email not linked to your account.</li>
<li><b>Read with care:</b> counts show activity, not impact or quality. They are a poor measure of how well anyone works.</li>''' + "".join(f"<li>{x}</li>" for x in lim) + '''</ul></section>''')
    if banner:
        a(f'<footer class="doc-banner">{esc(banner)}</footer>')
    a("</body></html>")
    return "\n".join(a_ for a_ in H)
