"""Run folders (src/container/): templates, `active-run new`, the checks, the runner and the record."""
import io
import json
import os
import shutil
import stat
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "src" / d) for d in ("container", "core")]
import check_runfolder as chk  # noqa: E402
import memory  # noqa: E402
import run_container as rc  # noqa: E402
import runfolder  # noqa: E402

FAKE_RUNTIME = """#!/bin/bash
# stands in for apptainer: goes to --pwd and writes ePump's two tables
while [ $# -gt 0 ]; do case "$1" in --pwd) cd "$2"; shift 2;; *) shift;; esac; done
printf 'dataset\\tnpoints\\tincluded\\tweight\\told_chi2\\tnew_chi2\\n' > epump_chi2.tsv
printf 'data/ggHiggsXsec\\t1\\tY\\t1.0e+00\\t2.0e+00\\t1.5e+00\\n' >> epump_chi2.tsv
printf 'dataset\\tpoint\\tdata\\tdata_total_error\\told_theory\\told_pdf_error\\tnew_theory\\tnew_pdf_error\\n' > epump_observables.tsv
echo "fake RunAnalysis done"
"""


def quiet(f, *a, **k):
    with redirect_stdout(io.StringIO()) as out:
        r = f(*a, **k)
    return r, out.getvalue()


class RunFolderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.proj = self.tmp / "proj"
        self.proj.mkdir()
        os.environ["ACTIVE_HOME"] = str(self.tmp / "home")            # never the user's ~/.active
        os.environ["ACTIVE_MEMORY_DIR"] = str(self.tmp / "memory")
        os.environ["ACTIVE_PROJECT_DIR"] = str(self.proj)
        os.environ.pop("EPUMP_SIF", None)

    def tearDown(self):
        while memory._OPEN:
            memory._OPEN.pop().close()
        for k in ("ACTIVE_MEMORY_DIR", "ACTIVE_HOME", "ACTIVE_PROJECT_DIR", "EPUMP_SIF"):
            os.environ.pop(k, None)
        shutil.rmtree(self.tmp)

    def new(self, template="epump/update", name="run", sets=()):
        return Path(runfolder.new(template, str(self.proj / name), sets))

    def errors(self, folder, files="all"):
        return chk.check_folder(str(folder), files)[0]

    # ------------------------------------------------------------------ templates and new

    def test_every_template_passes_its_check(self):
        names = runfolder.templates()
        self.assertEqual(sorted(names), ["dragonwell/chi2scan", "dragonwell/errorset", "dragonwell/errorset-dta", "dragonwell/fit",
                                         "dragonwell/program", "epump/alphas", "epump/pdf-update", "epump/update"])
        for name, title in names.items():
            self.assertTrue(title, name)                           # TEMPLATE.md has a title
            e, w, notes = chk.check_folder(str(ROOT / "templates" / name), "folder")
            if name == "dragonwell/program":                       # filled by active-dw-programs new
                with self.assertRaises(runfolder.UsageError) as c:
                    self.new(name, "prog")
                self.assertIn("active-dw-programs new", str(c.exception))
                continue
            if name in runfolder.FROM_RUN:                         # completed from a finished run: it says how
                self.assertTrue(e and all("--from-fit" in x or "--from-errorset" in x for x in e), (name, e))
                continue
            self.assertEqual(e, [], name)
            self.assertTrue(notes, name)

    def test_new_copies_and_sets(self):
        f = self.new("dragonwell/chi2scan", "scan", ["TIME=08:00:00", "ARGS=1 10 --norm fit", "CPUS=32",
                                                      "Config.yml:Algorithm.LFit=5", "Config.yml:PDFInput.PDFInput=pq125a"])
        self.assertFalse((f / "TEMPLATE.md").exists())
        self.assertEqual(json.loads((f / "template.json").read_text())["template"], "dragonwell/chi2scan")
        card = rc.read_card(str(f / "run.in"))
        self.assertEqual((card["TIME"], card["ARGS"]), ("08:00:00", "1 10 --norm fit"))
        self.assertIn("CPUS    = 32   # nDISThread", (f / "run.in").read_text())   # its comment kept
        cfg = chk.yaml_subset(str(f / "Config.yml"))
        self.assertEqual((cfg["Algorithm"]["LFit"], cfg["Algorithm"]["Name"]), ("5", "Migrad"))
        self.assertIn("Evolution: Hoppet #Hoppet/APFEL/APFELxx", (f / "Config.yml").read_text())   # comments kept

    def test_chi2scan_dta_per_member(self):
        f = self.new("dragonwell/chi2scan", "scan_dta", ["ARGS=1 2 --norm fixed"])
        e, w, notes = chk.check_folder(str(f), "folder")
        self.assertEqual(e, [])
        self.assertIn("one <set>.NN.dta per member (--no-dta to leave them out)", "\n".join(notes))
        runfolder.apply_set(str(f), "ARGS=1 2 --norm fixed --no-dta")
        e, w, notes = chk.check_folder(str(f), "folder")
        self.assertEqual(e, [])
        self.assertNotIn(".dta per member", "\n".join(notes))

    def test_new_refuses(self):
        self.new()
        with self.assertRaises(runfolder.UsageError):
            self.new()                                             # one folder is one run
        with self.assertRaises(runfolder.UsageError):
            self.new("nope/none", "x")
        for bad in ("Config.yml:Algorithm.Nope=1", "PROGRAM2=x", "BIND=/x", "noequals"):
            with self.assertRaises(runfolder.UsageError):
                self.new("dragonwell/fit", "bad", [bad])
            self.assertFalse((self.proj / "bad").exists())         # nothing half-made is left

    # ------------------------------------------------------------------ ePump checks

    def epump(self, epump_in=None, job=None):
        f = self.new()
        if epump_in is not None:
            (f / "epump.in").write_text(epump_in)
        if job is not None:
            (f / "job.txt").write_text(job)
        return f

    HEAD = "+++ N  N  T  D  Y  T\n  28  %d  %s  N  N  100.0\n+++ files\n"

    def test_epump_refusals(self):
        os.environ["EPUMP_SIF"] = str(self.tmp / "missing.sif")
        cases = {
            "N(Data Sets) = 2 but 1 dataset": (self.HEAD % (2, "N") + "data/ggHiggsXsec 1 Y 1 1.0\n", None),
            "data/nothere.theory not found": (self.HEAD % (1, "N") + "data/nothere 1 Y 1 1.0\n", None),
            "Data? = N is not supported": (self.HEAD % (1, "N") + "data/ggHiggsXsec 1 N 1 1.0\n", None),
            "PDFtype must be one of": (self.HEAD % (1, "c") + "data/ggHiggsXsec 1 Y 1 1.0\n", None),
            "needs the '+++ PDFname PDFout' block": (self.HEAD % (1, "C") + "data/ggHiggsXsec 1 Y 1 1.0\n", None),
            "unknown directive": (None, "EPUMP_IN epump\nRESULT epump\n"),
            "is not in the .in files": (None, "EPUMP_IN epump\nLMSCAN_DRAWLIST ggH\n"),
            "needs CTEQ .pds PDFs": (None, "EPUMP_IN epump\nL2_SENSITIVITY 0 100 1\n"),
            "needs ALPHAS_IN": (None, "EPUMP_IN epump\nALPHAS_CORRELATION data/ggHiggsXsec 0 x\n"),
            "image not found": (None, None),
        }
        for want, (ein, job) in cases.items():
            f = self.epump(ein, job)
            e = self.errors(f)
            self.assertTrue(any(want in x for x in e), (want, e))
            shutil.rmtree(f)

    def test_epump_pdf_members_path_limit_and_outpdfs(self):
        f = self.epump(self.HEAD % (1, "C") + "data/ggHiggsXsec 1 Y 1 1.0\n+++ PDFname PDFout\npdf/CT outPDFs/new\n")
        (f / "pdf").mkdir()
        for k in range(56):                                        # one member short of 2*28+1
            (f / "pdf" / ("CT.%02d.pds" % k)).write_text("x")
        e = self.errors(f, "folder")
        self.assertTrue(any("1 missing (first: .56.pds)" in x for x in e), e)
        self.assertTrue(any("outPDFs/, must exist" in x for x in e), e)
        (f / "pdf" / "CT.56.pds").write_text("x")
        (f / "outPDFs").mkdir()
        self.assertEqual(self.errors(f, "folder"), [])
        long = "data/" + "x" * 80
        (f / "epump.in").write_text(self.HEAD % (1, "N") + "%s 1 Y 1 1.0\n" % long)
        self.assertTrue(any("79-character limit" in x for x in self.errors(f, "none")))

    def test_pdf_through_a_bind(self):
        pdfs = self.tmp / "sets" / "CT18"
        pdfs.mkdir(parents=True)
        for k in range(57):
            (pdfs / ("CT18.%02d.pds" % k)).write_text("x")
        f = self.epump(self.HEAD % (1, "C") + "data/ggHiggsXsec 1 Y 1 1.0\n+++ PDFname PDFout\n/pdf/CT18 none\n")
        with open(f / "run.in", "a") as g:
            g.write("BIND = %s:/pdf\n" % pdfs)
        self.assertEqual(self.errors(f, "folder"), [])            # /pdf is outside the folder: checked where it runs
        os.environ["EPUMP_SIF"] = str(self.tmp / "fake.sif")
        (self.tmp / "fake.sif").write_text("x")
        self.assertEqual(self.errors(f, "all"), [])
        (pdfs / "CT18.30.pds").unlink()
        self.assertTrue(any("1 missing (first: .30.pds)" in x for x in self.errors(f, "all")))

    def test_example_templates_need_the_examples(self):
        f = self.new("epump/alphas", "ct18")
        os.environ["EPUMP_SIF"] = str(self.tmp / "fake.sif")
        (self.tmp / "fake.sif").write_text("x")
        e = self.errors(f, "all")
        self.assertTrue(any("EPUMP_EXAMPLES" in x for x in e), e)            # unset: said, not crashed
        os.environ["EPUMP_EXAMPLES"] = str(self.tmp)                         # set, but without the data
        e = self.errors(f, "all")
        self.assertTrue(any("/ex/tabsCT18Am248_1164/E248.theory not found" in x for x in e), e)
        self.assertTrue(any("i2TAn3m248.00.pds to .56.pds; 57 missing" in x for x in e), e)
        os.environ.pop("EPUMP_EXAMPLES")

    # ------------------------------------------------------------------ DragonWell checks

    def test_dragonwell_reads_the_templates(self):
        dl = chk.yaml_subset(str(ROOT / "templates/dragonwell/fit/DataList.yml"))
        self.assertEqual(len(dl["DataInformation"]), 48)
        self.assertEqual(dl["DataInformation"]["LHCb7ZWrap"]["ApplGrid"], ["245_1.root", "245_2.root", "245_3.root"])
        _, _, notes = chk.check_folder(str(ROOT / "templates/dragonwell/chi2scan"), "folder")
        self.assertIn("members 1-288 of the LHAPDF set pq125a, normalization file (pq125a_N71.txt)", notes[1])
        self.assertEqual(notes[0], "Resources: SLURM job, 70 CPUs, 64G memory, time limit 04:00:00 (4 h): the job is stopped at that limit")
        self.assertEqual(chk.duration("48:00:00"), "2 days")
        self.assertEqual(chk.duration("1-12:00:00"), "36 h")

    def test_dragonwell_refusals(self):
        cases = {
            "first <= last": ("run.in", "1 288 --norm-file", "9 3 --norm-file"),
            "--norm file needs --norm-file": ("run.in", "1 288 --norm-file pq125a_N71.txt", "1 288 --norm file"),
            "--norm must be fixed, file or fit": ("run.in", "--norm-file pq125a_N71.txt", "--norm best"),
            "needs PDFInputType: LHAPDF": ("Config.yml", "PDFInputType: LHAPDF", "PDFInputType: None"),
            "is not bound": ("run.in", "BIND    = /mnt/research/CT25NLO/software/DragonWell_v1.0.2.e/src/Input\n", ""),
            "form 999 is not one of": ("Parameters.yml", "[gluon, 406,", "[gluon, 999,"),
            "parameter id(s) 99, not in the Parameter list": ("Parameters.yml", "[gluon, 406, [  1,", "[gluon, 406, [ 99,"),
            "CentralValue must list the flavors": ("Parameters.yml", "- parameter: [dv,    0.", "- parameter: [uv,    0."),
            "DataID 245 used by": ("DataList.yml", "DataID: 246", "DataID: 245"),
            "LHAPDF_PDF_DIR": ("run.in", "ENV     = LHAPDF_PDF_DIR=", "# "),
        }
        for want, (fname, old, new) in cases.items():
            f = self.new("dragonwell/chi2scan", "dw")
            text = (f / fname).read_text()
            self.assertIn(old, text, want)
            (f / fname).write_text(text.replace(old, new, 1))
            e = self.errors(f, "folder")
            self.assertTrue(any(want in x for x in e), (want, e))
            shutil.rmtree(f)

    def test_dragonwell_parametrization(self):
        """The forms are read and printed; a start outside [low, high] is only a warning (Minuit2 ignores limits)."""
        f = self.new("dragonwell/fit", "dw")
        errors, warnings, notes = chk.check_folder(str(f), "folder")
        self.assertEqual(errors, [])
        self.assertIn("  parametrization: IFun 1, dv 310, uv 705, gluon 406, dmu 205, dpu 204, str 3319", notes)
        text = (f / "Parameters.yml").read_text()
        (f / "Parameters.yml").write_text(text.replace("0.53101,  0.05,   0.0,   1.0", "0.53101,  0.05,   0.6,   1.0"))
        errors, warnings, _ = chk.check_folder(str(f), "folder")
        self.assertEqual(errors, [])
        self.assertTrue(any("start outside [low, high] for A1glu" in w for w in warnings), warnings)
        self.assertEqual(len(chk.GFUNS_FORMS), 29)                 # the cases of gfuns.C, v1.0.3.e-beta.6
        self.assertEqual(set(chk.FORM_SINCE), {1406})
        run_in = (f / "run.in").read_text()
        (f / "run.in").write_text(run_in.replace("CPUS    = 70", "CPUS    = 64"))
        _, warnings, notes = chk.check_folder(str(f), "folder")
        self.assertTrue(any("runs 70 threads at the same time" in w and "set CPUS = 70" in w for w in warnings), warnings)
        self.assertIn("time limit 48:00:00 (2 days)", notes[0])

    def test_dragonwell_form_1406_needs_beta6(self):
        f = self.new("dragonwell/fit", "dw1406")
        text = (f / "Parameters.yml").read_text()
        (f / "Parameters.yml").write_text(text.replace("[gluon, 406, [  1,  2,  3,  4,  0,  0,", "[gluon,1406, [  1,  2,  3,  4,  0,  6,"))
        sif = "/x/dragonwell_v%s.sif"
        runfolder.set_card(str(f / "run.in"), "SIF", sif % "1.0.3.e-beta.5")
        errors = chk.check_folder(str(f), "none")[0]
        self.assertTrue(any("form 1406 is in DragonWell v1.0.3.e-beta.6 and newer images only" in e for e in errors), errors)
        runfolder.set_card(str(f / "run.in"), "SIF", sif % "1.0.3.e-beta.6")
        errors = chk.check_folder(str(f), "none")[0]
        self.assertFalse(any("1406" in e for e in errors), errors)

    # ------------------------------------------------------------------ the runner

    def test_script_binds_env_and_docker(self):
        f = self.new("dragonwell/chi2scan", "dw")
        card = rc.read_card(str(f / "run.in"))
        sh = rc.script(card)
        self.assertIn('--bind "%s:%s"' % (os.path.realpath(f), f), sh)
        self.assertIn("export APPTAINERENV_LHAPDF_PDF_DIR=", sh)
        self.assertIn("#SBATCH --cpus-per-task=70", sh)
        self.assertTrue(sh.rstrip().endswith("PDFChi2Scan 1 288 --norm-file pq125a_N71.txt"))
        card["SIF"], card["BIND"] = "epump:2.0", [str(self.tmp) + ":/data"]
        sh = rc.script(card)
        self.assertIn('-v "%s:/data"' % os.path.realpath(self.tmp), sh)
        self.assertIn('-e "LHAPDF_PDF_DIR=', sh)
        self.assertEqual(rc.to_host("/data/x/y", card), os.path.realpath(self.tmp) + "/x/y")
        self.assertIsNone(rc.to_host("/elsewhere/z", card))
        with self.assertRaises(rc.CardError):
            card["BIND"] = ["/x:relative"]
            rc.binds(card)

    def test_card_errors(self):
        f = self.new()
        (f / "run.in").write_text("PROGRAM = RunAnalysis\nSIF = x.sif\nSLRUM = True\n")
        with self.assertRaises(rc.CardError):
            rc.read_card(str(f / "run.in"))
        (f / "run.in").write_text("PROGRAM = RunAnalysis\n")
        with self.assertRaises(rc.CardError):
            rc.read_card(str(f / "run.in"))

    def test_local_run_is_checked_recorded_and_logged(self):
        bindir = self.tmp / "bin"
        bindir.mkdir()
        fake = bindir / "apptainer"
        fake.write_text(FAKE_RUNTIME)
        fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
        (self.tmp / "epump.sif").write_text("not an image")
        f = self.new("epump/update", "ggH", ["SIF=%s" % (self.tmp / "epump.sif")])
        path = os.environ["PATH"]
        os.environ["PATH"] = "%s:%s" % (bindir, path)
        try:
            code, out = quiet(runfolder.cmd_run, str(f), False)
            code2, _ = quiet(runfolder.cmd_run, str(f), False)    # a rerun: same inputs, same manifest
        finally:
            os.environ["PATH"] = path
        self.assertEqual((code, code2), (0, 0), out)
        self.assertIn("fake RunAnalysis done", (f / "run.log").read_text())
        man = json.loads((f / "manifest.json").read_text())
        self.assertEqual(sorted(man["inputs"]), ["data/ggHiggsXsec.data", "data/ggHiggsXsec.theory", "epump.in",
                                                 "job.txt", "run.in", "template.json"])
        self.assertEqual(man["image_sha256"], memory.sha256_file(str(self.tmp / "epump.sif")))
        rid = [l.split()[-1] for l in out.splitlines() if l.startswith("[memory]")][0]
        rec = json.loads(next((self.tmp / "memory").rglob(rid + ".json")).read_text())
        self.assertEqual((rec["kind"], rec["program"], rec["template"]), ("epump-run", "RunAnalysis", "epump/update"))
        self.assertIn({"dataset": "ggHiggsXsec", "quantity": "new_chi2", "point": None, "value": 1.5}, rec["metrics"])
        self.assertTrue({o["path"] for o in rec["outputs"]} >= {"ggH/epump_chi2.tsv", "ggH/run.log"})
        entry = next((self.proj / "active_worklog").glob("*_epump-run_ggH"))
        self.assertEqual(sorted(p.name for p in (entry / "runcard").iterdir()),
                         ["epump.in", "job.txt", "run.in", "template.json"])
        self.assertIn("    active-run run %s\n" % f, (entry / "command.txt").read_text())

    def test_refused_run_runs_nothing(self):
        f = self.epump(self.HEAD % (2, "N") + "data/ggHiggsXsec 1 Y 1 1.0\n")
        os.environ["EPUMP_SIF"] = str(self.tmp / "x.sif")
        code, out = quiet(runfolder.cmd_run, str(f), False)
        self.assertEqual(code, 2)
        self.assertIn("N(Data Sets) = 2 but 1", out)
        self.assertFalse((f / "run.sh").exists())
        self.assertFalse((self.proj / "active_worklog").exists())


if __name__ == "__main__":
    unittest.main()
