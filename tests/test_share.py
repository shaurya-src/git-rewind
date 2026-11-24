import contextlib
import io
import os
import re
import tempfile
import unittest

from _path import SCRIPTS  # noqa: F401
from wr import aggregate, cli, sample, share
from wr.render import html as html_mod, markdown as md_mod
from wr.util import read_json

TOKEN = "ghp_" + "a1B2" * 9
EMAIL = "someone" + "@" + "example.org"


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(argv))
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else 1
        err.write(str(e.code))
    return code, out.getvalue() + err.getvalue()


def append(path, text):
    with open(path, "a", encoding="utf-8") as f:
        f.write(text)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = os.path.join(self.tmp.name, "data")
        sample.generate(self.d)
        self.report = os.path.join(self.d, "report")

    def tearDown(self):
        self.tmp.cleanup()

    def build(self, **kw):
        aggregate.write_all(self.d, **kw)
        code, out = run("render", "--dir", self.d, "--format", "html,md", "--no-narrative")
        self.assertEqual(code, 0, out)

    def md(self):
        return os.path.join(self.report, "report.md")

    def html(self):
        return os.path.join(self.report, "report.html")


class BannerTests(Fixture):
    def test_unredacted_report_with_private_repos_carries_the_banner_everywhere(self):
        aggregate.write_all(self.d)
        stats = read_json(os.path.join(self.d, "stats.json"))
        self.assertTrue(stats["meta"]["private_names_visible"])
        h, m = html_mod.build(stats, sample.sample_narrative()), md_mod.build(stats, sample.sample_narrative())
        self.assertGreaterEqual(h.count(share.BANNER), 4)  # cover, cover footer, page footer rule, closing footer
        self.assertIn('<p class="cv-banner">', h)
        self.assertIn('<footer class="doc-banner">', h)
        self.assertIn("contains private repository names</title>", h)
        self.assertTrue(m.startswith("# Work report") and f"> **{share.BANNER}**" in m)
        self.assertTrue(m.rstrip().endswith(f"_{share.BANNER}_"))

    def test_no_banner_when_private_names_are_hidden(self):
        for kw in ({"redact": True}, {"public_only": True}, {"level": 0}):
            aggregate.write_all(self.d, **kw)
            stats = read_json(os.path.join(self.d, "stats.json"))
            self.assertFalse(stats["meta"]["private_names_visible"], kw)
            self.assertNotIn(share.BANNER, html_mod.build(stats))
            self.assertNotIn(share.BANNER, md_mod.build(stats))

    def test_no_banner_for_a_public_only_account(self):
        stats = read_json(os.path.join(self.d, "raw", "repos.json"))
        aggregate.write_all(self.d, public_only=True)
        self.assertNotIn(share.BANNER, html_mod.build(read_json(os.path.join(self.d, "stats.json"))))


class ShareCheckTests(Fixture):
    def test_unredacted_report_passes_but_strict_fails(self):
        self.build()
        code, out = run("share-check", "--dir", self.d)
        self.assertEqual(code, 0, out)
        self.assertIn("by design", out)
        self.assertEqual(run("share-check", "--dir", self.d, "--strict")[0], 1)

    def test_output_is_counts_only(self):
        self.build()
        _, out = run("share-check", "--dir", self.d)
        for needle in ("storefront", "payments", "mobile-app", "infra-config"):
            self.assertNotIn(needle, out)
        self.assertRegex(out, r"private_repository_name x\d+")

    def test_missing_banner_always_fails(self):
        self.build()
        for f in (self.md(), self.html()):
            text = read(f).replace(share.BANNER, "")
            with open(f, "w", encoding="utf-8") as fh:
                fh.write(text)
        code, out = run("share-check", "--dir", self.d)
        self.assertEqual(code, 1)
        self.assertIn("missing_banner", out)

    def test_redacted_report_is_clean(self):
        self.build(redact=True)
        for argv in (("share-check",), ("share-check", "--strict")):
            code, out = run(*argv, "--dir", self.d)
            self.assertEqual(code, 0, out)
            self.assertIn("nothing found", out)
        self.assertIn("claims to be shareable", run("share-check", "--dir", self.d)[1])

    def test_a_private_name_in_a_redacted_report_fails_even_without_strict(self):
        self.build(redact=True)
        append(self.md(), "\nWe also worked on payments-service this year.\n")
        code, out = run("share-check", "--dir", self.d)
        self.assertEqual(code, 1)
        self.assertIn("private_repository_name x1", out)
        self.assertNotIn("payments", out)

    def test_names_come_from_the_redaction_map_and_raw_data_too(self):
        self.build(public_only=True)  # stats.json no longer lists private repos at all
        append(self.html(), "<p>See storefront-web and mobile-app</p>")
        code, out = run("share-check", "--dir", self.d)
        self.assertEqual(code, 1)
        self.assertIn("private_repository_name x2", out)

    def test_public_names_are_not_flagged(self):
        self.build(public_only=True)
        append(self.md(), "\nOpen source: design-system and dotfiles.\n")
        self.assertEqual(run("share-check", "--dir", self.d, "--strict")[0], 0)

    def test_email_path_and_secret_findings(self):
        self.build(redact=True)
        append(self.md(), f"\nContact {EMAIL}\nbuilt in /Users/someone/work and C:\\Users\\someone\\x and /home/someone/y\n{TOKEN}\n")
        code, out = run("share-check", "--dir", self.d)
        self.assertEqual(code, 1)
        self.assertIn("email x1", out)
        self.assertIn("local_path x3", out)
        self.assertIn("secret_or_identifier:github_token x1", out)
        for needle in (EMAIL, TOKEN, "someone"):
            self.assertNotIn(needle, out)

    def test_findings_in_an_unshared_report_fail_only_with_strict(self):
        self.build()
        append(self.md(), f"\nContact {EMAIL}\n")
        self.assertEqual(run("share-check", "--dir", self.d)[0], 0)
        self.assertEqual(run("share-check", "--dir", self.d, "--strict")[0], 1)

    def test_level_0_report_counts_as_shareable(self):
        self.build(level=0)
        self.assertEqual(run("share-check", "--dir", self.d)[0], 0)
        append(self.html(), "<p>storefront-web</p>")  # a real name leaking into an anonymised report
        self.assertEqual(run("share-check", "--dir", self.d)[0], 1)

    def test_html_markup_is_not_mistaken_for_findings(self):
        self.build(redact=True)
        self.assertEqual(run("share-check", "--dir", self.d, "--strict")[0], 0)  # svg paths, css and numbers are not text

    def test_nothing_to_check(self):
        aggregate.write_all(self.d)
        code, out = run("share-check", "--dir", self.d)
        self.assertEqual(code, 2)
        self.assertIn("render", out)
        self.assertEqual(run("share-check", "--dir", os.path.join(self.tmp.name, "empty"))[0], 2)


class PrivateNameSourcesTests(unittest.TestCase):
    def test_an_organisation_that_owns_only_private_repos_is_a_private_name(self):
        stats = {"meta": {"login": "me"}, "repos": {"secret-org/app": {"private": True}, "me/site": {"private": False},
                                                       "mixed-org/a": {"private": True}, "mixed-org/b": {"private": False}}}
        with tempfile.TemporaryDirectory() as d:
            full, short, orgs = share.private_names(d, stats)
        self.assertEqual(full, {"secret-org/app", "mixed-org/a"})
        self.assertEqual(orgs, {"secret-org"})
        self.assertEqual(short, {"app"})  # 'a' is too short to match safely

    def test_aliases_and_names_that_are_also_public_are_ignored(self):
        stats = {"meta": {"login": "me"}, "repos": {"private-repo-01": {"private": True}, "repo-02": {"private": True},
                                                       "x/tool": {"private": True}, "y/tool": {"private": False}}}
        with tempfile.TemporaryDirectory() as d:
            full, short, orgs = share.private_names(d, stats)
        self.assertEqual(short, set())
        self.assertEqual(full, {"x/tool"})


if __name__ == "__main__":
    unittest.main()
