"""The .info of LHAPDF sets that DragonWell wrote (src/container/dragonwell_info.py, active-dw-info)."""
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src" / d) for d in ("container", "core")]
import dragonwell_info as dw  # noqa: E402

# the lines of HoppetInterface::OutputLHAPDFTable that matter here, as DragonWell writes them
INFO = ("SetDesc: ''\nFormat: lhagrid1\nDataVersion:     1\nNumMembers:    59\nOrderQCD:     2\nErrorType: hessian\n"
        "ErrorConfLevel: 90\nQMin:  1.295000E+00\nMZ:  91.1876\nMCharm:   1.3000\nMBottom:   4.7500\nMTop: 172.000\n"
        "AlphaS_MZ:  0.118000\nAlphaS_OrderQCD:     2\nAlphaS_Type: ipol\n")
CONFIG = ("QCDParameter:\n  NFlavor: 5\n  EvolveOrder: 3\n  HardOrder: 3\n  AlphaSOrder: 3\n  mc: {mc}\n  mb: 4.75\n"
          "  mt: 172\n  Qini: {qini}\n  AlphaS: 0.118\nErrorSet:\n  Tolerance: {tol}\n  Tier2Type: CTEQ\n")


def folder(d, prefix="newpdf", n=3, mc="1.05", qini="1.295", tol="100", config=True):
    f = Path(d)
    (f / (prefix + ".info")).write_text(INFO)
    for i in range(n):
        (f / ("%s_%04d.dat" % (prefix, i))).write_text("PdfType: x\n%d\n" % i)
    if config:
        (f / "Config.yml").write_text(CONFIG.format(mc=mc, qini=qini, tol=tol))
    return f


class InfoTests(unittest.TestCase):
    def test_error_set(self):
        with tempfile.TemporaryDirectory() as d:
            f = folder(d)
            folder(d, prefix="mypdf_bestfit", n=1)                 # an error-set folder also holds the fit's set
            r = dw.check(d)
            self.assertEqual(r["prefix"], "newpdf")
            self.assertEqual({k: (o, n) for k, o, n, _ in r["fixes"]}, {"NumMembers": ("59", 3), "MCharm": ("1.3000", 1.05)})
            self.assertEqual(r["warnings"], [])
            r = dw.fix(d, name="S")
            info = (f / "S" / "S.info").read_text()
            self.assertIn("NumMembers: 3\n", info)
            self.assertIn("MCharm:   1.0500\n", info)
            self.assertIn("MBottom:   4.7500\n", info)
            self.assertIn("OrderQCD:     2\n", info)
            self.assertEqual((f / "S" / "S_0002.dat").read_text(), "PdfType: x\n2\n")
            self.assertEqual((f / "newpdf.info").read_text(), INFO)          # DragonWell's file unchanged
            first = (f / "S" / "S.info").read_bytes()
            dw.fix(d, name="S")
            self.assertEqual((f / "S" / "S.info").read_bytes(), first)       # same inputs, same file

    def test_fit_and_choice(self):
        with tempfile.TemporaryDirectory() as d:
            folder(d, prefix="mypdf_bestfit", n=1, mc="1.3")
            r = dw.check(d)
            self.assertEqual([k for k, *_ in r["fixes"]], ["NumMembers"])
            self.assertTrue(any("one member only" in n for n in r["notes"]))
            r = dw.fix(d)
            self.assertEqual(r["name"], Path(d).name)
        with tempfile.TemporaryDirectory() as d:
            folder(d, prefix="A", n=1, config=False)
            folder(d, prefix="B", n=1, config=False)
            with self.assertRaises(dw.InfoError):
                dw.check(d)
            r = dw.check(d, prefix="B")
            self.assertTrue(any("no Config.yml" in n for n in r["notes"]))

    def test_warnings(self):
        with tempfile.TemporaryDirectory() as d:
            folder(d, n=3, mc="1.4", qini="1.0", tol="10")
            w = " | ".join(dw.check(d)["warnings"])
            self.assertIn("mc = 1.4 lies inside DragonWell's Q grid", w)
            self.assertIn("Qini = 1 in Config.yml but the .dat grid starts at QMin = 1.295", w)
            self.assertIn("Tolerance is 10", w)
            r = dw.check(d, conf_level=68)
            self.assertIn(("ErrorConfLevel", "90", 68.0), [(k, o, n) for k, o, n, _ in r["fixes"]])
            self.assertFalse(any("Tolerance" in x for x in r["warnings"]))
            self.assertIn("ErrorConfLevel: 68\n", dw.corrected(r["info"], r["fixes"]))

    def test_command(self):
        with tempfile.TemporaryDirectory() as d:
            folder(d)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = dw.main(["check", d])
            self.assertEqual(code, 1)
            self.assertIn("NumMembers: 59 -> 3", out.getvalue())
            self.assertIn("active-dw-info fix", out.getvalue())


if __name__ == "__main__":
    unittest.main()
