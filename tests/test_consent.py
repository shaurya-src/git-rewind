import contextlib
import io
import json
import os
import tempfile
import unittest

from _path import SCRIPTS  # noqa: F401
from wr import aggregate, cli, consent, sample
from wr.util import read_json, write_json


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(argv))
    except SystemExit as e:
        code = e.code if isinstance(e.code, int) else 1
        err.write(str(e.code))
    return code, out.getvalue(), err.getvalue()


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = os.path.join(self.tmp.name, "data")
        sample.generate(self.d)

    def tearDown(self):
        self.tmp.cleanup()

    def with_narrative(self):
        write_json(os.path.join(self.d, "narrative.json"), sample.sample_narrative())


class DataFlowCardTests(Fixture):
    def test_card_shows_real_counts_and_the_choices(self):
        aggregate.write_all(self.d)
        p = read_json(os.path.join(self.d, "digest", "privacy.json"))
        code, out, _ = run("privacy", "--dir", self.d)
        self.assertEqual(code, 0)
        self.assertIn("What the model will read", out)
        self.assertIn("Public", out)
        self.assertIn("Private", out)
        self.assertIn("Repository names", out)
        self.assertIn("Commit headlines / PR titles / README text", out)
        self.assertIn("off", out)
        self.assertIn("Never read: your source code, diffs, tokens, email addresses, or the raw/ data folder.", out)
        for n in ("Continue", "Redact", "Public only", "Statistics only"):
            self.assertIn(n, out)
        row = [l for l in out.splitlines() if l.startswith("Repository names")][0].split()
        self.assertEqual((int(row[-2]), int(row[-1])), (p["repo_names_in_digest"]["public"], p["repo_names_in_digest"]["private"]))
        row = [l for l in out.splitlines() if l.startswith("Commit headlines")][0].split()
        self.assertEqual((int(row[-2]), int(row[-1])), (p["free_text_items_in_digest"]["public"], p["free_text_items_in_digest"]["private"]))
        self.assertGreater(int(row[-1]), 0)

    def test_card_never_prints_repo_names_or_text(self):
        aggregate.write_all(self.d)
        _, out, _ = run("privacy", "--dir", self.d)
        for needle in ("storefront", "payments", "dotfiles", "checkout"):
            self.assertNotIn(needle, out)

    def test_json_flag_keeps_the_machine_readable_output(self):
        aggregate.write_all(self.d)
        code, out, _ = run("privacy", "--dir", self.d, "--json")
        p = json.loads(out)
        self.assertEqual(p["deep_dive"], "off")
        self.assertIn("scrubbing", p)

    def test_card_for_a_level_0_digest_shows_zeroes(self):
        aggregate.write_all(self.d, level=0)
        _, out, _ = run("privacy", "--dir", self.d)
        row = [l for l in out.splitlines() if l.startswith("Repository names")][0].split()
        self.assertEqual(row[-2:], ["0", "0"])
        self.assertIn("Data level 0", out)

    def test_no_digest_gives_a_clear_message(self):
        code, _, err = run("privacy", "--dir", self.d)
        self.assertNotEqual(code, 0)
        self.assertIn("aggregate", err)


class ConsentGateTests(Fixture):
    def test_narrative_steps_refuse_without_consent(self):
        aggregate.write_all(self.d)
        self.with_narrative()
        for argv in (("narrative-check",), ("narrative-template",), ("render", "--format", "md")):
            code, out, err = run(*argv, "--dir", self.d)
            self.assertNotEqual(code, 0, argv)
            self.assertIn("No consent recorded", out + err, argv)
        self.assertFalse(os.path.exists(os.path.join(self.d, "report", "report.md")))
        self.assertFalse(os.path.exists(os.path.join(self.d, "narrative.template.json")))

    def test_render_without_a_narrative_needs_no_consent(self):
        aggregate.write_all(self.d)
        code, _, err = run("render", "--dir", self.d, "--format", "md")
        self.assertEqual(code, 0, err)
        self.assertTrue(os.path.exists(os.path.join(self.d, "report", "report.md")))

    def test_no_narrative_flag_needs_no_consent_even_if_a_narrative_exists(self):
        aggregate.write_all(self.d)
        self.with_narrative()
        code, _, err = run("render", "--dir", self.d, "--format", "md", "--no-narrative")
        self.assertEqual(code, 0, err)

    def test_accept_unlocks_the_narrative_steps(self):
        aggregate.write_all(self.d)
        self.with_narrative()
        code, out, _ = run("consent", "--accept", "--level", "2", "--dir", self.d)
        self.assertEqual(code, 0)
        self.assertIn("level 2", out)
        self.assertEqual(run("narrative-check", "--dir", self.d)[0], 0)
        self.assertEqual(run("render", "--dir", self.d, "--format", "md")[0], 0)
        self.assertEqual(run("narrative-template", "--dir", self.d)[0], 0)

    def test_record_contents(self):
        aggregate.write_all(self.d, redact=True)
        run("consent", "--accept", "--level", "2", "--choice", "redact", "--dir", self.d)
        rec = read_json(os.path.join(self.d, "consent.json"))
        self.assertEqual((rec["level"], rec["choice"], rec["redacted"]), (2, "redact", True))
        self.assertEqual(rec["digest_sha256"], consent.digest_hash(self.d))
        self.assertRegex(rec["accepted_at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertEqual(set(rec["counts"]), {"repo_names", "free_text_items", "private_repos_total", "secrets_redacted", "filtered_instruction_like"})
        self.assertEqual(rec["counts"]["repo_names"]["private"], 0)

    def test_a_changed_digest_voids_the_consent(self):
        aggregate.write_all(self.d)
        self.with_narrative()
        run("consent", "--accept", "--level", "2", "--dir", self.d)
        self.assertEqual(run("narrative-check", "--dir", self.d)[0], 0)
        aggregate.write_all(self.d, level=1)  # a different, lower level: the digest changes
        for argv in (("narrative-check",), ("render", "--format", "md")):
            code, out, err = run(*argv, "--dir", self.d)
            self.assertNotEqual(code, 0, argv)
            self.assertIn("digest changed", out + err)
        self.assertEqual(run("render", "--dir", self.d, "--format", "md", "--no-narrative")[0], 0)

    def test_editing_a_digest_file_voids_the_consent(self):
        aggregate.write_all(self.d)
        run("consent", "--accept", "--level", "2", "--dir", self.d)
        self.assertIsNone(consent.problem(self.d))
        path = os.path.join(self.d, "digest", "2023.json")
        with open(path, "a") as f:
            f.write(" ")
        self.assertIn("changed", consent.problem(self.d))

    def test_rerunning_the_same_aggregate_keeps_the_consent_valid(self):
        aggregate.write_all(self.d)
        run("consent", "--accept", "--level", "2", "--dir", self.d)
        aggregate.write_all(self.d)  # deterministic: identical digest
        self.assertIsNone(consent.problem(self.d))

    def test_level_must_match_the_digest(self):
        aggregate.write_all(self.d, level=1)
        code, _, err = run("consent", "--accept", "--level", "2", "--dir", self.d)
        self.assertNotEqual(code, 0)
        self.assertIn("level 1", err)
        self.assertFalse(os.path.exists(os.path.join(self.d, "consent.json")))
        code, _, err = run("consent", "--accept", "--dir", self.d)
        self.assertNotEqual(code, 0)
        self.assertIn("--level", err)

    def test_choices_must_match_what_the_digest_contains(self):
        aggregate.write_all(self.d)
        code, _, err = run("consent", "--accept", "--level", "2", "--choice", "redact", "--dir", self.d)
        self.assertNotEqual(code, 0)
        self.assertIn("aggregate --redact", err)
        code, _, err = run("consent", "--accept", "--level", "2", "--choice", "public-only", "--dir", self.d)
        self.assertNotEqual(code, 0)
        self.assertIn("aggregate --public-only", err)
        aggregate.write_all(self.d, redact=True)
        self.assertEqual(run("consent", "--accept", "--level", "2", "--choice", "redact", "--dir", self.d)[0], 0)
        aggregate.write_all(self.d, public_only=True)
        self.assertEqual(run("consent", "--accept", "--level", "2", "--choice", "public-only", "--dir", self.d)[0], 0)

    def test_statistics_only_blocks_any_narrative(self):
        aggregate.write_all(self.d)
        self.with_narrative()
        self.assertEqual(run("consent", "--accept", "--level", "2", "--choice", "stats-only", "--dir", self.d)[0], 0)
        for argv in (("narrative-check",), ("narrative-template",), ("render", "--format", "md")):
            code, out, err = run(*argv, "--dir", self.d)
            self.assertNotEqual(code, 0, argv)
            self.assertIn("statistics only", out + err)
        self.assertEqual(run("render", "--dir", self.d, "--format", "md", "--no-narrative")[0], 0)

    def test_unknown_choice_is_rejected(self):
        aggregate.write_all(self.d)
        self.assertNotEqual(run("consent", "--accept", "--level", "2", "--choice", "sure", "--dir", self.d)[0], 0)

    def test_status_without_accept(self):
        aggregate.write_all(self.d)
        code, out, _ = run("consent", "--dir", self.d)
        self.assertEqual(code, 1)
        self.assertIn("No consent recorded", out)
        run("consent", "--accept", "--level", "2", "--dir", self.d)
        code, out, _ = run("consent", "--dir", self.d)
        self.assertEqual(code, 0)
        self.assertIn("covers the current digest", out)

    def test_demo_works_and_leaves_a_valid_consent(self):
        d = os.path.join(self.tmp.name, "demo")
        code, _, err = run("demo", "--dir", d, "--format", "md")
        self.assertEqual(code, 0, err)
        self.assertTrue(read_json(os.path.join(d, "consent.json"))["synthetic_demo_data"])
        self.assertEqual(run("render", "--dir", d, "--format", "md")[0], 0)


if __name__ == "__main__":
    unittest.main()
