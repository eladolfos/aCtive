# L2 sensitivity in aCtive

The L2 sensitivity measures how strongly a data set $E$ pulls a PDF $f(x, Q)$ within a Hessian
PDF set. Take a set with a central member $0$ and $N$ eigenvector pairs, where members $2i-1$ and
$2i$ ($i = 1, \dots, N$) are the $+$ and $-$ displacements along eigenvector $i$. Then

$$
\Delta\chi^2_{E,i} = \frac{\chi^2_E[2i] - \chi^2_E[2i-1]}{2},
\qquad
\Delta f_i = \frac{f[2i] - f[2i-1]}{2},
$$

$$
L_2^{E}(x, Q) = \frac{\sum_{i=1}^{N} \Delta\chi^2_{E,i}\, \Delta f_i(x, Q)}{\sqrt{\sum_{i=1}^{N} \Delta f_i(x, Q)^2}} .
$$

ePump's code counts the pairs from $i = 0$ (members $2i+1$ and $2i+2$); this is the same formula.

This is the formula in ePump (`EVsets::CalcL2Sensitivity`). It is the change of the data set's
$\chi^2$ when the PDF moves by its Hessian uncertainty in the direction that changes $f(x, Q)$
the most. Equivalently, with the Hessian correlation and uncertainty,

$$
L_2^{E}(x, Q) = \cos\varphi\left(\chi^2_E, f\right)\, \delta\chi^2_E ,
\qquad
\cos\varphi = \frac{\sum_i \Delta\chi^2_{E,i}\, \Delta f_i}{\delta\chi^2_E\, \delta f},
\quad
\delta\chi^2_E = \sqrt{\textstyle\sum_i \left(\Delta\chi^2_{E,i}\right)^2},
\quad
\delta f = \sqrt{\textstyle\sum_i \Delta f_i^2} .
$$

$L_2$ is in the convention of the data set's total $\chi^2$, with no per-point or confidence-level
rescaling. If $L_2 > 0$, increasing $f(x, Q)$ raises $\chi^2_E$, so the data prefer a smaller $f$.
If $L_2 < 0$, the data prefer a larger $f$. When $\sum_i \Delta f_i^2 = 0$, $L_2$ is undefined and
ePump returns $0$.

Every way of computing it needs, **for each member of the same Hessian set**, the $\chi^2$ of the
data set and the PDF value. A final LHAPDF set on its own is not enough: it has no $\chi^2$.

## The three ways

| | Way | $\chi^2$ of each member comes from | Inputs | Tool |
|---|---|---|---|---|
| A | From the fit's `.dta` files | The fitting code: `chi^2 =` of each `DATA SET` in the `.dta` | `PREFIX.NN.dta` + `PREFIX.NN.pds` for NN $= 00, \dots, 2N$ | `src/epump/run_l2.py` (Python or C++ engine) |
| B | ePump's own $\chi^2$ | ePump: the member's predictions (`.theory`) against the data and covariance (`.data`) | `.data` + `.theory` per data set, the set as `.pds` | `src/epump/run_epump_C.py` / `hpcc_epump.py` with `L2_SENSITIVITY` |
| C | $\chi^2$ supplied by the user | Any source (a table of $\chi^2$ per member) | $\chi^2$ per member + PDF values per member (CSV) | `src/epump/run_epump_plot.py` (skill `epump-analysis`) |

### A. From the `.dta` files (recommended for data sets in the fit)

The fitting code writes, for every member, a `.dta` file with the $\chi^2$ of each data set and a
`.pds` file with the PDFs. This is the most direct way: the $\chi^2$ is exactly the one of the fit.

```sh
export L2_SET_DIR=~/Documents/CT18up        # folder with CT18ev.00.dta/.pds ... CT18ev.56.dta/.pds
active-l2 examples/l2_dta.in --dry-run
active-l2 examples/l2_dta.in
```

`examples/l2_dta.in` documents every key. The main ones are:

- `SET_DIR` and, optionally, `PREFIX`: where the members are.
- `FLAVORS`: ePump flavor codes (table at the end) or names: `g`, `u`, `d`, `ubar`, `dbar`, `uv`, `dv`, `Rs`, … A numeric 21 is Rs, not the gluon, and is flagged with a warning; [`parton_numbering.md`](parton_numbering.md) compares ePump's codes with LHAPDF's.
- `Q`, and `X_GRID` or `X`: where L2 is evaluated. `X_GRID = hybrid xmin xmax n` (default `hybrid 1e-5 0.9 60`) puts half of the points log-spaced below `X_SPLIT` (0.1) and half linearly above; `log` and `lin` are the plain grids.
- `DATASETS`: `all` or a list of `DATA SET` numbers.
- `ENGINE`: `python` or `container`.
- `OUTPUT_DIR`, `PLOT`, `TOP`: outputs, figures, and how many data sets are shown. `X_SCALE` (`hybrid`, `log`, `lin`) is the x axis of the figures, and `LATEX = Y` typesets them with LaTeX ([`figures.md`](figures.md)).

**Engines.** Both give byte-identical tables:

- **`container`**: ePump's C++ code (`L2FromDta`, which uses `EVsets`, `dtaReader` and `pdsReader`) in the ePump image, from image revision 2.0.1. Set `SIF` to a `.sif` file (Apptainer) or a Docker tag. On MSU HPCC run it with `active-hpcc run examples/l2_dta.in`, which copies the `.dta`/`.pds` files there, runs the C++ engine on a development node and brings the tables back.
- **`python`**: `src/epump/l2_dta.py`, a line-by-line port of the same C++ code: the `.dta` reader, the `.pds` reader with CTEQ's interpolation, and the L2 formula. It needs only Python 3 and no container. Use it when HPCC or Docker is not available. For CT18 (57 members, 39 data sets, 3 flavors, 60 x values) it takes about 5 s.

**Checks before computing.** `run_l2.py` checks the following and prints the central $\chi^2$ and
the range of $\chi^2_{\text{member}} - \chi^2_{\text{central}}$:

- The members are contiguous (`.00`, `.01`, …).
- Every `.dta` has its `.pds`.
- The number of members is odd: $2N + 1$, the central member and $N$ pairs.

It warns if a member has a lower total $\chi^2$ than the central one, which suggests the folder is not a
Hessian set. For example, a collection of alternative fits is not a Hessian set.

**Outputs** (`OUTPUT_DIR`):

| File | Content |
| --- | --- |
| `dta_l2.tsv` | dataset, flavor, flavor_name, Q, x, L2 |
| `dta_chi2.tsv` | dataset, npoints, member, chi2: the $\chi^2$ read from every `.dta` |
| `l2_summary.tsv` | Per data set, flavor and $Q$: the largest $\lvert L_2 \rvert$ over $x$, where it occurs, and its sign |
| `l2_<flavor>_Q<Q>.png` | $L_2$ vs $x$ for the `TOP` data sets, with `PLOT = Y` (needs matplotlib) |
| `manifest.json` | Set, engine, image and central $\chi^2$ |

Each run is recorded in the local memory (`kind = l2-dta`). The largest $\lvert L_2 \rvert$ per data set is
stored as a metric, so `active-memory query --quantity "max_abs_L2_gluon%"` compares runs.

### B. ePump's own $\chi^2$ (new data, or after an ePump update)

ePump computes the $\chi^2$ of each member from the predictions in the `.theory` files and the data in
the `.data` files. In the official ePump example, the `.theory` files of all the fitted data sets
were exported from the fit's `.dta` files; their headers read `Data : If1363H.NN.dta`. So the
information is the same as in way A, repackaged. ePump's $\chi^2$ can still differ slightly from the
fit's, because ePump treats the data's errors itself.

Use this way for data sets that were **not** in the fit, after computing their predictions for
every member yourself (APPLgrid, fastNLO, …), or to see L2 **after** an ePump update. In an
analysis `.in` for `run_epump_C.py`:

```
L2_SENSITIVITY = 0 125.0 1          # flavor Q also-after-update(0/1)
```

Requirements and caveats:

- The PDFs must be in CTEQ `.pds` format (`PDF_TYPE = C`). Convert an LHAPDF set with ePump's `l2pFullSet`. Up to now `l2pFullSet` writes member numbers into a 3-character buffer, so it overflows for sets with more than 100 members.
- If a data set's weight $w$ in the `.in` is not $0$, ePump uses $w\,\chi^2_E$ instead of $\chi^2_E$, so $L_2$ is scaled by $w$. Use weight $0$ (evaluate only) or $1$ to keep the total-$\chi^2$ convention.
- The L2 values are written to the ROOT file (`epump_results.root`), not yet to a table.

### C. $\chi^2$ supplied by the user (`epump-analysis` skill)

`src/epump/run_epump_plot.py` computes the same formula from a CSV of PDF values per member and a list
of $\chi^2$ per member given in a JSON file (`examples/l2.json`). It reads nothing from `.dta`, `.pds`
or ePump inputs, so the user is responsible for the provenance and member ordering of both.

## What can be computed from what

| You have | You can compute |
| --- | --- |
| Only the LHAPDF set | PDF bands and uncertainties, PDF–PDF correlations. No $L_2$: no $\chi^2$ |
| `.dta` + `.pds` of the Hessian set (way A) | L2 for every data set in the fit, with the fit's $\chi^2$ |
| LHAPDF/`.pds` + `.data` + `.theory` per member (way B) | ePump update, correlations, $L_2$ with ePump's $\chi^2$, also for new data |
| A collection of alternative fits (not Hessian) | No Hessian L2. Ensemble statistics instead (spread, correlations over fits); these are not comparable with Hessian L2 |

## Validation

- **Python vs C++ (way A):** on the CT18 eigenvector set `CT18ev.00–56` (39 data sets), the two engines produce byte-identical `dta_chi2.tsv`, `dta_l2.tsv` and `l2_summary.tsv`. The tables are written with `%.10e`.
- **Plausibility on CT18:** for the gluon at $Q = 100$ GeV, the largest $\lvert L_2 \rvert$ come from the combined HERA data (160) at small $x$ and from the LHC jet data (542, 544, 545) at large $x$. This is consistent with published CT18 L2 studies. The numbers here have not been compared value by value with a published table.
- **ePump example (way B):** the official example runs end to end with the deterministic driver: 54 data sets, 28 pairs, dynamic tolerance and $\alpha_s$ update.

## Flavor codes (ePump)

| Code | Flavor | Code | Flavor | Code | Flavor |
| --- | --- | --- | --- | --- | --- |
| 0 | $g$ | −1 | $\bar d$ | 6 | $u_v = u - \bar u$ |
| 1 | $d$ | −2 | $\bar u$ | 7 | $d_v = d - \bar d$ |
| 2 | $u$ | −3 | $\bar s$ | 8 | $s - \bar s$ |
| 3 | $s$ | −4 | $\bar c$ | 13 | $g/5$ |
| 4 | $c$ | −5 | $\bar b$ | 21 | $R_s = (s + \bar s)/(\bar u + \bar d)$ |
| 5 | $b$ | | | | |

Codes 1 and 2 follow LHAPDF (1 = d, 2 = u), unlike CTEQ's internal numbering. Code 21 is **not**
the gluon, unlike LHAPDF. Ratios:

| Code | Ratio |
| --- | --- |
| 9 | $\bar u/u_v$ |
| 10 | $\bar d/d_v$ |
| 11 | $\bar u/u$ |
| 12 | $\bar d/d$ |
| 14 | $u/d$ |
| 15 | $\bar u/\bar d$ |
| 16 | $u_v/d_v$ |
| 17 | $\bar d/u$ |
| 18 | $\bar u/d$ |
| 19 | $\bar d/\bar u$ |
| 20 | $d/u$ |

The $f$ used in $L_2$ is $f(x, Q)$. Using $x f(x, Q)$ instead gives the same $L_2$: a positive
factor $c$ at fixed $x$ multiplies both $\sum_i \Delta\chi^2_{E,i}\,\Delta f_i$ and
$\sqrt{\sum_i \Delta f_i^2}$ by $c$, so it cancels.
