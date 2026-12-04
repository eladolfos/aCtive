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


if __name__ == "__main__":
    unittest.main()
