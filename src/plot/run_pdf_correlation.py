#!/usr/bin/env python3
"""Correlation between two PDF flavors over the (x1, x2) plane, from the members of a Hessian set.

    python3 run_pdf_correlation.py corr.json             compute, write the table and the maps
    python3 run_pdf_correlation.py corr.json --dry-run   check the configuration and the set only

For each pair of flavors (a, b) and every x1, x2 of the grid:

    cos phi(x1, x2) = sum_i D_a,i(x1) D_b,i(x2) / ( |D_a(x1)| |D_b(x2)| )

with D_i = (f(i+) - f(i-)) / 2 for the eigenvector pairs of a Hessian set (members central, 1+, 1-, 2+, ...),
or D_i = f(i) - f(0) for a symmetric Hessian set: the same correlation cosine as ePump's CalcCorrelation
and LHAPDF's PDFSet::correlation. +1: the PDF uncertainties of f_a(x1) and f_b(x2) move together; -1: opposite;
0: unrelated. Monte Carlo (replica) sets are refused. f is x f(x, Q); the factor x cancels in the cosine.

Configuration (JSON; paths relative to the file):
    set          {"CT18NNLO": "pdfsets"} (LHAPDF set and the folder that contains it), or
                 {"CT18up": {"pds": folder, "prefix": "CT18ev"}} (CTEQ .pds members)
    pairs        [["g", "g"], ["g", "u"]]   flavors of plot-pdfs: g u d s c b ubar dbar sbar cbar bbar uv dv
    Q            scale in GeV (100); or Q1 and Q2 for flavor a and flavor b
    x            {"min": 1e-5, "max": 0.9, "n": 60, "scale": "hybrid" | "log" | "linear", "split": 0.1}
                 (the same grid and axes for x1 and x2; hybrid: log below split, linear above, split at the centre)
    output       "plots/pdf_correlation.png": the figures are <output>_<a>_<b>.<format>
    formats      ["png", "pdf", ...] (default: the extension of output)
    interactive  true: also <output>_<a>_<b>.html (plotly)
    contours     levels drawn as lines ([-0.7, 0.7]: |cos| > 0.7, strong correlation)
    title        text added to every figure title
    latex        true: typeset with LaTeX (real LaTeX in the static figures if installed; MathJax in the .html)

Outputs: <output>.tsv (flavor_a, flavor_b, Q1, Q2, x1, x2, cos; %.10e, fixed order: the numbers to report),
the figures, and figure_data/<figure>.data.json for each (figstyle). The printed table gives cos phi at
x = 0.001, 0.01, 0.1, 0.5 (computed there, not interpolated). Same inputs, same bytes.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

KEYS = {"set", "pairs", "Q", "Q1", "Q2", "x", "output", "formats", "interactive", "contours", "title", "latex"}
X_DEFAULT = {"min": 1e-5, "max": 0.9, "n": 60, "scale": "hybrid", "split": 0.1}
PRINT_X = (1e-3, 1e-2, 0.1, 0.5)
LABELS = {"g": "g", "u": "u", "d": "d", "s": "s", "c": "c", "b": "b", "ubar": r"\bar{u}", "dbar": r"\bar{d}",
          "sbar": r"\bar{s}", "cbar": r"\bar{c}", "bbar": r"\bar{b}", "uv": "u_v", "dv": "d_v"}


class ConfigError(ValueError):
    pass


def read_config(path):
    with open(path) as f:
        cfg = json.load(f)
    base = os.path.dirname(os.path.abspath(path))
    unknown = sorted(set(cfg) - KEYS)
    if unknown:
        raise ConfigError("unknown key(s) %s; keys: %s" % (unknown, ", ".join(sorted(KEYS))))
    if not isinstance(cfg.get("set"), dict) or len(cfg["set"]) != 1:
        raise ConfigError('"set" must name one set: {"CT18NNLO": "pdfsets"} or {"name": {"pds": folder}}')
    name, where = next(iter(cfg["set"].items()))
    if isinstance(where, dict):
        where = dict(where, pds=os.path.join(base, os.path.expanduser(os.path.expandvars(where.get("pds", "")))))
    else:
        where = os.path.join(base, os.path.expanduser(os.path.expandvars(where)))
    pairs = cfg.get("pairs")
    if not pairs or not all(isinstance(p, list) and len(p) == 2 for p in pairs):
        raise ConfigError('"pairs" must be a list of [flavor a, flavor b], e.g. [["g", "u"]]')
    bad = sorted({f for p in pairs for f in p if f not in LABELS})
    if bad:
        raise ConfigError("unknown flavor(s) %s; use %s (names, not LHAPDF or ePump codes)" % (bad, " ".join(LABELS)))
    q1 = float(cfg.get("Q1", cfg.get("Q", 100.0)))
    q2 = float(cfg.get("Q2", cfg.get("Q", 100.0)))
    if "Q" in cfg and ("Q1" in cfg or "Q2" in cfg):
        raise ConfigError('give "Q", or "Q1" and "Q2", not both')
    if min(q1, q2) <= 0:
        raise ConfigError("Q must be positive")
    xs = dict(X_DEFAULT, **cfg.get("x", {}))
    if set(xs) - set(X_DEFAULT):
        raise ConfigError('"x" keys: min, max, n, scale, split')
    xs["scale"] = {"lin": "linear"}.get(xs["scale"], xs["scale"])
    if not 0 < float(xs["min"]) < float(xs["max"]) <= 1 or int(xs["n"]) < 2 or \
            xs["scale"] not in ("hybrid", "log", "linear") or float(xs["split"]) <= 0:
        raise ConfigError('"x" needs 0 < min < max <= 1, n >= 2, scale "hybrid", "log" or "linear", and split > 0')
    output = os.path.join(base, cfg.get("output", "plots/pdf_correlation.png"))
    return {"name": name, "where": where, "pairs": [tuple(p) for p in pairs], "Q1": q1, "Q2": q2,
            "x": {"min": float(xs["min"]), "max": float(xs["max"]), "n": int(xs["n"]), "scale": xs["scale"],
                  "split": float(xs["split"])},
            "output": output, "formats": cfg.get("formats"), "interactive": bool(cfg.get("interactive", False)),
            "contours": [float(c) for c in cfg.get("contours", [-0.7, 0.7])], "title": cfg.get("title", ""),
            "latex": bool(cfg.get("latex", False))}


def load_set(name, where):
    """(members, kind): kind is 'hessian' (pairs) or 'symmhessian'; replica sets are refused."""
    import pdfplot
    if isinstance(where, dict):
        return list(pdfplot.load_pds(where, name)), "hessian"
    members = pdfplot.load_pdfs(name, where)
    kind = members[0].set().errorType.lower()
    if kind not in ("hessian", "symmhessian"):
        raise ConfigError("%s has error type %r: the correlation cosine here needs a Hessian set (hessian or "
                          "symmhessian); a replica set needs the replica (Pearson) correlation" % (name, kind))
    if kind == "hessian" and len(members) % 2 == 0:
        raise ConfigError("%s has %d members; a Hessian set has 2N+1" % (name, len(members)))
    return members, kind


def deltas(members, kind, flavor, xs, q):
    """D[i][k]: the change of x f(x_k, q) along eigenvector direction i."""
    import numpy as np
    import pdfplot
    pids = pdfplot.FLAVORS[flavor]
    f = np.array([[sum(w * m.xfxQ(pid, float(x), q) for pid, w in pids.items()) for x in xs] for m in members])
    if kind == "hessian":
        return (f[2::2] - f[1::2]) / 2.0
    return f[1:] - f[0]


def cosines(da, db):
    """cos[k2][k1] between flavor a at x1[k1] and flavor b at x2[k2] (NaN where a norm vanishes)."""
    import numpy as np
    na, nb = np.sqrt((da ** 2).sum(axis=0)), np.sqrt((db ** 2).sum(axis=0))
    with np.errstate(divide="ignore", invalid="ignore"):
        c = (db.T @ da) / np.outer(nb, na)
    c[~np.isfinite(c)] = np.nan
    return np.clip(c, -1.0, 1.0)


def axis(x):
    import figstyle
    return figstyle.XScale(x["scale"], x["min"], x["max"], x["split"])


def grid(x):
    return axis(x).grid(x["n"])


def figure_name(output, a, b):
    base, ext = os.path.splitext(output)
    return "%s_%s_%s%s" % (base, a, b, ext or ".png")


def draw(cfg, a, b, xs, c, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import figstyle
    figstyle.mpl_style(cfg["latex"])
    fig, ax = plt.subplots(figsize=(5.6, 4.6))
    mesh = ax.pcolormesh(xs, xs, c, cmap="RdBu_r", vmin=-1, vmax=1, shading="nearest", rasterized=True)
    if cfg["contours"]:
        ax.contour(xs, xs, c, levels=sorted(cfg["contours"]), colors="black", linewidths=0.8,
                   linestyles=["--" if v < 0 else "-" for v in sorted(cfg["contours"])])
    ax.set_xlabel("$x_1$  (%s, Q = %g GeV)" % (a, cfg["Q1"]))
    ax.set_ylabel("$x_2$  (%s, Q = %g GeV)" % (b, cfg["Q2"]))
    figstyle.science_axes(ax)
    axis(cfg["x"]).apply(ax, "x")
    axis(cfg["x"]).apply(ax, "y")
    bar = fig.colorbar(mesh, ax=ax)
    bar.set_label(r"$\cos\phi$")
    ax.set_title(title(cfg, a, b), fontsize=10)
    files = figstyle.save_figure(fig, path, cfg["formats"])
    plt.close(fig)
    return files


def title(cfg, a, b):
    q = "Q = %g GeV" % cfg["Q1"] if cfg["Q1"] == cfg["Q2"] else "Q1 = %g, Q2 = %g GeV" % (cfg["Q1"], cfg["Q2"])
    t = r"$\cos\phi$: $%s(x_1)$ vs $%s(x_2)$, %s, %s" % (LABELS[a], LABELS[b], cfg["name"], q)
    return t + (" — " + cfg["title"] if cfg["title"] else "")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("config", help="correlation configuration (.json)")
    ap.add_argument("--dry-run", action="store_true", help="check the configuration and the set only")
    a = ap.parse_args(argv)
    try:
        cfg = read_config(a.config)
        members, kind = load_set(cfg["name"], cfg["where"])
    except (OSError, ValueError) as e:
        print("ERROR: %s" % e)
        return 1
    n_ev = (len(members) - 1) // 2 if kind == "hessian" else len(members) - 1
    print("PDF correlation: %s (%s, %d eigenvector directions), pairs %s, Q1 = %g, Q2 = %g GeV, %d x %d grid"
          % (cfg["name"], kind, n_ev, " ".join("%s-%s" % p for p in cfg["pairs"]), cfg["Q1"], cfg["Q2"],
             cfg["x"]["n"], cfg["x"]["n"]))
    if a.dry_run:
        print("Dry run: the configuration and the set are valid; nothing was computed.")
        return 0

    import numpy as np
    import figstyle
    xs = grid(cfg["x"])
    px = np.array(PRINT_X)
    cache = {}

    def d(flavor, q, points):
        key = (flavor, q, id(points))
        if key not in cache:
            cache[key] = deltas(members, kind, flavor, points, q)
        return cache[key]

    table = os.path.splitext(cfg["output"])[0] + ".tsv"
    os.makedirs(os.path.dirname(table), exist_ok=True)
    files, html_latex = [], None
    with open(table, "w") as t:
        t.write("flavor_a\tflavor_b\tQ1\tQ2\tx1\tx2\tcos\n")
        for fa, fb in cfg["pairs"]:
            c = cosines(d(fa, cfg["Q1"], xs), d(fb, cfg["Q2"], xs))
            for k1, x1 in enumerate(xs):
                for k2, x2 in enumerate(xs):
                    t.write("%s\t%s\t%.10e\t%.10e\t%.10e\t%.10e\t%s\n" % (fa, fb, cfg["Q1"], cfg["Q2"], x1, x2,
                            "nan" if np.isnan(c[k2, k1]) else "%.10e" % c[k2, k1]))
            path = figure_name(cfg["output"], fa, fb)
            files += draw(cfg, fa, fb, xs, c, path)
            panel = figstyle.map_panel(xs, xs, c, title(cfg, fa, fb), "$x_1$ (%s)" % fa, "$x_2$ (%s)" % fb, r"$\cos\phi$",
                                       axis(cfg["x"]), axis(cfg["x"]), (-1, 1), cfg["contours"])
            data = figstyle.save_data(path, title(cfg, fa, fb), [panel],
                                      {"tool": "pdf-correlation", "set": cfg["name"], "flavor_a": fa, "flavor_b": fb,
                                       "Q1_GeV": cfg["Q1"], "Q2_GeV": cfg["Q2"], "error_type": kind,
                                       "source": os.path.basename(table)})
            files.append(data)
            if cfg["interactive"] and figstyle.plotly_available():
                hl = html_latex if html_latex is not None else figstyle.html_latex(cfg["latex"])
                html_latex = hl                                        # warn once, not once per pair
                files.append(figstyle.save_html(figstyle.plotly_from_data(figstyle.load_data(data), hl),
                                                figstyle.html_path(path), hl))
            elif cfg["interactive"]:
                print("  (interactive: plotly is not installed; no .html written)")
            # numbers to quote: computed at these x values, not interpolated from the grid
            cp = cosines(d(fa, cfg["Q1"], px), d(fb, cfg["Q2"], px))
            print("\n[%s(x1) - %s(x2)]  cos phi   (rows x2, columns x1)" % (fa, fb))
            print("  x2 \\ x1  " + "".join("%10g" % v for v in px))
            for k2, x2 in enumerate(px):
                print("  %-8g " % x2 + "".join("%10s" % ("n/a" if np.isnan(v) else "%+.3f" % v) for v in cp[k2]))
            finite = c[np.isfinite(c)]
            if finite.size:
                print("  over the grid: min %+.3f, max %+.3f; |cos| > 0.7 on %.0f%% of the plane"
                      % (finite.min(), finite.max(), 100.0 * (np.abs(finite) > 0.7).mean()))
    files.insert(0, table)
    print()
    for f in files:
        print("Saved", f)
    return 0


if __name__ == "__main__":
    sys.exit(main())
