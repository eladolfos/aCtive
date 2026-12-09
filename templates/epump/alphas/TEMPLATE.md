# ePump PDF and alpha_s update, with LM scans, L2 and the alpha_s correlation (CT18Am248 example)

The template `epump/pdf-update` plus ePump's alpha_s update: `RunAnalysis` updates the CT18Am248 set and then
alpha_s(MZ), from the alpha_s variations of the set (`CT18Am248_AlphaS`, one pair: members .00 to .02) and the
theory tables computed with them (`tabsCT18Am248AlphaS`). It adds an alpha_s LM scan of the gluon and the correlation
between alpha_s and the gg → H cross section. It is ePump 2.0's own example (`example_ePump/test.in` and
`testAlphaS.in`, `ePump2.0/run/ct18/ct18_example.in`), not a physics result.

```
run.in             run card: PROGRAM = RunAnalysis, ARGS = job.txt, SIF = ${EPUMP_SIF}, BIND = ${EPUMP_EXAMPLES}:/ex
epump.in           the PDF update (classic, positional): 54 datasets, CT18Am248, 28 pairs, dynamic tolerance
epump_alphas.in    the alpha_s update (same format): the same 54 datasets with the alpha_s theory tables, 1 pair
job.txt            RunAnalysis directives, with ALPHAS_IN, ALPHAS_LMSCAN_PDF and ALPHAS_CORRELATION
outPDFs/, outPDFs_AlphaS/   where the updated members are written (must exist)
```

The data are ePump 2.0's `example_ePump/` (91 MB), mounted as `/ex`: here `export EPUMP_EXAMPLES=/path/to/ePump2.0/example_ePump`;
on MSU HPCC `active-hpcc run` sets it to `/mnt/research/CT25NLO/software/ePump_v2.0/Examples/example_ePump`.

Checked on 2026-12-08 (Docker `epump:2.0`): `epump_chi2.tsv`, `epump_observables.tsv`, `epump_alphas.tsv` and the
members in `outPDFs/` and `outPDFs_AlphaS/` are byte-identical to those of `run_epump_C.py` on
`ePump2.0/run/ct18/ct18_example.in`, except the dataset name column. The same tables come out on MSU HPCC with
`active-hpcc run` and `epump_v2.0.1.sif`.

## What may change

Everything listed in `templates/epump/pdf-update/TEMPLATE.md` for `epump.in`, and:

| Parameter | Place | Allowed | Template |
| --- | --- | --- | --- |
| alpha_s datasets | `epump_alphas.in`: the dataset lines and their number (line 2, column 2), with the theory tables computed with the alpha_s variations | the same datasets and weights as `epump.in` | 54, as `epump.in` |
| alpha_s set | `epump_alphas.in`, after `+++ PDFname PDFout`: the alpha_s variations (2N+1 members for N on line 2, column 1) | CTEQ `.pds`; the main update must be type C | `/ex/PDFs/CT18Am248_AlphaS/i2TAn3m248`, N = 1 |
| alpha_s scans | `job.txt`: `ALPHAS_LMSCAN_PDF <flavor> <x> <Q>`, `ALPHAS_LMSCAN_OBS <dataset> <point> <legend>`, `ALPHAS_CORRELATION <dataset> <point> <legend>` (`#` starts a comment, so a legend cannot contain it) | datasets of the `.in` files; points counted from 0 | gluon at x = 0.01, Q = 125 GeV; ggHiggsXsec point 0 |
| Without alpha_s | remove `ALPHAS_IN` and the `ALPHAS_*` lines: that is the template `epump/pdf-update` | | |

## Outputs (in the run folder)

Those of `epump/pdf-update`, plus `epump_alphas.tsv` (alpha_s(MZ) and its errors, old and new), `epump_alphas.out`,
`outPDFs_AlphaS/`, `UpdatedAlphaSLMScan.pdf`, `PDFLMScanUpdatedAlphaS_*.pdf` and `CorrelationEllipse_*.pdf`.
