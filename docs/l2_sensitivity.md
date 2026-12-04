# L2 sensitivity in aCtive

The L2 sensitivity measures how strongly a data set E pulls a PDF f(x, Q) within a Hessian
PDF set. For a set with a central member and N eigenvector pairs (members 2i+1 and 2i+2 are the
+ and − displacements along eigenvector i):

```
Δχ²_E,i = (χ²_E[2i+2] − χ²_E[2i+1]) / 2        Δf_i = (f[2i+2] − f[2i+1]) / 2

L2_E(x, Q) = Σ_i Δχ²_E,i · Δf_i / sqrt(Σ_i Δf_i²)
```

This is the formula in ePump (`EVsets::CalcL2Sensitivity`). In words, it is the change of the
data set's χ² when the PDF moves by its Hessian uncertainty in the direction that changes f(x, Q)
the most: the correlation between χ²_E and f, multiplied by the Hessian uncertainty of χ²_E. It is
in the convention of the data set's total χ² (no per-point or confidence-level rescaling). A
positive value means that increasing f(x, Q) raises χ²_E, so the data prefer a smaller f; a
negative value means the data prefer a larger f. When Σ Δf_i² vanishes, L2 is undefined and
ePump returns 0.

Every way of computing it needs, **for each member of the same Hessian set**, the χ² of the data
set and the PDF value. A final LHAPDF set on its own is not enough: it has no χ².

## The three ways

| | Way | χ² of each member comes from | Inputs | Tool |
|---|---|---|---|---|
| A | From the fit's `.dta` files | The fitting code: `chi^2 =` of each `DATA SET` in the `.dta` | `PREFIX.NN.dta` + `PREFIX.NN.pds` for NN = 00 … 2N | `src/epump/run_l2.py` (Python or C++ engine) |
| B | ePump's own χ² | ePump: the member's predictions (`.theory`) against the data and covariance (`.data`) | `.data` + `.theory` per data set, the set as `.pds` | `src/epump/run_epump_C.py` / `hpcc_epump.py` with `L2_SENSITIVITY` |
| C | χ² supplied by the user | Any source (a table of χ² per member) | χ² per member + PDF values per member (CSV) | `src/epump/run_epump_plot.py` (skill `epump-analysis`) |

### A. From the `.dta` files (recommended for data sets in the fit)

The fitting code writes, for every member, a `.dta` file with the χ² of each data set and a `.pds`
file with the PDFs. This is the most direct way: the χ² is exactly the one of the fit.

```sh
export L2_SET_DIR=~/Documents/CT18up        # folder with CT18ev.00.dta/.pds ... CT18ev.56.dta/.pds
python3 src/epump/run_l2.py examples/l2_dta.in --dry-run
python3 src/epump/run_l2.py examples/l2_dta.in
```

`examples/l2_dta.in` documents every key. The main ones are:

- `SET_DIR` and, optionally, `PREFIX`: where the members are.
- `FLAVORS`: ePump flavor codes, see the table at the end.
- `Q`, and `X_GRID` or `X`: where L2 is evaluated.
- `DATASETS`: `all` or a list of `DATA SET` numbers.
- `ENGINE`: `python` or `container`.
- `OUTPUT_DIR`, `PLOT`, `TOP`: outputs, figures, and how many data sets are shown.

**Engines.** Both give byte-identical tables:

- **`container`**: ePump's C++ code (`L2FromDta`, which uses `EVsets`, `dtaReader` and `pdsReader`) in the ePump image, from image revision 2.0.1. Set `SIF` to a `.sif` file (Apptainer) or a Docker tag. On MSU HPCC run it with `python3 src/epump/hpcc_epump.py run examples/l2_dta.in`, which copies the `.dta`/`.pds` files there, runs the C++ engine on a development node and brings the tables back.
- **`python`**: `src/epump/l2_dta.py`, a line-by-line port of the same C++ code: the `.dta` reader, the `.pds` reader with CTEQ's interpolation, and the L2 formula. It needs only Python 3 and no container. Use it when HPCC or Docker is not available. For CT18 (57 members, 39 data sets, 3 flavors, 60 x values) it takes about 5 s.

**Checks before computing.** `run_l2.py` checks the following and prints the central χ² and the
range of member − central:

- The members are contiguous (`.00`, `.01`, …).
- Every `.dta` has its `.pds`.
- The number of members is odd: central + N pairs.

It warns if a member has a lower total χ² than the central one, which suggests the folder is not a
Hessian set. For example, a collection of alternative fits is not a Hessian set.

**Outputs** (`OUTPUT_DIR`):

| File | Content |
| --- | --- |
| `dta_l2.tsv` | dataset, flavor, flavor_name, Q, x, L2 |
| `dta_chi2.tsv` | dataset, npoints, member, chi2: the χ² read from every `.dta` |
| `l2_summary.tsv` | Per data set, flavor and Q: the largest \|L2\| over x, where it occurs, and its sign |
| `l2_<flavor>_Q<Q>.png` | L2 vs x for the `TOP` data sets, with `PLOT = Y` (needs matplotlib) |
| `manifest.json` | Set, engine, image and central χ² |

Each run is recorded in the local memory (`kind = l2-dta`). The largest |L2| per data set is
stored as a metric, so `python3 src/core/memory.py query --quantity "max_abs_L2_gluon%"` compares runs.

### B. ePump's own χ² (new data, or after an ePump update)

ePump computes the χ² of each member from the predictions in the `.theory` files and the data in
the `.data` files. In the official ePump example, the `.theory` files of all the fitted data sets
were exported from the fit's `.dta` files; their headers read `Data : If1363H.NN.dta`. So the
information is the same as in way A, repackaged. ePump's χ² can still differ slightly from the
fit's, because ePump treats the data's errors itself.

Use this way for data sets that were **not** in the fit, after computing their predictions for
every member yourself (APPLgrid, fastNLO, …), or to see L2 **after** an ePump update. In an
analysis `.in` for `run_epump_C.py`:

```
L2_SENSITIVITY = 0 125.0 1          # flavor Q also-after-update(0/1)
```

Requirements and caveats:

- The PDFs must be in CTEQ `.pds` format (`PDF_TYPE = C`). Convert an LHAPDF set with ePump's `l2pFullSet`. Up to now `l2pFullSet` writes member numbers into a 3-character buffer, so it overflows for sets with more than 100 members.
- If a data set's weight w in the `.in` is not 0, ePump multiplies its χ² by w before computing L2. Use weight 0 (evaluate only) or 1 to keep the total-χ² convention.
- The L2 values are written to the ROOT file (`epump_results.root`), not yet to a table.

### C. χ² supplied by the user (`epump-analysis` skill)

`src/epump/run_epump_plot.py` computes the same formula from a CSV of PDF values per member and a list
of χ² per member given in a JSON file (`examples/l2.json`). It reads nothing from `.dta`, `.pds`
or ePump inputs, so the user is responsible for the provenance and member ordering of both.

## What can be computed from what

| You have | You can compute |
| --- | --- |
| Only the LHAPDF set | PDF bands and uncertainties, PDF–PDF correlations. No L2: no χ² |
| `.dta` + `.pds` of the Hessian set (way A) | L2 for every data set in the fit, with the fit's χ² |
| LHAPDF/`.pds` + `.data` + `.theory` per member (way B) | ePump update, correlations, L2 with ePump's χ², also for new data |
| A collection of alternative fits (not Hessian) | No Hessian L2. Ensemble statistics instead (spread, correlations over fits); these are not comparable with Hessian L2 |

## Validation

- **Python vs C++ (way A):** on the CT18 eigenvector set `CT18ev.00–56` (39 data sets), the two engines produce byte-identical `dta_chi2.tsv`, `dta_l2.tsv` and `l2_summary.tsv`. The tables are written with `%.10e`.
- **Plausibility on CT18:** for the gluon at Q = 100 GeV, the largest |L2| come from the combined HERA data (160) at small x and from the LHC jet data (542, 544, 545) at large x. This is consistent with published CT18 L2 studies. The numbers here have not been compared value by value with a published table.
- **ePump example (way B):** the official example runs end to end with the deterministic driver: 54 data sets, 28 pairs, dynamic tolerance and α_s update.

## Flavor codes (ePump)

| Code | Flavor | Code | Flavor | Code | Flavor |
| --- | --- | --- | --- | --- | --- |
| 0 | gluon | −1 | d̄ | 6 | u_v = u − ū |
| 1 | d | −2 | ū | 7 | d_v = d − d̄ |
| 2 | u | −3 | s̄ | 8 | s − s̄ |
| 3 | s | −4 | c̄ | 13 | gluon / 5 |
| 4 | c | −5 | b̄ | 21 | R_s = (s + s̄)/(ū + d̄) |
| 5 | b | | | | |

Codes 1 and 2 follow LHAPDF (1 = d, 2 = u), unlike CTEQ's internal numbering. Code 21 is **not**
the gluon, unlike LHAPDF. Ratios:

| Code | Ratio |
| --- | --- |
| 9 | ū/u_v |
| 10 | d̄/d_v |
| 11 | ū/u |
| 12 | d̄/d |
| 14 | u/d |
| 15 | ū/d̄ |
| 16 | u_v/d_v |
| 17 | d̄/u |
| 18 | ū/d |
| 19 | d̄/ū |
| 20 | d/u |

The `f` used in L2 is f(x, Q). Using x·f(x, Q) instead gives the same L2: any positive factor
at fixed x cancels between the numerator and sqrt(Σ Δf_i²).
