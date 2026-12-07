"""Per-project memory, the global registry of projects, and the plugin layout (no network)."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src" / d) for d in ("epump", "core", "plot")]
import memory  # noqa: E402


def run(*argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = memory.main(list(argv))
    return rc, buf.getvalue()


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.cwd = os.getcwd()
        for k in ("ACTIVE_MEMORY_DIR", "ACTIVE_PROJECT_DIR"):
            os.environ.pop(k, None)
        os.environ["ACTIVE_HOME"] = str(self.tmp / "home")
        (self.tmp / "a" / "sub").mkdir(parents=True)
        (self.tmp / "b").mkdir()

    def tearDown(self):
        os.chdir(self.cwd)
        while memory._OPEN:
            memory._OPEN.pop().close()
        os.environ.pop("ACTIVE_HOME", None)
        shutil.rmtree(self.tmp)

    def test_no_project_refuses_to_write(self):
        os.chdir(self.tmp / "a")
        self.assertEqual(run("note", "x")[0], 4)
        self.assertFalse((self.tmp / "a" / ".active").exists())

    def test_memories_are_separate_and_registered(self):
        os.chdir(self.tmp / "a")
        run("init-project", "--name", "A")
        os.chdir(self.tmp / "a" / "sub")                  # a subfolder belongs to project A
        run("note", "only in A")
        os.chdir(self.tmp / "b")
        run("init-project")
        run("note", "only in B")
        self.assertIn("only in B", run("last")[1])
        self.assertNotIn("only in A", run("last")[1])
        reg = json.loads((self.tmp / "home" / "projects.json").read_text())["projects"]
        self.assertEqual(sorted(e["name"] for e in reg.values()), ["A", "b"])
        self.assertTrue(all(e["notes"] == 1 for e in reg.values()))
        rc, out = run("search", "only", "--all-projects")
        self.assertIn("== project A", out)
        self.assertIn("== project b", out)
        self.assertIn(str(self.tmp / "a"), out)

    def test_project_id_survives_move(self):
        os.chdir(self.tmp / "a")
        run("init-project")
        pid = json.loads((self.tmp / "a" / ".active" / "project.json").read_text())["id"]
        os.chdir(self.tmp)
        shutil.move(str(self.tmp / "a"), str(self.tmp / "moved"))
        os.chdir(self.tmp / "moved")
        run("note", "after the move")
        reg = json.loads((self.tmp / "home" / "projects.json").read_text())["projects"]
        self.assertEqual(os.path.realpath(reg[pid]["path"]), os.path.realpath(self.tmp / "moved"))

    def test_refused_folders(self):
        self.assertIsNotNone(memory.unsafe_project_folder(os.path.expanduser("~")))
        self.assertIsNotNone(memory.unsafe_project_folder(str(ROOT)))
        self.assertIsNotNone(memory.unsafe_project_folder(str(ROOT / "examples")))
        self.assertIsNone(memory.unsafe_project_folder(str(self.tmp / "a")))


class PluginLayoutTests(unittest.TestCase):
    def test_manifest(self):
        m = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text())
        self.assertEqual(m["name"], "cteq-active")
        self.assertEqual(m["version"], (ROOT / "VERSION").read_text().strip())
        for key in ("skills", "hooks"):
            self.assertTrue((ROOT / m[key]).exists(), m[key])

    def test_codex_manifests(self):
        m = json.loads((ROOT / ".codex-plugin" / "plugin.json").read_text())
        self.assertEqual((m["name"], m["version"]), ("cteq-active", (ROOT / "VERSION").read_text().strip()))
        self.assertTrue((ROOT / m["skills"]).is_dir())
        mk = json.loads((ROOT / ".agents" / "plugins" / "marketplace.json").read_text())
        self.assertEqual(mk["plugins"][0]["name"], "cteq-active")

    def test_codex_instructions(self):
        out = subprocess.run([sys.executable, str(ROOT / ".claude/hooks/welcome.py"), "--codex"],
                             stdout=subprocess.PIPE, universal_newlines=True, check=True).stdout
        d = json.loads(out)
        for name in ("plot-pdfs", "epump-run", "l2-sensitivity", "epump-analysis", "update"):
            self.assertIn(str(ROOT / ".claude" / "skills" / name / "SKILL.md"), d["instructions"])
        self.assertIn("Agent Instructions", d["instructions"])     # AGENTS.md rules included
        self.assertLess(len(d["instructions"]), 20000)

    def test_bin_commands(self):
        for name in ("active-memory", "active-epump", "active-hpcc", "active-l2", "active-epump-plot",
                     "active-plot", "active-check-env", "active-examples", "active-optimize", "active-pdf-corr", "active-replot"):
            p = ROOT / "bin" / name
            self.assertTrue(p.is_file() and os.access(p, os.X_OK), name)
        out = subprocess.run([str(ROOT / "bin" / "active-examples")], stdout=subprocess.PIPE,
                             universal_newlines=True, check=True).stdout
        self.assertIn("l2_dta.in", out)

    def test_launcher_syntax(self):
        subprocess.run(["bash", "-n", str(ROOT / "cteq-active")], check=True)

    def test_install_alias(self):
        """--install-linux writes one alias block to ~/.bashrc, keeps the rest, replaces it after a move."""
        with tempfile.TemporaryDirectory() as tmp:
            home, agent = Path(tmp) / "home", Path(tmp) / "my agents" / "aCtive"
            home.mkdir()
            agent.mkdir(parents=True)
            shutil.copy2(ROOT / "cteq-active", agent / "cteq-active")
            (home / ".bashrc").write_text("export FOO=1\n")
            env = dict(os.environ, HOME=str(home), SHELL="/bin/bash")
            for _ in range(2):
                subprocess.run([str(agent / "cteq-active"), "--install-linux"], env=env, check=True, stdout=subprocess.DEVNULL)
            moved = Path(tmp) / "moved"
            (Path(tmp) / "my agents").rename(moved)
            subprocess.run([str(moved / "aCtive" / "cteq-active"), "--install-alias"], env=env, check=True, stdout=subprocess.DEVNULL)
            rc = (home / ".bashrc").read_text()
            self.assertTrue(rc.startswith("export FOO=1\n"))
            self.assertEqual(rc.count("alias cteq-active="), 1)
            out = subprocess.run(["bash", "-c", f"shopt -s expand_aliases; source {home}/.bashrc; alias cteq-active"],
                                 stdout=subprocess.PIPE, universal_newlines=True, check=True).stdout
            self.assertIn(str(moved / "aCtive" / "cteq-active"), out)
            # a path with a space is quoted so that the alias still runs it
            env["SHELL"] = "/bin/zsh"
            subprocess.run([str(moved / "aCtive" / "cteq-active"), "--install-alias"], env=env, check=True, stdout=subprocess.DEVNULL)
            self.assertTrue((home / ".zshrc").is_file())
            (moved / "aCtive").rename(moved / "a b")
            subprocess.run([str(moved / "a b" / "cteq-active"), "--install-linux"], env=env, check=True, stdout=subprocess.DEVNULL)
            out = subprocess.run(["bash", "-c", f"shopt -s expand_aliases; source {home}/.bashrc; alias cteq-active"],
                                 stdout=subprocess.PIPE, universal_newlines=True, check=True).stdout
            self.assertIn("/a b/cteq-active'", out)                     # one word: quoted as a whole


if __name__ == "__main__":
    unittest.main()
