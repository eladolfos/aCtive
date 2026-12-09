# DragonWell (`dragonwell`)

DragonWell is the CTEQ-TEA global QCD analysis code. aCtive runs it on MSU HPCC from
templates, with the image, the experimental data, the grids and the PDF sets of the group's installation
`/mnt/research/CT25NLO/software/DragonWell_v1.0.2.e/`. Two tasks are available for now:

| Template | Program | What it does |
| --- | --- | --- |
| `dragonwell/chi2scan` | `PDFChi2Scan` | chi2 of every dataset for each member of an LHAPDF set, loading the data once (about 12 s per member with 64 CPUs) |
| `dragonwell/fit` | `PDFFit_Minuit2` | A PDF fit of the parametrization of `Parameters.yml` (hours: a SLURM job) |

Both use the 48 datasets of the CT25 example. The chi2 scan template scans the 288 members of `pq125a` with the N71
normalization of each member from `pq125a_N71.txt`.

## Ask for

- "Compute the chi2 of members 1 to 288 of pq125a with DragonWell."
- "Run the chi2 scan for members 1–10 with the normalization fitted per member, without the jet data."
- "Run the DragonWell fit with 10 iterations and Simplex."

The agent copies the template into a new run folder, changes only what you asked (`TEMPLATE.md` of each template
lists what may change), shows you what the check read, and runs it with `active-hpcc run`. With `SLURM = True` (the
default) it submits a job; `active-hpcc fetch <folder>` copies the results back when it ends.

## By hand

```sh
active-run new dragonwell/chi2scan chi2_pq125a_1-10 --set "ARGS=1 10 --norm-file pq125a_N71.txt"
active-run check chi2_pq125a_1-10 --files folder
active-hpcc run chi2_pq125a_1-10
active-hpcc fetch chi2_pq125a_1-10        # when the job has ended
```

On HPCC, without aCtive: copy a template folder there and run `python3 run_container.py run.in` in it, with
`run_container.py` (and `check_runfolder.py`) from `src/container/`.

## Outputs

- **chi2 scan:** `chi2_<set>_<first>-<last>.txt` (per member: chi2 of the data, points, chi2/point, penalty, total
  chi2, normalization and its source) and `chi2_<set>_<first>-<last>_datasets.txt` (per member and dataset). DragonWell
  also writes a `.dta` file per dataset and `DataSetting.config` in the run folder.
- **fit:** the files DragonWell writes in the run folder, and its log.

Checked on 2026-12-08: the template `dragonwell/chi2scan`, run for member 1 on `dev-amd20`, gives the chi2 of the
group's reference results (data chi2 4958.4583, total 363559.2814, N71 0.99490).

## Another PDF set

Put the LHAPDF set in a folder of yours on HPCC (members numbered from 0000), point `BIND` and
`ENV = LHAPDF_PDF_DIR=` of `run.in` to that folder, set `Config.yml:PDFInput.PDFInput` to the set name, and give the
normalization: `--norm fixed` (value in `Parameters.yml`), `--norm fit`, or a per-member file of that set.
