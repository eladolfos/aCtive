# DragonWell (`dragonwell`)

DragonWell is the CTEQ-TEA global QCD analysis code. aCtive runs it on MSU HPCC from
templates, with the image, the experimental data, the grids and the PDF sets of the group's installation
`/mnt/research/CT25NLO/software/DragonWell_v1.0.2.e/`. Any program of DragonWell's catalog runs from a generic
run folder ([`dragonwell_programs.md`](dragonwell_programs.md): `active-dw-programs`, e.g. `ConvertCTfitinp`, which
writes a `Parameters.yml` from a Fortran fit input). These have workflows of their own:

| Template | Program | What it does |
| --- | --- | --- |
| `dragonwell/chi2scan` | `PDFChi2Scan` | chi2 of every dataset for each member of an LHAPDF set, loading the data once (about 12 s per member with 64 CPUs) |
| `dragonwell/fit` | `PDFFit_Minuit2` | A PDF fit of the parametrization of `Parameters.yml` (hours: a SLURM job) |
| `dragonwell/errorset` | `PDFEVSet` | The Hessian error set (2N + 1 members) of a fit, made from the fit's folder: [`dragonwell_errorsets.md`](dragonwell_errorsets.md) (skill `dragonwell-errorset`) |

The fit and the chi2 scan use the 48 datasets of the CT25 example. The chi2 scan template scans the 288 members of `pq125a` with the N71
normalization of each member from `pq125a_N71.txt`.

## Ask for

- "What can DragonWell do?" (the catalog: `active-dw-programs list`)
- "Make a Parameters.yml from ppb16c.new with DragonWell." (`ConvertCTfitinp`)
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

## Scans over masses, Qini and parametrizations (`dragonwell-scan`)

The same run repeated with other quark masses (`mc`, `mb`, `mt`), starting scale `Qini` or parametrization
(`Parameters.yml`), one run folder and one SLURM job per point: the loop of DragonWell's own
`run/scan_masses.py`, in aCtive's run folders.

- "Run the DragonWell fit for mc from 1.2 to 1.5 GeV in steps of 0.05, with Qini 5 MeV below mc."
- "Fit with the parametrizations ParA.yml and ParB.yml, for mc = 1.3 and 1.4."

```sh
active-run new dragonwell/fit fit_base                  # the base: everything common to all points
active-run check fit_base --files folder
active-dw-scan prepare fit_base --out mc_scan --mc 1.2:1.5:0.05 --qini-below-mc 0.005 [--parameters A.yml B.yml]
active-dw-scan submit mc_scan                           # asks before sending; the agent uses --yes after your OK
active-dw-scan list mc_scan                             # state of each point: prepared, sent (job N), results
active-dw-scan fetch mc_scan                            # copy back the points whose job has ended
```

`prepare` sends nothing. It makes `mc_scan/mc_scan_<point>/` for every combination (Config.yml with that point's
values, the rest of the file unchanged; the parametrization as `Parameters.yml`; `scan_point.json`), checks each
folder, and lists them in `mc_scan/scan.tsv`. **The agent shows you the full path of every folder that would be sent
and sends them only after you approve**; you can open them and read `Config.yml`, `Parameters.yml` and `run.in`
first. Values are lists (`--mc 1.25 1.3`) or ranges with the stop included (`--mc 1.2:1.5:0.05`); a value not
given keeps the base's. Each point is an ordinary run folder: `active-hpcc run|fetch <point folder>` work on one.

## Error sets

The error set of a fit is its own run folder, made from the fit's (`active-dw-errorset new <folder> --from-fit
<fit>`), and can wait for a fit that is still running. Everything about it: [`dragonwell_errorsets.md`](dragonwell_errorsets.md).

## Parametrizations

The functional forms DragonWell can fit (the `ShapeMatch` numbers of `Parameters.yml`), their formulas, and the
example parametrization files of the CTEQ fits and candidates are in
[`dragonwell_parametrizations.md`](dragonwell_parametrizations.md). `active-dw-param` shows the forms of a file and
takes the parametrization of some flavors from another file (an example of the group's on HPCC, or your own):

```sh
active-dw-param examples
active-dw-param take fit --from Parameters_072.yml --flavor gluon
```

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
