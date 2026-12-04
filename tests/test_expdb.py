"""Experiments database (src/core/expdb.py, YAML files in src/experimentsDB). Needs PyYAML (cteq-active env); skips without it."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

try:
    import yaml
except ImportError:  # the quick suite runs with a bare python3
    yaml = None

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src" / "core"))
DB = ROOT / "src" / "experimentsDB"
DTA = (" Data : x.00.dta\n\n"
       " DATA SET 101 ; NORM Fac =   1.00000 ; # of pts =  337 ; chi^2 =   375.777639 S=    1.86 chi^2/N =    1.115\n"
       " DATA SET 225 ; NORM Fac =   1.00000 ; # of pts =   11 ; chi^2 =    12.000000 S=    0.40 chi^2/N =    1.090\n"
       " DATA SET 504 ; NORM Fac =   1.00000 ; # of pts =   72 ; chi^2 =   108.000000 S=    2.70 chi^2/N =    1.500\n"
       " DATA SET 999 ; NORM Fac =   1.00000 ; # of pts =  158 ; chi^2 =   200.000000 S=    2.00 chi^2/N =    1.270\n")


def load(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


@unittest.skipIf(yaml is None, "PyYAML not installed")
class DataTests(unittest.TestCase):
    """The shipped files are consistent."""

    @classmethod
    def setUpClass(cls):
        import expdb
        cls.expdb = expdb
        cls.exp_files = {int(p.stem[1:]): load(p) for p in (DB / "experiments").glob("E*.yml")}
        cls.fit_files = {p.stem: load(p) for p in (DB / "fits").glob("*.yml")}
        cls.tags = load(DB / "tags.yml")

    def test_experiment_files_match_their_ids(self):
        for i, e in self.exp_files.items():
            self.assertEqual(e["id"], i)
            self.assertTrue(e["name"] and e["type"] in {"DIS", "DY", "FT", "jets", "top"}, i)

    def test_tags_are_in_vocabulary_and_used(self):
        used = {t for e in self.exp_files.values() for t in e.get("tags") or []}
        self.assertEqual(used - set(self.tags), set())
        self.assertEqual(set(self.tags) - used, set())

    def test_cuts_are_well_formed(self):
        for i, e in self.exp_files.items():
            for block, d in (e.get("cuts") or {}).items():
                for var, (lo, hi) in d.items():
                    self.assertTrue(lo is not None or hi is not None, (i, block, var))
                    if lo is not None and hi is not None:
                        self.assertLessEqual(lo, hi, (i, block, var))
            for var, windows in (e.get("exclude") or {}).items():
                self.assertTrue(all(w[0] < w[1] for w in windows), (i, var))

    def test_fit_files(self):
        for name, f in self.fit_files.items():
            self.assertEqual(f["fit"], name)
            if f.get("parent"):                                 # a variant: just IDs, all of them in the parent
                self.assertEqual(f["n_experiments"], len(f["experiments"]), name)
                self.assertEqual(len(set(f["experiments"])), len(f["experiments"]), name)
                self.assertTrue(set(f["experiments"]) <= set(self.fit_files[f["parent"]]["experiments"]), name)
            else:                                               # a fit: details, and every experiment exists
                self.assertTrue(set(f["experiments"]) <= set(self.exp_files), name)
                for i, e in f["experiments"].items():
                    chi2 = e["chi2"].values() if isinstance(e["chi2"], dict) else [e["chi2"]]
                    self.assertTrue(e["npt"] > 0 and all(c >= 0 for c in chi2), (name, i))
                    if isinstance(e["chi2"], dict):                  # per-set values only for members of this catalog
                        self.assertTrue(set(e["chi2"]) <= set(self.fit_files), (name, i))

    def test_variants_follow_the_paper_flags(self):
        main = self.fit_files["CT25NNLO"]["experiments"]
        flag = lambda i: main[i].get("paper_flag")
        self.assertEqual(self.fit_files["CT25pd"]["experiments"], [i for i in main if flag(i) != "star"])
        self.assertEqual(self.fit_files["CT25FlatP"]["experiments"], [i for i in main if flag(i) is None])

    def test_ct18_members_follow_the_paper_flags(self):
        catalog = self.fit_files["CT18family"]
        self.assertFalse(catalog["member"])
        entries = catalog["experiments"]
        flag = lambda i: entries[i].get("paper_flag")
        ids = list(entries)
        expect = {"CT18NNLO": [i for i in ids if flag(i) != "double_dagger"],                     # without E248
                  "CT18ANNLO": [i for i in ids if flag(i) != "double_dagger_2"],                   # E248 instead of E268
                  "CT18XNNLO": [i for i in ids if flag(i) != "double_dagger"],                     # same data as CT18
                  "CT18ZNNLO": [i for i in ids if flag(i) not in ("dagger", "double_dagger_2")]}   # also without CDHSW
        for name, listed in expect.items():
            self.assertEqual(self.fit_files[name]["experiments"], listed, name)
            self.assertEqual(self.fit_files[name]["parent"], "CT18family")
            self.assertTrue(self.fit_files[name]["settings"], name)
        self.assertTrue(self.fit_files["CT18NNLO"]["baseline"])

    def test_ct18_totals(self):
        npt = lambda name: sum(self.fit_files["CT18family"]["experiments"][i]["npt"] for i in self.fit_files[name]["experiments"])
        self.assertEqual([npt(n) for n in ("CT18NNLO", "CT18ANNLO", "CT18XNNLO", "CT18ZNNLO")], [3681, 3674, 3681, 3493])
        self.assertEqual(len(self.fit_files["CT18family"]["experiments"]), 40)

    def test_totals(self):
        main = self.fit_files["CT25NNLO"]["experiments"]
        self.assertEqual(len(main), 48)
        self.assertEqual(sum(e["npt"] for e in main.values()), 4066)
        self.assertAlmostEqual(sum(e["chi2"] for e in main.values()), 4899.4, places=1)

    def test_kfactor_ymls_are_covered_and_agree(self):
        for p in (DB / "KineticCuts").glob("E2*.yml"):          # identity must match the K-factor setup
            i = int(p.stem[1:])
            self.assertIn(i, self.exp_files, p.name)
            old = load(p)
            self.assertEqual(float(old["ECM"]), float(self.exp_files[i]["ecm_GeV"]), p.name)
            self.assertEqual(old["iBeam"], self.exp_files[i]["beam"], p.name)

    def test_known_values(self):
        e = self.expdb.load_fit("CT25NNLO")["experiments"]
        self.assertEqual((e[211]["npt"], e[211]["chi2"]), (22, 44.6))
        self.assertEqual(e[211]["theory"]["nnlo_kfactor"], "ResBos2")
        self.assertNotIn(201, self.expdb.load_fit("CT25pd")["experiments"])


@unittest.skipIf(yaml is None, "PyYAML not installed")
class QueryTests(unittest.TestCase):
    def setUp(self):
        import expdb
        self.expdb = expdb

    def run_cli(self, argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.expdb.main(argv)
        return out.getvalue(), err.getvalue()

    def test_parse_id_and_resolve_set(self):
        for x in (211, "211", "E211", " e211 "):
            self.assertEqual(self.expdb.parse_id(x), 211)
        self.assertEqual(self.expdb.resolve_set("ct25pd"), "CT25pd")
        self.assertEqual(self.expdb.resolve_set("CT25NNLO"), "CT25NNLO")
        self.assertIsNone(self.expdb.resolve_set("all"))
        self.assertEqual(self.expdb.resolve_set("ct18znnlo"), "CT18ZNNLO")
        with self.assertRaises(KeyError):
            self.expdb.resolve_set("CT18")
        with self.assertRaisesRegex(KeyError, "data catalog"):               # the catalog is not a fit
            self.expdb.resolve_set("CT18family")

    def test_variant_gets_parent_details(self):
        pd = self.expdb.load_fit("CT25pd")
        self.assertEqual(pd["parent"], "CT25NNLO")
        self.assertEqual(len(pd["experiments"]), 43)
        self.assertEqual(pd["experiments"][211], self.expdb.load_fit("CT25NNLO")["experiments"][211])
        self.assertEqual(self.expdb.list_fits(), ["CT18NNLO", "CT18ANNLO", "CT18XNNLO", "CT18ZNNLO", "CT25NNLO", "CT25FlatP", "CT25pd"])
        self.assertIn("CT18family", self.expdb.list_fits(members_only=False))

    def test_select_filters(self):
        ids = lambda **k: [e["id"] for e in self.expdb.select(**k)]
        self.assertEqual(ids(fit="CT25FlatP", type="DY", ecm=8000), [211, 214, 217, 246, 249, 250, 253])
        self.assertNotIn(201, ids(fit="CT25pd"))
        self.assertIn(102, ids(fit="CT25pd"))
        self.assertNotIn(102, ids(fit="CT25FlatP"))
        self.assertEqual({e["collab"] for e in self.expdb.select(collab="atlas")}, {"ATLAS"})
        self.assertEqual(ids(tags=["charge_asymmetry"]), [225, 227, 234, 249, 266, 267, 268, 281])
        self.assertEqual(ids(tags=["W", "Z"]), [215, 245, 248, 250, 268])
        self.assertEqual(ids(type="jets"), [504, 514, 542, 544, 545, 553, 554, 555, 556, 557])
        self.assertEqual(ids(fit="CT18ZNNLO", tags=["neutrino_DIS"]), [110, 111, 124, 125, 126, 127])
        self.assertEqual(ids(fit="CT18ANNLO", type="DY", ecm=7000), [245, 248, 266, 267])
        self.assertEqual(self.expdb.select(fit="CT25pd", tags=["inclusive_jet"])[0]["sets"],
                         ["CT18NNLO", "CT18ANNLO", "CT18XNNLO", "CT18ZNNLO", "CT25NNLO", "CT25FlatP", "CT25pd"])

    def test_errors(self):
        with self.assertRaises(KeyError):
            self.expdb.load_experiment(999)
        with self.assertRaises(KeyError):
            self.expdb.load_fit("NOPE")
        with self.assertRaises(KeyError):
            self.expdb.select(tags=["jets"])                  # a type, not a tag

    def test_ct18_values_are_per_member(self):
        z, base, a = (self.expdb.load_fit(n)["experiments"] for n in ("CT18ZNNLO", "CT18NNLO", "CT18ANNLO"))
        self.assertEqual((base[160]["chi2"], z[160]["chi2"]), (1408, 1378))        # paper: CT18 (CT18Z)
        self.assertEqual(self.expdb.load_fit("CT18ZNNLO")["chi2_scope"], "per_set")
        self.assertEqual((z[248]["chi2"], a[248]["chi2"]), (88.7, 88))
        self.assertNotIn(248, base)
        self.assertIsNone(a[160]["chi2"])                                           # the paper gives none for CT18A
        self.assertIn(108, base)
        self.assertNotIn(108, z)
        rows, total, label, note = self.expdb.table_rows("CT18ANNLO", type="DIS")
        self.assertTrue(all(r[self.expdb.COLUMNS.index("Chi2")] == "-" for r in rows))
        self.assertIsNone(total[1])
        self.assertIn("only where the paper reports", note)
        rows, total, label, note = self.expdb.table_rows("CT18ZNNLO", tags=["neutrino_DIS"])
        self.assertEqual((total[0], total[1], note), (304, 248.1, ""))
        self.assertEqual(self.expdb.table_rows("CT18NNLO")[1][0], 3681)

    def test_cuts(self):
        c = self.expdb.cuts(215)
        self.assertEqual({r["block"] for r in c}, {"W", "Z"})
        self.assertEqual([(r["min"], r["max"]) for r in c if r["block"] == "Z" and r["variable"] == "m_ll"], [(66, 116)])
        self.assertEqual([r["variable"] for r in self.expdb.cuts(253) if r["kind"] == "fit"], [])
        self.assertEqual([r["variable"] for r in self.expdb.cuts(253, "CT25NNLO") if r["kind"] == "fit"], ["pT_ll"])
        self.assertEqual([r["variable"] for r in self.expdb.cuts(253, "CT25pd") if r["kind"] == "fit"], ["pT_ll"])   # inherited
        self.assertEqual(self.expdb.cuts(201)[0]["kind"], "exclude")
        self.assertEqual(self.expdb.cuts(160), [])

    def test_table_has_fixed_structure(self):
        cols = self.expdb.COLUMNS
        for name in ("CT25NNLO", "CT25pd", "CT25FlatP", "all"):
            rows, total, label, note = self.expdb.table_rows(name)
            self.assertTrue(all(len(r) == len(cols) for r in rows), name)
            self.assertEqual([int(r[0][1:]) for r in rows], sorted(int(r[0][1:]) for r in rows), name)
            for fmt in ("md", "text", "csv", "tsv", "json"):
                out = self.expdb.render_table(rows, total, label, fmt, note)
                self.assertTrue(all(c in out for c in cols), (name, fmt))
        self.assertIsNone(self.expdb.table_rows("all")[1])

    def test_variant_table(self):
        rows, total, label, note = self.expdb.table_rows("CT25pd")
        ids = [r[0] for r in rows]
        self.assertEqual(label, "CT25pd")
        self.assertIn("E102", ids)
        for excluded in ("E124", "E125", "E126", "E127", "E201"):
            self.assertNotIn(excluded, ids)
        self.assertEqual(len(rows), 43)
        self.assertEqual(total[0], sum(int(r[self.expdb.COLUMNS.index("Npt")]) for r in rows))
        self.assertIn("CT25NNLO", note)                        # chi2 is the parent's: say so
        self.assertEqual(self.expdb.table_rows("CT25NNLO")[3], "")
        self.assertIn(note, self.expdb.render_table(rows, total, label, "md", note))

    def test_unknown_values_are_dashes(self):
        rows, _, _, _ = self.expdb.table_rows("all", type="DIS")
        c = self.expdb.COLUMNS
        self.assertTrue(rows and all(r[c.index("ECM_GeV")] == "-" and r[c.index("Npt")] == "-" for r in rows))

    def test_json_and_markdown_escape(self):
        rows, total, label, note = self.expdb.table_rows("CT25NNLO", ecm=5020)
        data = json.loads(self.expdb.render_table(rows, total, label, "json", note))
        self.assertEqual((data["set"], data["n_experiments"], data["total_npt"]), ("CT25NNLO", 1, 27))
        self.assertEqual(list(data["rows"][0]), list(self.expdb.COLUMNS))
        self.assertIn("ATLAS 5.02 TeV W/Z", data["rows"][0]["Name"])
        self.assertIn("\\|eta_l\\|", self.expdb.render_table(rows, total, label, "md"))

    def test_cli(self):
        for argv, expect in ((["show", "211", "--fit", "CT25NNLO"], "npt 22"), (["show", "215"], "cuts [Z]"),
                             (["show", "102"], "sets: CT18NNLO, CT18ANNLO, CT18XNNLO, CT18ZNNLO, CT25NNLO, CT25pd"),
                             (["show", "248"], "in CT18ZNNLO: npt 34, chi2 88.7"), (["fits"], "CT18family  (40 experiments; data catalog"),
                             (["table", "CT25NNLO"], "CT25NNLO: 48 experiments, 4066 points"), (["fits"], "variant of CT25NNLO"),
                             (["tags"], "charge_asymmetry"), (["ids", "CT25pd", "--tag", "charge_asymmetry"], "225 227 234")):
            self.assertIn(expect, self.run_cli(argv)[0], argv)

    def test_ids_with_dta(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.00.dta")
            Path(p).write_text(DTA)
            ids, notes = self.expdb.select_ids("all", type="jets", dta=p)
            self.assertEqual(ids, [504])
            self.assertTrue(any("999" in n and "NOT in the database" in n for n in notes))
            self.assertEqual(self.expdb.select_ids("all", tags=["charge_asymmetry"], dta=p)[0], [225])
            out, err = self.run_cli(["ids", "all", "--type", "DIS", "--in-dta", p])
            self.assertEqual(out.strip(), "101")
            self.assertIn("999", err)
            with self.assertRaises(SystemExit):                 # nothing matches: not an empty DATASETS
                self.run_cli(["ids", "all", "--type", "top", "--in-dta", p])

    def test_out_file_and_memory(self):
        with tempfile.TemporaryDirectory() as d:                # never the user's ~/.active
            env = {"ACTIVE_HOME": d, "ACTIVE_MEMORY_DIR": os.path.join(d, "mem")}
            old = {k: os.environ.get(k) for k in env}
            os.environ.update(env)
            cwd = os.getcwd()
            os.chdir(d)
            try:
                out, err = self.run_cli(["table", "CT25pd", "--out", "t.csv"])
                text = Path("t.csv").read_text()
                self.assertTrue(text.startswith(",".join(self.expdb.COLUMNS)))
                self.assertEqual(len(text.splitlines()), 44)
                self.assertIn("[memory]", err)
            finally:
                os.chdir(cwd)
                for k, v in old.items():
                    if v is None:
                        os.environ.pop(k, None)
                    else:
                        os.environ[k] = v

    def test_custom_folder_via_env(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "experiments").mkdir()
            (Path(d) / "fits").mkdir()
            (Path(d) / "experiments" / "E1.yml").write_text("id: 1\nname: test\ntype: DIS\ncollab: X\ndescription: test\n")
            old = os.environ.get("ACTIVE_EXPDB")
            os.environ["ACTIVE_EXPDB"] = d
            try:
                self.assertEqual([e["id"] for e in self.expdb.all_experiments()], [1])
                self.assertEqual(self.expdb.list_fits(), [])
            finally:
                if old is None:
                    del os.environ["ACTIVE_EXPDB"]
                else:
                    os.environ["ACTIVE_EXPDB"] = old


if __name__ == "__main__":
    unittest.main()
