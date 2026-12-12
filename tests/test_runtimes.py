"""How long runs took on HPCC (src/container/runtimes.py, active-runtimes)."""
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src" / d) for d in ("container", "core", "epump")]
import runtimes as rt  # noqa: E402

SACCT = ("22755524|FAILED|1:0|07:07:46|64|64G|1-00:00:00|2026-12-11T21:48:51\n"
         "22768365|FAILED|1:0|10:32:30|70|64G|3-00:00:00|2026-12-12T09:05:15\n"
         "5001|TIMEOUT|0:0|1-00:00:12|64|64G|1-00:00:00|2026-12-12T09:05:15\n"
         "5002|CANCELLED by 1|0:0|00:10:00|64|64G|1-00:00:00|2026-12-12T09:05:15\n")


def run_folder(d, program, log, extra=()):
    f = Path(d)
    f.mkdir(parents=True, exist_ok=True)
    (f / "run.in").write_text("PROGRAM = %s\nSIF = x.sif\nSLURM = True\nTIME = 24:00:00\n" % program)
    (f / "slurm_job.txt").write_text("22768365\n")
    (f / "run_22768365.out").write_text(log)
    (f / "Config.yml").write_text("QCDParameter:\n  mc: 1.05\n")
    for n in extra:
        (f / n).write_text("x")
    return f


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.TemporaryDirectory()
        self.old = os.environ.get("ACTIVE_HOME")
        os.environ["ACTIVE_HOME"] = self.home.name
        self.ref = rt.REFERENCE
        rt.REFERENCE = os.path.join(self.home.name, "no_reference.tsv")

    def tearDown(self):
        rt.REFERENCE = self.ref
        if self.old is None:
            os.environ.pop("ACTIVE_HOME", None)
        else:
            os.environ["ACTIVE_HOME"] = self.old
        self.home.cleanup()

    def test_seconds(self):
        self.assertEqual(rt.seconds("07:07:46"), 25666)
        self.assertEqual(rt.seconds("1-00:00:00"), 86400)
        self.assertEqual(rt.seconds("10:00"), 600)
        self.assertIsNone(rt.seconds("UNLIMITED"))

    def test_sacct_and_finished(self):
        rows = rt.sacct_rows(SACCT)
        self.assertEqual(rows["22755524"]["elapsed_s"], 25666)
        self.assertEqual(rows["5002"]["state"], "CANCELLED")
        rows["22755524"]["program"] = "PDFFit_Minuit2"
        self.assertTrue(rt.finished(rows["22755524"]))              # DragonWell ends with return 1
        rows["5001"]["program"] = "PDFFit_Minuit2"
        self.assertFalse(rt.finished(rows["5001"]))                 # stopped at the time limit
        self.assertFalse(rt.finished(dict(rows["22755524"], program="RunAnalysis")))

    def test_details(self):
        with tempfile.TemporaryDirectory() as d:
            log = ("x INFO| iter 1 dmeas = 0.5\nx INFO| iter 7 dmeas = 0.004\n")
            f = run_folder(os.path.join(d, "es"), "PDFEVSet", log, ["newpdf_0000.dat", "newpdf_0001.dat", "newpdf_0002.dat"])
            r = rt.details(str(f))
            self.assertEqual((r["program"], r["run"], r["hessian_iterations"], r["members"], r["mc"]),
                             ("PDFEVSet", "es", 7, 3, "1.05"))
            log = "".join("Initial Chi2 = 5 Final Chi2 = 4 Delta Chi2 = 1\n" for _ in range(3))
            r = rt.details(str(run_folder(os.path.join(d, "fit"), "PDFFit_Minuit2", log)))
            self.assertEqual(r["passes"], 3)
            g = run_folder(os.path.join(d, "fit2"), "PDFFit_Minuit2", "")
            os.unlink(g / "run_22768365.out")
            self.assertNotIn("passes", rt.details(str(g)))           # no log yet: unknown, not 0

    def test_database_and_summary(self):
        acct = rt.sacct_rows(SACCT)
        rows = [dict(acct["22755524"], program="PDFFit_Minuit2", run="a", passes=3, free_params=33),
                dict(acct["5001"], program="PDFFit_Minuit2", run="b"),
                dict(acct["22768365"], program="PDFEVSet", run="es", hessian_iterations=7, members=67)]
        rt.add(rows)
        first = Path(rt.store_path()).read_bytes()
        rt.add(rows)                                                # the same jobs again: same file
        self.assertEqual(Path(rt.store_path()).read_bytes(), first)
        db = rt.all_rows()
        self.assertEqual(sorted(db), ["22755524", "22768365", "5001"])
        s = rt.summary(db, "PDFFit_Minuit2")
        self.assertEqual((s["n"], s["max"], s["per_pass"]), (1, 25666, 25666 / 3))   # TIMEOUT not averaged
        self.assertEqual(s["suggested"], 11 * 3600)                  # ceil(1.5 x 7.13 h)
        line = rt.summary_line("PDFFit_Minuit2", "04:00:00", db)
        self.assertIn("1 finished, mean 7.13 h", line)
        self.assertIn("2.38 h per fit pass", line)
        self.assertIn("WARNING: TIME 04:00:00 is shorter than the longest earlier run", line)
        self.assertIn("per Hessian iteration", rt.summary_line("PDFEVSet", None, db))
        self.assertIsNone(rt.summary_line("PDFChi2Scan", None, db))
        text = "\n".join(rt.show())
        self.assertIn("TIMEOUT\tno", text)

    def test_record_folder(self):
        import hpcc_epump as hp
        old = hp.ssh
        hp.ssh = lambda cfg, cmd, check=True, capture=False, batch=True: types.SimpleNamespace(stdout=SACCT, returncode=0)
        try:
            with tempfile.TemporaryDirectory() as d:
                f = run_folder(os.path.join(d, "es"), "PDFEVSet", "x INFO| iter 7 dmeas = 0.004\n")
                row = rt.record_folder({"host": "h"}, str(f), "22768365")
                self.assertEqual((row["elapsed_s"], row["hessian_iterations"], row["cpus"]), (37950, 7, "70"))
                self.assertIn("22768365", rt.read(rt.store_path()))
        finally:
            hp.ssh = old

    def test_reference_file(self):
        rows = rt.read(self.ref)
        self.assertTrue(rows)
        self.assertTrue(all(r["program"] for r in rows.values()))


if __name__ == "__main__":
    unittest.main()
