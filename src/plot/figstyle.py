"""Shared look and output of aCtive's figures (matplotlib and plotly).

    science_axes(ax)                       ticks on all four borders, pointing in, with minor ticks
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
A map panel (a function of two variables, e.g. a correlation in the (x1, x2) plane) has "kind": "map",
"series": [] and "x": [...], "y": [...], "z": [[z(x[0], y[0]), z(x[1], y[0]), ...], ...] (z[j][i] at x[i], y[j]),
"z_label", "z_range": [lo, hi] and "contours": [levels drawn as lines].

Used by src/plot/pdfplot.py, src/epump/run_l2.py and src/epump/run_epump_plot.py, so every
plot in aCtive has the same style and the same output options.
"""
import json
import math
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
    """One set of axes: its labels, scales and curves (row and col place it in a grid of panels)."""
    return {"row": row, "col": col, "title": title, "x_label": x_label, "y_label": y_label, "x_scale": x_scale,
            "y_scale": y_scale, "y_range": list(y_range) if y_range else None, "hlines": list(hlines),
            "series": list(series_list)}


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
    """A panel with a function of two variables: z[j][i] = z(x[i], y[j])."""
    return {"row": row, "col": col, "kind": "map", "title": title, "x_label": x_label, "y_label": y_label,
            "x_scale": x_scale, "y_scale": y_scale, "y_range": None, "hlines": [], "series": [],
            "z_label": z_label, "z_range": list(z_range) if z_range else None, "contours": list(contours),
            "x": _numbers(x), "y": _numbers(y), "z": [_numbers(r) for r in z]}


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


def plotly_from_data(data):
    """A plotly figure rebuilt from figure data (save_data / load_data): one subplot per panel, bands as
    filled areas. Needs plotly."""
    from plotly.subplots import make_subplots
    import plotly.graph_objects as go
    panels = data["panels"]
    rows = max(p["row"] for p in panels) + 1
    cols = max(p["col"] for p in panels) + 1
    fig = make_subplots(rows=rows, cols=cols, shared_xaxes=True, vertical_spacing=0.06, horizontal_spacing=0.06,
                        subplot_titles=[next((p["title"] for p in panels if p["row"] == r and p["col"] == c), "")
                                        for r in range(rows) for c in range(cols)])
    shown = set()
    for p in panels:
        r, c = p["row"] + 1, p["col"] + 1
        if p.get("kind") == "map":
            lo, hi = p.get("z_range") or (None, None)
            fig.add_trace(go.Heatmap(x=p["x"], y=p["y"], z=p["z"], zmin=lo, zmax=hi, colorscale="RdBu_r",
                                     colorbar=dict(title=p.get("z_label", "")), name=p.get("title", ""),
                                     hovertemplate="x=%{x:.3g}<br>y=%{y:.3g}<br>z=%{z:.3f}<extra></extra>"),
                          row=r, col=c)
            for level in p.get("contours", []):
                fig.add_trace(go.Contour(x=p["x"], y=p["y"], z=p["z"], showscale=False, hoverinfo="skip",
                                         contours=dict(start=level, end=level, size=1, coloring="none"),
                                         line=dict(color="black", width=1, dash="dash" if level < 0 else "solid"),
                                         showlegend=False), row=r, col=c)
            fig.update_xaxes(type=p["x_scale"], title_text=p["x_label"], row=r, col=c)
            fig.update_yaxes(type=p["y_scale"], title_text=p["y_label"], row=r, col=c)
            continue
        for s in p["series"]:
            if s.get("y_low") is not None and s.get("y_high") is not None:
                fig.add_trace(go.Scatter(x=s["x"], y=s["y_high"], mode="lines", line=dict(width=0), showlegend=False,
                                         legendgroup=s["name"], hoverinfo="skip"), row=r, col=c)
                fig.add_trace(go.Scatter(x=s["x"], y=s["y_low"], mode="lines", line=dict(width=0), fill="tonexty",
                                         fillcolor=_rgba(s.get("color"), 0.25), showlegend=False,
                                         legendgroup=s["name"], hoverinfo="skip"), row=r, col=c)
            fig.add_trace(go.Scatter(x=s["x"], y=s["y"], mode="lines", name=s["label"], legendgroup=s["name"],
                                     showlegend=s["name"] not in shown,
                                     line=dict(color=s.get("color"), width=2) if s.get("color") else dict(width=2)),
                          row=r, col=c)
            shown.add(s["name"])
        for h in p.get("hlines", []):
            fig.add_hline(y=h, line_color="gray", line_width=0.8, row=r, col=c)
        fig.update_xaxes(type=p["x_scale"], row=r, col=c,
                         title_text=p["x_label"] if p["row"] == rows - 1 else None)
        y_range = p.get("y_range")
        if y_range and p["y_scale"] == "log":                      # plotly wants log10 limits on a log axis
            y_range = [math.log10(v) for v in y_range] if all(v and v > 0 for v in y_range) else None
        fig.update_yaxes(type=p["y_scale"], title_text=p["y_label"], range=y_range, row=r, col=c)
    plotly_science_layout(fig)
    if any(p.get("kind") == "map" for p in panels):
        fig.update_layout(hovermode="closest")
    fig.update_layout(title=data.get("title", ""), width=max(800, 380 * cols + 120), height=320 * rows + 160)
    return fig
