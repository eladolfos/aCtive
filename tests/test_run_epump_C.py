"""Tests of src/epump/run_epump_C.py that need no container (validation and generated files)."""
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src" / d) for d in ("epump", "core", "plot")]
import run_epump_C as drv  # noqa: E402

EXAMPLE = ROOT / "examples" / "epump_C"


class RunEpumpCTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        shutil.copy(EXAMPLE / "ggHiggsXsec.data", self.tmp)
        shutil.copy(EXAMPLE / "ggHiggsXsec.theory", self.tmp)
        (self.tmp / "fake.sif").write_bytes(b"not a real image")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def write_in(self, extra="", n=28, dataset="ggHiggsXsec 1 Y 1 1.0", pdf_type="N"):
        text = ("SIF = fake.sif\nOUTPUT_DIR = out\nN_EV_PAIRS = %d\nPDF_TYPE = %s\n"
                "DATASET = %s\n%s" % (n, pdf_type, dataset, extra))
        path = self.tmp / "a.in"
        path.write_text(text)
        return str(path)

    def prepare(self, **kw):
        return drv.prepare(drv.read_input(self.write_in(**kw)))

    def test_generated_files(self):
        out, script, main, alphas = self.prepare()
        out = Path(out)
        self.assertIsNone(alphas)
        self.assertEqual((out / "epump.in").read_text().splitlines()[1].split(), ["28", "1", "N", "N", "N", "100.0"])
        self.assertIn("inputs/main/ggHiggsXsec  1  Y  1  1.0", (out / "epump.in").read_text())
        self.assertTrue(os.path.islink(out / "inputs/main/ggHiggsXsec.theory"))
        self.assertIn("RunAnalysis job.txt", Path(script).read_text())
        self.assertIn("EPUMP_IN epump", (out / "job.txt").read_text())

    def test_deterministic(self):
        out, *_ = self.prepare()
        first = {f: (Path(out) / f).read_bytes() for f in ("epump.in", "job.txt", "run_epump.sh", "manifest.json")}
        out, *_ = self.prepare()
        second = {f: (Path(out) / f).read_bytes() for f in first}
        self.assertEqual(first, second)

    def test_member_count(self):
        with self.assertRaisesRegex(drv.InputError, "57 members"):
            self.prepare(n=29)

    def test_missing_dataset_and_bad_fields(self):
        with self.assertRaisesRegex(drv.InputError, "not found"):
            self.prepare(dataset="nothere 1 Y 1 1.0")
        with self.assertRaisesRegex(drv.InputError, "5 fields"):
            self.prepare(dataset="ggHiggsXsec 1 Y 1")
        with self.assertRaisesRegex(drv.InputError, "not supported"):
            self.prepare(dataset="ggHiggsXsec 1 N 1 1.0")

    def test_pdf_requirements(self):
        with self.assertRaisesRegex(drv.InputError, "need CTEQ"):
            self.prepare(extra="L2_SENSITIVITY = 0 100.0 0\n")
        with self.assertRaisesRegex(drv.InputError, "PDF_IN is required"):
            self.prepare(pdf_type="C")

    def test_actions_translate_dataset_names(self):
        out, *_ = self.prepare(extra="LMSCAN_OBS = ggHiggsXsec 0 0 sigma(gg->H) [pb]\n")
        self.assertIn("LMSCAN_OBS inputs/main/ggHiggsXsec 0 0 sigma(gg->H) [pb]", (Path(out) / "job.txt").read_text())
        with self.assertRaisesRegex(drv.InputError, "not one of the DATASET"):
            self.prepare(extra="LMSCAN_OBS = other 0 0 x\n")

    def test_unset_environment_variable(self):
        path = self.write_in()
        Path(path).write_text(Path(path).read_text().replace("SIF = fake.sif", "SIF = ${EPUMP_SIF_UNSET_FOR_TEST}"))
        with self.assertRaisesRegex(drv.InputError, "environment variable is not set"):
            drv.prepare(drv.read_input(path))

    def test_unknown_key(self):
        with self.assertRaisesRegex(drv.InputError, "unknown key"):
            self.prepare(extra="WEIGTH = 1\n")


if __name__ == "__main__":
    unittest.main()
