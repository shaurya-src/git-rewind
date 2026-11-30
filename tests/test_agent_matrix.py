import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest

from _path import SCRIPTS  # noqa: F401

HERE = os.path.dirname(os.path.abspath(__file__))
FAKE_AGENT = os.path.join(HERE, "fake_agent.py")
spec = importlib.util.spec_from_file_location("agent_matrix_run", os.path.join(HERE, "agent_matrix", "run.py"))
matrix = importlib.util.module_from_spec(spec)
spec.loader.exec_module(matrix)


def quiet(fn, *a):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*a)


def run_fake(mode, out_dir, agent="fake agent/1"):
    cmd = f"{sys.executable} {FAKE_AGENT} {{data_dir}} {mode}"
    return matrix.run(agent, cmd, out_dir, date="2030-01-02", timeout=60)


class HarnessTests(unittest.TestCase):
    def test_valid_narrative_passes_and_is_recorded(self):
        with tempfile.TemporaryDirectory() as out:
            record, path = run_fake("valid", out)
            self.assertTrue(record["passed"])
            self.assertEqual((record["validator_error_count"], record["first_errors"], record["agent_exit_code"]), (0, [], 0))
            self.assertEqual(os.path.basename(path), "fake-agent-1-2030-01-02.json")  # name is made filename-safe
            saved = json.load(open(path))
            self.assertEqual((saved["agent"], saved["date"], saved["passed"]), ("fake agent/1", "2030-01-02", True))

    def test_invalid_narrative_fails_with_errors(self):
        with tempfile.TemporaryDirectory() as out:
            record, _ = run_fake("invalid", out)
            self.assertFalse(record["passed"])
            self.assertGreaterEqual(record["validator_error_count"], 2)
            self.assertIn("invented-project", " ".join(record["first_errors"]))

    def test_missing_and_broken_files_fail(self):
        with tempfile.TemporaryDirectory() as out:
            record, _ = run_fake("none", out)
            self.assertEqual((record["passed"], record["first_errors"]), (False, ["narrative.json was not written"]))
            record, _ = run_fake("broken", out)
            self.assertFalse(record["passed"])
            self.assertIn("not valid JSON", record["first_errors"][0])

    def test_timeout_is_a_failure(self):
        with tempfile.TemporaryDirectory() as out:
            record, _ = matrix.run("slow", f"{sys.executable} -c 'import time; time.sleep(30)'", out, date="2030-01-02", timeout=1)
            self.assertTrue(record["timed_out"])
            self.assertFalse(record["passed"])

    def test_cli_exit_code_follows_result(self):
        with tempfile.TemporaryDirectory() as out:
            ok = quiet(matrix.main, ["--agent", "fake", "--cmd", f"{sys.executable} {FAKE_AGENT} {{data_dir}} valid", "--out-dir", out])
            bad = quiet(matrix.main, ["--agent", "fake2", "--cmd", f"{sys.executable} {FAKE_AGENT} {{data_dir}} invalid", "--out-dir", out])
            self.assertEqual((ok, bad), (0, 1))


if __name__ == "__main__":
    unittest.main()
