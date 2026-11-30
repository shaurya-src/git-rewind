import contextlib
import io
import os
import tempfile
import unittest

from _path import SCRIPTS  # noqa: F401
from wr import aggregate, cli, sample
from wr.util import is_bot_pr, read_json, read_jsonl, write_json, write_jsonl


class BotDetectionTests(unittest.TestCase):
    def test_accounts_and_titles(self):
        self.assertTrue(is_bot_pr("dependabot[bot]", None, "x"))
        self.assertTrue(is_bot_pr("dependabot", "Bot", "x"))
        self.assertTrue(is_bot_pr("app/renovate", None, "x"))
        self.assertTrue(is_bot_pr("someone", None, "Bump lodash from 4.17.20 to 4.17.21"))
        self.assertTrue(is_bot_pr("someone", None, "chore(deps): update tooling"))
        self.assertTrue(is_bot_pr("someone", None, "Update dependency foo to v2"))
        self.assertFalse(is_bot_pr("someone", "User", "Bump version to 2.0 and write release notes"))
        self.assertFalse(is_bot_pr("teammate-a", "User", "Add dependency graph view"))


def raw_fixture(prs, reviews):
    repo = "example-org/app"
    return {"manifest": {"login": "demo-user", "schema_version": 2, "repos": {}, "failures": [],
                         "options": {"since": "2025-01-01", "until": "2026-12-31"}},
            "metas": {repo: {"full_name": repo, "private": False, "language": "Go", "languages": [], "readme": ""}},
            "commits": {}, "prs": prs, "reviews": reviews, "issues": []}


def pr(num, created, title="Add thing for the app", **kw):
    row = {"repo": "example-org/app", "private": False, "number": num, "title": title, "state": "merged", "created": created,
           "merged": True, "merged_at": created, "url": "https://example.com/x", "body": "", "bot": False}
    row.update(kw)
    return row


class ReviewDateTests(unittest.TestCase):
    def test_reviews_count_by_review_date_once_per_year(self):
        reviews = [pr(1, "2025-12-30T10:00:00Z", reviewed_at="2026-01-02T09:00:00Z"),
                   pr(1, "2025-12-30T10:00:00Z", reviewed_at="2026-01-02T15:00:00Z"),   # same day: one calendar entry
                   pr(1, "2025-12-30T10:00:00Z", reviewed_at="2026-01-05T09:00:00Z"),   # new day, same PR and year: still one review
                   pr(2, "2025-12-31T10:00:00Z", reviewed_at="2025-12-31T18:00:00Z"),
                   pr(3, "2025-12-31T10:00:00Z", reviewed_at="2026-01-02T09:00:00Z", bot=True)]
        y = aggregate.build(raw_fixture([], reviews))["years"]
        self.assertEqual((y["2025"]["reviews"], y["2026"]["reviews"]), (1, 2))
        self.assertEqual(y["2026"]["bot_reviews"], 1)
        self.assertEqual(y["2026"]["calendar"], {"2026-01-02": 2, "2026-01-05": 1})
        self.assertEqual(y["2026"]["active_days"], 2)  # review days are active days
        self.assertEqual(sum(y["2026"]["months"]), sum(y["2026"]["calendar"].values()))

    def test_bot_prs_are_counted_but_not_notable(self):
        prs = [pr(1, "2025-03-01T10:00:00Z", "Build the export pipeline for reports"),
               pr(2, "2025-03-02T10:00:00Z", "Bump tiny-lib from 1.0.0 to 1.0.1", bot=True)]
        s = aggregate.build(raw_fixture(prs, []))
        self.assertEqual((s["years"]["2025"]["prs_opened"], s["years"]["2025"]["bot_prs"], s["totals"]["bot_prs"]), (2, 1, 1))
        self.assertEqual([n["number"] for n in s["years"]["2025"]["notable_prs"]], [1])


class SchemaV1Tests(unittest.TestCase):
    def make_v1(self, d):
        sample.generate(d)
        raw = os.path.join(d, "raw")
        man = read_json(os.path.join(raw, "manifest.json"))
        del man["schema_version"]
        write_json(os.path.join(raw, "manifest.json"), man)
        for name in ("prs.jsonl", "reviews.jsonl"):
            rows = list(read_jsonl(os.path.join(raw, name)))
            for r in rows:
                for k in ("author", "bot", "reviewed_at", "review_state"):
                    r.pop(k, None)
            write_jsonl(os.path.join(raw, name), rows)

    def aggregate_cli(self, d):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cli.main(["aggregate", "--dir", d])
        return buf.getvalue()

    def test_v1_data_still_aggregates_with_a_clear_notice(self):
        with tempfile.TemporaryDirectory() as d:
            self.make_v1(d)
            out = self.aggregate_cli(d)
            self.assertIn("schema v1", out)
            self.assertIn("refresh", out)
            stats = read_json(os.path.join(d, "stats.json"))
            self.assertEqual((stats["meta"]["raw_schema"], stats["meta"]["review_dates"]), (1, "pr_created"))
            self.assertGreater(stats["totals"]["reviews"], 0)
            self.assertGreater(stats["totals"]["bot_prs"], 0)  # detected from titles alone
            for y in stats["years"].values():
                self.assertFalse(any(n["title"].startswith("Bump ") for n in y["notable_prs"]))

    def test_current_data_has_no_notice(self):
        with tempfile.TemporaryDirectory() as d:
            sample.generate(d)
            self.assertNotIn("schema v", self.aggregate_cli(d))


if __name__ == "__main__":
    unittest.main()
