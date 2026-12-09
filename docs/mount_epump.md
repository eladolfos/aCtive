# ePump 2.0 by hand: mounting the image on MSU HPCC

How to run ePump's programs straight from the image, with the terminal only: no aCtive, no Python driver.
This file is copied to `/mnt/research/CT25NLO/software/ePump_v2.0/MOUNT.md`.

## 1. Where things are

```
/mnt/research/CT25NLO/software/ePump_v2.0/
  src/epump_v2.0.1.sif           the image (ePump 2.0, ROOT 6.30.02, LHAPDF 6.5.4); src/epump_v2.0.sif is the earlier one
  Examples/example_ePump/        ePump's own example: test.in, testAlphaS.in, tables (tabs*/), .pds sets (PDFs/)
  Examples/ggHiggs/              a small example of run_epump_C.py
```

The image holds the programs only. Your inputs, tables and PDF sets stay outside and are **mounted** (bound) into it.

## 2. The node and the variables

The image runs only on a development node (`dev-amd20`, …) or in a SLURM job, not on the gateway. MSU HPCC has
`singularity` (SingularityCE); on other clusters the same commands work with `apptainer`.

```sh
ssh hpcc.msu.edu
ssh dev-amd20
EP=/mnt/research/CT25NLO/software/ePump_v2.0
SIF=$EP/src/epump_v2.0.1.sif
```

## 3. Mounting: the three options that matter

```sh
singularity exec --cleanenv --bind "$(pwd -P)" --pwd "$(pwd -P)" $SIF <program> <arguments>
```

- `--bind A[:B]` makes the host folder `A` visible inside as `B` (the same path when `B` is left out). Bind every
  folder that holds your files: the run folder, and the data or PDF sets if they are elsewhere. `--bind /mnt/data:/ex`
  shows it as `/ex`, which keeps the paths short: **ePump reads at most 79 characters per path**.
- `pwd -P` gives the real path: `/mnt/research` and the home folders are symbolic links, and a bind needs the real
  folder (`realpath <folder>` for others).
- `--cleanenv` starts with a clean environment, so the result does not depend on your shell; `--pwd` is the working
  folder inside. Relative paths in the inputs start there.

Look inside:

```sh
singularity exec --cleanenv $SIF ls /opt/epump/build/bin      # RunAnalysis UpdatePDF OptimizePDF L2FromDta l2pFullSet DrawSinglePDF WriteFiles PyePump.py
singularity shell --cleanenv --bind "$(pwd -P)" $SIF           # an interactive shell inside; exit to leave
```

## 4. Example: a PDF update with ePump's example

The update of the CT18Am248 set (28 eigenvector pairs, `.pds`) with the 54 datasets of `test.in`:

```sh
cp -r $EP/Examples/example_ePump ~/my_epump          # your own copy: outputs are written in it
cd ~/my_epump
printf 'EPUMP_IN test\nRESULTS epump\n' > job.txt    # update with test.in; tables epump_*.tsv
singularity exec --cleanenv --bind "$(pwd -P)" --pwd "$(pwd -P)" $SIF RunAnalysis job.txt > run.log 2>&1
```

It takes about 10 seconds. Results:

- `epump_chi2.tsv`: old and new chi2 of each dataset;
- `epump_observables.tsv`: old and new theory and PDF error of each point;
- `outPDFs/i2TAn3m248.*.pds`: the updated set;
- `test.out` (ePump's printout) and `test.root`, `ePumpUpdate.root` (histograms).

`test.in` is ePump's classic input (positional):

```
+++ N(EV pairs)  N(Data Sets)  PDFtype(C/L/N)  DiagonalQuad(Y/N)  Dyn_Tol?(Y/N)  Tol_squared
    28           54            C               N                  Y              100.0
+++ ObservableFile  N(Observables)  Data?(Y/N)  Error_type  Weight
tabsCT18Am248_1164/E248   34   Y   1   1.0      # <name>.data and <name>.theory; weight 0 = predicted only
...
+++ PDFname  PDFout
PDFs/CT18Am248_1164/i2TAn3m248   outPDFs/i2TAn3m248   # members .00 to .56; outPDFs/ must exist
```

The number of dataset lines must match `N(Data Sets)`, and each `.theory` must have 2N+1 columns of predictions.

## 5. The directives of `RunAnalysis`

`RunAnalysis job.txt` reads one directive per line (`#` starts a comment) and always runs them in the same order:
update, alpha_s update, LM scans, L2, alpha_s scans, tables. The same job gives byte-identical tables.

```
EPUMP_IN           <base>                     classic input <base>.in (required)
ALPHAS_IN          <base>                     alpha_s update, <base>.in (CTEQ .pds only)
ROOT_FILE          <file.root>                histograms (default ePumpUpdate.root)
RESULTS            <prefix>                   tables <prefix>_chi2.tsv, _observables.tsv, _alphas.tsv
CORRELATION_COSINE Y|N                        correlation cosines between all observables
LMSCAN_DRAWLIST    <dataset> ...              datasets drawn in the PDF LM-scan figures
LMSCAN_PDF         <flavor> <x> <Q> <0|1>     LM scan of a PDF (0 original, 1 updated)
LMSCAN_OBS         <dataset> <point> <0|1> <legend>
L2_SENSITIVITY     <flavor> <Q> <0|1>         L2 sensitivity of every dataset
ALPHAS_LMSCAN_PDF  <flavor> <x> <Q>
ALPHAS_LMSCAN_OBS  <dataset> <point> <legend>
ALPHAS_CORRELATION <dataset> <point> <legend>
```

Flavors follow ePump: 0 gluon, 1 d, 2 u, 3 s, -1 dbar, -2 ubar, …, 21 Rs (not the gluon). Points count from 0.

The full example of ePump (update, alpha_s, LM scans of the gluon at x = 0.01, Q = 125 GeV, L2):

```
EPUMP_IN test
ALPHAS_IN testAlphaS
RESULTS epump
LMSCAN_DRAWLIST tabsCT18Am248_1164/E160 tabsCT18Am248_1164/E248 tabsCT18Am248_1164/E553
LMSCAN_PDF 0 0.01 125.0 0
LMSCAN_PDF 0 0.01 125.0 1
L2_SENSITIVITY 0 125.0 1
ALPHAS_LMSCAN_PDF 0 0.01 125.0
ALPHAS_CORRELATION tabsCT18Am248_1164/ggHiggsXsec 0
```

`ALPHAS_IN` also needs `mkdir outPDFs_AlphaS` (the output folder named in `testAlphaS.in`). It takes about 3 minutes.

## 6. Other programs

```sh
singularity exec --cleanenv --bind "$(pwd -P)" --pwd "$(pwd -P)" $SIF OptimizePDF  job.txt   # eigenvector optimization
singularity exec --cleanenv --bind "$(pwd -P)" --pwd "$(pwd -P)" $SIF L2FromDta    job.txt   # L2 from .dta/.pds files
singularity exec --cleanenv --bind "$(pwd -P)" --pwd "$(pwd -P)" $SIF python3 UpdatePDFs.py  # ePump's Python interface
```

`UpdatePDFs.py` (in `example_ePump/`) is ePump's own Python example: `import PyePump`, then the update, alpha_s,
L2 and LM scans with figures.

The job files of `OptimizePDF` and `L2FromDta` are long (one line per member); the drivers write them:
`run_optimize_C.py` and `run_l2.py` in this folder (see `README.md`).

## 7. As a SLURM job

ePump is single-threaded. Save as `job.sb` in the run folder and submit it with `sbatch job.sb` (from the gateway or
a dev node):

```sh
#!/bin/bash
#SBATCH --job-name=epump
#SBATCH --cpus-per-task=1
#SBATCH --mem=8G
#SBATCH --time=01:00:00
#SBATCH --output=slurm-%j.out
SIF=/mnt/research/CT25NLO/software/ePump_v2.0/src/epump_v2.0.1.sif
cd "$SLURM_SUBMIT_DIR"
singularity exec --cleanenv --bind "$(pwd -P)" --pwd "$(pwd -P)" $SIF RunAnalysis job.txt
```

`squeue -u $USER` shows the job; `scancel <id>` stops it.

## 8. The same without typing it

- `python3 run_epump_C.py <file>.in` (here): writes the inputs and `job.txt` from one `.in` file and mounts the image.
- aCtive: `active-run new epump/pdf-update <folder>` makes a run folder from this example, and `active-hpcc run <folder>`
  runs it here; the folder keeps `run.sh`, the exact command used.
