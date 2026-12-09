# ePump update: updated observables, PDF uncertainties and chi2 (RunAnalysis)

ePump's `RunAnalysis` in the ePump 2.0 image updates the observables, and optionally a Hessian PDF set, with new data.
The template runs ePump's ggHiggsXsec pseudo-measurement, which updates the observable only (no PDF update). It is an
example, not a physics result.

```
run.in         run card: PROGRAM = RunAnalysis, ARGS = job.txt, SIF = ${EPUMP_SIF}
epump.in       ePump's classic input (positional: see below)
job.txt        RunAnalysis directives: which input, output names, actions
data/          the .data and .theory files of each dataset
```

Make a run folder: `active-run new epump/update <folder>`. Check it: `active-run check <folder>`. Run it here:
`active-run run <folder>`, or on MSU HPCC: `active-hpcc run <folder>`.

## What may change

### `epump.in` (positional: every value is in a fixed place)

```
+++ N(EV pairs)  N(Data Sets)  PDFtype(C/L/N)  DiagonalQuad(Y/N)  Dyn_Tol?(Y/N)  Tol_squared
  28  1  N  N  N  100.0
+++ ObservableFile  N(Observables)  Data?(Y/N)  Error_type  Weight
data/ggHiggsXsec  1  Y  1  1.0
```

| Parameter | Place | Allowed | Template |
| --- | --- | --- | --- |
| Eigenvector pairs N | line 2, column 1 | integer; the `.theory` files and the PDF set have 2N+1 members | 28 |
| Number of datasets | line 2, column 2 | **must equal the number of dataset lines** | 1 |
| PDF type | line 2, column 3 | `C` CTEQ `.pds`, `L` LHAPDF, `N` no PDF update | N |
| Diagonal quadratic terms | line 2, column 4 | Y / N | N |
| Dynamic tolerance | line 2, column 5 | Y needs a PDF block and `<PDFname>.tol` | N |
| Tolerance T² | line 2, column 6 | number, used when dynamic tolerance is N | 100.0 |
| Datasets | one line each after the second `+++`: file (without `.data`/`.theory`), N(observables), data? (Y), error type (1–3), weight | files in `data/`; data? = N is not supported by ePump's reader (use Y with weight 0) | `data/ggHiggsXsec 1 Y 1 1.0` |
| PDF set | a third block `+++ PDFname  PDFout` and the line `pdf/<prefix>  outPDFs/<name>` | needed for type C or L, or dynamic tolerance; `PDFout` is where updated members go (`none` for no output) | absent |

For a PDF update, put the `.pds` members in `pdf/` (or `BIND` a folder that already holds them, as
`BIND = /mnt/research/.../CT18:/pdf` in `run.in`) and `mkdir outPDFs` in the run folder. For an LHAPDF output
(type L), `PDFout` is `outPDFs/<name>/<name>` and `outPDFs/<name>/` must exist. Paths are limited to 79 characters
(ePump keeps them in `char[80]`); short names in `data/` and `pdf/` keep them short.

### `job.txt`

| Directive | Meaning | Template |
| --- | --- | --- |
| `EPUMP_IN epump` | the classic input `epump.in` | as is |
| `ALPHAS_IN epump_alphas` | an alpha_s update from `epump_alphas.in` (same classic format; type C only; `mkdir outPDFs_AlphaS`) | absent |
| `ROOT_FILE`, `RESULTS` | output names: `epump_results.root`, tables `epump_*.tsv` | as is |
| `CORRELATION_COSINE Y/N` | correlation cosines between all observables | N |
| `L2_SENSITIVITY <flavor> <Q> <0/1>` | L2 sensitivity of every dataset (ePump flavor code, Q in GeV, 1 = also updated); type C | absent |
| `LMSCAN_PDF <flavor> <x> <Q> <0/1>` | Lagrange-multiplier scan of a PDF; type C | absent |
| `LMSCAN_OBS <dataset> <point> <0/1> <legend>` | LM scan of an observable (point counted from 0) | absent |
| `LMSCAN_DRAWLIST <dataset> ...` | datasets drawn in the PDF LM scans | absent |
| `ALPHAS_LMSCAN_PDF`, `ALPHAS_LMSCAN_OBS`, `ALPHAS_CORRELATION` | alpha_s scans (need `ALPHAS_IN`) | absent |

Flavor codes follow ePump: 0 gluon, 1 d, 2 u, … (see `docs/parton_numbering.md`).

### `run.in`

`SIF` (set by aCtive on HPCC through `EPUMP_SIF`), `BIND` for PDF sets already on the machine, `SLURM`, `CPUS` (1:
ePump is single-threaded), `MEM`, `TIME`. `PROGRAM` and `ARGS` stay as they are.

## What does not change

`PROGRAM = RunAnalysis`, the directive names, the format of `epump.in`. Anything this template does not cover (another
ePump program, the eigenvector optimization) needs another template.

## Outputs (in the run folder)

`epump_chi2.tsv` (old and new chi2 per dataset), `epump_observables.tsv` (old and new theory and PDF error per point),
`epump_alphas.tsv` with an alpha_s update, `epump_results.root`, `epump.out`, `outPDFs/` with a PDF update, and the
runner's `run.sh`, `run.log`, `manifest.json`. The same inputs always give byte-identical tables.
