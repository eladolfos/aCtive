#!/usr/bin/env python3
"""
Hessian tolerance of a PDF error set: how much the fit statistic rises at each member over the central member 0,
and the factor s that would move each member to a common tolerance T^2 (always given: --target).

    hessian_tolerance.py columns SOURCE                         the chi2 columns SOURCE offers (choose one)
    hessian_tolerance.py measure SOURCE --column C --target T2 --output t.tsv [--pairs N] [--source auto|sum|dta]
    hessian_tolerance.py plot t.tsv --output plots/tolerance.png [--formats png pdf] [--interactive] [--latex]

SOURCE is one of
  - a fit folder with one file per member, <set>.<NN>.sum and/or <set>.<NN>.dta (CTEQ fitting code; DragonWell's
    PDFEVSetOnlydta and PDFChi2Scan write the .dta). From .sum: Chi2F or Chi2R of the "Last" row (columns
    chi2f, chi2r); from .dta: the sum of the chi^2 of every DATA SET (column chi2_data_sum). --source auto takes
    .sum only when it covers every member;
  - a table with a header that starts with "member" (it may start with "#"), one row per member, e.g.
    DragonWell's newpdf_dta_chi2.txt (columns chi2, Tier1, Tier2, Total) or a chi2 scan table.

The column (when SOURCE has more than one) and the target T^2 are always chosen explicitly: both are physics
choices (`columns` lists the columns). At the end `measure` prints the next step, the rescaled LHAPDF set with
hessian_rescale.py set.

    delta_i = chi2(member i) - chi2(member 0),      s_i = sqrt(T^2 / delta_i)     (blank when delta_i <= 0)

Members are paired as ePump and LHAPDF do: central, 1+, 1-, 2+, 2-, ... (member 2i-1 is +, 2i is -); N pairs are
inferred from a complete sequence 0..2N, or given with --pairs. Arithmetic in Decimal; the TSV is written with
%.10e in member order and no timestamps: same inputs, same bytes. Method: docs/hessian_tolerance.md.

`plot` (matplotlib, through figstyle) draws from the TSV only: <output>_delta (delta+ and delta- per pair against
T^2, and their difference) and <output>_s (s+ and s- per pair, log axis), each with figure_data/<name>.data.json.
"""
import argparse
import os
import re
import sys
from decimal import Decimal, InvalidOperation

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "plot"))

MEMBER_FILE = re.compile(r"(?P<set>.+)\.(?P<member>\d+)\.(?P<ext>sum|dta)$")
DATASET_ROW = re.compile(r"\s*DATA SET\s+(\d+)\s*;.*?# of pts\s*=\s*(\d+)\s*;\s*chi\^2\s*=\s*(\S+)")
MISSING = {"NA", "N/A", "NAN", "-"}
TSV_COLUMNS = ("member", "sign", "pair", "chi2", "delta", "s")
BLUE, RED = "#155B8F", "#A14222"          # + member blue, - member red in every figure


class ToleranceError(ValueError):
    pass


def number(text, where):
    """Decimal from a token (Fortran D exponents accepted); errors name the file and line."""
    try:
        value = Decimal(text.upper().replace("D", "E"))
    except InvalidOperation:
        raise ToleranceError("%s: not a number: %r" % (where, text)) from None
    if not value.is_finite():
        raise ToleranceError("%s: not a finite number: %r" % (where, text))
    return value


# --------------------------------------------------------------------------- the sources

def read_sum(path):
    """{"chi2f": Decimal, "chi2r": Decimal} from the "Last" row under the "# RUNS" header of a .sum file."""
    columns, last = None, None
    with open(path, errors="replace") as f:
        for line in f:
            fields = line.replace(",", " ").split()
            if fields[:2] == ["#", "RUNS"]:
                columns = fields[1:]
            elif columns and fields[:1] == ["Last"]:
                last = dict(zip(columns, fields[1:]))
    if last is None:
        raise ToleranceError("%s: no 'Last' row under a '# RUNS' header" % path)
    out = {}
    for key, column in (("chi2f", "Chi2F"), ("chi2r", "Chi2R")):
        if column in last:
            out[key] = number(last[column], "%s (Last, %s)" % (path, column))
    if not out:
        raise ToleranceError("%s: the Last row has neither Chi2F nor Chi2R" % path)
    return out


def read_dta(path):
    """{dataset id: (points, chi2)} from the DATA SET lines of a .dta file."""
    sets = {}
    with open(path, errors="replace") as f:
        for n, line in enumerate(f, 1):
            if not line.lstrip().startswith("DATA SET "):
                continue
            m = DATASET_ROW.match(line)
            if not m:
                raise ToleranceError("%s:%d: malformed DATA SET line" % (path, n))
            ident, points = int(m.group(1)), int(m.group(2))
            if ident in sets:
                raise ToleranceError("%s:%d: data set %d appears twice" % (path, n, ident))
            sets[ident] = (points, number(m.group(3), "%s:%d" % (path, n)))
    if not sets:
        raise ToleranceError("%s: no DATA SET lines" % path)
    return sets


def fit_files(folder):
    """{ext: {member: path}} and the set name of a folder of <set>.<NN>.sum / .dta files."""
    files, names = {"sum": {}, "dta": {}}, set()
    for name in sorted(os.listdir(folder)):
        m = MEMBER_FILE.match(name)
        if m and os.path.isfile(os.path.join(folder, name)):
            names.add(m.group("set"))
            files[m.group("ext")][int(m.group("member"))] = os.path.join(folder, name)
    if not names:
        raise ToleranceError("%s: no <set>.<NN>.sum or <set>.<NN>.dta files" % folder)
    if len(names) > 1:
        raise ToleranceError("%s: files of several sets (%s); keep one set per folder" % (folder, ", ".join(sorted(names))))
    return names.pop(), files


def choose_fit_source(files, source):
    """sum or dta: auto takes .sum only if it covers every member found."""
    every = set(files["sum"]) | set(files["dta"])
    if source == "auto":
        for ext in ("sum", "dta"):
            if files[ext] and set(files[ext]) == every:
                return ext
        raise ToleranceError("neither the .sum nor the .dta files cover every member; choose --source sum or dta")
    if not files[source]:
        raise ToleranceError("no .%s files" % source)
    return source


def fit_columns(files, ext):
    if ext == "dta":
        return ["chi2_data_sum"]
    first = files["sum"][min(files["sum"])]
    return sorted(read_sum(first))


def read_fit(folder, column, source):
    """({member: Decimal or None}, description) from a fit folder."""
    name, files = fit_files(folder)
    ext = choose_fit_source(files, source)
    if ext == "sum":
        if column not in ("chi2f", "chi2r"):
            raise ToleranceError("the .sum files give the columns chi2f and chi2r, not %r" % column)
        values = {}
        for member, path in sorted(files["sum"].items()):
            row = read_sum(path)
            if column not in row:
                raise ToleranceError("%s: no %s in the Last row" % (path, column))
            values[member] = row[column]
        return values, "%s: .sum files (%s of the Last row)" % (name, "Chi2F" if column == "chi2f" else "Chi2R")
    if column != "chi2_data_sum":
        raise ToleranceError("the .dta files give one column, chi2_data_sum, not %r" % column)
    members = sorted(files["dta"])
    reference = read_dta(files["dta"][members[0]])
    points = {k: v[0] for k, v in reference.items()}
    values = {}
    for member in members:
        sets = reference if member == members[0] else read_dta(files["dta"][member])
        if {k: v[0] for k, v in sets.items()} != points:
            raise ToleranceError("%s: data sets or numbers of points differ from member %d"
                                 % (files["dta"][member], members[0]))
        values[member] = sum((v[1] for v in sets.values()), Decimal(0))
    return values, "%s: .dta files (sum of the chi^2 of %d data sets, %d points)" % (
        name, len(points), sum(points.values()))


def table_header(path):
    """(header fields, line number) of a member table; trailing text in parentheses is ignored."""
    with open(path, errors="replace") as f:
        for n, line in enumerate(f, 1):
            fields = line.strip().lstrip("#").split()
            if fields and fields[0] == "member":
                cut = next((i for i, t in enumerate(fields) if t.startswith("(")), len(fields))
                return fields[:cut], n
    raise ToleranceError("%s: no header line starting with 'member'" % path)


def read_table(path, column):
    header, start = table_header(path)
    if header.count(column) != 1 or column == "member":
        raise ToleranceError("%s: no column %r; columns: %s" % (path, column, ", ".join(header[1:])))
    index = header.index(column)
    values = {}
    with open(path, errors="replace") as f:
        for n, line in enumerate(f, 1):
            if n <= start or not line.strip() or line.lstrip().startswith("#"):
                continue
            fields = line.split()
            where = "%s:%d" % (path, n)
            if len(fields) < len(header):
                raise ToleranceError("%s: %d fields, the header has %d" % (where, len(fields), len(header)))
            try:
                member = int(fields[0])
            except ValueError:
                raise ToleranceError("%s: member %r is not an integer" % (where, fields[0])) from None
            if member < 0 or member in values:
                raise ToleranceError("%s: negative or repeated member %d" % (where, member))
            token = fields[index]
            values[member] = None if token.upper() in MISSING else number(token, where)
    if not values:
        raise ToleranceError("%s: no rows under the header" % path)
    return values, "%s: column %s" % (os.path.basename(path), column)


def source_columns(source_path, source="auto"):
    """The chi2 columns a source offers."""
    if os.path.isdir(source_path):
        _, files = fit_files(source_path)
        return fit_columns(files, choose_fit_source(files, source))
    return table_header(source_path)[0][1:]


# --------------------------------------------------------------------------- the measurement

def pair_count(members, pairs=None):
    if pairs is not None:
        if pairs < 1:
            raise ToleranceError("--pairs must be at least 1")
        missing = [m for m in range(2 * pairs + 1) if m not in members]
        if missing:
            raise ToleranceError("--pairs %d needs members 0..%d; missing %s" % (pairs, 2 * pairs, missing[:10]))
        return pairs
    last = max(members)
    if last == 0 or last % 2 or sorted(members) != list(range(last + 1)):
        raise ToleranceError("the members are not a complete sequence 0..2N (found %d, last %d); give --pairs N"
                             % (len(members), last))
    return last // 2


def measure(values, target, pairs=None):
    """Rows (member, sign, pair, chi2, delta, s) in member order."""
    if 0 not in values or values[0] is None:
        raise ToleranceError("member 0 (the central fit) has no value")
    n = pair_count(values, pairs)
    rows = []
    for member in sorted(values):
        sign, pair = ("+" if member % 2 else "-", (member + 1) // 2) if 1 <= member <= 2 * n else ("", "")
        value = values[member]
        delta = None if value is None else value - values[0]
        s = (target / delta).sqrt() if delta is not None and member and delta > 0 else None
        rows.append((member, sign, pair, value, delta if member else (Decimal(0) if value is not None else None), s))
    return n, rows


def fmt(v):
    return "" if v is None else "%.10e" % v


def write_tsv(path, rows, meta):
    os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
    with open(path, "w") as f:
        f.write("# aCtive hessian-tolerance: chi2 increase of each Hessian member over member 0\n")
        f.write("# input: %s\n" % meta["input"])
        f.write("# source: %s\n" % meta["source"])
        f.write("# column: %s\n" % meta["column"])
        f.write("# target delta chi2 (T^2): %s\n" % meta["target"])
        f.write("# pairs: %d (member 2i-1 is +, member 2i is -)\n" % meta["pairs"])
        f.write("# delta = chi2(member) - chi2(0); s = sqrt(T^2 / delta), blank where delta <= 0 or missing\n")
        f.write("\t".join(TSV_COLUMNS) + "\n")
        for member, sign, pair, chi2, delta, s in rows:
            f.write("%d\t%s\t%s\t%s\t%s\t%s\n" % (member, sign, pair, fmt(chi2), fmt(delta), fmt(s)))


def read_tsv(path):
    """(meta, rows as dicts) of a TSV written by measure."""
    meta, rows, header = {}, [], None
    with open(path) as f:
        for line in f:
            line = line.rstrip("\n")
            if line.startswith("# ") and ": " in line:
                key, value = line[2:].split(": ", 1)
                meta[key] = value
            elif line.startswith("#") or not line.strip():
                continue
            elif header is None:
                header = line.split("\t")
                if tuple(header) != TSV_COLUMNS:
                    raise ToleranceError("%s: not a table of `measure` (columns %s)" % (path, header))
            else:
                rows.append(dict(zip(header, line.split("\t"))))
    if header is None or "target delta chi2 (T^2)" not in meta:
        raise ToleranceError("%s: not a table of `measure`" % path)
    return meta, rows


def pairs_of(rows):
    """{pair: {"+": row, "-": row}} for the labelled members."""
    out = {}
    for r in rows:
        if r["pair"]:
            out.setdefault(int(r["pair"]), {})[r["sign"]] = r
    return out


def report(rows, meta, n):
    """The numbers to quote, printed from the rows (nothing is recomputed)."""
    central = next(r for r in rows if r[0] == 0)
    print("Hessian tolerance: %s" % meta["source"])
    print("  column %s; member 0 = %s; %d pairs; target T^2 = %s" % (meta["column"], fmt(central[3]), n, meta["target"]))
    print("  pair   delta(+)      delta(-)      s(+)       s(-)")
    by = {}
    for member, sign, pair, chi2, delta, s in rows:
        if pair != "":
            by.setdefault(pair, {})[sign] = (delta, s)
    blank = []
    for pair in sorted(by):
        p, m = by[pair].get("+", (None, None)), by[pair].get("-", (None, None))
        print("  %4d   %-12s  %-12s  %-9s  %-9s" % (
            pair, "-" if p[0] is None else "%.4f" % p[0], "-" if m[0] is None else "%.4f" % m[0],
            "-" if p[1] is None else "%.4f" % p[1], "-" if m[1] is None else "%.4f" % m[1]))
        blank += [2 * pair - 1] * (p[1] is None) + [2 * pair] * (m[1] is None)
    if blank:
        print("  WARNING: no s for member(s) %s (delta <= 0 or missing): rescaling leaves them unchanged; "
              "look at the fit statistic or scan that direction" % blank)


# --------------------------------------------------------------------------- the figures

def plot(tsv, output, formats=None, interactive=False, title=None, latex=False):
    """<output>_delta and <output>_s, with their figure data; returns the files written."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import figstyle
    meta, rows = read_tsv(tsv)
    by = pairs_of(rows)
    pairs = [p for p in sorted(by) if "+" in by[p] and "-" in by[p]]
    if not pairs:
        raise ToleranceError("%s: no complete + / - pairs" % tsv)
    target = float(meta["target delta chi2 (T^2)"])

    def val(row, key):
        return float(row[key]) if row[key] else None

    dp = [val(by[p]["+"], "delta") for p in pairs]
    dm = [val(by[p]["-"], "delta") for p in pairs]
    diff = [None if a is None or b is None else a - b for a, b in zip(dp, dm)]
    sp = [val(by[p]["+"], "s") for p in pairs]
    sm = [val(by[p]["-"], "s") for p in pairs]
    label = meta.get("column", "chi2")
    name = title or "Hessian tolerance — %s" % meta.get("source", "")
    base, ext = os.path.splitext(output)
    ext = ext or ".png"
    figstyle.mpl_style(latex)
    files, hl = [], None
    meta_out = {"tool": "hessian-tolerance", "column": label, "target": target, "source": os.path.basename(tsv)}

    def finish(fig, path, panels):
        nonlocal hl
        out = figstyle.save_figure(fig, path, formats)
        plt.close(fig)
        data = figstyle.save_data(path, name, panels, meta_out)
        out.append(data)
        if interactive and figstyle.plotly_available():
            hl = hl if hl is not None else figstyle.html_latex(latex)
            out.append(figstyle.save_html(figstyle.plotly_from_data(figstyle.load_data(data), hl),
                                          figstyle.html_path(path), hl))
        elif interactive:
            print("  (interactive: plotly is not installed; no .html written)")
        return out

    def keep(x, y):
        pts = [(a, b) for a, b in zip(x, y) if b is not None]
        return [a for a, _ in pts], [b for _, b in pts]

    # delta chi2 per pair, and the difference + minus -
    fig, (top, bottom) = plt.subplots(2, 1, figsize=(10, 6.2), sharex=True, gridspec_kw={"height_ratios": (2, 1)})
    for a, b, x in zip(dp, dm, pairs):
        if a is not None and b is not None:
            top.plot([x, x], [b, a], color="0.65", linewidth=1.0, zorder=1)
    top.scatter(*keep(pairs, dp), marker="o", s=26, color=BLUE, zorder=3, label=r"$+$ member ($2i-1$)")
    top.scatter(*keep(pairs, dm), marker="D", s=28, facecolors="none", edgecolors=RED, zorder=3,
                label=r"$-$ member ($2i$)")
    top.axhline(target, color="0.2", linestyle="--", linewidth=1, label=r"$T^2 = %g$" % target)
    top.set_ylabel(r"$\Delta\chi^2$ (%s)" % label)
    shown = [v for v in dp + dm if v is not None] + [target, 0]
    low, high = min(shown), max(shown)
    top.set_ylim(low - 0.05 * (high - low), high + 0.2 * (high - low))       # room for the legend
    top.legend(loc="upper left", frameon=False, ncol=3, fontsize=9)
    xd, yd = keep(pairs, diff)
    bottom.bar(xd, yd, width=0.65, color=[BLUE if v >= 0 else RED for v in yd])
    bottom.axhline(0, color="0.2", linewidth=0.8)
    bottom.set_ylabel(r"$\Delta\chi^2_+ - \Delta\chi^2_-$")
    bottom.set_xlabel("eigenvector pair")
    for ax in (top, bottom):
        figstyle.science_axes(ax)
        ax.set_xlim(pairs[0] - 0.6, pairs[-1] + 0.6)
    top.set_title(name, fontsize=10)
    panels = [figstyle.panel([figstyle.series("delta+", *keep(pairs, dp), color=BLUE),
                              figstyle.series("delta-", *keep(pairs, dm), color=RED)],
                             name, "eigenvector pair", "delta chi2 (%s)" % label, hlines=[target], row=0),
              figstyle.panel([figstyle.series("delta+ - delta-", xd, yd, color="#555555")],
                             "", "eigenvector pair", "delta+ - delta-", hlines=[0], row=1)]
    files += finish(fig, base + "_delta" + ext, panels)

    # s factors, log axis
    fig, ax = plt.subplots(figsize=(10, 4.4))
    for a, b, x in zip(sp, sm, pairs):
        if a is not None and b is not None:
            ax.plot([x, x], [b, a], color="0.65", linewidth=1.0, zorder=1)
    ax.scatter(*keep(pairs, sp), marker="o", s=26, color=BLUE, zorder=3, label=r"$+$ member ($2i-1$)")
    ax.scatter(*keep(pairs, sm), marker="D", s=28, facecolors="none", edgecolors=RED, zorder=3,
               label=r"$-$ member ($2i$)")
    ax.axhline(1, color="0.2", linestyle="--", linewidth=1, label=r"$s = 1$ (original member)")
    ax.set_yscale("log")
    shown = [v for v in sp + sm if v is not None] + [1]
    ax.set_ylim(min(shown) / 1.25, max(shown) * 2.5)                         # room for the legend
    from matplotlib.ticker import FixedLocator, FuncFormatter, NullFormatter
    lo, hi = ax.get_ylim()
    ax.yaxis.set_major_locator(FixedLocator([t for t in (0.1, 0.2, 0.3, 0.5, 1, 2, 3, 5, 10, 20, 50) if lo <= t <= hi]))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: "%g" % v))
    ax.yaxis.set_minor_formatter(NullFormatter())
    ax.set_ylabel(r"$s = \sqrt{%g/\Delta\chi^2}$" % target)
    ax.set_xlabel("eigenvector pair")
    ax.set_xlim(pairs[0] - 0.6, pairs[-1] + 0.6)
    ax.legend(loc="upper left", frameon=False, ncol=3, fontsize=9)
    figstyle.science_axes(ax)
    ax.set_title(name, fontsize=10)
    skipped = [p for p, a, b in zip(pairs, sp, sm) if a is None or b is None]
    if skipped:
        print("  WARNING: pair(s) %s have a member without s; their missing points are not drawn" % skipped)
    panels = [figstyle.panel([figstyle.series("s+", *keep(pairs, sp), color=BLUE),
                              figstyle.series("s-", *keep(pairs, sm), color=RED)],
                             name, "eigenvector pair", "s", y_scale="log", hlines=[1])]
    files += finish(fig, base + "_s" + ext, panels)
    return files


# --------------------------------------------------------------------------- command line

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("columns", help="the chi2 columns a fit folder or a table offers")
    s.add_argument("source")
    s.add_argument("--source", dest="kind", choices=("auto", "sum", "dta"), default="auto")
    s = sub.add_parser("measure", help="delta chi2 and s of every member, written to a TSV")
    s.add_argument("source", help="fit folder (<set>.<NN>.sum/.dta) or a table with a 'member' header")
    s.add_argument("--column", help="chi2 column (see `columns`); required when the source has several")
    s.add_argument("--output", required=True, help="TSV to write")
    s.add_argument("--target", required=True, help="target delta chi2 T^2, e.g. 10 (always the user's choice)")
    s.add_argument("--pairs", type=int, help="number of eigenvector pairs (default: from members 0..2N)")
    s.add_argument("--source", dest="kind", choices=("auto", "sum", "dta"), default="auto",
                   help="fit folder: .sum or .dta files (auto: .sum when it covers every member)")
    s = sub.add_parser("plot", help="figures of delta chi2 and s from a TSV of `measure`")
    s.add_argument("tsv")
    s.add_argument("--output", required=True, help="figure base, e.g. plots/tolerance.png -> tolerance_delta.png, "
                                                   "tolerance_s.png")
    s.add_argument("--formats", nargs="+", help="png pdf svg ... (default: the extension of --output)")
    s.add_argument("--interactive", action="store_true", help="also a plotly .html")
    s.add_argument("--title")
    s.add_argument("--latex", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "columns":
            cols = source_columns(a.source, a.kind)
            print("Columns of %s: %s" % (a.source, ", ".join(cols)))
            return 0
        if a.cmd == "plot":
            for f in plot(a.tsv, a.output, a.formats, a.interactive, a.title, a.latex):
                print("Wrote %s" % f)
            return 0
        target = number(a.target, "--target")
        if target <= 0:
            raise ToleranceError("--target must be positive")
        cols = source_columns(a.source, a.kind)
        column = a.column
        if column is None:
            if len(cols) != 1:
                raise ToleranceError("%s has several chi2 columns (%s): choose one with --column"
                                     % (a.source, ", ".join(cols)))
            column = cols[0]
        if os.path.isdir(a.source):
            values, source = read_fit(a.source, column, a.kind)
        else:
            if os.path.abspath(a.output) == os.path.abspath(a.source):
                raise ToleranceError("--output must not be the input table")
            values, source = read_table(a.source, column)
        n, rows = measure(values, target, a.pairs)
        meta = {"input": os.path.abspath(a.source), "source": source, "column": column, "target": a.target,
                "pairs": n}
        write_tsv(a.output, rows, meta)
        report(rows, meta, n)
        print("Wrote %s" % a.output)
        print("Next: the set at this tolerance (LHAPDF folder of the same set):\n"
              "  active-rescale set <LHAPDF set folder> %s --output <new set folder, e.g. <set>_T%s>"
              % (a.output, a.target))
        return 0
    except (OSError, ValueError) as e:
        print("ERROR: %s" % e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
