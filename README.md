<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="src/assets/active_full_logo_dark.svg">
    <img src="src/assets/active_full_logo.svg" alt="aCtive — Agent for Common Tasks, Inference &amp; Visual Evaluation" width="720">
  </picture>
</p>

# aCtive

**aCtive** (Agent for Common Tasks, Inference & Visual Evaluation) is an agent for Claude Code and Codex for CTEQ PDF work: LHAPDF and `.pds` plots, ePump on MSU HPCC, L2 sensitivity, and a memory per project. Its authors are Elser Lopez, Claude, and Codex. The current version is in [`VERSION`](VERSION), and [`CHANGELOG.md`](CHANGELOG.md) describes each release. Versions 1.0.x were published as CTEQ-AInalysis.

The agent prepares inputs and runs deterministic drivers: every number it reports comes from their output tables.

## Skills

| Skill | What you can ask for | Details |
| --- | --- | --- |
| `plot-pdfs` | Compare LHAPDF or `.pds` sets at a chosen scale, with uncertainty bands and ratios | [figures](docs/figures.md) |
| `epump-run` | Run the C++ ePump update (observables, chi2, PDFs, alpha_s) in its container, on MSU HPCC or locally | [epump_run](docs/epump_run.md) |
| `dragonwell` | Run DragonWell on MSU HPCC: a PDF fit, or the chi2 per dataset of every member of an LHAPDF set | [dragonwell](docs/dragonwell.md) |
| `dragonwell-scan` | Loops of DragonWell runs over quark masses, Qini or parametrizations, one run folder and SLURM job per point | [dragonwell](docs/dragonwell.md#scans-over-masses-qini-and-parametrizations-dragonwell-scan) |
| `dragonwell-lhapdf` | Check and correct the `.info` of a set DragonWell wrote (NumMembers, masses, QCD order, CL) | [dragonwell_lhapdf](docs/dragonwell_lhapdf.md) |
| `pds-to-lhapdf` | A set that exists only as `.pds` tables to an LHAPDF set (`active-pds2lhapdf`) | [pds_to_lhapdf](docs/pds_to_lhapdf.md) |
| `dragonwell-errorset` | The Hessian error set of a DragonWell fit (`PDFEVSet`), chained to the fit or after it, checked, as an LHAPDF set | [dragonwell_errorsets](docs/dragonwell_errorsets.md) |
| `epump-optimize` | Rotate the eigenvectors of a `.pds` set so the first ones carry the PDF uncertainty of chosen observables | [epump_optimization](docs/epump_optimization.md) |
| `l2-sensitivity` | L2 sensitivities of the fitted data sets from a Hessian set's `.dta`/`.pds` files | [l2_sensitivity](docs/l2_sensitivity.md) |
| `epump-analysis` | Correlation cosine or L2 versus x from PDF members and observable values you already have | [epump_analysis](docs/epump_analysis.md) |
| `pdf-correlation` | Correlation between two PDF flavors, or two x regions, of a Hessian set: maps in the (x1, x2) plane | [pdf_correlation](docs/pdf_correlation.md) |
| `hessian-tolerance` | Delta chi2 of every member of a Hessian set over the central fit, and the factors s that move each member to a common tolerance (e.g. delta chi2 = 10) | [hessian_tolerance](docs/hessian_tolerance.md) |
| `hessian-rescale` | A Hessian LHAPDF set rescaled to a common tolerance, and the symmetry of its eigenvector pairs (maps and x profiles) | [hessian_tolerance](docs/hessian_tolerance.md#3-symmetry-of-the-pairs) |
| `experiments` | The experiments used in a fit (CT25NNLO and variants, the CT18 family): table, one experiment, groups | [experimentsDB](src/experimentsDB/README.md) |

In a session they appear as `/cteq-active:<skill>`, and Claude also uses them by itself when a request matches.

## Install

You need [Claude Code](https://code.claude.com) (or the Codex CLI), git, Python 3, and conda for the plots ([Miniforge](https://conda-forge.org/download/)). Clone the agent into a folder you do not work in, such as `~/agents/`.

**Linux** (bash):

```sh
mkdir -p ~/agents && cd ~/agents
git clone https://github.com/eladolfos/aCtive.git
aCtive/cteq-active --install-linux        # alias in ~/.bashrc
source ~/.bashrc
conda env create -f aCtive/environment.yml   # or later: cteq-active offers it at the first start
```

**macOS** (zsh):

```sh
mkdir -p ~/agents && cd ~/agents
git clone https://github.com/eladolfos/aCtive.git
aCtive/cteq-active --install-alias        # alias in ~/.zshrc
source ~/.zshrc
conda env create -f aCtive/environment.yml
```

[`docs/installation.md`](docs/installation.md) has the step-by-step instructions for each system (git, Miniforge, Claude Code), running ePump locally (Apptainer, Docker), Codex, updating, uninstalling and the conda environment.

## Use

```sh
cd ~/projects/my_analysis
cteq-active                  # Claude Code with aCtive in this folder;  cteq-active --codex  for Codex
cteq-active update           # update to the latest release
```

The first time, `cteq-active` offers to make the folder an aCtive project. Inputs, results and figures stay in the project folder, one folder per analysis; the agent folder is never written to:

```
my_project/
  data/                      shared inputs (tables, PDF sets)
  ggH_update/                analysis.in (OUTPUT_DIR = results), results/
  l2_jets/                   l2.in, results/ (tables and figures)
  gluon_ct18_ct25/           plot.json, plots/
  chi2_pq125a/               a run folder from a template (run.in, the program's files, results)
  active_worklog/            what ran, how to run it again (written by aCtive)
```

## Documentation

| Topic | Document |
| --- | --- |
| Installing, updating, conda environment, Codex | [`docs/installation.md`](docs/installation.md) |
| Running ePump (HPCC, local container, SLURM) | [`docs/epump_run.md`](docs/epump_run.md) |
| Run folders and templates (`active-run`): ePump, DragonWell | [`docs/run_folders.md`](docs/run_folders.md) |
| DragonWell: fits, chi2 scans, and loops over masses or parametrizations; the parametrizations it can fit; error sets | [`docs/dragonwell.md`](docs/dragonwell.md), [`docs/dragonwell_parametrizations.md`](docs/dragonwell_parametrizations.md), [`docs/dragonwell_errorsets.md`](docs/dragonwell_errorsets.md) |
| The images by hand on HPCC (mount the `.sif`, terminal commands): ePump, DragonWell | [`docs/mount_epump.md`](docs/mount_epump.md), [`docs/mount_dragonwell.md`](docs/mount_dragonwell.md) |
| Eigenvector optimization | [`docs/epump_optimization.md`](docs/epump_optimization.md) |
| Run times on MSU HPCC (`active-runtimes`, averages shown before sending) | [`docs/hpcc_runtimes.md`](docs/hpcc_runtimes.md) |
| Which DragonWell image runs; newer images on HPCC (`active-dw-image`) | [`docs/dragonwell_images.md`](docs/dragonwell_images.md) |
| Any DragonWell program from its catalog, e.g. `ConvertCTfitinp` (`active-dw-programs`) | [`docs/dragonwell_programs.md`](docs/dragonwell_programs.md) |
| L2 sensitivity: methods and validation | [`docs/l2_sensitivity.md`](docs/l2_sensitivity.md) |
| `.pds` set to LHAPDF (`active-pds2lhapdf`, port of DragonWell's `p2lFullSet`) | [`docs/pds_to_lhapdf.md`](docs/pds_to_lhapdf.md) |
| Correlation and L2 plots from matched inputs | [`docs/epump_analysis.md`](docs/epump_analysis.md) |
| Correlation between PDF flavors (maps) | [`docs/pdf_correlation.md`](docs/pdf_correlation.md) |
| Figures: formats, interactive plots, `.data.json`, `.pds` sets | [`docs/figures.md`](docs/figures.md) |
| Parton numbering: LHAPDF, ePump and `.pds` | [`docs/parton_numbering.md`](docs/parton_numbering.md) |
| Memory per project and work log (`active_worklog`) | [`docs/memory_and_worklog.md`](docs/memory_and_worklog.md) |
| Experiments database | [`src/experimentsDB/README.md`](src/experimentsDB/README.md) |
| How aCtive works: architecture, hooks, memory, adding skills, releases | [`developer/`](developer/README.md) |
