#!/usr/bin/env python3
"""
Rescale the members of a Hessian LHAPDF set to a common tolerance, and check how symmetric its eigenvector pairs are.

    hessian_rescale.py set SET_DIR TSV --output NEW_SET_DIR       new set: f0 + s (f - f0), s from the TSV
    hessian_rescale.py symmetry SET_DIR --output sym.tsv [--profile prof.tsv] [--q 100] [--xmin 1e-4] [--xmax 0.9]
    hessian_rescale.py plot-map sym.tsv [sym2.tsv] --output plots/symmetry.png
    hessian_rescale.py plot-profile prof.tsv [prof2.tsv] --pair 1 33 --output plots/profile.png [--flavors g u d s]

`set`: TSV is the table of `hessian_tolerance.py measure` (its s column). Each member with an s becomes

    f~ = f0 + s (f - f0)          on every stored value x f(x, Q) of every subgrid

where f0 is member 0. Member 0 is copied byte for byte; a member without s (delta <= 0) is copied unchanged, with a
warning. The new folder's name is the new set's name; an existing folder is never overwritten. The .info is
copied with SetDesc extended and SetIndex dropped; NumMembers, ErrorType and ErrorConfLevel are kept (the
confidence level is not revalidated for the new tolerance: say so). rescaling_map.txt lists s per member. The
grids are written with %.16e: a member that differs little from f0 keeps (f~ - f0) / (f - f0) = s to ~1e-12.

`symmetry`: for each pair i (members 2i-1 = +, 2i = -) and each flavor, at the grid node nearest --q,

    M_i = (f+ + f-)/2 - f0      shift of the pair midpoint from the central PDF
    D_i = (f+ - f-)/2           half the distance between the members (what the symmetric Hessian formula uses)
    R_i = rms(M_i) / rms(D_i)   over the x nodes in [xmin, xmax], equal weights

R near 0: mirror-symmetric pair; R ~ 1: one member near f0; R > 1: both members on the same side. All on the stored
x f(x, Q). --profile also writes M_i and D_i at every x node (for plot-profile). Several subgrids (flavor
thresholds, as in DragonWell's sets) are fine: the subgrid holding the Q node is used.

Flavors by name: g u d s c b ubar dbar sbar cbar bbar (the grid's PDG codes, 21 or 0 for the gluon, are mapped).
Tables in %.10e, fixed order, no timestamps; figures through figstyle with figure_data. Needs NumPy (and
matplotlib for the plots). Method: docs/hessian_tolerance.md.
"""
import argparse
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "plot"))

FLAVORS = {"g": 21, "u": 2, "d": 1, "s": 3, "c": 4, "b": 5, "ubar": -2, "dbar": -1, "sbar": -3, "cbar": -4,
           "bbar": -5}
NAME_OF = {v: k for k, v in FLAVORS.items()}
LABELS = {"g": "g", "u": "u", "d": "d", "s": "s", "c": "c", "b": "b", "ubar": r"\bar{u}", "dbar": r"\bar{d}",
          "sbar": r"\bar{s}", "cbar": r"\bar{c}", "bbar": r"\bar{b}"}
ORDER = ("g", "u", "d", "s", "c", "b", "ubar", "dbar", "sbar", "cbar", "bbar")
SYM_COLUMNS = ("pair", "flavor", "rms_M", "rms_D", "ratio")
PROFILE_COLUMNS = ("pair", "flavor", "x", "M", "D")


RED_PROFILE, BLUE_PROFILE = "#A14222", "#155B8F"


class RescaleError(ValueError):
    pass


# --------------------------------------------------------------------------- LHAPDF grids

def read_grid(path):
    """(header lines, [(x, q, pdg codes, values (nx*nq, nf))]) of an lhagrid1 file; x is the slow index."""
    import numpy as np
    from io import StringIO
    with open(path) as f:
        parts = f.read().split("\n---")
    header = parts[0].strip().splitlines()
    if not any(h.strip() == "Format: lhagrid1" for h in header) or parts[-1].strip():
        raise RescaleError("%s: not an lhagrid1 file (header or the final ---)" % path)
    blocks = []
    for part in parts[1:-1]:
        lines = part.strip().splitlines()
        if len(lines) < 4:
            raise RescaleError("%s: incomplete subgrid" % path)
        x = np.array(lines[0].split(), float)
        q = np.array(lines[1].split(), float)
        codes = [int(v) for v in lines[2].split()]
        values = np.loadtxt(StringIO("\n".join(lines[3:])), ndmin=2)
        if values.shape != (len(x) * len(q), len(codes)) or not np.isfinite(values).all():
            raise RescaleError("%s: subgrid of %d x %d x %d values has shape %s" % (path, len(x), len(q), len(codes),
                                                                                    values.shape))
        blocks.append((x, q, codes, values))
    if not blocks:
        raise RescaleError("%s: no subgrids" % path)
    return header, blocks


def same_coordinates(a, b):
    import numpy as np
    return len(a) == len(b) and all(np.array_equal(p[0], r[0]) and np.array_equal(p[1], r[1]) and p[2] == r[2]
                                    for p, r in zip(a, b))


def find_members(set_dir):
    """(set name, .info path, {member: .dat path}) of an LHAPDF set folder (NAME_0000.dat or NAME.00.dat)."""
    infos = sorted(f for f in os.listdir(set_dir) if f.endswith(".info"))
    if len(infos) != 1:
        raise RescaleError("%s: expected one .info file, found %d" % (set_dir, len(infos)))
    name = infos[0][:-len(".info")]
    pattern = re.compile(re.escape(name) + r"[._](\d+)\.dat$")
    members = {}
    for f in sorted(os.listdir(set_dir)):
        m = pattern.match(f)
        if m:
            member = int(m.group(1))
            if member in members:
                raise RescaleError("%s: member %d appears twice" % (set_dir, member))
            members[member] = os.path.join(set_dir, f)
    if 0 not in members:
        raise RescaleError("%s: no central member 0" % set_dir)
    return name, os.path.join(set_dir, infos[0]), members


def info_value(info_path, key):
    with open(info_path) as f:
        for line in f:
            if line.split(":", 1)[0].strip() == key:
                return line.split(":", 1)[1].strip()
    return None


# --------------------------------------------------------------------------- rescaling

def read_scales(tsv):
    """({member: s or None}, meta) from a table of hessian_tolerance.py measure."""
    import hessian_tolerance
    meta, rows = hessian_tolerance.read_tsv(tsv)
    scales = {}
    for r in rows:
        scales[int(r["member"])] = float(r["s"]) if r["s"] else None
    return scales, meta


def write_grid(path, header, blocks, values):
    import numpy as np
    with open(path, "x") as f:
        f.write("\n".join(header) + "\n---\n")
        for (x, q, codes, _), v in zip(blocks, values):
            f.write(" ".join("%.16e" % a for a in x) + "\n")
            f.write(" ".join("%.16e" % a for a in q) + "\n")
            f.write(" ".join(str(c) for c in codes) + "\n")
            np.savetxt(f, v, fmt="%.16e")
            f.write("---\n")


def rescale_set(set_dir, tsv, output):
    """Write the rescaled set in a staging folder, then move it into place. Returns a summary."""
    import numpy as np
    name, info, members = find_members(set_dir)
    scales, meta = read_scales(tsv)
    if set(scales) != set(members):
        raise RescaleError("%s has members %s..%s (%d), the set %d: they must be the same"
                           % (tsv, min(scales), max(scales), len(scales), len(members)))
    if os.path.exists(output):
        raise RescaleError("%s exists; an existing set is never overwritten" % output)
    new = os.path.basename(os.path.normpath(output))
    if new in ("", ".", "..") or new == name:
        raise RescaleError("the new set needs its own name (the output folder name), not %r" % new)
    parent = os.path.dirname(os.path.abspath(output))
    os.makedirs(parent, exist_ok=True)
    staging = os.path.join(parent, "." + new + ".partial")
    if os.path.exists(staging):
        shutil.rmtree(staging)
    os.makedirs(staging)
    rescaled, unchanged = [], []
    try:
        _, central = read_grid(members[0])
        shutil.copyfile(members[0], os.path.join(staging, "%s_0000.dat" % new))
        for member in sorted(members):
            if member == 0:
                continue
            dest = os.path.join(staging, "%s_%04d.dat" % (new, member))
            s = scales[member]
            if s is None:
                shutil.copyfile(members[member], dest)
                unchanged.append(member)
                continue
            header, blocks = read_grid(members[member])
            if not same_coordinates(central, blocks):
                raise RescaleError("%s: x, Q or flavors differ from member 0" % members[member])
            values = [c[3] + s * (b[3] - c[3]) for c, b in zip(central, blocks)]
            if not all(np.isfinite(v).all() for v in values):
                raise RescaleError("%s: rescaling gave non-finite values" % members[member])
            write_grid(dest, header, blocks, values)
            rescaled.append(member)
        target = meta.get("target delta chi2 (T^2)")
        with open(info) as f, open(os.path.join(staging, new + ".info"), "w") as out:
            for line in f:
                key = line.split(":", 1)[0].strip()
                if key == "SetIndex":
                    continue
                if key == "SetDesc":
                    desc = line.split(":", 1)[1].strip().strip("'\"")
                    line = "SetDesc: '%s; members rescaled to delta chi2 = %s (%s)'\n" % (desc, target,
                                                                                          meta.get("column"))
                out.write(line if line.endswith("\n") else line + "\n")
        with open(os.path.join(staging, "rescaling_map.txt"), "w") as f:
            f.write("# rescaled from %s with s of %s\n" % (name, os.path.basename(tsv)))
            f.write("# column %s, target delta chi2 (T^2) %s; member s (unchanged: copied as it was)\n"
                    % (meta.get("column"), target))
            f.write("0 central\n")
            for member in sorted(members)[1:]:
                f.write("%d %s\n" % (member, "unchanged" if scales[member] is None else "%.10e" % scales[member]))
        os.rename(staging, output)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    n_info = info_value(info, "NumMembers")
    return {"name": name, "new": new, "rescaled": rescaled, "unchanged": unchanged, "members": len(members),
            "num_members_info": n_info, "cl": info_value(info, "ErrorConfLevel"),
            "error_type": info_value(info, "ErrorType")}


# --------------------------------------------------------------------------- symmetry

def node_cube(blocks, q_value):
    """(x, Q node, codes, values (nx, nf)) at the Q node nearest q_value, from the subgrid that holds it
    (at a threshold shared by two subgrids, the upper one)."""
    import numpy as np
    best = None
    for k, (x, q, codes, values) in enumerate(blocks):
        iq = int(np.argmin(np.abs(np.log(q / q_value))))
        dist = abs(np.log(q[iq] / q_value))
        if best is None or dist < best[0] - 1e-12 or (abs(dist - best[0]) <= 1e-12):
            best = (dist, k, iq)
    _, k, iq = best
    x, q, codes, values = blocks[k]
    return x, float(q[iq]), codes, values.reshape(len(x), len(q), len(codes))[:, iq, :]


def code_index(codes):
    """{flavor name: column} for the flavors present (gluon as 21 or 0)."""
    out = {}
    for j, c in enumerate(codes):
        name = "g" if c in (21, 0) else NAME_OF.get(c)
        if name and name not in out:
            out[name] = j
    return out


def symmetry(set_dir, q_value=100.0, xmin=1e-4, xmax=0.9, pairs=None):
    import numpy as np
    name, _, members = find_members(set_dir)
    last = max(members)
    if pairs is None:
        if last % 2 or sorted(members) != list(range(last + 1)):
            raise RescaleError("%s: members are not 0..2N; give --pairs" % set_dir)
        pairs = last // 2
    missing = [m for m in range(2 * pairs + 1) if m not in members]
    if missing:
        raise RescaleError("%s: missing members %s" % (set_dir, missing[:10]))
    _, blocks0 = read_grid(members[0])
    x, qnode, codes, f0 = node_cube(blocks0, q_value)
    cols = code_index(codes)
    flavors = [f for f in ORDER if f in cols]
    sel = (x >= xmin) & (x <= xmax)
    if not sel.any():
        raise RescaleError("no x node in [%g, %g]" % (xmin, xmax))
    M, D = [], []
    for i in range(1, pairs + 1):
        cubes = []
        for member in (2 * i - 1, 2 * i):
            _, blocks = read_grid(members[member])
            if not same_coordinates(blocks0, blocks):
                raise RescaleError("%s: x, Q or flavors differ from member 0" % members[member])
            cubes.append(node_cube(blocks, q_value)[3])
        plus, minus = cubes
        M.append(0.5 * (plus + minus) - f0)
        D.append(0.5 * (plus - minus))
    idx = [cols[f] for f in flavors]
    M, D = np.array(M)[:, :, idx], np.array(D)[:, :, idx]
    rms_m = np.sqrt((M[:, sel, :] ** 2).mean(axis=1))
    rms_d = np.sqrt((D[:, sel, :] ** 2).mean(axis=1))
    return {"name": name, "q": qnode, "x": x, "sel": sel, "flavors": flavors, "M": M, "D": D,
            "rms_M": rms_m, "rms_D": rms_d, "pairs": pairs, "xmin": xmin, "xmax": xmax}


def write_symmetry(path, r, set_dir, q_asked):
    x = r["x"][r["sel"]]
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w") as f:
        f.write("# aCtive hessian-rescale symmetry: M = (f+ + f-)/2 - f0, D = (f+ - f-)/2 on x f(x,Q); "
                "ratio = rms(M) / rms(D)\n")
        f.write("# set: %s\n# input: %s\n" % (r["name"], os.path.abspath(set_dir)))
        f.write("# Q: %.10e (grid node nearest %g GeV)\n" % (r["q"], q_asked))
        f.write("# x range: %.10e to %.10e (%d nodes, equal weights)\n" % (x[0], x[-1], len(x)))
        f.write("\t".join(SYM_COLUMNS) + "\n")
        for i in range(r["pairs"]):
            for j, fl in enumerate(r["flavors"]):
                m, d = r["rms_M"][i, j], r["rms_D"][i, j]
                f.write("%d\t%s\t%.10e\t%.10e\t%s\n" % (i + 1, fl, m, d, "%.10e" % (m / d) if d > 0 else ""))


def write_profile(path, r, set_dir):
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w") as f:
        f.write("# aCtive hessian-rescale profile: M = (f+ + f-)/2 - f0 and D = (f+ - f-)/2 on x f(x,Q)\n")
        f.write("# set: %s\n# input: %s\n" % (r["name"], os.path.abspath(set_dir)))
        f.write("# Q: %.10e\n" % r["q"])
        f.write("\t".join(PROFILE_COLUMNS) + "\n")
        for i in range(r["pairs"]):
            for j, fl in enumerate(r["flavors"]):
                for k, xv in enumerate(r["x"]):
                    f.write("%d\t%s\t%.10e\t%.10e\t%.10e\n" % (i + 1, fl, xv, r["M"][i, k, j], r["D"][i, k, j]))


def read_table(path, columns):
    """(meta, rows) of a symmetry or profile TSV."""
    meta, rows, header = {}, [], None
    with open(path) as f:
        for line in f:
            line = line.rstrip("\n")
            if line.startswith("# ") and ": " in line:
                k, v = line[2:].split(": ", 1)
                meta[k] = v
            elif line.startswith("#") or not line.strip():
                continue
            elif header is None:
                header = line.split("\t")
                if tuple(header) != columns:
                    raise RescaleError("%s: expected columns %s" % (path, "\t".join(columns)))
            else:
                rows.append(dict(zip(header, line.split("\t"))))
    if header is None:
        raise RescaleError("%s: no table" % path)
    return meta, rows


def report_symmetry(r, worst=8):
    """The numbers to quote: R per flavor for the first pairs, and the largest R overall."""
    import numpy as np
    print("Pair symmetry of %s at Q = %.4g GeV, x in [%.3g, %.3g] (%d nodes): %d pairs, flavors %s"
          % (r["name"], r["q"], r["x"][r["sel"]][0], r["x"][r["sel"]][-1], int(r["sel"].sum()), r["pairs"],
             " ".join(r["flavors"])))
    ratio = np.where(r["rms_D"] > 0, r["rms_M"] / np.where(r["rms_D"] > 0, r["rms_D"], 1), np.nan)
    shown = [f for f in ("g", "u", "d", "s") if f in r["flavors"]]
    print("  R = rms(M)/rms(D)   pair " + " ".join("%8s" % f for f in shown))
    for i in range(r["pairs"]):
        print("                     %4d " % (i + 1) + " ".join(
            "%8s" % ("n/a" if np.isnan(ratio[i, r["flavors"].index(f)]) else "%.3f" % ratio[i, r["flavors"].index(f)])
            for f in shown))
    flat = [(ratio[i, j], i + 1, f) for i in range(r["pairs"]) for j, f in enumerate(r["flavors"])
            if not np.isnan(ratio[i, j])]
    flat.sort(reverse=True)
    above = sum(1 for v, _, _ in flat if v > 1)
    print("  %d of %d (pair, flavor) cells have R > 1; largest: %s" % (
        above, len(flat), ", ".join("pair %d %s %.3f" % (p, f, v) for v, p, f in flat[:worst])))


# --------------------------------------------------------------------------- figures

def _finish(fig, path, title, panels, meta, formats, interactive, latex):
    import matplotlib.pyplot as plt
    import figstyle
    out = figstyle.save_figure(fig, path, formats)
    plt.close(fig)
    data = figstyle.save_data(path, title, panels, meta)
    out.append(data)
    if interactive and figstyle.plotly_available():
        hl = figstyle.html_latex(latex)
        out.append(figstyle.save_html(figstyle.plotly_from_data(figstyle.load_data(data), hl),
                                      figstyle.html_path(path), hl))
    elif interactive:
        print("  (interactive: plotly is not installed; no .html written)")
    return out


def plot_map(tsvs, output, formats=None, interactive=False, title=None, latex=False):
    """One pair x flavor map of R per TSV (same Q and x range), shared log color scale."""
    import numpy as np
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LogNorm
    import figstyle
    tables = [read_table(t, SYM_COLUMNS) for t in tsvs]
    keys = {(m.get("Q", "").split(" ")[0], m.get("x range", "").split(" (")[0]) for m, _ in tables}
    if len(keys) != 1:
        raise RescaleError("the tables use different Q or x ranges; make them with the same --q, --xmin, --xmax")
    figstyle.mpl_style(latex)
    name = title or "Pair symmetry of the Hessian members"
    fig, axes = plt.subplots(len(tables), 1, figsize=(10, 2.6 * len(tables) + 1.0), squeeze=False, sharex=True)
    cmap = plt.get_cmap("viridis").with_extremes(bad="0.85")      # gray: rms(D) = 0, no ratio
    norm = LogNorm(vmin=1e-2, vmax=10)
    panels, image = [], None
    for k, ((meta, rows), ax) in enumerate(zip(tables, axes[:, 0])):
        pairs = sorted({int(r["pair"]) for r in rows})
        flavors = [f for f in ORDER if any(r["flavor"] == f for r in rows)]
        z = np.full((len(flavors), len(pairs)), np.nan)
        for r in rows:
            if r["ratio"]:
                z[flavors.index(r["flavor"]), pairs.index(int(r["pair"]))] = float(r["ratio"])
        image = ax.pcolormesh(np.arange(len(pairs) + 1) + pairs[0] - 0.5, np.arange(len(flavors) + 1) - 0.5,
                              np.ma.masked_invalid(z), cmap=cmap, norm=norm)
        ax.set_ylim(len(flavors) - 0.5, -0.5)
        ax.set_yticks(range(len(flavors)))
        ax.set_yticklabels(["$%s$" % LABELS[f] for f in flavors])
        ax.set_title(meta.get("set", ""), loc="left", fontsize=10)
        ax.tick_params(which="both", direction="out")
        panels.append(figstyle.map_panel(pairs, list(range(len(flavors))), z.tolist(), meta.get("set", ""),
                                         "eigenvector pair", "flavor (%s)" % " ".join(flavors),
                                         "rms(M)/rms(D)", row=k))
    axes[-1, 0].set_xlabel("eigenvector pair")
    bar = fig.colorbar(image, ax=axes[:, 0], pad=0.01, extend="both")
    bar.set_label(r"$\mathrm{rms}(M_i)/\mathrm{rms}(D_i)$")
    bar.ax.axhline(1, color="white", linewidth=1.2)
    meta0 = tables[0][0]
    xr = meta0["x range"].split(" (")[0].split(" to ")
    fig.suptitle("%s\nQ = %.4g GeV, x from %.3g to %.3g" % (name, float(meta0["Q"].split(" ")[0]), float(xr[0]),
                                                           float(xr[1])), fontsize=10)
    return _finish(fig, output, name, panels, {"tool": "hessian-rescale", "figure": "symmetry map",
                                               "sources": [os.path.basename(t) for t in tsvs]},
                   formats, interactive, latex)


def plot_profile(tsvs, pairs, flavors, output, formats=None, interactive=False, title=None, latex=False,
                 x_scale="hybrid", xmin=1e-5):
    """One figure per pair: a panel per flavor with the band +-|D| of the first table and M of every table."""
    import numpy as np
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import figstyle
    styles = (("#1a1a1a", "-", 1.5), (RED_PROFILE, "--", 1.3), (BLUE_PROFILE, ":", 1.5))
    if len(tsvs) > len(styles):
        raise RescaleError("at most %d profile tables" % len(styles))
    tables = []
    for t in tsvs:
        meta, rows = read_table(t, PROFILE_COLUMNS)
        data = {}
        for r in rows:
            data.setdefault((int(r["pair"]), r["flavor"]), []).append((float(r["x"]), float(r["M"]), float(r["D"])))
        tables.append((meta, {k: np.array(v) for k, v in data.items()}))
    if len({m.get("Q") for m, _ in tables}) != 1:
        raise RescaleError("the profile tables use different Q nodes; make them with the same --q")
    q = float(tables[0][0]["Q"])
    bad = [f for f in flavors if f not in FLAVORS]
    if bad:
        raise RescaleError("unknown flavor(s) %s; use %s" % (bad, " ".join(ORDER)))
    axis = figstyle.XScale(x_scale, xmin=xmin, xmax=1.0)
    figstyle.mpl_style(latex)
    base, ext = os.path.splitext(output)
    files = []
    for pair in pairs:
        cols = 2 if len(flavors) > 1 else 1
        nrows = -(-len(flavors) // cols)
        fig, axes = plt.subplots(nrows, cols, figsize=(5.6 * cols, 2.8 * nrows + 0.9), squeeze=False)
        panels = []
        for n, fl in enumerate(flavors):
            ax = axes[n // cols, n % cols]
            for meta, data in tables:
                if (pair, fl) not in data:
                    raise RescaleError("no pair %d, flavor %s in a profile table (set %s)" % (pair, fl, meta.get("set")))
            x, _, d = tables[0][1][(pair, fl)].T
            keep = x >= xmin
            ax.fill_between(x[keep], -np.abs(d[keep]), np.abs(d[keep]), color="0.86", linewidth=0,
                            label=r"$\pm|D_i|$ (%s)" % tables[0][0].get("set"))
            ax.axhline(0, color="0.55", linewidth=0.8)
            top = np.abs(d[keep]).max() if keep.any() else 1
            series = [figstyle.series("+-|D| (%s)" % tables[0][0].get("set"), x[keep], np.zeros(keep.sum()),
                                      -np.abs(d[keep]), np.abs(d[keep]), color="#bbbbbb")]
            for (meta, data), (color, style, width) in zip(tables, styles):
                xs, m, _ = data[(pair, fl)].T
                k = xs >= xmin
                ax.plot(xs[k], m[k], color=color, linestyle=style, linewidth=width, label=r"$M_i$ (%s)" % meta.get("set"))
                top = max(top, np.abs(m[k]).max() if k.any() else 0)
                series.append(figstyle.series("M (%s)" % meta.get("set"), xs[k], m[k], color=color))
            axis.apply(ax, "x")
            ax.set_ylim(-1.2 * top, 1.2 * top) if top > 0 else None
            ax.text(0.97, 0.92, "$%s$" % LABELS[fl], transform=ax.transAxes, ha="right", va="top", fontsize=13)
            figstyle.science_axes(ax)
            axis.apply(ax, "x")
            ax.set_xlabel("$x$")
            if n == 0:
                ax.legend(loc="lower left", fontsize=8, frameon=True, facecolor="white", edgecolor="none",
                          framealpha=0.9)
            panels.append(figstyle.panel(series, fl, "x", "x f(x,Q) difference", axis, hlines=[0],
                                         row=n // cols, col=n % cols))
        for n in range(len(flavors), nrows * cols):
            axes[n // cols, n % cols].set_visible(False)
        fig.supylabel(r"$x f(x,Q)$ difference")
        name = "%s: pair %d (members %d, %d), Q = %.4g GeV" % (title or "Pair symmetry", pair, 2 * pair - 1, 2 * pair, q)
        fig.suptitle(name, fontsize=10)
        fig.tight_layout()
        files += _finish(fig, "%s_pair%d%s" % (base, pair, ext or ".png"), name, panels,
                         {"tool": "hessian-rescale", "figure": "symmetry profile", "pair": pair, "Q_GeV": q,
                          "sources": [os.path.basename(t) for t in tsvs]}, formats, interactive, latex)
    return files


# --------------------------------------------------------------------------- command line

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("set", help="new LHAPDF set with the members rescaled by s")
    s.add_argument("set_dir")
    s.add_argument("tsv", help="table of hessian_tolerance.py measure")
    s.add_argument("--output", required=True, help="new set folder (its name is the new set name)")
    s = sub.add_parser("symmetry", help="rms(M)/rms(D) per pair and flavor")
    s.add_argument("set_dir")
    s.add_argument("--output", required=True)
    s.add_argument("--profile", help="also M and D at every x node (for plot-profile)")
    s.add_argument("--q", type=float, default=100.0, help="GeV; the nearest grid node is used (default 100)")
    s.add_argument("--xmin", type=float, default=1e-4)
    s.add_argument("--xmax", type=float, default=0.9)
    s.add_argument("--pairs", type=int)
    for cmd in ("plot-map", "plot-profile"):
        s = sub.add_parser(cmd)
        s.add_argument("tsv", nargs="+")
        s.add_argument("--output", required=True)
        s.add_argument("--formats", nargs="+")
        s.add_argument("--interactive", action="store_true")
        s.add_argument("--title")
        s.add_argument("--latex", action="store_true")
        if cmd == "plot-profile":
            s.add_argument("--pair", type=int, nargs="+", required=True)
            s.add_argument("--flavors", nargs="+", default=["g", "u", "d", "s"])
            s.add_argument("--x-scale", choices=("hybrid", "log", "linear"), default="hybrid")
            s.add_argument("--xmin", type=float, default=1e-5)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "set":
            r = rescale_set(a.set_dir, a.tsv, a.output)
            print("Rescaled set %s -> %s: %d of %d members rescaled, %d unchanged%s"
                  % (r["name"], a.output, len(r["rescaled"]), r["members"] - 1, len(r["unchanged"]),
                     " (%s)" % r["unchanged"] if r["unchanged"] else ""))
            if r["unchanged"]:
                print("  WARNING: member(s) %s have no s (delta <= 0): copied unchanged" % r["unchanged"])
            if r["num_members_info"] and r["num_members_info"].strip() != str(r["members"]):
                print("  WARNING: the .info says NumMembers %s, the set has %d .dat files (fix the original .info: "
                      "for a DragonWell set, active-dw-info fix)" % (r["num_members_info"], r["members"]))
            print("  ErrorType %s and ErrorConfLevel %s kept from the original; the confidence level is not "
                  "revalidated for the new tolerance" % (r["error_type"], r["cl"]))
            return 0
        if a.cmd == "symmetry":
            if a.q <= 0 or not 0 < a.xmin < a.xmax:
                raise RescaleError("--q must be positive and 0 < --xmin < --xmax")
            r = symmetry(a.set_dir, a.q, a.xmin, a.xmax, a.pairs)
            write_symmetry(a.output, r, a.set_dir, a.q)
            report_symmetry(r)
            print("Wrote %s" % a.output)
            if a.profile:
                write_profile(a.profile, r, a.set_dir)
                print("Wrote %s" % a.profile)
            return 0
        if a.cmd == "plot-map":
            files = plot_map(a.tsv, a.output, a.formats, a.interactive, a.title, a.latex)
        else:
            files = plot_profile(a.tsv, a.pair, a.flavors, a.output, a.formats, a.interactive, a.title, a.latex,
                                 a.x_scale, a.xmin)
        for f in files:
            print("Wrote %s" % f)
        return 0
    except (OSError, ValueError) as e:
        print("ERROR: %s" % e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
