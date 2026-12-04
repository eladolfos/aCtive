"""Shared look and output of aCtive's figures (matplotlib and plotly).

    science_axes(ax)                       ticks on all four borders, pointing in, with minor ticks
    save_figure(fig, output, formats)      write the figure in one or more formats (png, pdf, svg, ...)
    plotly_science_layout(fig)             the same scientific look for a plotly figure
    save_html(fig, path)                   self-contained interactive .html (works offline, e.g. on HPCC)

Used by src/plot/pdfplot.py, src/epump/run_l2.py and src/epump/run_epump_plot.py, so every
plot in aCtive has the same style and the same output options.
"""
import os

STATIC_FORMATS = ("png", "pdf", "svg", "eps", "jpg")


def science_axes(ax):
    """Ticks on the four borders, pointing inwards, with minor ticks (a common style in HEP papers)."""
    ax.minorticks_on()
    ax.tick_params(which="both", direction="in", top=True, right=True, bottom=True, left=True)
    ax.tick_params(which="major", length=6, width=0.8)
    ax.tick_params(which="minor", length=3, width=0.6)
    for side in ("top", "right", "bottom", "left"):
        ax.spines[side].set_linewidth(0.8)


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


def save_html(fig, path):
    """Self-contained interactive HTML: the plotly library is embedded (about 4 MB), so the file
    opens in any browser without internet."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.write_html(path, include_plotlyjs=True, full_html=True)
    return path


def plotly_available():
    try:
        import plotly  # noqa: F401
        return True
    except ImportError:
        return False
