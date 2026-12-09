"""Offline tests of src/epump/hpcc_epump.py (no SSH): the .in rewritten for HPCC."""
import os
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

    def test_deterministic(self):
        p = drv.read_input(str(EXAMPLE))
        self.assertEqual(hp.remote_in_text(p, CFG, "/m"), hp.remote_in_text(p, CFG, "/m"))


if __name__ == "__main__":
    unittest.main()
