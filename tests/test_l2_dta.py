"""L2 from .dta/.pds (src/epump/l2_dta.py, src/epump/run_l2.py). The full CT18 check runs when
L2_SET_DIR points to a Hessian set (e.g. ~/Documents/CT18up); the rest is self-contained."""
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src" / d) for d in ("epump", "core", "plot")]
import l2_dta  # noqa: E402
import run_l2  # noqa: E402

DTA = (" Data : x.00.dta\n\n"
       " DATA SET 101 ; NORM Fac =   1.00000 ; # of pts =  337 ; chi^2 =   375.777639 S=    1.86 chi^2/N =    1.115\n"
       "  some point lines\n"
       " DATA SET 160 ; NORM Fac =   1.00000 ; # of pts = 1120 ; chi^2 =  1384.155782 S=    5.20 chi^2/N =    1.235\n")


class L2Tests(unittest.TestCase):
    def test_dta_parser(self):
        with tempfile.NamedTemporaryFile("w", suffix=".dta", delete=False) as f:
            f.write(DTA)
        try:
            self.assertEqual(l2_dta.read_dta_chi2(f.name), [(101, 337, 375.777639), (160, 1120, 1384.155782)])
        finally:
            os.unlink(f.name)

    def test_formula(self):
        # one pair: L2 = dchi2 * sign(df); two pairs: projection on the PDF gradient
        self.assertAlmostEqual(l2_dta.l2_sensitivity([0, 1.0, 3.0], [0, 1.0, 2.0]), 1.0)
        self.assertAlmostEqual(l2_dta.l2_sensitivity([0, 3.0, 1.0], [0, 1.0, 2.0]), -1.0)
        v = l2_dta.l2_sensitivity([0, 0, 2, 0, 0], [0, 0, 2, 0, 0])      # pair 1 only moves both
        self.assertAlmostEqual(v, 1.0)
        self.assertEqual(l2_dta.l2_sensitivity([0, 1, 2], [5, 5, 5]), 0.0)   # flat PDF: undefined -> 0

    def test_scale_invariance(self):
        chi2, f = [0, 4.0, 1.0, 2.0, 7.0], [1.0, 0.8, 1.3, 1.1, 0.9]
        self.assertAlmostEqual(l2_dta.l2_sensitivity(chi2, f), l2_dta.l2_sensitivity(chi2, [0.37 * v for v in f]))

    def test_flavor_codes(self):
        self.assertEqual(l2_dta.FLAVOR_NAMES[0], "gluon")
        self.assertEqual(l2_dta.FLAVOR_NAMES[21], "Rs")       # not the gluon (unlike LHAPDF)

    def test_flavor_names_and_codes(self):
        self.assertEqual(run_l2.flavor_codes("0 2 1"), ([0, 2, 1], []))
        self.assertEqual(run_l2.flavor_codes("g, u, d, dbar, uv, Rs")[0], [0, 2, 1, -1, 6, 21])
        self.assertEqual(run_l2.flavor_codes("gluon ubar")[0], [0, -2])
        codes, notes = run_l2.flavor_codes("21")                # LHAPDF's gluon code: ePump's Rs, flagged
        self.assertEqual(codes, [21])
        self.assertIn("not the gluon", notes[0])
        self.assertEqual(run_l2.flavor_codes("Rs")[1], [])      # by name: no ambiguity
        for bad in ("22", "top", "6.5"):
            with self.assertRaises(run_l2.InputError):
                run_l2.flavor_codes(bad)

    def test_x_grid(self):
        xs = run_l2.x_values({"X_GRID": "log 1e-5 0.9 60"})
        self.assertEqual((len(xs), xs[0], xs[-1]), (60, 1e-5, 0.9))
        hx = run_l2.x_values({"X_GRID": "hybrid 1e-5 0.9 60"})                # the default: half below 0.1
        self.assertEqual((len(hx), hx[0], hx[29] < 0.1, hx[30], hx[-1]), (60, 1e-5, True, 0.1, 0.9))
        self.assertEqual(hx, sorted(set(hx)))
        self.assertEqual(run_l2.x_values({"X_GRID": "hybrid 0.2 0.9 8"})[1], 0.3)     # split outside: linear
        with self.assertRaises(run_l2.InputError):
            run_l2.x_values({"X": "0.1 1.0"})

    @unittest.skipUnless(os.environ.get("L2_SET_DIR"), "set L2_SET_DIR to a Hessian .dta/.pds set")
    def test_hessian_set(self):
        prefix, members = run_l2.find_members(os.path.expanduser(os.environ["L2_SET_DIR"]), None)
        totals, warnings = run_l2.hessian_check(members)
        self.assertEqual(warnings, [])
        self.assertEqual(len(members) % 2, 1)
        pdf = l2_dta.PdsPDF(members[0][1])
        g = pdf.getf(0, 0.01, 100.0)
        self.assertTrue(math.isfinite(g) and g > 0)


if __name__ == "__main__":
    unittest.main()
