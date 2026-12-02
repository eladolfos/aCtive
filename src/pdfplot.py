"""Compare PDF sets with LHAPDF: load_pdfs, evaluate and plot, plus two small functions that draw one curve."""
import os
from statistics import NormalDist

import lhapdf
import matplotlib
import numpy as np

matplotlib.use("Agg")  # draw to files; works on machines without a display
import matplotlib.pyplot as plt  # noqa: E402

lhapdf.setVerbosity(0)  # silence the LHAPDF banner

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

def plot(sets, flavors=("g", "u", "d", "ubar"), Q=100.0, xmin=1e-4, xmax=0.9, npoints=200,
         cl=68.0, xlog=True, ylog=False, ylim=None, show="both", ratio_ylim=(0.8, 1.2),
         bands=True, members=None, labels=None, title=None, output="plots/pdf_comparison.png"):
    """Compare PDF sets, save the figure to `output`, and return (x, curves).

    sets     {set name: folder that contains it}, e.g. {"CT18NNLO": "pdfsets", "CT25NNLO": "pdfsets"}.
             The first set is the reference of the ratio.
    show     "both": the PDFs with their ratio to the first set underneath (default)
             "ratio": only the ratio to the first set
             "pdf": only the PDFs
    members  {set name: [replica numbers]} to use only some replicas of a Monte Carlo set
    labels   {set name: legend text}
    curves   {set name: {flavour: (central, lower, upper)}}
    """
    if show not in ("both", "ratio", "pdf"):
        raise ValueError(f"show must be 'both', 'ratio' or 'pdf' (got {show!r}).")
    if len(sets) > len(COLORS):
        raise ValueError(f"At most {len(COLORS)} sets can be compared at once.")
    if not 0 < xmin < xmax <= 1:
        raise ValueError(f"Need 0 < xmin < xmax <= 1 (got {xmin}, {xmax}).")
    labels, members = labels or {}, members or {}
    x = np.geomspace(xmin, xmax, npoints) if xlog else np.linspace(xmin, xmax, npoints)

    # 1. numbers: load every set and evaluate every flavour
    curves = {}
    for name, path in sets.items():
        pdfs = load_pdfs(name, path)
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
        ax_ratio.set_xscale("log" if xlog else "linear")
        for ax in axes[:, col]:
            ax.grid(alpha=0.2)
    axes[0, 0].legend(frameon=False)

    fig.suptitle(title or f"Q = {Q:g} GeV")
    fig.text(0.01, 0.01, f"Bands: {cl:g}% CL" if bands else "Central values only",
             fontsize=8, color="gray")
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    os.makedirs(os.path.dirname(os.path.abspath(output)), exist_ok=True)
    fig.savefig(output, dpi=150)
    plt.close(fig)
    return x, curves
