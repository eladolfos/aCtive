"""tools/check_env.py: environment.yml parsing and the report (works with or without conda)."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import check_env  # noqa: E402


class CheckEnvTests(unittest.TestCase):
    def test_environment_yml(self):
        name, pkgs = check_env.env_spec()
        self.assertEqual(name, "cteq-active")
        for p in ("lhapdf", "numpy", "matplotlib", "pillow"):
            self.assertIn(p, pkgs)
        self.assertNotIn("python", pkgs)
        self.assertTrue(set(pkgs) <= set(check_env.IMPORTS), "add the import name of new packages to IMPORTS")

    def test_json_report(self):
        r = subprocess.run([sys.executable, str(ROOT / "tools/check_env.py"), "--json"],
                           stdout=subprocess.PIPE, universal_newlines=True)
        d = json.loads(r.stdout)
        self.assertEqual(r.returncode, d["code"])
        self.assertIn(d["code"], (0, 1, 2, 3))
        self.assertEqual(d["name"], "cteq-active")
        if d["code"] == 0:
            self.assertEqual(d["missing"], [])

    def test_welcome_shows_environment(self):
        out = subprocess.run([sys.executable, str(ROOT / ".claude/hooks/welcome.py")], stdout=subprocess.PIPE,
                             universal_newlines=True, check=True).stdout
        self.assertIn("Conda environment: [", json.loads(out)["systemMessage"])


if __name__ == "__main__":
    unittest.main()
