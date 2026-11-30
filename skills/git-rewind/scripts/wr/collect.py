"""Collect raw GitHub data for the authenticated user into a local data directory.

Layout written under <dir>/raw/:
  manifest.json            run options, per-repo state, failures
  repos.json               metadata for every repo with fetched activity
  commits/<owner>__<repo>.jsonl
  prs.jsonl  issues.jsonl
  reviews.jsonl            one row per review event (reviewed_at), see references/data-format.md
"""
from __future__ import annotations

import datetime as dt
import fnmatch
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed

from . import ghapi, safeio
from .util import (RAW_SCHEMA_VERSION, ensure_private_dir, is_bot_pr, log, parse_date, read_json, safe_name,
                   utcnow_iso, write_json, write_jsonl, __version__)

README_CHARS = 1200
BODY_CHARS = 600
SEARCH_CAP = 1000

REPO_QUERY = """
query($o:String!,$n:String!,$uid:ID,$emails:[String!],$since:GitTimestamp!,$until:GitTimestamp!,$after:String){
 repository(owner:$o,name:$n){
  nameWithOwner isPrivate isFork isArchived description createdAt pushedAt
  primaryLanguage{name}
  languages(first:8,orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}
  readmeMd:object(expression:"HEAD:README.md"){... on Blob{text}}
  readmePlain:object(expression:"HEAD:README"){... on Blob{text}}
  defaultBranchRef{target{... on Commit{
    history(first:100,after:$after,since:$since,until:$until,author:{id:$uid,emails:$emails}){
      pageInfo{hasNextPage endCursor}
      nodes{oid committedDate messageHeadline additions deletions changedFilesIfAvailable parents{totalCount}}
    }}}}
 }}"""

CONTRIB_QUERY = """
query($login:String!,$from:DateTime!,$to:DateTime!){
 user(login:$login){contributionsCollection(from:$from,to:$to){
  commitContributionsByRepository(maxRepositories:100){repository{nameWithOwner isPrivate}}
 }}}"""

PR_BODY = """number title state merged createdAt closedAt mergedAt additions deletions changedFiles
  url bodyText author{login __typename} repository{nameWithOwner isPrivate}"""
PR_FIELDS = "... on PullRequest{%s headRefName commits{totalCount} labels(first:5){nodes{name}}}" % PR_BODY
ISSUE_FIELDS = """... on Issue{number title state createdAt closedAt url bodyText repository{nameWithOwner isPrivate}}"""

SEARCH_QUERY = """
query($q:String!,$after:String){search(query:$q,type:ISSUE,first:100,after:$after){
 issueCount pageInfo{hasNextPage endCursor} nodes{%s}}}"""


class Options:
    def __init__(self, since, until, orgs=None, exclude=None, public_only=False, emails=None, workers=6):
        self.since, self.until = since, until
        self.orgs = [o.lower() for o in (orgs or [])]
        self.exclude = list(exclude or [])
        self.public_only = public_only
        self.emails = list(emails or [])
        self.workers = workers

    def to_json(self):
        return {"since": self.since.isoformat(), "until": self.until.isoformat(), "orgs": self.orgs,
                "exclude": self.exclude, "public_only": self.public_only, "emails": self.emails}

    @classmethod
    def from_json(cls, d, until=None):
        return cls(parse_date(d["since"]), until or parse_date(d["until"]), d.get("orgs"), d.get("exclude"),
                   d.get("public_only", False), d.get("emails"))


def allowed(full_name, private, login, opts):
    owner = full_name.split("/")[0].lower()
    if opts.public_only and private:
        return False
    if opts.orgs and owner != login.lower() and owner not in opts.orgs:
        return False
    return not any(fnmatch.fnmatch(full_name.lower(), p.lower()) for p in opts.exclude)


def whoami():
    u = ghapi.rest("user")
    return u["login"], u["node_id"]


def year_chunks(since, until, days=360):
    """GitHub's contributions API accepts at most one year per query."""
    a = since
    while a <= until:
        b = min(until, a + dt.timedelta(days=days))
        yield a, b
        a = b + dt.timedelta(days=1)


def discover(login, opts):
    """Return {full_name: {"private": bool, "pushed_at": str|None}} for repos worth scanning."""
    repos = {}
    for r in ghapi.rest("user/repos?affiliation=owner,collaborator,organization_member&per_page=100&sort=pushed", paginate=True):
        if (r.get("pushed_at") or "") >= opts.since.isoformat() and allowed(r["full_name"], r["private"], login, opts):
            repos[r["full_name"]] = {"private": bool(r["private"]), "pushed_at": r.get("pushed_at")}
    # repos you committed to without being a member (e.g. open-source forks/upstreams)
    for a, b in year_chunks(opts.since, opts.until):
        try:
            d = ghapi.graphql(CONTRIB_QUERY, {"login": login, "from": a.isoformat() + "T00:00:00Z",
                                              "to": b.isoformat() + "T23:59:59Z"})
        except ghapi.GhError as e:
            log(f"  could not read contribution list for {a}..{b}: {e}")
            continue
        for x in d["data"]["user"]["contributionsCollection"]["commitContributionsByRepository"]:
            r = x["repository"]
            if r["nameWithOwner"] not in repos and allowed(r["nameWithOwner"], r["isPrivate"], login, opts):
                repos[r["nameWithOwner"]] = {"private": bool(r["isPrivate"]), "pushed_at": None}
    return repos


def plan(opts, show_owners=True):
    """Counts only: safe to show to an agent. No repo names; organisation names too can be hidden (show_owners=False)."""
    login, _ = whoami()
    repos = discover(login, opts)
    owners = {}
    for full, info in repos.items():
        o = full.split("/")[0]
        e = owners.setdefault(o, {"repos": 0, "private": 0})
        e["repos"] += 1
        e["private"] += int(info["private"])
    n_priv = sum(1 for i in repos.values() if i["private"])
    return {"login": login, "since": opts.since.isoformat(), "until": opts.until.isoformat(),
            "repos_to_scan": len(repos), "private": n_priv, "public": len(repos) - n_priv,
            **({"owners": dict(sorted(owners.items(), key=lambda kv: -kv[1]["repos"]))} if show_owners else {"owner_count": len(owners)}),
            "options": opts.to_json() if show_owners else {k: v for k, v in opts.to_json().items() if k not in ("orgs", "exclude")}}


def _readme_excerpt(repo):
    for k in ("readmeMd", "readmePlain"):
        blob = repo.get(k)
        if blob and blob.get("text"):
            return " ".join(blob["text"].split())[:README_CHARS]
    return ""


def fetch_repo(full, uid, opts, raw_dir):
    owner, name = full.split("/", 1)
    base = {"o": owner, "n": name, "uid": uid, "since": opts.since.isoformat() + "T00:00:00Z",
            "until": opts.until.isoformat() + "T23:59:59Z"}
    commits, meta, after = {}, None, None
    passes = [None] + ([opts.emails] if opts.emails else [])
    for emails in passes:
        after = None
        while True:
            v = dict(base, after=after, emails=emails)
            if emails:
                v["uid"] = None
            repo = ghapi.graphql(REPO_QUERY, v)["data"]["repository"]
            if repo is None:
                return {"empty": True, "meta": None}
            if meta is None:
                langs = [{"name": e["node"]["name"], "size": e["size"]} for e in repo["languages"]["edges"]]
                meta = {"full_name": repo["nameWithOwner"], "private": repo["isPrivate"], "fork": repo["isFork"],
                        "archived": repo["isArchived"], "description": repo["description"] or "",
                        "created_at": repo["createdAt"], "pushed_at": repo["pushedAt"],
                        "language": (repo["primaryLanguage"] or {}).get("name", ""), "languages": langs,
                        "readme": _readme_excerpt(repo)}
            ref = repo.get("defaultBranchRef")
            if not ref:
                return {"empty": True, "meta": meta}
            hist = ref["target"]["history"]
            for c in hist["nodes"]:
                commits[c["oid"]] = {"oid": c["oid"], "date": c["committedDate"], "headline": c["messageHeadline"],
                                     "additions": c["additions"], "deletions": c["deletions"],
                                     "files": c.get("changedFilesIfAvailable") or 0,
                                     "merge": c["parents"]["totalCount"] > 1}
            if not hist["pageInfo"]["hasNextPage"]:
                break
            after = hist["pageInfo"]["endCursor"]
    rows = sorted(commits.values(), key=lambda c: c["date"])
    write_jsonl(os.path.join(raw_dir, "commits", safe_name(full) + ".jsonl"), rows)
    return {"empty": False, "meta": meta, "commits": len(rows)}


def _search_nodes(q, fields):
    after, nodes = None, []
    while True:
        d = ghapi.graphql(SEARCH_QUERY % fields, {"q": q, "after": after})["data"]["search"]
        nodes.extend(n for n in d["nodes"] if n)
        if not d["pageInfo"]["hasNextPage"]:
            return nodes
        after = d["pageInfo"]["endCursor"]


def _search_window(tmpl, fields, a, b):
    """Search created:a..b; split the window in half whenever GitHub's 1000-result cap would truncate it."""
    q = tmpl + f" created:{a.isoformat()}..{b.isoformat()}"
    count = ghapi.graphql(SEARCH_QUERY % "__typename", {"q": q, "after": None})["data"]["search"]["issueCount"]
    if count > SEARCH_CAP and a < b:
        mid = a + (b - a) // 2
        return _search_window(tmpl, fields, a, mid) + _search_window(tmpl, fields, mid + dt.timedelta(days=1), b)
    return _search_nodes(q, fields) if count else []


def search_all(tmpl, fields, opts):
    out, a = [], opts.since
    while a <= opts.until:
        b = min(opts.until, a + dt.timedelta(days=90))
        out.extend(_search_window(tmpl, fields, a, b))
        a = b + dt.timedelta(days=1)
    return out


def _norm(n, is_pr):
    r = n["repository"]
    row = {"repo": r["nameWithOwner"], "private": r["isPrivate"], "number": n["number"], "title": n["title"],
           "state": n["state"].lower(), "created": n["createdAt"], "closed": n.get("closedAt"), "url": n["url"],
           "body": " ".join((n.get("bodyText") or "").split())[:BODY_CHARS]}
    if is_pr:
        a = n.get("author") or {}
        row.update({"merged": bool(n["merged"]), "merged_at": n.get("mergedAt"), "additions": n["additions"],
                    "deletions": n["deletions"], "changed_files": n["changedFiles"], "author": a.get("login", ""),
                    "bot": is_bot_pr(a.get("login"), a.get("__typename"), n["title"]),
                    "branch": n.get("headRefName") or "", "commit_count": (n.get("commits") or {}).get("totalCount", 0),
                    "labels": [l["name"] for l in ((n.get("labels") or {}).get("nodes") or []) if l]})
    return row


def fetch_reviews(login, opts):
    """One row per review you submitted on someone else's PR, with the real review timestamp (`reviewed_at`).

    Searches PRs you reviewed and reads your review events off each PR. The contributions API
    (`pullRequestReviewContributions`) would be simpler, but it hides contributions to private repositories, which
    is where most review work happens. Search is by PR creation date, and a PR you reviewed in the window may be
    older than the window, so the search starts in 2008 (`updated:>=since` keeps the result small).
    """
    fields = ("... on PullRequest{%s reviews(first:50,author:%s){nodes{submittedAt state}}}"
              % (PR_BODY, json.dumps(login)))
    tmpl = f"reviewed-by:{login} -author:{login} is:pr updated:>={opts.since.isoformat()}"
    since, until = opts.since.isoformat(), opts.until.isoformat()
    rows, seen = [], set()
    for pr in _search_window(tmpl, fields, dt.date(2008, 1, 1), opts.until):
        if (pr.get("author") or {}).get("login", "").lower() == login.lower() or not allowed(
                pr["repository"]["nameWithOwner"], pr["repository"]["isPrivate"], login, opts):
            continue
        for ev in pr["reviews"]["nodes"]:
            at = ev.get("submittedAt")
            if not at or not since <= at[:10] <= until:
                continue
            row = _norm(pr, True)
            row["reviewed_at"], row["review_state"] = at, (ev.get("state") or "").lower()
            k = (row["repo"], row["number"], at)
            if k not in seen:
                seen.add(k)
                rows.append(row)
    return rows


def collect(data_dir, opts, force=False, status=None):
    raw = os.path.join(data_dir, "raw")
    ensure_private_dir(data_dir)
    safeio.makedirs(os.path.join(raw, "commits"))
    manifest = read_json(os.path.join(raw, "manifest.json"), {}) or {}
    login, uid = whoami()
    if manifest.get("login") and manifest["login"] != login:
        raise ghapi.GhError(f"{data_dir} holds data for {manifest['login']}, but gh is logged in as {login}. Use a different --dir.")
    state = manifest.get("repos", {})
    repos = discover(login, opts)
    log(f"Scanning {len(repos)} repositories for {login} ({opts.since} -> {opts.until})")
    old_meta = {m["full_name"]: m for m in (read_json(os.path.join(raw, "repos.json"), []) or [])}
    sig = {"since": opts.since.isoformat(), "emails": opts.emails}

    def unchanged(full, info):
        """A repo is skipped on refresh only if its last push, window start and emails are all unchanged."""
        s = state.get(full, {})
        return (not force and s.get("done") and s.get("sig") == sig and info["pushed_at"] is not None
                and s.get("pushed_at") == info["pushed_at"] and full in old_meta)

    metas = {f: old_meta[f] for f, i in repos.items() if unchanged(f, i)}
    todo = [f for f in repos if f not in metas]
    done, failures, lock = 0, [], threading.Lock()

    def push(phase):
        if status:
            status({"phase": phase, "done": done, "total": len(todo), "failed": len(failures)})

    push("repos")
    with ThreadPoolExecutor(max_workers=opts.workers) as ex:
        futs = {ex.submit(fetch_repo, f, uid, opts, raw): f for f in todo}
        for fut in as_completed(futs):
            full = futs[fut]
            try:
                res = fut.result()
                state[full] = {"done": True, "empty": res["empty"], "commits": res.get("commits", 0),
                               "pushed_at": repos[full]["pushed_at"], "sig": sig}
                if res["meta"]:
                    metas[full] = res["meta"]
            except Exception as e:  # keep going; failures are reported in the manifest and the report
                with lock:
                    reason = getattr(e, "detail", str(e))[:200]  # GitHub's wording stays in the local manifest, never in logs
                failures.append({"repo": full, "error": reason})
                state[full] = {"done": False, "error": reason}
            with lock:
                done += 1
                if done % 10 == 0 or done == len(todo):
                    log(f"  repos {done}/{len(todo)}")
                push("repos")

    # repos that left the filter (e.g. user excluded a new org) must not linger
    for full in list(state):
        if full not in repos:
            state.pop(full)
            p = os.path.join(raw, "commits", safe_name(full) + ".jsonl")
            if os.path.exists(p):
                safeio.remove(p)
    metas = {k: v for k, v in metas.items() if k in repos}
    write_json(os.path.join(raw, "repos.json"), sorted(metas.values(), key=lambda m: m["full_name"]))

    push("pull requests")
    keep = lambda n: allowed(n["repository"]["nameWithOwner"], n["repository"]["isPrivate"], login, opts)
    prs = [_norm(n, True) for n in search_all(f"author:{login} is:pr", PR_FIELDS, opts) if keep(n)]
    push("reviews")
    reviews = fetch_reviews(login, opts)
    push("issues")
    issues = [_norm(n, False) for n in search_all(f"author:{login} is:issue", ISSUE_FIELDS, opts) if keep(n)]
    key = lambda r: (r["created"], r["repo"], r["number"])
    write_jsonl(os.path.join(raw, "prs.jsonl"), sorted(prs, key=key))
    write_jsonl(os.path.join(raw, "reviews.jsonl"), sorted(reviews, key=lambda r: (r["reviewed_at"], r["repo"], r["number"])))
    write_jsonl(os.path.join(raw, "issues.jsonl"), sorted(issues, key=key))

    write_json(os.path.join(raw, "manifest.json"), {
        "schema_version": RAW_SCHEMA_VERSION, "tool_version": __version__, "login": login, "collected_at": utcnow_iso(), "options": opts.to_json(),
        "repos": state, "failures": failures,
        "counts": {"repos": len(metas), "prs": len(prs), "reviews": len(reviews), "issues": len(issues)}})
    push("done")
    return {"login": login, "repos": len(metas), "prs": len(prs), "reviews": len(reviews), "issues": len(issues),
            "failures": len(failures)}
