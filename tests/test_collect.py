import datetime as dt
import os
import tempfile
import unittest

from _path import SCRIPTS  # noqa: F401
from wr import collect, ghapi
from wr.util import read_json, read_jsonl

FAKE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fake_gh.py")
D = dt.date


def opts(**kw):
    return collect.Options(D(2026, 5, 1), D(2026, 6, 30), **kw)


class CollectTests(unittest.TestCase):
    def setUp(self):
        self.old = ghapi.GH
        ghapi.GH = FAKE
        self.tmp = tempfile.TemporaryDirectory()
        self.log = os.path.join(self.tmp.name, "calls.log")
        os.environ["FAKE_GH_LOG"] = self.log

    def tearDown(self):
        ghapi.GH = self.old
        os.environ.pop("FAKE_GH_LOG", None)
        self.tmp.cleanup()

    def calls(self):
        return open(self.log).read().split() if os.path.exists(self.log) else []

    def test_plan_counts_only(self):
        p = collect.plan(opts())
        self.assertEqual((p["repos_to_scan"], p["private"], p["public"]), (4, 2, 2))
        self.assertNotIn("alpha", str(p))  # no repo names in the plan
        self.assertEqual(p["owners"]["example-org"], {"repos": 2, "private": 2})

    def test_public_only_and_filters(self):
        self.assertEqual(collect.plan(opts(public_only=True))["repos_to_scan"], 2)
        self.assertEqual(collect.plan(opts(orgs=["nope"]))["repos_to_scan"], 1)  # own repo only; other owners are filtered out
        self.assertEqual(collect.plan(opts(exclude=["example-org/*"]))["repos_to_scan"], 2)

    def test_collect_writes_everything(self):
        d = os.path.join(self.tmp.name, "data")
        res = collect.collect(d, opts())
        self.assertEqual((res["repos"], res["prs"], res["reviews"], res["issues"], res["failures"]), (4, 2, 3, 1, 0))  # 4 repos: the empty one keeps its metadata
        raw = os.path.join(d, "raw")
        alpha = list(read_jsonl(os.path.join(raw, "commits", "demo-user__alpha.jsonl")))
        self.assertEqual(len(alpha), 3)
        self.assertEqual(sum(c["merge"] for c in alpha), 1)
        self.assertEqual(len(list(read_jsonl(os.path.join(raw, "commits", "example-org__beta.jsonl")))), 3)  # paginated
        self.assertTrue(os.path.exists(os.path.join(raw, "commits", "external-org__lib.jsonl")))  # found via contributions
        self.assertFalse(os.path.exists(os.path.join(raw, "commits", "example-org__gamma.jsonl")))  # empty repo
        man = read_json(os.path.join(raw, "manifest.json"))
        self.assertTrue(man["repos"]["example-org/gamma"]["empty"])
        prs = list(read_jsonl(os.path.join(raw, "prs.jsonl")))
        self.assertEqual([p["merged"] for p in prs], [True, False])
        self.assertIn("*", open(os.path.join(d, ".gitignore")).read())
        self.assertEqual(man["schema_version"], 2)

    def test_reviews_are_dated_events_and_bots_are_flagged(self):
        d = os.path.join(self.tmp.name, "data")
        collect.collect(d, opts())
        rev = list(read_jsonl(os.path.join(d, "raw", "reviews.jsonl")))
        self.assertEqual([r["reviewed_at"][:10] for r in rev], ["2026-06-05", "2026-06-07", "2026-06-20"])
        self.assertTrue(all(r["created"] < r["reviewed_at"] for r in rev))
        self.assertEqual([r["bot"] for r in rev], [False, False, True])  # a review on your own PR (#12) is dropped
        self.assertEqual(rev[0]["review_state"], "approved")
        prs = list(read_jsonl(os.path.join(d, "raw", "prs.jsonl")))
        self.assertEqual([p["bot"] for p in prs], [False, False])

    def test_refresh_skips_unchanged_repos(self):
        d = os.path.join(self.tmp.name, "data")
        collect.collect(d, opts())
        first = self.calls()
        os.remove(self.log)
        collect.collect(d, opts())
        second = self.calls()
        self.assertIn("demo-user/alpha", first)
        self.assertNotIn("demo-user/alpha", second)   # unchanged pushed_at -> skipped
        self.assertNotIn("example-org/beta", second)

    def test_wrong_account_is_refused(self):
        d = os.path.join(self.tmp.name, "data")
        collect.collect(d, opts())
        m = read_json(os.path.join(d, "raw", "manifest.json"))
        m["login"] = "someone-else"
        from wr.util import write_json
        write_json(os.path.join(d, "raw", "manifest.json"), m)
        with self.assertRaises(ghapi.GhError):
            collect.collect(d, opts())


class CliAllTests(unittest.TestCase):
    def test_all_runs_end_to_end_against_fake_gh(self):
        import subprocess
        import sys
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills", "git-rewind", "scripts", "rewind.py")
        with tempfile.TemporaryDirectory() as d:
            env = dict(os.environ, GIT_REWIND_GH=FAKE)
            r = subprocess.run([sys.executable, script, "all", "--dir", d, "--since", "2026-05-01", "--until", "2026-06-30",
                                "--format", "html,md"], capture_output=True, text=True, env=env)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            md = open(os.path.join(d, "report", "report.md")).read()
            self.assertIn("# Work report: demo-user", md)
            self.assertIn("2026", md)
            # the data folder protects itself from being committed
            self.assertEqual(open(os.path.join(d, ".gitignore")).read().splitlines()[-1], "*")


class SearchSplitTests(unittest.TestCase):
    def test_window_is_split_when_over_the_cap(self):
        start = D(2026, 1, 1)
        items = [(start + dt.timedelta(days=i % 60)).isoformat() for i in range(1500)]  # 25 per day

        def fake_graphql(query, variables=None):
            import re
            a, b = re.search(r"created:(\S+)\.\.(\S+)", variables["q"]).groups()
            hits = [d for d in items if a <= d <= b]
            if "__typename" in query:
                return {"data": {"search": {"issueCount": len(hits)}}}
            lo = int(variables["after"] or 0)
            page = hits[lo:lo + 100]
            nodes = [{"number": i, "created": d} for i, d in enumerate(page)]
            more = lo + 100 < len(hits)
            return {"data": {"search": {"issueCount": len(hits), "pageInfo": {"hasNextPage": more, "endCursor": str(lo + 100)}, "nodes": nodes}}}

        old = ghapi.graphql
        ghapi.graphql = fake_graphql
        try:
            got = collect._search_window("x", "y", start, start + dt.timedelta(days=59))
        finally:
            ghapi.graphql = old
        self.assertEqual(len(got), 1500)  # nothing lost to the 1000-result cap


if __name__ == "__main__":
    unittest.main()
