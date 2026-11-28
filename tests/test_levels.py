import contextlib
import glob
import io
import json
import os
import re
import tempfile
import unittest

from _path import SCRIPTS  # noqa: F401
from wr import aggregate, cli, sample, scrub
from wr.render import html as html_mod, markdown as md_mod
from wr.util import read_json, read_jsonl

REPO_LEVEL_FIELDS = ("language", "years", "first", "last")  # absent (empty) below level 1
DIGEST_TEXT_KEYS = {"commit_headlines", "sample_pr_titles", "github_description", "readme_excerpt"}  # level 2 only
DIGEST_L1_KEYS = {"active", "language"}


def free_text(d):
    """Every free-text string in the raw data that level 2 may expose."""
    raw = os.path.join(d, "raw")
    out = set()
    for f in glob.glob(os.path.join(raw, "commits", "*.jsonl")):
        out |= {c["headline"] for c in read_jsonl(f) if not c["merge"]}
    for name in ("prs.jsonl", "reviews.jsonl", "issues.jsonl"):
        out |= {r["title"] for r in read_jsonl(os.path.join(raw, name)) if not r["title"].startswith("Bump")}
    for m in read_json(os.path.join(raw, "repos.json")):
        out |= {m["description"], m["readme"]}
    return {t for t in out if len(t) > 12}


def all_text(d):
    files = glob.glob(os.path.join(d, "digest", "*.json")) + [os.path.join(d, "stats.json")]
    return "".join(open(f, encoding="utf-8").read() for f in files)


def walk_keys(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield k
            yield from walk_keys(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from walk_keys(v)


class LevelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.base = cls.tmp.name
        cls.raw_dir = os.path.join(cls.base, "src")
        sample.generate(cls.raw_dir)
        cls.texts = free_text(cls.raw_dir)
        meta = read_json(os.path.join(cls.raw_dir, "raw", "repos.json"))
        cls.names = [m["full_name"] for m in meta]
        cls.private = [m["full_name"] for m in meta if m["private"]]
        cls.public = [m["full_name"] for m in meta if not m["private"]]
        cls.short = {n.split("/")[1] for n in cls.names}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_level(self, level, **kw):
        d = os.path.join(self.base, f"l{level}-" + "-".join(sorted(kw)) + str(len(os.listdir(self.base))))
        sample.generate(d)
        stats, privacy = aggregate.write_all(d, level=level, **kw)
        return d, stats, privacy

    def digest_docs(self, d):
        return {os.path.basename(f): read_json(f) for f in glob.glob(os.path.join(d, "digest", "*.json"))}

    # ---------- level 0 ----------

    def test_level_0_has_no_names_dates_or_text(self):
        d, stats, privacy = self.run_level(0)
        blob = all_text(d)
        for n in self.names:
            self.assertNotIn(n, blob)
        for n in self.short:
            self.assertIsNone(re.search(r"(?<![\w-])" + re.escape(n) + r"(?![\w-])", blob), n)
        for t in self.texts:
            self.assertNotIn(t, blob)
        self.assertTrue(all(re.fullmatch(r"repo-\d\d", n) for n in stats["repos"]), list(stats["repos"]))
        for n, info in stats["repos"].items():
            self.assertEqual((info["blurb"], info["language"], info["years"], info["first"], info["last"]), ("", "", [], "", ""), n)
        self.assertEqual(stats["timeline"]["rows"], [])
        for y in stats["years"].values():
            self.assertEqual(y["notable_prs"], [])
            for r in y["repos"]:
                self.assertRegex(r["name"], r"^repo-\d\d$")
                self.assertEqual((r["first"], r["last"]), ("", ""))
            for name, _n in y["review_repos"]:
                self.assertRegex(name, r"^repo-\d\d$")
        docs = self.digest_docs(d)
        keys = set()
        for doc in docs.values():
            keys |= set(walk_keys(doc))
        self.assertFalse(keys & (DIGEST_TEXT_KEYS | DIGEST_L1_KEYS), keys & (DIGEST_TEXT_KEYS | DIGEST_L1_KEYS))
        self.assertEqual(docs["index.json"]["describe_repos"], [])  # these entries carry language and years
        self.assertEqual(docs["index.json"]["allowed_evidence"]["prs"], [])
        self.assertTrue(all(re.fullmatch(r"repo-\d\d", r) for r in docs["index.json"]["allowed_evidence"]["repos"]))
        self.assertEqual(privacy["repo_names_in_digest"], {"public": 0, "private": 0})
        self.assertEqual(privacy["free_text_items_in_digest"], {"public": 0, "private": 0})
        self.assertEqual(privacy["owners"], [])
        self.assertFalse(stats["meta"]["private_names_visible"])
        self.assertEqual((stats["meta"]["level"], docs["index.json"]["level"], privacy["level"]), (0, 0, 0))

    def test_level_0_aliases_public_repos_too_and_writes_the_map(self):
        d, stats, _ = self.run_level(0)
        m = read_json(os.path.join(d, "redaction_map.json"))
        self.assertTrue(set(self.names) <= set(m))  # real name -> alias, public repos included
        self.assertEqual(m["demo-user/dotfiles"][:5], "repo-")

    def test_level_0_hides_filter_names(self):
        d = os.path.join(self.base, "filters")
        sample.generate(d)
        man = read_json(os.path.join(d, "raw", "manifest.json"))
        man["options"].update(orgs=["secret-org"], exclude=["secret-org/*-fork"])
        from wr.util import write_json
        write_json(os.path.join(d, "raw", "manifest.json"), man)
        for level, redact in ((0, False), (2, True)):
            stats, _ = aggregate.write_all(d, level=level, redact=redact)
            self.assertNotIn("secret-org", all_text(d))
            self.assertTrue(stats["meta"]["filters_hidden"])
            self.assertNotIn("secret-org", html_mod.build(stats))
            self.assertNotIn("secret-org", md_mod.build(stats))
        stats, _ = aggregate.write_all(d, level=2)
        self.assertEqual(stats["meta"]["orgs_filter"], ["secret-org"])

    # ---------- level 1 ----------

    def test_level_1_has_names_and_dates_but_no_free_text(self):
        d, stats, privacy = self.run_level(1)
        blob = all_text(d)
        for t in self.texts:
            self.assertNotIn(t, blob)
        for n in ("example-org/storefront-web", "demo-user/dotfiles"):
            self.assertIn(n, stats["repos"])
        info = stats["repos"]["example-org/storefront-web"]
        self.assertEqual(info["blurb"], "")
        self.assertEqual(info["language"], "TypeScript")
        self.assertTrue(info["first"] and info["last"] and info["years"])
        self.assertTrue(stats["timeline"]["rows"])
        for y in stats["years"].values():
            self.assertEqual(y["notable_prs"], [])
        docs = self.digest_docs(d)
        keys = set()
        for doc in docs.values():
            keys |= set(walk_keys(doc))
        self.assertFalse(keys & DIGEST_TEXT_KEYS, keys & DIGEST_TEXT_KEYS)
        self.assertTrue(DIGEST_L1_KEYS <= keys)
        self.assertEqual(docs["index.json"]["allowed_evidence"]["prs"], [])
        self.assertIn("example-org/storefront-web", docs["index.json"]["allowed_evidence"]["repos"])
        self.assertEqual(privacy["free_text_items_in_digest"], {"public": 0, "private": 0})
        self.assertGreater(privacy["repo_names_in_digest"]["private"], 0)
        self.assertEqual(privacy["scrubbing"]["items_checked"], 0)

    def test_level_1_with_redact_aliases_private_repos(self):
        d, stats, privacy = self.run_level(1, redact=True)
        blob = all_text(d)
        for n in self.private:
            self.assertNotIn(n, blob)
        self.assertIn("demo-user/dotfiles", blob)
        self.assertIn("private-repo-01", blob)
        self.assertEqual(privacy["repo_names_in_digest"]["private"], 0)

    # ---------- level 2 ----------

    def test_level_2_is_the_scrubbed_free_text_level(self):
        d, stats, privacy = self.run_level(2)
        blob = all_text(d)
        self.assertIn("Customer-facing web storefront.", blob)
        keys = set()
        for doc in self.digest_docs(d).values():
            keys |= set(walk_keys(doc))
        self.assertTrue(DIGEST_TEXT_KEYS <= keys, DIGEST_TEXT_KEYS - keys)
        self.assertGreater(privacy["free_text_items_in_digest"]["private"], 0)
        self.assertGreater(privacy["free_text_items_in_digest"]["public"], 0)
        self.assertTrue(any(y["notable_prs"] for y in stats["years"].values()))
        self.assertEqual(privacy["level"], 2)

    def test_default_level_is_2(self):
        d = os.path.join(self.base, "default")
        sample.generate(d)
        stats, privacy = aggregate.write_all(d)
        self.assertEqual((stats["meta"]["level"], privacy["level"]), (2, 2))

    # ---------- every level ----------

    def test_nothing_above_the_level_leaks_into_any_file(self):
        for level in (0, 1):
            d, _, _ = self.run_level(level)
            everything = "".join(open(f, encoding="utf-8").read()
                                 for f in glob.glob(os.path.join(d, "**", "*.json"), recursive=True)
                                 if os.sep + "raw" + os.sep not in f and not f.endswith("redaction_map.json"))
            for t in self.texts:
                self.assertNotIn(t, everything, (level, t))

    def test_public_only_works_at_every_level(self):
        for level in (0, 1, 2):
            d, stats, privacy = self.run_level(level, public_only=True)
            blob = all_text(d)
            for n in self.private:
                self.assertNotIn(n, blob, (level, n))
                self.assertNotIn(n.split("/")[1], blob, (level, n))
            self.assertFalse(any(i["private"] for i in stats["repos"].values()))
            self.assertTrue(stats["meta"]["public_only"])
            self.assertEqual(privacy["private_repos_total"], 0)
            self.assertEqual(privacy["free_text_items_in_digest"]["private"], 0)
        full = self.run_level(2)[1]["totals"]["commits"]
        self.assertLess(self.run_level(2, public_only=True)[1]["totals"]["commits"], full)

    def test_redact_works_at_every_level(self):
        for level in (0, 1, 2):
            d, stats, privacy = self.run_level(level, redact=True)
            blob = all_text(d)
            for n in self.private:
                self.assertNotIn(n, blob)
            self.assertFalse(privacy["private_repo_names_visible_in_digest"])
            self.assertEqual(privacy["free_text_items_in_digest"]["private"], 0)
            self.assertFalse(stats["meta"]["private_names_visible"])
            self.assertNotIn("checkout form", blob)

    def test_stale_redaction_map_is_removed_when_no_longer_needed(self):
        d = os.path.join(self.base, "stale")
        sample.generate(d)
        aggregate.write_all(d, redact=True)
        self.assertTrue(os.path.exists(os.path.join(d, "redaction_map.json")))
        aggregate.write_all(d)
        self.assertFalse(os.path.exists(os.path.join(d, "redaction_map.json")))

    # ---------- reports degrade gracefully ----------

    def test_reports_render_at_every_level_without_text(self):
        for level in (0, 1, 2):
            d, stats, _ = self.run_level(level)
            stats.pop("_alias", None)
            for out in (html_mod.build(stats), md_mod.build(stats)):
                self.assertIn("Methodology" if out.lstrip().startswith("<") else "## Limits", out)
                if level < 2:
                    self.assertNotIn("What it is", out)
                    for t in self.texts:
                        self.assertNotIn(t, out)
        h1 = html_mod.build(self.run_level(1)[1])
        self.assertIn("Pull request titles are not included at data level 1.", h1)
        h0 = html_mod.build(self.run_level(0)[1])
        self.assertIn("not included at data level 0", h0)
        self.assertIn("All repository names are anonymised", h0)
        self.assertIn("What it is", html_mod.build(self.run_level(2)[1]))

    def test_a_narrative_can_add_descriptions_back_at_level_1(self):
        d, stats, _ = self.run_level(1)
        idx = read_json(os.path.join(d, "digest", "index.json"))
        narr = {"version": 1, "repos": {"example-org/storefront-web": "The storefront."}}
        self.assertEqual(aggregate_validate(narr, stats, idx), [])
        self.assertIn("What it is", html_mod.build(stats, narr))


def aggregate_validate(narr, stats, idx):
    from wr import narrative
    return narrative.validate(narr, stats, idx)[0]


class LevelCliTests(unittest.TestCase):
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = cli.main(list(argv))
        except SystemExit as e:
            code = e.code
            err.write(str(e.code))
        return code, out.getvalue() + err.getvalue()

    def test_level_3_is_refused_with_a_clear_message(self):
        with tempfile.TemporaryDirectory() as d:
            sample.generate(d)
            code, out = self.run_cli("aggregate", "--dir", d, "--level", "3")
            self.assertNotEqual(code, 0)
            self.assertIn("reserved", out)
            self.assertFalse(os.path.exists(os.path.join(d, "stats.json")))
            code, out = self.run_cli("aggregate", "--dir", d, "--level", "9")
            self.assertNotEqual(code, 0)
            self.assertIn("Unknown data level", out)

    def test_aggregate_level_flag_end_to_end(self):
        with tempfile.TemporaryDirectory() as d:
            sample.generate(d)
            code, out = self.run_cli("aggregate", "--dir", d, "--level", "1", "--public-only")
            self.assertEqual(code, 0, out)
            self.assertIn("level 1", out)
            self.assertEqual(read_json(os.path.join(d, "stats.json"))["meta"]["level"], 1)
            self.assertEqual(json.loads(open(os.path.join(d, "digest", "privacy.json")).read())["private_repos_total"], 0)


if __name__ == "__main__":
    unittest.main()
