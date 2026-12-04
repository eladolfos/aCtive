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
        self.assertRegex(self.version(), r"^\d+\.\d+\.\d+$")

    def test_changelog_has_version(self):
        log = (ROOT / "CHANGELOG.md").read_text()
        self.assertIn("## [Unreleased]", log)
        self.assertRegex(log, r"\n## \[%s\]" % re.escape(self.version()))

    def test_welcome_hook(self):
        env = dict(os.environ, CLAUDE_PROJECT_DIR=str(ROOT))
        out = subprocess.run([sys.executable, str(ROOT / ".claude/hooks/welcome.py")], env=env,
                             stdout=subprocess.PIPE, check=True, universal_newlines=True).stdout
        msg = json.loads(out)
        self.assertIn("aCtive v" + self.version(), msg["systemMessage"])
        self.assertIn("\u2588", msg["systemMessage"])                  # block logo
        self.assertNotIn("\x1b", out)                 # plain text: the logo is printed by cteq-active
        self.assertLess(len(out), 9000)                # hook output is size-limited
        self.assertIn("/mnt/research/CT25NLO", msg["hookSpecificOutput"]["additionalContext"])

    def test_logo_exists(self):
        """tools/make_logo.py makes src/assets/logo.ans (colored) and src/assets/logo_welcome.txt (--mono) from src/assets/logo.png."""
        self.assertIn("\u2580", (ROOT / "src/assets/logo.ans").read_text(encoding="utf-8"))   # half blocks
        mono = (ROOT / "src/assets/logo_welcome.txt").read_text(encoding="utf-8")
        self.assertIn("\u2588", mono)
        self.assertNotIn("\x1b", mono)
        self.assertLessEqual(max(len(l) for l in mono.splitlines()), 40)


if __name__ == "__main__":
    unittest.main()
