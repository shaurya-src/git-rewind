import contextlib
import copy
import io
import json
import os
import tempfile
import unittest

from _path import SCRIPTS
from wr import aggregate, cli, consent, narrative, sample
from wr.util import read_json

EXAMPLE = os.path.join(SCRIPTS, "..", "references", "narrative-example.json")


class NarrativeToolTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = cls.tmp.name
        sample.generate(cls.dir)
        cls.stats, _ = aggregate.write_all(cls.dir)
        consent.accept(cls.dir, 2)
        cls.index = read_json(os.path.join(cls.dir, "digest", "index.json"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_cli(self, *argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli.main(list(argv) + ["--dir", self.dir])
        return code, buf.getvalue()

    def test_example_file_is_valid(self):
        with open(EXAMPLE, encoding="utf-8") as f:
            example = json.load(f)
        errors, _ = narrative.validate(example, self.stats, self.index)
        self.assertEqual(errors, [])

    def test_template_has_every_year_and_exact_evidence(self):
        code, out = self.run_cli("narrative-template")
        self.assertEqual(code, 0)
        t = read_json(narrative.template_path(self.dir))
        self.assertEqual(sorted(t["years"]), self.stats["year_list"])
        self.assertEqual(t["_allowed_evidence"], self.index["allowed_evidence"])
        for y in t["years"].values():
            self.assertEqual((y["theme"], y["narrative"]), ("", ""))
            self.assertEqual(len(y["highlights"]), 2)

    def test_blank_template_fails_and_filled_template_passes(self):
        t = narrative.template(self.stats, self.index)
        errors, _ = narrative.validate(t, self.stats, self.index)
        self.assertTrue(errors)
        repo = self.index["allowed_evidence"]["repos"][0]
        summary_ok = copy.deepcopy(t)
        summary_ok["summary"] = "A short arc."
        for y in summary_ok["years"].values():
            y["theme"], y["narrative"] = "A theme", "A paragraph."
            for h in y["highlights"]:
                h["text"], h["evidence"] = "Built something.", [repo]
        errors, _ = narrative.validate(summary_ok, self.stats, self.index)
        self.assertEqual(errors, [])  # the underscore keys of the template are ignored

    def test_messages_say_how_to_fix(self):
        n = sample.sample_narrative()
        n["years"]["2022"]["highlights"][0]["evidence"] = ["example-org/mobile-ap"]  # a typo
        n["years"]["2023"]["theme"] = "x" * 80
        n["years"]["2024"]["highlights"] = n["years"]["2024"]["highlights"][:1]
        errors, _ = narrative.validate(n, self.stats, self.index)
        joined = "\n".join(errors)
        self.assertIn("Did you mean: example-org/mobile-app", joined)
        self.assertIn("Shorten it by 20", joined)
        self.assertIn("2 to 5 items (found 1)", joined)

    def test_broken_json_is_reported_not_raised(self):
        with tempfile.TemporaryDirectory() as d:
            sample.generate(d)
            aggregate.write_all(d)
            consent.accept(d, 2)
            with open(os.path.join(d, "narrative.json"), "w") as f:
                f.write('{"version": 1,}')
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = cli.main(["narrative-check", "--dir", d])
            self.assertEqual(code, 1)
            self.assertIn("not valid JSON", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
