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
