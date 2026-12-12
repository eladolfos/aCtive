"""Offline tests of src/epump/hpcc_epump.py (no SSH): the .in rewritten for HPCC."""
import io
import contextlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src" / d) for d in ("epump", "core", "plot")]
import hpcc_epump as hp  # noqa: E402
import run_epump_C as drv  # noqa: E402

EXAMPLE = ROOT / "examples" / "epump_C.in"
CFG = {"host": "hpcc.msu.edu", "sif": "/mnt/research/CT25NLO/ePump_v2.0/src/epump_v2.0.sif",
       "workdir": "/mnt/home/u/active_runs"}


class HpccTests(unittest.TestCase):
    def test_remote_in_mirrors_paths(self):
        p = drv.read_input(str(EXAMPLE))
        name, base, mirror = hp.remote_layout(CFG, p["IN_FILE"])
        self.assertEqual(name, "epump_C")      # <workdir>/<project>-<id8>/<input>/m, or no-project/
        self.assertTrue(mirror.startswith("/mnt/home/u/active_runs/") and mirror.endswith("/epump_C/m"), mirror)
        text = hp.remote_in_text(p, CFG, mirror)
        self.assertIn("SIF = " + CFG["sif"], text)
        self.assertIn("OUTPUT_DIR = " + mirror + str(ROOT / "examples" / "epump_C_results"), text)
        self.assertIn("DATASET = " + mirror + str(ROOT / "examples" / "epump_C" / "ggHiggsXsec") + " 1 Y 1 1.0", text)

    def test_local_inputs(self):
        p = drv.read_input(str(EXAMPLE))
        files = hp.local_inputs(p)
        self.assertEqual(sorted(Path(f).name for f in files), ["ggHiggsXsec.data", "ggHiggsXsec.theory"])

    def test_analysis_folders(self):
        with tempfile.TemporaryDirectory() as d:
            old = os.environ.get("ACTIVE_PROJECT_DIR")
            os.environ["ACTIVE_PROJECT_DIR"] = d
            try:
                for sub in ("ggH", "jets"):
                    os.makedirs(os.path.join(d, sub, "results"))
                    Path(d, sub, "analysis.in").write_text("x")
                names = {hp.remote_layout(CFG, os.path.join(d, s, "analysis.in"))[0] for s in ("ggH", "jets")}
                self.assertEqual(names, {"ggH_analysis", "jets_analysis"})      # one remote folder each
                Path(d, "top.in").write_text("x")
                self.assertEqual(hp.remote_name(os.path.join(d, "top.in")), "top")
                self.assertEqual(hp.remote_name(os.path.join(tempfile.gettempdir(), "x.in")), "x")   # outside
                hp.check_output_dir(os.path.join(d, "ggH", "analysis.in"), os.path.join(d, "ggH", "results"))
                with self.assertRaises(SystemExit):        # the results copied back would replace the .in
                    hp.check_output_dir(os.path.join(d, "ggH", "analysis.in"), os.path.join(d, "ggH"))
            finally:
                if old is None:
                    os.environ.pop("ACTIVE_PROJECT_DIR")
                else:
                    os.environ["ACTIVE_PROJECT_DIR"] = old

    def test_workdir_migration(self):
        cfg = hp.migrate({"workdir": "/mnt/home/u/ePump/runs"})          # the default before 1.9.0
        self.assertEqual((cfg["workdir"], cfg["legacy_workdir"]), ("/mnt/home/u/active_runs", "/mnt/home/u/ePump/runs"))
        self.assertEqual(hp.migrate({"workdir": "/scratch/u/runs"}), {"workdir": "/scratch/u/runs"})   # chosen
        self.assertEqual(hp.DEFAULTS["workdir"], "~/active_runs")
        calls = []

        def fake_ssh(c, command, check=True, capture=False):
            calls.append(command)
            return type("R", (), {"returncode": rc})()
        old, hp.ssh = hp.ssh, fake_ssh
        try:
            rc = 0                                   # in the new work dir (or in neither): unchanged
            self.assertIs(hp.for_fetch(cfg, "/mnt/home/u/active_runs/p/a"), cfg)
            self.assertIn("test -d /mnt/home/u/active_runs/p/a || test ! -d /mnt/home/u/ePump/runs/p/a", calls[0])
            rc = 1                                   # only in the old one: fetched from there
            self.assertEqual(hp.for_fetch(cfg, "/mnt/home/u/active_runs/p/a")["workdir"], "/mnt/home/u/ePump/runs")
        finally:
            hp.ssh = old

    def test_check_path_script_and_login_noise(self):
        """The remote check script itself, run by a local bash after the warning HPCC's login nodes print."""
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        ok, closed = os.path.join(tmp, "ok"), os.path.join(tmp, "closed")
        os.makedirs(ok)
        os.makedirs(os.path.join(closed, "inner"))
        os.chmod(closed, 0)
        self.addCleanup(os.chmod, closed, 0o755)
        cfg = {"host": "h"}
        old = hp.subprocess.run

        def fake_run(cmd, **kw):
            r = old(["bash", "-c", cmd[-1]], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
            r.stdout = "WARNING: shell name was not found. Assuming 'bash'.\n" + r.stdout
            return r
        hp.subprocess.run = fake_run
        try:
            got = hp.check_paths(cfg, [ok, os.path.join(tmp, "nothing"), os.path.join(closed, "inner")])
            self.assertEqual(hp.ssh(cfg, "echo $HOME", capture=True).stdout.strip(), os.environ["HOME"])
        finally:
            hp.subprocess.run = old
        self.assertEqual(got[ok], "ok")
        self.assertEqual(got[os.path.join(tmp, "nothing")], "missing")
        if os.geteuid() != 0:
            self.assertEqual(got[os.path.join(closed, "inner")], "denied " + closed)

    def test_workdir_is_resolved_to_its_real_path(self):
        """HPCC's /mnt/home/<user> is a link that its rsync will not follow: the work dir becomes the real path."""
        tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        os.makedirs(os.path.join(tmp, "ffs24", "me"))
        os.symlink(os.path.join(tmp, "ffs24", "me"), os.path.join(tmp, "me"))
        config = os.path.join(tmp, "hpcc.json")
        cfg = {"host": "h", "sif": "/x.sif", "workdir": os.path.join(tmp, "me", "active_runs"),
               "legacy_workdir": os.path.join(tmp, "me", "gone")}
        Path(config).write_text(json.dumps(cfg))
        old_run, old_config = hp.subprocess.run, hp.CONFIG

        def fake_run(cmd, **kw):
            r = old_run(["bash", "-c", cmd[-1]], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                        universal_newlines=True)
            r.stdout = "WARNING: shell name was not found. Assuming 'bash'.\n" + r.stdout
            return r
        hp.subprocess.run, hp.CONFIG = fake_run, config
        try:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertTrue(hp.session_ok(cfg))
        finally:
            hp.subprocess.run, hp.CONFIG = old_run, old_config
        real = os.path.join(tmp, "ffs24", "me", "active_runs")
        self.assertEqual(cfg["workdir"], real)
        self.assertTrue(os.path.isdir(real))
        self.assertEqual(cfg["legacy_workdir"], os.path.join(tmp, "me", "gone"))     # not there: left as it was
        self.assertEqual(json.loads(Path(config).read_text())["workdir"], real)
        self.assertNotIn("_resolved", json.loads(Path(config).read_text()))
        self.assertIn("is a link to", out.getvalue())

    def test_software_check(self):
        """active-hpcc status/connect/run say which part of HPCC fails: connection, folder, image, dev node."""
        state = {}

        def fake_ssh(c, command, check=True, capture=False):
            if command == "true":
                rc, out = (0 if state["ssh"] else 255), ""
            elif command.startswith("check()"):
                rc, out = 0, "WARNING: shell name was not found. Assuming 'bash'.\n" + "\n".join(   # HPCC's login
                    "@check %d %s" % (n, a) for n, a in enumerate(state["paths"]) if a)                 # prints it
            else:                                                     # the development node
                rc, out = 0, "/usr/bin/singularity"
            return type("R", (), {"returncode": rc, "stdout": out})()
        tmp = tempfile.mkdtemp()
        old, old_cache = hp.ssh, hp.SOFTWARE_CACHE
        hp.ssh, hp.SOFTWARE_CACHE = fake_ssh, os.path.join(tmp, "hpcc_software")
        cfg = {"host": "hpcc.msu.edu", "dev_node": "dev-amd20", "folder": "/mnt/research/CT25NLO",
               "sif": "/mnt/research/CT25NLO/software/e.sif"}
        try:
            state.update(ssh=True, paths=["ok", "ok"])
            rows = hp.diagnose(cfg)
            self.assertEqual([ok for _, ok, _ in rows], [True, True, True, True])
            self.assertEqual(Path(hp.SOFTWARE_CACHE).read_text().split()[1], "ok")

            state.update(paths=["denied /mnt/research/CT25NLO", "denied /mnt/research/CT25NLO"])
            rows = hp.diagnose(cfg)
            self.assertEqual([ok for _, ok, _ in rows], [True, False, False, None])
            self.assertIn("NO ACCESS", rows[1][2])
            self.assertIn("ask the group", rows[1][2])
            self.assertEqual(Path(hp.SOFTWARE_CACHE).read_text().split()[1], "no")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertFalse(hp.hpcc_ready(cfg))
            self.assertIn("Problem: Software folder: /mnt/research/CT25NLO: NO ACCESS", out.getvalue())
            self.assertNotIn("SSH connection to hpcc.msu.edu is NOT open", out.getvalue())

            state.update(paths=["ok", "missing"])
            rows = hp.diagnose(cfg, dev=False)
            self.assertEqual(rows[2][:2], ("ePump image", False))
            self.assertIn("NOT FOUND", rows[2][2])

            state.update(paths=["", ""])                              # no answer: never "NOT FOUND"
            rows = hp.diagnose(cfg, dev=False)
            self.assertEqual([ok for _, ok, _ in rows], [True, False, False])
            self.assertIn("could NOT BE CHECKED (an aCtive problem, not your access)", rows[1][2])
            self.assertNotIn("NOT FOUND", rows[1][2])

            state.update(ssh=False)
            rows = hp.diagnose(cfg)
            self.assertEqual([ok for _, ok, _ in rows], [False, None, None, None])
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertFalse(hp.hpcc_ready(cfg))
            self.assertIn("Problem: SSH connection", out.getvalue())
            self.assertIn("this is the login, not the software", out.getvalue())
        finally:
            hp.ssh, hp.SOFTWARE_CACHE = old, old_cache
            shutil.rmtree(tmp)

    def test_deterministic(self):
        p = drv.read_input(str(EXAMPLE))
        self.assertEqual(hp.remote_in_text(p, CFG, "/m"), hp.remote_in_text(p, CFG, "/m"))


class ResultsMadeTests(unittest.TestCase):
    def test_reads_manifest_once(self):
        """Every result is listed, not only the first one (the manifest was read once per file)."""
        with tempfile.TemporaryDirectory() as d:
            for n in ("Config.yml", "a.dat", "b.dat", "c.pds"):
                Path(d, n).write_text("x")
            Path(d, "manifest.json").write_text(json.dumps({"inputs": {"Config.yml": "sha"}}))
            self.assertEqual(hp.results_made(d), ["a.dat", "b.dat", "c.pds"])


if __name__ == "__main__":
    unittest.main()
