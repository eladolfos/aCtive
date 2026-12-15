"""DragonWell scans (src/container/dragonwell_scan.py), with a fake active-hpcc: nothing reaches HPCC."""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src" / "container")]
import dragonwell_scan as ds  # noqa: E402
import runfolder  # noqa: E402

# Stands for hpcc_epump.py: "run" leaves what a submitted job leaves (manifest.json, slurm_job.txt), "fetch" a result.
FAKE_HPCC = r'''
import json, os, sys
cmd, folder = sys.argv[1], sys.argv[2]
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write("%s %s\n" % (cmd, os.path.basename(folder)))
if cmd == "run":
    inputs = {n: "x" for n in os.listdir(folder)}
    json.dump({"inputs": inputs}, open(os.path.join(folder, "manifest.json"), "w"))
    open(os.path.join(folder, "slurm_job.txt"), "w").write("123\n")
else:
    open(os.path.join(folder, "chi2_result.txt"), "w").write("1\n")
'''


class ScanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.old_home = os.environ.get("ACTIVE_HOME")
        os.environ["ACTIVE_HOME"] = str(self.tmp / "home")        # never the user's ~/.active (nor HPCC)
        self.base = self.tmp / "base"
        runfolder.new("dragonwell/fit", str(self.base))
        (self.tmp / "fake_hpcc.py").write_text(FAKE_HPCC)
        self.log = self.tmp / "hpcc.log"
        os.environ["FAKE_LOG"] = str(self.log)
        self.old = ds.HPCC
        ds.HPCC = [sys.executable, str(self.tmp / "fake_hpcc.py")]

    def tearDown(self):
        ds.HPCC = self.old
        os.environ.pop("FAKE_LOG", None)
        if self.old_home is None:
            os.environ.pop("ACTIVE_HOME", None)
        else:
            os.environ["ACTIVE_HOME"] = self.old_home
        shutil.rmtree(self.tmp)

    def run_cmd(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = ds.main(list(argv))
        return code, out.getvalue()

    def test_values(self):
        self.assertEqual(ds.values(["1.2:1.5:0.1"]), [1.2, 1.3, 1.4, 1.5])
        self.assertEqual(ds.values(["1.3", "1.4"]), [1.3, 1.4])

    def test_prepare_submit_fetch(self):
        par_b = self.tmp / "ParB.yml"
        par_b.write_text((self.base / "Parameters.yml").read_text().replace("0.53101", "0.6"))
        scan = str(self.tmp / "mscan")
        code, out = self.run_cmd("prepare", str(self.base), "--out", scan, "--mc", "1.3", "1.4",
                                 "--qini-below-mc", "0.005", "--parameters", str(self.base / "Parameters.yml"),
                                 str(par_b))
        self.assertEqual(code, 0, out)
        self.assertIn("Nothing was sent yet", out)
        self.assertIn(os.path.join(scan, "mscan_ParB_mc1.4_Q1.395"), out)   # the folders are shown
        self.assertFalse(self.log.exists())                                  # prepare never calls HPCC
        point = Path(scan) / "mscan_ParB_mc1.4_Q1.395"
        config = (point / "Config.yml").read_text()
        self.assertIn("  mc: 1.4\n", config)
        self.assertIn("  Qini: 1.395\n", config)
        self.assertIn("Evolution: Hoppet #Hoppet/APFEL/APFELxx", config)      # the rest, comments included
        self.assertIn("0.6", (point / "Parameters.yml").read_text())
        self.assertEqual(json.loads((point / "scan_point.json").read_text())["mc"], 1.4)
        self.assertEqual(len(ds.read_scan(scan)), 4)

        code, out = self.run_cmd("submit", scan)               # no terminal and no --yes: nothing is sent
        self.assertEqual(code, 1)
        self.assertIn("after they approve run again with --yes", out)
        self.assertFalse(self.log.exists())

        code, out = self.run_cmd("submit", scan, "--yes")
        self.assertEqual(code, 0, out)
        self.assertEqual(len(self.log.read_text().splitlines()), 4)
        self.assertIn("sent (job 123)", out)
        code, out = self.run_cmd("submit", scan, "--yes")      # sent points are not sent again
        self.assertIn("Nothing to send", out)
        self.assertEqual(len(self.log.read_text().splitlines()), 4)

        code, out = self.run_cmd("fetch", scan)
        self.assertIn("results (1 files)", out)
        self.assertEqual(self.log.read_text().count("fetch"), 4)

    def test_refusals(self):
        code, out = self.run_cmd("prepare", str(self.base), "--out", str(self.tmp / "s"))
        self.assertIn("nothing to vary", out)
        code, out = self.run_cmd("prepare", str(self.base), "--out", str(self.base / "s"), "--mc", "1.4")
        self.assertIn("cannot be inside the base folder", out)
        (self.base / "manifest.json").write_text("{}")
        code, out = self.run_cmd("prepare", str(self.base), "--out", str(self.tmp / "s"), "--mc", "1.4")
        self.assertIn("has already run", out)
        self.assertFalse((self.tmp / "s").exists())


if __name__ == "__main__":
    unittest.main()
