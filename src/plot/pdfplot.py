"""Compare PDF sets with LHAPDF: load_pdfs, evaluate and plot, plus two small functions that draw one curve.

Sets that are still CTEQ .pds tables (fit output, no LHAPDF .info yet) are read directly with
ePump's interpolation (src/epump/l2_dta.py, a port of ePump's pdsReader) and get the same
Hessian bands as LHAPDF sets."""
import math
import os
import re
import sys
from statistics import NormalDist

import lhapdf
import matplotlib
import numpy as np

matplotlib.use("Agg")  # draw to files; works on machines without a display
import matplotlib.pyplot as plt  # noqa: E402

lhapdf.setVerbosity(0)  # silence the LHAPDF banner
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "epump"))
from l2_dta import PdsPDF  # noqa: E402  ePump's .pds reader and interpolation, in Python
import figstyle  # noqa: E402  shared figure style and output (same folder)

figstyle.mpl_style()  # math ($...$) in Computer Modern, as in LaTeX


class PdsMember:
    """One member of a .pds set, with the LHAPDF call used here: xfxQ(pid, x, Q) = x f(x, Q)."""
    def __init__(self, path):
        self.path = path
        self.pdf = PdsPDF(path)

    def xfxQ(self, pid, x, Q):
        return self.pdf.xfxq(0 if pid in (0, 21) else pid, x, Q)     # 21 (LHAPDF gluon) -> 0


class PdsSet(list):
    """The members of a .pds set (central first, then + / - pairs) and the confidence level of
    its eigenvectors, which a .pds file does not record (CTEQ sets: 90 %)."""
    def __init__(self, members, error_cl, folder, prefix):
        super().__init__(members)
        self.error_cl, self.folder, self.prefix = error_cl, folder, prefix


def load_pds(spec, name):
    """Load a .pds set: spec = {"pds": folder, "prefix": "CT18ev" (optional), "error_cl": 90 (optional)}.
    Members are PREFIX.00.pds, PREFIX.01.pds, ... (contiguous); a single member gives no band."""
    folder = os.path.abspath(os.path.expanduser(os.path.expandvars(spec["pds"])))
    if not os.path.isdir(folder):
        raise FileNotFoundError(f"PDF set '{name}': .pds folder {folder} not found")
    prefixes = sorted({m.group(1) for m in (re.match(r"^(.*)\.(\d\d+)\.pds$", f) for f in os.listdir(folder)) if m})
    prefix = spec.get("prefix")
    if not prefix:
        if len(prefixes) != 1:
            raise ValueError(f"PDF set '{name}': {folder} has .pds prefixes {prefixes or 'none'}; give \"prefix\"")
        prefix = prefixes[0]
    paths, i = [], 0
    while os.path.isfile(os.path.join(folder, "%s.%02d.pds" % (prefix, i))):
        paths.append(os.path.join(folder, "%s.%02d.pds" % (prefix, i)))
        i += 1
    if not paths or (len(paths) > 1 and len(paths) % 2 == 0):
        raise ValueError(f"PDF set '{name}': found {len(paths)} members {prefix}.00..; a Hessian set has 2N+1")
    return PdsSet([PdsMember(p) for p in paths], float(spec.get("error_cl", 90.0)), folder, prefix)


def hessian_uncertainty(values, cl, set_cl):
    """LHAPDF's asymmetric Hessian uncertainty (PDFSet::uncertainty, ErrorType hessian) for one
    point: values = [central, 1+, 1-, 2+, 2-, ...] at the set's confidence level set_cl, rescaled
    to cl with the ratio of Gaussian quantiles. Returns (errplus, errminus)."""
    c, plus2, minus2 = values[0], 0.0, 0.0
    for i in range((len(values) - 1) // 2):
        a, b = values[2 * i + 1] - c, values[2 * i + 2] - c
        plus2 += max(a, b, 0.0) ** 2
        minus2 += max(-a, -b, 0.0) ** 2
    scale = n_sigma(cl) / n_sigma(set_cl) if abs(as_cl(cl) - as_cl(set_cl)) > 1e-9 else 1.0
    return scale * math.sqrt(plus2), scale * math.sqrt(minus2)

def load_pdfs(name, path="."):
    """Load every member of the PDF set `name`.

    `path` is the folder that contains the set folder (`path/name/name.info`).
    Passing the set folder itself (`path/name.info`) also works.
    """
    path = os.path.abspath(os.path.expanduser(path))
    if os.path.isfile(f"{path}/{name}/{name}.info"):
        folder = path
    elif os.path.isfile(f"{path}/{name}.info"):
        folder = os.path.dirname(path)  # we were given the set folder itself
    else:
        raise FileNotFoundError(f"PDF set '{name}' not found in {path}")
    lhapdf.pathsPrepend(folder)  # tell LHAPDF where to look
    return lhapdf.mkPDFs(name)   # list of members, member 0 first

# Each flavour is {PDG code: weight}. 1=d 2=u 3=s 4=c 5=b, negative = antiquark, 21 = gluon.
# A valence quark is a combination, e.g. u_v = u - ubar.
FLAVORS = {
    "g": {21: 1}, "u": {2: 1}, "d": {1: 1}, "s": {3: 1}, "c": {4: 1}, "b": {5: 1},
    "ubar": {-2: 1}, "dbar": {-1: 1}, "sbar": {-3: 1}, "cbar": {-4: 1}, "bbar": {-5: 1},
    "uv": {2: 1, -2: -1}, "dv": {1: 1, -1: -1},
}


ONE_SIGMA_CL = 68.268949  # the confidence level of one sigma: the default of LHAPDF's uncertainty()


def as_cl(cl):
    """In this field "68 %" means one sigma, 68.268949 %."""
    return ONE_SIGMA_CL if cl == 68 else cl


def n_sigma(cl):
    """How many Gaussian sigmas a confidence level in % is: 68 -> 1, 90 -> 1.645, 95 -> 1.96."""
    return NormalDist().inv_cdf(0.5 + as_cl(cl) / 200)


def evaluate(pdfs, flavor, x, Q, cl=68.0, members=None):
    """Return (central, lower, upper): x*f(x,Q) and its uncertainty band at `cl` %.

    pdfs    list of members from load_pdfs
    flavor  a key of FLAVORS, e.g. "g" or "uv"
    x       array of x values
    members for replica (Monte Carlo) sets only: use just these replica numbers (a custom subset)
    """
    if flavor not in FLAVORS:
        raise ValueError(f"Unknown flavour '{flavor}'. Valid: {', '.join(FLAVORS)}")

    # values[m, i] = x*f(x_i, Q) for member m (a combination is summed here, member by member)
    values = np.array([
        [sum(w * pdf.xfxQ(pid, float(xi), Q) for pid, w in FLAVORS[flavor].items()) for xi in x]
        for pdf in pdfs
    ])

    if isinstance(pdfs, PdsSet):  # a .pds set: Hessian, with the confidence level given for it
        if members is not None:
            raise ValueError("`members` only works for Monte Carlo (replica) sets")
        if len(values) == 1:
            return values[0], values[0], values[0]
        errs = [hessian_uncertainty(values[:, i], cl, pdfs.error_cl) for i in range(len(x))]
        central = values[0]
        return central, central - np.array([e[1] for e in errs]), central + np.array([e[0] for e in errs])

    pdf_set = pdfs[0].set()
    error_type = pdf_set.errorType.split("+")[0]  # "replicas+as" -> "replicas"
    if members is not None and error_type != "replicas":
        raise ValueError(f"`members` only works for Monte Carlo (replica) sets; this one is '{pdf_set.errorType}'.")

    if len(values) == 1:  # one member: no uncertainty information
        central = lower = upper = values[0]

    elif error_type == "replicas":  # Monte Carlo set, e.g. NNPDF, or a custom subset: our own formula
        replicas = values[1:] if members is None else values[list(members)]
        central = replicas.mean(axis=0)
        std = replicas.std(axis=0, ddof=1)
        lower, upper = central - n_sigma(cl) * std, central + n_sigma(cl) * std

    elif error_type in ("hessian", "symmhessian"):  # standard sets, e.g. CT18, CT25: LHAPDF's own routine
        results = [pdf_set.uncertainty(list(values[:, i]), as_cl(cl)) for i in range(len(x))]
        central = np.array([r.central for r in results])
        lower = central - np.array([r.errminus for r in results])
        upper = central + np.array([r.errplus for r in results])

    else:
        raise ValueError(f"Unsupported ErrorType '{pdf_set.errorType}'")

    return central, lower, upper

# One colour per set, always in this order (blue, orange, green, yellow, pink, red).
COLORS = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#e34948"]


def draw_pdf(ax, x, curve, color, label=None, bands=True):
    """PDF panel: draw ONE curve (one set, so one colour, at one Q) on the axes `ax`."""
    central, lower, upper = curve
    ax.plot(x, central, color=color, lw=2, label=label)
    if bands:
        ax.fill_between(x, lower, upper, color=color, alpha=0.25, lw=0)


def draw_ratio(ax, x, curve, reference, color, label=None, bands=True):
    """Ratio panel: draw the same kind of curve divided by the central value of the reference set."""
    ref = reference[0]
    ref = np.where(np.abs(ref) > 1e-30, ref, np.nan)  # avoid dividing by ~0 at large x
    central, lower, upper = curve
    ax.plot(x, central / ref, color=color, lw=2, label=label)
    if bands:
        ax.fill_between(x, lower / ref, upper / ref, color=color, alpha=0.25, lw=0)

def rgba(hex_color, alpha):
    h = hex_color.lstrip("#")
    return "rgba(%d,%d,%d,%g)" % (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), alpha)


def plot_interactive(x, curves, sets, flavors, Q, cl, xs, ylog, ylim, show, ratio_ylim, bands, labels,
                     title, path, latex=False):
    """The same comparison as an interactive plotly figure (zoom, pan, values on hover)."""
    from plotly.subplots import make_subplots
    import plotly.graph_objects as go
    two = show == "both"
    n = len(flavors)
    lab = figstyle.plotly_label(latex)
    fig = make_subplots(rows=2 if two else 1, cols=n, shared_xaxes=True, column_titles=list(flavors),
                        row_heights=[0.72, 0.28] if two else None, vertical_spacing=0.04, horizontal_spacing=0.06)
    reference = next(iter(sets))
    for col, flavor in enumerate(flavors, start=1):
        for color, name in zip(COLORS, sets):
            central, lower, upper = curves[name][flavor]
            label, hover = lab(labels.get(name, name)), figstyle.plotly_text(labels.get(name, name))
            panels = []
            if show in ("both", "pdf"):
                panels.append((1, central, lower, upper, "x %s" % flavor))
            if show in ("both", "ratio"):
                ref = np.where(np.abs(curves[reference][flavor][0]) > 1e-30, curves[reference][flavor][0], np.nan)
                panels.append((2 if two else 1, central / ref, lower / ref, upper / ref, "ratio"))
            px = xs.plotly_x(x)
            for row, c, lo, hi, what in panels:
                if bands:
                    fig.add_trace(go.Scatter(x=px, y=hi, mode="lines", line=dict(width=0), showlegend=False,
                                             legendgroup=name, hoverinfo="skip"), row=row, col=col)
                    fig.add_trace(go.Scatter(x=px, y=lo, mode="lines", line=dict(width=0), fill="tonexty",
                                             fillcolor=rgba(color, 0.25), showlegend=False, legendgroup=name,
                                             hoverinfo="skip"), row=row, col=col)
                fig.add_trace(go.Scatter(x=px, y=c, mode="lines", line=dict(color=color, width=2), name=label,
                                         legendgroup=name, showlegend=(col == 1 and row == 1), customdata=x,
                                         hovertemplate="%s<br>x = %s<br>%s = %%{y:.5g}<extra></extra>"
                                         % (hover, figstyle.XScale.hover_x, what)), row=row, col=col)
        for row in range(1, (2 if two else 1) + 1):
            fig.update_xaxes(row=row, col=col, **xs.plotly_axis())
        fig.update_xaxes(title_text="x", row=2 if two else 1, col=col)
        if show in ("both", "pdf"):
            fig.update_yaxes(title_text="x %s(x, Q)" % flavor if col == 1 else None, type="log" if ylog else "linear",
                             range=list(ylim) if ylim else None, row=1, col=col)
        if show in ("both", "ratio"):
            r = 2 if two else 1
            fig.update_yaxes(title_text=lab("ratio to %s" % labels.get(reference, reference)) if col == 1 else None,
                             range=list(ratio_ylim) if ratio_ylim else None, row=r, col=col)
    figstyle.plotly_science_layout(fig)
    if xs.kind == "hybrid":
        fig.update_layout(hovermode="closest")
    fig.update_layout(title=lab((title or "Q = %g GeV" % Q) + ("  (bands: %g%% CL)" % cl if bands else "")),
                      width=380 * n + 120, height=640 if two else 460)
    return figstyle.save_html(fig, path, latex)


def save_data(x, curves, sets, flavors, Q, cl, xs, ylog, ylim, show, ratio_ylim, bands, labels, title, output,
              reference):
    """The numbers of the figure (figstyle's .json): per flavour, the PDF panel and/or the ratio panel, one series
    per set with its band (bands: cl% CL)."""
    panels = []
    for col, flavor in enumerate(flavors):
        ref = np.where(np.abs(curves[reference][flavor][0]) > 1e-30, curves[reference][flavor][0], np.nan)
        pdf, ratio = [], []
        for color, name in zip(COLORS, sets):
            central, lower, upper = curves[name][flavor]
            label = labels.get(name, name)
            pdf.append(figstyle.series(name, x, central, lower if bands else None, upper if bands else None, label, color))
            ratio.append(figstyle.series(name, x, central / ref, lower / ref if bands else None,
                                         upper / ref if bands else None, label, color))
        row = 0
        if show in ("both", "pdf"):
            panels.append(figstyle.panel(pdf, flavor, "x", "x %s(x, Q)" % flavor, xs,
                                         "log" if ylog else "linear", ylim, row=row, col=col))
            row += 1
        if show in ("both", "ratio"):
            panels.append(figstyle.panel(ratio, flavor if row == 0 else "", "x",
                                         "ratio to %s" % labels.get(reference, reference), xs,
                                         "linear", ratio_ylim, hlines=[1.0], row=row, col=col))
    meta = {"tool": "plot-pdfs", "Q_GeV": Q, "band_cl": cl if bands else None, "flavors": list(flavors),
            "reference": reference, "sets": {n: (v if isinstance(v, dict) else str(v)) for n, v in sets.items()}}
    return figstyle.save_data(output, (title or "Q = %g GeV" % Q), panels, meta)


def plot(sets, flavors=("g", "u", "d", "ubar"), Q=100.0, xmin=1e-4, xmax=0.9, npoints=200,
         cl=68.0, xscale=None, x_split=0.1, x_lin_step=0.2, xlog=None, ylog=False, ylim=None, show="both",
         ratio_ylim=(0.8, 1.2), bands=True, members=None, labels=None, title=None,
         output="plots/pdf_comparison.png", formats=None, interactive=False, latex=False):
    """Compare PDF sets, save the figure(s), and return (x, curves, files).

    sets     {set name: folder that contains it}, e.g. {"CT18NNLO": "pdfsets", "CT25NNLO": "pdfsets"}.
             A set still in CTEQ .pds form (no .info) is {"pds": folder, "prefix": "CT18ev",
             "error_cl": 90}: members PREFIX.00.pds, .01, ...; error_cl is the confidence level of
             its eigenvectors (CTEQ: 90). The first set is the reference of the ratio.
    show     "both": the PDFs with their ratio to the first set underneath (default)
             "ratio": only the ratio to the first set
             "pdf": only the PDFs
    members  {set name: [replica numbers]} to use only some replicas of a Monte Carlo set
    labels   {set name: legend text}
    curves   {set name: {flavour: (central, lower, upper)}}
    xscale   the x axis: "hybrid" (default: log below x_split, linear above, x_split at the centre),
             "log" or "linear"; x_lin_step is the tick step of the linear part (0.2). The old xlog (true/false)
             still works when xscale is not given.
    formats  file formats to write, e.g. ["png", "pdf"] (default: the extension of `output`)
    interactive  also write an interactive plotly .html next to `output` (zoom, values on hover)
    latex    typeset the texts with LaTeX: real LaTeX in the static figures if a TeX distribution is installed
             (else matplotlib's mathtext, with a warning), and MathJax in the .html
    The numbers of the figure are always written to figure_data/<name>.data.json beside `output` (figstyle).
    """
    if show not in ("both", "ratio", "pdf"):
        raise ValueError(f"show must be 'both', 'ratio' or 'pdf' (got {show!r}).")
    if len(sets) > len(COLORS):
        raise ValueError(f"At most {len(COLORS)} sets can be compared at once.")
    if not 0 < xmin < xmax <= 1:
        raise ValueError(f"Need 0 < xmin < xmax <= 1 (got {xmin}, {xmax}).")
    labels, members = labels or {}, members or {}
    xs = figstyle.XScale(figstyle.x_scale_option(xscale, xlog), xmin, xmax, x_split, x_lin_step)
    figstyle.mpl_style(latex)
    x = xs.grid(npoints)

    # 1. numbers: load every set and evaluate every flavour
    curves = {}
    for name, path in sets.items():
        pdfs = load_pds(path, name) if isinstance(path, dict) else load_pdfs(name, path)
        curves[name] = {f: evaluate(pdfs, f, x, Q, cl, members.get(name)) for f in flavors}

    # 2. figure. The argument `show` decides which kind of plot is made ("both", "pdf" or "ratio").
    #    It is used in three places below, each marked "show decides".
    n = len(flavors)

    # show decides (1): "both" needs two rows (PDFs on top, ratio below); "pdf" and "ratio" need one.
    #   One column per flavour in every case.
    fig, axes = plt.subplots(2 if show == "both" else 1, n, sharex="col", squeeze=False,
                             figsize=(3.8 * n + 0.6, 5.6 if show == "both" else 4.2),
                             gridspec_kw={"height_ratios": [3, 1]} if show == "both" else None)
    reference = next(iter(sets))  # the first set is the denominator of the ratio

    for col, flavor in enumerate(flavors):  # loop 1: one column per flavour
        # The panels of this column. With one row both names are the same axes.
        ax_pdf, ax_ratio = axes[0, col], axes[-1, col]

        for color, name in zip(COLORS, sets):  # loop 2: one curve per set, each set its own colour
            curve, label = curves[name][flavor], labels.get(name, name)

            # show decides (2): which drawing functions run for this curve.
            if show in ("both", "pdf"):  # a PDF panel is wanted: draw the PDF curve
                draw_pdf(ax_pdf, x, curve, color, label, bands)
            if show in ("both", "ratio"):  # a ratio panel is wanted: draw the ratio curve
                # With no PDF panel (show="ratio") the legend must come from the ratio panel.
                draw_ratio(ax_ratio, x, curve, curves[reference][flavor], color,
                           label if show == "ratio" else None, bands)

        # show decides (3): titles, labels and limits, only for the panels that exist.
        ax_pdf.set_title(flavor)
        if show in ("both", "pdf"):
            ax_pdf.set_ylabel(f"x {flavor}(x, Q)")
            ax_pdf.set_yscale("log" if ylog else "linear")
            if ylim:
                ax_pdf.set_ylim(*ylim)
        if show in ("both", "ratio"):
            ax_ratio.axhline(1, color="gray", lw=0.8)  # the line ratio = 1
            if ratio_ylim:
                ax_ratio.set_ylim(*ratio_ylim)
            ax_ratio.set_ylabel(f"ratio to {labels.get(reference, reference)}")

        # The same for every kind of plot: the x axis, which is the bottom panel of the column.
        ax_ratio.set_xlabel("x")
        for ax in axes[:, col]:
            ax.grid(alpha=0.2)
            figstyle.science_axes(ax)
            xs.apply(ax)
    axes[0, 0].legend(frameon=False)

    fig.suptitle(title or f"Q = {Q:g} GeV")
    fig.text(0.01, 0.01, f"Bands: {cl:g}% CL" if bands else "Central values only",
             fontsize=8, color="gray")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    files = figstyle.save_figure(fig, output, formats)
    plt.close(fig)
    files.append(save_data(x, curves, sets, flavors, Q, cl, xs, ylog, ylim, show, ratio_ylim, bands, labels,
                           title, output, reference))
    if interactive:
        if not figstyle.plotly_available():
            raise ImportError("interactive: true needs plotly (conda environment cteq-active)")
        files.append(plot_interactive(x, curves, sets, flavors, Q, cl, xs, ylog, ylim, show, ratio_ylim,
                                      bands, labels, title, figstyle.html_path(output), figstyle.html_latex(latex)))
    return x, curves, files
