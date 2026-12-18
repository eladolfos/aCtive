"""Hessian tolerance and rescaling (src/hessian/hessian_tolerance.py, hessian_rescale.py). The delta chi2 and s
factors need only the standard library; the rescaled set and the symmetry check need NumPy, the figures matplotlib.
Synthetic inputs in temporary folders; nothing is written to ~/.active."""
import io
import math
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src" / "hessian"), str(ROOT / "src" / "plot")]
import hessian_tolerance as ht  # noqa: E402

try:
    import numpy as np
    import hessian_rescale as hr
except ImportError:
    np = None
try:
    import matplotlib  # noqa: F401
except ImportError:
    matplotlib = None

SUM = """'1 Run ID:   'x'
#  RUNS ,    PTS,   Chi2Wt,    C/dof,    Chi2R,     Chi2F0,     Chi2F      Chi2X
Last    0  4066      4899.       1.205       {r}       4899.       {f}       4899.
"""
DTA = """ Data : x.dta

 DATA SET 101 ; NORM Fac =   1.00000 ; # of pts =   10 ; chi^2 =    {a} S=    1.0 chi^2/N =    1.0
 DATA SET 245 ; NORM Fac =   1.00000 ; # of pts =   33 ; chi^2 =    {b} S=    1.0 chi^2/N =    1.0
"""
# central, then pairs with known increases: s = sqrt(10 / delta); pair 3 has a member below the center
F = [4906, 4912, 4920, 4916, 4908.5, 4906, 4905]


def run(module, *argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = module.main(list(argv))
    return code, buf.getvalue()


def fit_folder(tmp, n=len(F), sums=True, dtas=True):
    d = os.path.join(tmp, "fit")
    os.makedirs(d, exist_ok=True)
    for m in range(n):
        if sums:
            Path(d, "ct.%02d.sum" % m).write_text(SUM.format(f="%g." % F[m] if F[m] == int(F[m]) else F[m],
                                                            r=4899 + m))
        if dtas:
            Path(d, "ct.%02d.dta" % m).write_text(DTA.format(a="%.6f" % (1000 + m), b="%.6f" % (3898.9 + 2 * m)))
    return d


class Measure(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        old = os.environ.get("ACTIVE_HOME")
        os.environ["ACTIVE_HOME"] = os.path.join(self.tmp, "home")
        self.addCleanup(lambda: os.environ.pop("ACTIVE_HOME") if old is None else os.environ.update(ACTIVE_HOME=old))

    def test_sum_columns_must_be_chosen(self):
        d = fit_folder(self.tmp)
        self.assertEqual(ht.source_columns(d), ["chi2f", "chi2r"])
        code, out = run(ht, "measure", "--target", "10", d, "--output", os.path.join(self.tmp, "t.tsv"))
        self.assertEqual(code, 1)
        self.assertIn("choose one with --column", out)

    def test_sum_factors(self):
        d = fit_folder(self.tmp)
        out = os.path.join(self.tmp, "t.tsv")
        code, text = run(ht, "measure", "--target", "10", d, "--column", "chi2f", "--output", out)
        self.assertEqual(code, 0, text)
        meta, rows = ht.read_tsv(out)
        self.assertEqual(meta["pairs"].split()[0], "3")
        by = {int(r["member"]): r for r in rows}
        self.assertAlmostEqual(float(by[1]["delta"]), 6)
        self.assertAlmostEqual(float(by[1]["s"]), math.sqrt(10 / 6), places=9)
        self.assertAlmostEqual(float(by[2]["s"]), math.sqrt(10 / 14), places=9)
        self.assertEqual((by[1]["sign"], by[1]["pair"], by[2]["sign"], by[2]["pair"]), ("+", "1", "-", "1"))
        self.assertEqual(by[5]["s"], "")                 # delta 0: no s
        self.assertEqual(by[6]["s"], "")                 # delta < 0
        self.assertIn("no s for member(s) [5, 6]", text)

    def test_target_is_required_and_next_step_printed(self):
        d = fit_folder(self.tmp)
        with self.assertRaises(SystemExit), redirect_stdout(io.StringIO()):
            import contextlib
            with contextlib.redirect_stderr(io.StringIO()):
                ht.main(["measure", d, "--column", "chi2f", "--output", os.path.join(self.tmp, "t.tsv")])
        code, text = run(ht, "measure", d, "--column", "chi2f", "--target", "10",
                         "--output", os.path.join(self.tmp, "t.tsv"))
        self.assertEqual(code, 0, text)
        self.assertIn("Next: the set at this tolerance", text)
        self.assertIn("active-rescale set <LHAPDF set folder>", text)

    def test_byte_identical(self):
        d = fit_folder(self.tmp)
        a, b = os.path.join(self.tmp, "a.tsv"), os.path.join(self.tmp, "b.tsv")
        run(ht, "measure", d, "--column", "chi2r", "--target", "100", "--output", a)
        run(ht, "measure", d, "--column", "chi2r", "--target", "100", "--output", b)
        self.assertEqual(Path(a).read_bytes(), Path(b).read_bytes())
        self.assertNotIn("Generated", Path(a).read_text())

    def test_dta_sum(self):
        d = fit_folder(self.tmp, sums=False)
        out = os.path.join(self.tmp, "t.tsv")
        code, text = run(ht, "measure", "--target", "10", d, "--output", out)
        self.assertEqual(code, 0, text)
        _, rows = ht.read_tsv(out)
        self.assertEqual(Decimal(rows[0]["chi2"]), Decimal("4898.9"))
        self.assertAlmostEqual(float(rows[2]["delta"]), 6.0)          # 2 + 2*2

    def test_dta_point_counts_must_agree(self):
        d = fit_folder(self.tmp, sums=False)
        Path(d, "ct.03.dta").write_text(DTA.format(a="1", b="2").replace("# of pts =   33", "# of pts =   32"))
        code, out = run(ht, "measure", "--target", "10", d, "--output", os.path.join(self.tmp, "t.tsv"))
        self.assertEqual(code, 1)
        self.assertIn("ct.03.dta", out)

    def test_auto_prefers_complete_sum(self):
        d = fit_folder(self.tmp)
        os.remove(os.path.join(d, "ct.04.sum"))
        self.assertEqual(ht.source_columns(d), ["chi2_data_sum"])     # .sum incomplete: auto takes .dta

    def test_dragonwell_table(self):
        path = os.path.join(self.tmp, "newpdf_dta_chi2.txt")
        lines = ["# member         chi2        Tier1        Tier2        Total     (Tier1 = chi2 - chi2 of member 0)"]
        for i, (t1, t2) in enumerate([(0, 0), (70, 30), (80, 20), (90, 15), (100, 0), (40, 10)]):
            lines.append("%8d %12.4f %12.4f %12.4f %12.4f" % (i, 4908.3822 + t1, t1, t2, t1 + t2))
        Path(path).write_text("\n".join(lines[:-1]) + "\n")
        self.assertEqual(ht.source_columns(path), ["chi2", "Tier1", "Tier2", "Total"])
        out = os.path.join(self.tmp, "t.tsv")
        code, text = run(ht, "measure", path, "--column", "Total", "--target", "100", "--output", out)
        self.assertEqual(code, 0, text)
        _, rows = ht.read_tsv(out)
        self.assertEqual([r["s"] for r in rows[1:3]], ["1.0000000000e+00"] * 2)
        self.assertAlmostEqual(float(rows[3]["s"]), math.sqrt(100 / 105), places=9)

    def test_incomplete_pairs_need_pairs_option(self):
        path = os.path.join(self.tmp, "t.txt")
        Path(path).write_text("member chi2\n0 10\n1 12\n2 13\n3 15\n")
        code, out = run(ht, "measure", "--target", "10", path, "--column", "chi2", "--output", os.path.join(self.tmp, "t.tsv"))
        self.assertEqual(code, 1)
        self.assertIn("--pairs", out)
        code, out = run(ht, "measure", "--target", "10", path, "--column", "chi2", "--pairs", "1",
                        "--output", os.path.join(self.tmp, "t.tsv"))
        self.assertEqual(code, 0, out)

    def test_unknown_column(self):
        path = os.path.join(self.tmp, "t.txt")
        Path(path).write_text("member chi2\n0 10\n1 12\n2 13\n")
        code, out = run(ht, "measure", "--target", "10", path, "--column", "chi2f", "--output", os.path.join(self.tmp, "t.tsv"))
        self.assertEqual(code, 1)
        self.assertIn("columns: chi2", out)


def lhagrid(path, values_by_block):
    """Write a small lhagrid1 file: blocks of (x, q, codes, values (nx*nq, nf))."""
    with open(path, "w") as f:
        f.write("PdfType: error\nFormat: lhagrid1\n---\n")
        for x, q, codes, v in values_by_block:
            f.write(" ".join("%.6e" % a for a in x) + "\n" + " ".join("%.6e" % a for a in q) + "\n")
            f.write(" ".join(str(c) for c in codes) + "\n")
            for row in v:
                f.write(" ".join("%.10e" % a for a in row) + "\n")
            f.write("---\n")


@unittest.skipIf(np is None, "needs NumPy (cteq-active environment)")
class Rescale(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        old = os.environ.get("ACTIVE_HOME")
        os.environ["ACTIVE_HOME"] = os.path.join(self.tmp, "home")
        self.addCleanup(lambda: os.environ.pop("ACTIVE_HOME") if old is None else os.environ.update(ACTIVE_HOME=old))
        self.set = os.path.join(self.tmp, "toy")
        os.makedirs(self.set)
        x = np.array([1e-5, 1e-3, 0.1, 0.5])
        q1, q2 = np.array([1.3, 4.75]), np.array([4.75, 100.0, 1000.0])
        codes = [-1, 1, 2, 21]
        rng = np.random.default_rng(1)
        self.blocks = {}
        base = [rng.uniform(1, 2, (len(x) * len(q), len(codes))) for q in (q1, q2)]
        for m in range(5):
            shift = [(0 if m == 0 else (1 if m % 2 else -1) * 0.1 * ((m + 1) // 2)) * b for b in base]
            if m == 2:
                shift = [0.05 * b for b in base]          # pair 1: both members above f0 (asymmetric)
            vals = [b + s for b, s in zip(base, shift)]
            self.blocks[m] = vals
            lhagrid(os.path.join(self.set, "toy_%04d.dat" % m), [(x, q1, codes, vals[0]), (x, q2, codes, vals[1])])
        Path(self.set, "toy.info").write_text("SetDesc: 'toy'\nSetIndex: 1\nNumMembers: 5\nErrorType: hessian\n"
                                             "ErrorConfLevel: 90\n")
        self.tsv = os.path.join(self.tmp, "t.tsv")
        Path(self.tmp, "chi2.txt").write_text("member chi2\n0 100\n1 104\n2 125\n3 110\n4 100\n")
        run(ht, "measure", "--target", "10", os.path.join(self.tmp, "chi2.txt"), "--column", "chi2", "--output", self.tsv)

    def test_rescaled_members(self):
        out = os.path.join(self.tmp, "sets", "toy_T10")
        code, text = run(hr, "set", self.set, self.tsv, "--output", out)
        self.assertEqual(code, 0, text)
        self.assertIn("3 of 4 members rescaled, 1 unchanged", text)
        self.assertEqual(Path(out, "toy_T10_0000.dat").read_bytes(), Path(self.set, "toy_0000.dat").read_bytes())
        self.assertEqual(Path(out, "toy_T10_0004.dat").read_bytes(), Path(self.set, "toy_0004.dat").read_bytes())
        _, f0 = hr.read_grid(os.path.join(self.set, "toy_0000.dat"))
        for m, s in ((1, math.sqrt(10 / 4)), (2, math.sqrt(10 / 25)), (3, 1.0)):
            _, old = hr.read_grid(os.path.join(self.set, "toy_%04d.dat" % m))
            _, new = hr.read_grid(os.path.join(out, "toy_T10_%04d.dat" % m))
            for c, o, n in zip(f0, old, new):
                np.testing.assert_allclose((n[3] - c[3]) / (o[3] - c[3]), s, rtol=1e-9)
        info = Path(out, "toy_T10.info").read_text()
        self.assertNotIn("SetIndex", info)
        self.assertIn("members rescaled to delta chi2 = 10 (chi2)", info)
        self.assertIn("ErrorConfLevel: 90", info)
        code, text = run(hr, "set", self.set, self.tsv, "--output", out)
        self.assertEqual(code, 1)
        self.assertIn("never overwritten", text)

    def test_symmetry(self):
        out = os.path.join(self.tmp, "sym.tsv")
        code, text = run(hr, "symmetry", self.set, "--output", out, "--q", "100", "--xmin", "1e-5",
                         "--profile", os.path.join(self.tmp, "prof.tsv"))
        self.assertEqual(code, 0, text)
        _, rows = hr.read_table(out, hr.SYM_COLUMNS)
        r = {(int(x["pair"]), x["flavor"]): float(x["ratio"]) for x in rows}
        self.assertAlmostEqual(r[(2, "g")], 0.0, places=8)         # pair 2: mirror image
        self.assertAlmostEqual(r[(1, "g")], 0.075 / 0.025, places=6)   # both above: M = 0.075 f, D = 0.025 f
        self.assertEqual(sorted({x["flavor"] for x in rows}), sorted(["dbar", "d", "g", "u"]))
        meta, _ = hr.read_table(out, hr.SYM_COLUMNS)
        self.assertTrue(meta["Q"].startswith("1.0000000000e+02"))
        again = os.path.join(self.tmp, "sym2.tsv")
        run(hr, "symmetry", self.set, "--output", again, "--q", "100", "--xmin", "1e-5")
        self.assertEqual(Path(out).read_bytes(), Path(again).read_bytes())

    def test_threshold_takes_upper_subgrid(self):
        cube = hr.node_cube(hr.read_grid(os.path.join(self.set, "toy_0000.dat"))[1], 4.75)
        np.testing.assert_allclose(cube[3], self.blocks[0][1].reshape(4, 3, 4)[:, 0, :])

    @unittest.skipIf(matplotlib is None, "needs matplotlib")
    def test_figures(self):
        sym, prof = os.path.join(self.tmp, "sym.tsv"), os.path.join(self.tmp, "prof.tsv")
        run(hr, "symmetry", self.set, "--output", sym, "--profile", prof, "--xmin", "1e-5")
        code, text = run(hr, "plot-map", sym, "--output", os.path.join(self.tmp, "p", "map.png"))
        self.assertEqual(code, 0, text)
        code, text = run(hr, "plot-profile", prof, "--pair", "1", "--flavors", "g", "u",
                         "--output", os.path.join(self.tmp, "p", "prof.png"))
        self.assertEqual(code, 0, text)
        code, text = run(ht, "plot", self.tsv, "--output", os.path.join(self.tmp, "p", "tol.png"))
        self.assertEqual(code, 0, text)
        for f in ("map.png", "prof_pair1.png", "tol_delta.png", "tol_s.png", "figure_data/tol_s.data.json"):
            self.assertTrue(os.path.isfile(os.path.join(self.tmp, "p", f)), f)


if __name__ == "__main__":
    unittest.main()
