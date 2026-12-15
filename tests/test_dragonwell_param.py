"""DragonWell parametrizations (src/container/dragonwell_param.py). The sources are made from the template here:
the group's example files stay on HPCC, not in this public repository."""
import contextlib
import io
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src" / "container")]
import check_runfolder as chk  # noqa: E402
import dragonwell_param as dp  # noqa: E402
import runfolder  # noqa: E402

TEMPLATE = (ROOT / "templates/dragonwell/fit/Parameters.yml").read_text()


def source():
    """The template with str in form 996 (two parameters, 61 and 62) and dmu/dpu 215/214 with new values."""
    t = re.sub(r"(- parameter: \[str, +)3319, \[[^\]]*\]\]",
               r"\g<1>996, [ 61, 62,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0]]", TEMPLATE)
    t = re.sub(r"(- parameter: \[str, +[^,]+, +[^,]+, +)\[[^\]]*\]\]",
               r"\g<1>[ -0.25000,  5.50000" + ",  0.00000" * 13 + "]]", t)
    t = re.sub(r"(  - parameter: \[60, +strM[^\n]*\n)", r"\g<1>  - parameter: [61,  A1str,  -0.25000,  0.05,  -1.0,   1.0]\n", t)
    t = t.replace("[dmu,   205,", "[dmu,   215,").replace("[dpu,   204,", "[dpu,   214,")
    t = re.sub(r"\[41, +A1dou, +[^\]]*\]", "[41,  A1dou,   1.20000,   0.05,   0.0,   1.0]", t)
    return t


class ParamTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        old = os.environ.get("ACTIVE_HOME")
        os.environ["ACTIVE_HOME"] = str(self.tmp / "home")        # never the user's ~/.active (nor HPCC)
        self.addCleanup(lambda: os.environ.pop("ACTIVE_HOME", None) if old is None
                        else os.environ.__setitem__("ACTIVE_HOME", old))
        (self.tmp / "src.yml").write_text(source())
        self.folder = self.tmp / "fit"
        runfolder.new("dragonwell/fit", str(self.folder))

    def run_cmd(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = dp.main([str(a) for a in argv])
        return code, out.getvalue()

    def test_source_is_a_valid_parametrization(self):
        self.assertIn("[str,  996,", source())
        self.assertIn("[61,  A1str,  -0.25000,  0.05", source())

    def test_take_str_adds_and_removes_parameters(self):
        code, out = self.run_cmd("take", self.folder, "--from", self.tmp / "src.yml", "--flavor", "str")
        self.assertEqual(code, 0, out)
        self.assertIn("str: form 3319 -> 996", out)
        self.assertIn("parameter 63 removed", out)
        text = (self.folder / "Parameters.yml").read_text()
        self.assertIn("[str,  996, [ 61, 62,", text)
        self.assertIn("[61,  A1str,  -0.25000,  0.05", text)
        self.assertNotIn("A3str", text)
        self.assertIn("A1dpu", text)                          # 51 is still used by dmu and dpu
        before = [l for l in TEMPLATE.splitlines() if "str" not in l and not re.search(r"\[6[0-9],", l)]
        after = text.splitlines()
        for line in before:                                   # every other line, comments included, is kept
            self.assertIn(line, after)
        errors, _, notes = chk.check_folder(str(self.folder), "folder")
        self.assertEqual(errors, [])
        self.assertIn("  parametrization: IFun 1, dv 310, uv 705, gluon 406, dmu 205, dpu 204, str 996", notes)

    def test_dmu_takes_dpu_and_out_leaves_the_target(self):
        target = (self.folder / "Parameters.yml").read_text()
        code, out = self.run_cmd("take", self.folder, "--from", self.tmp / "src.yml", "--flavor", "dmu",
                                 "--out", self.tmp / "new.yml")
        self.assertEqual(code, 0, out)
        self.assertIn("Took dmu, dpu", out)
        self.assertEqual((self.folder / "Parameters.yml").read_text(), target)
        new = (self.tmp / "new.yml").read_text()
        self.assertIn("[dmu,   215,", new)
        self.assertIn("[dpu,   214,", new)
        self.assertIn("[41,  A1dou,   1.20000", new)
        code, out = self.run_cmd("take", self.folder, "--from", self.tmp / "src.yml", "--flavor", "gluon",
                                 "--out", self.tmp / "new.yml")
        self.assertIn("exists", out)

    def test_refusals(self):
        (self.tmp / "as.yml").write_text(source().replace("IFun: 1", "IFun: 2"))
        cases = {
            "IFun 2 and the target IFun 1": ("take", self.folder, "--from", self.tmp / "as.yml", "--flavor", "str"),
            "has no flavor charm": ("take", self.folder, "--from", self.tmp / "src.yml", "--flavor", "charm"),
            "not found": ("take", self.folder, "--from", self.tmp / "none.yml", "--flavor", "str"),
        }
        for want, argv in cases.items():
            code, out = self.run_cmd(*argv)
            self.assertEqual(code, 1, want)
            self.assertIn(want, out)
        (self.folder / "manifest.json").write_text("{}")
        code, out = self.run_cmd("take", self.folder, "--from", self.tmp / "src.yml", "--flavor", "str")
        self.assertIn("has already run", out)

    def test_show(self):
        code, out = self.run_cmd("show", self.folder)
        self.assertEqual(code, 0)
        self.assertIn("gluon  406     CT25prel gluon", out)
        self.assertIn("a1=A1glu", out)

    def test_checker_sea_pair_and_unread_parameters(self):
        par = chk.yaml_subset(str(self.folder / "Parameters.yml"))
        text = (self.folder / "Parameters.yml").read_text()
        for old, new, want, kind in (
                ("[dpu,   204,", "[dpu,   214,", "dmu 205 and dpu 214 are not a pair", "errors"),
                ("[gluon, 406, [  1,  2,  3,  4,  0,", "[gluon, 406, [  1,  2,  3,  4,  5,", "does not read a5",
                 "warnings")):
            self.assertIn(old, text)
            (self.folder / "Parameters.yml").write_text(text.replace(old, new))
            errors, warnings, _ = chk.check_folder(str(self.folder), "folder")
            self.assertTrue(any(want in x for x in (errors if kind == "errors" else warnings)), (want, errors, warnings))
        (self.folder / "Parameters.yml").write_text(text)
        self.assertTrue(par)


if __name__ == "__main__":
    unittest.main()
