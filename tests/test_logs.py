import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from _path import SCRIPTS
from wr import cli, collect, ghapi
from wr.util import read_json

FAKE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fake_gh.py")
SCRIPT = os.path.join(SCRIPTS, "rewind.py")
NAMES = ("alpha", "beta", "gamma", "lib", "example-org", "external-org", "api.github.com")  # nothing the account owns may be printed
WINDOW = ["--since", "2026-05-01", "--until", "2026-06-30"]


def rewind(*argv, **env):
    e = dict(os.environ, GIT_REWIND_GH=FAKE, **env)
    return subprocess.run([sys.executable, SCRIPT, *argv], capture_output=True, text=True, env=e)


class NoNamesInOutputTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = os.path.join(self.tmp.name, "data")

    def tearDown(self):
        self.tmp.cleanup()

    def assert_clean(self, r):
        for stream in (r.stdout, r.stderr):
            for n in NAMES:
                self.assertNotIn(n, stream, f"{n!r} leaked into the output")

    def test_a_failing_repository_is_reported_without_its_name(self):
        for var in ("FAKE_GH_FAIL", "FAKE_GH_FAIL_GRAPHQL"):
            d = os.path.join(self.tmp.name, var)
            r = rewind("collect", "--dir", d, *WINDOW, **{var: "example-org/beta"})
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assert_clean(r)
            self.assertEqual(json.loads(r.stdout)["failures"], 1)
            man = read_json(os.path.join(d, "raw", "manifest.json"))
            self.assertEqual([f["repo"] for f in man["failures"]], ["example-org/beta"])  # the local manifest keeps the details
            self.assertIn("Could not resolve", man["failures"][0]["error"])

    def test_a_fatal_error_is_reported_without_names(self):
        r = rewind("collect", "--dir", self.d, *WINDOW, FAKE_GH_FAIL_ALL="1")
        self.assertEqual(r.returncode, 1)
        self.assertIn("error:", r.stderr)
        self.assertIn("HTTP 404", r.stderr)
        self.assert_clean(r)
        r = rewind("collect", "--plan", *WINDOW, FAKE_GH_FAIL_ALL="1")
        self.assertEqual(r.returncode, 1)
        self.assert_clean(r)

    def test_doctor_and_status_do_not_print_names_on_failure(self):
        r = rewind("doctor", FAKE_GH_FAIL_ALL="1")
        self.assertNotEqual(r.returncode, 0)
        self.assert_clean(r)

    def test_unexpected_errors_print_no_traceback_text(self):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("wr.aggregate.write_all", side_effect=KeyError("example-org/beta")), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["aggregate", "--dir", self.d])
        self.assertEqual(code, 1)
        self.assertIn("KeyError", err.getvalue())
        self.assertNotIn("example-org", err.getvalue() + out.getvalue())

    def test_retry_log_does_not_echo_github_text(self):
        err = io.StringIO()
        fake = mock.Mock(returncode=1, stdout="", stderr="HTTP 502: bad gateway for example-org/beta")
        with mock.patch("subprocess.run", return_value=fake), mock.patch("time.sleep"), contextlib.redirect_stderr(err):
            with self.assertRaises(ghapi.GhError) as cm:
                ghapi.run(["api", "user"], retries=1)
        self.assertNotIn("example-org", err.getvalue() + str(cm.exception))
        self.assertIn("retrying", err.getvalue())
        self.assertIn("example-org/beta", cm.exception.detail)

    def test_describe_failure_classifies_without_echoing(self):
        cases = {"API rate limit exceeded for user x": "rate limit", "HTTP 401: Bad credentials": "not authenticated",
                 "HTTP 403: Resource protected by organization SAML enforcement for acme/x": "SAML SSO",
                 "HTTP 403: Forbidden": "refused access", "HTTP 404: Not Found (acme/secret)": "could not find",
                 "something odd about acme/secret": "gh failed"}
        for raw, want in cases.items():
            msg = ghapi.describe_failure(raw)
            self.assertIn(want, msg)
            self.assertNotIn("acme", msg)


class PlanOwnersTests(unittest.TestCase):
    def test_no_owners_hides_organisation_names(self):
        r = rewind("collect", "--plan", *WINDOW)
        self.assertEqual(r.returncode, 0, r.stderr)
        plan = json.loads(r.stdout)
        self.assertIn("example-org", plan["owners"])
        r = rewind("collect", "--plan", "--no-owners", "--orgs", "example-org,external-org", "--exclude", "example-org/gamma", *WINDOW)
        plan = json.loads(r.stdout)
        self.assertNotIn("example-org", r.stdout)
        self.assertNotIn("external-org", r.stdout)
        self.assertNotIn("owners", plan)
        self.assertEqual(plan["owner_count"], 3)
        self.assertEqual((plan["repos_to_scan"], plan["private"]), (3, 1))

    def test_plan_function_default_is_unchanged(self):
        import datetime as dt
        old = ghapi.GH
        ghapi.GH = FAKE
        try:
            p = collect.plan(collect.Options(dt.date(2026, 5, 1), dt.date(2026, 6, 30)))
        finally:
            ghapi.GH = old
        self.assertIn("owners", p)


if __name__ == "__main__":
    unittest.main()
