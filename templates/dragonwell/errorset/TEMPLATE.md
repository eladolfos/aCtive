# DragonWell Hessian error set (PDFEVSet)

DragonWell's `PDFEVSet` (image `dragonwell_v1.0.3.e-beta.1.sif`) makes the Hessian error set of a finished fit of
`PDFFit_Minuit2`: it finds the Hessian of the chi2 around the best fit iteratively, then writes the central member
and two members per eigenvector, `2N + 1` members for `N` free parameters, as an LHAPDF set, CTEQ `.pds` tables and
`.yml` parameter files. It runs on MSU HPCC as a SLURM job of many hours. How it works:
[`docs/dragonwell_errorsets.md`](../../../docs/dragonwell_errorsets.md).

```
run.in            run card: PROGRAM = PDFEVSet; image, BIND, ENV, CPUS and MEM copied from the fit's run.in
Config.yml        the fit's, unchanged except the ErrorSet block
DataList.yml      the fit's, unchanged
ForIterate.yml    the fit's best parameters and their errors (written by the fit at the end of each pass)
errorset_from.json   which fit, and its last Delta Chi2 (written by active-dw-errorset new)
```

This template is not used alone: `active-dw-errorset new <folder> --from-fit <fit folder>` makes the run folder
from a fit. If the fit is finished and copied back, `ForIterate.yml` is copied now; if its job is still running,
`run.in` gets `AFTER = <fit job>` and `COPY = ../<fit folder>/ForIterate.yml`, so the error set waits for the fit
and takes its parameters when it starts. Then `active-hpcc run <folder>`; when the job ends,
`active-hpcc fetch <folder>` and `active-dw-errorset finish <folder>`.

## What may change

| Parameter | Where | Allowed | Template |
| --- | --- | --- | --- |
| Tolerance | `Config.yml` `ErrorSet: Tolerance`: allowed increase of chi2 + Tier-2 along each eigenvector | positive number | 100.0 (CTEQ's 90 % CL) |
| Tier-2 | `Config.yml` `ErrorSet: Tier2Type` | `CTEQ`, `MSTW`, `MSTWS`, `None`, optionally with `-T2Only` | CTEQ |
| Convergence | `Config.yml` `ErrorSet: dmeasTol` | positive number | 0.008 |
| Final chi2 | `Config.yml` `ErrorSet: CalcLevel` | `Full` (also the chi2 of each member) or `PDFOnly` | Full |
| Resources | `run.in` `CPUS`, `MEM`, `TIME` | the job is stopped at `TIME`; send the folder again to continue | the fit's CPUS and MEM, 48:00:00 |

The `ErrorSet` values are physics choices: change them only when the user asks, and say so in the report.

## What does not change

`PROGRAM = PDFEVSet`; `ForIterate.yml`, `DataList.yml` and everything in `Config.yml` outside `ErrorSet` (they must
be the fit's); the image, `BIND` and `ENV` (the fit's). An error set of another fit is a new folder.

## Running again

This folder is the one exception to "one run folder is one run": if the job ran out of time, `active-hpcc run
<folder>` again continues it from `Hessian.save` and does not redo members that already have a `newpdf.NN.yml`.
If the fit or the settings changed, make a new folder instead: those files are reused without any check.

## Outputs

`newpdf_NNNN.dat` and `newpdf.info` (LHAPDF), `newpdf.NN.pds`, `newpdf.NN.yml`, `newpdf.ev` (eigenvalues and
eigenvectors), `Hessian.save`, `IterK_dmeasX.ev`, and the log `run_<job>.out`. `active-dw-errorset finish` checks
the log and writes the corrected LHAPDF set `<name>/` and `errorset_members.tsv`.
