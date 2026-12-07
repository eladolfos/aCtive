"""Plotting .pds sets (src/plot/pdfplot.py). Needs the cteq-active environment (lhapdf, numpy,
matplotlib); the CT18up check also needs L2_SET_DIR pointing to a Hessian .pds set."""
import math
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src" / "plot"))
try:
    import pdfplot as pp
except ImportError:          # plain python3 without lhapdf: skipped (run with the cteq-active Python)
    pp = None


@unittest.skipIf(pp is None, "needs lhapdf/numpy/matplotlib (conda environment cteq-active)")
class PdsPlotTests(unittest.TestCase):
    def test_hessian_formula_matches_lhapdf(self):
        pdfs = pp.load_pdfs("CT18NNLO", str(ROOT / "pdfsets"))
        s = pdfs[0].set()
        for x in (1e-3, 0.1, 0.5):
            vals = [p.xfxQ(21, x, 100.0) for p in pdfs]
            for cl in (68.0, 90.0):
                u = s.uncertainty(vals, pp.as_cl(cl))
                ep, em = pp.hessian_uncertainty(vals, cl, s.errorConfLevel)
                self.assertTrue(math.isclose(ep, u.errplus, rel_tol=1e-9) and math.isclose(em, u.errminus, rel_tol=1e-9))

    def test_gluon_code(self):
        self.assertEqual(pp.FLAVORS["g"], {21: 1})          # LHAPDF 21 is mapped to ePump's 0 for .pds

    @unittest.skipUnless(os.environ.get("L2_SET_DIR"), "set L2_SET_DIR to a .pds Hessian set")
    def test_parton_numbering_pds_vs_lhapdf(self):
        """The .pds reader takes LHAPDF codes (1 d, 2 u, 21 or 0 gluon), although CTEQ's tables store u first:
        a CT18-like .pds set agrees with LHAPDF's CT18NNLO flavor by flavor, and swapping u and d would not."""
        lh = pp.load_pdfs("CT18NNLO", str(ROOT / "pdfsets"))[0]
        ps = pp.load_pds({"pds": os.environ["L2_SET_DIR"]}, "test")[0]
        for x in (0.01, 0.1, 0.3):
            for pid in (21, 0, 1, 2, 3, -1, -2, -3, 4, 5):
                self.assertAlmostEqual(ps.xfxQ(pid, x, 100.0) / lh.xfxQ(pid, x, 100.0), 1.0, delta=0.1, msg=(pid, x))
            self.assertGreater(abs(ps.xfxQ(1, 0.3, 100.0) / lh.xfxQ(2, 0.3, 100.0) - 1), 0.3)   # d != u
        self.assertEqual(ps.xfxQ(21, 0.1, 100.0), ps.xfxQ(0, 0.1, 100.0))

    @unittest.skipUnless(os.environ.get("L2_SET_DIR"), "set L2_SET_DIR to a .pds Hessian set")
    def test_pds_set_bands(self):
        ps = pp.load_pds({"pds": os.environ["L2_SET_DIR"]}, "test")
        self.assertEqual(len(ps) % 2, 1)
        c, lo, hi = pp.evaluate(ps, "g", [0.01], 100.0, 90.0)
        self.assertTrue(lo[0] < c[0] < hi[0])
        self.assertLess((hi[0] - lo[0]) / c[0], 0.2)        # a few % at x = 0.01, Q = 100 GeV


if __name__ == "__main__":
    unittest.main()
