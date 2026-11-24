"""Thin wrapper over the `gh` CLI. Auth, SSO and tokens stay entirely in gh; we never see them.

Read-only by construction: `check_call` runs before every process start and allows only `gh api` GET requests and
single-`query` GraphQL documents. Anything else raises ReadOnlyViolation and no process is started.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import time

from .util import log

GH = os.environ.get("GIT_REWIND_GH", "gh")
_RETRY_HINTS = ("rate limit", "secondary rate", "abuse", "502", "503", "504", "timeout",
                "stream error", "connection reset", "eof", "temporarily unavailable")


class GhError(RuntimeError):
    """`str(e)` is safe to print and log (no repository names or text); `e.detail` keeps GitHub's wording for the local manifest."""

    def __init__(self, message, detail=""):
        super().__init__(message)
        self.detail = detail or message


def describe_failure(text):
    """A generic one-line reason for a gh failure. GitHub's own messages can contain repo names, so they are not shown."""
    t = (text or "").lower()
    code = re.search(r"\bhttp (\d{3})\b", t)
    suffix = f" (HTTP {code.group(1)})" if code else ""
    if "rate limit" in t or "abuse" in t:
        return "GitHub rate limit reached" + suffix + "."
    if "saml" in t or "sso" in t:
        return "Access is blocked by SAML SSO for an organisation: authorise your token for it" + suffix + "."
    if "bad credentials" in t or "gh auth login" in t or "not logged in" in t or "authentication" in t or (code and code.group(1) == "401"):
        return "gh is not authenticated: run `gh auth login`" + suffix + "."
    if code and code.group(1) == "403":
        return "GitHub refused access; the token may lack a scope" + suffix + "."
    if "not found" in t or "could not resolve" in t or (code and code.group(1) == "404"):
        return "GitHub could not find something that was requested" + suffix + "."
    if any(h in t for h in _RETRY_HINTS):
        return "GitHub did not answer in time or had a temporary problem" + suffix + "."
    return "gh failed" + suffix + ". Details are kept out of the output; they are in the local manifest if a repository failed."


class ReadOnlyViolation(GhError):
    """Raised before any process starts when a call could write to GitHub or run something other than `gh api`."""


# ---------- read-only guard (fails closed) ----------

_REST_PATH = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_./,:%+~&=?-]*$")
_REST_FLAGS = {"--paginate", "-i", "--include"}
_PUNCT = set("!$&()[]{}:=@|")
_NAME_START = set("_abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ")
_NAME_CHARS = _NAME_START | set("0123456789")
_FORBIDDEN_NAMES = {"mutation", "subscription"}


def _gql_tokens(doc):
    """Lex a GraphQL document into (kind, text) tokens, or raise ReadOnlyViolation on anything unexpected.

    Only printable ASCII plus tab and line breaks is accepted anywhere, comments and strings included. A server that
    disagrees with us about what ends a comment or a name is how a keyword gets hidden, so we refuse the ambiguity.
    """
    for ch in doc:
        if ch not in "\t\n\r" and not " " <= ch <= "~":
            raise ReadOnlyViolation("GraphQL document contains a character outside printable ASCII; refusing to send it.")
    toks, i, n = [], 0, len(doc)
    while i < n:
        ch = doc[i]
        if ch in " \t\n\r,":
            i += 1
        elif ch == "#":
            while i < n and doc[i] not in "\r\n":
                i += 1
        elif doc.startswith('"""', i):
            i += 3
            while True:
                if i >= n:
                    raise ReadOnlyViolation("GraphQL document has an unterminated string.")
                if doc.startswith('\\"""', i):
                    i += 4
                elif doc.startswith('"""', i):
                    i += 3
                    break
                else:
                    i += 1
            toks.append(("string", ""))
        elif ch == '"':
            i += 1
            while True:
                if i >= n or doc[i] in "\r\n":
                    raise ReadOnlyViolation("GraphQL document has an unterminated string.")
                if doc[i] == "\\":
                    i += 2
                elif doc[i] == '"':
                    i += 1
                    break
                else:
                    i += 1
            toks.append(("string", ""))
        elif doc.startswith("...", i):
            toks.append(("punct", "..."))
            i += 3
        elif ch in _PUNCT:
            toks.append(("punct", ch))
            i += 1
        elif ch in _NAME_START:
            j = i + 1
            while j < n and doc[j] in _NAME_CHARS:
                j += 1
            toks.append(("name", doc[i:j]))
            i = j
        elif ch == "-" or ch.isdigit():
            j = i + 1
            while j < n and (doc[j].isalnum() or doc[j] in ".+-"):
                j += 1
            toks.append(("number", doc[i:j]))
            i = j
        else:
            raise ReadOnlyViolation("GraphQL document contains an unexpected character; refusing to send it.")
    return toks


def check_graphql_document(doc):
    """Allow exactly one `query` operation (named or anonymous). Reject mutations, subscriptions and extra operations."""
    if not isinstance(doc, str):
        raise ReadOnlyViolation("GraphQL query must be a string.")
    toks = _gql_tokens(doc)
    if not toks:
        raise ReadOnlyViolation("GraphQL document is empty.")
    for kind, text in toks:
        if kind == "name" and text.lower() in _FORBIDDEN_NAMES:
            raise ReadOnlyViolation("GraphQL document contains a mutation or subscription; git-rewind is read-only.")
    if toks[0] != ("name", "query") and toks[0] != ("punct", "{"):
        raise ReadOnlyViolation("GraphQL document must be a single query operation.")
    depth, closed = 0, False
    for kind, text in toks:
        if closed:
            raise ReadOnlyViolation("GraphQL document must contain exactly one operation.")
        if kind != "punct":
            continue
        if text in "([{":
            depth += 1
        elif text in ")]}":
            depth -= 1
            if depth < 0:
                raise ReadOnlyViolation("GraphQL document has unbalanced brackets.")
            closed = depth == 0 and text == "}"
    if depth != 0 or not closed:
        raise ReadOnlyViolation("GraphQL document has unbalanced brackets.")


def check_call(args, stdin=None):
    """Raise ReadOnlyViolation unless this is a GET `gh api` call or a single-query GraphQL request.

    Only the `api` subcommand may run, and only in these shapes:
      gh api <relative path> [--paginate] [-i|--include]
      gh api graphql --input -      (JSON body on stdin whose `query` is a single query operation)
    Anything else, including -X, -f, -F and --input on REST paths, other hosts and other gh subcommands, is refused.
    """
    args = list(args)
    if not args or args[0] != "api":
        raise ReadOnlyViolation("Only `gh api` may be run; other gh subcommands are refused.")
    rest = args[1:]
    if rest[:1] == ["graphql"]:
        if rest != ["graphql", "--input", "-"]:
            raise ReadOnlyViolation("GraphQL calls must be exactly `gh api graphql --input -`.")
        try:
            body = json.loads(stdin or "")
        except ValueError:
            raise ReadOnlyViolation("GraphQL request body is not valid JSON.")
        if not isinstance(body, dict) or not set(body) <= {"query", "variables"}:
            raise ReadOnlyViolation("GraphQL request body may only contain `query` and `variables`.")
        check_graphql_document(body.get("query"))
        return
    if not rest or stdin is not None:
        raise ReadOnlyViolation("REST calls take one path and no request body.")
    path, flags = rest[0], rest[1:]
    bare = path.split("?")[0]
    if (not _REST_PATH.match(path) or "://" in path or ".." in bare.split("/") or bare.strip("/").lower() == "graphql"):
        raise ReadOnlyViolation("REST path is not an allowed relative GitHub API path.")
    if any(f not in _REST_FLAGS for f in flags):
        raise ReadOnlyViolation("REST calls are GET only: method, field, input and host options are refused.")


def run(args, stdin=None, retries=4):
    """Run gh, retrying transient failures (rate limits, 5xx) with exponential backoff."""
    check_call(args, stdin)
    last = ""
    for attempt in range(retries + 1):
        try:
            p = subprocess.run([GH] + args, input=stdin, capture_output=True, text=True, timeout=180)
        except FileNotFoundError:
            raise GhError("GitHub CLI `gh` was not found. Install it from https://cli.github.com and run `gh auth login`.")
        except subprocess.TimeoutExpired:
            last = "timeout"
            p = None
        if p is not None:
            if p.returncode == 0:
                return p.stdout
            last = (p.stderr or p.stdout or "").strip()
        transient = any(h in last.lower() for h in _RETRY_HINTS)
        if not transient or attempt == retries:
            raise GhError(describe_failure(last), detail=last[:500] or "gh failed")
        delay = min(60, 2 ** (attempt + 1))
        log(f"  transient GitHub error, retrying in {delay}s")
        time.sleep(delay)


def _split_json_stream(text):
    """`gh api --paginate` prints one JSON document per page; yield each."""
    dec = json.JSONDecoder()
    i, n = 0, len(text)
    while i < n:
        while i < n and text[i].isspace():
            i += 1
        if i >= n:
            break
        obj, i = dec.raw_decode(text, i)
        yield obj


def rest(path, paginate=False):
    """GET a REST path (put query params in the path). Paginated array responses are flattened."""
    args = ["api", path]
    if paginate:
        args.append("--paginate")
    out = run(args)
    if not paginate:
        return json.loads(out)
    items = []
    for page in _split_json_stream(out):
        if isinstance(page, list):
            items.extend(page)
        else:
            items.append(page)
    return items


def rest_headers(path):
    """Return raw response headers (used to read token scopes)."""
    return run(["api", path, "-i"])


def graphql(query, variables=None):
    body = json.dumps({"query": query, "variables": variables or {}})
    out = run(["api", "graphql", "--input", "-"], stdin=body)
    data = json.loads(out)
    if data.get("errors") and not data.get("data"):
        detail = "; ".join(e.get("message", "?") for e in data["errors"])[:500]
        raise GhError(describe_failure(detail), detail=detail)
    return data
