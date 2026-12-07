"""Shared look and output of aCtive's figures (matplotlib and plotly).

    mpl_style(latex=False)                 matplotlib settings shared by every figure (math in Computer Modern);
                                           call it before making a figure. latex=True: real LaTeX (text.usetex)
                                           when latex, dvipng and gs are installed, else mathtext with a warning
    html_latex(latex), plotly_label(latex) LaTeX in the interactive .html: labels kept as LaTeX and MathJax (conda
                                           package mathjax) embedded by save_html(..., latex=True)
    science_axes(ax)                       ticks on all four borders, pointing in, with minor ticks
    plotly_text(text)                      a matplotlib mathtext label ($\\cos\\phi$, $\\bar{u}$, $x_1$) as plotly HTML
                                           (cos φ, ū, x<sub>1</sub>): no MathJax needed, so the .html works offline
    XScale(kind, xmin, xmax, split)        the x axis: "hybrid" (default: log below split, linear above, split at
                                           the centre, one seamless axis), "log" or "linear"; for matplotlib
                                           (.apply) and plotly (.plotly_x, .plotly_axis)
    save_figure(fig, output, formats)      write the figure in one or more formats (png, pdf, svg, ...)
    plotly_science_layout(fig)             the same scientific look for a plotly figure
    save_html(fig, path)                   self-contained interactive .html (works offline, e.g. on HPCC)
    series(...), panel(...), map_panel(...), save_data(...)
                                           the numbers of a figure as figure_data/<figure>.data.json (schema below)
    plotly_from_data(data)                 rebuild a figure in plotly from that .json

Every figure of aCtive is written together with its numbers ("active-figure-data/1"), in a figure_data/
subfolder of the figure's folder (plots/fig.png -> plots/figure_data/fig.data.json):
    {"schema": "active-figure-data/1", "title": ..., "meta": {...},
     "panels": [{"row": 0, "col": 0, "title": ..., "x_label": ..., "y_label": ..., "x_scale": "log"|"linear",
                 "y_scale": ..., "y_range": [lo, hi] | null, "hlines": [1.0],
                 "series": [{"name": ..., "label": ..., "color": ..., "x": [...], "y": [...],
                             "y_low": [...] | null, "y_high": [...] | null}]}]}
y_low/y_high are the band around y (null without a band); a value that is not finite is null.
With "x_scale": "hybrid" a panel also has "x_axis": {"min", "max", "split", "lin_step"} (log from min to split,
linear from split to max, each half of the width); the data stay in plain x.
A map panel (a function of two variables, e.g. a correlation in the (x1, x2) plane) has "kind": "map",
"series": [] and "x": [...], "y": [...], "z": [[z(x[0], y[0]), z(x[1], y[0]), ...], ...] (z[j][i] at x[i], y[j]),
"z_label", "z_range": [lo, hi] and "contours": [levels drawn as lines].

Used by src/plot/pdfplot.py, src/epump/run_l2.py and src/epump/run_epump_plot.py, so every
plot in aCtive has the same style and the same output options.
"""
import json
import math
import os
import re
import shutil
import sys

STATIC_FORMATS = ("png", "pdf", "svg", "eps", "jpg")
MATH_FONTSET = "cm"          # math ($...$) in Computer Modern, as in LaTeX documents; no TeX installation needed


_WARNED = set()


def _warn_once(text):
    if text not in _WARNED:
        _WARNED.add(text)
        print(text)


LATEX_TOOLS = ("latex", "dvipng", "gs")    # what matplotlib's text.usetex needs (a TeX distribution and ghostscript)


def latex_missing():
    """The programs real LaTeX in matplotlib needs that are not on PATH (empty: LaTeX can be used)."""
    return [t for t in LATEX_TOOLS if not shutil.which(t)]


def mpl_style(latex=False):
    """Matplotlib settings of every aCtive figure; returns True if real LaTeX is used. By default math is drawn by
    matplotlib's own TeX parser (mathtext) with LaTeX's Computer Modern font: no LaTeX installation is needed.
    latex=True typesets every text with LaTeX (text.usetex) if latex, dvipng and gs are installed (MacTeX, or
    texlive-latex-extra cm-super dvipng on Linux; not available through conda); otherwise it says so and keeps
    mathtext. Call before creating the figure, since a text keeps the math font set when it was created."""
    import matplotlib
    matplotlib.rcParams["mathtext.fontset"] = MATH_FONTSET
    usetex = False
    if latex:
        missing = latex_missing()
        if missing:
            _warn_once("[latex] %s not found: the static figures use matplotlib's mathtext (Computer Modern) "
                       "instead of LaTeX. Install a TeX distribution to typeset them with LaTeX "
                       "(docs/installation.md)." % ", ".join(missing))
        else:
            usetex = True
    matplotlib.rcParams["text.usetex"] = usetex
    matplotlib.rcParams["font.family"] = "serif" if usetex else "sans-serif"   # LaTeX: the whole text in its font
    return usetex


def tex_text(text):
    """A label made safe for LaTeX: &, # and % outside $...$ are escaped (& and # stop latex, % starts a comment;
    _ is handled by matplotlib)."""
    parts = (text or "").split("$")
    if len(parts) % 2 == 0:
        parts = [text]
    return "$".join(re.sub(r"(?<!\\)([&#%])", r"\\\1", p) if i % 2 == 0 else p for i, p in enumerate(parts))


# mathtext -> plotly: plotly draws LaTeX only with MathJax loaded in the page (not in our offline .html) and only
# for a label that is entirely $...$, so labels are translated to the HTML that plotly draws itself.
_GREEK = {name: chr(code) for name, code in (
    ("alpha", 0x3B1), ("beta", 0x3B2), ("gamma", 0x3B3), ("delta", 0x3B4), ("epsilon", 0x3B5), ("zeta", 0x3B6),
    ("eta", 0x3B7), ("theta", 0x3B8), ("kappa", 0x3BA), ("lambda", 0x3BB), ("mu", 0x3BC), ("nu", 0x3BD),
    ("xi", 0x3BE), ("pi", 0x3C0), ("rho", 0x3C1), ("sigma", 0x3C3), ("tau", 0x3C4), ("phi", 0x3C6),
    ("varphi", 0x3C6), ("chi", 0x3C7), ("psi", 0x3C8), ("omega", 0x3C9), ("Gamma", 0x393), ("Delta", 0x394),
    ("Theta", 0x398), ("Lambda", 0x39B), ("Sigma", 0x3A3), ("Phi", 0x3A6), ("Psi", 0x3A8), ("Omega", 0x3A9))}
_SYMBOLS = dict(_GREEK, pm="±", times="×", cdot="·", to="→", rightarrow="→", leftarrow="←", infty="∞", leq="≤",
                le="≤", geq="≥", ge="≥", neq="≠", approx="≈", sim="∼", ell="ℓ", partial="∂", sqrt="√", prime="′")
_FUNCTIONS = ("cos", "sin", "tan", "log", "ln", "exp", "max", "min", "lim")


def _math_to_html(m):
    import re
    out = m
    out = re.sub(r"\\(?:mathrm|rm|text|mathit|mathbf|operatorname)\{([^{}]*)\}", r"\1", out)
    out = re.sub(r"\\(?:bar|overline)\{([^{}]*)\}", lambda g: "".join(ch + "\u0304" for ch in g.group(1)), out)
    out = re.sub(r"\\(?:bar|overline)\s*(\\?[A-Za-z])", lambda g: g.group(1) + "\u0304", out)
    out = re.sub(r"\\hat\{([^{}]*)\}", lambda g: "".join(ch + "\u0302" for ch in g.group(1)), out)
    out = re.sub(r"\\tilde\{([^{}]*)\}", lambda g: "".join(ch + "\u0303" for ch in g.group(1)), out)
    for f in _FUNCTIONS:
        out = re.sub(r"\\%s(?![A-Za-z])\s*" % f, f + " ", out)
    out = re.sub(r"\\([A-Za-z]+)", lambda g: _SYMBOLS.get(g.group(1), g.group(1)), out)
    out = re.sub(r"\\[,;:! ]", " ", out)
    out = re.sub(r"_\{([^{}]*)\}", r"<sub>\1</sub>", out)
    out = re.sub(r"\^\{([^{}]*)\}", r"<sup>\1</sup>", out)
    out = re.sub(r"_(\S)", r"<sub>\1</sub>", out)
    out = re.sub(r"\^(\S)", r"<sup>\1</sup>", out)
    return out.replace("{", "").replace("}", "").strip()


def plotly_latex(text):
    """A label for plotly with MathJax: plotly typesets a label only if it is entirely $...$, so the text around
    the math goes into \\text{...}: "$\\cos\\phi$: $g(x_1)$" -> "$\\cos\\phi\\text{: }g(x_1)$". A label without
    math is kept as plain text."""
    if not text or "$" not in text:
        return text
    parts = text.split("$")
    if len(parts) % 2 == 0:
        return text
    esc = lambda t: t.replace("{", "(").replace("}", ")")    # noqa: E731  MathJax's \text{} is literal; only braces
    return "$" + "".join((r"\text{%s}" % esc(p) if p else "") if i % 2 == 0 else p for i, p in enumerate(parts)) + "$"


def plotly_label(latex=False):
    """The label function of an interactive figure: LaTeX for MathJax (latex=True) or plotly's HTML."""
    return plotly_latex if latex else plotly_text


MATHJAX = os.path.join("lib", "mathjax", "es5", "tex-svg.js")     # in a conda environment with the mathjax package


def mathjax_file():
    """MathJax 3 (tex-svg.js) of the running conda environment, or None."""
    for prefix in (sys.prefix, os.environ.get("CONDA_PREFIX")):
        if prefix and os.path.isfile(os.path.join(prefix, MATHJAX)):
            return os.path.join(prefix, MATHJAX)
    return None


def html_latex(latex):
    """True if the interactive figures can show LaTeX (latex asked and MathJax installed); says why not."""
    if latex and not mathjax_file():
        _warn_once("[latex] MathJax is not installed in this environment: the interactive figures show the labels "
                   "as HTML (cos φ, ū). Add it with: conda env update -f environment.yml --prune")
        return False
    return bool(latex)


def plotly_text(text):
    """A label written for matplotlib (mathtext between $...$) as plotly draws it without MathJax:
    "$\\cos\\phi$: $\\bar{u}(x_1)$" -> "cos φ: ū(x<sub>1</sub>)". Text outside $...$ is kept as it is."""
    if not text or "$" not in text:
        return text
    parts = text.split("$")
    if len(parts) % 2 == 0:                                   # an odd number of $: not math, keep it
        return text
    import unicodedata                                        # ū as one character where Unicode has it
    return unicodedata.normalize("NFC", "".join(_math_to_html(p) if i % 2 else p for i, p in enumerate(parts)))


def science_axes(ax):
    """Ticks on the four borders, pointing inwards, with minor ticks (a common style in HEP papers)."""
    ax.minorticks_on()
    ax.tick_params(which="both", direction="in", top=True, right=True, bottom=True, left=True)
    ax.tick_params(which="major", length=6, width=0.8)
    ax.tick_params(which="minor", length=3, width=0.6)
    for side in ("top", "right", "bottom", "left"):
        ax.spines[side].set_linewidth(0.8)


# --------------------------------------------------------------------------- the x axis

X_SCALES = ("hybrid", "log", "linear")


class XScale:
    """The x axis of a figure. "hybrid" puts x < split on a log scale in the left half and x >= split on a linear
    scale in the right half (split at the centre, no seam): small x and large x are both readable. "log" and
    "linear" are the usual axes. The same object draws matplotlib (apply) and plotly (plotly_x, plotly_axis) and
    describes the axis in the figure data (to_json)."""

    def __init__(self, kind="hybrid", xmin=1e-4, xmax=1.0, split=0.1, lin_step=0.2):
        kind = {"lin": "linear"}.get(str(kind).lower(), str(kind).lower())
        if kind not in X_SCALES:
            raise ValueError("x scale must be one of %s (got %r)" % (", ".join(X_SCALES), kind))
        if not 0 < xmin < xmax:
            raise ValueError("need 0 < xmin < xmax for the x axis (got %g, %g)" % (xmin, xmax))
        if kind == "hybrid" and not xmin < split < xmax:      # the split is outside the range: one kind is enough
            kind = "log" if xmax <= split else "linear"
        if lin_step <= 0:
            raise ValueError("the step of the linear ticks must be positive")
        self.kind, self.xmin, self.xmax, self.split, self.lin_step = kind, float(xmin), float(xmax), float(split), float(lin_step)

    @classmethod
    def from_json(cls, kind, axis=None, values=None):
        """From a panel of figure data ("x_scale" and "x_axis"); the range comes from the data if not given."""
        axis = axis or {}
        finite = [v for v in (values or []) if v is not None and v > 0]
        lo = axis.get("min", min(finite) if finite else 1e-4)
        hi = axis.get("max", max(finite) if finite else 1.0)
        return cls(kind, lo, hi, axis.get("split", 0.1), axis.get("lin_step", 0.2))

    def to_json(self):
        return {"min": self.xmin, "max": self.xmax, "split": self.split, "lin_step": self.lin_step} \
            if self.kind == "hybrid" else None

    def grid(self, n):
        """n points that look evenly spread on this axis (for hybrid: half below split, half above)."""
        import numpy as np
        if self.kind == "log":
            return np.geomspace(self.xmin, self.xmax, n)
        if self.kind == "linear":
            return np.linspace(self.xmin, self.xmax, n)
        n_log = n // 2
        return np.concatenate([np.geomspace(self.xmin, self.split, n_log, endpoint=False),
                               np.linspace(self.split, self.xmax, n - n_log)])

    # ---- the transform of the hybrid axis: x -> u in [0, 1], split at u = 0.5
    def forward(self, x):
        import numpy as np
        x = np.asarray(x, dtype=float)
        lx, ls, l0 = np.log10(np.clip(x, 1e-300, None)), math.log10(self.split), math.log10(self.xmin)
        return np.where(x < self.split, 0.5 * (lx - l0) / (ls - l0), 0.5 + 0.5 * (x - self.split) / (self.xmax - self.split))

    def inverse(self, u):
        import numpy as np
        u = np.asarray(u, dtype=float)
        ls, l0 = math.log10(self.split), math.log10(self.xmin)
        with np.errstate(over="ignore"):
            return np.where(u < 0.5, 10.0 ** (l0 + 2.0 * u * (ls - l0)), self.split + 2.0 * (u - 0.5) * (self.xmax - self.split))

    def ticks(self):
        """(major values, their labels as (matplotlib, plotly), minor values) for the hybrid axis."""
        eps = 1e-9
        majors = [10.0 ** k for k in range(math.ceil(math.log10(self.xmin) - eps), math.floor(math.log10(self.split) + eps) + 1)]
        labels = [("$10^{%d}$" % round(math.log10(v)), "10<sup>%d</sup>" % round(math.log10(v))) for v in majors]
        k = 1
        while self.lin_step * k <= self.xmax * (1 + eps):
            v = round(self.lin_step * k, 12)
            if v > self.split * (1 + eps):
                majors.append(v)
                close = 0.5 * (v - self.split) / (self.xmax - self.split) < 0.08     # would overlap the split's label
                labels.append(("", "") if close else ("$%g$" % v, "%g" % v))   # math, like the 10^n labels
            k += 1
        minors = [m * 10.0 ** k for k in range(math.floor(math.log10(self.xmin)), math.ceil(math.log10(self.split)))
                  for m in range(2, 10) if self.xmin <= m * 10.0 ** k < self.split]
        step, k = self.lin_step / 4.0, 1
        while step * k < self.xmax * (1 + eps):
            v = round(step * k, 12)
            if v > self.split * (1 + eps) and all(abs(v - M) > eps for M in majors):
                minors.append(v)
            k += 1
        return majors, labels, minors

    def apply(self, ax, axis="x"):
        """Set this scale, its limits and its ticks on a matplotlib axes (call after science_axes)."""
        set_scale, set_lim = (ax.set_xscale, ax.set_xlim) if axis == "x" else (ax.set_yscale, ax.set_ylim)
        if self.kind == "hybrid":
            from matplotlib.ticker import FixedLocator, FixedFormatter, NullFormatter
            set_scale("function", functions=(self.forward, self.inverse))
            majors, labels, minors = self.ticks()
            a = ax.xaxis if axis == "x" else ax.yaxis
            a.set_major_locator(FixedLocator(majors))
            a.set_major_formatter(FixedFormatter([m for m, _ in labels]))
            a.set_minor_locator(FixedLocator(minors))
            a.set_minor_formatter(NullFormatter())
        else:
            set_scale(self.kind)
        set_lim(self.xmin, self.xmax)

    def plotly_x(self, x):
        """The coordinates to give plotly: x itself, or u = forward(x) on the hybrid axis (the real x goes in
        customdata for the hover)."""
        return self.forward(x).tolist() if self.kind == "hybrid" else (x.tolist() if hasattr(x, "tolist") else list(x))

    hover_x = "%{customdata:.4g}"

    def plotly_axis(self):
        """Keyword arguments of fig.update_xaxes (or update_yaxes) for this axis."""
        if self.kind == "hybrid":
            majors, labels, minors = self.ticks()
            return dict(type="linear", range=[0.0, 1.0], tickmode="array", tickvals=self.forward(majors).tolist(),
                        ticktext=[p for _, p in labels], minor=dict(tickmode="array", tickvals=self.forward(minors).tolist(),
                                                                    ticks="inside", ticklen=3, showgrid=False))
        if self.kind == "log":
            return dict(type="log", range=[math.log10(self.xmin), math.log10(self.xmax)])
        return dict(type="linear", range=[self.xmin, self.xmax])


def x_scale_option(config_value=None, xlog=None):
    """The x scale a tool asked for: its option ("hybrid", "log", "linear"), else the old boolean xlog (True:
    log, False: linear), else the default, hybrid."""
    if config_value:
        return config_value
    if xlog is not None:
        return "log" if xlog else "linear"
    return "hybrid"


def output_paths(output, formats=None):
    """The files to write: `output` with each extension in `formats` (default: the extension of
    `output`, or png). formats may be a list or a string such as "png pdf"."""
    base, ext = os.path.splitext(output)
    if isinstance(formats, str):
        formats = formats.replace(",", " ").split()
    formats = [f.lower().lstrip(".") for f in (formats or [ext.lstrip(".") or "png"])]
    bad = [f for f in formats if f not in STATIC_FORMATS]
    if bad:
        raise ValueError("unknown figure format(s) %s; use %s (and interactive: true for .html)"
                         % (bad, ", ".join(STATIC_FORMATS)))
    return [base + "." + f for f in dict.fromkeys(formats)]


def save_figure(fig, output, formats=None, dpi=200):
    """Save a matplotlib figure in every requested format; returns the paths written.
    PDF and SVG are vector formats: best for papers. PNG is for quick looks and slides."""
    import matplotlib
    if matplotlib.rcParams["text.usetex"]:                    # LaTeX: texts made safe (& and # stop latex)
        for t in fig.findobj(matplotlib.text.Text):
            t.set_text(tex_text(t.get_text()))
    paths = output_paths(output, formats)
    for p in paths:
        os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
        fig.savefig(p, dpi=dpi, bbox_inches="tight")
    return paths


def html_path(output):
    return os.path.splitext(output)[0] + ".html"


def plotly_science_layout(fig):
    """Scientific look for plotly: mirrored axes (lines and ticks on all four borders), ticks
    inside, minor ticks, white background."""
    axis = dict(showline=True, linecolor="black", linewidth=1, mirror="allticks", ticks="inside",
                ticklen=6, minor=dict(ticks="inside", ticklen=3, showgrid=False),
                showgrid=True, gridcolor="rgba(0,0,0,0.08)", zeroline=False,
                exponentformat="power", showexponent="all")     # 10^-4, not 100µ
    fig.update_xaxes(**axis)
    fig.update_yaxes(**axis)
    fig.update_layout(template="simple_white", hovermode="x unified",
                      legend=dict(bgcolor="rgba(255,255,255,0.8)"))
    return fig


def save_html(fig, path, latex=False):
    """Self-contained interactive HTML: the plotly library is embedded (about 4 MB), so the file
    opens in any browser without internet. latex=True also embeds MathJax (about 2 MB more) so that labels
    written as $...$ (plotly_latex) are typeset, offline as well."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    js = mathjax_file() if latex else None
    if not js:
        fig.write_html(path, include_plotlyjs=True, full_html=True)
        return path
    with open(js) as f:
        mathjax = f.read()
    html = fig.to_html(include_plotlyjs=True, full_html=True)
    config = ('<script>window.MathJax = {tex: {inlineMath: [["$", "$"], ["\\\\(", "\\\\)"]]}, '
              'svg: {fontCache: "global"}, startup: {typeset: false}};</script>')
    html = html.replace("<head>", "<head>\n%s\n<script>%s</script>" % (config, mathjax.replace("</script", "<\\/script")), 1)
    with open(path, "w") as f:
        f.write(html)
    return path


def plotly_available():
    try:
        import plotly  # noqa: F401
        return True
    except ImportError:
        return False


# --------------------------------------------------------------------------- figure data (.json)

DATA_SCHEMA = "active-figure-data/1"


def _numbers(values):
    """A list of floats for JSON: NaN and infinities become null; numpy arrays are accepted."""
    if values is None:
        return None
    out = []
    for v in (values.tolist() if hasattr(values, "tolist") else values):
        v = None if v is None else float(v)
        out.append(v if v is not None and math.isfinite(v) else None)
    return out


def series(name, x, y, y_low=None, y_high=None, label=None, color=None):
    """One curve of a panel, optionally with a band (y_low, y_high)."""
    return {"name": name, "label": label or name, "color": color, "x": _numbers(x), "y": _numbers(y),
            "y_low": _numbers(y_low), "y_high": _numbers(y_high)}


def panel(series_list, title="", x_label="x", y_label="", x_scale="linear", y_scale="linear", y_range=None,
          hlines=(), row=0, col=0):
    """One set of axes: its labels, scales and curves (row and col place it in a grid of panels). x_scale is
    "log", "linear", or an XScale (a hybrid one is described in "x_axis")."""
    xs = x_scale if isinstance(x_scale, XScale) else None
    p = {"row": row, "col": col, "title": title, "x_label": x_label, "y_label": y_label,
         "x_scale": xs.kind if xs else x_scale, "y_scale": y_scale, "y_range": list(y_range) if y_range else None,
         "hlines": list(hlines), "series": list(series_list)}
    if xs and xs.kind == "hybrid":
        p["x_axis"] = xs.to_json()
    return p


DATA_DIR = "figure_data"


def data_path(output):
    """<figure folder>/figure_data/<figure name>.data.json: kept apart from the figures (it is a record of their
    numbers), and never the name of a configuration such as correlation.json."""
    folder, name = os.path.split(os.path.splitext(output)[0])
    return os.path.join(folder, DATA_DIR, name + ".data.json")


def figure_base(data_file):
    """The figure (without extension) a .data.json belongs to: plots/figure_data/fig.data.json -> plots/fig.
    Files written next to the figure (aCtive 1.5.x) are understood too."""
    base = data_file[:-len(".data.json")] if data_file.endswith(".data.json") else os.path.splitext(data_file)[0]
    folder, name = os.path.split(base)
    if os.path.basename(folder) == DATA_DIR:
        folder = os.path.dirname(folder)
    return os.path.join(folder, name)


def map_panel(x, y, z, title="", x_label="x", y_label="y", z_label="", x_scale="linear", y_scale="linear",
              z_range=None, contours=(), row=0, col=0):
    """A panel with a function of two variables: z[j][i] = z(x[i], y[j]). The scales may be XScale objects."""
    p = {"row": row, "col": col, "kind": "map", "title": title, "x_label": x_label, "y_label": y_label,
         "x_scale": getattr(x_scale, "kind", x_scale), "y_scale": getattr(y_scale, "kind", y_scale), "y_range": None,
         "hlines": [], "series": [], "z_label": z_label, "z_range": list(z_range) if z_range else None,
         "contours": list(contours), "x": _numbers(x), "y": _numbers(y), "z": [_numbers(r) for r in z]}
    for key, sc in (("x_axis", x_scale), ("y_axis", y_scale)):
        if isinstance(sc, XScale) and sc.kind == "hybrid":
            p[key] = sc.to_json()
    return p


def save_data(output, title, panels, meta=None):
    """Write the numbers of a figure (figure_data/<figure name>.data.json beside it); returns the path.
    The same figure gives the same file (fixed key order, no timestamps). A file there that is not figure
    data is never overwritten."""
    path = data_path(output)
    if os.path.exists(path):
        try:
            load_data(path)
        except (OSError, ValueError):
            raise ValueError("%s exists and is not aCtive figure data: not overwritten (choose another output name)"
                             % path)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    data = {"schema": DATA_SCHEMA, "title": title, "meta": meta or {}, "panels": list(panels)}
    with open(path, "w") as f:
        json.dump(data, f, indent=1)
        f.write("\n")
    return path


def load_data(path):
    with open(path) as f:
        data = json.load(f)
    if data.get("schema") != DATA_SCHEMA:
        raise ValueError("%s is not an aCtive figure data file (schema %s)" % (path, DATA_SCHEMA))
    return data


def _rgba(color, alpha):
    if not color or not color.startswith("#") or len(color) != 7:
        return None
    return "rgba(%d,%d,%d,%g)" % (int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16), alpha)


def plotly_from_data(data, latex=False):
    """A plotly figure rebuilt from figure data (save_data / load_data): one subplot per panel, bands as
    filled areas. latex=True keeps the labels as LaTeX (save it with save_html(..., latex=True)). Needs plotly."""
    lab = plotly_label(latex)
    from plotly.subplots import make_subplots
    import plotly.graph_objects as go
    panels = data["panels"]
    rows = max(p["row"] for p in panels) + 1
    cols = max(p["col"] for p in panels) + 1
    fig = make_subplots(rows=rows, cols=cols, shared_xaxes=True, vertical_spacing=0.06, horizontal_spacing=0.06,
                        subplot_titles=[lab(next((p["title"] for p in panels if p["row"] == r and p["col"] == c
                                                  and not (len(panels) == 1 and p["title"] == data.get("title"))), ""))
                                        for r in range(rows) for c in range(cols)])
    shown, hybrid = set(), False
    for p in panels:
        r, c = p["row"] + 1, p["col"] + 1
        if p.get("kind") == "map":
            xs = XScale.from_json(p["x_scale"], p.get("x_axis"), p["x"])
            ys = XScale.from_json(p["y_scale"], p.get("y_axis"), p["y"])
            px, py = xs.plotly_x(p["x"]), ys.plotly_x(p["y"])
            real = [[[xv, yv] for xv in p["x"]] for yv in p["y"]]
            lo, hi = p.get("z_range") or (None, None)
            fig.add_trace(go.Heatmap(x=px, y=py, z=p["z"], zmin=lo, zmax=hi, colorscale="RdBu_r", customdata=real,
                                     colorbar=dict(title=plotly_text(p.get("z_label", ""))),  # MathJax misplaces it
                                     name=plotly_text(p.get("title", "")),  # hover: no MathJax there
                                     hovertemplate="x=%{customdata[0]:.3g}<br>y=%{customdata[1]:.3g}<br>z=%{z:.3f}"
                                                   "<extra></extra>"), row=r, col=c)
            for level in p.get("contours", []):
                fig.add_trace(go.Contour(x=px, y=py, z=p["z"], showscale=False, hoverinfo="skip",
                                         contours=dict(start=level, end=level, size=1, coloring="none"),
                                         line=dict(color="black", width=1, dash="dash" if level < 0 else "solid"),
                                         showlegend=False), row=r, col=c)
            fig.update_xaxes(title_text=lab(p["x_label"]), row=r, col=c, **xs.plotly_axis())
            fig.update_yaxes(title_text=lab(p["y_label"]), row=r, col=c, **ys.plotly_axis())
            continue
        xs = XScale.from_json(p["x_scale"], p.get("x_axis"), [v for s in p["series"] for v in s["x"]])
        hybrid = hybrid or xs.kind == "hybrid"
        for s in p["series"]:
            sx = xs.plotly_x(s["x"])
            if s.get("y_low") is not None and s.get("y_high") is not None:
                fig.add_trace(go.Scatter(x=sx, y=s["y_high"], mode="lines", line=dict(width=0), showlegend=False,
                                         legendgroup=s["name"], hoverinfo="skip"), row=r, col=c)
                fig.add_trace(go.Scatter(x=sx, y=s["y_low"], mode="lines", line=dict(width=0), fill="tonexty",
                                         fillcolor=_rgba(s.get("color"), 0.25), showlegend=False,
                                         legendgroup=s["name"], hoverinfo="skip"), row=r, col=c)
            fig.add_trace(go.Scatter(x=sx, y=s["y"], mode="lines", name=lab(s["label"]), legendgroup=s["name"],
                                     showlegend=s["name"] not in shown, customdata=s["x"],
                                     hovertemplate="%s<br>x = %s<br>y = %%{y:.5g}<extra></extra>"
                                                   % (plotly_text(s["label"]), XScale.hover_x),
                                     line=dict(color=s.get("color"), width=2) if s.get("color") else dict(width=2)),
                          row=r, col=c)
            shown.add(s["name"])
        for h in p.get("hlines", []):
            fig.add_hline(y=h, line_color="gray", line_width=0.8, row=r, col=c)
        fig.update_xaxes(row=r, col=c, title_text=lab(p["x_label"]) if p["row"] == rows - 1 else None,
                         **xs.plotly_axis())
        y_range = p.get("y_range")
        if y_range and p["y_scale"] == "log":                      # plotly wants log10 limits on a log axis
            y_range = [math.log10(v) for v in y_range] if all(v and v > 0 for v in y_range) else None
        fig.update_yaxes(type=p["y_scale"], title_text=lab(p["y_label"]), range=y_range, row=r, col=c)
    plotly_science_layout(fig)
    if hybrid or any(p.get("kind") == "map" for p in panels):
        fig.update_layout(hovermode="closest")       # on a hybrid axis the shared hover header would show u, not x
    fig.update_layout(title=lab(data.get("title", "")), width=max(800, 380 * cols + 120), height=320 * rows + 160)
    return fig
