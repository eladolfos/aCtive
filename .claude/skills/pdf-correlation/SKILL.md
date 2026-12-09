---
name: pdf-correlation
description: Map the correlation between two PDF flavors of a Hessian set (LHAPDF or CTEQ .pds) over the (x1, x2) plane — e.g. gluon at small x versus gluon at large x, or gluon versus u quark — as color maps with contours and a table of cos phi. Use when the user asks for the correlation between flavors, between two x regions of a PDF, or for a PDF-PDF correlation map or surface plot.
---

# pdf-correlation

Goal: correlation maps made by the tested driver, looked at, and explained with the numbers it printed.

cos phi between f_a(x1, Q1) and f_b(x2, Q2) over the Hessian eigenvector directions: +1 their PDF uncertainties move together, -1 opposite, 0 unrelated (the same cosine as ePump and LHAPDF's `PDFSet::correlation`). Method, format and validation: `docs/pdf_correlation.md`. This is PDF against PDF; the correlation of a PDF with an observable is the `epump-analysis` skill.

## Steps

1. **Ask for what is missing:** the set (LHAPDF name and folder, or a `.pds` folder and prefix), the flavor pairs, Q (or Q1 and Q2), and the x range if not the default 1e-5..0.9. Check the set exists (`<folder>/<NAME>/<NAME>.info`, or `PREFIX.00.pds`, ...). Replica sets (NNPDF) are refused by the driver; say so instead of trying.
2. **Write `corr.json`** in a folder for this map (`active-examples pdf_correlation.json <name>/`, then rename it `corr.json`); `output` and the set folder are relative to it. Keys: `set`, `pairs` (flavor names `g u d s c b ubar dbar sbar cbar bbar uv dv`, never numeric codes), `Q` or `Q1`/`Q2`, `x` (`min`, `max`, `n`, `scale`), `output`, `formats`, `interactive`, `contours` (default ±0.7), `title`, `latex` (true when the user asks for LaTeX labels). For a change request edit only what was asked.
3. **Check:** `active-pdf-corr <name>/corr.json --dry-run`.
4. **Run it:** `active-memory exec --kind pdf-correlation --input <name>/corr.json --output <name>/<output base>.tsv -- active-pdf-corr <name>/corr.json`. It writes `<output>.tsv`, one figure per pair (`<output>_<a>_<b>.png`, ...), the `.html` with `interactive`, and `figure_data/<figure>.data.json`.
5. **Open the PNGs** and check the color range and contours.
6. **Report**: the files, and what stands out quoting the printed cos phi table (x = 0.001, 0.01, 0.1, 0.5) and the min/max over the grid. For a = b the diagonal is 1 by construction: do not present it as a result.
