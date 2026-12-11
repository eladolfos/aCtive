"""Version, changelog and welcome message stay consistent."""
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class VersionTests(unittest.TestCase):
    def version(self):
        return (ROOT / "VERSION").read_text().strip()

    def test_semver(self):
        self.assertRegex(self.version(), r"^\d+\.\d+\.\d+(b\d+)?$")          # 1.10.0, or the beta 1.10.0b1

    def test_changelog_has_version(self):
        log = (ROOT / "CHANGELOG.md").read_text()
        self.assertIn("## [Unreleased]", log)
        if "b" in self.version():                 # a beta's notes stay under Unreleased until its release
            self.assertRegex(log, r"## \[Unreleased\]\n+###")
        else:
            self.assertRegex(log, r"\n## \[%s\]" % re.escape(self.version()))

    def hook(self, workdir):
        import tempfile
        env = dict(os.environ, CLAUDE_PROJECT_DIR=str(workdir), ACTIVE_HOME=tempfile.mkdtemp())
        out = subprocess.run([sys.executable, str(ROOT / ".claude/hooks/welcome.py")], env=env,
                             stdout=subprocess.PIPE, check=True, universal_newlines=True).stdout
        return out, json.loads(out)

    def test_welcome_hook(self):
        import tempfile
        out, msg = self.hook(tempfile.mkdtemp())                       # a user's project folder
        self.assertIn("aCtive v" + self.version(), msg["systemMessage"])
        self.assertEqual("(beta)" in msg["systemMessage"], "b" in self.version())
        self.assertIn("\u2588", msg["systemMessage"])                  # block logo
        self.assertNotIn("\x1b", out)                 # plain text: the logo is printed by cteq-active
        self.assertLess(len(out), 9000)                # hook output is size-limited
        ctx = msg["hookSpecificOutput"]["additionalContext"]
        self.assertIn("/mnt/research/CT25NLO", ctx)
        self.assertIn("Agent Instructions", ctx)       # AGENTS.md rules for the user session

    def test_welcome_hook_development(self):
        out, msg = self.hook(ROOT)                                      # the agent folder itself
        ctx = msg["hookSpecificOutput"]["additionalContext"]
        self.assertIn("DEVELOPMENT mode", ctx)
        self.assertIn("CLAUDE.md", ctx)
        self.assertNotIn("Agent Instructions", ctx)

    def test_logo_exists(self):
        """tools/make_logo.py makes src/assets/logo.ans (colored) and src/assets/logo_welcome.txt (--mono) from src/assets/logo.png."""
        self.assertIn("\u2580", (ROOT / "src/assets/logo.ans").read_text(encoding="utf-8"))   # half blocks
        mono = (ROOT / "src/assets/logo_welcome.txt").read_text(encoding="utf-8")
        self.assertIn("\u2588", mono)
        self.assertNotIn("\x1b", mono)
        self.assertLessEqual(max(len(l) for l in mono.splitlines()), 40)


if __name__ == "__main__":
    unittest.main()
