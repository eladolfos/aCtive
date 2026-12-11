---
name: l2-sensitivity
description: Compute L2 sensitivities of the data sets of a Hessian PDF fit from the fitting code's .dta and .pds files (CTEQ), with ePump's C++ code (container / MSU HPCC) or the identical Python engine. Use when the user asks for L2 sensitivity, which data constrain a PDF, or has a folder of .dta/.pds eigenvector files.
---

# l2-sensitivity

Goal: L2 tables (and figures) made by `src/epump/run_l2.py` from the user's `.dta`/`.pds` files, reported from the tables it wrote. Never compute L2 yourself. Method and the other ways to get L2: `docs/l2_sensitivity.md`.

1. **Find the set.** Ask for the folder with `PREFIX.00.dta/.pds` (central) and the eigenvector members `.01, .02, ...`. Never guess it. A final LHAPDF set alone cannot give L2 (no chi2); say so and explain the options in `docs/l2_sensitivity.md` (ePump with `.data`/`.theory`, way B).
2. **Write the `.in`** in a new folder for this analysis (`active-examples l2_dta.in <name>/`; `OUTPUT_DIR = results`, paths relative to the folder) from `examples/l2_dta.in`: `SET_DIR`, `FLAVORS` (ePump codes: 0 gluon, 1 d, 2 u, -1 dbar, ...; 21 is Rs, not the gluon; or names: g u d ubar uv Rs), `Q`, `X_GRID` or `X`, `DATASETS`, `OUTPUT_DIR`, `PLOT = Y`, and optionally `FORMATS = png pdf` and `INTERACTIVE = Y` (plotly `.html`). For a change request, edit the existing file and change only what was asked.
3. **Check:** `active-l2 file.in --dry-run`. It reports the number of members, the central chi2 and the range of member - central. If it warns that members have a lower chi2 than the central one, or the count is even, the folder is probably not a Hessian set (e.g. a collection of alternative fits): stop and tell the user; Hessian L2 does not apply.
4. **Run.** On MSU HPCC (preferred when connected, C++ engine): `active-hpcc run file.in`; before it, give the user the full path of the local folder (or `.in` file and its inputs) that will be sent to HPCC and wait for their approval. Otherwise locally: `ENGINE = python` (no container) or `ENGINE = container` with `SIF`. Run it with the `cteq-active` environment when `PLOT = Y`. Both engines give byte-identical tables; say which one was used.
5. **Report** from `OUTPUT_DIR`: the largest |L2| per flavor (printed table / `l2_summary.tsv`) with the x where they occur, the sign convention (positive: the data prefer a smaller f), the figure files, and the set and engine (`manifest.json`). The run is recorded in the local memory automatically.
