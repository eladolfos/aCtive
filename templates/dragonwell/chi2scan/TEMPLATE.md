# DragonWell chi2 scan: chi2 of every member of an LHAPDF set (PDFChi2Scan)

DragonWell's `PDFChi2Scan` (the image chosen with `active-dw-image`; run.in falls back to `dragonwell_v1.0.3.e-beta.3.sif`) computes, for each member of an LHAPDF set, the chi2 of
every dataset of `DataList.yml`, loading the data and grids only once. The template scans the 288 members of `pq125a`
(alternative NNLO CT25 fits) with the 48 datasets of the CT25 example, and the N71 normalization (BCDMS) of each member
read from `pq125a_N71.txt`. It runs on MSU HPCC, where the image, the data and the sets are
(`/mnt/research/CT25NLO/software/DragonWell_v1.0.2.e/`).

```
run.in            run card: PROGRAM = PDFChi2Scan, ARGS, image, BIND of the data and of the sets
Config.yml        QCD settings, PDF input (the set), threads
DataList.yml      the datasets; GlobalPath points to the data and grids on HPCC
Parameters.yml    PDF parameters and normalizations (N71); used for --norm fixed
pq125a_N71.txt    N71 of each member of pq125a (for --norm file)
```

Make a run folder: `active-run new dragonwell/chi2scan <folder>`; check: `active-run check <folder> --files folder`
(the data are checked on HPCC); run: `active-hpcc run <folder>`. With `SLURM = True` (the default), when the job ends:
`active-hpcc fetch <folder>`.

## What may change

| Parameter | Where | Allowed | Template |
| --- | --- | --- | --- |
| Members | `run.in` `ARGS`: `<first> <last>` | 0 ≤ first ≤ last < NumMembers of the set; none = all | `1 288` |
| Normalization | `run.in` `ARGS`: `--norm fixed` (value of `Parameters.yml`), `--norm file` with `--norm-file <file>` (one value per member), `--norm fit` (fitted per member, PDF fixed) | the file must belong to the same set and members | `--norm-file pq125a_N71.txt` |
| PDF set | `Config.yml` `PDFInput: PDFInput` (`--set Config.yml:PDFInput.PDFInput=<set>`) | a set in `LHAPDF_PDF_DIR`. Another set: put it in a folder of yours on HPCC, and change `BIND` and `ENV = LHAPDF_PDF_DIR=` in `run.in` to that folder. Members must be numbered from 0000 (add a copy of 0001 as 0000 when a set starts at 1) | `pq125a` |
| First member read at start | `Config.yml` `PDFInput: PDFiSet` | a member of the set | 1 |
| Datasets | `DataList.yml` `DataInformation`: remove an entry to leave a dataset out | add only datasets whose data and grids are in `GlobalPath` | 48 datasets |
| Threads | `Config.yml` `Thread: nDISThread`, `nVBPThread`; they run at the same time: request `CPUS` = their sum | integers | 55 + 15, CPUS 70 |
| Resources | `run.in` `SLURM`, `CPUS`, `MEM`, `TIME` | `SLURM = False` only for short tests on the development node (one member takes about 12 s with 64 CPUs, after loading the data) | True, 70, 64G, 04:00:00 |

QCD settings (`Config.yml` `QCDParameter`: orders, alpha_s, masses) and the penalties (`LMPenalty`) are physics
choices: change them only when the user asks for it explicitly, and say so in the report.

## What does not change

`PROGRAM = PDFChi2Scan`, `PDFInputType: LHAPDF`, the image, `GlobalPath` (unless the data are elsewhere: then its
`BIND` too).

## Outputs (in the run folder)

- `chi2_<set>_<first>-<last>.txt`: one line per member: member, chi2 of the data, number of points, chi2/point,
  penalty terms, total chi2, normalization and its source.
- `chi2_<set>_<first>-<last>_datasets.txt`: chi2 of each dataset for each member (including the normalization penalty
  for datasets with a normalization parameter).
- `<set>.NN.dta` (image v1.0.3.e-beta.2 and newer): one file per member with all the datasets (data, theory, shifts,
  chi2), as in the CTEQ sets. `--no-dta` in `ARGS` leaves them out. For the members of an error set made by
  `PDFEVSet`, use `active-dw-errorset dta` instead (the K-factors of the fit; template `dragonwell/errorset-dta`).
- `run.sh`, `run.log` (or `run_<job>.out` with SLURM), `manifest.json`.
