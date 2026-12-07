# Figures: formats, interactive plots, data and `.pds` sets

Every plotting tool shares the same options and style through `src/plot/figstyle.py`. The tools are `plot-pdfs`, the L2 figures and `epump-analysis`.

- **Formats.** In JSON, use `"formats": ["png", "pdf"]`; in `.in` files, `FORMATS = png pdf`. The choices are `png`, `pdf`, `svg`, `eps` and `jpg`. PDF and SVG are vector formats for papers.
- **Interactive.** `"interactive": true` (or `INTERACTIVE = Y`) also writes a plotly `.html` with zoom, pan and values on hover. The file includes the plotly library, about 5 MB, so it opens in any browser without internet, also on HPCC.
- **Scientific style.** Ticks on all four borders, pointing in, with minor ticks. Log axes use powers of ten, in both the static and the interactive figures.

## Figure data: every figure comes with its numbers

Every figure (PDF comparisons, L2, correlation cosines and maps) is written together with `figure_data/<figure>.data.json`, in a subfolder of the figure's folder (`plots/fig.png` → `plots/figure_data/fig.data.json`), since it is a record of the figure's numbers: its panels with axis labels and scales, and its curves with `x`, `y` and, for bands, `y_low`/`y_high` (schema `active-figure-data/1`, described in `src/plot/figstyle.py`). Use it for your own analysis (`json.load`, pandas) or to remake the figure:

```sh
active-replot plots/figure_data/pdf_comparison.data.json    # interactive plotly .html: plots/pdf_comparison.replot.html
```

The file is deterministic (the same figure gives the same bytes) and never overwrites a file that is not figure data, such as a configuration with the same name.

## Plot a PDF set that is still `.pds` (fit output)

Sets do not need to be converted to LHAPDF before they are plotted. In the `plot-pdfs` configuration, a set given as `{"pds": folder, "prefix": "CT18ev"}` is read from its CTEQ `.pds` tables (`PREFIX.00.pds`, `PREFIX.01.pds`, …) with ePump's interpolation, ported to Python in `src/epump/l2_dta.py`. It can be compared with LHAPDF sets in the same figure, ratios included:

```json
{"sets": {"CT18NNLO": "pdfsets",
          "CT18up": {"pds": "/path/to/CT18up", "prefix": "CT18ev", "error_cl": 90}},
 "Q": 100, "cl": 90, "output": "plots/ct18up_vs_ct18nnlo.png"}
```

The uncertainty bands use LHAPDF's asymmetric Hessian formula. Compared with `uncertainty()` of LHAPDF on CT18NNLO, they agree to 10⁻¹¹. A `.pds` file does not record the confidence level of its eigenvectors, so `error_cl` gives it; the default, 90, is the CTEQ convention. Converting a finished set to LHAPDF format is a separate step, for example with DragonWell's `p2lFullSet`.

The parton codes of LHAPDF and of the `.pds` reader are compared in [`parton_numbering.md`](parton_numbering.md).
