#!/usr/bin/env python3
"""Rebuild an aCtive figure in plotly from its .data.json (the numbers every figure is written with).

    python3 replot.py plots/figure_data/figure.data.json     writes plots/figure.replot.html, beside the figure
    python3 replot.py plots/figure_data/figure.data.json -o out.html

The .json format ("active-figure-data/1") is described in figstyle.py; it can also be read directly,
e.g. json.load(...)["panels"][0]["series"][0]["y"], or with pandas.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import figstyle  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("data", help="figure .json written by aCtive")
    ap.add_argument("--latex", action="store_true", help="keep the labels as LaTeX and embed MathJax in the .html")
    ap.add_argument("-o", "--output", help="output .html (default: <figure>.replot.html beside the figure)")
    a = ap.parse_args(argv)
    try:
        data = figstyle.load_data(a.data)
    except (OSError, ValueError) as e:
        print("ERROR: %s" % e)
        return 1
    if not figstyle.plotly_available():
        print("ERROR: plotly is needed (conda environment cteq-active)")
        return 1
    out = a.output or figstyle.figure_base(a.data) + ".replot.html"
    latex = figstyle.html_latex(a.latex)
    figstyle.save_html(figstyle.plotly_from_data(data, latex), out, latex)
    n = sum(len(p["series"]) + (p.get("kind") == "map") for p in data["panels"])
    print("Saved %s (%d panel(s), %d series or maps)" % (out, len(data["panels"]), n))
    return 0


if __name__ == "__main__":
    sys.exit(main())
