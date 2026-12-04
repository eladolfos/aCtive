"""tools/update.py without network: version ordering, help, and refusal outside a git clone."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import update  # noqa: E402


class UpdateTests(unittest.TestCase):
    def test_version_order(self):
        tags = ["v1.10.0", "v1.2.0", "v1.1.0", "v2.0.0", "nightly", "v1.2"]
        self.assertEqual(sorted([t for t in tags if update.vkey(t)], key=update.vkey),
                         ["v1.1.0", "v1.2.0", "v1.10.0", "v2.0.0"])

    def test_help(self):
        out = subprocess.run([sys.executable, str(ROOT / "tools" / "update.py"), "--help"],
                             stdout=subprocess.PIPE, universal_newlines=True, check=True).stdout
        self.assertIn("--update-env", out)

    def test_refuses_without_git(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            (tmp / "tools").mkdir()
            shutil.copy(ROOT / "tools" / "update.py", tmp / "tools")
            (tmp / "VERSION").write_text("1.0.0\n")
            r = subprocess.run([sys.executable, str(tmp / "tools" / "update.py"), "--check"],
                               stdout=subprocess.PIPE, universal_newlines=True)
            self.assertEqual(r.returncode, 1)
            self.assertIn("not a git clone", r.stdout)
            r = subprocess.run([sys.executable, str(tmp / "tools" / "update.py"), "--notify"],
                               stdout=subprocess.PIPE, universal_newlines=True,
                               env=dict(os.environ, ACTIVE_HOME=str(tmp / "home")))
            self.assertEqual((r.returncode, r.stdout), (0, ""))          # the launcher line never fails
        finally:
            shutil.rmtree(tmp)


if __name__ == "__main__":
    unittest.main()
