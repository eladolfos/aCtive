# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

This folder is the **development** home of aCtive, the Agent for Common Tasks, Inference & Visual Evaluation. aCtive is a Claude Code/Codex agent for CTEQ PDF work: LHAPDF and `.pds` plots, ePump updates on MSU HPCC, L2 sensitivity, and a per-project memory.

There are two audiences, kept apart:

- **`AGENTS.md`** holds the rules aCtive follows when it serves a user in *their* project. The welcome hook passes it to Claude, because a plugin cannot load `CLAUDE.md`.
- **This file** is for working *on* aCtive. When a session opens here, the welcome hook detects the agent folder and reports development mode. Do not run the user start-up steps from `AGENTS.md`: asking for HPCC, creating `.active/` projects and so on. Never create an `.active/` project inside this folder.

The user usually writes in Spanish; answer in Spanish. Code, comments, docs, commit messages and the CHANGELOG are in English.

## Layout

The full table is in `developer/01_architecture.md` and `src/README.md`. `developer/` explains how aCtive works (architecture, hooks, memory, skills, adding a skill, related tools such as AiiDA and REANA, releases); keep it in step when the structure changes.

- `cteq-active` is the launcher. It starts `claude --plugin-dir <this folder>` in the user's project folder; `--codex` does the same for Codex, `update` updates aCtive, `--install` links the launcher into `~/.local/bin`, and `--install-alias` (or `--install-linux`, always `~/.bashrc`) writes an alias with the folder's absolute path to the shell start-up file instead.
- `.claude-plugin/plugin.json` is the Claude Code plugin manifest; `hooks/hooks.json` holds the hooks: `.claude/hooks/welcome.py` (welcome, SessionStart) and `.claude/hooks/protect_agent.py` (PreToolUse: in a user session, refuses edits, deletions and moves of files of the agent folder, and in every session deletions, moves and in-place edits of the shared HPCC software `/mnt/research/CT25NLO/software`, also inside `ssh` commands; a development session here may edit the agent folder and copy files into the shared software, e.g. `run_epump_C.py`, but not delete there. `ACTIVE_PROTECTED` adds folders). `.codex-plugin/` and `.agents/plugins/` are the Codex manifests.
- `.claude/skills/<skill>/SKILL.md` are the skills. For users they appear as `/cteq-active:<skill>`.
- `bin/active-*` are the commands, one per user-facing tool (`_common.sh` finds the agent folder and the `cteq-active` Python).
- `templates/<program>/<task>/` are run folders known to work (`epump/update`, `dragonwell/fit`, `dragonwell/chi2scan`, `dragonwell/errorset`, `dragonwell/errorset-dta`): the program's own input files, the run card `run.in`, and `TEMPLATE.md` (what may change). `active-run new` copies one; the tests check every template.
- `src/` is grouped by topic:
  - `epump/`: drivers built on ePump (`run_epump_C.py` for updates, `run_optimize_C.py` for the eigenvector optimization, `hpcc_epump.py`, `run_l2.py`, `l2_dta.py`, the Python port of ePump's `.dta`/`.pds` readers, and `pds2lhapdf.py`, `.pds` → LHAPDF, a port of DragonWell's `p2lFullSet`). One driver per C++ program: a new ePump capability gets its own self-contained driver instead of new modes in `run_epump_C.py`, which is shared with other repositories.
  - `plot/`: `pdfplot.py`, `run_pdf_correlation.py` (flavor–flavor correlation maps), `replot.py`, plus `figstyle.py` with the shared figure style, formats, plotly output and the figure data.
  - `container/`: `run_container.py` (runs a program of a container image on a run folder: mounts, `run.sh`, `manifest.json`, SLURM), `check_runfolder.py` (checks ePump's classic `.in`/`job.txt` and DragonWell's `.yml` before a run), both standard library and uploaded alone to HPCC; `runfolder.py` (`active-run`: templates, `new`, `check`, `run`, the memory record); `dragonwell_scan.py` (`active-dw-scan`: scans over masses, Qini or parametrizations, one run folder per point, sent only after the user approves); `dragonwell_param.py` (`active-dw-param`: shows the forms of a `Parameters.yml` and takes some flavors' parametrization from another file, e.g. the group's examples on HPCC); `dragonwell_errorset.py` (`active-dw-errorset`: the error-set run folder of a fit, chained to it with the run card's `AFTER`/`COPY`, `finish`, which checks the log and corrects the LHAPDF set, and `dta`/`dta-check`, the `.dta` of every member with `PDFEVSetOnlydta`, which `PDFEVSet` does not write); `runtimes.py` (`active-runtimes`: SLURM's times of earlier runs, recorded by `active-hpcc fetch` in `~/.active/runtimes.tsv`, plus the reference runs in `src/runtimesDB/`; their averages are printed before sending); `dragonwell_info.py` (`active-dw-info`: checks and corrects the `.info` of a set DragonWell wrote: NumMembers, masses, QCD order, CL); `dragonwell_images.py` (`active-dw-image`: the DragonWell image new run folders get, from `IMAGES.json` on HPCC, written by DragonWell's `scripts/publish_hpcc.py`; beta channel by default, a newer image only after the user says yes). `dragonwell_programs.py` (`active-dw-programs`: DragonWell's catalog of programs, `PROGRAMS.json` beside `IMAGES.json` on HPCC, published by DragonWell's `scripts/publish_hpcc.py`: `list`, `find`, `show`, `doc`, and `new`, a run folder of the generic template `dragonwell/program` filled from a program's entry; `check_runfolder.py` checks such a folder from the entry, and `EXIT_OK` in `run.in` takes its normal exit codes. A new DragonWell program is an entry and a guide in DragonWell, not a new skill here). `hpcc_epump.py` runs a folder on HPCC. Design: `developer/11_design_container_runs.md`.
  - `hessian/`: `hessian_tolerance.py` (`active-tolerance`: delta chi2 of every member of a Hessian set over member 0, from `.sum`/`.dta` per member or a table with a `member` column such as DragonWell's `newpdf_dta_chi2.txt`, and the factors s = sqrt(T^2/delta); the column is always the user's choice) and `hessian_rescale.py` (`active-rescale`: the LHAPDF set rescaled to a common tolerance, f0 + s (f - f0), and the symmetry of each pair, M = (f+ + f-)/2 - f0 against D = (f+ - f-)/2), ported from the `CT25NNLChi2Tolerance` scripts; skills `hessian-tolerance` and `hessian-rescale`, `docs/hessian_tolerance.md`.
  - `core/`: `memory.py`, `worklog.py` (the readable `active_worklog/` folders, written by `memory.record_run` for every execution; `hpcc_epump.py` copies them to `~/active_worklog/` on HPCC), and `expdb.py` (queries the experiments database; needs PyYAML).
  - `experimentsDB/`: data. `experiments/E<ID>.yml` (a measurement, found from its CTEQ ID), `fits/<SET>.yml` (a fit with the details, or a variant that only lists IDs and has a `parent`; a catalog with `member: false` holds the details of a family whose members use different data, as CT18) and `tags.yml` are the database; `KineticCuts/` is the K-factor setup, to become `recipes/kfactor/` later. See its `README.md`.
  - `runtimesDB/`: data, the group's reference run times on HPCC (`hpcc_runtimes.tsv`).
  - `assets/`: logos.
- `tools/` holds `check_env.py` (conda env), `update.py` (self-update), `release.py` (releases) and `make_logo.py`.
- `docs/` holds the user documentation; `README.md` is a short overview that links to it. `docs/l2_sensitivity.md` documents the L2 methods; `docs/epump_optimization.md` the optimization, and which C++ programs of the ePump image are not used and why; `docs/parton_numbering.md` the LHAPDF/ePump/`.pds` parton codes.

## Commands

```sh
python3 -m unittest discover -s tests                         # quick; tests needing lhapdf/matplotlib/plotly skip
P=$(python3 tools/check_env.py --prefix)
L2_SET_DIR=~/Documents/pdf_sets/CT18up $P/bin/python -m unittest discover -s tests   # full suite (cteq-active env)
$P/bin/python -m unittest tests.test_memory                   # one test module
claude plugin validate .                                      # plugin manifest/skills (ICON/LICENSE warnings are expected)
python3 tools/release.py X.Y.Z --co-author "Claude ... <noreply@anthropic.com>"   # runs tests, bumps VERSION + both manifests, commits, tags
git push origin main && git push origin vX.Y.Z                # gh is authenticated; push the tag too
python3 tools/make_logo.py && python3 tools/make_logo.py --mono   # after changing src/assets/logo.png
```

To try the launcher, use a temporary project folder outside this one, and put a fake `claude` or `codex` script first on `PATH` that prints its arguments and environment. A real interactive session cannot be started from here, because the folder trust dialog cannot be answered for the user. `codex debug prompt-input` shows what Codex would receive without calling a model.

## Conventions

- **The agent never computes science by hand.** Drivers are deterministic: same inputs give byte-identical tables, written with `%.10e`, in a fixed order, with no timestamps in results. Report numbers from their output tables.
- **Python.** Core tools use only the standard library: memory, launcher helpers, `check_env`, `update`, HPCC and the L2 Python engine. Plotting needs the conda env `cteq-active` (`environment.yml`: lhapdf, numpy, matplotlib, plotly, pillow, pyyaml; `expdb.py` needs the last one).
- **New drivers.**
  - Put the driver in the `src/` folder of what it is built on and add a `bin/active-*` wrapper.
  - Write outputs in the user's project folder, never in the agent folder.
  - Record runs through `core/memory.py`, directly or with `active-memory exec`. Outside a project nothing is recorded, and a failure to record must never change a result.
- **Imports.** No packages or relative imports: a driver adds sibling `src/` folders to `sys.path` from its own location. `run_l2.py` and `l2_dta.py` are uploaded alone to HPCC; there, `figstyle` and `memory` are imported only lazily or optionally.
- **Shared files.** `src/epump/run_epump_C.py` must stay byte-identical to `~/Documents/ePump2.0/run/run_epump_C.py` and to the copy in `/mnt/research/CT25NLO/software/ePump_v2.0/` on HPCC. Copy it to both after any change. `run_optimize_C.py`, `run_l2.py`, `l2_dta.py` and `pds2lhapdf.py` also have copies there (not in ePump2.0), so the group can run them without aCtive; copy them after any change too, and keep that folder's `README.md` in step. `docs/mount_epump.md` and `docs/mount_dragonwell.md` are copied as `MOUNT.md` to `ePump_v2.0/` and `DragonWell_v1.0.2.e/` there (how to mount the images by hand); copy them after any change.
- **Figures.** Every figure goes through `src/plot/figstyle.py` and is written with `figure_data/<figure>.data.json` (`figstyle.save_data`; `active-replot` rebuilds it in plotly): ticks on all four borders pointing in, minor ticks, powers of ten on log axes, the x axis hybrid by default (`figstyle.XScale`: log below 0.1, linear above; `log`/`linear` on request), math in Computer Modern through mathtext (`figstyle.mpl_style()` before making a figure) and translated to HTML for plotly (`figstyle.plotly_text`); with `latex` on request, `text.usetex` only when a TeX installation is found and MathJax embedded in the `.html` (`figstyle.plotly_latex`, `save_html(..., latex=True)`), `formats` (png/pdf/svg/…) and `interactive` (self-contained plotly `.html`).
- **ePump numbering.** Flavor codes follow ePump: 0 is the gluon, 1 d, 2 u, and 21 is Rs, not the gluon. Hessian members are ordered central, 1+, 1-, 2+, 2-, …. Hessian bands use LHAPDF's asymmetric formula; a `.pds` set needs `error_cl`, 90 by default (CTEQ).

## Testing safety

- Tests and experiments must set `ACTIVE_HOME` to a temporary folder and, for memory, `ACTIVE_MEMORY_DIR`. Never write to the user's `~/.active`: this happened once.
- Never run `conda` against the real `cteq-active` environment from a test. `update.py` changes it only with `--update-env` or a yes at the terminal. Installing a new dependency there is done on purpose, with the user informed.
- Test `update.py` against a local bare "upstream" clone, never against GitHub tags.

## Versions and releases

- **Policy**, written in `developer/10_testing_and_releases.md` and the `CHANGELOG.md` header:
  - As Python and ROOT: MAJOR stays for years; 1.9 is followed by 1.10.
  - MAJOR: only a change of era the user decides on (a redesign of all inputs or of the agent). Never raise it by rule.
  - MINOR: a new scientific capability (skill, analysis, driver), a visible change of behaviour (a new default), or a breaking change after its deprecation period.
  - PATCH: fixes and small improvements that keep the defaults (formats, interactivity, style, more input formats, CLI compatibility).
  - Deprecation: what is replaced keeps working with a warning naming its replacement for at least two MINOR releases (`### Deprecated` in the CHANGELOG, with the removal version), then is removed in a MINOR (`### Removed`). A renamed skill stays as an alias.
  - Betas: `X.Y.ZbN` (`release.py 1.10.0b1`) for testers (`cteq-active update beta`); the stable `X.Y.Z` follows when they approve it, and its number comes from the largest change of the cycle. A beta keeps the notes under `[Unreleased]`. A fix for a stable release while a beta is out goes on a `release-X.Y` branch from its tag.
- Put changes under `## [Unreleased]` in `CHANGELOG.md`.
- Commit, release and push **only when the user asks**. Release with `tools/release.py`.
- Never move a tag that is already published. Users get releases through `cteq-active update`, which reads the tags on GitHub (`eladolfos/aCtive`).

## Outside this repository

- **ePump 2.0** lives in `~/Documents/ePump2.0`. It is **not a git repo**.
  - `container/build_sif.sh` (with `IMAGE_VERSION`) builds the linux/amd64 image from Dragonwell's prebuilt ROOT and LHAPDF.
  - `util/RunAnalysis.C` and `util/L2FromDta.C` are the C++ drivers aCtive calls.
  - The images are on HPCC in `/mnt/research/CT25NLO/software/ePump_v2.0/src/`, revisions 2.0 and 2.0.1. Apptainer works only on dev nodes such as `dev-amd20`. `/mnt/research` is a symlink, so searches need `find -H`.
- **DragonWell** runs through templates only (`dragonwell/fit`, `dragonwell/chi2scan`, `dragonwell/errorset`, `dragonwell/errorset-dta`, the `dragonwell` skill; error sets with `dragonwell-errorset`; loops over them with `dragonwell-scan`, from `~/Documents/Dragonwellv1.0.2.e/run/scan_masses.py`), with the group's installation on HPCC, `/mnt/research/CT25NLO/software/DragonWell_v1.0.2.e/` (image, data, grids, `pq125a`). The image recipe is in `~/Documents/Dragonwellv1.0.2.e/` (git, `eladolfos/dragonwell`; `scripts/publish_hpcc.py` copies a new image to HPCC and adds it to `IMAGES.json`). Other DragonWell programs (`ConvertCTfitinp`, `p2lFullSet`, …) run from DragonWell's catalog (`PROGRAMS.json` in that repo, checked by its `scripts/check_programs.py`; `active-dw-programs`): add a program there, with its doc, not a template or skill here.
- **A local-model (Ollama) mode** was built and removed (2026-12-04). Ask before reintroducing either.
