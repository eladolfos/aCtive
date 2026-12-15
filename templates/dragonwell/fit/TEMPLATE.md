# DragonWell PDF fit (PDFFit_Minuit2)

DragonWell's `PDFFit_Minuit2` (the image chosen with `active-dw-image`; run.in falls back to `dragonwell_v1.0.3.e-beta.3.sif`) fits the PDF parametrization of `Parameters.yml` to
the datasets of `DataList.yml` with Minuit2. The template is the CT25-style fit of the DragonWell example: 48 datasets,
34 parameters, 30 iterations. It runs on MSU HPCC, where the image and the data are
(`/mnt/research/CT25NLO/software/DragonWell_v1.0.2.e/`); a fit takes hours, so it is a SLURM job.

```
run.in            run card: PROGRAM = PDFFit_Minuit2, image, BIND of the data and of the sets
Config.yml        QCD settings, PDF input, minimizer, threads
DataList.yml      the datasets; GlobalPath points to the data and grids on HPCC
Parameters.yml    the PDF parameters: starting values, steps, limits; normalizations (N71)
```

Make a run folder: `active-run new dragonwell/fit <folder>`; check: `active-run check <folder> --files folder` (the
data are checked on HPCC); run: `active-hpcc run <folder>`; when the job ends: `active-hpcc fetch <folder>`.

## What may change

| Parameter | Where | Allowed | Template |
| --- | --- | --- | --- |
| Iterations | `Config.yml` `Algorithm: LFit` (`--set Config.yml:Algorithm.LFit=10`) | integer | 30 |
| Minimizer | `Config.yml` `Algorithm: Name`, `MaxCall`, `Tolerance` | `Simplex`, `Migrad`, `Minimize`, `Fumili` | Migrad, 100000, 1e-6 |
| Starting point | `Config.yml` `PDFInput`: `PDFInputType: None` fits the parametrization from `Parameters.yml`; `LHAPDF` or `CTEQ` with `PDFInput` and `PDFiSet` starts from a set (LHAPDF: the set must be in `LHAPDF_PDF_DIR`) | None / LHAPDF / CTEQ | None |
| Parameters | `Parameters.yml` `Parameter`: `- parameter: [id, name, start, step, low, high]`; step 0 fixes it (`PDFFit_Minuit2` does not apply low/high; a parameter linked in `ShapeMatch` starts from `CentralValue`) | keep the ids and names | 34 parameters |
| Parametrization | `Parameters.yml` `PDFParameterization`, `ShapeMatch`, `CentralValue`: the functional form of each flavor, from [`docs/dragonwell_parametrizations.md`](../../../docs/dragonwell_parametrizations.md), or a whole file of DragonWell's examples (`Parameters_072.yml`, ...) | only when the user asks | CT25prel forms 310, 705, 406, 205, 204, 3319 |
| Datasets | `DataList.yml` `DataInformation`: remove an entry to leave a dataset out | add only datasets whose data and grids are in `GlobalPath` | 48 datasets |
| Threads | `Config.yml` `Thread: nDISThread`, `nVBPThread`; they run at the same time: request `CPUS` = their sum | integers | 55 + 15, CPUS 70 |
| Resources | `run.in` `SLURM`, `CPUS`, `MEM`, `TIME` | `SLURM = False` only for short tests; the job is stopped at `TIME` and a stopped fit writes no `Fit.out`: ask the user rather than shorten it | True, 70, 64G, 48:00:00 |

QCD settings (`QCDParameter`), the penalties (`LMPenalty`), the error-set settings (`ErrorSet`), and `ShapeMatch`,
`CentralValue` and `PDFParameterization` in `Parameters.yml` (the forms: `docs/dragonwell_parametrizations.md`) are physics choices: change them only when the user asks
for it explicitly, and say so in the report. Which parameters are free is DragonWell's own setting: ask the user
rather than guess.

## What does not change

`PROGRAM = PDFFit_Minuit2`, the image, `GlobalPath` (unless the data are elsewhere: then its `BIND` too).

## Outputs

DragonWell writes its results in the run folder (the run's working folder), with the runner's `run.sh`,
`run_<job>.out` and `manifest.json`. Report from the files it wrote and from the end of the log.
