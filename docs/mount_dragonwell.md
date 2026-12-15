# DragonWell v1.0.2.e by hand: mounting the image on MSU HPCC

How to run DragonWell's programs straight from the image, with the terminal only: no aCtive, no `run_dragonwell.py`.
This file is copied to `/mnt/research/CT25NLO/software/DragonWell_v1.0.2.e/MOUNT.md`.

## 1. Where things are

```
/mnt/research/CT25NLO/software/DragonWell_v1.0.2.e/
  src/dragonwell_v1.0.3.e-beta.3.sif  the image (v1.0.3.e-beta.3; the earlier ones are kept beside it): DragonWell and its programs (PDFFit_Minuit2, PDFChi2Scan, …)
  src/IMAGES.json                   the list of images: version, date, sha256 and changes of each (the newest is the one to use)
  src/Input/                        data (da/data2025c), APPLgrid and fastNLO tables: 9 GB, outside the image
  src/pdf_sets/                     LHAPDF sets, e.g. pq125a (289 members: 0 to 288)
  Examples/Chi2/, Examples/Fit/     Config.yml, DataList.yml, Parameters.yml of a chi2 scan and of a fit
```

## 2. The node and the variables

The image runs only on a development node (`dev-amd20`, …) or in a SLURM job, not on the gateway. MSU HPCC has
`singularity` (SingularityCE); elsewhere the same commands work with `apptainer`.

```sh
ssh hpcc.msu.edu
ssh dev-amd20
DW=/mnt/research/CT25NLO/software/DragonWell_v1.0.2.e
SIF=$DW/src/dragonwell_v1.0.3.e-beta.3.sif
```

## 3. Mounting

```sh
singularity exec --cleanenv \
  --bind "$(pwd -P)" \
  --bind "$(realpath $DW/src):$DW/src" \
  --env LHAPDF_PDF_DIR=$DW/src/pdf_sets \
  --pwd "$(pwd -P)" \
  $SIF <program> <arguments>
```

- `--bind A[:B]` makes the host folder `A` visible inside as `B`. Here: your run folder, and DragonWell's `src/`
  (data, grids, PDF sets) under its usual name. `/mnt/research` and the home folders are symbolic links, so the
  real folder is bound (`pwd -P`, `realpath`) and shown under the name the `.yml` files use.
- `--env LHAPDF_PDF_DIR=…` tells DragonWell where the LHAPDF sets are.
- `--cleanenv` starts with a clean environment; `--pwd` is the working folder inside, where the `.yml` files are read
  and the results written.

Look inside:

```sh
singularity exec --cleanenv $SIF ls /opt/software/MainCode/build/bin    # all the programs
singularity shell --cleanenv --bind "$(pwd -P)" $SIF                     # an interactive shell; exit to leave
```

## 4. Example: chi2 of the members of pq125a (`PDFChi2Scan`)

```sh
cp -r $DW/Examples/Chi2 ~/my_chi2 && cd ~/my_chi2
rm -f chi2_pq125a_1-288*.txt                                    # the example's results
sed -i "s#\.\./\.\./src/Input#$DW/src/Input#" DataList.yml      # GlobalPath: absolute, now that the folder moved
singularity exec --cleanenv --bind "$(pwd -P)" --bind "$(realpath $DW/src):$DW/src" \
  --env LHAPDF_PDF_DIR=$DW/src/pdf_sets --pwd "$(pwd -P)" \
  $SIF PDFChi2Scan 1 1 --norm-file pq125a_N71.txt > run.log 2>&1
```

Member 1 only, as a test: about 2 minutes on a dev node, almost all of it loading the data and grids. Result, `chi2_pq125a_1-1.txt`:

```
# PDF: pq125a  Npts: 4066
# normalization mode: file (pq125a_N71.txt)
# member  chi2_data  Npts  chi2_data/Npts  LMpenalty  chi2_total  N71  N71_src
     1      4958.4583   4066     1.2195      358600.8231      363559.2814   0.99490   file
```

and the chi2 of each dataset in `chi2_pq125a_1-1_datasets.txt`. DragonWell also leaves one `.dta` file per dataset
(data and theory of the last member) in the folder.

`PDFChi2Scan <first> <last> [--norm fixed|file|fit] [--norm-file <file>]`:

- `first last`: the members, e.g. `1 288` (all of them without arguments). The data and grids are loaded once;
  then each member takes about 12 s with 64 CPUs, so all 288 go in a SLURM job (section 6).
- The normalization N71 (BCDMS) enters the chi2: `--norm fixed` takes it from `Parameters.yml`, `--norm file` from
  the file (`pq125a_N71.txt`: the value of each member in the CTEQ fit), `--norm fit` fits it for each member.
- The set is the one in `Config.yml`: `PDFInput: PDFInputType: LHAPDF`, `PDFInput: pq125a` (a folder of
  `LHAPDF_PDF_DIR`). Another set: put it in a folder of yours, bind it too, and point `LHAPDF_PDF_DIR` there.
- The threads are in `Config.yml` (55 + 15 in the example); match them to the CPUs you ask for.

## 5. Example: a fit (`PDFFit_Minuit2`)

```sh
cp -r $DW/Examples/Fit ~/my_fit && cd ~/my_fit
sed -i "s#\.\./\.\./src/Input#$DW/src/Input#" DataList.yml
singularity exec --cleanenv --bind "$(pwd -P)" --bind "$(realpath $DW/src):$DW/src" \
  --env LHAPDF_PDF_DIR=$DW/src/pdf_sets --pwd "$(pwd -P)" \
  $SIF PDFFit_Minuit2 > run.log 2>&1
```

A whole fit takes hours: run it as a SLURM job.

What the `.yml` files hold: `Config.yml` (QCD settings, PDF input, threads, penalties), `DataList.yml` (`GlobalPath`
and the datasets with their options), `Parameters.yml` (the PDF parameterization and the normalizations); see
`README.md`, "The `.yml` files".

## 6. As a SLURM job

Save as `job.sb` in the run folder and submit with `sbatch job.sb` from the gateway:

```sh
#!/bin/bash
#SBATCH --job-name=chi2scan
#SBATCH --cpus-per-task=64
#SBATCH --mem=64G
#SBATCH --time=04:00:00
#SBATCH --output=slurm-%j.out
DW=/mnt/research/CT25NLO/software/DragonWell_v1.0.2.e
SIF=$DW/src/dragonwell_v1.0.3.e-beta.3.sif
cd "$SLURM_SUBMIT_DIR"
singularity exec --cleanenv --bind "$(pwd -P)" --bind "$(realpath $DW/src):$DW/src" \
  --env LHAPDF_PDF_DIR=$DW/src/pdf_sets --pwd "$(pwd -P)" \
  $SIF PDFChi2Scan 1 288 --norm-file pq125a_N71.txt
```

`squeue -u $USER` shows the job; `scancel <id>` stops it. For a fit, change the last line to `$SIF PDFFit_Minuit2`.

## 7. The same without typing it

- `python3 run_dragonwell.py Examples/Chi2/chi2.in` (here): mounts the image from a `.in` file (`README.md`).
- aCtive: `active-run new dragonwell/chi2scan <folder>` (or `dragonwell/fit`), then `active-hpcc run <folder>`;
  the folder keeps `run.sh`, the exact command used.
