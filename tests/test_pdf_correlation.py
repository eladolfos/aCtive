"""Correlation between PDF flavors (src/plot/run_pdf_correlation.py). The configuration checks need only the
standard library; the computation needs the cteq-active environment (lhapdf, numpy, matplotlib)."""
import io
import json
import math
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src" / "plot"), str(ROOT / "src" / "epump")]
import run_pdf_correlation as rc  # noqa: E402

try:
    import lhapdf  # noqa: F401
    import numpy as np
    import pdfplot
except ImportError:
    pdfplot = None


def write(tmp, **cfg):
    base = {"set": {"CT18NNLO": str(ROOT / "pdfsets")}, "pairs": [["g", "u"]], "Q": 100,
            "x": {"min": 1e-3, "max": 0.8, "n": 6}, "output": "plots/c.png"}
    base.update(cfg)
    path = os.path.join(tmp, "corr.json")
    with open(path, "w") as f:
        json.dump(base, f)
    return path


def run(*argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc_ = rc.main(list(argv))
    return rc_, buf.getvalue()


class ConfigTests(unittest.TestCase):
    def test_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = rc.read_config(write(tmp))
            self.assertEqual((cfg["Q1"], cfg["Q2"], cfg["pairs"], cfg["contours"]), (100.0, 100.0, [("g", "u")], [-0.7, 0.7]))
            self.assertEqual(cfg["output"], os.path.join(tmp, "plots/c.png"))
            for bad in ({"pairs": [["g", "21"]]}, {"pairs": [["g"]]}, {"Q1": 10}, {"x": {"min": 0}},
                        {"set": {"A": "x", "B": "y"}}, {"color": "red"}):
                with self.assertRaises(rc.ConfigError, msg=bad):
                    rc.read_config(write(tmp, **bad))
            two = dict(json.load(open(write(tmp))), Q1=10, Q2=100)
            two.pop("Q")
            with open(os.path.join(tmp, "two.json"), "w") as f:
                json.dump(two, f)
            self.assertEqual(rc.read_config(os.path.join(tmp, "two.json"))["Q1"], 10.0)
            self.assertEqual(rc.figure_name("/p/plots/c.png", "g", "ubar"), "/p/plots/c_g_ubar.png")


@unittest.skipIf(pdfplot is None, "needs lhapdf/numpy/matplotlib (conda environment cteq-active)")
class CorrelationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.members, cls.kind = rc.load_set("CT18NNLO", str(ROOT / "pdfsets"))

    def test_matches_lhapdf(self):
        """The same cosine as LHAPDF's PDFSet::correlation, for every pair of points."""
        s = self.members[0].set()
        xs = np.array([1e-4, 0.01, 0.3])
        c = rc.cosines(rc.deltas(self.members, self.kind, "g", xs, 100.0), rc.deltas(self.members, self.kind, "dv", xs, 10.0))
        for k1, x1 in enumerate(xs):
            for k2, x2 in enumerate(xs):
                a = [m.xfxQ(21, x1, 100.0) for m in self.members]
                b = [m.xfxQ(1, x2, 10.0) - m.xfxQ(-1, x2, 10.0) for m in self.members]
                self.assertAlmostEqual(c[k2, k1], s.correlation(a, b), places=10)

    def test_diagonal_and_symmetry(self):
        xs = np.geomspace(1e-4, 0.8, 7)
        gg = rc.cosines(rc.deltas(self.members, self.kind, "g", xs, 100.0), rc.deltas(self.members, self.kind, "g", xs, 100.0))
        np.testing.assert_allclose(np.diag(gg), 1.0, atol=1e-12)
        du = rc.deltas(self.members, self.kind, "u", xs, 100.0)
        dg = rc.deltas(self.members, self.kind, "g", xs, 100.0)
        np.testing.assert_allclose(rc.cosines(dg, du), rc.cosines(du, dg).T, atol=1e-14)

    def test_run_outputs_and_determinism(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = write(tmp, pairs=[["g", "g"], ["u", "dbar"]], formats=["png"])
            code, out = run(cfg)
            self.assertEqual(code, 0, out)
            plots = Path(tmp) / "plots"
            table = (plots / "c.tsv").read_bytes()
            rows = table.decode().splitlines()
            self.assertEqual(rows[0], "flavor_a\tflavor_b\tQ1\tQ2\tx1\tx2\tcos")
            self.assertEqual(len(rows), 1 + 2 * 36)
            self.assertTrue((plots / "c_g_g.png").is_file() and (plots / "c_u_dbar.png").is_file())
            data = json.loads((plots / "figure_data" / "c_g_g.data.json").read_text())
            self.assertEqual(data["panels"][0]["kind"], "map")
            self.assertAlmostEqual(data["panels"][0]["z"][2][2], 1.0, places=12)
            self.assertIn("+1.000", out)
            self.assertEqual(run(cfg)[0], 0)
            self.assertEqual((plots / "c.tsv").read_bytes(), table)          # same inputs, same bytes

    @unittest.skipUnless(os.environ.get("L2_SET_DIR"), "set L2_SET_DIR to a .pds Hessian set")
    def test_pds_set(self):
        members, kind = rc.load_set("CT18up", {"pds": os.environ["L2_SET_DIR"]})
        xs = np.array([0.01, 0.1])
        c = rc.cosines(rc.deltas(members, kind, "g", xs, 100.0), rc.deltas(members, kind, "g", xs, 100.0))
        self.assertEqual(kind, "hessian")
        np.testing.assert_allclose(np.diag(c), 1.0, atol=1e-12)
        self.assertTrue(math.isfinite(c[0, 1]))

    def test_replica_sets_refused(self):
        class FakeSet:
            errorType = "replicas"

        class Member:
            def set(self):
                return FakeSet()
        orig = pdfplot.load_pdfs
        pdfplot.load_pdfs = lambda name, where: [Member()] * 101
        try:
            with self.assertRaisesRegex(rc.ConfigError, "replica"):
                rc.load_set("NNPDF", "/nowhere")
        finally:
            pdfplot.load_pdfs = orig


if __name__ == "__main__":
    unittest.main()
