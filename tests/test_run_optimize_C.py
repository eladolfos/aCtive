"""The eigenvector optimization driver (src/epump/run_optimize_C.py). Offline, except one end-to-end test that
runs ePump's OptimizePDF when EPUMP_SIF and EPUMP_EXAMPLE_PDFS (ePump 2.0's example_ePump/PDFs/CT18Am248_1164)
are set."""
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src" / d) for d in ("epump", "core")]
import run_optimize_C as opt  # noqa: E402
import hpcc_epump as hp  # noqa: E402

THEORY = ROOT / "examples" / "epump_C" / "ggHiggsXsec.theory"      # 57 members (28 pairs)

# epump.out excerpt in ePump's format: 2 observable sets (1 + 2 points), 3 eigenvectors
EPUMP_OUT = """-----------------------------------
Sorted eigenvalues of M:
-----------------------------------

  2.00000000   0.80000000   0.20000000

--------------------------------------------------------------------------------------
 Fractional contribution of Optimized EV i (column) to variance of observable a (row)
--------------------------------------------------------------------------------------

 DataSet Obs        EV01        EV02        EV03
    1     1     0.90000000  0.10000000  0.00000000
    2     1     0.50000000  0.40000000  0.10000000
    2     2     0.60000000  0.30000000  0.10000000

 Totals         2.00000000  0.80000000  0.20000000
 Eigenvalues    2.00000000  0.80000000  0.20000000
 (Totals and Eigenvalues should be equal.)

--------------------------------------------------------------------------------------------
 Residual error from reduced set of EVs, 1 to i (column), to variance of observable a (row)
--------------------------------------------------------------------------------------------

 DataSet Obs    EVs(01-01)  EVs(01-02)  EVs(01-03)
    1     1     0.10000000  0.00000000 -0.00000000
    2     1     0.50000000  0.10000000 -0.00000000
    2     2     0.40000000  0.10000000 -0.00000000

 Totals         1.00000000  0.20000000 -0.00000000
 Max            0.50000000  0.10000000  0.00000000

---------------------------------------
     Optimizing PDFs, CTEQ format
---------------------------------------
"""


def quiet(fn, *a):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = fn(*a)
    return rc, buf.getvalue()


class OptimizeDriverTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "pdf").mkdir()
        for k in range(57):
            (self.tmp / "pdf" / ("set.%02d.pds" % k)).write_text("member %d\n" % k)
        shutil.copy(THEORY, self.tmp / "higgs.theory")
        self.inp = self.tmp / "opt.in"
        self.write()
        os.environ["ACTIVE_HOME"] = str(self.tmp / "home")

    def tearDown(self):
        shutil.rmtree(self.tmp)
        os.environ.pop("ACTIVE_HOME", None)

    def write(self, extra="", **over):
        keys = {"SIF": "epump:2.0.1", "OUTPUT_DIR": "res", "N_EV_PAIRS": "28", "PDF_IN": "pdf/set",
                "OBSERVABLE": "higgs 1"}
        keys.update(over)
        self.inp.write_text("".join("%s = %s\n" % kv for kv in keys.items() if kv[1] is not None) + extra)

    def test_dry_run_files(self):
        rc, out = quiet(opt.main, ["x", str(self.inp), "--dry-run"])
        self.assertEqual(rc, 0, out)
        res = self.tmp / "res"
        self.assertEqual((res / "epump.in").read_text(),
                         "+++ N(EV pairs)  N(Observable sets)  PDFtype(C)\n  28  1  C\n+++ ObservableFile  N(Observables)\n"
                         "inputs/higgs  1\n+++ PDFname  PDFout\ninputs/pdf/set  outPDFs/set_opt\n")
        sh = (res / "run_optimize.sh").read_text()
        self.assertIn("OptimizePDF epump", sh)
        self.assertIn('[ "$rc" -eq 0 ] || [ "$rc" -eq 1 ]', sh)          # OptimizePDF returns 1 on success
        self.assertIn("docker run", sh)
        self.assertTrue((res / "inputs" / "higgs.theory").is_symlink() and (res / "outPDFs").is_dir())
        # links point to real paths: the container mounts real folders (/var -> /private/var on macOS)
        self.assertEqual(os.readlink(res / "inputs" / "higgs.theory"), os.path.realpath(self.tmp / "higgs.theory"))
        self.assertEqual(os.readlink(res / "inputs" / "pdf"), os.path.realpath(self.tmp / "pdf"))
        self.assertIn('"members": 57', (res / "manifest.json").read_text())

    def test_deterministic(self):
        quiet(opt.main, ["x", str(self.inp), "--dry-run"])
        first = {n: (self.tmp / "res" / n).read_bytes() for n in ("epump.in", "run_optimize.sh", "manifest.json")}
        quiet(opt.main, ["x", str(self.inp), "--dry-run"])
        self.assertEqual(first, {n: (self.tmp / "res" / n).read_bytes() for n in first})

    def test_validation(self):
        cases = [({"N_EV_PAIRS": "29"}, "needs 59"), ({"PDF_IN": "pdf/other"}, "57 .pds members are missing"),
                 ({"OBSERVABLE": "nothere 1"}, "observable file not found"), ({"OBSERVABLE": None}, "OBSERVABLE"),
                 ({"OBSERVABLE": "higgs"}, "2 fields"), ({"PDF_OUT_NAME": "a/b"}, "a name, not a path"),
                 ({"SIF": "${NOT_SET_ANYWHERE}"}, "environment variable is not set")]
        for over, msg in cases:
            self.write(**over)
            rc, out = quiet(opt.main, ["x", str(self.inp), "--dry-run"])
            self.assertEqual(rc, 1, over)
            self.assertIn(msg, out, over)
        self.write(extra="DATASET = higgs 1 Y 1 1.0\n")
        rc, out = quiet(opt.main, ["x", str(self.inp), "--dry-run"])
        self.assertIn("use run_epump_C.py / active-epump for updates", out)

    def test_tables(self):
        quiet(opt.main, ["x", str(self.inp), "--dry-run"])
        res = self.tmp / "res"
        (res / "epump.in").write_text((res / "epump.in").read_text().replace(
            "inputs/higgs  1\n", "inputs/higgs  1\ninputs/E248  2\n").replace("  28  1  C", "  28  2  C"))
        (res / "epump.out").write_text(EPUMP_OUT)
        eig, rmax, npts = opt.write_tables(str(res))
        self.assertEqual((eig, rmax, npts), ([2.0, 0.8, 0.2], [0.5, 0.1, 0.0], 3))
        lines = (res / "epump_optimize_eigenvalues.tsv").read_text().splitlines()
        self.assertEqual(lines[0], "eigenvector\teigenvalue\tshare\tresidual_total\tresidual_max")
        self.assertEqual(lines[1], "EV01\t2.0000000000e+00\t6.6666666667e-01\t1.0000000000e+00\t5.0000000000e-01")
        self.assertEqual(lines[3].split("\t")[3], "0.0000000000e+00")    # ePump's -0.00000000
        frac = (res / "epump_optimize_fractions.tsv").read_text().splitlines()
        self.assertEqual(frac[0], "observable\tpoint\tEV01\tEV02\tEV03")
        self.assertEqual(frac[3].split("\t")[:3], ["E248", "2", "6.0000000000e-01"])
        resid = (res / "epump_optimize_residuals.tsv").read_text().splitlines()
        self.assertEqual(resid[0], "observable\tpoint\tEV01-01\tEV01-02\tEV01-03")
        self.assertNotIn("-0.0", "".join(resid))

    def test_missing_outputs_are_an_error(self):
        quiet(opt.main, ["x", str(self.inp), "--dry-run"])
        rc, out = quiet(opt.summarize, str(self.tmp / "res"), opt.read_input(str(self.inp)))
        self.assertEqual(rc, 1)
        self.assertIn("57 of 57 .pds members missing", out)

    def test_hpcc_input(self):
        self.assertTrue(hp.is_optimize_input(str(self.inp)))
        self.assertFalse(hp.is_optimize_input(str(ROOT / "examples" / "epump_C.in")))
        self.assertFalse(hp.is_l2_input(str(self.inp)))
        p = opt.read_input(str(self.inp))
        cfg = {"sif": "/mnt/research/CT25NLO/software/ePump_v2.0/src/epump_v2.0.sif"}
        text = hp.optimize_remote_in(p, cfg, "/m")
        self.assertIn("SIF = " + cfg["sif"], text)
        self.assertIn("PDF_IN = /m" + str(self.tmp / "pdf" / "set"), text)
        self.assertIn("OBSERVABLE = /m" + str(self.tmp / "higgs") + " 1", text)
        self.assertIn("OUTPUT_DIR = /m" + str(self.tmp / "res"), text)
        q = self.tmp / "remote.in"
        q.write_text(text)
        self.assertEqual(opt.read_input(str(q))["PDF_OUT_NAME"], "set_opt")    # the remote .in is valid input

    def test_memory_fingerprint(self):
        import memory
        h = lambda: memory.optimize_fingerprint(str(self.inp))[2]
        first = h()
        self.write(SIF="other:tag", OUTPUT_DIR="elsewhere")                 # where, not what: same analysis
        self.assertEqual(h(), first)
        with open(self.tmp / "higgs.theory", "a") as f:
            f.write("\n")
        self.assertNotEqual(h(), first)                                     # other observable contents
        self.assertTrue(memory.is_optimize_in(str(self.inp)))
        self.assertFalse(memory.is_optimize_in(str(ROOT / "examples" / "epump_C.in")))

    def test_example_input(self):
        os.environ.setdefault("EPUMP_SIF", "epump:2.0")
        p = opt.read_input(str(ROOT / "examples" / "epump_optimize.in"))
        self.assertEqual([(Path(d["path"]).name, d["n_obs"]) for d in p["OBSERVABLES"]], [("ggHiggsXsec", 1)])
        self.assertEqual((p["N_EV_PAIRS"], p["PDF_OUT_NAME"]), (28, "i2TAn3m248_higgs"))


@unittest.skipUnless(os.environ.get("EPUMP_SIF") and os.environ.get("EPUMP_EXAMPLE_PDFS"),
                     "needs EPUMP_SIF (image) and EPUMP_EXAMPLE_PDFS (ePump's CT18Am248_1164 .pds set)")
class OptimizeRunTests(unittest.TestCase):
    def test_higgs(self):
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(ROOT / "examples" / "epump_C", Path(tmp) / "epump_C")
            shutil.copy(ROOT / "examples" / "epump_optimize.in", Path(tmp) / "opt.in")
            env = dict(os.environ, ACTIVE_HOME=os.path.join(tmp, "home"))
            r = subprocess.run([sys.executable, str(ROOT / "src" / "epump" / "run_optimize_C.py"), str(Path(tmp) / "opt.in")],
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, env=env)
            self.assertEqual(r.returncode, 0, r.stdout[-2000:])
            res = Path(tmp) / "epump_optimize_results"
            self.assertEqual(len(list((res / "outPDFs").glob("i2TAn3m248_higgs.*.pds"))), 57)
            first = (res / "epump_optimize_eigenvalues.tsv").read_text().splitlines()[1].split("\t")
            self.assertEqual(first[:3], ["EV01", "1.0000000000e+00", "1.0000000000e+00"])   # one observable: one EV
            self.assertTrue(len(list((res / "figures").glob("*.pdf"))) >= 1)


if __name__ == "__main__":
    unittest.main()
