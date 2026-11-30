"""`harden --print`: show the optional, experimental settings that turn some privacy rules into enforced ones.

This module only builds text. It never writes a file, never reads a settings file and never touches the network: the
user pastes the settings in themselves. See docs/v2/hardened-mode.md for the reasoning and the open points.
"""
from __future__ import annotations

import json

PHASES = ("collect", "narrate")
START, END = "--- settings JSON (phase: {phase}) ---", "--- end settings JSON ---"


def _rel(data_dir):
    d = data_dir.rstrip("/\\") or "."
    return d if d.startswith(("./", "/", "~")) else "./" + d


def settings(phase, data_dir="git-rewind-data"):
    """The settings object for one phase (same as docs/v2/hardened-mode.md, for the given data directory)."""
    if phase not in PHASES:
        raise ValueError(f"phase must be one of {', '.join(PHASES)}")
    d = _rel(data_dir)
    if phase == "collect":
        return {"permissions": {"deny": ["WebFetch", "WebSearch"]},
                "sandbox": {"enabled": True, "network": {"allowedDomains": ["api.github.com"]}}}
    return {"permissions": {"deny": ["WebFetch", "WebSearch", f"Read({d}/raw/**)", f"Read({d}/redaction_map.json)"]},
            "sandbox": {"enabled": True, "network": {"allowedDomains": []},
                        "filesystem": {"denyRead": [f"{d}/raw", f"{d}/redaction_map.json"]}}}


_PHASE_TEXT = {
    "collect": ["Phase 1: collect and aggregate.",
                "Network: only api.github.com is reachable from commands the agent runs. Web search and fetch tools are denied."],
    "narrate": ["Phase 2: narrate, validate and render.",
                "Network: none. The agent's file tools may not read raw/ or redaction_map.json; stats.json and digest/ stay readable "
                "(the validator and renderer need stats.json, which is why it is limited by --level).",
                "Headless Chrome for the PDF may need to run outside the sandbox; whether it works inside is not verified yet."],
}


def render(phase=None, data_dir="git-rewind-data"):
    phases = [phase] if phase else list(PHASES)
    out = ["git-rewind hardened mode (EXPERIMENTAL, print-only)",
           "",
           "What this is: Claude Code settings that enforce part of git-rewind's privacy rules, so they do not rest only on the",
           "agent following instructions. The realistic risk is prompt injection: text in a README, commit message or PR title that",
           "tells the agent to do something else, such as send your data somewhere.",
           "",
           "What this command did: nothing except print this text. It wrote no file, read no settings file and used no network.",
           "You apply it yourself.",
           "",
           "What the settings do and do not do:",
           "  - Permission deny rules block the agent's web tools and its file-read tool for the listed paths. They do not stop",
           "    commands that read without naming a file (for example grep -r or a Python one-liner).",
           "  - The sandbox limits network access of shell commands to the listed domains. That is the control that matters against",
           "    sending data out. With api.github.com allowed, a manipulated agent could still write to GitHub through your own gh login.",
           "  - The sandbox file deny also blocks git-rewind's own Python from reading what you deny, so only use it in phase 2.",
           "This is an extra layer, not a guarantee. It has not been verified end to end with git-rewind; treat it as a starting point.",
           ""]
    for ph in phases:
        out += _PHASE_TEXT[ph] + [START.format(phase=ph), json.dumps(settings(ph, data_dir), indent=2), END, ""]
    out += ["How to apply: paste the JSON for the phase you are in into .claude/settings.local.json in the folder where you run",
            "git-rewind (merge the keys if the file already exists), then start a new session so it takes effect. Switch to the other",
            "phase's settings when you move from collection to the narrative step.",
            "",
            "How to undo: delete those keys from .claude/settings.local.json (or delete the file if it only holds these) and start",
            "a new session. Nothing else was changed.",
            "",
            "Details and open questions: docs/v2/hardened-mode.md in the git-rewind repository."]
    return "\n".join(out)
