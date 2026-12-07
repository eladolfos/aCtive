#!/usr/bin/env python3
"""
L2 sensitivity from the .dta and .pds files of a Hessian eigenvector set.

    python3 run_l2.py l2.in             compute, write tables (and figures), summarize
    python3 run_l2.py l2.in --dry-run   check the set and the settings only

The .in file has 'KEY = VALUE' lines (examples/l2_dta.in documents every key). Two engines
give byte-identical tables:
  ENGINE = container   ePump's C++ code (L2FromDta) in the ePump image: SIF = .sif or Docker tag
  ENGINE = python      the same algorithm in pure Python (src/epump/l2_dta.py), no container needed
See docs/l2_sensitivity.md for the method and the other ways to compute L2.
Only the Python standard library is used (figures need matplotlib).
"""
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))       # src/epump in aCtive
sys.path.insert(0, HERE)
CORE = os.path.join(os.path.dirname(HERE), "core")       # aCtive's memory.py, if present
if os.path.isfile(os.path.join(CORE, "memory.py")):
    sys.path.insert(1, CORE)
import l2_dta  # noqa: E402

KEYS = {"SET_DIR", "PREFIX", "FLAVORS", "Q", "X", "X_GRID", "DATASETS", "ENGINE", "SIF",
        "OUTPUT_DIR", "PLOT", "TOP", "FORMATS", "INTERACTIVE", "X_SCALE", "X_SPLIT", "LATEX"}
DEFAULTS = {"FLAVORS": "0", "X_GRID": "hybrid 1e-5 0.9 60", "DATASETS": "all", "ENGINE": "python",
            "PLOT": "N", "TOP": "8", "FORMATS": "png", "INTERACTIVE": "N", "X_SCALE": "hybrid", "X_SPLIT": "0.1", "LATEX": "N"}


class InputError(Exception):
    pass


def resolve(base, path):
    return os.path.abspath(os.path.join(base, os.path.expanduser(os.path.expandvars(path))))


def read_input(filename):
    if not os.path.isfile(filename):
        raise InputError("input file %s not found" % filename)
    p = dict(DEFAULTS)
    with open(filename) as f:
        for n, line in enumerate(f, 1):
            line = line.split("#")[0].strip()
            if not line:
                continue
            if "=" not in line:
                raise InputError("%s line %d: expected KEY = VALUE" % (filename, n))
            k, v = [s.strip() for s in line.split("=", 1)]
            k = k.upper()
            if k not in KEYS:
                raise InputError("%s line %d: unknown key %s" % (filename, n, k))
            p[k] = v
    p["IN_FILE"] = os.path.abspath(filename)
    p["IN_DIR"] = os.path.dirname(p["IN_FILE"])
    for k in ("SET_DIR", "Q", "OUTPUT_DIR"):
        if not p.get(k):
            raise InputError("%s is missing in %s" % (k, filename))
    return p


def numbers(text, kind, key):
    try:
        return [kind(v) for v in text.replace(",", " ").split()]
    except ValueError:
        raise InputError("%s: expected numbers, got %r" % (key, text))


FLAVOR_ALIASES = {"g": 0, "gluon": 0, "ub": -2, "db": -1, "sb": -3, "cb": -4, "bb": -5}


def flavor_codes(text):
    """ePump flavor codes from FLAVORS: codes (0 gluon, 1 d, 2 u, ..., 21 Rs) or names (g, u, dbar, uv, Rs, ...).
    LHAPDF's gluon code 21 is ePump's Rs: a 21 written as a number is accepted (it is valid) but flagged."""
    by_name = {v.lower(): k for k, v in l2_dta.FLAVOR_NAMES.items()}
    by_name.update(FLAVOR_ALIASES)
    codes, notes = [], []
    for tok in text.replace(",", " ").split():
        if re.fullmatch(r"[+-]?\d+", tok):
            code = int(tok)
            if code == 21:
                notes.append("flavor 21 is ePump's Rs = (s+sbar)/(ubar+dbar), not the gluon (LHAPDF's 21); "
                             "the gluon is 0 or g")
        elif tok.lower() in by_name:
            code = by_name[tok.lower()]
        else:
            raise InputError("FLAVORS: unknown flavor %r (ePump codes 0 gluon, 1 d, 2 u, ... or names g, u, d, "
                             "ubar, uv, Rs; see docs/parton_numbering.md)" % tok)
        if code not in l2_dta.FLAVOR_NAMES:
            raise InputError("FLAVORS: unknown flavor code %d (0 gluon, 1 d, 2 u, 3 s, ... see docs/parton_numbering.md)" % code)
        codes.append(code)
    return codes, notes


def x_values(p):
    if p.get("X"):
        xs = numbers(p["X"], float, "X")
    else:
        f = p["X_GRID"].split()
        if len(f) != 4 or f[0] not in ("hybrid", "log", "lin"):
            raise InputError("X_GRID = hybrid|log|lin xmin xmax n, got %r" % p["X_GRID"])
        a, b, n = float(f[1]), float(f[2]), int(f[3])
        if n < 2 or not 0 < a < b:
            raise InputError("X_GRID needs 0 < xmin < xmax and n >= 2")
        split = float(p.get("X_SPLIT", DEFAULTS["X_SPLIT"]))
        kind = f[0] if f[0] != "hybrid" or a < split < b else ("log" if b <= split else "lin")
        if kind == "log":
            xs = [float("%.6e" % (a * (b / a) ** (i / (n - 1)))) for i in range(n)]
        elif kind == "lin":
            xs = [float("%.6e" % (a + (b - a) * i / (n - 1))) for i in range(n)]
        else:                       # hybrid: half of the points log-spaced below X_SPLIT, half linear above
            k = n // 2
            xs = [float("%.6e" % (a * (split / a) ** (i / k))) for i in range(k)] + \
                 [float("%.6e" % (split + (b - split) * i / (n - k - 1))) for i in range(n - k)]
    if any(not 0 < x < 1 for x in xs):
        raise InputError("x values must be in (0, 1)")
    return xs


def find_members(set_dir, prefix):
    """[(dta, pds)] for PREFIX.00, .01, ... (contiguous); PREFIX is inferred if not given."""
    if not os.path.isdir(set_dir):
        raise InputError("SET_DIR %s is not a folder" % set_dir)
    names = os.listdir(set_dir)
    pat = re.compile(r"^(.*)\.(\d\d+)\.dta$")
    prefixes = sorted(set(m.group(1) for m in map(pat.match, names) if m))
    if not prefix:
        if len(prefixes) != 1:
            raise InputError("SET_DIR has files with prefixes %s: set PREFIX" % (prefixes or "none"))
        prefix = prefixes[0]
    members, i = [], 0
    while True:
        tag = "%02d" % i
        dta, pds = os.path.join(set_dir, "%s.%s.dta" % (prefix, tag)), os.path.join(set_dir, "%s.%s.pds" % (prefix, tag))
        if not os.path.isfile(dta):
            break
        if not os.path.isfile(pds):
            raise InputError("member %s has a .dta but no .pds: %s" % (tag, pds))
        members.append((dta, pds))
        i += 1
    if len(members) < 3 or len(members) % 2 == 0:
        raise InputError("found %d members %s.00..: a Hessian set has 2N+1 (central + N pairs)" % (len(members), prefix))
    return prefix, members


def hessian_check(members):
    """Warnings (not errors) if the chi2 pattern does not look like a Hessian set."""
    totals = [sum(c for _, _, c in l2_dta.read_dta_chi2(d)) for d, _ in members]
    warn = []
    below = [i for i, t in enumerate(totals) if t < totals[0] - 1e-6]
    if below:
        warn.append("members %s have a lower total chi2 than the central member 00: "
                    "this may not be a Hessian eigenvector set" % below[:10])
    return totals, warn


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def run_container(p, members, flavors, qs, xs, datasets, out):
    job = os.path.join(out, "job.txt")
    with open(job, "w") as f:
        f.write("# Written by run_l2.py from %s\n" % os.path.basename(p["IN_FILE"]))
        for d, s in members:
            f.write("MEMBER %s %s\n" % (d, s))
        f.write("FLAVOR %s\n" % " ".join(map(str, flavors)))
        f.write("Q %s\n" % " ".join(repr(q) for q in qs))
        f.write("X %s\n" % " ".join(repr(x) for x in xs))
        if datasets:
            f.write("DATASET %s\n" % " ".join(map(str, datasets)))
        f.write("OUTPUT %s\n" % os.path.join(out, "dta"))
    image = os.path.expandvars(p.get("SIF", ""))
    if not image or "$" in image:
        raise InputError("ENGINE = container needs SIF (a .sif file or a Docker image tag)")
    binds = sorted({out, os.path.dirname(members[0][0])})
    if image.endswith(".sif"):
        image = resolve(p["IN_DIR"], image)
        runtime = next((r for r in ("apptainer", "singularity") if subprocess.call(
            ["sh", "-c", "command -v %s" % r], stdout=subprocess.DEVNULL) == 0), None)
        if not runtime:
            raise InputError("apptainer/singularity not found (on HPCC: run on a development node)")
        cmd = [runtime, "exec", "--cleanenv"] + sum((["--bind", "%s:%s" % (b, b)] for b in binds), []) + [image, "L2FromDta", job]
    else:
        cmd = ["docker", "run", "--rm", "--platform", "linux/amd64", "--user", "%d:%d" % (os.getuid(), os.getgid())] \
            + sum((["-v", "%s:%s" % (b, b)] for b in binds), []) + [image, "L2FromDta", job]
    with open(os.path.join(out, "run_l2.log"), "w") as log:
        rc = subprocess.call(cmd, stdout=log, stderr=subprocess.STDOUT)
    if rc != 0:
        raise InputError("L2FromDta failed (exit %d): see %s" % (rc, os.path.join(out, "run_l2.log")))
    return image


def read_tsv(path):
    with open(path) as f:
        rows = [l.rstrip("\n").split("\t") for l in f]
    return [dict(zip(rows[0], r)) for r in rows[1:]]


def summarize_rows(out):
    """((dataset, flavor, flavor_name, Q), (L2 at max, x at max)) rows from l2_summary.tsv."""
    return [((int(r["dataset"]), int(r["flavor"]), r["flavor_name"], float(r["Q"])),
             (float(r["L2_at_max"]), float(r["x_at_max"]))) for r in read_tsv(os.path.join(out, "l2_summary.tsv"))]


def summarize(out, top):
    """l2_summary.tsv: per data set, flavor and Q, the largest |L2| over x and where it occurs."""
    best = {}
    for r in read_tsv(os.path.join(out, "dta_l2.tsv")):
        key = (int(r["dataset"]), int(r["flavor"]), r["flavor_name"], float(r["Q"]))
        v, x = float(r["L2"]), float(r["x"])
        if key not in best or abs(v) > abs(best[key][0]):
            best[key] = (v, x)
    rows = sorted(best.items(), key=lambda kv: (kv[0][1], kv[0][3], -abs(kv[1][0]), kv[0][0]))
    with open(os.path.join(out, "l2_summary.tsv"), "w") as f:
        f.write("dataset\tflavor\tflavor_name\tQ\tmax_abs_L2\tx_at_max\tL2_at_max\n")
        for (ds, fl, name, q), (v, x) in rows:
            f.write("%d\t%d\t%s\t%.10e\t%.10e\t%.10e\t%.10e\n" % (ds, fl, name, q, abs(v), x, v))
    shown = {}
    for (ds, fl, name, q), (v, x) in rows:
        shown.setdefault((fl, name, q), []).append((ds, v, x))
    for (fl, name, q), lst in shown.items():
        print("\nLargest |L2| for %s at Q = %g GeV (l2_summary.tsv):" % (name, q))
        print("  %-8s %12s %12s" % ("data set", "L2", "at x"))
        for ds, v, x in lst[:top]:
            print("  %-8d %12.4g %12.4g" % (ds, v, x))
    return rows


def plot(out, top, formats="png", interactive=False, x_scale="hybrid", x_split=0.1, latex=False):
    """L2 vs x for the `top` data sets of each flavor and Q: static figures in `formats`
    (png, pdf, ...) and, with interactive, a plotly .html (needs aCtive's src/plot/figstyle.py).
    x_scale: "hybrid" (log below x_split, linear above), "log" or "linear". latex: typeset with LaTeX."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        sys.path.insert(0, os.path.join(os.path.dirname(HERE), "plot"))
        import figstyle
        figstyle.mpl_style(latex)
    except ImportError:
        print("PLOT = Y needs matplotlib (conda environment cteq-active) and aCtive's src/plot: no figures made")
        return []
    data = {}
    for r in read_tsv(os.path.join(out, "dta_l2.tsv")):
        data.setdefault((r["flavor_name"], float(r["Q"])), {}).setdefault(int(r["dataset"]), []).append(
            (float(r["x"]), float(r["L2"])))
    files = []
    for (name, q), sets in sorted(data.items()):
        ranked = sorted(sets, key=lambda d: -max(abs(v) for _, v in sets[d]))[:top]
        all_x = [x for d in sets for x, _ in sets[d]]
        xs = figstyle.XScale(x_scale, min(all_x), max(all_x), float(x_split))
        fig, ax = plt.subplots(figsize=(7, 4.5))
        for d in ranked:
            pts = sorted(sets[d])
            ax.plot([x for x, _ in pts], [v for _, v in pts], label="E%d" % d)
        ax.axhline(0, color="0.6", lw=0.8)
        ax.set_xlabel("x")
        ax.set_ylabel("L2 sensitivity")
        ax.set_title("L2 sensitivity, %s, Q = %g GeV (top %d data sets)" % (name, q, len(ranked)))
        ax.legend(fontsize=8, ncol=2)
        figstyle.science_axes(ax)
        xs.apply(ax)
        fig.tight_layout()
        base = os.path.join(out, "l2_%s_Q%g.png" % (name, q))
        files += figstyle.save_figure(fig, base, formats)
        plt.close(fig)
        title = "L2 sensitivity, %s, Q = %g GeV (top %d data sets)" % (name, q, len(ranked))
        curves = [figstyle.series("E%d" % d, [x for x, _ in sorted(sets[d])], [v for _, v in sorted(sets[d])])
                  for d in ranked]
        data_file = figstyle.save_data(base, title, [figstyle.panel(curves, "", "x", "L2 sensitivity", xs, hlines=[0.0])],
                                       {"tool": "l2-sensitivity", "flavor": name, "Q_GeV": q, "source": "dta_l2.tsv",
                                        "datasets": ["E%d" % d for d in ranked]})
        files.append(data_file)
        if interactive:
            if not figstyle.plotly_available():
                print("INTERACTIVE = Y needs plotly (conda environment cteq-active): no .html made")
            else:                                 # the plotly figure is rebuilt from the figure data
                hl = figstyle.html_latex(latex)
                pf = figstyle.plotly_from_data(figstyle.load_data(data_file), hl)
                pf.update_layout(width=900, height=560, hovermode="closest")
                files.append(figstyle.save_html(pf, figstyle.html_path(base), hl))
    return files


def record_in_memory(p, prefix, members, engine, image, out, status, started, seconds, rows, env=None):
    try:
        import memory
    except ImportError:
        return
    try:
        inputs = [memory.file_entry("analysis_in", p["IN_FILE"]), memory.file_entry("set_dir", p["SET_DIR_ABS"])]
        outputs = [memory.file_entry("result", os.path.join(out, n)) for n in ("dta_l2.tsv", "dta_chi2.tsv", "l2_summary.tsv")
                   if os.path.isfile(os.path.join(out, n))]
        metrics = [{"dataset": "E%d" % ds, "quantity": "max_abs_L2_%s_Q%g" % (name, q), "point": None, "value": abs(v)}
                   for (ds, fl, name, q), (v, x) in rows]
        h = memory.sha256_json(["l2-dta", inputs[1].get("listing_sha256"), p["FLAVORS"], p["Q"],
                                p.get("X") or p["X_GRID"], p["DATASETS"]])
        env = env or {"where": "local", "engine": engine, "image": image,
                      "image_sha256": sha256(image) if image and image.endswith(".sif") and os.path.isfile(image) else None}
        rec = memory.record_run("l2-dta", status, inputs, outputs, metrics, env,
                                ["run_l2.py", memory.rel(p["IN_FILE"])], started, seconds,
                                analysis=os.path.splitext(os.path.basename(p["IN_FILE"]))[0], output_dir=out,
                                input_hash=h, extra={"set_prefix": prefix, "members": len(members)})
        print("[memory] %s %s" % ("already recorded as" if rec.get("duplicate") else "recorded", rec["id"]))
        return rec
    except Exception as e:
        print("[memory] not recorded: %s" % e)


def main(argv):
    args = [a for a in argv[1:] if not a.startswith("--")]
    dry = "--dry-run" in argv
    if len(args) != 1:
        print("usage: python3 run_l2.py l2.in [--dry-run]")
        return 2
    started, t0 = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0), time.time()
    try:
        p = read_input(args[0])
        p["SET_DIR_ABS"] = resolve(p["IN_DIR"], p["SET_DIR"])
        prefix, members = find_members(p["SET_DIR_ABS"], p.get("PREFIX"))
        flavors, flavor_notes = flavor_codes(p["FLAVORS"])
        p["FLAVORS"] = " ".join(map(str, flavors))        # codes: names and codes give the same analysis
        qs = numbers(p["Q"], float, "Q")
        xs = x_values(p)
        datasets = [] if p["DATASETS"].lower() == "all" else numbers(p["DATASETS"], int, "DATASETS")
        engine = p["ENGINE"].lower()
        if engine not in ("python", "container"):
            raise InputError("ENGINE must be python or container")
        totals, warnings = hessian_check(members)
        out = resolve(p["IN_DIR"], p["OUTPUT_DIR"])
    except (InputError, ValueError) as e:
        print("ERROR: %s" % e)
        return 1
    n = (len(members) - 1) // 2
    print("L2 sensitivity from .dta: %s" % p["IN_FILE"])
    print("  Set        : %s/%s.00 .. .%02d  (central + %d pairs)" % (p["SET_DIR_ABS"], prefix, len(members) - 1, n))
    print("  Central chi2 (sum over data sets) = %.3f ; members' chi2 - central: %.2f .. %.2f"
          % (totals[0], min(totals[1:]) - totals[0], max(totals[1:]) - totals[0]))
    for w in warnings + flavor_notes:
        print("  WARNING: %s" % w)
    print("  Flavors %s, Q %s GeV, %d x values, data sets: %s, engine: %s"
          % (", ".join(l2_dta.FLAVOR_NAMES[f] for f in flavors), " ".join("%g" % q for q in qs), len(xs),
             "all" if not datasets else " ".join(map(str, datasets)), engine))
    if dry:
        print("Dry run: inputs are valid; nothing was computed.")
        return 0
    os.makedirs(out, exist_ok=True)
    image = None
    try:
        if engine == "container":
            image = run_container(p, members, flavors, qs, xs, datasets, out)
        else:
            l2_dta.compute(members, flavors, qs, xs, datasets, out_prefix=os.path.join(out, "dta"))
    except (InputError, ValueError) as e:
        print("ERROR: %s" % e)
        record_in_memory(p, prefix, members, engine, image, out, "failed", started, round(time.time() - t0, 3), [])
        return 1
    rows = summarize(out, int(p["TOP"]))
    figs = plot(out, int(p["TOP"]), p["FORMATS"], p["INTERACTIVE"].upper() == "Y", p["X_SCALE"], p["X_SPLIT"],
                p["LATEX"].upper() == "Y") \
        if p["PLOT"].upper() == "Y" else []
    manifest = {"analysis_in": {"path": p["IN_FILE"], "sha256": sha256(p["IN_FILE"])}, "set_dir": p["SET_DIR_ABS"],
                "prefix": prefix, "members": len(members), "engine": engine, "image": image,
                "central_total_chi2": totals[0], "warnings": warnings}
    with open(os.path.join(out, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=1, sort_keys=True)
        f.write("\n")
    print("\nOutputs in %s:\n  dta_l2.tsv  dta_chi2.tsv  l2_summary.tsv  manifest.json%s"
          % (out, "".join("  " + os.path.relpath(f, out) for f in figs)))
    record_in_memory(p, prefix, members, engine, image, out, "ok", started, round(time.time() - t0, 3), rows)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
