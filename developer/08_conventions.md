# 08 · Conventions

> **Key idea.** The conventions exist so that results can be trusted and reproduced: the same inputs always give the
> same bytes, every figure comes with its numbers, every run is recorded, and the parton codes are never confused.

## Results

- **The model never computes science by hand.** Every number reported comes from a driver's output table.
- **Determinism.** Same inputs → byte-identical tables: `%.10e`, fixed order, no timestamps in results. Tests check it
  by running twice.
- **Outputs in the project**, never in the agent folder.
- **Every run recorded**, through `core/memory.py` or `active-memory exec`. Outside a project nothing is recorded, and
  a failure to record never changes a result.

## Code

- **Standard library** for the core: memory, work log, launcher helpers, environment check, update, HPCC, the L2
  Python engine. LHAPDF, NumPy, Matplotlib, plotly and PyYAML only in the conda environment `cteq-active`.
- **No packages or relative imports.** Drivers add sibling `src/` folders to `sys.path`, so `run_l2.py` and
  `l2_dta.py` can be uploaded alone to HPCC.
- **Shared file.** `src/epump/run_epump_C.py` is byte-identical to the copies in `~/Documents/ePump2.0/run/` and on
  HPCC; change it in one place and copy it to the others.
- **One driver per C++ program** of ePump: a new capability gets its own driver, not a new mode in a shared one.

## Figures

Every figure goes through `src/plot/figstyle.py`:

- scientific style: ticks on all four borders pointing in, minor ticks, powers of ten on log axes;
- the x axis hybrid by default (log below 0.1, linear above), `log` or `linear` on request;
- math in Computer Modern (mathtext); real LaTeX and MathJax with `latex: true`;
- `formats` (png, pdf, svg) and `interactive` (a self-contained plotly `.html`);
- the numbers in `figure_data/<figure>.data.json`, from which `active-replot` rebuilds the figure.

## Parton numbering

LHAPDF uses 21 for the gluon; ePump uses 0 for the gluon and **21 for Rs**; CTEQ `.pds` tables store u before d.
Skills use flavor **names** (`g`, `u`, `dbar`, …) to avoid the trap. Details:
[`docs/parton_numbering.md`](../docs/parton_numbering.md). Hessian members are ordered central, 1+, 1−, 2+, 2−, …;
bands use LHAPDF's asymmetric formula; a `.pds` set needs `error_cl` (90 by default, CTEQ).

## Language

Code, comments, documentation, commit messages and the CHANGELOG are in English. The model answers each user in their
language.
