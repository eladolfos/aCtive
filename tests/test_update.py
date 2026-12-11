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

    def test_beta_order(self):
        tags = ["v1.10.0", "v1.10.0b2", "v1.9.0", "v1.10.0b1", "v1.10.1b1", "v1.10.0rc1"]
        self.assertEqual(sorted([t for t in tags if update.vkey(t)], key=update.vkey),
                         ["v1.9.0", "v1.10.0b1", "v1.10.0b2", "v1.10.0", "v1.10.1b1"])
        self.assertEqual(update.latest(tags, "stable"), "v1.10.0")
        self.assertEqual(update.latest(tags, "beta"), "v1.10.1b1")
        self.assertEqual(update.latest(["v1.10.0b1"], "stable"), None)

    def test_channels(self):
        """Against a local bare upstream: stable by default, `beta` and `stable` switch and are remembered."""
        tmp = Path(tempfile.mkdtemp())
        home = tmp / "home"
        env = dict(os.environ, ACTIVE_HOME=str(home), GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")

        def git(cwd, *args):
            subprocess.run(["git", "-C", str(cwd)] + list(args), check=True, env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        def release(version, notes):
            (dev / "VERSION").write_text(version + "\n")
            (dev / "CHANGELOG.md").write_text("# Changelog\n\n## [Unreleased]\n\n%s" % notes)
            git(dev, "commit", "-qam", "Release v" + version)
            git(dev, "tag", "-a", "v" + version, "-m", "v" + version)

        def update_cmd(*args):
            r = subprocess.run([sys.executable, str(user / "tools" / "update.py")] + list(args) + ["--yes"],
                               stdout=subprocess.PIPE, universal_newlines=True, env=env)
            return r.stdout, (user / "VERSION").read_text().strip()

        try:
            dev, bare, user = tmp / "dev", tmp / "upstream.git", tmp / "user"
            (dev / "tools").mkdir(parents=True)
            shutil.copy(ROOT / "tools" / "update.py", dev / "tools")
            (dev / "tools" / "check_env.py").write_text("def status():\n    return {'code': 0}\n")   # no conda
            (dev / "VERSION").write_text("1.0.0\n")
            (dev / ".gitignore").write_text("__pycache__/\n")
            (dev / "CHANGELOG.md").write_text("# Changelog\n\n## [Unreleased]\n\n## [1.0.0]\n- first\n")
            git(dev, "init", "-q", "-b", "main")
            git(dev, "config", "user.email", "t@example.com")
            git(dev, "config", "user.name", "t")
            git(dev, "add", ".")
            git(dev, "commit", "-qm", "first")
            git(dev, "tag", "-a", "v1.0.0", "-m", "v1.0.0")
            release("1.1.0b1", "### Added\n- a new skill\n")
            subprocess.run(["git", "clone", "-q", "--bare", str(dev), str(bare)], check=True, env=env)
            subprocess.run(["git", "clone", "-q", str(bare), str(user)], check=True, env=env)
            git(user, "checkout", "-q", "v1.0.0")

            out, ver = update_cmd()                                    # stable: the beta is not offered
            self.assertEqual(ver, "1.0.0")
            self.assertIn("Already at the latest release v1.0.0", out)
            out, ver = update_cmd("beta")                              # beta channel: gets the beta
            self.assertEqual(ver, "1.1.0b1")
            self.assertIn("a new skill", out)                          # its notes, still under Unreleased
            self.assertEqual((home / "update_channel").read_text().strip(), "beta")

            release("1.1.0", "")                                       # the stable release after testing
            git(dev, "push", "-q", "--tags", str(bare), "main")
            out, ver = update_cmd()                                    # the channel is remembered
            self.assertEqual(ver, "1.1.0")

            release("1.2.0b1", "### Added\n- another skill\n")
            git(dev, "push", "-q", "--tags", str(bare), "main")
            out, ver = update_cmd()
            self.assertEqual(ver, "1.2.0b1")
            out, ver = update_cmd("stable")                            # back to stable, an older version
            self.assertEqual(ver, "1.1.0")
            self.assertIn("OLDER", out)
            notify = [sys.executable, str(user / "tools" / "update.py"), "--notify"]
            r = subprocess.run(notify, stdout=subprocess.PIPE, universal_newlines=True, env=env)
            self.assertEqual(r.stdout, "")                             # stable: no newer stable release
            (home / "update_channel").write_text("beta\n")
            r = subprocess.run(notify, stdout=subprocess.PIPE, universal_newlines=True, env=env)
            self.assertIn("new aCtive beta is available: v1.2.0b1", r.stdout)   # from the cache, same day
            (home / "update_channel").write_text("stable\n")
            out, ver = update_cmd("v1.2.0b1")                          # a beta by name, channel unchanged
            self.assertEqual(ver, "1.2.0b1")
            out, ver = update_cmd()                                    # stable never goes back by itself
            self.assertEqual(ver, "1.2.0b1")
            self.assertIn("cteq-active update stable", out)

            git(user, "remote", "set-url", "origin", str(tmp / "missing.git"))   # offline
            out, ver = update_cmd("stable")                            # a version already on this computer
            self.assertIn("could not reach", out)
            self.assertEqual(ver, "1.1.0")
            out, ver = update_cmd("beta")
            self.assertEqual(ver, "1.2.0b1")
        finally:
            shutil.rmtree(tmp)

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
