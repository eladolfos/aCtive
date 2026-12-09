---
name: epump-analysis
description: Plot paired-Hessian correlation cosine or ePump L2 sensitivity versus x using matched PDF and observable or chi-squared eigenvector values. Use for ePump correlation and L2 plotting requests.
---

# ePump analysis

1. Obtain the PDF member CSV and observable eigenvector values. For L2 require total dataset chi-squared for each member. Confirm that both come from the same fit and eigenvector pairs, and obtain flavor, Q, dataset, and member ordering. Do not invent missing values or use the synthetic examples as measurements.
2. Create a JSON configuration in a folder for this analysis (`<name>/config.json`, its figures beside it) using the input format in `docs/epump_analysis.md`; optional keys `formats` (e.g. `["png", "pdf"]`) `interactive` (plotly `.html`) and `latex` (true when the user asks for LaTeX labels). Set `quantity` to `correlation` or `l2`; identify the observable, flavor, and Q in the title. Resolve paths relative to the JSON file. Preserve other settings for follow-up changes.
3. Run `active-memory exec --kind epump-analysis --input path/to/config.json --input path/to/pdf.csv --output path/to/<output> -- active-epump-plot path/to/config.json` (the driver, recorded in the local memory). Open the resulting image and check labels and missing regions. Report its location, the input provenance, and the ePump convention documented in `docs/epump_analysis.md`. Report undefined points honestly.
4. This driver does not compute chi-squared or run an ePump update (for a real ePump run use the `epump-run` skill). Ask for matched inputs if unavailable; do not claim that a plot is based on ePump outputs unless its inputs actually are.
