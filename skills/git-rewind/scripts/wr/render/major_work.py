"""The "Major work" section: detected work items with their evidence. Scope and effort signals, never impact."""
from __future__ import annotations

from html import escape as esc

NOTE = "Scope and effort signals detected from git data. They are not a measure of value or impact."
KIND_LABEL = {"feature": "Feature", "migration": "Migration", "infrastructure": "Infrastructure", "tooling": "Tooling",
              "learning": "Learning", "greenfield": "New project", "maintenance": "Maintenance"}
FLAG_LABEL = {"bulk_or_data": "mostly bulk or data changes", "needed_followup_fixes": "needed follow-up fixes", "learning": "practice or training"}


def _short(repo):
    return repo.split("/")[-1]


def _items(hl, year=None):
    return [i for i in (hl or {}).get("items", []) if year is None or i["year"] == year]


def _name(i):
    return i.get("name") or (i["evidence"]["titles"][0] if i["evidence"]["titles"] else _short(i["evidence"]["repos"][0]))


def _facts(i):
    e = i["evidence"]
    parts = []
    if e["pr_count"]:
        parts.append(f"{e['pr_count']} PR{'s' if e['pr_count'] != 1 else ''}")
    parts.append(f"{len(e['repos'])} repo{'s' if len(e['repos']) != 1 else ''}")
    if e["files"]:
        parts.append(f"{e['files']:,} files")
    parts.append(f"{e['lines']:,} lines")
    if e["shipped_in_releases"]:
        parts.append(f"in {e['shipped_in_releases']} release{'s' if e['shipped_in_releases'] != 1 else ''}")
    return " · ".join(parts)


def _dates(i):
    e = i["evidence"]
    return e["first"][:7] if e["first"][:7] == e["last"][:7] else f"{e['first'][:7]} → {e['last'][:7]}"


def _card(i):
    flags = "".join(f'<span class="mw-flag">{esc(FLAG_LABEL.get(f, f))}</span>' for f in i["flags"])
    body = esc(i["summary"]) if i.get("summary") else esc("; ".join(i["evidence"]["titles"][:2]))
    return (f'<div class="mw-card"><div class="mw-top"><span class="mw-kind">{esc(KIND_LABEL.get(i["kind"], i["kind"]))}</span>'
            f'<span class="mw-dates">{esc(_dates(i))}</span></div><div class="mw-name">{esc(_name(i))}</div>'
            f'<div class="mw-body">{body}</div><div class="mw-facts">{esc(_facts(i))} · <code>{esc(", ".join(_short(r) for r in i["evidence"]["repos"][:3]))}</code></div>'
            f'{f"<div>{flags}</div>" if flags else ""}</div>')


def page_html(hl, years):
    blocks = ""
    for y in years:
        its = _items(hl, y)
        if its:
            blocks += f'<h4>{esc(y)}</h4><div class="mw-grid">{"".join(_card(i) for i in its)}</div>'
    if not blocks:
        return ""
    return (f'<section class="page"><div class="sec-h"><div class="eyebrow">Part 1 · The glimpse</div><h2>Major work</h2></div>'
            f'<p class="cap">{esc(NOTE)}</p>{blocks}</section>')


def detail_html(hl, year):
    its = _items(hl, year)
    if not its:
        return ""
    lis = "".join(f'<li><b>{esc(_name(i))}</b> ({esc(KIND_LABEL.get(i["kind"], i["kind"]))}, {esc(_dates(i))}): '
                  f'{esc(i["summary"]) if i.get("summary") else esc("; ".join(i["evidence"]["titles"][:2]))} '
                  f'<span class="d">{esc(_facts(i))}</span></li>' for i in its)
    return f'<h4>Major work</h4><div class="narr"><ul>{lis}</ul></div>'


def markdown_year(hl, year):
    its = _items(hl, year)
    if not its:
        return []
    out = ["Major work (" + NOTE.lower() + "):", ""]
    for i in its:
        desc = i["summary"] if i.get("summary") else "; ".join(i["evidence"]["titles"][:2])
        out.append(f"- **{_name(i)}** ({KIND_LABEL.get(i['kind'], i['kind'])}, {_dates(i)}): {desc} _{_facts(i)}_")
    return out + [""]
