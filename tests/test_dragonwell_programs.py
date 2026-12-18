"""DragonWell's catalog of programs (src/container/dragonwell_programs.py, active-dw-programs) and what reads it:
the checks of a run folder, EXIT_OK in run.sh, the memory kind and the run times."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src" / d) for d in ("container", "core", "epump")]
import check_runfolder as chk  # noqa: E402
import dragonwell_programs as dp  # noqa: E402
import memory  # noqa: E402
import run_container as rc  # noqa: E402
import runfolder  # noqa: E402
import runtimes  # noqa: E402

CATALOG = {"schema": 1, "programs": [
    {"name": "ConvertCTfitinp", "since": "1.0.2.e",
     "summary": "Parameters.yml from an input of the CTEQ Fortran fitting code (.inp or .new)",
     "keywords": ["convert", "fortran", "inp", "new", "parameters.yml"],
     "usage": "ConvertCTfitinp <fit input> <output Parameters.yml>",
     "arguments": [{"name": "fit input", "kind": "input"}, {"name": "output Parameters.yml", "kind": "output"}],
     "reads": [], "data": False, "outputs": ["Parameters.yml"], "exit_ok": [0, 1],
     "resources": {"slurm": True, "cpus": 1, "mem": "2G", "time": "00:05:00"},
     "doc": "docs/ConvertCTfitinp.md", "after": ["N71 is always 1.0: copy it from section ++ 5"]},
    {"name": "NewTool", "since": "1.0.3.e-beta.9", "summary": "a program of a future image", "keywords": ["future"],
     "usage": "NewTool", "arguments": [], "reads": ["Config.yml"], "data": True, "outputs": [], "exit_ok": [1],
     "resources": {"slurm": True, "cpus": 8, "mem": "16G", "time": "02:00:00"}, "doc": "", "after": []},
    {"name": "PDFFit_Minuit2", "since": "1.0.2.e", "summary": "Global PDF fit", "keywords": ["fit"],
     "usage": "PDFFit_Minuit2", "arguments": [], "reads": ["Config.yml"], "data": True, "outputs": [],
     "exit_ok": [1], "resources": {"slurm": True, "cpus": 70, "mem": "64G", "time": "48:00:00"}, "doc": "README.md",
     "after": []}]}
SIF = "/mnt/research/CT25NLO/software/DragonWell_v1.0.2.e/src/dragonwell_v%s.sif"


def image(version):
    return {"version": version, "date": "2026-12-18", "sif": "dragonwell_v%s.sif" % version, "sha256": "0" * 64,
            "changes": "x"}


class ProgramTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.keys = ("ACTIVE_HOME", "ACTIVE_MEMORY_DIR", "ACTIVE_PROJECT_DIR", "ACTIVE_DW_PROGRAMS", "ACTIVE_DW_DOCS",
                     "ACTIVE_DW_IMAGES")
        self.saved = {k: os.environ.get(k) for k in self.keys}
        os.environ["ACTIVE_HOME"] = str(self.tmp / "home")                 # never the user's ~/.active
        os.environ["ACTIVE_MEMORY_DIR"] = str(self.tmp / "memory")
        self.proj = self.tmp / "proj"
        self.proj.mkdir()
        os.environ["ACTIVE_PROJECT_DIR"] = str(self.proj)
        self.catalog = self.tmp / "PROGRAMS.json"
        self.catalog.write_text(json.dumps(CATALOG))
        os.environ["ACTIVE_DW_PROGRAMS"] = str(self.catalog)
        docs = self.tmp / "dw" / "docs"
        docs.mkdir(parents=True)
        (docs / "ConvertCTfitinp.md").write_text("# ConvertCTfitinp\nFix N71 by hand.\n")
        os.environ["ACTIVE_DW_DOCS"] = str(self.tmp / "dw")
        index = self.tmp / "src" / "IMAGES.json"
        index.parent.mkdir()
        index.write_text(json.dumps({"images": [image("1.0.2.e"), image("1.0.3.e-beta.5")]}))
        os.environ["ACTIVE_DW_IMAGES"] = str(index)
        self.inp = self.tmp / "ppb16c.new"
        self.inp.write_text("++ 6: 2 -4 15 2\n")

    def tearDown(self):
        while memory._OPEN:
            memory._OPEN.pop().close()
        for k, v in self.saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.tmp)

    def cmd(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = dp.main(list(argv))
        return code, out.getvalue()

    def test_list_find_show_doc(self):
        code, out = self.cmd("list")
        self.assertEqual(code, 0)
        self.assertIn("ConvertCTfitinp", out)
        self.assertNotIn("NewTool", out)                         # not in the image in use (beta.5)
        self.assertIn("1 more in newer images", out)
        self.assertIn("needs image v1.0.3.e-beta.9", self.cmd("list", "--all")[1])
        code, out = self.cmd("find", "convertir", "un", ".inp", "de", "fortran")
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines()[1].split()[0], "ConvertCTfitinp")
        self.assertEqual(self.cmd("find", "nothing-like-it")[0], 1)
        code, out = self.cmd("show", "convertctfitinp")         # any case
        self.assertIn("usage     : ConvertCTfitinp <fit input> <output Parameters.yml>", out)
        self.assertIn("normal end: exit code 0 or 1", out)
        self.assertIn("after     : N71", out)
        self.assertIn("active-dw-programs new ConvertCTfitinp", out)
        self.assertIn("template dragonwell/fit", self.cmd("show", "PDFFit_Minuit2")[1])
        self.assertEqual(self.cmd("doc", "ConvertCTfitinp"), (0, "# ConvertCTfitinp\nFix N71 by hand.\n"))
        code, out = self.cmd("doc", "NewTool")
        self.assertEqual(code, 2)
        self.assertIn("no guide", out)
        self.assertIn("not in DragonWell's catalog", self.cmd("show", "Nope")[1])

    def test_no_catalog(self):
        os.environ.pop("ACTIVE_DW_PROGRAMS")
        code, out = self.cmd("list")                             # no HPCC configuration in the temporary home
        self.assertEqual(code, 2)
        self.assertIn("no catalog of DragonWell programs", out)
        self.assertEqual(chk.program_catalog(), {})

    def test_new_and_check(self):
        folder = self.proj / "conv"
        code, out = self.cmd("new", "ConvertCTfitinp", str(folder), "--args", "ppb16c.new Parameters.yml",
                             "--input", str(self.inp))
        self.assertEqual(code, 0, out)
        card = rc.read_card(str(folder / "run.in"))
        self.assertEqual((card["PROGRAM"], card["ARGS"], card["EXIT_OK"]), ("ConvertCTfitinp", "ppb16c.new Parameters.yml",
                                                                             "0 1"))
        self.assertEqual((card["CPUS"], card["MEM"], card["TIME"], card["SLURM"]), ("1", "2G", "00:05:00", True))
        self.assertTrue(card["SIF"].endswith("/dragonwell_v1.0.3.e-beta.5.sif"), card["SIF"])
        self.assertEqual(card["BIND"], [])                       # data: false
        self.assertTrue((folder / "ppb16c.new").is_file())
        self.assertEqual(json.loads((folder / "template.json").read_text())["program"], "ConvertCTfitinp")
        self.assertIn("DragonWell ConvertCTfitinp: Parameters.yml from", out)
        self.assertIn("fit input = ppb16c.new; output Parameters.yml = Parameters.yml", out)
        self.assertIn("After the run, check: N71", out)
        self.assertIn('|| { code=$?; case " 0 1 "', rc.script(card))
        self.assertEqual(runfolder.kind_of("ConvertCTfitinp"), "dragonwell-convertctfitinp")
        self.assertEqual(runfolder.kind_of("Unknown"), "container-run")
        (folder / "Parameters.yml").write_text("x\n")            # the output exists: a warning
        self.assertTrue(any("overwrites it" in w for w in chk.check_folder(str(folder), "folder")[1]))
        (folder / "ppb16c.new").unlink()                         # the input is missing: an error
        self.assertTrue(any("ppb16c.new not found" in e for e in chk.check_folder(str(folder), "folder")[0]))
        runfolder.set_card(str(folder / "run.in"), "ARGS", "ppb16c.new")
        self.assertTrue(any("needs 2 argument(s)" in e for e in chk.check_folder(str(folder), "none")[0]))

    def test_new_refusals(self):
        code, out = self.cmd("new", "PDFFit_Minuit2", str(self.proj / "f"))
        self.assertEqual(code, 2)
        self.assertIn("active-run new dragonwell/fit", out)
        code, out = self.cmd("new", "NewTool", str(self.proj / "t"))     # the image in use is too old
        self.assertEqual(code, 2)
        self.assertIn("has no NewTool (v1.0.3.e-beta.9 and newer)", out)
        self.assertFalse((self.proj / "t").exists())               # nothing half-made is left
        code, out = self.cmd("new", "ConvertCTfitinp", str(self.proj / "c"), "--input", str(self.tmp / "none"))
        self.assertIn("--input", out)
        self.assertFalse((self.proj / "c").exists())
        code, out = self.cmd("new", "ConvertCTfitinp", str(self.proj / "c"), "--set", "NOPE=1")
        self.assertEqual(code, 2)
        self.assertFalse((self.proj / "c").exists())

    def test_data_program_binds_and_image_check(self):
        index = Path(os.environ["ACTIVE_DW_IMAGES"])
        index.write_text(json.dumps({"images": [image("1.0.3.e-beta.9")]}))
        folder = self.proj / "tool"
        code, out = self.cmd("new", "NewTool", str(folder))
        self.assertEqual(code, 1, out)                           # Config.yml is missing: the check says so
        self.assertIn("Config.yml not found in the run folder (NewTool reads it)", out)
        card = rc.read_card(str(folder / "run.in"))
        self.assertEqual(card["BIND"], [b for b in dp.DATA_BINDS])
        self.assertEqual(card["ENV"], [dp.DATA_ENV])
        runfolder.set_card(str(folder / "run.in"), "SIF", SIF % "1.0.3.e-beta.5")
        self.assertTrue(any("NewTool is in DragonWell v1.0.3.e-beta.9 and newer images only" in e
                            for e in chk.check_folder(str(folder), "none")[0]))

    def test_exit_ok_in_run_sh(self):
        folder = self.tmp / "exit"
        folder.mkdir()
        (folder / "run.in").write_text('PROGRAM = sh\nARGS = -c "exit 1"\nSIF = alpine\nEXIT_OK = 0, 1\n')
        card = rc.read_card(str(folder / "run.in"))
        self.assertEqual(card["EXIT_OK"], "0 1")
        script = rc.script(card)
        body = script.split('"alpine" \\\n')[1]                # the program's line only, without docker
        self.assertEqual(subprocess.run(["bash", "-c", "set -e\n" + body]).returncode, 0)
        card["EXIT_OK"] = "0"
        self.assertNotIn("EXIT_OK", rc.script(card))
        bad = folder / "bad.in"
        for value in ("x", "300", ""):
            bad.write_text("PROGRAM = a\nSIF = b\nEXIT_OK = %s\n" % value)
            if value:
                with self.assertRaises(rc.CardError):
                    rc.read_card(str(bad))

    def test_runtimes_know_catalog_programs(self):
        row = {"state": "FAILED", "exit_code": "1:0", "program": "NewTool"}
        self.assertTrue(runtimes.finished(row))
        self.assertFalse(runtimes.finished(dict(row, program="Other")))
        self.assertTrue(runtimes.finished(dict(row, program="PDFEVSet")))


if __name__ == "__main__":
    unittest.main()
