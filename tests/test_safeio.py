import ast
import contextlib
import io
import os
import tempfile
import unittest

from _path import SCRIPTS
from wr import cli, safeio, sample
from wr.util import ensure_private_dir, write_json, write_jsonl

PKG = os.path.join(SCRIPTS, "wr")


def read(path):
    with open(path) as f:
        return f.read()


def touch(path, text=""):
    with open(path, "w") as f:
        f.write(text)


class ConfinementTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = os.path.realpath(self.tmp.name)
        self.data = os.path.join(self.base, "data")
        self.outside = os.path.join(self.base, "outside")
        os.makedirs(self.outside)
        ensure_private_dir(self.data)

    def tearDown(self):
        self.tmp.cleanup()

    def test_writes_inside_work(self):
        write_json(os.path.join(self.data, "raw", "a.json"), {"a": 1})
        write_jsonl(os.path.join(self.data, "report", "x.jsonl"), [{"a": 1}])
        self.assertTrue(os.path.exists(os.path.join(self.data, "raw", "a.json")))

    def test_dotdot_and_absolute_escapes_are_refused(self):
        for p in (os.path.join(self.data, "..", "outside", "x.json"), os.path.join(self.outside, "x.json"),
                  os.path.join(self.data, "raw", "..", "..", "outside", "x.json"), "/tmp/git-rewind-escape.json"):
            with self.assertRaises(safeio.PathError, msg=p):
                write_json(p, {})
        self.assertEqual(os.listdir(self.outside), [])
        self.assertFalse(os.path.exists("/tmp/git-rewind-escape.json"))

    def test_sibling_with_the_same_prefix_is_refused(self):
        sibling = self.data + "-evil"
        os.makedirs(sibling)
        with self.assertRaises(safeio.PathError):
            write_json(os.path.join(sibling, "x.json"), {})

    def test_symlink_escapes_are_refused(self):
        os.symlink(self.outside, os.path.join(self.data, "link"))
        with self.assertRaises(safeio.PathError):
            write_json(os.path.join(self.data, "link", "x.json"), {})
        with self.assertRaises(safeio.PathError):
            safeio.makedirs(os.path.join(self.data, "link", "sub"))
        target = os.path.join(self.outside, "victim.txt")
        touch(target, "keep")
        os.symlink(target, os.path.join(self.data, "file.json"))  # the final component is a symlink
        with self.assertRaises(safeio.PathError):
            write_json(os.path.join(self.data, "file.json"), {})
        with self.assertRaises(safeio.PathError):
            safeio.remove(os.path.join(self.data, "file.json"))
        self.assertEqual(read(target), "keep")
        os.symlink(target, os.path.join(self.data, "x.json.tmp"))  # a planted temp file must not be followed
        with self.assertRaises(safeio.PathError):
            write_json(os.path.join(self.data, "x.json"), {})
        self.assertEqual(read(target), "keep")

    def test_deleting_outside_is_refused(self):
        victim = os.path.join(self.outside, "v.txt")
        touch(victim)
        with self.assertRaises(safeio.PathError):
            safeio.remove(victim)
        self.assertTrue(os.path.exists(victim))

    def test_nothing_is_writable_before_a_root_exists(self):
        saved = list(safeio._roots)
        safeio._roots[:] = []
        try:
            with self.assertRaises(safeio.PathError):
                write_json(os.path.join(self.data, "x.json"), {})
        finally:
            safeio._roots[:] = saved

    def test_foreign_non_empty_directory_is_not_adopted(self):
        project = os.path.join(self.base, "project")
        os.makedirs(project)
        touch(os.path.join(project, "main.py"))
        with self.assertRaises(SystemExit):
            ensure_private_dir(project)
        self.assertFalse(os.path.exists(os.path.join(project, safeio.MARKER)))

    def test_empty_and_legacy_directories_are_adopted(self):
        empty = os.path.join(self.base, "empty")
        os.makedirs(empty)
        ensure_private_dir(empty)
        self.assertTrue(os.path.exists(os.path.join(empty, safeio.MARKER)))
        legacy = os.path.join(self.base, "legacy")
        os.makedirs(os.path.join(legacy, "raw"))
        touch(os.path.join(legacy, "raw", "manifest.json"), "{}")
        ensure_private_dir(legacy)
        self.assertTrue(os.path.exists(os.path.join(legacy, safeio.MARKER)))


class CleanTests(unittest.TestCase):
    def run_cli(self, *argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = cli.main(list(argv))
        return code, buf.getvalue()

    def test_clean_needs_marker_and_yes(self):
        with tempfile.TemporaryDirectory() as t:
            d = os.path.join(t, "data")
            sample.generate(d)
            self.assertTrue(os.path.exists(os.path.join(d, safeio.MARKER)))
            code, out = self.run_cli("clean", "--dir", d)
            self.assertEqual(code, 1)
            self.assertIn("--yes", out)
            self.assertTrue(os.path.isdir(d))
            code, out = self.run_cli("clean", "--dir", d, "--yes")
            self.assertEqual(code, 0)
            self.assertFalse(os.path.exists(d))
            code, out = self.run_cli("clean", "--dir", d, "--yes")
            self.assertEqual((code, "Nothing to clean" in out), (0, True))

    def test_clean_refuses_a_directory_without_the_marker(self):
        with tempfile.TemporaryDirectory() as t:
            d = os.path.join(t, "project")
            os.makedirs(d)
            touch(os.path.join(d, "important.txt"))
            code, out = self.run_cli("clean", "--dir", d, "--yes")
            self.assertEqual(code, 1)
            self.assertIn(safeio.MARKER, out)
            self.assertTrue(os.path.exists(os.path.join(d, "important.txt")))

    def test_clean_refuses_symlinks_home_and_the_working_directory(self):
        with tempfile.TemporaryDirectory() as t:
            real = os.path.join(t, "real")
            sample.generate(real)
            link = os.path.join(t, "link")
            os.symlink(real, link)
            self.assertEqual(self.run_cli("clean", "--dir", link, "--yes")[0], 1)
            self.assertTrue(os.path.isdir(real))
            old = os.getcwd()
            os.chdir(os.path.join(real, "raw"))
            try:
                self.assertEqual(self.run_cli("clean", "--dir", real, "--yes")[0], 1)
            finally:
                os.chdir(old)
            self.assertTrue(os.path.isdir(real))
            home = os.path.join(t, "home")
            os.makedirs(home)
            touch(os.path.join(home, safeio.MARKER))
            saved = os.environ.get("HOME")
            os.environ["HOME"] = home
            try:
                self.assertEqual(self.run_cli("clean", "--dir", home, "--yes")[0], 1)
            finally:
                os.environ["HOME"] = saved
            self.assertTrue(os.path.isdir(home))

    def test_clean_does_not_follow_symlinks_inside(self):
        with tempfile.TemporaryDirectory() as t:
            d = os.path.join(t, "data")
            sample.generate(d)
            outside = os.path.join(t, "outside")
            os.makedirs(outside)
            touch(os.path.join(outside, "keep.txt"))
            os.symlink(outside, os.path.join(d, "link"))
            self.assertEqual(self.run_cli("clean", "--dir", d, "--yes")[0], 0)
            self.assertTrue(os.path.exists(os.path.join(outside, "keep.txt")))


class AllWritesGoThroughSafeioTests(unittest.TestCase):
    """Static check: no module except safeio.py opens files for writing or deletes or creates paths itself."""
    WRITE_CALLS = {("os", n) for n in ("remove", "unlink", "rmdir", "makedirs", "mkdir", "replace", "rename", "chmod", "symlink", "link")}
    WRITE_CALLS |= {("shutil", n) for n in ("rmtree", "copy", "copy2", "copyfile", "move", "copytree")}

    def test_no_direct_writes(self):
        offenders = []
        for base, _d, files in os.walk(PKG):
            for fn in files:
                if not fn.endswith(".py") or fn == "safeio.py":
                    continue
                with open(os.path.join(base, fn), encoding="utf-8") as fh:
                    tree = ast.parse(fh.read())
                for node in ast.walk(tree):
                    if not isinstance(node, ast.Call):
                        continue
                    f = node.func
                    if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and (f.value.id, f.attr) in self.WRITE_CALLS:
                        offenders.append(f"{fn}:{node.lineno} {f.value.id}.{f.attr}")
                    if isinstance(f, ast.Name) and f.id == "open":
                        mode = node.args[1] if len(node.args) > 1 else next((k.value for k in node.keywords if k.arg == "mode"), None)
                        if isinstance(mode, ast.Constant) and any(c in str(mode.value) for c in "wax+"):
                            offenders.append(f"{fn}:{node.lineno} open(..., {mode.value!r})")
        self.assertEqual(offenders, [])


if __name__ == "__main__":
    unittest.main()
