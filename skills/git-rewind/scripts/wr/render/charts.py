"""Dependency-free inline SVG charts.

Palette: Okabe-Ito based categorical colours (colour-blind safe ordering, validated for adjacent-pair
separation) and a one-hue blue sequential ramp. Labels and legends always carry identity, not colour alone.
"""
from __future__ import annotations

import datetime as dt
from html import escape as esc

INK, INK2, MUTED, GRID = "#0b0b0b", "#52514e", "#85837c", "#e6e4de"
CAT = ["#0072B2", "#D55E00", "#009E73", "#E69F00", "#CC79A7"]
OTHER = "#b8b6ae"
SEQ = ["#eceae6", "#c6dcef", "#8dbbe0", "#3f8fcb", "#14558f"]
MONTH_ABBR = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def fmt(n):
    return f"{int(n):,}"


def T(x, y, s, size=11, fill=INK2, anchor="start", weight=400):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" '
            f'font-weight="{weight}">{esc(str(s))}</text>')


def _top_rounded(x, y, w, h, r, fill):
    r = min(r, w / 2, h)
    if h <= 0:
        return ""
    return (f'<path d="M{x:.1f},{y + h:.1f} V{y + r:.1f} Q{x:.1f},{y:.1f} {x + r:.1f},{y:.1f} H{x + w - r:.1f} '
            f'Q{x + w:.1f},{y:.1f} {x + w:.1f},{y + r:.1f} V{y + h:.1f} Z" fill="{fill}"/>')


def _nice_step(mx):
    for s in (1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 5000):
        if mx <= s * 4:
            return s
    return 10000


def legend(items, x, y, gap=18):
    out, cx = "", x
    for name, col in items:
        out += f'<rect x="{cx}" y="{y - 9}" width="10" height="10" rx="2" fill="{col}"/>' + T(cx + 15, y, name, 10.5, INK2)
        cx += 15 + len(name) * 5.9 + gap
    return out


def _axis(top, l, t, w, h, r, fmtv=fmt):
    out = ""
    for i in range(5):
        v = top * i / 4
        y = t + h - (v / top * h)
        out += f'<line x1="{l}" x2="{w - r}" y1="{y:.1f}" y2="{y:.1f}" stroke="{GRID}"/>' + T(l - 6, y + 3.5, fmtv(int(v)), 9.5, MUTED, "end")
    return out


def _top(mx):
    """Axis maximum: four equal integer steps that cover the data."""
    return 4 * _nice_step(max(mx, 1))


def vbars(cats, series, colors, w, h, names=None, totals=True, pad=(34, 24, 22, 20)):
    l, t, b, r = pad
    pw, ph = w - l - r, h - t - b
    mx = max([sum(s[i] for s in series) for i in range(len(cats))] + [1])
    top = _top(mx)
    o = f'<svg viewBox="0 0 {w} {h}" width="100%" role="img">'
    if names:
        o += legend(list(zip(names, colors)), l, 12)
    o += _axis(top, l, t, w, ph, r)
    slot = pw / max(len(cats), 1)
    bw = min(46, slot * 0.62)
    for i, cn in enumerate(cats):
        x = l + slot * i + (slot - bw) / 2
        acc, tot = 0, sum(s[i] for s in series)
        for j, s in enumerate(series):
            v = s[i]
            if v <= 0:
                continue
            hh = v / top * ph
            y = t + ph - (acc + v) / top * ph
            gap = 2 if acc > 0 else 0
            last = all(series[k][i] <= 0 for k in range(j + 1, len(series)))
            hh2 = hh - gap if hh > gap else hh
            o += _top_rounded(x, y, bw, hh2, 4, colors[j]) if last else f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{max(hh2, .5):.1f}" fill="{colors[j]}"/>'
            acc += v
        if totals and tot > 0:
            o += T(x + bw / 2, t + ph - acc / top * ph - 5, fmt(tot), 10.5, INK, "middle", 600)
        o += T(x + bw / 2, h - b + 15, cn, 10.5, INK2, "middle")
    return o + "</svg>"


def gbars(cats, series, colors, w, h, names):
    l, t, b, r = 34, 24, 22, 10
    pw, ph = w - l - r, h - t - b
    top = _top(max([max(s) for s in series] + [1]))
    o = f'<svg viewBox="0 0 {w} {h}" width="100%">' + legend(list(zip(names, colors)), l, 12) + _axis(top, l, t, w, ph, r)
    slot = pw / max(len(cats), 1)
    bw = min(20, slot * 0.34)
    for i, cn in enumerate(cats):
        for j, s in enumerate(series):
            x = l + slot * i + slot / 2 + (j - len(series) / 2) * (bw + 2) + 1
            hh = s[i] / top * ph
            if s[i] > 0:
                o += _top_rounded(x, t + ph - hh, bw, hh, 4, colors[j]) + T(x + bw / 2, t + ph - hh - 4, s[i], 9.5, INK, "middle", 600)
        o += T(l + slot * i + slot / 2, h - b + 15, cn, 10.5, INK2, "middle")
    return o + "</svg>"


def hbars(items, w, color=CAT[0], rowh=22, lab=170):
    if not items:
        return ""
    mx = max(v for _, v in items) or 1
    h = rowh * len(items) + 6
    bw = w - lab - 48
    o = f'<svg viewBox="0 0 {w} {h}" width="100%">'
    for i, (n, v) in enumerate(items):
        y = i * rowh + 3
        ww = max(v / mx * bw, 2)
        label = n if len(n) <= 26 else n[:25] + "…"
        o += (T(lab - 8, y + rowh * 0.62, label, 10.5, INK2, "end")
              + f'<path d="M{lab},{y + 3} H{lab + ww - 4} Q{lab + ww},{y + 3} {lab + ww},{y + 7} V{y + rowh - 11} Q{lab + ww},{y + rowh - 7} {lab + ww - 4},{y + rowh - 7} H{lab} Z" fill="{color}"/>'
              + T(lab + ww + 6, y + rowh * 0.62, fmt(v), 10.5, INK, "start", 600))
    return o + "</svg>"


def stack100(rows, cats, colors, w, rh=30):
    lab, bw = 44, w - 50
    h = rh * len(rows) + 28
    o = f'<svg viewBox="0 0 {w} {h}" width="100%">' + legend(list(zip(cats, colors)), lab, 12, 12)
    for i, (y, cnt) in enumerate(rows):
        tot = sum(cnt.values()) or 1
        yy, x = 26 + i * rh, lab
        o += T(lab - 8, yy + 16, y, 11, INK2, "end", 600)
        for c, col in zip(cats, colors):
            v = cnt.get(c, 0)
            if not v:
                continue
            ww = v / tot * bw
            o += f'<rect x="{x:.1f}" y="{yy}" width="{max(ww - 2, 1):.1f}" height="22" rx="3" fill="{col}"/>'
            if ww > 34:
                o += T(x + (ww - 2) / 2, yy + 15, f"{round(100 * v / tot)}%", 10, INK, "middle", 600)
            x += ww
    return o + "</svg>"


def monthheat(rows, w, valid, ch=32):
    """rows: [(year, [12 values])]; valid: set of 'YYYY-MM' inside the window."""
    l = 44
    cw = (w - l) / 12
    h = ch * len(rows) + 30
    mx = max([v for _, vals in rows for v in vals] + [1])
    qs = [mx * .12, mx * .3, mx * .55]
    lv = lambda v: 0 if v == 0 else 1 if v <= qs[0] else 2 if v <= qs[1] else 3 if v <= qs[2] else 4
    o = f'<svg viewBox="0 0 {w} {h}" width="100%">'
    for m, mn in enumerate(MONTH_ABBR):
        o += T(l + cw * m + cw / 2, 12, mn, 10, MUTED, "middle")
    for i, (y, vals) in enumerate(rows):
        o += T(l - 8, 22 + i * ch + ch / 2 + 4, y, 11, INK2, "end", 600)
        for m in range(12):
            x, yy = l + cw * m + 1, 22 + i * ch + 1
            if f"{y}-{m + 1:02d}" not in valid:
                o += f'<rect x="{x:.1f}" y="{yy}" width="{cw - 2:.1f}" height="{ch - 2}" rx="4" fill="none" stroke="{GRID}" stroke-dasharray="2 3"/>'
                continue
            v = vals[m]
            L = lv(v)
            o += (f'<rect x="{x:.1f}" y="{yy}" width="{cw - 2:.1f}" height="{ch - 2}" rx="4" fill="{SEQ[L]}"/>'
                  + T(l + cw * m + cw / 2, 22 + i * ch + ch / 2 + 4, v, 10.5, "#fff" if L >= 3 else INK, "middle", 600))
    return o + "</svg>"


def calendar(year, days, level, since, until, w=688):
    """GitHub-style daily grid for one calendar year. `days` maps ISO date -> contributions."""
    start, end = dt.date(int(year), 1, 1), dt.date(int(year), 12, 31)
    off = (start.weekday() + 1) % 7
    cell, g = (w - 34) / 54, 2.2
    h = 7 * cell + 34
    o = f'<svg viewBox="0 0 {w} {h:.0f}" width="100%">'
    for di, dn in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
        o += T(0, 18 + di * cell + cell * .75, dn, 9, MUTED)
    d, lastm = start, -1
    while d <= end:
        idx = (d - start).days + off
        x, yy = 34 + (idx // 7) * cell, 18 + (idx % 7) * cell
        if d.month != lastm and d.day <= 7 and idx % 7 <= 3:
            o += T(x, 10, d.strftime("%b"), 9.5, MUTED)
            lastm = d.month
        k = d.isoformat()
        if since <= d <= until:
            o += f'<rect x="{x:.1f}" y="{yy:.1f}" width="{cell - g:.1f}" height="{cell - g:.1f}" rx="2.2" fill="{SEQ[level(days.get(k, 0))]}"/>'
        else:
            o += f'<rect x="{x:.1f}" y="{yy:.1f}" width="{cell - g:.1f}" height="{cell - g:.1f}" rx="2.2" fill="none" stroke="{GRID}" stroke-width=".7"/>'
        d += dt.timedelta(1)
    return o + "</svg>"


def calendar_legend():
    o = '<svg viewBox="0 0 200 18" width="150">' + T(0, 12, "Less", 9.5, MUTED)
    for i, c in enumerate(SEQ):
        o += f'<rect x="{30 + i * 16}" y="2" width="12" height="12" rx="2.5" fill="{c}"/>'
    return o + T(30 + 5 * 16 + 2, 12, "More", 9.5, MUTED) + "</svg>"


def timeline(rows, months, w):
    """rows: [(repo, {month: commits})]."""
    lab = 190
    n = max(len(months), 1)
    cw, rh = (w - lab - 4) / n, 19
    h = rh * len(rows) + 34
    o = f'<svg viewBox="0 0 {w} {h}" width="100%">'
    for i, mo in enumerate(months):
        if mo.endswith("-01"):
            o += T(lab + i * cw, 10, mo[:4], 10, INK2, "start", 600) + f'<line x1="{lab + i * cw:.1f}" x2="{lab + i * cw:.1f}" y1="14" y2="{h - 4}" stroke="{GRID}"/>'
    for j, (repo, counts) in enumerate(rows):
        y = 22 + j * rh
        name = repo.split("/")[-1]
        o += T(lab - 8, y + 12, name if len(name) <= 28 else name[:27] + "…", 10.5, INK2, "end", 500)
        for i, mo in enumerate(months):
            v = counts.get(mo, 0)
            if v:
                o += f'<rect x="{lab + i * cw:.1f}" y="{y + 1}" width="{max(cw - 1, 1):.1f}" height="{rh - 4}" rx="1.5" fill="{SEQ[1 if v < 5 else 2 if v < 20 else 3 if v < 60 else 4]}"/>'
    return o + "</svg>"
