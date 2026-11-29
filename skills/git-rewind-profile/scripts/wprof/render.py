"""Renders a checked draft to plain Markdown. Deterministic: the same draft gives byte-identical files."""
from __future__ import annotations

from .draft import OUTPUT_FILES, TARGETS


def _sentence(text):
    t = text.strip()
    return t if t[-1:] in ".!?" else t + "."


def _short(text, limit=90):
    return text if len(text) <= limit else text[: limit - 3].rstrip() + "..."


def _index(draft):
    statements, order = {}, []
    for iid, body in draft["items"].items():
        if iid.startswith("_"):
            continue
        order.append(iid)
        for st in body["statements"]:
            statements[st["id"]] = dict(st, item=iid)
    return statements, order


def _footer(used):
    mine = ['"%s"' % _short(s["text"]) for s in used if s["provenance"] == "you"]
    line = ("Claims from your own answers (not from git): " + "; ".join(mine) + ".") if mine else \
        "Claims from your own answers (not from git): none."
    return ["---", line,
            "Everything else shows scope and effort from git evidence only. Review for confidentiality before posting. "
            "Delete everything below the line before pasting."]


def _grouped(ids, statements, draft, inputs):
    """Statements grouped under their item label, in the order the target lists them."""
    groups, order = {}, []
    for sid in ids:
        iid = statements[sid]["item"]
        if iid not in groups:
            groups[iid] = []
            order.append(iid)
        groups[iid].append(statements[sid])
    lines = []
    for iid in order:
        lines += ["## %s (%s)" % (draft["items"][iid]["label"].strip(), inputs.by_id[iid]["year"]), ""]
        lines += ["- " + s["text"].strip() for s in groups[iid]] + [""]
    return lines


def build(draft, inputs):
    """Return {file name: text} for the targets listed in the draft."""
    statements, _ = _index(draft)
    out = {}
    for tname in TARGETS:
        spec = draft["targets"].get(tname)
        if spec is None:
            continue
        used, lines = [], []
        if tname == "resume":
            ids = spec["statements"]
            used = [statements[i] for i in ids]
            lines = ["# Resume bullets", ""] + _grouped(ids, statements, draft, inputs)
        elif tname == "linkedin":
            about, exp = spec.get("about") or [], spec.get("experience") or []
            used = [statements[i] for i in about + exp]
            lines = ["# LinkedIn", ""]
            if about:
                lines += ["## About", "", " ".join(_sentence(statements[i]["text"]) for i in about), ""]
            if exp:
                lines += ["## Experience", ""] + ["- " + statements[i]["text"].strip() for i in exp] + [""]
        elif tname == "portfolio":
            lines = ["# Portfolio project cards", ""]
            for card in spec["cards"]:
                ids = card["statements"]
                used += [statements[i] for i in ids]
                lines += ["## %s" % card["title"].strip(), "", " ".join(_sentence(statements[i]["text"]) for i in ids), ""]
        elif tname == "github_readme":
            ids = spec["statements"]
            used = [statements[i] for i in ids]
            lines = ["## What I have worked on", ""] + ["- " + s["text"].strip() for s in used] + [""]
        else:
            ids = spec["statements"]
            used = [statements[i] for i in ids]
            lines = ["# Self-review: major work", ""] + _grouped(ids, statements, draft, inputs)
        out[OUTPUT_FILES[tname]] = "\n".join(lines).rstrip("\n") + "\n\n" + "\n".join(_footer(used)) + "\n"
    return out
