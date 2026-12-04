"""Offline tests of src/epump/hpcc_epump.py (no SSH): the .in rewritten for HPCC."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src" / d) for d in ("epump", "core", "plot")]
import hpcc_epump as hp  # noqa: E402
import run_epump_C as drv  # noqa: E402

EXAMPLE = ROOT / "examples" / "epump_C.in"
CFG = {"host": "hpcc.msu.edu", "sif": "/mnt/research/CT25NLO/ePump_v2.0/src/epump_v2.0.sif",
       "workdir": "/mnt/home/u/ePump/runs"}


class HpccTests(unittest.TestCase):
    def test_remote_in_mirrors_paths(self):
        p = drv.read_input(str(EXAMPLE))
        name, base, mirror = hp.remote_layout(CFG, p["IN_FILE"])
        self.assertEqual(name, "epump_C")      # <workdir>/<project>-<id8>/<input>/m, or no-project/
        self.assertTrue(mirror.startswith("/mnt/home/u/ePump/runs/") and mirror.endswith("/epump_C/m"), mirror)
        text = hp.remote_in_text(p, CFG, mirror)
        self.assertIn("SIF = " + CFG["sif"], text)
        self.assertIn("OUTPUT_DIR = " + mirror + str(ROOT / "examples" / "epump_C_results"), text)
        self.assertIn("DATASET = " + mirror + str(ROOT / "examples" / "epump_C" / "ggHiggsXsec") + " 1 Y 1 1.0", text)

    def test_local_inputs(self):
        p = drv.read_input(str(EXAMPLE))
        files = hp.local_inputs(p)
        self.assertEqual(sorted(Path(f).name for f in files), ["ggHiggsXsec.data", "ggHiggsXsec.theory"])

    def test_deterministic(self):
        p = drv.read_input(str(EXAMPLE))
        self.assertEqual(hp.remote_in_text(p, CFG, "/m"), hp.remote_in_text(p, CFG, "/m"))


if __name__ == "__main__":
    unittest.main()
