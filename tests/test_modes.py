import contextlib
import io
import os
import stat
import tempfile
import unittest

from _path import SCRIPTS  # noqa: F401
from wr import cli, sample
from wr.render import pdf as pdf_mod


def mode(path):
    return stat.S_IMODE(os.stat(path).st_mode)


class FileModeTests(unittest.TestCase):
    def setUp(self):
        self.old_umask = os.umask(0o022)  # a permissive shell; the tool must tighten it itself

    def tearDown(self):
        os.umask(self.old_umask)

    def run_cli(self, *argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            return cli.main(list(argv))

    def test_directories_are_0700_and_files_0600(self):
        with tempfile.TemporaryDirectory() as t:
            d = os.path.join(t, "data")
            formats = "html,md,pdf" if pdf_mod.find_browser() else "html,md"
            self.assertEqual(self.run_cli("demo", "--dir", d, "--format", formats), 0)
            self.assertEqual(mode(d), 0o700)
            seen = 0
            for base, dirs, files in os.walk(d):
                for n in dirs:
                    self.assertEqual(mode(os.path.join(base, n)), 0o700, os.path.join(base, n))
                for n in files:
                    self.assertEqual(mode(os.path.join(base, n)), 0o600, os.path.join(base, n))
                    seen += 1
            self.assertGreater(seen, 20)
            self.assertIn("*", open(os.path.join(d, ".gitignore")).read().splitlines())

    def test_an_existing_loose_directory_we_own_is_tightened(self):
        with tempfile.TemporaryDirectory() as t:
            d = os.path.join(t, "data")
            os.makedirs(d, mode=0o755)
            os.chmod(d, 0o755)
            sample.generate(d)
            self.assertEqual(mode(d), 0o700)

    def test_the_cli_sets_a_private_umask(self):
        self.run_cli("status", "--dir", tempfile.gettempdir())
        current = os.umask(0o022)
        os.umask(current)
        self.assertEqual(current, 0o077)


if __name__ == "__main__":
    unittest.main()
