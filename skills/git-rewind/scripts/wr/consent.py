"""The privacy gate as code: the Data Flow Card, the consent record, and the checks that refuse to go on without it.

consent.json ties a decision (level and choice) to the exact digest it was made for: if `aggregate` runs again and the
digest changes, the old consent no longer applies and the narrative steps refuse until the user confirms again.
"""
from __future__ import annotations

import hashlib
import os

from .util import ensure_private_dir, read_json, utcnow_iso, write_json, __version__

CHOICES = ("continue", "redact", "public-only", "stats-only")


def path(data_dir):
    return os.path.join(data_dir, "consent.json")


def digest_hash(data_dir):
    """sha256 over the names and bytes of every file in digest/, in name order. None if there is no digest."""
    d = os.path.join(data_dir, "digest")
    if not os.path.isdir(d):
        return None
    h = hashlib.sha256()
    for name in sorted(os.listdir(d)):
        if name == "highlights.json":
            # Written after consent, from the same level-2 text (PR titles) the card already counts; it does not widen what the
            # model sees, and writing it requires consent in the first place (see cli_highlights).
            continue
        with open(os.path.join(d, name), "rb") as f:
            h.update(name.encode() + b"\0" + f.read() + b"\0")
    return h.hexdigest()


def _privacy(data_dir):
    p = read_json(os.path.join(data_dir, "digest", "privacy.json"))
    if not p:
        raise SystemExit("No digest yet: run `aggregate` first.")
    return p


def card(p):
    """The Data Flow Card, in plain words, from the real digest summary (privacy.json)."""
    names, text = p.get("repo_names_in_digest", {}), p.get("free_text_items_in_digest", {})
    sc = p.get("scrubbing", {})
    redacted_n = sc.get("secrets_redacted_total", 0)
    lines = ["What the model will read".ljust(46) + "Public".rjust(8) + "Private".rjust(9),
             "Repository names".ljust(46) + str(names.get("public", 0)).rjust(8) + str(names.get("private", 0)).rjust(9),
             "Commit headlines / PR titles / README text".ljust(46) + str(text.get("public", 0)).rjust(8) + str(text.get("private", 0)).rjust(9),
             "Deep dive (PR bodies, file paths)".ljust(46) + p.get("deep_dive", "off").rjust(17),
             "",
             "Never read: your source code, diffs, tokens, email addresses, or the raw/ data folder.",
             "",
             f"Data level {p.get('level', 2)}: {p.get('level_description', '')}.",
             f"Made safer before you see this: {redacted_n} secret or personal identifier(s) replaced by [redacted]; "
             f"{sc.get('filtered_instruction_like', 0)} item(s) removed because they looked like instructions to an AI agent.",
             f"Private repositories: {p.get('private_repos_total', 0)} found; names {'visible' if p.get('private_repo_names_visible_in_digest') else 'hidden'}"
             f"{' (redacted)' if p.get('redacted') else ''}{', public repositories only' if p.get('public_only') else ''}.",
             "",
             "This text goes to the provider behind the AI agent that writes your narrative. Choose:",
             "  1) Continue            use the digest as it is",
             "  2) Redact private      aggregate --redact   (private repos become aliases, their text is dropped)",
             "  3) Public only         aggregate --public-only",
             "  4) Statistics only     the model reads nothing; render --no-narrative",
             "Then record it:  consent --accept --level N --choice continue|redact|public-only|stats-only"]
    return "\n".join(lines)


def accept(data_dir, level, choice="continue", synthetic=False):
    """Record the decision for the current digest. Refuses when the choice does not match what the digest really contains."""
    p = _privacy(data_dir)
    if choice not in CHOICES:
        raise SystemExit(f"Unknown choice '{choice}'. Use one of: {', '.join(CHOICES)}.")
    if level != p.get("level"):
        raise SystemExit(f"The digest was written at level {p.get('level')}, not {level}. Run `aggregate --level {level}` first, "
                         "or accept the level that was actually written.")
    if choice == "redact" and p.get("private_repo_names_visible_in_digest"):
        raise SystemExit("You chose to redact private repositories, but the digest still shows their names. Run `aggregate --redact` first.")
    if choice == "public-only" and not (p.get("public_only") or p.get("private_repos_total", 0) == 0):
        raise SystemExit("You chose public repositories only, but the digest still contains private ones. Run `aggregate --public-only` first.")
    rec = {"version": 1, "accepted_at": utcnow_iso(), "tool_version": __version__, "level": level, "choice": choice,
           "digest_sha256": digest_hash(data_dir), "redacted": p.get("redacted", False), "public_only": p.get("public_only", False),
           "counts": {"repo_names": p.get("repo_names_in_digest", {}), "free_text_items": p.get("free_text_items_in_digest", {}),
                      "private_repos_total": p.get("private_repos_total", 0),
                      "secrets_redacted": p.get("scrubbing", {}).get("secrets_redacted_total", 0),
                      "filtered_instruction_like": p.get("scrubbing", {}).get("filtered_instruction_like", 0)}}
    if synthetic:
        rec["synthetic_demo_data"] = True
    ensure_private_dir(data_dir)
    write_json(path(data_dir), rec)
    return rec


def problem(data_dir):
    """Why a model-assisted step may not run, or None when consent covers the current digest."""
    rec = read_json(path(data_dir))
    if not rec:
        return ("No consent recorded. Run `privacy`, let the user choose, then `consent --accept --level N --choice ...` "
                "before anything reads the digest or narrative.")
    if rec.get("digest_sha256") != digest_hash(data_dir):
        return ("The digest changed after consent was recorded (aggregate was run again). Run `privacy` and `consent --accept` again "
                "so the choice applies to what is there now.")
    if rec.get("choice") == "stats-only":
        return "The user chose statistics only, so no narrative may be used. Render with --no-narrative, or record a new consent."
    return None


def require(data_dir):
    msg = problem(data_dir)
    if msg:
        raise SystemExit(f"error: {msg}")


def describe(data_dir):
    rec = read_json(path(data_dir))
    if not rec:
        return "No consent recorded for this data directory."
    state = problem(data_dir)
    return (f"Consent recorded {rec.get('accepted_at')}: level {rec.get('level')}, choice {rec.get('choice')}. "
            + ("It covers the current digest." if not state else state))
