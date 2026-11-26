import glob
import os
import re
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


class WorkflowTests(unittest.TestCase):
    def test_step_and_job_names_do_not_contain_an_unquoted_colon(self):
        """A plain YAML scalar containing ': ' is a syntax error; GitHub then runs nothing and shows a failed run."""
        files = glob.glob(os.path.join(ROOT, ".github", "workflows", "*.y*ml"))
        self.assertTrue(files)
        for f in files:
            for n, line in enumerate(open(f, encoding="utf-8"), 1):
                m = re.match(r"^\s*(?:-\s+)?(?:name|run|runs-on):\s+(.*\S)\s*$", line)
                if not m:
                    continue
                value = re.sub(r"\s+#.*$", "", m.group(1))  # a trailing comment is not part of the scalar
                if not value or value[0] in "\"'|>":
                    continue
                self.assertNotIn(": ", value, f"{os.path.basename(f)}:{n} has an unquoted ': ' in a plain scalar")


if __name__ == "__main__":
    unittest.main()
