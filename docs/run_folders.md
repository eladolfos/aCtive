# Run folders and templates (`active-run`)

A **run folder** holds everything one run of a container program reads, in the program's **own formats** (ePump's
classic `.in` and `job.txt`, DragonWell's `.yml` files), and a **run card** `run.in` that says which program to run,
in which image, and what to mount. Every run folder starts as a copy of a **template**, a run folder known to work,
and only the parameters you asked for change. One run folder is one run: a new run, or a run with a change, is a new
folder.

| Template | Program | What it does |
| --- | --- | --- |
| `epump/update` | ePump `RunAnalysis` | Update an observable, no PDF update (ePump's ggHiggsXsec) ([epump_run](epump_run.md)) |
| `epump/pdf-update` | ePump `RunAnalysis` | Update a `.pds` set (CT18Am248, 54 datasets, dynamic tolerance), LM scans and L2 |
| `epump/alphas` | ePump `RunAnalysis` | The same plus the alpha_s update, its LM scan and the alpha_s correlation |
| `dragonwell/fit` | DragonWell `PDFFit_Minuit2` | A PDF fit ([dragonwell](dragonwell.md)) |
| `dragonwell/chi2scan` | DragonWell `PDFChi2Scan` | chi2 per dataset of every member of an LHAPDF set ([dragonwell](dragonwell.md)) |

Each template's `TEMPLATE.md` (in `templates/` of the agent folder) lists what may change, where, and what not.
`epump/pdf-update` and `epump/alphas` are ePump 2.0's own examples; their data (`example_ePump/`, 91 MB) are not copied
into aCtive but mounted as `/ex` from `EPUMP_EXAMPLES` (`export EPUMP_EXAMPLES=/path/to/ePump2.0/example_ePump`; on
HPCC `active-hpcc run` sets it).

## Commands

```sh
active-run list                                         # the templates
active-run new epump/update epump_ggH                   # copy a template into a new run folder
active-run new dragonwell/chi2scan scan --set "ARGS=1 10 --norm fit" --set Config.yml:Algorithm.LFit=0
active-run check epump_ggH                              # what was understood, and every problem
active-run check scan --files folder                    # only files inside the folder (the rest is on HPCC)
active-run run epump_ggH [--dry-run]                    # run here, with Apptainer or Docker
active-hpcc run scan                                    # copy to HPCC, check and run there, copy back
active-hpcc fetch scan                                  # after a SLURM job: copy back and record
```

`--set KEY=VALUE` changes a key of `run.in`; `--set File.yml:Parent.Key=VALUE` a key of a YAML file. Lists and
positional values (ePump's dataset lines, `job.txt` actions, DragonWell's datasets) are edited in the files.

## The run card `run.in`

```
PROGRAM = PDFChi2Scan                           # program inside the image
ARGS    = 1 288 --norm-file pq125a_N71.txt      # its arguments
SIF     = /mnt/research/.../dragonwell_v1.0.3.e-beta.3.sif   # .sif image, or a Docker tag; ${VAR} and ~ expand
BIND    = /mnt/research/.../src/Input           # repeatable: a folder seen inside the image at the same path,
BIND    = /data/sets/CT18:/pdf                  #   or at a short one (host:inside)
ENV     = LHAPDF_PDF_DIR=/mnt/research/.../src/pdf_sets    # repeatable: a variable inside the image
SLURM   = True                                  # True: submit with sbatch; False: run in the terminal
CPUS    = 70
MEM     = 64G
TIME    = 04:00:00
AFTER   = 12345                                 # optional: wait for this SLURM job to end (afterany)
COPY    = ../fit/ForIterate.yml                 # optional, repeatable: copied into the folder when the run starts
EXIT_OK = 0 1                                   # optional: exit codes of a normal end (default 0)
```

`EXIT_OK` lists the exit codes that mean the program ended normally; `run.sh` then exits 0, so SLURM marks the job
`COMPLETED`. DragonWell's programs return 1 when they finish: the folders of `active-dw-programs new` take the codes
from DragonWell's catalog ([`dragonwell_programs.md`](dragonwell_programs.md)).

Relative paths start at the run folder. An unknown key is an error. `AFTER` is ignored, with a note, when that job is
no longer in the queue; a `COPY` whose file is already in the folder is skipped, and one whose source is missing
stops the run (it is checked before only without `AFTER`, since that job may write it). The error-set template uses
both to chain an error set to a running fit (`docs/dragonwell_errorsets.md`). The run folder itself is always mounted at its
own path and is the working folder of the program, so its outputs are written there.

## The check

`active-run check` reads the program's files the way the program will, prints what it understood, and lists every
problem before anything runs:

- **ePump:** the dataset count of `epump.in` against the dataset lines, the values of each column, the `.data` and
  `.theory` files, the 2N+1 members of a `.pds` set, ePump's 79-character path limit, that every `job.txt` directive
  is known and every action names a dataset of the `.in`, that options needing CTEQ `.pds` PDFs have them, and that
  the output folders exist.
- **DragonWell:** the members, normalization and file of `PDFChi2Scan`'s `ARGS`, the PDF input type for the program,
  `LHAPDF_PDF_DIR` and the set's members, that every `GlobalPath` is mounted, every dataset's fields, data file and
  grids, duplicated `DataID`s, parameters within their limits, threads against `CPUS`.

`--files folder` checks only the files inside the run folder: on HPCC, `active-hpcc run` checks the rest (data,
grids, PDF sets, image) before running.

## What a run leaves

| File | Content |
| --- | --- |
| the program's outputs | in the run folder (ePump's `epump_*.tsv`, DragonWell's `chi2_*.txt`, ...) |
| `run.sh` | the exact container command: `bash run.sh` runs it again |
| `run.log` | the console output (`run_<job>.out` with SLURM) |
| `manifest.json` | SHA-256 of every input of the folder and of the image, the program, its arguments, mounts and variables |
| `template.json` | the template and the aCtive version the folder was made from |

Each run is recorded in the project's memory and work log like every other run (kind `epump-run`, `dragonwell-fit`,
`dragonwell-chi2scan`), with the run folder's files as runcards and the command to repeat it, here and on HPCC.

## On MSU HPCC

`active-hpcc run <folder>` copies the run folder to `~/active_runs/<project>-<id>/<folder>/` and `run_container.py`
and `check_runfolder.py` one level above it, then, on the development node,

```sh
cd ~/active_runs/<project>-<id>/<folder>
EPUMP_SIF=<the ePump image> python3 ../run_container.py run.in
```

which checks every file and runs the program (or submits it with `SLURM = True`), and finally copies the folder back.
Anyone can run that command by hand; nothing else is needed than Python 3 and Apptainer.
