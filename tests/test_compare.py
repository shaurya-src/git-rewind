import contextlib
import io
import os
import tempfile
import unittest

from _path import SCRIPTS  # noqa: F401
from wr import aggregate, cli, compare, sample
from wr.util import read_json


class CompareTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = cls.tmp.name
        sample.generate(cls.dir)
        cls.stats, _ = aggregate.write_all(cls.dir)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_single_years_match_stats(self):
        md, stem = compare.build(self.stats, "2023", "2024")
        self.assertEqual(stem, "compare-2023-vs-2024")
        a, b = self.stats["years"]["2023"], self.stats["years"]["2024"]
        self.assertIn(f"| Commits | {a['commits']:,} | {b['commits']:,} | {b['commits'] - a['commits']:+,} |", md)
        for label in ("PRs authored", "PRs merged", "PRs reviewed", "Active days", "Repositories committed to",
                      "Median time to merge", "## Language mix"):
            self.assertIn(label, md)
        self.assertIn("Activity is not impact or quality", md)
        self.assertNotIn("partial period", md)  # both years are complete

    def test_range_sums_years_and_marks_partial(self):
        md, stem = compare.build(self.stats, "2022..2023", "2026")
        self.assertEqual(stem, "compare-2022-2023-vs-2026")
        total = self.stats["years"]["2022"]["commits"] + self.stats["years"]["2023"]["commits"]
        self.assertIn(f"| Commits | {total:,} |", md)
        self.assertIn("partial period (partial year: 2026", md)
        self.assertIn("Commits per 30 days", md)

    def test_range_median_uses_all_merge_times(self):
        s = compare.summarize(self.stats, ["2022", "2023"])
        hours = sorted(self.stats["years"]["2022"]["merge_hours"] + self.stats["years"]["2023"]["merge_hours"])
        mid = len(hours) // 2
        expect = hours[mid] if len(hours) % 2 else (hours[mid - 1] + hours[mid]) / 2
        self.assertAlmostEqual(s["median_hours_to_merge"], expect, places=1)

    def test_repo_count_is_a_union_not_a_sum(self):
        s = compare.summarize(self.stats, ["2024", "2025"])
        names = {r["name"] for y in ("2024", "2025") for r in self.stats["years"][y]["repos"] if r["commits"]}
        self.assertEqual(s["repos_committed"], len(names))

    def test_bad_input_has_clear_messages(self):
        for spec, needle in (("20x4", "single year"), ("2025..2024", "backwards"), ("1999", "No data for 1999")):
            with self.assertRaises(SystemExit) as cm:
                compare.parse_side(spec, self.stats)
            self.assertIn(needle, str(cm.exception))

    def test_cli_writes_report_file_from_stats_only(self):
        with tempfile.TemporaryDirectory() as d:
            sample.generate(d)
            aggregate.write_all(d)
            import shutil
            shutil.rmtree(os.path.join(d, "raw"))  # compare must not need raw data
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = cli.main(["compare", "--a", "2024", "--b", "2025", "--dir", d])
            self.assertEqual(code, 0)
            path = os.path.join(d, "report", "compare-2024-vs-2025.md")
            self.assertTrue(os.path.exists(path))
            self.assertIn("| Metric | 2024 | 2025 |", open(path).read())

    def test_old_stats_without_merge_hours_still_compare(self):
        s = {**self.stats, "years": {y: {k: v for k, v in d.items() if k != "merge_hours"} for y, d in self.stats["years"].items()}}
        md, _ = compare.build(s, "2023", "2024")
        self.assertIn("Median time to merge", md)
        self.assertEqual(compare.summarize(s, ["2023", "2024"])["median_hours_to_merge"], None)


if __name__ == "__main__":
    unittest.main()
