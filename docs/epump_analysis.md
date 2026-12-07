# Correlation and L2 plots from matched inputs (`epump-analysis`)

`epump-analysis` plots the correlation cosine or the L2 sensitivity versus x from values you already have: the PDF members on an x grid (CSV) and the matching observable or chi2 values. It does not run ePump (for that, see [`epump_run.md`](epump_run.md) and [`l2_sensitivity.md`](l2_sensitivity.md)). To try the examples in a project folder:

```sh
active-examples correlation.json && active-examples pdf.csv
active-epump-plot correlation.json
```

The examples contain invented values only; their plots are not scientific results. The driver saves images relative to the JSON file. It uses Matplotlib's noninteractive backend.

## Prepare inputs

Provide a CSV with `x,member_0,member_1,member_2,...` columns and increasing x in (0, 1]. Each row contains the same PDF flavor at the same Q for the central member and all eigenvector members. Give the observable values in `observable_members` in the JSON in exactly the same member order, with the central value first and members 1/2, 3/4, etc. forming eigenvector pairs. Use total dataset chi-squared values for L2, evaluated for the same fit, eigenvectors and tolerance as the PDF members. Correlation can use any corresponding observable. Set `quantity` to `correlation` or `l2`, and set `pdf_csv`, `output`, and an informative `title` (including flavor, Q, and dataset). Paths are relative to the JSON file. Optional: `formats`, `interactive`, and the x axis `xscale` (`hybrid` by default, `log` or `linear`) with `x_split` (0.1); see [`figures.md`](figures.md).

For each pair, the code uses delta = (member 2 − member 1)/2, as in `EVsets::CalcL2Sensitivity` in ePump. Correlation is the dot product of PDF and observable deltas divided by both norms. Signed L2 is the dot product divided by the PDF norm; it is in the supplied total chi-squared convention, with no per-point or confidence-level rescaling. A vanishing PDF norm is undefined; a vanishing observable norm makes correlation undefined but L2 zero. Undefined points appear as gaps. Replica, symmetric-Hessian, mismatched eigenvector, and alpha-s variations are not supported. Verify provenance and member ordering before interpreting results.
