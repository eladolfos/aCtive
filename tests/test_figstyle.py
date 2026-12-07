"""src/plot/figstyle.py: output paths and formats (no plotting library needed), and the
scientific style and outputs when matplotlib/plotly are available (cteq-active)."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src" / "plot"))
import figstyle  # noqa: E402

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:
    plt = None


class FigstyleTests(unittest.TestCase):
    def test_output_paths(self):
        self.assertEqual(figstyle.output_paths("plots/a.png"), ["plots/a.png"])
        self.assertEqual(figstyle.output_paths("plots/a.png", ["png", "pdf"]), ["plots/a.png", "plots/a.pdf"])
        self.assertEqual(figstyle.output_paths("a.png", "pdf, svg"), ["a.pdf", "a.svg"])
        self.assertEqual(figstyle.html_path("plots/a.png"), "plots/a.html")
        with self.assertRaises(ValueError):
            figstyle.output_paths("a.png", ["html"])

    @unittest.skipIf(plt is None, "needs matplotlib (conda environment cteq-active)")
    def test_science_axes_and_save(self):
        fig, ax = plt.subplots()
        ax.plot([1, 2], [1, 2])
        figstyle.science_axes(ax)
        major = ax.xaxis.get_major_ticks()[0]
        self.assertTrue(major.tick2line.get_visible())            # ticks on the top border too
        with tempfile.TemporaryDirectory() as d:
            files = figstyle.save_figure(fig, os.path.join(d, "f.png"), ["png", "pdf"])
            self.assertTrue(all(os.path.getsize(f) > 0 for f in files))
            self.assertEqual(open(files[1], "rb").read(4), b"%PDF")
        plt.close(fig)

    @unittest.skipUnless(figstyle.plotly_available(), "needs plotly (conda environment cteq-active)")
    def test_html(self):
        import plotly.graph_objects as go
        fig = figstyle.plotly_science_layout(go.Figure(go.Scatter(x=[1e-3, 1e-1], y=[1, 2])))
        with tempfile.TemporaryDirectory() as d:
            p = figstyle.save_html(fig, os.path.join(d, "f.html"))
            text = open(p).read()
        self.assertIn('"mirror":"allticks"', text)
        self.assertIn("Plotly.newPlot", text)


class FigureDataTests(unittest.TestCase):
    """The .data.json written with every figure (standard library only, except the plotly rebuild)."""

    def data(self):
        band = figstyle.series("CT18", [1e-3, 1e-2, 0.1], [1.0, float("nan"), 3.0], [0.9, 1.8, 2.7], [1.1, 2.2, float("inf")],
                               label="CT18NNLO", color="#2a78d6")
        line = figstyle.series("E160", [0.01, 0.1], [0.5, -0.5])
        return [figstyle.panel([band], "g", "x", "x g(x, Q)", "log", y_range=(0.5, 4)),
                figstyle.panel([line], "", "x", "ratio", "log", hlines=[1.0], row=1)]

    def test_save_and_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "fig.png")
            path = figstyle.save_data(out, "Q = 100 GeV", self.data(), {"tool": "test"})
            self.assertEqual(path, os.path.join(tmp, "figure_data", "fig.data.json"))   # apart; never a config's name
            self.assertEqual(figstyle.figure_base(path), os.path.join(tmp, "fig"))
            self.assertEqual(figstyle.figure_base(os.path.join(tmp, "fig.data.json")), os.path.join(tmp, "fig"))  # 1.5.x
            d = figstyle.load_data(path)
            self.assertEqual(d["schema"], "active-figure-data/1")
            s = d["panels"][0]["series"][0]
            self.assertEqual((s["y"], s["y_high"], s["label"]), ([1.0, None, 3.0], [1.1, 2.2, None], "CT18NNLO"))
            self.assertIsNone(d["panels"][1]["series"][0]["y_low"])
            first = Path(path).read_bytes()
            figstyle.save_data(out, "Q = 100 GeV", self.data(), {"tool": "test"})     # same figure, same bytes
            self.assertEqual(Path(path).read_bytes(), first)

    def test_never_overwrites_other_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            other = Path(tmp) / "figure_data" / "fig.data.json"
            other.parent.mkdir()
            other.write_text('{"quantity": "correlation"}')
            with self.assertRaisesRegex(ValueError, "not overwritten"):
                figstyle.save_data(os.path.join(tmp, "fig.png"), "t", self.data())
            self.assertEqual(other.read_text(), '{"quantity": "correlation"}')
            with self.assertRaises(ValueError):
                figstyle.load_data(str(other))

    @unittest.skipUnless(figstyle.plotly_available(), "needs plotly (conda environment cteq-active)")
    def test_plotly_rebuild(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = figstyle.save_data(os.path.join(tmp, "fig.png"), "t", self.data())
            fig = figstyle.plotly_from_data(figstyle.load_data(path))
            self.assertEqual(len(fig.data), 4)                 # band (2 traces) + line, and the second panel's line
            self.assertEqual(fig.layout.yaxis.type, "linear")
            self.assertEqual(fig.layout.xaxis.type, "log")
            sys.path.insert(0, str(Path(figstyle.__file__).parent))
            import replot
            self.assertEqual(replot.main([path]), 0)
            self.assertTrue(os.path.isfile(os.path.join(tmp, "fig.replot.html")))      # beside the figure

    def test_plotly_text(self):
        t = figstyle.plotly_text
        self.assertEqual(t(r"$\cos\phi$: $g(x_1)$ vs $\bar{u}(x_2)$, CT18NNLO"), "cos φ: g(x<sub>1</sub>) vs ū(x<sub>2</sub>), CT18NNLO")
        self.assertEqual(t(r"$\alpha_s(M_Z)$"), "α<sub>s</sub>(M<sub>Z</sub>)")
        self.assertEqual(t(r"$\Delta\chi^2$ and $10^{-3}$"), "Δχ<sup>2</sup> and 10<sup>-3</sup>")
        self.assertEqual(t(r"$L_2$ sensitivity"), "L<sub>2</sub> sensitivity")
        self.assertEqual(t("x g(x, Q)"), "x g(x, Q)")                       # no math: unchanged
        self.assertEqual(t("price 5$"), "price 5$")                          # a lone $ is not math

    def test_latex_labels(self):
        """latex: true keeps LaTeX: whole-label $...$ for MathJax, and texts made safe for matplotlib's usetex."""
        L = figstyle.plotly_latex
        self.assertEqual(L(r"$\cos\phi$: $g(x_1)$ vs $\bar{u}(x_2)$, 68% CL"),
                         r"$\cos\phi\text{: }g(x_1)\text{ vs }\bar{u}(x_2)\text{, 68% CL}$")
        self.assertEqual(L(r"$L_2$ sensitivity"), r"$L_2\text{ sensitivity}$")
        self.assertEqual(L("x g(x, Q)"), "x g(x, Q)")                         # no math: plain text
        self.assertIs(figstyle.plotly_label(False), figstyle.plotly_text)
        self.assertEqual(figstyle.tex_text(r"Bands: 68% CL, A & B #1, $a\&b$"), r"Bands: 68\% CL, A \& B \#1, $a\&b$")
        self.assertEqual(figstyle.tex_text(r"5\% done"), r"5\% done")         # already escaped

    def test_latex_fallbacks(self):
        """Without MathJax or a TeX installation, latex: true warns once and keeps the default rendering."""
        import io
        from contextlib import redirect_stdout
        orig_mj, orig_which = figstyle.mathjax_file, figstyle.shutil.which
        figstyle.mathjax_file = lambda: None
        figstyle.shutil.which = lambda name: None
        figstyle._WARNED.clear()
        try:
            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertFalse(figstyle.html_latex(True))
                self.assertFalse(figstyle.html_latex(True))
                self.assertFalse(figstyle.html_latex(False))
                if plt is not None:
                    self.assertFalse(figstyle.mpl_style(True))
                    self.assertFalse(matplotlib.rcParams["text.usetex"])
            self.assertEqual(buf.getvalue().count("MathJax is not installed"), 1)
            self.assertEqual(figstyle.latex_missing(), ["latex", "dvipng", "gs"])
        finally:
            figstyle.mathjax_file, figstyle.shutil.which = orig_mj, orig_which
            figstyle._WARNED.clear()

    @unittest.skipUnless(figstyle.plotly_available() and figstyle.mathjax_file(), "needs plotly and mathjax (cteq-active)")
    def test_html_with_mathjax(self):
        import plotly.graph_objects as go
        fig = go.Figure(go.Scatter(x=[1, 2], y=[1, 2], name=figstyle.plotly_latex(r"$\bar{u}$")))
        with tempfile.TemporaryDirectory() as tmp:
            plain = figstyle.save_html(fig, os.path.join(tmp, "a.html"))
            tex = figstyle.save_html(fig, os.path.join(tmp, "b.html"), latex=True)
            a, b = open(plain).read(), open(tex).read()
            self.assertNotIn("window.MathJax", a)
            self.assertIn("window.MathJax", b)
            self.assertIn("MathJax", b[:b.index("</head>")])                  # embedded, not from a CDN
            self.assertNotIn("cdnjs", b)
            self.assertGreater(len(b) - len(a), 1_000_000)

    def test_hybrid_axis(self):
        xs = figstyle.XScale("hybrid", 1e-5, 1.0, 0.1)
        u = list(xs.forward([1e-5, 1e-3, 0.1, 0.55, 1.0]))
        self.assertEqual([round(v, 12) for v in u], [0.0, 0.25, 0.5, 0.75, 1.0])        # split at the centre
        back = xs.inverse(xs.forward([2e-4, 0.07, 0.3]))
        for a, b in zip(back, [2e-4, 0.07, 0.3]):
            self.assertAlmostEqual(a, b, places=12)
        majors, labels, minors = xs.ticks()
        self.assertEqual(majors, [1e-5, 1e-4, 1e-3, 1e-2, 0.1, 0.2, 0.4, 0.6, 0.8, 1.0])
        self.assertEqual([p for _, p in labels][3:7], ["10<sup>-2</sup>", "10<sup>-1</sup>", "", "0.4"])  # 0.2: too close
        self.assertIn(0.05, minors)
        self.assertIn(0.25, minors)
        g = xs.grid(10)
        self.assertEqual((len(g), list(g) == sorted(g), g[0], g[-1]), (10, True, 1e-5, 1.0))
        self.assertEqual(sum(v < 0.1 for v in g), 5)                                    # half of the points per side
        self.assertEqual(figstyle.XScale("hybrid", 0.2, 0.9).kind, "linear")             # split outside the range
        self.assertEqual(figstyle.XScale("hybrid", 1e-4, 0.05).kind, "log")
        self.assertEqual(figstyle.XScale("lin", 0.1, 0.9).kind, "linear")
        with self.assertRaises(ValueError):
            figstyle.XScale("sqrt")
        self.assertEqual(figstyle.x_scale_option(None, None), "hybrid")                  # the default
        self.assertEqual(figstyle.x_scale_option(None, True), "log")                     # old configurations
        self.assertEqual(figstyle.x_scale_option("linear", True), "linear")
        p = figstyle.panel([], "", "x", "y", xs)
        self.assertEqual((p["x_scale"], p["x_axis"]), ("hybrid", {"min": 1e-5, "max": 1.0, "split": 0.1, "lin_step": 0.2}))
        self.assertNotIn("x_axis", figstyle.panel([], "", "x", "y", figstyle.XScale("log", 1e-4, 1)))

    @unittest.skipUnless(figstyle.plotly_available(), "needs plotly (conda environment cteq-active)")
    def test_hybrid_plotly(self):
        xs = figstyle.XScale("hybrid", 1e-4, 1.0, 0.1)
        curve = figstyle.series("c", [1e-4, 0.01, 0.1, 0.5, 1.0], [1, 2, 3, 4, 5])
        fig = figstyle.plotly_from_data({"schema": figstyle.DATA_SCHEMA, "title": "t", "meta": {},
                                         "panels": [figstyle.panel([curve], "", "x", "y", xs)]})
        tr = fig.data[0]
        self.assertEqual([round(v, 9) for v in tr.x], [0.0, round(1 / 3, 9), 0.5, round(0.5 + 0.2 / 0.9, 9), 1.0])  # u
        self.assertEqual(list(tr.customdata), [1e-4, 0.01, 0.1, 0.5, 1.0])              # the hover shows the real x
        self.assertEqual(fig.layout.xaxis.tickmode, "array")
        self.assertIn("10<sup>-2</sup>", fig.layout.xaxis.ticktext)

    @unittest.skipUnless(figstyle.plotly_available(), "needs plotly (conda environment cteq-active)")
    def test_plotly_labels_translated(self):
        curve = figstyle.series("c", [0.1, 0.5], [1, 2], label=r"$\bar{d}$")
        fig = figstyle.plotly_from_data({"schema": figstyle.DATA_SCHEMA, "title": r"$\cos\phi$ at $Q_0$", "meta": {},
                                         "panels": [figstyle.panel([curve], "", r"$x_1$", r"$L_2$", "linear")]})
        self.assertEqual(fig.layout.title.text, "cos φ at Q<sub>0</sub>")
        self.assertEqual((fig.layout.xaxis.title.text, fig.layout.yaxis.title.text), ("x<sub>1</sub>", "L<sub>2</sub>"))
        self.assertEqual(fig.data[0].name, "d\u0304")

    def test_map_panel(self):
        m = figstyle.map_panel([1e-3, 1e-2], [0.1, 0.5, 0.9], [[1.0, 0.5], [0.2, float("nan")], [-0.7, -1.0]],
                               "g-u", "x1", "x2", "cos", "log", "log", (-1, 1), (-0.7, 0.7))
        self.assertEqual((m["kind"], m["series"], m["z"][1]), ("map", [], [0.2, None]))
        with tempfile.TemporaryDirectory() as tmp:
            path = figstyle.save_data(os.path.join(tmp, "c.png"), "t", [m])
            self.assertEqual(figstyle.load_data(path)["panels"][0]["z_range"], [-1, 1])
            if figstyle.plotly_available():
                fig = figstyle.plotly_from_data(figstyle.load_data(path))
                self.assertEqual([t.type for t in fig.data], ["heatmap", "contour", "contour"])


if __name__ == "__main__":
    unittest.main()
