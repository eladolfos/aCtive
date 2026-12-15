"""DragonWell error sets (src/container/dragonwell_errorset.py) and the runner's AFTER and COPY. Nothing reaches HPCC:
the fit's outputs and PDFEVSet's are written here as the programs write them."""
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
sys.path[:0] = [str(ROOT / "src" / d) for d in ("container", "core")]
import check_runfolder as chk  # noqa: E402
import dragonwell_errorset as es  # noqa: E402
import run_container as rc  # noqa: E402
import runfolder  # noqa: E402


def for_iterate(parameters):
    """ForIterate.yml as PDFFit_Minuit2 writes it: the step column holds the fit error, 0 for N71 and fixed ones."""
    def one(m):
        v = [x.strip() for x in m.group(2).split(",")]
        v[3] = "0.000e+00" if v[1] == "N71" or float(v[3]) == 0 else "1.234e-02"
        return m.group(1) + "[" + ", ".join(v) + "]"
    return re.sub(r"(- parameter: )\[(\s*\d+\s*,[^\]]*)\]", one, parameters)


class ErrorSetTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.proj = self.tmp / "proj"
        (self.proj / ".active").mkdir(parents=True)
        (self.proj / ".active" / "project.json").write_text('{"id": "abcdef1234", "name": "p"}')
        os.environ["ACTIVE_HOME"] = str(self.tmp / "home")
        os.environ["ACTIVE_MEMORY_DIR"] = str(self.tmp / "memory")
        os.environ["ACTIVE_PROJECT_DIR"] = str(self.proj)
        self.fit = self.proj / "fit"
        runfolder.new("dragonwell/fit", str(self.fit))

    def tearDown(self):
        for k in ("ACTIVE_HOME", "ACTIVE_MEMORY_DIR", "ACTIVE_PROJECT_DIR"):
            os.environ.pop(k, None)
        shutil.rmtree(self.tmp)

    def run_cmd(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = es.main([str(a) for a in argv])
        return code, out.getvalue()

    def finished_fit(self, last="0.05"):
        (self.fit / "ForIterate.yml").write_text(for_iterate((self.fit / "Parameters.yml").read_text()))
        (self.fit / "slurm_job.txt").write_text("4242\n")
        (self.fit / "run_4242.out").write_text("Initial Chi2 = 5000 Final Chi2 = 4000 Delta Chi2 = 1000\n"
                                               "Initial Chi2 = 4000 Final Chi2 = 3999 Delta Chi2 = %s\n" % last)

    def test_template_is_not_used_alone(self):
        with self.assertRaises(runfolder.UsageError) as e:
            runfolder.new("dragonwell/errorset", str(self.proj / "x"))
        self.assertIn("--from-fit", str(e.exception))
        code, out = self.run_cmd("new", self.proj / "es", "--from-fit", self.fit)
        self.assertEqual(code, 1)
        self.assertIn("has not been sent", out)
        self.assertFalse((self.proj / "es").exists())

    def test_from_a_finished_fit(self):
        self.finished_fit()
        code, out = self.run_cmd("new", self.proj / "es", "--from-fit", self.fit, "--set", "TIME=72:00:00")
        self.assertEqual(code, 0, out)
        self.assertIn("The fit converged: last Delta Chi2 = 0.05", out)
        self.assertIn("Hessian error set of 33 free parameters: 67 members", out)
        self.assertIn("time limit 72:00:00 (3 days)", out)
        f = self.proj / "es"
        for name in ("Config.yml", "DataList.yml", "ForIterate.yml"):
            self.assertEqual((f / name).read_text(), (self.fit / name).read_text(), name)
        card = rc.read_card(str(f / "run.in"))
        fcard = rc.read_card(str(self.fit / "run.in"))
        self.assertEqual(card["PROGRAM"], "PDFEVSet")
        for key in ("SIF", "BIND", "ENV", "CPUS", "MEM"):
            self.assertEqual(card[key], fcard[key], key)
        self.assertEqual((card["AFTER"], card["COPY"]), ("", []))
        self.assertEqual(self.run_cmd("new", f, "--from-fit", self.fit)[0], 1)          # one folder, one error set

    def test_not_converged_fit_is_said(self):
        self.finished_fit(last="3.5")
        code, out = self.run_cmd("new", self.proj / "es", "--from-fit", self.fit)
        self.assertIn("WARNING: the fit had not converged: its last Delta Chi2 = 3.5", out)

    def test_waits_for_a_running_fit(self):
        (self.fit / "slurm_job.txt").write_text("4242\n")
        code, out = self.run_cmd("new", self.proj / "es", "--from-fit", self.fit)
        self.assertEqual(code, 0, out)
        card = rc.read_card(str(self.proj / "es" / "run.in"))
        self.assertEqual((card["AFTER"], card["COPY"]), ("4242", ["../fit/ForIterate.yml"]))
        self.assertIn("ForIterate.yml is copied from ../fit/ForIterate.yml when the job starts (after job 4242)", out)
        sh = rc.script(card)
        self.assertIn('cp "%s" "%s"' % (self.fit / "ForIterate.yml", self.proj / "es" / "ForIterate.yml"), sh)
        self.assertLess(sh.index("cp "), sh.index("exec --cleanenv"))
        # without AFTER, a COPY whose source is missing is an error
        text = (self.proj / "es" / "run.in").read_text().replace("AFTER   = 4242\n", "")
        (self.proj / "es" / "run.in").write_text(text)
        self.assertTrue(any("COPY = ../fit/ForIterate.yml" in e for e in rc.generic_problems(
            rc.read_card(str(self.proj / "es" / "run.in")))))

    def test_after_only_waits_for_a_queued_job(self):
        (self.fit / "slurm_job.txt").write_text("4242\n")
        self.run_cmd("new", self.proj / "es", "--from-fit", self.fit)
        card = rc.read_card(str(self.proj / "es" / "run.in"))
        calls = []

        def fake_run(cmd, **kw):
            calls.append(cmd)
            out = "4242 R\n" if cmd[0] == "squeue" and state["queued"] else ("777\n" if cmd[0] == "sbatch" else "")
            return type("P", (), {"returncode": 0, "stdout": out})()
        old = (rc.subprocess.run, rc.problems)
        rc.subprocess.run, rc.problems = fake_run, lambda c, files="all": ([], [])
        try:
            for queued in (True, False):
                state = {"queued": queued}
                calls.clear()
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(rc.run(card), 0)
                sbatch = [c for c in calls if c[0] == "sbatch"][0]
                self.assertEqual("--dependency=afterany:4242" in sbatch, queued)
        finally:
            rc.subprocess.run, rc.problems = old

    def errorset(self, members=None):
        """An error set made from the finished fit; with members, PDFEVSet's newpdf.NN.yml/.pds written in it."""
        self.finished_fit()
        self.run_cmd("new", self.proj / "es", "--from-fit", self.fit)
        f = self.proj / "es"
        (f / "slurm_job.txt").write_text("5151\n")
        for i in range(members or 0):
            (f / ("newpdf.%02d.yml" % i)).write_text("m%d" % i)
            (f / ("newpdf.%02d.pds" % i)).write_text("p%d" % i)
        return f

    def test_dta_from_a_finished_error_set(self):
        f = self.errorset(67)
        with self.assertRaises(runfolder.UsageError):
            runfolder.new("dragonwell/errorset-dta", str(self.proj / "x"))           # not used alone
        code, out = self.run_cmd("dta", self.proj / "dta", "--from-errorset", f)
        self.assertEqual(code, 0, out)
        self.assertIn("67 members: newpdf.NN.yml and .pds copied", out)
        self.assertIn("one .dta per member of the error set newpdf: 67 members", out)
        d = self.proj / "dta"
        for name in ("Config.yml", "DataList.yml", "ForIterate.yml", "newpdf.00.yml", "newpdf.66.pds"):
            self.assertEqual((d / name).read_text(), (f / name).read_text(), name)
        card, ecard = rc.read_card(str(d / "run.in")), rc.read_card(str(f / "run.in"))
        self.assertEqual(card["PROGRAM"], "PDFEVSetOnlydta")
        self.assertTrue(card["SIF"].endswith("dragonwell_v1.0.3.e-beta.3.sif"))     # not the fit's image
        for key in ("BIND", "ENV", "CPUS", "MEM"):
            self.assertEqual(card[key], ecard[key], key)
        self.assertEqual((card["AFTER"], card["COPY"]), ("", []))

    def test_dta_refuses_an_unfinished_or_old_image(self):
        f = self.errorset(10)
        code, out = self.run_cmd("dta", self.proj / "dta", "--from-errorset", f)
        self.assertEqual(code, 1)
        self.assertIn("has 10 of 67 members", out)
        self.assertFalse((self.proj / "dta").exists())
        sif = "/x/dragonwell_v1.0.3.e-beta.1.sif"
        self.assertEqual(chk.image_version(sif), (1, 0, 3, 0, 1))
        self.assertLess(chk.image_version("/x/dragonwell_v1.0.3.e-beta.3.sif"), chk.image_version("/dragonwell_v1.0.3.e.sif"))
        for name in list(os.listdir(f)):
            if name.startswith("newpdf."):
                os.remove(os.path.join(f, name))
        for i in range(67):
            (f / ("newpdf.%02d.yml" % i)).write_text("m")
        code, out = self.run_cmd("dta", self.proj / "dta", "--from-errorset", f, "--set", "SIF=" + sif)
        self.assertEqual(code, 1)
        self.assertIn("PDFEVSetOnlydta is in DragonWell v1.0.3.e-beta.3 and newer images only", out)

    def test_dta_waits_for_a_running_error_set(self):
        f = self.errorset(0)
        code, out = self.run_cmd("dta", self.proj / "dta", "--from-errorset", f)
        self.assertEqual(code, 0, out)
        card = rc.read_card(str(self.proj / "dta" / "run.in"))
        self.assertEqual(card["AFTER"], "5151")
        self.assertEqual(len(card["COPY"]), 2 * 67)                                  # .yml and .pds of 67 members
        self.assertEqual(card["COPY"][:2], ["../es/newpdf.00.yml", "../es/newpdf.00.pds"])
        self.assertTrue((self.proj / "dta" / "ForIterate.yml").is_file())
        self.assertIn("waits for it (AFTER = 5151)", out)
        self.assertIn("67 members (copied from the error set when the job starts, after job 5151)", out)

    def test_dta_check(self):
        f = self.errorset(5)
        expected = es.expected_members
        es.expected_members = lambda e: 5
        try:
            self.run_cmd("dta", self.proj / "dta", "--from-errorset", f)
        finally:
            es.expected_members = expected
        d = self.proj / "dta"
        code, out = self.run_cmd("dta-check", d)
        self.assertIn("newpdf_dta_chi2.txt", out)
        self.assertEqual(code, 1)
        for i in range(5):
            (d / ("newpdf.%02d.dta" % i)).write_text("x")
        (d / "newpdf_dta_chi2.txt").write_text(
            "# member         chi2        Tier1        Tier2        Total     (Tier1 = chi2 - chi2 of member 0)\n"
            "       0    4942.4103       0.0000       0.0000       0.0000\n"
            "       1    4988.5552      46.1449      54.0037     100.1486\n"
            "       2    5019.6889      77.2786      22.7477     100.0263\n"
            "       3    4942.4103       0.0000       0.0000       0.0000\n"
            "       4    5100.0000     120.0000      30.0000     150.0000\n")
        code, out = self.run_cmd("dta-check", d)
        self.assertEqual(code, 1)
        self.assertIn("5 member(s) (newpdf.NN.yml), 5 .dta, 5 .pds", out)
        self.assertIn("Member 0 (central): chi2 = 4942.4103", out)
        self.assertIn("member(s) 3: Tier-1 + Tier-2 = 0, copies of the central member", out)
        self.assertIn("member(s) 4: Tier-1 + Tier-2 more than 5 % away from Tolerance 100", out)
        self.assertIn("Ready for the L2 sensitivity", out)

    def test_finish(self):
        self.finished_fit()
        self.run_cmd("new", self.proj / "es", "--from-fit", self.fit)
        f = self.proj / "es"
        code, out = self.run_cmd("finish", f)
        self.assertEqual(code, 1)
        self.assertIn("has not written the set yet", out)
        for i in range(60):                                      # a job stopped at its time limit
            (f / ("newpdf_%04d.dat" % i)).write_text("PdfType: x\n")
        (f / "newpdf.info").write_text("SetDesc: x\nNumMembers:    59\nErrorType: hessian\nErrorConfLevel: 90\n")
        log = ["2026-12-11 10:00:00  INFO| iter 1 dmeas = 0.5", "2026-12-11 11:00:00  INFO| iter 2 dmeas = 0.005",
               "Root must be bracketed for ZBRNT. Set = 0 fa = 1 fb = 2"]
        log += ["2026-12-11 12:00:00  INFO| EV set %d: distance = %s Tier1Chi2 = 99.9 Tier2Chi2 = 0.1 Delta Chi2 = %s"
                % (i, "0" if i == 7 else "1.2", "80.0" if i == 9 else "100.01") for i in range(1, 60)]
        log.append("2026-12-11 12:00:01  INFO| EV set 7: Tier1Chi2 = 99.9 Tier2Chi2 = 0.1 Delta Chi2 = 100.01")  # as DragonWell: a 2nd line
        (f / "run_5001.out").write_text("\n".join(log) + "\n")
        code, out = self.run_cmd("finish", f, "--name", "CT25test", "--conf-level", "68")
        self.assertEqual(code, 1)
        self.assertIn("60 member(s) of 67 expected (33 free parameters)", out)
        self.assertIn("only 60 of 67 members", out)
        self.assertIn("dmeas = 0.005 (below dmeasTol 0.008)", out)
        self.assertIn("member(s) 7 at distance 0: copies of the central member", out)
        self.assertIn("member(s) 9: Delta Chi2 more than 5 % away from Tolerance 100", out)
        info = (f / "CT25test" / "CT25test.info").read_text()
        self.assertIn("NumMembers: 60\n", info)
        self.assertIn("ErrorConfLevel: 68\n", info)
        self.assertTrue((f / "CT25test" / "CT25test_0059.dat").is_file())
        self.assertIn("NumMembers:    59", (f / "newpdf.info").read_text())        # DragonWell's file is kept
        rows = (f / "errorset_members.tsv").read_text().splitlines()
        self.assertEqual(rows[0], "member\teigenvector\tdirection\tdistance\ttier1_chi2\ttier2_chi2\tdelta_chi2")
        self.assertEqual(rows[7], "7\t4\t+\t0\t99.9\t0.1\t100.01")
        self.assertEqual(rows[8], "8\t4\t-\t1.2\t99.9\t0.1\t100.01")
        # the same outputs again give the same files
        first = (f / "errorset_members.tsv").read_bytes()
        self.run_cmd("finish", f, "--name", "CT25test", "--conf-level", "68")
        self.assertEqual((f / "errorset_members.tsv").read_bytes(), first)

    def test_finish_masses_from_config(self):
        """DragonWell writes MCharm 1.3 whatever the fit used; finish takes mc, mb, mt from Config.yml."""
        self.finished_fit()
        self.run_cmd("new", self.proj / "es", "--from-fit", self.fit)
        f = self.proj / "es"
        text = (f / "Config.yml").read_text()
        self.assertIn("  mc: 1.3\n", text)
        (f / "Config.yml").write_text(text.replace("  mc: 1.3\n", "  mc: 1.05\n"))
        for i in range(67):
            (f / ("newpdf_%04d.dat" % i)).write_text("PdfType: x\n")
        (f / "newpdf.info").write_text("NumMembers:    59\nErrorConfLevel: 90\nMCharm:   1.3000\nMBottom:   4.7500\nMTop: 172.000\n")
        (f / "run_5001.out").write_text("2026-12-11 11:00:00  INFO| iter 2 dmeas = 0.005\n")
        code, out = self.run_cmd("finish", f, "--name", "S")
        info = (f / "S" / "S.info").read_text()
        self.assertIn("MCharm:   1.0500\n", info)
        self.assertIn("MBottom:   4.7500\n", info)
        self.assertIn("MTop: 172.000\n", info)
        self.assertIn("MCharm: 1.3000 -> 1.05", out)
        (f / "Config.yml").write_text(text.replace("  mc: 1.3\n", "  mc: 1.4\n"))
        code, out = self.run_cmd("finish", f, "--name", "S")
        self.assertIn("mc = 1.4 lies inside DragonWell's Q grid", out)

    def test_check_of_the_error_set(self):
        self.finished_fit()
        self.run_cmd("new", self.proj / "es", "--from-fit", self.fit)
        f = self.proj / "es"
        text = (f / "Config.yml").read_text()
        for old, new, want in (("PDFInputType: None", "PDFInputType: LHAPDF", "PDFEVSet needs PDFInputType: None"),
                               ("Tier2Type: CTEQ", "Tier2Type: XYZ", "Tier2Type must be CTEQ, MSTW")):
            self.assertIn(old, text)
            (f / "Config.yml").write_text(text.replace(old, new))
            errors = chk.check_folder(str(f), "folder")[0]
            self.assertTrue(any(want in e for e in errors), (want, errors))
        (f / "Config.yml").write_text(text)
        (f / "Hessian.save").write_text("x")
        notes = chk.check_folder(str(f), "folder")[2]
        self.assertTrue(any("continues from Hessian.save" in n for n in notes), notes)


if __name__ == "__main__":
    unittest.main()
