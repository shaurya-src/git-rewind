import ast
import copy
import os
import re
import sys
import tempfile
import unittest
from html.parser import HTMLParser

from _path import SCRIPTS
from wr import aggregate, sample
from wr.render import html as html_mod, pdf as pdf_mod

PKG = os.path.join(SCRIPTS, "wr")
NETWORK_MODULES = {"socket", "ssl", "http", "urllib", "urllib2", "urllib3", "ftplib", "smtplib", "poplib", "imaplib", "nntplib",
                   "telnetlib", "xmlrpc", "socketserver", "asyncio", "selectors", "webbrowser", "requests", "httpx", "aiohttp",
                   "websocket", "websockets", "paramiko", "ctypes", "cgi", "wsgiref"}
# subprocess is how we reach gh, the browser (PDF) and our own background worker; nothing else may start processes.
SUBPROCESS_ALLOWED = {"ghapi.py", "cli.py", os.path.join("render", "pdf.py")}
STDLIB_ONLY = set(sys.stdlib_module_names) if hasattr(sys, "stdlib_module_names") else None


def modules():
    for base, _d, files in os.walk(PKG):
        for fn in sorted(files):
            if fn.endswith(".py"):
                path = os.path.join(base, fn)
                with open(path, encoding="utf-8") as f:
                    yield os.path.relpath(path, PKG), ast.parse(f.read())


def imported_names(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                yield a.name.split(".")[0], node.lineno
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            yield node.module.split(".")[0], node.lineno
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "__import__":
            yield "__import__", node.lineno
        elif isinstance(node, ast.Attribute) and node.attr in ("import_module", "system", "popen", "spawnl", "spawnv", "execv", "execl"):
            yield node.attr, node.lineno


class NoNetworkInThePackageTests(unittest.TestCase):
    def test_no_network_capable_imports(self):
        offenders = [f"{rel}:{line} {name}" for rel, tree in modules() for name, line in imported_names(tree)
                     if name in NETWORK_MODULES or name in ("__import__", "import_module", "system", "popen", "spawnl", "spawnv", "execv", "execl")]
        self.assertEqual(offenders, [])

    def test_subprocess_only_where_needed(self):
        offenders = [rel for rel, tree in modules() if rel not in SUBPROCESS_ALLOWED
                     and any(name == "subprocess" for name, _ in imported_names(tree))]
        self.assertEqual(offenders, [])

    def test_only_the_standard_library_is_imported(self):
        if STDLIB_ONLY is None:
            self.skipTest("needs Python 3.10+ for sys.stdlib_module_names")
        offenders = [f"{rel}:{line} {name}" for rel, tree in modules() for name, line in imported_names(tree)
                     if name not in STDLIB_ONLY and name not in ("wr", "__future__")]
        self.assertEqual(offenders, [])


class BrowserFlagTests(unittest.TestCase):
    def test_browser_cannot_use_the_network(self):
        flags = pdf_mod.OFFLINE_FLAGS
        for needed in ("--disable-background-networking", "--disable-component-update", "--disable-sync", "--disable-default-apps",
                       "--no-first-run", "--host-resolver-rules=MAP * ~NOTFOUND"):
            self.assertIn(needed, flags)


EXTERNAL_TAGS = re.compile(r"<\s*(script|link|iframe|frame|object|embed|base|form|audio|video|source|track|meta\s+http-equiv=[\"']?refresh)\b", re.I)
URL_ATTRS = re.compile(r"""\b(src|href|action|poster|srcset|data|xlink:href|formaction)\s*=\s*["']?\s*(?!data:|#)""", re.I)
EXTERNAL_URL = re.compile(r"(?:https?:)?//[^\s\"'<>)]+", re.I)
SAFE_NAMESPACES = {"http://www.w3.org/2000/svg"}


def external_references(html):
    """Anything in the markup that could make a browser fetch or run something."""
    found = [m.group(0) for m in EXTERNAL_TAGS.finditer(html)]
    found += [m.group(0) for m in URL_ATTRS.finditer(html)]
    found += [m for m in re.findall(r"url\(\s*[\"']?(?!data:|#)[^)]*\)", html, re.I)]
    found += re.findall(r"@import[^;]*;", html, re.I)
    found += re.findall(r"\bon[a-z]+\s*=", html, re.I)  # inline event handlers
    found += [u for u in EXTERNAL_URL.findall(html) if u not in SAFE_NAMESPACES]
    return found


class _Shape(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.attrs = set(), set()

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag)
        self.attrs.update((tag, k) for k, _ in attrs)


def markup_shape(html):
    p = _Shape()
    p.feed(html)
    return p.tags, p.attrs


class GeneratedHtmlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        sample.generate(cls.tmp.name)
        cls.stats, _ = aggregate.write_all(cls.tmp.name)
        cls.narr = sample.sample_narrative()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_csp_meta_is_first_in_head(self):
        h = html_mod.build(self.stats, self.narr)
        self.assertIn('<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; img-src data:">', h)
        self.assertLess(h.index("Content-Security-Policy"), h.index("<style>"))

    def test_no_external_urls_scripts_or_handlers(self):
        for h in (html_mod.build(self.stats, self.narr), html_mod.build(self.stats, None)):
            self.assertEqual(external_references(h), [])

    def test_detector_catches_what_it_should(self):
        for bad in ('<script>x()</script>', '<img src="http://x.example/a.png">', '<link rel="stylesheet" href="https://x.example/a.css">',
                    '<div style="background:url(http://x.example/a.png)">', '<a href="https://x.example">x</a>',
                    '<body onload="x()">', '<style>@import "x.css";</style>', '<iframe src="x"></iframe>', "see //evil.example/x"):
            self.assertTrue(external_references(bad), bad)

    def test_hostile_text_cannot_add_markup(self):
        s = copy.deepcopy(self.stats)
        name = next(iter(s["repos"]))
        evil = '"><script src=http://evil.example/x.js></script><img src=x onerror=alert(1)>'
        s["repos"][name]["blurb"] = evil
        s["years"]["2022"]["notable_prs"].append({"date": "2022-01-01", "repo": name, "number": 1, "title": evil, "merged": True, "url": ""})
        n = sample.sample_narrative()
        n["summary"] = evil
        clean, hostile = html_mod.build(self.stats, self.narr), html_mod.build(s, n)
        self.assertEqual(markup_shape(hostile), markup_shape(clean))
        self.assertNotIn("<script", hostile)

    def test_sample_files_in_the_repo_are_clean_too(self):
        report = os.path.join(os.path.dirname(SCRIPTS), "..", "..", "examples", "sample-report", "report.md")
        with open(report, encoding="utf-8") as f:
            self.assertIsNone(re.search(r"https?://(?!example\.com)", f.read()))


if __name__ == "__main__":
    unittest.main()
