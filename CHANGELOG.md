# Changelog

All notable changes to aCtive. Versions are `MAJOR.MINOR.PATCH`, numbered as Python and ROOT do (from 1.6.1 on). MAJOR changes only for a change of era decided on purpose. MINOR is for new scientific capabilities (a new skill, analysis or driver), visible changes of behaviour such as a new default, and breaking changes after a deprecation period: what is replaced keeps working with a warning for at least two MINOR releases (`### Deprecated`, with the version that removes it) and is then removed in a MINOR release (`### Removed`). PATCH is for fixes and small improvements that do not change the defaults (output formats, interactive plots, plot style, more input formats, compatibility). 1.9 is followed by 1.10. Each release is a git tag `vX.Y.Z`; make one with `python3 tools/release.py X.Y.Z`. A beta, `X.Y.ZbN`, goes to testers first (`cteq-active update beta`); its notes stay under Unreleased until the stable release.

## [Unreleased]

### Added
- `active-run check` knows DragonWell's gluon form 1406 (the 406 form with a second low-x pole, from the Fortran fitting code), in DragonWell v1.0.3.e-beta.6 and newer: with an older image it is an error, since an unknown form gives a zero flavor. `docs/dragonwell_parametrizations.md`.
- **Any DragonWell program from DragonWell's catalog, without a new skill (`active-dw-programs`).** DragonWell now describes its programs in `PROGRAMS.json` (usage, arguments, files read and written, data, normal exit codes, resources, guide, what to check after the run), published on HPCC beside `IMAGES.json` with the guides. `active-dw-programs list`, `find <words>`, `show`, `doc` and `new <program> <folder> --args ... --input ...`, which fills the new generic template `dragonwell/program` from the entry. `active-run check` checks such a folder from the entry (the image has the program, input arguments exist, outputs are not overwritten, files it reads), runs are recorded as `dragonwell-<program>`, and `active-runtimes` reads their exit codes. The `dragonwell` skill is now the entry point for every DragonWell program; the fit, the chi2 scan, the scans and the error sets keep their workflows. First program this way: `ConvertCTfitinp` (`Parameters.yml` from a CTEQ Fortran fit input, `.inp` or `.new`). `docs/dragonwell_programs.md`.
- **`EXIT_OK` in `run.in`**: the exit codes of a normal end (default 0). `run.sh` then exits 0, so SLURM marks the job `COMPLETED`; the folders of `active-dw-programs new` take them from the catalog.
- **`hessian-tolerance` and `hessian-rescale` skills** (`active-tolerance`, `active-rescale`, `src/hessian/`, `docs/hessian_tolerance.md`), ported from the `CT25NNLChi2Tolerance` scripts. `active-tolerance measure` gives the delta chi2 of every member of a Hessian set over member 0 and the factor s = sqrt(T^2/delta) that moves it to a common tolerance T^2, from a CTEQ fit folder (`.sum`: Chi2F or Chi2R of the `Last` row; `.dta`: the sum over the data sets) or a table with a `member` column such as DragonWell's `newpdf_dta_chi2.txt`; which column defines the tolerance and the target T^2 are always asked (`--target` has no default; `columns` lists the columns), and `measure` ends with the `active-rescale set` command of the next step, which the agent offers (in a later session it finds the table in the project memory). `plot` draws delta chi2 per pair and the factors. `active-rescale set` writes a new LHAPDF set with members f0 + s (f - f0) (member 0 and members without s unchanged; the confidence level is not revalidated); `symmetry` gives rms(M)/rms(D) per pair and flavor (M = (f+ + f-)/2 - f0, D = (f+ - f-)/2) at one Q, with several subgrids handled (DragonWell's sets); `plot-map` and `plot-profile` draw them. Tables in `%.10e` without timestamps; checked against the original scripts on `ppa21b026ev` and `pq125a_interp` to 5e-11.
- **The `.dta` of every member of a DragonWell error set** (`active-dw-errorset dta`/`dta-check`, template `dragonwell/errorset-dta`): `PDFEVSet` writes no `.dta` per member, so the `dragonwell-errorset` skill now also runs DragonWell's `PDFEVSetOnlydta` (image v1.0.3.e-beta.3 and newer) in its own run folder, from a finished error set or chained to a running one (`AFTER` and one `COPY` per member's `.yml` and `.pds`). `dta-check` counts the `.dta` and `.pds` against the members, reads `newpdf_dta_chi2.txt` (members copied from the central one, members far from `Tolerance`) and gives the `SET_DIR`/`PREFIX` for the `l2-sensitivity` skill. `active-run check` knows the program and refuses an older image. `docs/dragonwell_errorsets.md`.
- `active-run check` accepts `PDFChi2Scan`'s `--no-dta` and says that the scan writes one `.dta` per member (v1.0.3.e-beta.2 and newer).
- **Which DragonWell image runs** (`active-dw-image`, `src/container/dragonwell_images.py`, `docs/dragonwell_images.md`): aCtive reads the group's index of DragonWell images on MSU HPCC (`DragonWell_v1.0.2.e/src/IMAGES.json`, written by DragonWell's `scripts/publish_hpcc.py`: version, channel, date, sha256, changes) instead of a fixed image. `check` says which image is in use and asks (`ASK:`) when a newer one is on HPCC; the user answers with `use <version>`, kept in `~/.active/dragonwell_image.json`. Channel `beta` by default (the newest image of any kind); `channel stable` for stable releases only; a stable release newer than the newest beta is announced (`NOTE:`). `active-run new dragonwell/...` writes the image in use into `run.in` as a concrete path; a scan keeps its base folder's image and asks about a newer one; an error set keeps its fit's image. Without HPCC, the copy read last, then the template's image. The `dragonwell` skill runs `check` before making a run folder and never changes the image without the user's answer.
- **Run times on HPCC** (`active-runtimes`, `src/container/runtimes.py`, `docs/hpcc_runtimes.md`): `active-hpcc fetch <folder>` records the job's SLURM time (`sacct`: elapsed, CPUs, memory, limit, state) with the run's details (fit passes, Hessian iterations, members, free parameters, mc) in `~/.active/runtimes.tsv`; `collect` records jobs fetched before. `show` lists them with the group's reference runs (`src/runtimesDB/hpcc_runtimes.tsv`: three fits of about 7.3 h and one error set of 10.5 h) and averages finished jobs per program; DragonWell's exit code 1:0 counts as finished, `TIMEOUT` does not. `active-run check`, `active-dw-scan prepare`/`submit` and the skills' review before sending show an `Earlier runs of …` line (mean, min, max, hours per pass or per Hessian iteration, suggested `TIME`), with a warning when `TIME` is shorter than the longest earlier run.
- **`dragonwell-lhapdf` skill** and **`active-dw-info`** (`src/container/dragonwell_info.py`): `check` compares the `.info` of an LHAPDF set that DragonWell wrote itself (a fit's `mypdf_bestfit`, an error set's `newpdf`, `p2lFullSet`'s output) with its run folder. DragonWell writes `NumMembers` 59, `MCharm` 1.3, `MBottom` 4.75, `MTop` 172, `OrderQCD` 2 and `ErrorConfLevel` 90 whatever the run used; `check` compares them with the `.dat` files and `Config.yml`, and warns about what the `.info` cannot fix (mc or mb inside the fixed Q grid, Qini other than 1.295). `fix` writes a corrected set from DragonWell's `.dat` files, without converting them. `active-dw-errorset finish` uses it, and the `dragonwell` and `dragonwell-scan` skills check a fit after fetching it. `docs/dragonwell_lhapdf.md`.
- **`pds-to-lhapdf` skill**: a set that exists only as `.pds` tables to LHAPDF with `active-pds2lhapdf`, asking for the run's `Config.yml` when the `.pds` files come from DragonWell.
- **`active-pds2lhapdf`** (`src/epump/pds2lhapdf.py`): a CTEQ `.pds` set (central + eigenvector members) to an LHAPDF set, a Python port of DragonWell's `p2lFullSet`, for users without DragonWell. Its `.dat` files are byte-identical to DragonWell's (checked on the 57 members of CT18up). The `.info` takes `NumMembers`, the quark masses and the QCD order from the set (DragonWell writes 59, 1.3/4.75/172 and 2; `--as-dragonwell` keeps them), `AlphaS_MZ` from the `.pds` header and `AlphaS_Vals` from the `.pds` alpha_s table. It warns when mc or mb falls inside DragonWell's fixed Q grid. `docs/pds_to_lhapdf.md`. The agent no longer writes its own converter and never takes alpha_s from the CTEQ `.txt` files, whose `AlphaS_Vals` are one constant per Q subgrid, so alpha_s(MZ) read 0.0578 (`AGENTS.md`, `l2-sensitivity`). It prints the `ErrorConfLevel` used and where its `.info` differs from DragonWell's, and the agent reports both and warns that a set made by DragonWell always says `NumMembers: 59`. Copied with `l2_dta.py` to `ePump_v2.0/` on MSU HPCC.
- **`dragonwell-errorset` skill** and **`active-dw-errorset`**: the Hessian error set of a DragonWell fit with `PDFEVSet`, in its own run folder made from the fit's (`new --from-fit`: its `Config.yml`, `DataList.yml`, `ForIterate.yml`, image and resources; it says whether the fit converged). For a fit still running, the error set waits for its job and takes its parameters when it starts. `finish` checks the log (members against 2N + 1, Hessian convergence, members copied from the central one, `Delta Chi2` against `Tolerance`), writes `errorset_members.tsv`, and the LHAPDF set with `NumMembers` corrected (DragonWell writes 59). Template `dragonwell/errorset`; `docs/dragonwell_errorsets.md`. A job that ran out of time continues when the folder is sent again.
- Run cards: `AFTER = <SLURM job>` (wait for it to end, `afterany`; ignored when it is no longer queued) and `COPY = <file>` (copied into the folder when the run starts).
- **`docs/dragonwell_parametrizations.md`**: DragonWell's parametrizations (the 28 functional forms of `gfuns.C` in v1.0.3.e-beta.1, by flavor and family: CT18NNLO, CT25prel, CT25 candidates 072, 118, 156, 169, 243, CT25As; their formulas), how `Parameters.yml` chooses them (`IFun`, `ShapeMatch`, `CentralValue`), and DragonWell's example parametrization files with their forms. Linked from the `dragonwell` and `dragonwell-scan` skills and the fit template.
- **`active-dw-param`**: DragonWell parametrizations. `show` lists the form, family and linked parameters of each flavor of a `Parameters.yml`; `examples` lists the group's 17 example files, now copied to `DragonWell_v1.0.2.e/Examples/Parameters/` on MSU HPCC; `take` copies the parametrization of the flavors named (`ShapeMatch`, `CentralValue` and their `Parameter` lines; `dmu` and `dpu` together) from an example or a file the user gives into a run folder, removing parameters left unused and listing every change, so that no value is written by hand.
- `active-run check` checks a DragonWell parametrization: every `ShapeMatch` form exists in `gfuns.C`, every linked parameter id is in the `Parameter` list, `dmu` and `dpu` are a pair, `CentralValue` follows the flavors of `ShapeMatch` with a value for each entry, and a warning names a parameter linked to an `ak` its form does not read; it prints the forms.
- **`dragonwell-scan` skill** (`active-dw-scan`, `src/container/dragonwell_scan.py`): loops of DragonWell runs over the quark masses (`--mc`, `--mb`, `--mt`, lists or `start:stop:step`), `Qini` (`--qini`, or `--qini-below-mc D`) and parametrizations (`--parameters A.yml B.yml`), from DragonWell's `run/scan_masses.py`. `prepare` makes one checked run folder per point from a base run folder (`<scan>/<scan>_<point>/`, Config.yml changed in place, comments kept; `scan.tsv` lists the points) and sends nothing; `submit` sends the points not yet sent with `active-hpcc run` (one SLURM job each) only after a yes at the terminal or `--yes`; `list` shows each point's state; `fetch` copies back the finished ones. `docs/dragonwell.md`.
- **Review before sending.** Before anything is sent to HPCC (`active-hpcc run`, `active-dw-scan submit`), the agent gives the user the full paths of the local folders or files to be sent and sends only after they approve (`AGENTS.md`, the skills that run on HPCC).

### Changed
- **A shorter welcome message.** The logo, the version, the project and the conda environment, then the essentials: how to find the skills (ask in your own words, or `/cteq-active:`), how to update (`cteq-active update`, `update beta`, `update stable`), that aCtive gives the HPCC connection command when a task needs it, and where the documentation is. It no longer lists skills or prints the SSH command.
- The DragonWell templates fall back to `dragonwell_v1.0.3.e-beta.3.sif` (compiled with `-O2`: 10 s per member instead of 16 s; adds `PDFEVSetOnlydta`) when the index of images cannot be read; `docs/mount_dragonwell.md` names it and `IMAGES.json`.
- The DragonWell templates ask SLURM for 70 CPUs (was 64): DragonWell runs its `nDISThread` + `nVBPThread` threads (55 + 15) at the same time, and `active-run check` now warns whenever `CPUS` is below their sum (it warned below 80 %). The fit template's time limit is 48 hours (was 24): a fit stopped at the limit writes no `Fit.out`.
- Before anything is sent to HPCC, `active-run check`, `active-hpcc run` and `active-dw-scan prepare`/`submit` print a `Resources:` line (SLURM CPUs, memory, time limit also in hours or days), in yellow in a terminal, and the agent shows the user a block headed "🟡 Before sending to HPCC" with the folders and these resources before asking to send.
- `active-run check`: a DragonWell parameter whose start is outside `[low, high]` is a warning, no longer an error: `PDFFit_Minuit2` does not apply these limits, and a parameter linked in `ShapeMatch` starts from its `CentralValue`. Twelve of DragonWell's own example files were refused before.
- The DragonWell templates (`dragonwell/fit`, `dragonwell/chi2scan`) and `docs/mount_dragonwell.md` use the image `dragonwell_v1.0.3.e-beta.1.sif` (same folder, `DragonWell_v1.0.2.e/src/`; `dragonwell_v1.0.2.e.sif` stays there).
- **Two HPCC indicators in the status line**: `HPCC connected` (the SSH connection to MSU HPCC is open) and `HPCC software` (that connection can read the group's software folder and the ePump image; red `no HPCC software access` when it cannot). The software check runs in the background at most every 5 minutes and is cached in `~/.active/hpcc_software`; `active-hpcc connect` and `active-hpcc status` refresh it, and `status` prints it. The line shows `(beta)` after a beta's version.
- **HPCC problems are named.** `active-hpcc status` prints a checklist, item by item: the SSH connection, the software folder, the ePump image and the development node, each `ok`, `NO` with what to do (log in; no access to the group's folder, so ask the group; not found; no apptainer on the node) or not checked, and a `Problem:` line with the first failure. A folder the account cannot open is told apart from a missing one. Runs (`active-hpcc run`) check the connection, folder and image first and stop with the same lines; `connect` says which part failed. Without a saved folder the message says that it is not about the SSH connection. The agent tells the user which item failed (`AGENTS.md`, `epump-run`, `dragonwell`).

### Fixed
- The DragonWell scan and parametrization tests use a temporary `ACTIVE_HOME`: they read the index of DragonWell images on HPCC and cached it in the user's `~/.active`.
- `active-dw-errorset finish`: the LHAPDF set's `MCharm`, `MBottom` and `MTop` come from the folder's `Config.yml`. DragonWell writes 1.3, 4.75 and 172 in `newpdf.info` and in every `.pds` header whatever the fit used, because its in-memory CTEQ table keeps `pdsReader`'s default masses. These are labels only; the PDFs are those of the fit's masses. It warns when mc lies inside DragonWell's Q grid. `active-pds2lhapdf` takes mc, mb and mt from a `Config.yml` beside the `.pds` files (or `--config`, `--mc`/`--mb`/`--mt`), and warns that DragonWell's headers always say 1.3, 4.75, 172.
- `active-dw-errorset finish` missed members at distance 0 (copies of the central member) in real logs: DragonWell writes a second line per member without the distance, which replaced the first. `errorset_members.tsv` now has every member's distance.
- `active-hpcc fetch <run folder>` copied the results but then stopped with a JSON error whenever the folder had more than one new file: it read `manifest.json` once per file.
- Docs: SLURM marks every DragonWell job `FAILED` (exit code 1) even when it finished, because its programs end with `return 1`; `finish` judges the error set.
- `l2_dta.py` (the Python `.pds` reader): a PDF at x = 1 raised an error; it now uses, as ePump's and DragonWell's `pdsReader` do, the interpolation constants of the previous call. L2 results do not change.
- Runs could not be copied to HPCC when the work dir was under `/mnt/home/<user>`: that is a symbolic link owned by another user (cvmfs) to `/mnt/ffs24/home/<user>`, and HPCC's rsync refuses to follow it. `active-hpcc connect` now saves the real path (`cd && pwd -P`), and the first HPCC command of a session replaces a saved work dir that is a link by its real path, saying so and updating `hpcc.json`; nothing has to be changed by hand.
- `active-hpcc status` (and the checks before a run) said `NOT FOUND` for the software folder when it was readable: HPCC's login nodes print `WARNING: shell name was not found. Assuming 'bash'.` before any output, and that line was read as the folder's answer (the image then got the folder's). The check's answers are now marked, a missing answer says the check failed (an aCtive problem, not the user's access) instead of `NOT FOUND`, and that warning is dropped from every captured HPCC output (`$HOME`, job ids, `active-dw-param`).


## [1.10.0] - 2026-12-11

### Added
- **Beta releases.** `python3 tools/release.py 1.10.0b1` makes a beta (tag `v1.10.0b1`) for testers, before the stable `1.10.0`; its notes stay under Unreleased. `cteq-active update beta` joins the beta channel (the latest release, beta or stable) and `cteq-active update stable` goes back to stable releases only; the channel is remembered in `~/.active/update_channel`, and the launcher's notice follows it. Users on the stable channel, and versions before 1.10.0, never see betas. The version shows `(beta)` in the launcher and the welcome message. `release.py` works on any branch, for a `release-X.Y` branch that fixes a stable release while a beta is out (`developer/10_testing_and_releases.md`).
- `cteq-active update` works offline for the versions already on the computer: if GitHub cannot be reached, it says so and switches among the local versions (every version downloaded is in the clone's git history, so a switch downloads nothing it already has).
- `docs/tutorials/add_a_skill/`: a short tutorial on adding a skill to aCtive (a reader of the nuisance parameters r(k) of a `.dta` file, the command, the `SKILL.md`, the release), with CT18up's central `.dta` to try it on.

## [1.9.0] - 2026-12-08

### Changed
- **Runs on HPCC go to `~/active_runs`** (ePump, DragonWell, L2, optimizations), beside `~/active_worklog`, instead of `~/ePump/runs`. A saved configuration with the old default moves to the new folder by itself; `active-hpcc fetch` still finds there a SLURM job submitted to `~/ePump/runs` before this version. A work dir chosen with `connect --workdir` is kept. The runs already in `~/ePump/runs` are not moved.

## [1.8.1] - 2026-12-08

### Fixed
- Removed `sets`, a stray symbolic link (to a temporary folder of a test) committed by mistake in 1.8.0.

## [1.8.0] - 2026-12-08

### Changed
- **One folder per analysis.** The agent puts each analysis in its own folder of the project, its input (`.in` or `.json`) with its outputs (`OUTPUT_DIR = results`, `"output": "plots/..."`), instead of the inputs side by side in the project folder (`AGENTS.md`, the skills). `active-examples <example> <folder>/` copies into a new folder.
- `active-plot`: relative paths in `plot.json` (set folders, `output`) start at the file's folder, as in the other drivers; before, at the current folder. Unchanged for a `plot.json` in the folder it is run from.
- `active-hpcc`: the remote folder of an analysis is named after its path in the project (`ggH/analysis.in` -> `ggH_analysis`), so analyses in different folders with files of the same name do not share it. A SLURM job submitted with 1.7.0 from a `.in` in a subfolder is fetched with that version's name: fetch it before updating. It refuses an `OUTPUT_DIR` that holds the `.in` (copying the results back would overwrite it).

## [1.7.0] - 2026-12-08

### Added
- **Run folders and templates** (`active-run`, `src/container/`, `templates/`). A run starts as a copy of a template, a run folder known to work with the program's own input files and a run card `run.in` (program, arguments, image, `BIND`, `ENV`, SLURM); `TEMPLATE.md` says what may change. `active-run new <template> <folder> [--set KEY=VALUE | --set File.yml:Parent.Key=VALUE]`, `active-run check` (ePump's positional `epump.in` and `job.txt`: counts, columns, files, `.pds` members, the 79-character limit, actions; DragonWell's `.yml` files: `ARGS`, PDF input, mounts of `GlobalPath`, datasets, grids, parameter limits), `active-run run` (here, Apptainer or Docker) and `active-hpcc run|fetch <folder>` (HPCC, checked again there with every file). `run_container.py` writes `run.sh` (the exact container command) and `manifest.json` (SHA-256 of the inputs and the image); runs are recorded in the memory and the work log (kinds `epump-run`, `dragonwell-fit`, `dragonwell-chi2scan`). Templates: `epump/update` (ggHiggsXsec, observable only), `epump/pdf-update` and `epump/alphas` (ePump 2.0's CT18Am248 example: 54 datasets, `.pds` update with dynamic tolerance, LM scans, L2, alpha_s update; its data mounted from `EPUMP_EXAMPLES`), `dragonwell/fit`, `dragonwell/chi2scan`. With Docker `epump:2.0`, `epump/alphas` and `epump/pdf-update` give byte-identical tables and updated `.pds` members to `run_epump_C.py` on `ePump2.0/run/ct18/ct18_example.in`, except the dataset name column. Checked on HPCC: `epump/update` gives the same tables as `run_epump_C.py` except the dataset name (`data/ggHiggsXsec` instead of `inputs/main/ggHiggsXsec`); `dragonwell/chi2scan` for member 1 of pq125a gives the group's reference chi2.
- **Mounting the images by hand.** `docs/mount_epump.md` and `docs/mount_dragonwell.md`: how to mount the ePump and DragonWell images by hand on MSU HPCC (binds, `--cleanenv`, an ePump update, a `PDFChi2Scan`, a fit, SLURM scripts), tested on `dev-amd20`; copied as `MOUNT.md` to the shared software folders. ePump 2.0's `example_ePump/` copied to `ePump_v2.0/Examples/` on HPCC.
- **`dragonwell` skill**: DragonWell PDF fits (`PDFFit_Minuit2`) and chi2 scans of LHAPDF set members (`PDFChi2Scan`) on MSU HPCC, from the templates. `docs/dragonwell.md`, `docs/run_folders.md`.
- The `epump-run` skill can start a new analysis from the template `epump/update`; the analysis `.in` keeps working as before.
- `developer/`: how aCtive works, for users who want to trust it and for those who extend it: overview, architecture, hooks, a request step by step, memory and work log, related tools (AiiDA, REANA, Snakemake), why aCtive does not use them yet and where Snakemake would fit, skills, adding a skill, conventions, HPCC and ePump, testing and releases. `docs/development.md` now points there.

- The work log's `command.txt` ends with *to run it again*: the folder and the aCtive command, the same driver without the agent (`python3 <aCtive folder>/src/.../run_*.py <input>`) and, for runs on HPCC, the development node, the run folder and the exact `python3 <driver> <input>` that ran there. Records keep `cwd`; HPCC runs keep `remote_dir` and `remote_command`.
- On HPCC, `/mnt/research/CT25NLO/software/ePump_v2.0/` now also holds `run_optimize_C.py`, `run_l2.py` and `l2_dta.py` next to `run_epump_C.py`, with a README on running each without aCtive.

### Changed
- `active-memory exec` records an aCtive command by its name (`active-plot plot.json`) instead of the path of this installation; its input hash no longer depends on where aCtive is installed.

### Fixed
- `active-replot` used the `python3` on `PATH` instead of the conda environment's, so outside a `cteq-active` session it could not find plotly.

## [1.6.1] - 2026-12-07

### Added
- LaTeX on request: `"latex": true` (`plot-pdfs`, `epump-analysis`, `pdf-correlation`), `LATEX = Y` (`l2-sensitivity`) or `active-replot --latex`. The interactive `.html` keeps the labels as LaTeX and embeds MathJax (offline too); the static figures are typeset by LaTeX (`text.usetex`) when `latex`, `dvipng` and `gs` are installed, and otherwise use mathtext with a warning. `environment.yml` adds the optional package `mathjax` (3.x); `active-check-env` reports it.

### Changed
- The x axis of every figure is hybrid by default: log below x = 0.1 and linear above, each half of the axis, on one seamless axis, in matplotlib and plotly and in every panel (`figstyle.XScale`). Choose `log` or `linear` with `xscale` (`plot-pdfs`, `epump-analysis`), `X_SCALE` (`l2-sensitivity`) or `x.scale` (`pdf-correlation`); `x_split` moves the split. The old `xlog` of `plot-pdfs` still works. The interactive figures show the real x on hover, and the figure data describes the axis (`"x_axis"`), so `active-replot` rebuilds it.
- The x grids follow the axis: `plot-pdfs` and `pdf-correlation` put half of the points on each side of the split, and `l2-sensitivity` has `X_GRID = hybrid xmin xmax n`, its new default. The L2 and correlation numbers at a given x do not change; the grids have more points at large x.
- The interactive L2 and `epump-analysis` figures are built from their figure data, like `active-replot`.
- Math in labels (`$\cos\phi$`, `$\bar{u}$`, `$x_1$`) is drawn in Computer Modern, LaTeX's font, by matplotlib's mathtext (`figstyle.mpl_style`); no LaTeX installation is needed.

### Fixed
- Interactive figures showed math labels as raw `$...$` text (plotly needs MathJax, which the offline `.html` does not include). The labels are now translated to plotly's HTML (`cos φ`, `ū`, `x<sub>1</sub>`; `figstyle.plotly_text`), in every interactive figure and in `active-replot`.

## [1.6.0] - 2026-12-07

### Added
- Correlation between PDF flavors (skill `pdf-correlation`, command `active-pdf-corr`, driver `src/plot/run_pdf_correlation.py`): cos phi between f_a(x1, Q1) and f_b(x2, Q2) over the eigenvector directions of a Hessian set (LHAPDF `hessian`/`symmhessian`, or CTEQ `.pds`), as color maps with contours in the (x1, x2) plane, a `.tsv` table and a printed table at x = 0.001, 0.01, 0.1, 0.5. Agrees with LHAPDF's `PDFSet::correlation` to 10 decimals; replica sets are refused. Documented in `docs/pdf_correlation.md`.
- Figure data: map panels (`"kind": "map"`, `figstyle.map_panel`), also rebuilt by `active-replot`.

### Changed
- The figure data is written in a `figure_data/` subfolder of the figure's folder (`plots/figure_data/fig.data.json`), apart from the figures. `active-replot` writes the `.html` beside the figure and still reads files written beside it by 1.5.x; the work log finds both.

## [1.5.2] - 2026-12-07

### Added
- L2 sensitivity: `FLAVORS` also accepts names (`g`, `u`, `dbar`, `uv`, `Rs`, ...); a numeric 21 (LHAPDF's gluon, ePump's Rs) is flagged with a warning.
- `docs/parton_numbering.md`: the parton codes of LHAPDF, ePump and the CTEQ `.pds` tables, where aCtive uses each, and their validation; a test compares a `.pds` set with LHAPDF flavor by flavor.

### Changed
- README shortened to an overview with the skills, a short installation for Linux and macOS and links; the details moved to `docs/` (`installation.md`, `epump_run.md`, `epump_analysis.md`, `figures.md`, `memory_and_worklog.md`, `development.md`).

## [1.5.1] - 2026-12-07

### Added
- Work log: every recorded execution gets a readable folder in `<project>/active_worklog/` (runcard, the `.in` that ran on HPCC, `command.txt`, `run.log`, `record.json`, `manifest.json`, small results; `index.tsv` lists them), written by `memory.record_run` (`src/core/worklog.py`). Runs on MSU HPCC are also logged in `~/active_worklog/<project>-<id>/` there, with an index. Repeated executions are logged too. The protection hook refuses to delete, move or edit a work log. Tested on MSU HPCC with an ePump update and an optimization.
- Figure data: every figure is written with `<figure>.data.json`, its panels and curves with bands (schema `active-figure-data/1` in `figstyle.py`), for analysis or plotly. `active-replot` rebuilds a figure as an interactive `.html` from it. The file never overwrites one that is not figure data (for example a configuration with the same name).

### Changed
- README: explicit installation steps for Linux and for macOS (git, Miniforge, Claude Code, aCtive with the alias in `~/.bashrc` or `~/.zshrc`, check), local ePump on each (Apptainer/Docker; Docker emulation on Apple Silicon), and the package table now lists plotly and pyyaml.

## [1.5.0] - 2026-12-07

### Added
- Eigenvector optimization with ePump's C++ `OptimizePDF` (skill `epump-optimize`, command `active-optimize`, driver `src/epump/run_optimize_C.py`, example `examples/epump_optimize.in`): rotates the eigenvectors of a CTEQ `.pds` set so that the first ones carry the PDF uncertainty of chosen observables (only their `.theory` files are needed). It writes the optimized members and the tables `epump_optimize_eigenvalues.tsv`, `epump_optimize_fractions.tsv` and `epump_optimize_residuals.tsv`, read from ePump's output with a fixed format. Runs locally or on MSU HPCC (`active-hpcc run` recognizes the input by its `OBSERVABLE` lines), and is recorded in the memory (`active-memory find-same` works for it). It is a separate, self-contained driver: `run_epump_C.py` is unchanged. `docs/epump_optimization.md` documents it and explains why the other C++ programs of the image are not used (`l2pFullSet` is broken in the image, `WriteFiles` has fixed paths, `UpdatePDF` and `DrawSinglePDF` duplicate existing tools).
  Tested on MSU HPCC with the group's `epump_v2.0.1.sif`: the same tables and `.pds` members as a local run of the same image.
- Protection of the agent folder and of the shared CT25NLO software: a PreToolUse hook (`.claude/hooks/protect_agent.py`) refuses, in a user session, Write/Edit on files of the agent folder and shell commands that would delete, move or change them (`rm`, `mv`, `sed -i`, `find -delete`, `git reset`/`clean`/..., `cp`/`rsync` into it, redirections, also after `cd` into it). The group's software on HPCC, `/mnt/research/CT25NLO/software`, is protected the same way in every session, including commands sent with `ssh` or `bash -c`; only a development session may copy a file into it (`run_epump_C.py`), and none may delete there. `ACTIVE_PROTECTED` adds folders. Reading, copying out, `active-hpcc` and `cteq-active update` still work; development sessions may edit the agent folder. `AGENTS.md` states both rules (also for Codex, which does not run the hook).

## [1.4.1] - 2026-12-07

### Changed
- `cteq-active --install-alias` adds `alias cteq-active=<agent folder>/cteq-active` to `~/.bashrc` (or `~/.zshrc` with zsh, or a file given after it), with the absolute path of the folder it was run from; `--install-linux` does the same, always in `~/.bashrc`. The alias is kept in a marked block, so running it again (for example after moving the folder) replaces it. `--install` mentions it when `~/.local/bin` is not on the PATH.

## [1.4.0] - 2026-12-04

### Added
- Experiments database (`src/experimentsDB/`, `active-exp`): one YAML file per measurement (`experiments/E<ID>.yml`, found from the CTEQ ID, with name, tags and cuts as numbers) and one per fit or variant (`fits/`). A fit (CT25NNLO: 48 data sets with npt, chi2, S_E and theory settings; the CT18 family CT18NNLO, CT18ANNLO, CT18XNNLO and CT18ZNNLO, with 40 data sets and chi2 per member, through a data catalog `CT18family`) has the details once; each variant (CT25pd, CT25FlatP) just lists its experiment IDs. `active-exp table <fit or variant>` prints the experiments with the same columns every time (md, text, csv, tsv or json; `--out` writes a file and records it in the project memory), filtered by type, tag, collaboration and energy. `active-exp ids ... --in-dta F.dta` gives the data set numbers of a group for `DATASETS` in an L2 input, keeps only those present in the `.dta`, and reports the ones the database does not know. `show` details one experiment with its cuts. New skill `experiments`, which also explains how to run L2 for a group of data (jets, DIS, charge asymmetries) separately. `pyyaml` is added to `environment.yml` and the environment check.

## [1.3.1] - 2026-12-03

### Added
- Figures in several formats (`formats`: png, pdf, svg, …) and interactive plotly `.html` figures (`interactive`), for `plot-pdfs`, the L2 figures (`FORMATS`, `INTERACTIVE`) and `epump-analysis`. They are made by the shared `src/plot/figstyle.py`. `plotly` is added to `environment.yml`.
- Scientific figure style: ticks on all four borders, pointing in, with minor ticks, and powers of ten on log axes.
- `plot-pdfs` plots sets that are still CTEQ `.pds` tables (fit output, no LHAPDF `.info`), given as `{"pds": folder, "prefix": ..., "error_cl": 90}`. They are read with ePump's interpolation (`src/epump/l2_dta.py`) and can be compared with LHAPDF sets, ratios included. Their bands use LHAPDF's asymmetric Hessian formula, which agrees with `uncertainty()` of LHAPDF to 10⁻¹¹ on CT18NNLO. The confidence level of the eigenvectors is given by `error_cl`, default 90 (CTEQ).

## [1.3.0] - 2026-12-03

### Added
- Codex support: `cteq-active --codex` starts the Codex CLI in the project folder. It uses the same logo, conda and project steps as for Claude, and passes the agent's rules, start-up steps and skills, listed by `SKILL.md` path, as `developer_instructions` for that session only. Nothing is installed and `~/.codex/config.toml` is untouched. Codex plugin manifest (`.codex-plugin/plugin.json`) and local marketplace (`.agents/plugins/marketplace.json`) for an optional permanent install. Checked with `codex debug prompt-input`.
- `release.py` also sets the version in the Codex manifest.

## [1.2.0] - 2026-12-03

### Added
- `cteq-active` launcher: starts aCtive in the current folder (the user's project) with `claude --plugin-dir <agent>`, so the agent's code stays in its own folder (e.g. `~/agents/aCtive`) and nothing is installed in Claude Code. It prints the logo, checks the conda environment, offers to make the folder an aCtive project, and sets the status line. `cteq-active --install` puts it on the PATH. It replaces `./active`.
- Plugin layout (`.claude-plugin/plugin.json`, `hooks/hooks.json`, icon): skills appear as `/cteq-active:<skill>`. Because a plugin cannot load `CLAUDE.md`, the welcome hook gives Claude the rules in `AGENTS.md`. Passes `claude plugin validate`.
- `bin/` commands for every tool (`active-memory`, `active-epump`, `active-hpcc`, `active-l2`, `active-epump-plot`, `active-plot`, `active-check-env`, `active-examples`). They work from any folder and pick the `cteq-active` Python when a tool needs LHAPDF or Matplotlib.
- `cteq-active update` (`tools/update.py`, also `active-update` and the `/cteq-active:update` skill) updates the agent to the latest release tag. It shows the CHANGELOG sections first. `--check` only reports, `vX.Y.Z` goes to a specific version or back, and `--main` follows development. It refuses with local changes, and touches the conda environment only with `--update-env` or a yes at the terminal. On start, `cteq-active` tells you when a newer release exists; it checks at most once a day with a 5 s timeout.
- Per-project memory in `<project>/.active/memory`, with a stable project id in `.active/project.json`, plus a per-user registry of projects in `~/.active/projects.json`. New commands: `active-memory init-project`, `where`, `projects`, and `--all-projects` for `search`, `query`, `last` and `find-same`, which show only the projects with matches. Nothing is recorded outside a project. Projects are refused in the home and agent folders.

### Changed
- The user name moves to `~/.active/config.json`, and the HPCC settings to `~/.active/hpcc.json` (migrated from the agent folder). On HPCC, runs go to `~/ePump/runs/<project>-<id>/`.
- `AGENTS.md` is rewritten for the project/agent split. It had a duplicated block from an earlier edit.
- `.DS_Store` files are removed from git and ignored.

## [1.1.0] - 2026-12-03

### Added
- `epump-run` skill: runs the C++ ePump 2.0 update (observables, chi2, updated PDFs, alpha_s, LM scans, L2) in its Apptainer image on MSU HPCC.
- `src/epump/run_epump_C.py`: deterministic driver that reads an analysis `.in` file (`examples/epump_C.in` documents every key) and writes byte-identical result tables.
- `src/epump/hpcc_epump.py`: connects to HPCC (`connect`), runs an analysis there from this computer (`run`), and collects the results of SLURM jobs (`fetch`).
- `active` launcher: prints the colored logo (`src/assets/logo.ans`, half blocks made from `src/assets/logo.png` by `tools/make_logo.py`) and the version, then starts Claude Code or Codex.
- Status line with the name, the version and the HPCC connection state.
- The welcome message shows a small monochrome block logo (`src/assets/logo_welcome.txt`, `tools/make_logo.py --mono`) and the version. At session start, the agent asks for the HPCC connection and the folder with the ePump image (`/mnt/research/CT25NLO`).
- README header with the full logo (`src/assets/active_full_logo.svg`, and `src/assets/active_full_logo_dark.svg` for GitHub's dark theme).
- Versioning: `VERSION`, this changelog, `tools/release.py`, and tests that keep them consistent.
- Conda environment `cteq-active` defined in `environment.yml`. `tools/check_env.py` (or `./active --check-env`) checks that it exists and that its packages import. `./active` offers to create or update it and starts the agent inside it. The welcome message shows its state.
- Local memory (`src/core/memory.py`, folder `memory/`, never committed). It keeps one JSON record per execution and note, signed with the user's name (`memory.py init --user`). A SQLite index with trigram full-text search supports `search`, `query` for numbers by dataset and quantity, `find-same` for earlier runs of the same analysis, `last`, `show` and `rebuild`. `share` and `export` prepare records for a future shared knowledge base.
- ePump runs are recorded automatically: local runs by `run_epump_C.py`, HPCC runs by `hpcc_epump.py`. Plot drivers are recorded through `memory.py exec`. The agent asks for the user name at the first session and checks the memory before repeating an analysis.
- `l2-sensitivity` skill and `src/epump/run_l2.py`: L2 sensitivity of every data set of a Hessian fit from the fitting code's `.dta` and `.pds` files. It has two engines with byte-identical tables. The container engine runs ePump's C++ `L2FromDta`, which needs ePump image revision 2.0.1. The Python engine (`src/epump/l2_dta.py`) is a line-by-line port of ePump's `dtaReader`, `pdsReader` and `EVsets::CalcL2Sensitivity`. Outputs: `dta_l2.tsv`, `dta_chi2.tsv`, `l2_summary.tsv`, figures. Runs are recorded in the local memory.
- `hpcc_epump.py run` accepts L2 inputs: it uploads the `.dta`/`.pds` files and runs the C++ engine on HPCC. `connect` picks the newest image revision when there are several.
- `docs/l2_sensitivity.md`: the formula, the three ways to compute L2 (from `.dta`, with ePump's own chi2, from supplied chi2), their requirements, the flavor codes and the validation.

### Changed
- The project is renamed from CTEQ-AInalysis to **aCtive** (Agent for Common Tasks, Inference & Visual Evaluation).
- `src/` is organized by topic: `epump/` (drivers built on ePump), `plot/` (plots not based on ePump), `core/` (the local memory) and `assets/` (logos). `src/README.md` describes the layout and the conventions for new drivers. Run drivers as `python3 src/<folder>/<driver>.py`.

### Fixed
- Flavor codes in `examples/epump_C.in`: in ePump, 21 is Rs = (s+sbar)/(ubar+dbar), not the gluon (0).

## [1.0.0]

First release, published as CTEQ-AInalysis v1.0.0: the `plot-pdfs` and `epump-analysis` skills.
