# DragonWell .dta files of an error set (PDFEVSetOnlydta)

`PDFEVSet` computes the chi2 of every dataset for every member of a Hessian error set, but it keeps only the PDFs
and their parameters: it writes no `.dta` per member. DragonWell's `PDFEVSetOnlydta` (image v1.0.3.e-beta.3 or
newer; the error set may come from an older image) writes them: `newpdf.NN.dta`, the comparison of data and theory
of all the datasets for member `NN`, as in the CTEQ sets (`CT18ev.NN.dta`), and `newpdf_dta_chi2.txt`. It does not
fit and does not compute the Hessian: each member is one chi2 evaluation, with the K-factors fixed by the fit's
best parameters (`ForIterate.yml`), as in `PDFEVSet`. The `.dta` with the `.pds` of the error set are what the L2
sensitivity needs (skill `l2-sensitivity`). DragonWell's own notes: `docs/PDFEVSetOnlydta.md` in its repository.

```
run.in             run card: PROGRAM = PDFEVSetOnlydta; BIND, ENV, CPUS, MEM of the error set; an image that has it
Config.yml         the error set's (the fit's), PDFInputType: None
DataList.yml       the error set's
ForIterate.yml     the fit's best parameters (fix the K-factors)
newpdf.NN.yml      each member's parameters, written by PDFEVSet
newpdf.NN.pds      each member's tables, copied for the L2 sensitivity (PDFEVSetOnlydta does not read them)
dta_from.json      which error set (written by active-dw-errorset dta)
```

This template is not used alone: `active-dw-errorset dta <folder> --from-errorset <error-set folder>` makes the run
folder. If the error set is finished and copied back, its files are copied now; if its job is still running,
`run.in` gets `AFTER = <error-set job>` and one `COPY` per file, so the job waits for the error set and takes its
files when it starts. Then `active-hpcc run <folder>`; when the job ends, `active-hpcc fetch <folder>` and
`active-dw-errorset dta-check <folder>`.

## What may change

| Parameter | Where | Allowed | Template |
| --- | --- | --- | --- |
| Name of the set | `run.in` `ARGS` | the prefix of the members' `.yml` | empty (`newpdf`) |
| Image | `run.in` `SIF` | v1.0.3.e-beta.3 or newer | the image chosen with `active-dw-image` |
| Resources | `run.in` `CPUS`, `MEM`, `TIME` | | the error set's CPUS and MEM, 01:00:00 |

## What does not change

`PROGRAM`, `Config.yml`, `DataList.yml`, `ForIterate.yml` and the members' files: they must be the error set's.

## Outputs

`newpdf.NN.dta` (one per member), `newpdf_dta_chi2.txt` (per member: chi2, Tier-1 = chi2 minus that of member 0,
Tier-2, and their sum, about the Tolerance for a member at its eigenvector's limit, 0 for a member copied from the
central one), and, as `PDFEVSet` does at the start, `mypdf_bestfit.*`, `NewParameters.yml` and one `<dataset>.dta`
per dataset of the best fit.
