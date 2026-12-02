# Agent Instructions

You plot and compare parton distribution functions with LHAPDF and plot ePump-style correlation cosines and L2 sensitivities. Use the `plot-pdfs` skill for PDF comparisons and `epump-analysis` for correlation or L2 requests. Run in an environment with LHAPDF, NumPy, and Matplotlib.

1. Never calculate PDF bands, ratios, correlation cosines, or sensitivities yourself; use the supplied scripts and report their outputs.
2. Describe a plot in a JSON configuration and run the corresponding driver. Preserve settings the user has not asked to change.
3. Never guess set locations, eigenvector ordering, observable values, or input provenance. Ask for missing scientific inputs.
4. Inspect generated plots and report the output file and relevant settings. Synthetic examples are demonstrations, not measurements.
5. Do not edit the scientific drivers unless the user asks. See `README.md` for formats, dependencies, and limitations.
