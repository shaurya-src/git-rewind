#!/usr/bin/env python3
"""A tiny fake `gh` for offline tests. Serves a fixed fictional account; logs repo fetches to $FAKE_GH_LOG."""
import json
import os
import re
import sys

args = sys.argv[1:]
LOG = os.environ.get("FAKE_GH_LOG")


def commit(oid, date, head, add=10, dele=2, merge=False):
    return {"oid": oid, "committedDate": date, "messageHeadline": head, "additions": add, "deletions": dele,
            "changedFilesIfAvailable": 1, "parents": {"totalCount": 2 if merge else 1}}


COMMITS = {
    "demo-user/alpha": [[commit("a1", "2026-05-02T10:00:00Z", "Add parser"), commit("a2", "2026-05-03T10:00:00Z", "Fix bug"),
                         commit("a3", "2026-05-04T10:00:00Z", "Merge pull request #1 from x", 0, 0, True)]],
    "example-org/beta": [[commit("b1", "2026-06-01T10:00:00Z", "Add endpoint"), commit("b2", "2026-06-02T10:00:00Z", "Add tests")],
                         [commit("b3", "2026-06-03T10:00:00Z", "Refactor handler")]],
    "external-org/lib": [[commit("l1", "2026-05-20T10:00:00Z", "Fix typo in docs")]],
}
META = {"demo-user/alpha": False, "example-org/beta": True, "example-org/gamma": True, "external-org/lib": False}
PRS = [("demo-user/alpha", 1, "Add parser", "2026-05-10T09:00:00Z", True, "MERGED"),
       ("example-org/beta", 2, "Add endpoint with tests", "2026-06-02T09:00:00Z", False, "OPEN")]
REVIEWS = [("example-org/beta", 9, "Teammate change", "2026-06-05T09:00:00Z", False, "MERGED")]
ISSUES = [("demo-user/alpha", 3, "Parser crashes on empty input", "2026-05-12T09:00:00Z", False, "CLOSED")]


def out(obj):
    print(json.dumps(obj))


def repo_obj(name):
    return {"full_name": name, "private": META[name], "pushed_at": "2026-06-10T00:00:00Z"}


def node(row, is_pr):
    repo, num, title, created, merged, state = row
    n = {"number": num, "title": title, "state": state, "createdAt": created, "closedAt": None, "url": f"https://example.com/{repo}/{num}",
         "bodyText": "synthetic body", "repository": {"nameWithOwner": repo, "isPrivate": META[repo]}}
    if is_pr:
        n.update({"merged": merged, "mergedAt": created if merged else None, "additions": 5, "deletions": 1, "changedFiles": 1})
    return n


if args[:2] == ["api", "user"] and len(args) == 2:
    out({"login": "demo-user", "node_id": "NODE1"})
elif args[0] == "api" and args[1].startswith("user/repos"):
    # two pages, printed back to back like `gh api --paginate`
    out([repo_obj("demo-user/alpha"), repo_obj("example-org/beta")])
    out([repo_obj("example-org/gamma")])
elif args[:3] == ["api", "graphql", "--input"]:
    body = json.loads(sys.stdin.read())
    q, v = body["query"], body["variables"]
    if "commitContributionsByRepository" in q:
        out({"data": {"user": {"contributionsCollection": {"commitContributionsByRepository": [
            {"repository": {"nameWithOwner": "external-org/lib", "isPrivate": False}}]}}}})
    elif "history(" in q:
        name = f'{v["o"]}/{v["n"]}'
        if LOG:
            open(LOG, "a").write(name + "\n")
        pages = COMMITS.get(name)
        meta = {"nameWithOwner": name, "isPrivate": META[name], "isFork": False, "isArchived": False, "description": "A fake repo",
                "createdAt": "2020-01-01T00:00:00Z", "pushedAt": "2026-06-10T00:00:00Z", "primaryLanguage": {"name": "Python"},
                "languages": {"edges": [{"size": 100, "node": {"name": "Python"}}]},
                "readmeMd": {"text": "# Fake\nHello"}, "readmePlain": None}
        if pages is None:
            meta["defaultBranchRef"] = None
        else:
            i = 0 if not v.get("after") else int(v["after"])
            more = i + 1 < len(pages)
            meta["defaultBranchRef"] = {"target": {"history": {"pageInfo": {"hasNextPage": more, "endCursor": str(i + 1)}, "nodes": pages[i]}}}
        out({"data": {"repository": meta}})
    else:  # search
        qs = v["q"]
        a, b = re.search(r"created:(\S+)\.\.(\S+)", qs).groups()
        src = PRS if "is:pr" in qs and "author:" in qs and "reviewed-by" not in qs else REVIEWS if "reviewed-by" in qs else ISSUES
        rows = [r for r in src if a <= r[3][:10] <= b]
        if "__typename" in q:
            out({"data": {"search": {"issueCount": len(rows)}}})
        else:
            out({"data": {"search": {"issueCount": len(rows), "pageInfo": {"hasNextPage": False, "endCursor": None},
                                     "nodes": [node(r, "is:pr" in qs) for r in rows]}}})
else:
    sys.stderr.write("fake gh: unsupported " + " ".join(args))
    sys.exit(1)
