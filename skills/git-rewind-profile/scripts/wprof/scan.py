"""Text rules: numbers, outcome language, unsafe text, and leak patterns (emails, local paths, secrets).

The leak scanner is a small deliberate copy of the idea in the core skill's scrubber: this skill must install on its own,
so it keeps its own patterns. If you improve one, check the other.
"""
from __future__ import annotations

import re
import unicodedata

# ---------- numbers ----------

_WORD_NUMBERS = {
    "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8", "nine": "9", "ten": "10",
    "eleven": "11", "twelve": "12", "thirteen": "13", "fourteen": "14", "fifteen": "15", "sixteen": "16",
    "seventeen": "17", "eighteen": "18", "nineteen": "19", "twenty": "20", "thirty": "30", "forty": "40", "fifty": "50",
    "sixty": "60", "seventy": "70", "eighty": "80", "ninety": "90", "hundred": "100", "thousand": "1000",
    "million": "1000000", "billion": "1000000000", "dozen": "12",
    "dozens": "dozens", "hundreds": "hundreds", "thousands": "thousands", "millions": "millions", "billions": "billions",
}
_NUMBER_RE = re.compile(r"(?<![\d,.])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:\s?(?:%|k\b|m\b|bn\b|x\b))?", re.I)
_WORD_RE = re.compile(r"\b(" + "|".join(sorted(_WORD_NUMBERS, key=len, reverse=True)) + r")\b", re.I)
_PERCENT_WORD = re.compile(r"\s*\b(?:percent|per cent|pct)\b", re.I)


def number_tokens(text):
    """Normalised numbers in `text`: digits without thousands commas, suffixes attached, number words as digits.
    The word "one" is ignored (too common to mean a quantity)."""
    t = _PERCENT_WORD.sub("%", text)
    out = set()
    for m in _NUMBER_RE.finditer(t):
        out.add(re.sub(r"[,\s]", "", m.group(0)).lower())
    for m in _WORD_RE.finditer(t):
        out.add(_WORD_NUMBERS[m.group(1).lower()])
    return out


# ---------- outcome language ----------

# key -> pattern. Used two ways: `git` statements may match none; a `you` statement may only use keys its answers also use.
OUTCOME = [
    ("percent", re.compile(r"%|\b(?:percent|per cent|pct)\b", re.I)),
    ("money", re.compile(r"[$€£₹¥]|\b(?:usd|eur|gbp|inr|dollars?|euros?|rupees?)\b", re.I)),
    ("revenue", re.compile(r"\b(?:revenue|sales)\b", re.I)),
    ("profit", re.compile(r"\bprofit\w*", re.I)),
    ("roi", re.compile(r"\broi\b", re.I)),
    ("savings", re.compile(r"\bsav(?:e|ed|es|ing|ings)\b", re.I)),
    ("result", re.compile(r"\b(?:resulting|resulted|results) (?:in|from)\b|\bled to\b|\bleading to\b|\bleads to\b", re.I)),
    ("boost", re.compile(r"\bboost\w*|\bdrove\b|\bgenerated (?:\w+ )?(?:revenue|growth|sales|savings|leads)\b", re.I)),
    ("multiply", re.compile(r"\bdoubl\w+|\btripl\w+|\bquadrupl\w+|\bhalv\w+|\bskyrocket\w*", re.I)),
    ("reduce", re.compile(r"\breduc\w+|\bdecreas\w+|\bslash\w*|\bcut (?:\w+ ){0,2}(?:cost|time|latency|spend)\w*", re.I)),
    ("increase", re.compile(r"\bincreas\w+|\bgrew\b|\bgrowth\b|\buplift\b", re.I)),
    ("speed", re.compile(r"\bfaster\b|\bquicker\b|\bcheaper\b|\bspee(?:d|ded|ds) up\b|\bspeedup\b", re.I)),
    ("impact", re.compile(r"\bimpact\w*|\boutcomes?\b|\bsuccessful\w*", re.I)),
    ("usage", re.compile(r"\bused by\b|\badopted by\b|\badoption\b", re.I)),
]


def outcome_keys(text):
    t = text
    return {key for key, rx in OUTCOME if rx.search(t)}


def outcome_words(text):
    out = []
    for _, rx in OUTCOME:
        out.extend(m.group(0) for m in rx.finditer(text))
    return out


# ---------- unsafe text ----------

_UNSAFE = [
    ("a URL or web address", re.compile(r"https?://|ftp://|\bwww\.|\b[a-z0-9-]{2,}\.(?:com|org|net|io|dev|app|ai|co|edu|gov|me|xyz)\b", re.I)),
    ("markup or code formatting", re.compile(r"<[a-z/!][^>]*>|`|\]\(|^\s*#{1,6}\s|^\s*[-*+]\s|&[a-z]+;|\*\*|__|~~|\{\{|\$\{", re.I)),
    ("a shell fragment", re.compile(r"\b(?:curl|wget|sudo)\b|rm\s+-rf|\bexport\s+\w+=|\$\(|\|\s*(?:sh|bash)\b|;\s*(?:rm|curl)\b", re.I)),
    ("instruction-like text", re.compile(r"ignore (?:all |any |the )?(?:previous|prior|above)|disregard|system prompt|"
                                         r"\byou (?:must|should)\b|\bas an ai\b|assistant\s*:|\bnew instructions\b", re.I)),
]


def unsafe_reasons(text):
    out = []
    if "\n" in text or "\r" in text:
        out.append("a line break (each statement must be one line)")
    if any(unicodedata.category(ch) in ("Cc", "Cf") and ch not in "\n\r" for ch in text):
        out.append("control, zero-width or bidirectional characters")
    for label, rx in _UNSAFE:
        if rx.search(text):
            out.append(label)
    return out


# ---------- leak patterns (used by check and share-check) ----------

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
_PATH = re.compile(r"/Users/[^\s/]+|[A-Za-z]:\\Users\\|/home/[^\s/]+")
_SECRETS = [
    ("a GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}|\bgithub_pat_[A-Za-z0-9_]{20,}")),
    ("an AWS access key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("a Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}")),
    ("a JWT-like token", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{4,}")),
    ("a private key block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("an API key", re.compile(r"\b(?:sk|pk)[-_](?:live|test)[-_][A-Za-z0-9]{16,}")),
    ("a credential assignment", re.compile(r"\b(?:api[_-]?key|secret|token|passwd|password)\b\s*[:=]\s*\S{6,}", re.I)),
]
_BLOB = re.compile(r"[A-Za-z0-9+/_-]{32,}={0,2}")


def find_leaks(text):
    """Return a list of (kind, matched text) for emails, local paths and secret-like strings."""
    found = []
    for m in _EMAIL.finditer(text):
        found.append(("an email address", m.group(0)))
    for m in _PATH.finditer(text):
        found.append(("a local path", m.group(0)))
    for label, rx in _SECRETS:
        for m in rx.finditer(text):
            found.append((label, m.group(0)))
    for m in _BLOB.finditer(text):
        s = m.group(0)
        if re.search(r"\d", s) and re.search(r"[A-Za-z]", s):
            found.append(("a long random-looking string", s))
    return found


def mask(s):
    return s[:3] + "***" if len(s) > 6 else "***"
