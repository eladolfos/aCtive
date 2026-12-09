"""Local memory (src/core/memory.py): records, index, searches and export, in a temporary folder."""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src" / d) for d in ("epump", "core", "plot")]
import memory  # noqa: E402

EXAMPLE_IN = str(ROOT / "examples" / "epump_C.in")
CHI2 = "dataset\tnpoints\tincluded\tweight\told_chi2\tnew_chi2\ninputs/main/ggHiggsXsec\t1\tY\t1.0e+00\t2.5e+00\t1.5e+00\n"
OBS = ("dataset\tpoint\tdata\tdata_total_error\told_theory\told_pdf_error\tnew_theory\tnew_pdf_error\n"
       "inputs/main/ggHiggsXsec\t0\t4.0e+01\t4.0e-01\t4.0e+01\t1.1741694905e+00\t4.0e+01\t1.1271032463e+00\n")


def run(*argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = memory.main(list(argv))
    return rc, buf.getvalue()


class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        os.environ["ACTIVE_HOME"] = str(self.tmp / "home")          # never the user's ~/.active
        os.environ["ACTIVE_MEMORY_DIR"] = str(self.tmp / "memory")
        self.out = self.tmp / "results"
        self.out.mkdir()
        (self.out / "epump_chi2.tsv").write_text(CHI2)
        (self.out / "epump_observables.tsv").write_text(OBS)
        run("init", "--user", "Test User")

    def tearDown(self):
        while memory._OPEN:
            memory._OPEN.pop().close()
        os.environ.pop("ACTIVE_MEMORY_DIR", None)
        os.environ.pop("ACTIVE_HOME", None)
        shutil.rmtree(self.tmp)

    def record(self):
        return memory.record_epump(EXAMPLE_IN, str(self.out), "ok", {"where": "local"})

    def test_user_and_record_file(self):
        rec = self.record()
        path = next((self.tmp / "memory" / "runs").rglob(rec["id"] + ".json"))
        data = json.loads(path.read_text())
        self.assertEqual(data["user"], "Test User")
        self.assertEqual(data["visibility"], "private")
        self.assertIn({"dataset": "ggHiggsXsec", "quantity": "new_chi2", "point": None, "value": 1.5}, data["metrics"])

    def test_metrics_query(self):
        self.record()
        rc, out = run("query", "--dataset", "ggHiggsXsec", "--quantity", "new_pdf_error")
        self.assertEqual(rc, 0)
        self.assertIn("1.127103246", out)

    def test_find_same_ignores_where_it_runs(self):
        self.record()
        p, inputs, h1 = memory.epump_fingerprint(EXAMPLE_IN)
        changed = self.tmp / "other.in"
        text = Path(EXAMPLE_IN).read_text().replace("OUTPUT_DIR   = epump_C_results", "OUTPUT_DIR = elsewhere")
        text = text.replace("DATASET       = epump_C/ggHiggsXsec",
                            "DATASET       = " + str(ROOT / "examples" / "epump_C" / "ggHiggsXsec"))
        changed.write_text(text.replace("SLURM = False", "SLURM = True"))
        self.assertEqual(memory.epump_fingerprint(str(changed))[2], h1)    # same science, same hash
        changed.write_text(text.replace("TOLERANCE_SQ  = 100.0", "TOLERANCE_SQ  = 50.0"))
        self.assertNotEqual(memory.epump_fingerprint(str(changed))[2], h1)
        rc, out = run("find-same", EXAMPLE_IN)
        self.assertEqual(rc, 0)
        self.assertIn("already run 1 time", out)

    def test_same_files_recorded_once(self):
        a, b = self.record(), self.record()
        self.assertTrue(b.get("duplicate"))
        self.assertEqual(a["id"], b["id"])

    def test_note_search_and_rebuild(self):
        rec = self.record()
        run("note", "Lower PDF uncertainty after the update", "--runs", rec["id"], "--tags", "higgs")
        self.assertIn("Lower PDF", run("search", "uncertainty")[1])
        self.assertIn(rec["id"], run("search", "higgs")[1])          # substring of ggHiggsXsec
        (self.tmp / "memory" / "index.sqlite").unlink()
        run("rebuild")
        self.assertIn("Lower PDF", run("search", "uncertainty")[1])

    def test_unknown_run_in_note(self):
        with self.assertRaises(SystemExit):
            run("note", "text", "--runs", "does-not-exist")

    def test_export_only_shareable_without_local_paths(self):
        rec = self.record()
        run("note", "private note")
        exp = self.tmp / "e.jsonl"
        run("export", "--out", str(exp))
        self.assertEqual(exp.read_text(), "")
        run("share", rec["id"])
        run("export", "--out", str(exp))
        lines = [json.loads(l) for l in exp.read_text().splitlines()]
        self.assertEqual([l["id"] for l in lines], [rec["id"]])
        text = exp.read_text()
        self.assertNotIn(str(self.tmp), text)
        self.assertNotIn("host", lines[0]["environment"])

    def test_exec_records_command_and_status(self):
        rc, out = run("exec", "--kind", "plot-pdfs", "--", sys.executable, "-c", "print('hello'); raise SystemExit(3)")
        self.assertEqual(rc, 3)
        rid = out.strip().split()[-1]
        data = json.loads(run("show", rid)[1])
        self.assertEqual((data["status"], data["exit_code"]), ("failed", 3))
        self.assertIn("hello", data["stdout"])

    def test_exec_records_an_active_command_by_name(self):
        tool = str(ROOT / "bin" / "active-check-env")
        rc, out = run("exec", "--kind", "check", "--", tool, "--prefix")
        data = json.loads(run("show", out.strip().split()[-1])[1])
        self.assertEqual(data["command"], ["active-check-env", "--prefix"])     # not this install's path


if __name__ == "__main__":
    unittest.main()
