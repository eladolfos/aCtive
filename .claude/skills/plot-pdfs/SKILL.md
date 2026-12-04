---
name: plot-pdfs
description: Plot or compare LHAPDF parton distribution function (PDF) sets such as CT18NNLO, CT25NNLO or NNPDF, or change an existing PDF plot (Q, flavours, confidence level, ratio only, axes). Use when the user asks to plot, compare or modify PDFs.
---

# plot-pdfs

Goal: a plot made by the tested code, looked at, and explained with the numbers the script printed.

## Steps

1. **Find out where each set is.** Use the supplied folder or check the project’s pdfsets/ directory. Ask for a location if the set is missing. Check that `<folder>/<NAME>/<NAME>.info` exists. Never guess.
2. **Write `plot.json`.** Its keys are the options below; `sets` is required and maps each set name to the folder that contains it. For a change request, edit the existing file and change only what was asked.
3. **Run it:** `python3 src/core/memory.py exec --kind plot-pdfs --input plot.json --output plots/<output> -- python src/plot/run_plot.py plot.json` (the plain driver command, recorded in the local memory). It saves the PNG in `plots/` and prints, for each flavour and set, the ratio to the first set and the band half-width at a few x values.
4. **Open the PNG** (`plots/<output>`). Fix clipped curves or a ratio range that hides the curves by editing `plot.json` and running again.
5. **Report** in a few lines: what you plotted, the file, what stands out, quoting the printed table.

If the script fails, read the error: `PDF set 'X' not found in ...` means a wrong folder; ask the user.

## Options (keys of `plot.json`; defaults in parentheses)

| key | meaning |
|---|---|
| `sets` | `{"CT18NNLO": "pdfsets", "CT25NNLO": "pdfsets"}`; the **first** set is the denominator of the ratio panels; at most 6 sets |
| `flavors` | `g u d s c b ubar dbar sbar cbar bbar uv dv` (`["g","u","d","ubar"]`) |
| `Q` | scale in GeV (100) |
| `xmin`, `xmax`, `npoints` | x range and number of points (1e-4, 0.9, 200); keep `xmin` at or below 0.001 and `xmax` at or above 0.5 so the printed table covers its x values |
| `cl` | confidence level of the bands in % (68) |
| `xlog`, `ylog`, `ylim` | axis scales (true, false) and y limits such as `[0, 2]` |
| `show` | kind of plot: `"both"` the PDFs with their ratio to the first set underneath (default), `"ratio"` **only the ratio**, `"pdf"` only the PDFs |
| `ratio_ylim` | y range of the ratio, `[0.8, 1.2]` by default; `null` for automatic. Widen it if curves are clipped (large x, low Q) |
| `bands` | draw uncertainty bands (true) |
| `members` | Monte Carlo sets only: `{"NNPDF40_nnlo_as_01180": [1, 2, 3]}` uses only those replicas |
| `labels`, `title` | legend text `{"CT25NNLO": "CT25"}` and figure title |
| `output` | file to save (`plots/pdf_comparison.png`) |

Researchers often want only the ratio between the sets: set `"show": "ratio"`. To go back to the PDFs with the ratio underneath, set `"show": "both"`.

If the user wants something that is not an option (a dark theme, a line width), say it needs a change in `pdfplot.py`.
