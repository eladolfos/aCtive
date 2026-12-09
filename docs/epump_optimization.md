# Eigenvector optimization with ePump

aCtive runs ePump 2.0's eigenvector optimization, the C++ program `OptimizePDF` in the ePump image, through `src/epump/run_optimize_C.py` (command `active-optimize`, skill `epump-optimize`). It is a separate driver from the ePump update (`run_epump_C.py`, `active-epump`), with its own input file.

## What it does

A Hessian PDF set has N eigenvector pairs. The PDF uncertainty of an observable is spread over all of them. The optimization rotates the eigenvector basis so that the first optimized eigenvectors carry as much as possible of the PDF uncertainty of the observables you choose: a Higgs cross section, a $W$ asymmetry distribution, a set of jet bins, and so on.

- It is a **rotation**: the PDF uncertainty of every observable, computed from all N optimized pairs, is the same as before. Nothing is fitted and no data are used, only the theory predictions for each member.
- After the rotation, a few optimized eigenvectors are often enough for the chosen observables. With one observable, a single eigenvector holds all of its PDF variance.
- The output is a new set of 2N+1 `.pds` members, ordered by importance for those observables, plus tables that say how much each optimized eigenvector contributes to each point.

The method is described by C. Schmidt, J. Pumplin, C.-P. Yuan and P. Yuan, *Updating and optimizing error parton distribution function sets in the Hessian approach*, Phys. Rev. D 98 (2018) 094005, arXiv:1806.07950.

## What the user provides

| Input | Format | Notes |
| --- | --- | --- |
| The Hessian PDF set | CTEQ `.pds` members `NAME.00.pds` ... `NAME.2N.pds`, all in one folder | LHAPDF sets are not supported: `OptimizePDF` draws its figures from `.pds` members. |
| N | number of eigenvector pairs | members = 2N+1 (CT18: 29 pairs, 59 members; the ePump example: 28 pairs, 57 members) |
| One `.theory` file per observable set | ePump's format: one `Data :` block per member | Made with the same PDF set. No `.data` file is needed. |
| Number of points of each observable set | integer | 1 for a total cross section, the number of bins for a distribution |
| Where to run | MSU HPCC (`active-hpcc`) or a local image (`EPUMP_SIF`: a `.sif` or a Docker tag) | |

## The input file

`examples/epump_optimize.in` documents every key:

```
SIF          = ${EPUMP_SIF}
OUTPUT_DIR   = epump_optimize_results
N_EV_PAIRS   = 28
PDF_IN       = ${EPUMP_EXAMPLE_PDFS}/i2TAn3m248      # prefix of the .pds members
PDF_OUT_NAME = i2TAn3m248_higgs                     # optional; default NAME_opt
OBSERVABLE   = epump_C/ggHiggsXsec   1              # path without .theory, number of points (repeat)
SLURM = False
```

Relative paths are relative to the folder of the `.in` file; `$VARIABLES` and `~` are expanded. Several `OBSERVABLE` lines optimize for all of them together, each point with the same weight. Keys of the ePump update (`DATASET`, `PDF_TYPE`, `L2_SENSITIVITY`, ...) are refused, with a pointer to `active-epump`.

The example uses the gg → H cross section shipped with the ePump 2.0 examples. Its PDF set (`example_ePump/PDFs/CT18Am248_1164`, 60 MB) is not copied into aCtive; set `EPUMP_EXAMPLE_PDFS` to that folder.

## Running it

```sh
active-optimize opt.in --dry-run          # validate: files, member counts, ePump's 80-character paths
active-optimize opt.in                    # run here with EPUMP_SIF (a .sif or a Docker tag)
active-hpcc run opt.in                    # run on MSU HPCC with the image saved by active-hpcc connect
active-hpcc fetch opt.in                  # after a SLURM job (SLURM = True)
```

`active-hpcc` recognizes an optimization input by its `OBSERVABLE` lines. It copies the `.theory` files and the `.pds` members to `~/active_runs/` on HPCC, runs `run_optimize_C.py` there on a development node, and copies the results back (without the `inputs/` links). Every run, also a failed one, is recorded in the project's memory; `active-memory find-same opt.in` lists earlier runs of the same optimization (same set, observables and file contents).

## Outputs

In `OUTPUT_DIR`:

| File | Content |
| --- | --- |
| `outPDFs/<PDF_OUT_NAME>.00.pds` ... `.2N.pds` | The optimized members. Member 00 is the central set, unchanged. Members 01/02 are the first optimized pair, and so on. |
| `epump_optimize_eigenvalues.tsv` | One row per optimized eigenvector: `eigenvalue`, `share` (eigenvalue / number of points), `residual_total`, `residual_max` |
| `epump_optimize_fractions.tsv` | Per observable point, the fraction of its PDF variance carried by each optimized eigenvector (columns `EV01` ... ) |
| `epump_optimize_residuals.tsv` | Per point, the fraction of its PDF variance left when only the first i optimized eigenvectors are kept (columns `EV01-01`, `EV01-02`, ...) |
| `figures/` | ePump's own before/after figures of the first three eigenvectors at Q = 100 GeV, one per flavor |
| `epump.out`, `save.root`, `run_optimize.log` | ePump's full text output, ROOT histograms and the log |
| `epump.in`, `run_optimize.sh`, `manifest.json`, `inputs/` | What was run: ePump's input, the container command, input checksums, links to the inputs |

The tables are read from `epump.out` and written with `%.10e` in a fixed order. The same input gives byte-identical tables and `.pds` members; this was checked by running the same optimization twice.

### Reading the tables

Each point contributes a variance fraction of 1, so the eigenvalues add up to the number of points. The `share` of an eigenvector is its eigenvalue divided by the number of points. `residual_max` after i eigenvectors is the largest fraction of PDF variance that any point still has outside the first i optimized eigenvectors: when it is small, the first i members describe the PDF uncertainty of every chosen point.

Example (ePump's CT18Am248 set, 28 pairs; gg → H plus the 34 points of ATLAS 7 TeV W/Z, E248):

| EV | eigenvalue | share | residual_max |
| --- | --- | --- | --- |
| EV01 | 25.06 | 71.6% | 0.89 |
| EV02 | 6.78 | 19.4% | 0.84 |
| EV03 | 1.18 | 3.4% | 0.28 |
| EV04 | 0.65 | 1.8% | 0.096 |

Two optimized eigenvectors carry 91% of the summed PDF variance of the 35 points, but the gg → H point still has 84% of its variance outside them: it sits mostly in EV03 (55%), because the W/Z points dominate the first two. Nine eigenvectors leave less than 1% for every point. To describe one observable with few members, optimize for that observable alone (gg → H alone: EV01 carries 100%).

## Validation

- The driver's tables and `.pds` members match a run of `OptimizePDF` by hand on the same inputs (the `.pds` differ only in their first line, which holds the file name).
- Two runs of the same input give identical tables and members.
- With one observable, EV01 carries 100% of its variance, as it must; with several, `Totals` equals the eigenvalues in `epump.out` (ePump's own check).
- The test `tests/test_run_optimize_C.py` checks the files the driver writes, the validation messages, the table reader (on an `epump.out` excerpt) and the memory fingerprint. With `EPUMP_SIF` and `EPUMP_EXAMPLE_PDFS` set it also runs the gg → H example in the container.

## Limitations

- CTEQ `.pds` members only (see above). To optimize an LHAPDF set, its `.pds` members are needed.
- `OptimizePDF` labels its figures "CT18NNLO" whatever the set is (the label is fixed in ePump's `util/OptimizePDF.C`). The figures show Q = 100 GeV only.
- `OptimizePDF` ends with exit code 1 when it succeeds. The driver therefore accepts codes 0 and 1 and decides from the outputs: all 2N+1 members and the tables of `epump.out` must be there.
- ePump stores file names in 80-character buffers. The driver links the inputs into `OUTPUT_DIR/inputs/` with short names and refuses longer paths before running.

## The other C++ programs in the ePump image

The ePump 2.0 image (revisions 2.0 and 2.0.1) has seven programs. aCtive uses three of them and leaves four out:

| Program | Used by aCtive | Why |
| --- | --- | --- |
| `RunAnalysis` | `active-epump`, `active-hpcc run` | Update, alpha_s update, LM scans, L2 sensitivity, correlation cosines |
| `L2FromDta` | `active-l2` (C++ engine) | L2 sensitivity from `.dta` files |
| `OptimizePDF` | `active-optimize` | Eigenvector optimization (this page) |
| `UpdatePDF` | no | The classic update. `RunAnalysis` does the same with more options. |
| `DrawSinglePDF` | no | PDF figures. `active-plot` (skill `plot-pdfs`) draws them. |
| `WriteFiles` | no | Writes `.data`/`.theory` files from one user's ROOT files, with their paths fixed in the code. It cannot be used as it is. |
| `l2pFullSet` | no | Would convert an LHAPDF set into `.pds` members, but it is broken in the image: it requires exactly 2 arguments and then reads a third, so with the 3 arguments its usage message asks for it only prints that message. It needs a fix in `util/l2pFullSet.C` and a new image. |

The ePump library also has `MakePseudoData` (pseudo-data from theory), `ConvertTolerance` (a `.tol` file of dynamic tolerances from χ² values) and `Interpolate` (members between two `.pds` sets). No program in the image calls them, and the Python module `PyePump` does not expose them either, so they need new C++ code and a new image before aCtive can use them.
