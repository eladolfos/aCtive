"""The work log (src/core/worklog.py) written by memory.record_run, in a temporary project."""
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
import worklog  # noqa: E402


class WorklogTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.proj = self.tmp / "proj"
        (self.proj / "res").mkdir(parents=True)
        os.environ["ACTIVE_HOME"] = str(self.tmp / "home")            # never the user's ~/.active
        os.environ["ACTIVE_MEMORY_DIR"] = str(self.tmp / "memory")
        os.environ["ACTIVE_PROJECT_DIR"] = str(self.proj)
        self.card = self.proj / "opt.in"
        self.card.write_text("N_EV_PAIRS = 28\n")
        (self.proj / "res" / "table.tsv").write_text("a\tb\n1\t2\n")
        (self.proj / "res" / "fig.png").write_bytes(b"png")
        (self.proj / "res" / "figure_data").mkdir()
        (self.proj / "res" / "figure_data" / "fig.data.json").write_text('{"schema": "active-figure-data/1"}\n')
        (self.proj / "res" / "run_x.log").write_text("ePump said hello\n")
        (self.proj / "res" / "manifest.json").write_text("{}\n")
        (self.proj / "res" / "big.pds").write_text("x")

    def tearDown(self):
        while memory._OPEN:
            memory._OPEN.pop().close()
        for k in ("ACTIVE_MEMORY_DIR", "ACTIVE_HOME", "ACTIVE_PROJECT_DIR"):
            os.environ.pop(k, None)
        shutil.rmtree(self.tmp)

    def record(self, status="ok"):
        out = self.proj / "res"
        outputs = [memory.file_entry("result", str(out / n)) for n in ("table.tsv", "fig.png", "big.pds")]
        with redirect_stdout(io.StringIO()):
            return memory.record_run("epump-optimize", status, [memory.file_entry("optimize_in", str(self.card))], outputs,
                                     [], {"where": "hpcc", "host": "hpcc.msu.edu", "image": "epump_v2.0.1.sif"},
                                     ["run_optimize_C.py", "opt.in"], None, 1.5, analysis="opt", output_dir=str(out),
                                     stdout="console line\n")

    def test_how_to_run_it_again(self):
        cwd = os.getcwd()
        os.chdir(self.proj)
        try:
            with redirect_stdout(io.StringIO()):
                rec = memory.record_run("epump-optimize", "ok", [memory.file_entry("optimize_in", str(self.card))], [],
                                        [], {"where": "hpcc", "host": "hpcc.msu.edu", "dev_node": "dev-amd20",
                                             "remote_dir": "/mnt/home/u/active_runs/proj-1/opt",
                                             "remote_command": "python3 run_optimize_C.py /m/opt.in"},
                                        ["hpcc_epump.py", "run", "opt.in"], None, 1.0, analysis="opt")
        finally:
            os.chdir(cwd)
        self.assertEqual(rec["cwd"], ".")
        text = (Path(rec["worklog"]) / "command.txt").read_text()
        self.assertIn("    cd %s\n    active-hpcc run opt.in\n" % self.proj, text)
        self.assertIn("    python3 <aCtive folder>/src/epump/hpcc_epump.py run opt.in\n", text)
        self.assertIn("    ssh hpcc.msu.edu\n    ssh dev-amd20\n    cd /mnt/home/u/active_runs/proj-1/opt\n"
                      "    python3 run_optimize_C.py /m/opt.in\n", text)
        self.assertIn("copy it beside opt.in", text)
        lines = worklog.rerun_text({"command": ["active-l2", "l2.in"], "cwd": "sub"}, "/p")
        self.assertIn("    cd /p/sub", lines)
        self.assertIn("    python3 <aCtive folder>/src/epump/run_l2.py l2.in", lines)
        self.assertEqual(worklog.rerun_text({"command": ["run_l2.py", "l2.in"]}, "/p")[4], "    active-l2 l2.in")

    def test_entry(self):
        rec = self.record()
        entry = Path(rec["worklog"])
        self.assertEqual(entry.parent, self.proj / "active_worklog")
        self.assertRegex(entry.name, r"^\d{4}-\d\d-\d\d_\d{6}_epump-optimize_opt$")
        self.assertEqual((entry / "runcard" / "opt.in").read_text(), "N_EV_PAIRS = 28\n")
        self.assertEqual(sorted(p.name for p in (entry / "results").iterdir()), ["fig.data.json", "table.tsv"])
        log = (entry / "run.log").read_text()
        self.assertIn("==> run_x.log <==\nePump said hello", log)
        self.assertIn("==> console <==\nconsole line", log)
        self.assertTrue((entry / "manifest.json").is_file())
        cmd = (entry / "command.txt").read_text()
        self.assertIn("run id      : " + rec["id"], cmd)
        self.assertIn("image     : epump_v2.0.1.sif", cmd)
        self.assertEqual(json.loads((entry / "record.json").read_text())["id"], rec["id"])
        index = (self.proj / "active_worklog" / "index.tsv").read_text().splitlines()
        self.assertEqual(index[0].split("\t"), ["created", "run_id", "kind", "analysis", "status", "where", "project", "folder"])
        self.assertEqual(index[1].split("\t")[1:6] + index[1].split("\t")[7:], [rec["id"], "epump-optimize", "opt", "ok", "hpcc", entry.name])

    def test_every_execution_is_logged(self):
        first = self.record()
        again = self.record()                                   # identical results: one memory record, two log entries
        self.assertTrue(again["duplicate"])
        self.assertNotEqual(first["worklog"], again["worklog"])
        self.assertIn("memory record of identical results", (Path(again["worklog"]) / "command.txt").read_text())
        index = (self.proj / "active_worklog" / "index.tsv").read_text().splitlines()
        self.assertEqual([l.split("\t")[1] for l in index[1:]], [first["id"], first["id"]])

    def test_a_broken_worklog_never_changes_the_result(self):
        (self.proj / "active_worklog").write_text("not a folder")
        rec = self.record()
        self.assertIsNone(rec["worklog"])
        self.assertTrue(rec["id"])

    def test_no_project_no_entry(self):
        os.environ.pop("ACTIVE_PROJECT_DIR")
        self.assertIsNone(self.record()["worklog"])
        self.assertFalse((self.proj / "active_worklog").exists())


if __name__ == "__main__":
    unittest.main()
