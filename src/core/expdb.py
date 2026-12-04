#!/usr/bin/env python3
"""Experiments database: query the measurements used in PDF fits (src/experimentsDB, YAML files).

  experiments/E<ID>.yml  one measurement: name, collaboration, energy, beam, paper, tags, cuts. Independent of any fit.
                         The key is the CTEQ experiment ID (211 = ATLAS 8 TeV W), the number that heads each data set
                         in a .dta file, so the file is found from the ID alone.
  fits/<SET>.yml         a fit or one of its variants. A fit (CT25NNLO) has the details of each experiment (npt, chi2,
                         theory, cuts); a variant (CT25pd, with `parent: CT25NNLO`) just lists its experiment IDs.
  tags.yml               allowed tags.
Folder: $ACTIVE_EXPDB, or src/experimentsDB next to this file's parent. Needs PyYAML (conda env cteq-active).

  active-exp table CT25pd [--type jets] [--tag charge_asymmetry] [--collab ATLAS] [--ecm 8000] [--format md|text|csv|tsv|json] [--out FILE]
  active-exp ids all --type jets --in-dta CT18ev.00.dta      data set numbers for DATASETS in an L2 input
  active-exp show 211 [--fit CT25NNLO]  |  active-exp fits  |  active-exp tags
"""
import argparse
import csv
import io
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_DIR = HERE.parent / "experimentsDB"


def _yaml():
    try:
        import yaml
    except ImportError:
        sys.exit("expdb needs PyYAML: use the cteq-active conda environment (active-exp does) or `conda install pyyaml`.")
    return yaml


def db_dir():
    return Path(os.environ.get("ACTIVE_EXPDB") or DEFAULT_DIR)


def _load(path):
    yaml = _yaml()
    with open(path, encoding="utf-8") as f:
        return yaml.load(f, Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))


def parse_id(x):
    """211, '211' or 'E211' -> 211."""
    s = str(x).strip().upper()
    return int(s[1:] if s.startswith("E") else s)


def _experiment(data):
    e = dict(data)
    e["tags"] = e.get("tags") or []
    e["process"] = e.get("process") or []
    e["paper"] = e.get("paper") or {}
    for k in ("name", "collab", "beam", "type", "description", "data_file", "notes"):
        e[k] = e.get(k) or ""
    e.setdefault("ecm_GeV", None)
    e.setdefault("lumi_fb", None)
    return e


# ---- experiments ----------------------------------------------------------------

def all_experiments():
    files = (db_dir() / "experiments").glob("E*.yml")
    return sorted((_experiment(_load(p)) for p in files), key=lambda e: e["id"])


def load_experiment(exp_id):
    i = parse_id(exp_id)
    path = db_dir() / "experiments" / f"E{i}.yml"
    if not path.exists():
        raise KeyError(f"experiment {i} is not in the database ({path.parent})")
    return _experiment(_load(path))


def tag_vocabulary():
    return _load(db_dir() / "tags.yml") or {}


def cuts(exp_id, fit=None):
    """Cut rows of an experiment: its own fiducial/exclude cuts, plus the cuts its fit applies if `fit` is given.
    Each row: block ('all' = the whole experiment), variable, min, max (None = open), kind, fit ('' for the measurement)."""
    e = load_experiment(exp_id)
    rows = []
    for block, d in (e.get("cuts") or {}).items():
        rows += [dict(block=block, variable=v, min=b[0], max=b[1], kind="fiducial", fit="") for v, b in d.items()]
    for v, windows in (e.get("exclude") or {}).items():
        rows += [dict(block="all", variable=v, min=w[0], max=w[1], kind="exclude", fit="") for w in windows]
    if fit:
        entry = load_fit(fit)["experiments"].get(e["id"], {})
        rows += [dict(block="all", variable=v, min=b[0], max=b[1], kind="fit", fit=fit) for v, b in (entry.get("cuts") or {}).items()]
    return rows


# ---- fits and variants ----------------------------------------------------------------

def _fit_files():
    return {p.stem: _load(p) for p in (db_dir() / "fits").glob("*.yml")}


def list_fits(members_only=True):
    """Names of the sets, grouped by family: the baseline or detail holder first, then its other members by name.
    A file with `member: false` is only a catalog of the data of several members (not a fit): hidden unless asked."""
    raw = _fit_files()
    root = lambda n: root(raw[n]["parent"]) if raw[n].get("parent") in raw else n
    key = lambda n: (root(n).lower(), 0 if (not raw[n].get("parent") or raw[n].get("baseline")) else 1, n.lower())
    return [n for n in sorted(raw, key=key) if members_only is False or raw[n].get("member", True)]


def load_fit(name):
    """{'fit', 'parent', 'member', 'description', ..., 'experiments': {id: entry}, 'chi2_scope'} for a fit or a variant.
    A variant lists IDs and gets the entries of its parent (npt, chi2, theory, cuts). In a parent entry, chi2 and S_E may be
    a mapping {set: value}: each set then gets its own value (None if the paper gives none for it)."""
    path = db_dir() / "fits" / f"{name}.yml"
    if not path.exists():
        raise KeyError(f"fit {name!r} is not in the database; available: {', '.join(list_fits(False)) or 'none'}")
    d = _load(path)
    parent = d.get("parent")
    if parent:
        praw = db_dir() / "fits" / f"{parent}.yml"
        if not praw.exists():
            raise KeyError(f"{name}: its parent {parent!r} is not in the database")
        source = _load(praw)["experiments"]
        missing = [i for i in d["experiments"] if i not in source]
        if missing:
            raise KeyError(f"{name}: experiments {missing} are not in its parent {parent}")
        entries = {i: dict(source[i]) for i in d["experiments"]}
    else:
        entries = {i: dict(e) for i, e in d["experiments"].items()}
    per_set = False
    for e in entries.values():
        for k in ("chi2", "S_E"):
            if isinstance(e.get(k), dict):
                e[k] = e[k].get(name)
                per_set = True
            e.setdefault(k, None)
    d["experiments"] = entries
    d["parent"] = parent or None
    d["member"] = d.get("member", True)
    d["chi2_scope"] = "per_set" if per_set else ("parent" if parent else "own")
    return d


def resolve_set(name):
    """A fit or variant name (case-insensitive) -> its file name; 'all' or None -> None (every experiment)."""
    if name is None or str(name).lower() == "all":
        return None
    every = {n.lower(): n for n in list_fits(False)}
    members = {n.lower(): n for n in list_fits()}
    if str(name).lower() in members:
        return members[str(name).lower()]
    if str(name).lower() in every:
        n = every[str(name).lower()]
        kids = [m for m in list_fits() if load_fit(m)["parent"] == n]
        raise KeyError(f"{n} is a data catalog of {', '.join(kids)}, not a fit; use one of them")
    raise KeyError(f"{name!r} is not a fit or variant of the database; available: all, {', '.join(members.values())}")


def sets_of(exp_id):
    """Names of the fits and variants whose experiment list contains exp_id."""
    i = parse_id(exp_id)
    return [n for n in list_fits() if i in load_fit(n)["experiments"]]


def fit_usage(exp_id):
    """{set name: entry} for every fit or variant that contains the experiment (variants share their parent's entry)."""
    i = parse_id(exp_id)
    out = {}
    for n in list_fits():
        entries = load_fit(n)["experiments"]
        if i in entries:
            out[n] = entries[i]
    return out


def select(fit=None, type=None, collab=None, ecm=None, tags=()):
    """Experiments (dicts) matching all filters, sorted by ID. With fit, each also gets 'fit_entry' and 'sets'."""
    entries = load_fit(fit)["experiments"] if fit else None
    vocab = tag_vocabulary()
    for t in tags:
        if t not in vocab:
            raise KeyError(f"unknown tag {t!r}; available: {', '.join(vocab)}")
    membership = {}
    for n in list_fits():
        for i in load_fit(n)["experiments"]:
            membership.setdefault(i, []).append(n)
    out = []
    for e in all_experiments():
        if entries is not None and e["id"] not in entries:
            continue
        e = dict(e, sets=membership.get(e["id"], []))
        if entries is not None:
            e["fit_entry"] = entries[e["id"]]
        if type and e["type"].lower() != type.lower():
            continue
        if collab and collab.lower() not in e["collab"].lower():
            continue
        if ecm is not None and e["ecm_GeV"] != ecm:
            continue
        if any(t not in e["tags"] for t in tags):
            continue
        out.append(e)
    return out


# ---- the fixed table --------------------------------------------------------------
# Same columns, same order, same formats for every query; an unknown value is '-'.
COLUMNS = ("ID", "Name", "Type", "Tags", "Collab", "ECM_GeV", "Beam", "Lumi_fb", "Npt", "Chi2", "Chi2_per_Npt", "S_E",
           "Sets", "Arxiv", "Data_file", "Description")


def _num(v, fmt="g"):
    return "-" if v is None else format(v, fmt)


def table_rows(set_name="all", type=None, collab=None, ecm=None, tags=()):
    """(rows, total, label, note): rows are lists of strings in COLUMNS order, sorted by ID; total = (npt, chi2) or None
    (chi2 is None unless every experiment has one). note explains whose chi2 the numbers are when that is not obvious."""
    fit = resolve_set(set_name)
    exps = select(fit, type, collab, ecm, tags)
    rows = []
    for e in exps:
        fe = e.get("fit_entry") or {}
        npt, chi2 = fe.get("npt"), fe.get("chi2")
        rows.append([f"E{e['id']}", e["name"] or "-", e["type"] or "-", ",".join(e["tags"]) or "-", e["collab"] or "-",
                     _num(e["ecm_GeV"]), e["beam"] or "-", _num(e["lumi_fb"]), _num(npt, "d"), _num(chi2, ".1f"),
                     "-" if not npt or chi2 is None else f"{chi2 / npt:.2f}", _num(fe.get("S_E"), ".2f"),
                     ",".join(e["sets"]) or "-", e["paper"].get("arxiv") or "-", e["data_file"] or "-", e["description"] or "-"])
    total, note = None, ""
    if fit and exps:
        chi2s = [e["fit_entry"]["chi2"] for e in exps]
        total = (sum(e["fit_entry"]["npt"] for e in exps), round(sum(chi2s), 1) if None not in chi2s else None)
        meta = load_fit(fit)
        if meta["chi2_scope"] == "parent":
            note = f"chi2 and S_E are the values of {meta['parent']}, not a refit of {fit}"
        elif meta["chi2_scope"] == "per_set" and None in chi2s:
            note = f"chi2 and S_E are shown only where the paper reports them for {fit}; '-' otherwise"
    return rows, total, fit or "all", note


def render_table(rows, total, label, fmt="md", note=""):
    """Text of the table. md: GitHub markdown; text: aligned; csv/tsv: one header line; json: list of objects."""
    if fmt == "json":
        return json.dumps({"set": label, "columns": list(COLUMNS), "n_experiments": len(rows),
                           "total_npt": total[0] if total else None, "total_chi2": total[1] if total else None,
                           "note": note or None, "rows": [dict(zip(COLUMNS, r)) for r in rows]}, indent=1)
    if fmt in ("csv", "tsv"):
        buf = io.StringIO()
        w = csv.writer(buf, delimiter="," if fmt == "csv" else "\t", lineterminator="\n")
        w.writerow(COLUMNS)
        w.writerows(rows)
        return buf.getvalue().rstrip("\n")
    summary = f"{label}: {len(rows)} experiments" + (f", {total[0]} points" if total else "") + \
        (f", chi2 {total[1]}" if total and total[1] is not None else "")
    if note:
        summary += f" ({note})"
    if fmt == "md":
        esc = lambda c: str(c).replace("|", "\\|")
        out = ["| " + " | ".join(COLUMNS) + " |", "|" + "|".join("---" for _ in COLUMNS) + "|"]
        out += ["| " + " | ".join(esc(c) for c in r) + " |" for r in rows]
        return "\n".join(out) + "\n\n" + summary
    w = [max(len(str(r[i])) for r in rows + [list(COLUMNS)]) for i in range(len(COLUMNS) - 1)]
    line = lambda r: "  ".join(str(c).ljust(w[i]) for i, c in enumerate(r[:-1])) + "  " + str(r[-1])
    return "\n".join([line(list(COLUMNS))] + [line(r) for r in rows] + [summary])


def record_table(path, set_name, text_fmt, n):
    """Best effort: note in the project memory that this table file was written. Never changes the result."""
    try:
        sys.path.insert(0, str(HERE))
        import memory
        out = memory.file_entry("result", path)
        rec = memory.record_run("exp-table", "ok", [], [out], [{"dataset": None, "quantity": "n_experiments", "point": None, "value": n}],
                                None, ["expdb.py", "table", set_name, "--format", text_fmt],
                                analysis=os.path.splitext(os.path.basename(path))[0])
        print("[memory] %s %s" % ("already recorded as" if rec.get("duplicate") else "recorded", rec["id"]), file=sys.stderr)
    except Exception as e:
        print("[memory] not recorded: %s" % e, file=sys.stderr)


# ---- ids for an L2 input -------------------------------------------------------------

def dta_ids(path):
    """Data set numbers in a CTEQ .dta file, ascending (reuses ePump's reader in src/epump/l2_dta.py)."""
    sys.path.insert(0, str(HERE.parent / "epump"))
    import l2_dta
    return sorted({i for i, _, _ in l2_dta.read_dta_chi2(path)})


def select_ids(set_name="all", type=None, collab=None, ecm=None, tags=(), dta=None):
    """(ids, notes). With dta, only the numbers present in that file; notes say what was left out and why."""
    wanted = {e["id"] for e in select(resolve_set(set_name), type, collab, ecm, tags)}
    if not dta:
        return sorted(wanted), []
    in_file = dta_ids(dta)
    known = {e["id"] for e in all_experiments()}
    notes = [f"{len(wanted & set(in_file))} of {len(in_file)} data sets in {dta} selected"]
    unknown = [i for i in in_file if i not in known]
    if unknown:
        notes.append("in the file but NOT in the database, so they could not be classified or selected: "
                     + " ".join(map(str, unknown)))
    return [i for i in in_file if i in wanted], notes


# ---- text output ---------------------------------------------------------------------

def _bound(lo, hi, var):
    if lo is not None and hi is not None:
        return f"{var} in [{lo:g}, {hi:g}]"
    return f"{var} in [{lo:g}, inf)" if lo is not None else f"{var} in (-inf, {hi:g}]"


def _fmt_show(e, fit=None):
    p = e["paper"]
    lines = [f"E{e['id']}  {e['name']}  [{e['type']}]  {e['collab']}: {e['description']}"]
    ecm = e["ecm_GeV"]
    lines.append(f"  beam {e['beam']}" + (f", sqrt(s) = {ecm:g} GeV" if ecm is not None else "") +
                 (f", {e['lumi_fb']:g} fb-1" if e["lumi_fb"] else "") + (f", tags {','.join(e['tags'])}" if e["tags"] else ""))
    lines.append("  paper " + ", ".join(str(p[k]) for k in ("arxiv", "journal", "doi") if p.get(k)) + f"  ({p.get('bibkey')})")
    for part in e.get("paper_cuts_text") or []:
        lines.append(f"  paper cuts {part}")
    rows = cuts(e["id"], fit)
    for block in dict.fromkeys(r["block"] for r in rows):
        lines.append(f"  cuts{'' if block == 'all' else ' [' + block + ']'}: " + "; ".join(
            f"{r['kind']} {_bound(r['min'], r['max'], r['variable'])}" + (f" (fit {r['fit']})" if r["fit"] else "")
            for r in rows if r["block"] == block))
    if not rows:
        lines.append("  cuts: none recorded")
    for n in e.get("cuts_notes") or []:
        lines.append(f"  cuts note: {n}")
    if e["data_file"]:
        lines.append(f"  data file {e['data_file']}")
    if e["notes"]:
        lines.append(f"  note: {e['notes']}")
    usage = fit_usage(e["id"])
    seen = set()
    for name in usage:
        meta = load_fit(name)
        if (fit and name != fit and meta["chi2_scope"] != "per_set") or meta["chi2_scope"] == "parent":
            continue                                    # a variant with its parent's numbers: the parent's line says it all
        u = meta["experiments"][e["id"]]
        chi2 = "chi2 not reported" if u["chi2"] is None else f"chi2 {u['chi2']} ({u['chi2'] / u['npt']:.2f})"
        lines.append(f"  in {name}: npt {u['npt']}, {chi2}" + ("" if u["S_E"] is None else f", S_E {u['S_E']}")
                     + (f", paper flag {u['paper_flag']}" if u.get("paper_flag") else ""))
        if u.get("theory") and "theory" not in seen:
            lines.append("      theory " + ", ".join(f"{k}={v}" for k, v in u["theory"].items()))
            seen.add("theory")
        if u.get("notes") and u["notes"] not in seen:
            lines.append(f"      note: {u['notes']}")
            seen.add(u["notes"])
    lines.append("  sets: " + ", ".join(usage) if usage else "  (not used in any fit of the database)")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="active-exp", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    def filters(p):
        p.add_argument("set", nargs="?", default="all", help="CT25NNLO, CT25pd, CT25FlatP, ... or all (default)")
        p.add_argument("--type", help="DIS, DY, FT, jets, top")
        p.add_argument("--tag", action="append", default=[], help="see `active-exp tags`; repeat to require several")
        p.add_argument("--collab")
        p.add_argument("--ecm", type=float, help="GeV")

    s = sub.add_parser("show", help="one experiment")
    s.add_argument("id")
    s.add_argument("--fit")
    s.add_argument("--json", action="store_true")
    t = sub.add_parser("table", help="fixed-structure table of the experiments of a fit, variant or 'all'")
    filters(t)
    t.add_argument("--format", choices=("md", "text", "csv", "tsv", "json"), help="default md; with --out, from its extension")
    t.add_argument("--out", help="write the table to this file (relative to the current folder)")
    i = sub.add_parser("ids", help="data set numbers of the selection, for DATASETS in an L2 input")
    filters(i)
    i.add_argument("--in-dta", help="a .dta file: keep only its data sets, and report those the database does not know")
    sub.add_parser("fits", help="fits and variants in the database")
    sub.add_parser("tags", help="allowed tags with the number of experiments that have each")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "show":
            e = load_experiment(a.id)
            fit = resolve_set(a.fit) if a.fit else None
            if a.json:
                print(json.dumps(dict(e, cuts_rows=cuts(e["id"], fit), fits=fit_usage(e["id"])), indent=1))
            else:
                print(_fmt_show(e, fit))
        elif a.cmd == "table":
            ext = {".md": "md", ".csv": "csv", ".tsv": "tsv", ".json": "json", ".txt": "text"}
            fmt = a.format or (ext.get(os.path.splitext(a.out)[1].lower()) if a.out else None) or "md"
            rows, total, label, note = table_rows(a.set, a.type, a.collab, a.ecm, a.tag)
            text = render_table(rows, total, label, fmt, note)
            if a.out:
                with open(a.out, "w", encoding="utf-8") as f:
                    f.write(text + "\n")
                print(f"wrote {a.out}: {len(rows)} experiments ({fmt})")
                record_table(a.out, a.set, fmt, len(rows))
            else:
                print(text)
        elif a.cmd == "ids":
            ids, notes = select_ids(a.set, a.type, a.collab, a.ecm, a.tag, a.in_dta)
            for n in notes:
                print(f"[active-exp] {n}", file=sys.stderr)
            if not ids:
                sys.exit("no data set matches")
            print(" ".join(map(str, ids)))
        elif a.cmd == "tags":
            exps = all_experiments()
            for tag, meaning in tag_vocabulary().items():
                print(f"{tag:20s} {sum(tag in e['tags'] for e in exps):3d}  {meaning}")
        else:
            for n in list_fits(False):
                f = load_fit(n)
                what = "data catalog, not a fit" if not f["member"] else (f"variant of {f['parent']}" if f["parent"] else "fit")
                print(f"{n}  ({len(f['experiments'])} experiments; {what})")
                if f.get("settings"):
                    print("    settings: " + ", ".join(f"{k}={v}" for k, v in f["settings"].items()))
    except (KeyError, ValueError, OSError) as err:
        sys.exit(str(err.args[0]) if isinstance(err, KeyError) and err.args else str(err))


if __name__ == "__main__":
    main()
