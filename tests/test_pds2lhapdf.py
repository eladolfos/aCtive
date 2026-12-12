"""CTEQ .pds -> LHAPDF (src/epump/pds2lhapdf.py, a port of DragonWell's p2lFullSet).

The comparison with DragonWell runs when L2_SET_DIR points to CT18up (CT18ev.00 ... .56.pds):
the hashes below are of the files that DragonWell v1.0.3.e-beta.1 wrote with
`p2lFullSet pdslist.txt CT18up` on 2026-12-12. The rest is self-contained."""
import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src" / d) for d in ("epump", "core")]
import l2_dta  # noqa: E402
import pds2lhapdf  # noqa: E402

DRAGONWELL_SHA256 = {
    "CT18up_0000.dat": "079b25e93850607538404a3734b942225dfce9717b343848cb4494927a6f91a4",
    "CT18up_0001.dat": "a777af0e59c90065a53c10786b384283da0deb7becf228d9292e110b9dbae597",
    "CT18up_0056.dat": "e8b9d2144c92bce7603f543a036a50bf0ee454744472150d85804fe3bf935308",
    "CT18up.info": "c2421d5d609ead0479091de8c584b7f18f1f6f6f134eb961e75afec27cd87542",
}
SET_DIR = os.environ.get("L2_SET_DIR", "")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class GridTests(unittest.TestCase):
    def test_grids(self):
        self.assertEqual(len(pds2lhapdf.XGRID), 180)
        self.assertEqual((pds2lhapdf.XGRID[0], pds2lhapdf.XGRID[-1]), (9.261360e-10, 1.0))
        self.assertEqual([len(q) for q in (pds2lhapdf.QSUB1, pds2lhapdf.QSUB2, pds2lhapdf.QSUB3)], [4, 11, 51])
        qs = pds2lhapdf.alphas_qs()
        self.assertEqual(len(qs), 4 + 10 + 50)
        self.assertEqual(qs, sorted(qs))

    def test_bracket_format(self):
        self.assertEqual(pds2lhapdf.bracket("xs", [1.0, 2.0, 3.0]),
                         "xs: [ 1.000000E+00,  2.000000E+00,  3.000000E+00]")

    def test_find_members(self):
        with tempfile.TemporaryDirectory() as d:
            for i in (0, 1, 2):
                Path(d, "S.%02d.pds" % i).write_text("")
            self.assertEqual([os.path.basename(p) for p in pds2lhapdf.find_members(d, None)],
                             ["S.00.pds", "S.01.pds", "S.02.pds"])
            os.unlink(os.path.join(d, "S.01.pds"))
            with self.assertRaises(SystemExit):
                pds2lhapdf.find_members(d, "S")
            Path(d, "list.txt").write_text("S.00.pds\nS.02.pds\n")
            self.assertEqual(pds2lhapdf.find_members(os.path.join(d, "list.txt"), None),
                             [os.path.join(d, "S.00.pds"), os.path.join(d, "S.02.pds")])


    def test_dragonwell_differences(self):
        class Pdf:
            amass, order = [None, 0.001, 0.001, 0.2, 1.05, 4.75, 172.0], 3.0
        class Args:
            as_dragonwell, cl = False, 90.0
        line = pds2lhapdf.dragonwell_differences(Pdf, 67, Args)[0]
        self.assertIn("NumMembers 67 (DragonWell writes 59)", line)
        self.assertIn("MCharm 1.05 (DragonWell writes 1.3)", line)
        Args.as_dragonwell = True
        self.assertIn("although the set has 67 members", pds2lhapdf.dragonwell_differences(Pdf, 67, Args)[0])
        Pdf.amass[4], Args.as_dragonwell = 1.3, False
        self.assertEqual(pds2lhapdf.dragonwell_differences(Pdf, 59, Args), ["same .info as DragonWell's p2lFullSet"])


    def test_config_masses(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "Config.yml").write_text("QCDParameter:\n  NFlavor: 5\n  mc: 1.05 # charm\n  mb: 4.75\n  mt: 172\n"
                                             "  Qini: 1.295\nOther:\n  mc: 9\n")
            self.assertEqual(pds2lhapdf.config_masses(os.path.join(d, "Config.yml")), {"mc": 1.05, "mb": 4.75, "mt": 172.0})

        class Pdf:
            amass = [None, 0.001, 0.001, 0.2, 1.3, 4.75, 172.0]
        self.assertEqual(pds2lhapdf.masses_of(Pdf, {"mc": 1.05}), (0.001, 0.001, 0.2, 1.05, 4.75, 172.0))
        self.assertEqual(pds2lhapdf.masses_of(Pdf), (0.001, 0.001, 0.2, 1.3, 4.75, 172.0))


@unittest.skipUnless(SET_DIR and os.path.isfile(os.path.join(SET_DIR, "CT18ev.56.pds")), "L2_SET_DIR (CT18up) not set")
class DragonWellComparison(unittest.TestCase):
    """Byte-identical to DragonWell's p2lFullSet."""

    def test_members_and_info(self):
        pdfs = {i: l2_dta.PdsPDF(os.path.join(SET_DIR, "CT18ev.%02d.pds" % i)) for i in (0, 1, 56)}
        with tempfile.TemporaryDirectory() as d:
            for i, pdf in pdfs.items():
                name = "CT18up_%04d.dat" % i
                pds2lhapdf.write_dat(os.path.join(d, name), pdf, i == 0)
                self.assertEqual(sha(os.path.join(d, name)), DRAGONWELL_SHA256[name], name)
            info = pds2lhapdf.info_text(pdfs[0], pdfs[56], 57, 90, True)     # DragonWell: last member's alpha_s
            Path(d, "CT18up.info").write_text(info)
            self.assertEqual(sha(os.path.join(d, "CT18up.info")), DRAGONWELL_SHA256["CT18up.info"])
            fixed = pds2lhapdf.info_text(pdfs[0], pdfs[0], 57, 68, False)
            self.assertIn("NumMembers:    57", fixed)
            self.assertIn("ErrorConfLevel: 68", fixed)
            self.assertIn("AlphaS_MZ:  0.118000", fixed)
            self.assertIn("MCharm:   1.3000", fixed)

    def test_alphas_runs(self):
        """The .info alpha_s comes from the .pds table, not from the constant blocks of the .txt."""
        pdf = l2_dta.PdsPDF(os.path.join(SET_DIR, "CT18ev.00.pds"))
        self.assertAlmostEqual(pdf.ct14alphas(91.187), 0.1180, places=4)
        self.assertAlmostEqual(pdf.ct14alphas(4.75), 0.21576, places=5)        # a node of the table
        vals = [pdf.ct14alphas(q) for q in pds2lhapdf.alphas_qs()]
        self.assertEqual(vals, sorted(vals, reverse=True))
        self.assertEqual(len(set("%.6E" % v for v in vals)), len(vals))


if __name__ == "__main__":
    unittest.main()
