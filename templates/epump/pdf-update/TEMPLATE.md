# ePump PDF update of a CTEQ .pds set, with LM scans and L2 (CT18Am248 example)

ePump's `RunAnalysis` updates the CT18Am248 Hessian set (28 eigenvector pairs, CTEQ `.pds`) with 4 datasets (E248,
E528, E581, E553, weight 1), predicts 50 more (weight 0), uses the dynamic tolerance of the set, and runs Lagrange
multiplier scans of the gluon at x = 0.01, Q = 125 GeV and the L2 sensitivity of every dataset. It is ePump 2.0's own
example (`example_ePump/test.in`), not a physics result.

```
run.in         run card: PROGRAM = RunAnalysis, ARGS = job.txt, SIF = ${EPUMP_SIF}, BIND = ${EPUMP_EXAMPLES}:/ex
epump.in       ePump's classic input (positional), 54 datasets
job.txt        RunAnalysis directives: LMSCAN_DRAWLIST, LMSCAN_PDF (original and updated), L2_SENSITIVITY
outPDFs/       where the updated .pds members are written (must exist)
```

The data (tables and `.pds` sets, 91 MB) are ePump 2.0's `example_ePump/`, not copied into aCtive: they are mounted as
`/ex`. Here, `export EPUMP_EXAMPLES=/path/to/ePump2.0/example_ePump`; on MSU HPCC, `active-hpcc run` sets it to
`/mnt/research/CT25NLO/software/ePump_v2.0/Examples/example_ePump`.

Checked on 2026-12-08 (Docker `epump:2.0`): the tables and the updated `.pds` members are byte-identical to those of
`run_epump_C.py` on the same example (`ePump2.0/run/ct18`), except the dataset name column (`/ex/tabsCT18Am248_1164/E248`
instead of `inputs/main/E248`).

## What may change

`epump.in` is positional; its format, column by column, is in `templates/epump/update/TEMPLATE.md`.

| Parameter | Place | Allowed | Template |
| --- | --- | --- | --- |
| Which datasets enter the update | the weight (column 5) of each dataset line | 0 (only predicted) or a positive weight | E248, E528, E581, E553 with 1.0 |
| Datasets | the dataset lines, and their number on line 2, column 2 | files under `/ex` (the example) or in `data/` of the folder | 54 |
| Tolerance | line 2: dynamic (column 5 = Y, needs `<PDFname>.tol`) or T² (column 6) | Y / N; number | dynamic |
| PDF set | the line after `+++ PDFname PDFout`: the prefix of the `.pds` members, and `outPDFs/<name>` | 2N+1 members for N on line 2, column 1 | `/ex/PDFs/CT18Am248_1164/i2TAn3m248`, N = 28 |
| LM scans | `job.txt`: `LMSCAN_PDF <flavor> <x> <Q> <0/1>`, `LMSCAN_OBS`, `LMSCAN_DRAWLIST <datasets>` | ePump flavor codes (0 gluon, 1 d, 2 u, …) | gluon, x = 0.01, Q = 125 GeV |
| L2 sensitivity | `job.txt`: `L2_SENSITIVITY <flavor> <Q> <0/1>` | | gluon, Q = 125 GeV, also updated |
| Image, resources | `run.in`: `SIF`, `SLURM`, `CPUS`, `MEM`, `TIME` | | |

Your own data instead of the example: copy the `.data`/`.theory` files into `data/` and the `.pds` members into
`pdf/` of the run folder (or `BIND` the folder that holds them, with a short name), and change the paths in `epump.in`
and `job.txt`. Paths are limited to 79 characters.

## Outputs (in the run folder)

`epump_chi2.tsv`, `epump_observables.tsv`, `epump_results.root`, `epump.out`, `LMScan.out`, the LM scan figures
(`PDFLMScan*.pdf`), and the updated members in `outPDFs/`; plus `run.sh`, `run.log`, `manifest.json`.
