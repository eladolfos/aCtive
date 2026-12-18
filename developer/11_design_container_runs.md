# 11 · Design: run folders for container programs (proposal)

> **Status: steps 1 and 2 implemented (unreleased), with DragonWell.** Built: `src/container/` (`run_container.py`,
> `check_runfolder.py`, `runfolder.py` = `active-run`), `active-hpcc run|fetch <folder>`, the templates
> `epump/update`, `dragonwell/fit` and `dragonwell/chi2scan`, and the `dragonwell` skill. Not yet: `run_epump_C.py` as a
> front end of the old `analysis.in` (so no deprecation yet), the alpha_s, optimization and L2 templates, and comparing a
> run folder with its template (the check verifies the content, not the difference). Differences from this proposal:
> on HPCC the runner and the checker sit one level above the run folder (`python3 ../run_container.py run.in`), the runner
> runs the program's checks itself when `check_runfolder.py` is beside it, and the origin is kept in `template.json`.
>
> Checked on MSU HPCC (2026-12-08): `epump/update` gives the same `epump_chi2.tsv` and `epump_observables.tsv` as
> `run_epump_C.py` on the same analysis, except the dataset name (`data/ggHiggsXsec` instead of
> `inputs/main/ggHiggsXsec`); `dragonwell/chi2scan` for member 1 of pq125a gives the group's reference result (data chi2
> 4958.4583, total 363559.2814).

**Key idea.** The skill copies a **template**, a known-good folder with the program's **own input files** (for ePump
the classic `.in` and `job.txt`), into a **run folder** and changes only the parameters the user asked for. A deterministic **checker** verifies them. A short, generic **runner** then mounts the folder in the
image and runs the program, here or on HPCC, the same way `run_dragonwell.py` runs DragonWell. The model writes
configuration; code checks it, copies it, mounts it and runs it.

## Why change

Today an ePump analysis is described in aCtive's own `KEY = VALUE` format, and `run_epump_C.py` (558 lines) translates
it into ePump's input files, stages the inputs through symlinks, runs the image and summarizes. `hpcc_epump.py` mirrors
the user's absolute paths under `m/` on HPCC. This works, but:

- The user never sees the files ePump actually reads unless they look in `OUTPUT_DIR`.
- Every new ePump capability needs new keys and new translation code.
- Mounting is spread over three drivers (`run_epump_C.py`, `run_optimize_C.py`, `run_l2.py`), and the HPCC path is a
  fourth program.
- DragonWell, if it is ever integrated, would need yet another path, although its driver already does the same thing
  in 168 lines.

The mounting itself is not the problem: all the drivers write the same `apptainer exec --bind … --pwd … image program`
lines as `run_dragonwell.py`. The weight is in the translation and in the HPCC mirroring. Both disappear if the run
folder already holds the program's own files and its inputs under short names.

## The run folder

A run folder is self-contained: everything the program reads is inside it, or is a folder on the machine where it runs
that the run card names. It is made in the user's project, by the skill.

```
<project>/epump_ggH/                  a run folder (the name is the analysis name)
  run.in                              the run card: image, program, arguments, extra binds, SLURM
  epump.in                            ePump's classic input (native format, written by the skill)
  job.txt                             RunAnalysis's actions (native format, written by the skill)
  data/ggHiggsXsec.data               inputs copied in, with short names
  data/ggHiggsXsec.theory
  pdf/  (optional)                    .pds members copied in, when the set is not on HPCC already
```

After the run, the same folder holds the outputs (`epump.out`, `epump_results.root`, `epump_*.tsv`, `outPDFs/`), the
generated `run.sh`, `run.log` and `manifest.json`. Nothing outside the folder is written.

### The run card `run.in`

The same keys as DragonWell's `dragonwell.in`, so one runner serves both:

```
# Run card. Run with:  python3 run_container.py run.in
PROGRAM = RunAnalysis              # program inside the image: RunAnalysis, OptimizePDF, L2FromDta, ...
ARGS    = job.txt                  # its arguments; paths are relative to this folder
SIF     = /mnt/research/CT25NLO/software/ePump_v2.0/src/epump_v2.0.1.sif    # or a Docker tag locally
BIND    = /mnt/research/CT25NLO/pdfs/CT18:/pdf     # optional, repeatable: a folder of this machine, seen
                                                   # inside the image under a short name
SLURM   = False
CPUS    = 1
MEM     = 8G
TIME    = 01:00:00
```

`BIND host:short` mounts a large folder that already lives where the program runs (a PDF set on `/mnt/research`)
without copying it, and gives it a short name inside the image. Both copying into `data/` and binding to a short name
keep ePump's paths under its 80-character limit, so **the symlinks of `inputs/` are no longer needed**.

## The three pieces

```mermaid
flowchart LR
    S["Skill<br/>(epump-run)"] -->|writes from examples| F["Run folder<br/>run.in · epump.in · job.txt · data/"]
    F --> C["Checker<br/>active-epump check"]
    C -->|ok| R["Runner<br/>run_container.py run.in"]
    C -->|errors| S
    R -->|here| L["apptainer / docker"]
    R -->|"active-hpcc run folder"| H["rsync → HPCC → dev node<br/>same runner there → rsync back"]
```

### 1. The skill starts from a template

The skill never writes a run folder from nothing: it starts from a **template**, a complete run folder that is known to
work, and changes only the parameters the user asked for (see [Templates](#templates) below). The model writes
configuration, as it already does for `plot.json`; it never writes numbers that come out of a calculation.

### 2. The checker: `active-epump check <folder>`

ePump's classic `.in` is **positional**: if the dataset count says 3 and two datasets are listed, or two columns are
swapped, ePump may read it without an error and give different numbers. So the run folder is never sent without a
deterministic check, built from code that exists today (`read_classic`, `validate`, `check_lengths`, `actions`):

| Check | Example of a refusal |
| --- | --- |
| The header counts match the lines | `epump.in: N(Data Sets) = 3 but 2 dataset lines` |
| Every value has the right type and range | `PDFtype must be C, L or N, not 'c '` |
| Every dataset has `.data` (when Data? = Y) and `.theory` | `data/ggHiggsXsec.theory not found` |
| Every `.theory` has the number of observables declared | `ggHiggsXsec.theory: 4 observables, epump.in says 1` |
| The PDF set has 2·N+1 members, and the tolerance file when Dyn_Tol = Y | `pdf/CT18.56.pds missing (N = 28 needs 57 members)` |
| Every path is within the 80-character limit | `path longer than ePump's 79-character limit: …` |
| Every action in `job.txt` is known and names a dataset of `epump.in` | `LMSCAN_OBS: dataset 'ggH' is not in epump.in` |
| The run card is complete, and its image exists (or is checked on HPCC) | `SIF not found` |

The checker prints what it understood (*"28 eigenvector pairs, 1 dataset (ggHiggsXsec, 1 observable, with data),
CTEQ .pds set pdf/CT18 (57 members), actions: L2_SENSITIVITY"*), so the user and the skill can see the reading is
right before anything runs. `--dry-run` of the runner calls it too.

The same checker exists for the other programs: `active-optimize check` and `active-l2 check`.

### 3. The runner: `run_container.py`

A single standard-library file, in the spirit of `run_dragonwell.py` and of the same length:

1. Read `run.in` (relative paths start at the folder, as today).
2. Write `run.sh`: the SLURM header when asked, `cd` to the folder, and

   ```sh
   RUNTIME=$(command -v apptainer || command -v singularity)
   $RUNTIME exec --cleanenv \
     --bind "/path/of/epump_ggH:/path/of/epump_ggH" \
     --bind "/mnt/research/CT25NLO/pdfs/CT18:/pdf" \
     --pwd "/path/of/epump_ggH" \
     "epump_v2.0.1.sif" \
     RunAnalysis job.txt
   ```

   (or `docker run … -v … -w …` when `SIF` is a Docker tag).
3. Run it in the terminal, or `sbatch` it.
4. Write `manifest.json`: SHA-256 of every input in the folder, the image and its SHA-256, the command.

It knows nothing about ePump: the same file runs `OptimizePDF`, `L2FromDta` and, later, DragonWell's programs.
Summaries (the chi2 table, the optimization shares) stay in small per-program functions called after the run, as
today's `summarize`.

### Running on HPCC: `active-hpcc run <folder>`

1. `active-epump check <folder>` (stop on errors).
2. `rsync` the folder to `~/active_runs/<project>-<id8>/<folder>/`, with `run_container.py` beside it. The `m/`
   mirror of local absolute paths disappears: everything the run reads is inside the folder or named by `BIND`.
3. `ssh dev-amd20 'cd <that folder> && python3 run_container.py run.in'`.
4. `rsync` back what the run added (outputs, `run.sh`, `run.log`, `manifest.json`), not the inputs.
5. Record in the memory and the work log, as now; `command.txt` says, for HPCC,
   `cd ~/active_runs/<project>-<id8>/epump_ggH && python3 run_container.py run.in`.

Anyone in the group can do step 3 by hand, and `run_container.py` can live in
`/mnt/research/CT25NLO/software/` next to `run_epump_C.py`.

## Templates

A template is a **complete, working run folder** for one task of one program, kept in aCtive. Every run starts as a
copy of one, so what runs is always a known-good setup with a few values changed, never a file written from memory.

```
templates/
  README.md                         the list of templates and what each is for
  epump/
    update/                         ePump update with ggHiggsXsec (the example that exists today)
      TEMPLATE.md                   what it does; which parameters may change, where, and their allowed values
      run.in                        run card (PROGRAM = RunAnalysis, ARGS = job.txt, SIF = ${EPUMP_SIF}, ...)
      epump.in                      classic .in, each column named in comments
      job.txt                       RunAnalysis actions, each one documented in comments
      data/ggHiggsXsec.data, .theory
    alphas/                         update with alpha_s
    optimize/                       OptimizePDF
    l2/                             L2FromDta
  dragonwell/                       when DragonWell is integrated (see CLAUDE.md)
    fit/                            PDFFit_Minuit2: Config.yml, DataList.yml, Parameters.yml, run.in
    chi2scan/                       PDFChi2Scan
    program/                        any other program, filled from DragonWell's catalog (active-dw-programs new)
```

DragonWell's programs other than the fit, the chi2 scan and the error set have no template each: DragonWell
publishes a catalog (`PROGRAMS.json` beside `IMAGES.json` on HPCC: usage, arguments, files read and written, data,
normal exit codes, resources, guide, what to check after). `dragonwell_programs.py` (`active-dw-programs`) finds a
program in it and fills the generic `dragonwell/program` folder from its entry; `check_runfolder.check_catalog_program`
checks such a folder from the entry, `runfolder.kind_of` names its memory kind and `runtimes.finished` reads its exit
codes. The catalog is read over SSH and cached in `$ACTIVE_HOME/dragonwell_programs.json`; on HPCC the checker reads
it there. So a new DragonWell program is an entry and a guide in DragonWell, not code here.

### `TEMPLATE.md`: the contract of a template

Each template says what may change, in a table that the skill follows and the checker enforces:

| Parameter | File and place | Allowed | Default |
| --- | --- | --- | --- |
| Number of eigenvector pairs | `epump.in`, line 2, column 1 | integer, = members of the set (2·N+1) | 28 |
| Datasets | `epump.in`, one line per dataset after `+++ ObservableFile`; count in line 2 column 2 | files in `data/` or a `BIND` | ggHiggsXsec |
| PDF set | `epump.in`, after `+++ PDFname`; files in `pdf/` or a `BIND` | CTEQ `.pds` or LHAPDF | none (observables only) |
| Actions | `job.txt` | `L2_SENSITIVITY`, `LMSCAN_*`, ... | none |
| Image, resources | `run.in` | `SIF`, `SLURM`, `CPUS`, `MEM`, `TIME` | HPCC image, no SLURM |

Everything else stays as in the template. A request the template does not cover (another program, a new ePump option)
is a new template, added and tested by a developer, not improvised in a session.

### Who changes the parameters

- **Code copies.** `active-run new epump/update epump_ggH` copies the template into the project and records which
  template and which aCtive version it came from (in `manifest.json`, and so in the memory and the work log).
- **Named values are changed by code too.** `--set SIF=... --set SLURM=True` edits `run.in`, and for DragonWell the
  YAML keys, because their files name every value: a plain substitution, no template language.
- **Positional and list values are changed by the model**, following `TEMPLATE.md`: the dataset lines of `epump.in`,
  the actions of `job.txt`. These are lists whose length varies, which a substitution cannot express well; the checker
  is what makes this safe.
- **The checker always runs last**: it verifies the content (formats, counts, files, limits). Comparing the folder with
  its template, so that only the parameters of `TEMPLATE.md` may differ, is not implemented yet.

### Why templates and not examples

`examples/` holds the inputs of the user documentation, written to be read. Templates are written to be **copied and
run**: each one runs as it is, and a test checks every template on each release (`active-epump check` on it, and the
runner's `--dry-run`), so a template can never silently stop working. Templates are also what makes DragonWell and
ePump the same kind of thing for the agent: a folder to copy, parameters to change, one runner.

Templates are one run. Several runs chained (the K-factor setup of `experimentsDB/KineticCuts/`, fit variants, L2
sweeps) are **recipes**, planned in `recipes/` ([05](05_related_tools.md)); a recipe would use templates as its steps.

## What stays and what goes

| Today | With run folders |
| --- | --- |
| aCtive's `analysis.in` (`DATASET = …`, `PDF_IN = …`) | Still accepted: `run_epump_C.py` becomes a **front end** that writes a run folder from it and calls the runner, so old inputs keep working and give the same files. Deprecated with a warning, removed no earlier than two MINOR releases later (per the [version policy](10_testing_and_releases.md)) |
| `stage()` symlinks in `OUTPUT_DIR/inputs/` | Gone: copies in `data/` or short `BIND` names |
| Mounting code in three drivers | One runner |
| `hpcc_epump.py` mirrors paths under `m/`, one function per program | One `run <folder>` for every program |
| `run_epump_C.py` shared with ePump 2.0 and HPCC | Unchanged for now; the copies stay identical. Whether it becomes the front end there too is decided later |
| The pure-Python L2 engine | Unchanged: it does not use the image |
| Memory, work log, determinism | Unchanged: the record lists the folder's files with their SHA-256 |

## Risks and how they are covered

| Risk | Cover |
| --- | --- |
| The model writes a wrong positional `.in` | The checker, which refuses or states its reading before any run; the skill must show that reading to the user |
| Results change when the inputs move from `inputs/main/X` to `data/X` | Dataset names appear in ePump's tables (`epump_observables.tsv`, `epump_chi2.tsv`). Test: run the same analysis both ways and compare the tables; either they are byte-identical, or the change of the name column is the only difference and it is noted in the CHANGELOG |
| Copying large `.pds` sets for every run | `BIND` for sets that are already on HPCC; copies only for what exists only on the laptop |
| Two ways to describe an ePump run for a while | The front end writes the run folder, so there is one way to run; the old format is only an input to it |

## Plan

| Step | What | Release |
| --- | --- | --- |
| 1 | `run_container.py`, `active-run new`, `active-epump check`, `templates/epump/update` and `alphas`, tests (checker refusals, every template checked, byte-identical tables against today's driver on `examples/epump_C`) | 1.7.0 |
| 2 | `active-hpcc run <folder>`, the `epump-run` skill writing run folders; `run_epump_C.py` becomes a front end, the old format deprecated | 1.7.0 |
| 3 | The optimization and L2 (container engine) as run folders: `templates/epump/optimize`, `templates/epump/l2` | 1.8.0 |
| 4 | Remove the old `analysis.in` format | ≥ 1.9.0 |
| — | DragonWell: `templates/dragonwell/fit` and `chi2scan` from DragonWell's own examples, a skill that copies them and changes the YAML keys, same runner | Only when decided (see `CLAUDE.md`) |

## Open questions

1. **The run card name and format.** `run.in` with `KEY = VALUE`, as DragonWell (proposed), or another name?
2. **Copy or bind PDF sets** by default when the set is on the laptop only: copy (simple, self-contained) is proposed.
3. **`run_epump_C.py` in ePump 2.0 and on HPCC**: keep it as it is (proposed for now), or make it the front end
   there too?
4. **Templates folder**: `templates/` at the top of aCtive (proposed), beside `examples/`; one subfolder per
   program and task. Which ePump templates first: update and alpha_s (proposed), then optimize and L2.
5. **Where the run folder lives**: in the project, named after the analysis (proposed), with outputs written inside
   it, so one folder is one run; a second run with changes is a new folder.
