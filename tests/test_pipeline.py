import copy
import glob
import json
import os
import re
import tempfile
import unittest

from _path import SCRIPTS  # noqa: F401
from wr import aggregate, narrative, sample
from wr.render import html as html_mod, markdown as md_mod
from wr.util import read_json, write_json


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = cls.tmp.name
        sample.generate(cls.dir)
        cls.stats, cls.privacy = aggregate.write_all(cls.dir)
        cls.index = read_json(os.path.join(cls.dir, "digest", "index.json"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()


class AggregateTests(Base):
    def test_totals_are_consistent(self):
        s = self.stats
        self.assertEqual(s["totals"]["commits"], sum(y["commits"] for y in s["years"].values()))
        for y in s["years"].values():
            self.assertLessEqual(y["merges"], y["commits"])
            self.assertEqual(y["own_commits"] + y["other_commits"], y["commits"])
            self.assertEqual(sum(y["months"]), sum(y["calendar"].values()))
            self.assertEqual(y["prs_opened"], y["prs_merged"] + y["prs_closed"] + y["prs_open"])
        self.assertEqual(s["year_list"], ["2022", "2023", "2024", "2025", "2026"])

    def test_output_is_deterministic(self):
        with tempfile.TemporaryDirectory() as d2:
            sample.generate(d2)
            aggregate.write_all(d2)
            for f in ("stats.json", "digest/index.json", "digest/2024.json"):
                self.assertEqual(open(os.path.join(self.dir, f)).read(), open(os.path.join(d2, f)).read(), f)

    def test_bulk_change_is_flagged(self):
        flagged = [(y, r["name"]) for y, v in self.stats["years"].items() for r in v["repos"] if r["bulk"]]
        self.assertTrue(any(n.endswith("infra-config") for _, n in flagged), flagged)

    def test_empty_repo_is_counted_not_listed(self):
        self.assertEqual(self.stats["meta"]["empty_repos"], 1)
        self.assertNotIn("example-org/placeholder", self.stats["repos"])

    def test_digest_is_context_sized(self):
        for f in glob.glob(os.path.join(self.dir, "digest", "*.json")):
            self.assertLess(os.path.getsize(f), 60_000, f)


class RedactionTests(unittest.TestCase):
    def test_no_private_text_survives(self):
        with tempfile.TemporaryDirectory() as d:
            sample.generate(d)
            stats, privacy = aggregate.write_all(d, redact=True)
            private = [m["full_name"] for m in read_json(os.path.join(d, "raw", "repos.json")) if m["private"]]
            private_short = {n.split("/")[1] for n in private}
            blob = "".join(open(f).read() for f in glob.glob(os.path.join(d, "digest", "*.json")) + [os.path.join(d, "stats.json")])
            for n in private:
                self.assertNotIn(n, blob)
            for n in private_short:
                self.assertIsNone(re.search(r"\b" + re.escape(n) + r"\b", blob), n)
            self.assertIn("private-repo-01", blob)
            self.assertFalse(privacy["private_repo_names_visible_in_digest"])
            self.assertEqual(privacy["private_free_text_items_in_digest"], 0)
            self.assertTrue(os.path.exists(os.path.join(d, "redaction_map.json")))
            # headlines of private repos (synthetic nouns used only there) must be gone too
            self.assertNotIn("checkout form", blob)

    def test_unredacted_digest_reports_exposure(self):
        with tempfile.TemporaryDirectory() as d:
            sample.generate(d)
            _, privacy = aggregate.write_all(d)
            self.assertTrue(privacy["private_repo_names_visible_in_digest"])
            self.assertGreater(privacy["private_free_text_items_in_digest"], 0)


class NarrativeTests(Base):
    def check(self, narr):
        return narrative.validate(narr, self.stats, self.index)

    def test_sample_narrative_is_valid(self):
        errors, warnings = self.check(sample.sample_narrative())
        self.assertEqual(errors, [])

    def test_invented_repo_is_rejected(self):
        n = sample.sample_narrative()
        n["years"]["2022"]["highlights"][0]["evidence"] = ["example-org/does-not-exist"]
        errors, _ = self.check(n)
        self.assertTrue(any("does-not-exist" in e for e in errors))

    def test_limits_and_shape(self):
        n = sample.sample_narrative()
        n["years"]["2023"]["theme"] = "x" * 100
        n["years"]["1999"] = {}
        n["years"]["2024"]["highlights"] = n["years"]["2024"]["highlights"][:1]
        n["version"] = 2
        errors, _ = self.check(n)
        joined = " ".join(errors)
        for needle in ("theme", "1999", "highlights", "version"):
            self.assertIn(needle, joined)

    def test_missing_year_is_only_a_warning(self):
        n = sample.sample_narrative()
        del n["years"]["2025"]
        errors, warnings = self.check(n)
        self.assertEqual(errors, [])
        self.assertTrue(any("2025" in w for w in warnings))


class RenderTests(Base):
    def test_html_with_and_without_narrative(self):
        full = html_mod.build(self.stats, sample.sample_narrative())
        bare = html_mod.build(self.stats, None)
        for h in (full, bare):
            self.assertIn("Five years of building.", h)
            self.assertIn("<svg", h)
            self.assertIn("Methodology and limits", h)
        self.assertIn("Mobile app and first services", full)
        self.assertNotIn("Mobile app and first services", bare)
        self.assertIn("Most active repository", bare)  # automatic fallback highlights

    def test_untrusted_text_is_escaped(self):
        s = copy.deepcopy(self.stats)
        name = next(iter(s["repos"]))
        s["repos"][name]["blurb"] = '<script>alert(1)</script>'
        s["years"]["2022"]["notable_prs"].append({"date": "2022-01-01", "repo": name, "number": 1, "title": "<img src=x onerror=alert(1)>", "merged": True, "url": ""})
        n = sample.sample_narrative()
        n["summary"] = "<b>bold</b> & more"
        h = html_mod.build(s, n)
        self.assertNotIn("<script>alert(1)</script>", h)
        self.assertNotIn("<img src=x", h)
        self.assertIn("&lt;b&gt;bold&lt;/b&gt;", h)

    def test_markdown_report(self):
        m = md_mod.build(self.stats, sample.sample_narrative())
        self.assertIn("# Work report: demo-user", m)
        self.assertIn("## 2022: Mobile app and first services", m)
        self.assertIn("| **Total** |", m)

    def test_redacted_report_says_so(self):
        with tempfile.TemporaryDirectory() as d:
            sample.generate(d)
            stats, _ = aggregate.write_all(d, redact=True)
            stats.pop("_alias", None)
            self.assertIn("anonymised", html_mod.build(stats))


class SyntheticDataIsSafe(unittest.TestCase):
    def test_no_emails_or_real_hosts_in_samples(self):
        with tempfile.TemporaryDirectory() as d:
            sample.generate(d)
            aggregate.write_all(d)
            write_json(os.path.join(d, "narrative.json"), sample.sample_narrative())
            text = ""
            for f in glob.glob(os.path.join(d, "**", "*.json*"), recursive=True):
                text += open(f).read()
            self.assertIsNone(re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", text), "email-like string found")
            hosts = set(re.findall(r"https?://([^/\s\"]+)", text))
            self.assertLessEqual(hosts, {"example.com"})


if __name__ == "__main__":
    unittest.main()
