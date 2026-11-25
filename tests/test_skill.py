import os
import re
import subprocess
import sys
import tempfile
import unittest

from _path import SCRIPTS

ROOT = os.path.abspath(os.path.join(SCRIPTS, "..", "..", ".."))
SKILL_DIR = os.path.join(ROOT, "skills", "git-rewind")


class SkillTests(unittest.TestCase):
    def frontmatter(self):
        text = open(os.path.join(SKILL_DIR, "SKILL.md"), encoding="utf-8").read()
        m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
        self.assertIsNotNone(m, "SKILL.md needs YAML frontmatter")
        return text, m.group(1)

    def test_agent_skills_spec_fields(self):
        text, fm = self.frontmatter()
        name = re.search(r"^name:\s*(\S+)", fm, re.M).group(1)
        desc = re.search(r"^description:\s*(.+)$", fm, re.M).group(1)
        self.assertEqual(name, "git-rewind")
        self.assertEqual(name, os.path.basename(SKILL_DIR))
        self.assertRegex(name, r"^[a-z0-9]+(-[a-z0-9]+)*$")
        self.assertLessEqual(len(name), 64)
        self.assertLessEqual(len(desc), 1024)
        self.assertLess(len(text.splitlines()), 500)

    def test_privacy_gate_is_documented(self):
        text, _ = self.frontmatter()
        self.assertIn("Privacy gate", text)
        self.assertIn("Do not read or print anything", text)

    def test_consent_is_recorded_before_any_model_read(self):
        text, _ = self.frontmatter()
        gate, narrative_step = text.index("### 5. Privacy gate"), text.index("### 6. Write the narrative")
        gate_text = text[gate:narrative_step]
        for needle in ("`privacy`", "consent --accept --level N --choice", "before you read anything in `digest/`",
                       "Continue", "Redact", "Public only", "Statistics only"):
            self.assertIn(needle, gate_text)
        self.assertIn("until the privacy gate (step 5) is confirmed and `consent` has been run", text)

    def test_guardrail_commands_are_documented(self):
        text, _ = self.frontmatter()
        for needle in ("--level", "share-check", "clean", "harden --print", "[redacted]", "data_notice"):
            self.assertIn(needle, text)

    def test_every_cli_command_is_in_the_command_reference(self):
        from wr import cli
        reference = self.frontmatter()[0].split("## Command reference")[1]
        commands = next(a for a in cli.build_parser()._actions if a.dest == "cmd").choices
        for name in commands:
            self.assertIn(f"`{name}", reference, name)

    def test_skill_is_agent_neutral(self):
        text, _ = self.frontmatter()
        for word in ("Claude", "AskUserQuestion", "question tool", "/plugin", "Codex", "Gemini", "Cursor", "opencode"):
            self.assertNotIn(word, text, f"SKILL.md must not name a specific agent or its tools: {word}")

    def test_referenced_files_exist(self):
        text, _ = self.frontmatter()
        for ref in set(re.findall(r"references/[\w.-]+\.(?:md|json)", text)):
            self.assertTrue(os.path.exists(os.path.join(SKILL_DIR, ref)), ref)

    def test_versions_agree(self):
        import json
        from wr.util import __version__
        with open(os.path.join(ROOT, ".claude-plugin", "plugin.json")) as f:
            plugin = json.load(f)
        self.assertEqual(plugin["version"], __version__)
        self.assertIn(f'version: "{__version__}"', self.frontmatter()[1])

    def test_plugin_icon_meets_listing_requirements(self):
        import struct
        with open(os.path.join(ROOT, ".claude-plugin", "icon.png"), "rb") as f:
            data = f.read()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        w, h = struct.unpack(">II", data[16:24])
        self.assertEqual(w, h)
        self.assertTrue(512 <= w <= 2048, w)
        self.assertLess(len(data), 2 * 1024 * 1024)

    def test_cli_demo_end_to_end(self):
        with tempfile.TemporaryDirectory() as d:
            r = subprocess.run([sys.executable, os.path.join(SKILL_DIR, "scripts", "rewind.py"), "demo", "--dir", d, "--format", "html,md"],
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            for f in ("report.html", "report.md"):
                self.assertGreater(os.path.getsize(os.path.join(d, "report", f)), 1000)

    def test_cli_refuses_invalid_narrative(self):
        with tempfile.TemporaryDirectory() as d:
            script = os.path.join(SKILL_DIR, "scripts", "rewind.py")
            subprocess.run([sys.executable, script, "demo", "--dir", d, "--format", "md"], capture_output=True, text=True)
            with open(os.path.join(d, "narrative.json"), "w") as f:
                f.write('{"version": 1, "years": {"2022": {"theme": "x", "highlights": [{"text": "y", "evidence": ["nope/nope"]}, {"text": "z", "evidence": ["nope/nope"]}]}}}')
            r = subprocess.run([sys.executable, script, "narrative-check", "--dir", d], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)
            r = subprocess.run([sys.executable, script, "render", "--dir", d, "--format", "md"], capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()
