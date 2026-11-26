import ast
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import unittest

from _path import SCRIPTS
from wr import harden

SCRIPT = os.path.join(SCRIPTS, "rewind.py")
ROOT = os.path.abspath(os.path.join(SCRIPTS, "..", "..", ".."))
DOC = os.path.join(ROOT, "docs", "v2", "hardened-mode.md")


def blocks(text):
    """Every settings JSON block between the markers, keyed by phase."""
    return {m.group(1): json.loads(m.group(2)) for m in
            re.finditer(r"--- settings JSON \(phase: (\w+)\) ---\n(.*?)\n--- end settings JSON ---", text, re.S)}


def run(*argv, cwd=None, env=None):
    return subprocess.run([sys.executable, SCRIPT, "harden", *argv], capture_output=True, text=True, cwd=cwd, env=env)


class HardenOutputTests(unittest.TestCase):
    def test_each_phase_prints_valid_json(self):
        for phase in harden.PHASES:
            r = run("--print", "--phase", phase)
            self.assertEqual(r.returncode, 0, r.stderr)
            found = blocks(r.stdout)
            self.assertEqual(list(found), [phase])
            self.assertIn("permissions", found[phase])
            self.assertIn("sandbox", found[phase])

    def test_both_phases_by_default(self):
        r = run("--print")
        self.assertEqual(sorted(blocks(r.stdout)), ["collect", "narrate"])

    def test_output_matches_the_documented_settings(self):
        with open(DOC, encoding="utf-8") as f:
            documented = [json.loads(b) for b in re.findall(r"```json\n(.*?)\n```", f.read(), re.S)]
        printed = blocks(run("--print").stdout)
        self.assertEqual([printed["collect"], printed["narrate"]], documented)

    def test_phase_content(self):
        s = {p: harden.settings(p) for p in harden.PHASES}
        self.assertEqual(s["collect"]["sandbox"]["network"]["allowedDomains"], ["api.github.com"])
        self.assertEqual(s["narrate"]["sandbox"]["network"]["allowedDomains"], [])
        self.assertIn("Read(./git-rewind-data/raw/**)", s["narrate"]["permissions"]["deny"])
        for p in s.values():
            self.assertTrue({"WebFetch", "WebSearch"} <= set(p["permissions"]["deny"]))
        self.assertNotIn("stats.json", json.dumps(s))  # the validator and renderer need it
        self.assertNotIn("digest", json.dumps(s))

    def test_custom_directory_is_used_in_the_paths(self):
        found = blocks(run("--print", "--phase", "narrate", "--dir", "my-data").stdout)["narrate"]
        self.assertIn("Read(./my-data/raw/**)", found["permissions"]["deny"])
        self.assertEqual(found["sandbox"]["filesystem"]["denyRead"][0], "./my-data/raw")

    def test_marked_experimental_with_undo_and_honest_limits(self):
        out = run("--print").stdout
        for needle in ("EXPERIMENTAL", "print-only", "How to undo", "not a guarantee", "paste", "not been verified"):
            self.assertIn(needle, out)

    def test_print_flag_is_required(self):
        r = run()
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("only prints", r.stderr)
        self.assertEqual(r.stdout, "")

    def test_unknown_phase_is_rejected(self):
        self.assertNotEqual(run("--print", "--phase", "other").returncode, 0)


class HardenWritesNothingTests(unittest.TestCase):
    def test_runs_in_a_read_only_directory_and_creates_nothing(self):
        with tempfile.TemporaryDirectory() as t:
            work, home = os.path.join(t, "work"), os.path.join(t, "home")
            os.makedirs(os.path.join(work, ".claude"))
            os.makedirs(home)
            settings = os.path.join(work, ".claude", "settings.local.json")
            with open(settings, "w") as f:
                f.write('{"sentinel": "do-not-read-me"}')
            os.chmod(settings, 0o400)
            os.chmod(os.path.join(work, ".claude"), 0o500)
            os.chmod(work, 0o500)
            before = sorted(os.listdir(work)), os.stat(settings).st_mtime_ns
            try:
                env = dict(os.environ, HOME=home, XDG_CONFIG_HOME=home)
                base = os.path.join(t, "baseline-home")  # the interpreter itself may create caches under HOME on some systems
                os.makedirs(base)
                subprocess.run([sys.executable, "-c", "pass"], env=dict(env, HOME=base), check=True)
                for argv in (("--print",), ("--print", "--phase", "collect"), ("--print", "--phase", "narrate", "--dir", "x")):
                    r = run(*argv, cwd=work, env=env)
                    self.assertEqual(r.returncode, 0, r.stderr)
                    self.assertNotIn("do-not-read-me", r.stdout + r.stderr)  # the settings file is not read
                after = sorted(os.listdir(work)), os.stat(settings).st_mtime_ns
                self.assertEqual(before, after)
                self.assertEqual(sorted(os.listdir(home)), sorted(os.listdir(base)))
                self.assertFalse(os.path.exists(os.path.join(work, "git-rewind-data")))
            finally:
                os.chmod(work, stat.S_IRWXU)
                os.chmod(os.path.join(work, ".claude"), stat.S_IRWXU)
                os.chmod(settings, 0o600)

    def test_the_module_cannot_write_read_or_use_the_network(self):
        path = os.path.join(SCRIPTS, "wr", "harden.py")
        with open(path, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        imports = {n.names[0].name for n in ast.walk(tree) if isinstance(n, ast.Import)}
        imports |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        self.assertEqual(imports, {"__future__", "json"})
        calls = {n.func.id for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
        self.assertFalse(calls & {"open", "exec", "eval", "__import__"})


if __name__ == "__main__":
    unittest.main()
