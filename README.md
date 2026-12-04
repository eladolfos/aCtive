<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="src/assets/active_full_logo_dark.svg">
    <img src="src/assets/active_full_logo.svg" alt="aCtive — Agent for Common Tasks, Inference &amp; Visual Evaluation" width="720">
  </picture>
</p>

# aCtive

**aCtive** (Agent for Common Tasks, Inference & Visual Evaluation) is an agent for Claude Code and Codex. Its authors are Elser Lopez, Claude, and Codex. The current version is in [`VERSION`](VERSION), and [`CHANGELOG.md`](CHANGELOG.md) describes each release. Versions 1.0.x were published as CTEQ-AInalysis.

| Available skill | What you can ask for |
| --- | --- |
| `plot-pdfs` | Compare LHAPDF sets at a chosen scale, including uncertainty bands and ratios. |
| `epump-analysis` | Plot a correlation cosine or L2 sensitivity from matched eigenvector inputs. |
| `epump-run` | Run the C++ ePump update (observables, chi2, PDFs, alpha_s) in its container, locally or on MSU HPCC. |
| `l2-sensitivity` | Compute L2 sensitivities of the fitted data sets from a Hessian set's `.dta`/`.pds` files (C++ on HPCC or pure Python). |

Start the agent with `./active` from this folder. Use `./active --codex` for Codex, or pass extra arguments to `claude`, as in `./active --resume`. The launcher prints the colored logo and the version in your terminal, then starts Claude Code in this folder with the classic renderer, so the logo stays visible above the conversation. To type just `active` from anywhere, run `ln -s "$PWD/active" ~/.local/bin/active` once; the folder must be on your `PATH`. When the session starts, Claude Code shows the welcome message: a small block logo, the version, the skills and the HPCC connection steps. This message appears however Claude Code is started, without `./active`. Claude Code shows it without colors, so its logo is monochrome. The status line at the bottom shows `aCtive vX.Y.Z` and whether the SSH connection to HPCC is open. For Codex, first run `sh setup-skill-discovery.sh` from the project root to register the skills and welcome hook. The message appears when you start or resume a session with project hooks enabled.

The agent prepares inputs and runs deterministic Python drivers. The ePump driver uses supplied member values and requires external chi-squared inputs for L2.

## Combine with an existing tutorial agent

### Ask Claude Code to install from a repository link

Open Claude Code in the `PDFPlot` folder where you completed the tutorial and paste this prompt.

```text
Add aCtive from https://github.com/eladolfos/aCtive to this PDFPlot project.
Download it into a temporary directory, inspect combine-tutorial.py,
and run it with my current PDFPlot folder as the target.

Preserve my plotting skill, PDF sets, configurations, and local edits.
If a file conflicts, show me the conflict before changing it.

Update my existing welcome message to list plot-pdfs and epump-analysis.
Include the aCtive version, its authors, and the basic PDF plotting
tutorial link. Keep the rest of my welcome content.

Verify that both skills are discoverable and that the ePump driver starts.
Show me how to invoke each skill from this folder.
```

### Run the installer yourself

If you built a `PDFPlot` agent using the [basic PDF plotting tutorial](https://github.com/eladolfos/Agentic_PDF_Plot_Tutorial), run this command from the aCtive directory. Replace the path with the folder containing your agent’s `.claude/skills/plot-pdfs/SKILL.md`.

```sh
python3 combine-tutorial.py "/path/to/PDFPlot"
```

Reopen your PDFPlot project in Claude Code or Codex. Its existing plotting workflow and the new `epump-analysis` skill are available together. The installer adds the ePump drivers and input guide, registers the skills for Codex, and flags conflicting files before installation.

## Project layout

Python drivers and calculations live in `src/`, grouped by topic: `src/epump/`, `src/plot/`, `src/core/` and `src/assets/`. See [`src/README.md`](src/README.md). Place unpacked LHAPDF sets in `pdfsets/` as shown in `pdfsets/README.txt`. Agent procedures live in `.claude/skills/`, example inputs in `examples/`, numerical tests in `tests/`, maintenance scripts in `tools/`, and the local memory in `memory/` (not in git). The welcome hook is `.claude/hooks/welcome.py`, and the status line is `.claude/statusline.sh`. Run commands from the project root.

## Local memory

aCtive keeps a local record of every execution and analysis in `memory/`. The folder is ignored by git, so nothing in it is uploaded to GitHub. Each record carries the name of the user who made it. Set the name once with `python3 src/core/memory.py init --user "Your Name"`; the agent asks for it at the first session.

| Path | Content |
| --- | --- |
| `memory/runs/YYYY/MM/<id>.json` | One execution per file, written once. It holds the inputs and outputs with SHA-256 checksums, where it ran, the status, the duration, and the numbers read from the result tables (chi2, theory, PDF errors, alpha-s). |
| `memory/notes/YYYY/MM/<id>.json` | Analyses and interpretations, linked to runs, with tags. |
| `memory/index.sqlite` | SQLite index for fast searches. It is built from the JSON files and can be deleted and rebuilt with `python3 src/core/memory.py rebuild`. |

ePump runs are recorded automatically: local runs by `src/epump/run_epump_C.py`, HPCC runs by `src/epump/hpcc_epump.py` (SLURM jobs at `fetch`). Failed runs are recorded too. The plotting skills run their drivers through `python3 src/core/memory.py exec ... -- <command>`. Common commands:

```sh
python3 src/core/memory.py last                                   # most recent runs and notes
python3 src/core/memory.py find-same examples/epump_C.in          # was this analysis already run?
python3 src/core/memory.py query --dataset ggHiggsXsec --quantity new_chi2
python3 src/core/memory.py search "higgs"                         # full text, any part of a word
python3 src/core/memory.py note "text" --runs <id> --tags a,b
python3 src/core/memory.py show <id>
```

`find-same` compares what is computed, not where: the settings, actions and checksums of the inputs. A change of `SIF`, `OUTPUT_DIR` or SLURM resources still counts as the same analysis.

Records are private. `python3 src/core/memory.py share <id>` marks one as shareable, and `python3 src/core/memory.py export --out file.jsonl` writes only shareable records, without local absolute paths or host names. That file is meant for a future shared knowledge base.

## Versions

`VERSION` holds the current version, `MAJOR.MINOR.PATCH`. `CHANGELOG.md` lists the changes in each release, and git tags `vX.Y.Z` mark the releases.

- Increase MAJOR for changes that break existing inputs (`.in` or JSON formats, skill names).
- Increase MINOR for new features.
- Increase PATCH for fixes.

The welcome message reads the version from `VERSION`, so it is written in only one place. To make a release:

1. Describe the changes under `## [Unreleased]` in `CHANGELOG.md`.
2. Run `python3 tools/release.py X.Y.Z`.

The script checks the version, runs the tests, updates `VERSION` and `CHANGELOG.md`, and creates the commit and the `vX.Y.Z` tag. Publish them with `git push && git push origin vX.Y.Z`.

The logos are generated from `src/assets/logo.png` with half-block characters (▀ ▄ █), the same method as the DragonWell logo. After changing the PNG, run `python3 tools/make_logo.py` for the colored `src/assets/logo.ans` (40 columns, used by `./active`) and `python3 tools/make_logo.py --mono` for the monochrome `src/assets/logo_welcome.txt` (20 columns, used by the welcome message). Both need Pillow. `--width N` changes the size.

## Setup and examples

### Conda environment

aCtive runs in a conda environment named `cteq-active`, defined in [`environment.yml`](environment.yml):

| Package | Version | Use |
| --- | --- | --- |
| python | 3.11 | |
| lhapdf | latest on conda-forge | PDF sets |
| numpy, matplotlib | latest on conda-forge | plots |
| pillow | latest on conda-forge | regenerating the logo, optional |

Create it once from this folder:

```sh
conda env create -f environment.yml
conda activate cteq-active
```

After a new aCtive version, bring it up to date with `conda env update -f environment.yml --prune`. If you do not have conda, install [Miniforge](https://conda-forge.org/download/).

The environment is checked every time aCtive starts:

- `./active` runs the check. It offers to create the environment if it is missing, or to update it if packages are missing. It then starts the agent inside the environment, so you do not need `conda activate`.
- The welcome message shows the state of the environment: `OK`, `INCOMPLETE`, `MISSING` or `NO CONDA`. The agent repeats the fix in its first message.
- To check by hand, run `./active --check-env` or `python3 tools/check_env.py`. The check uses only the standard library, so it works before the environment exists. It reads the environment name and packages from `environment.yml`, so adding a package there is enough.

PDF plots need the environment. ePump on HPCC and the local memory need only Python 3.

### Open the agent

Start with `./active`, or open this directory in Claude Code. `CLAUDE.md` loads the shared agent instructions, and `.claude/skills/` supplies the PDF and ePump procedures. For a PDF comparison, provide set locations and ask the agent to make a plot; it creates a configuration and runs `python src/plot/run_plot.py plot.json` as in the tutorial.

For the ePump examples, from this directory:

```sh
python -m unittest discover -s tests
python src/epump/run_epump_plot.py examples/correlation.json
python src/epump/run_epump_plot.py examples/l2.json
```

The examples contain invented values only; their plots are not scientific results. The driver saves images relative to the JSON file. It uses Matplotlib's noninteractive backend.

## Run the C++ ePump (container)

`src/epump/run_epump_C.py` runs the real ePump 2.0 update, not a reimplementation, inside its container. It reads one analysis `.in` file; `examples/epump_C.in` documents every key. The driver uses only the Python standard library and runs on the host. It validates the inputs, writes the classic ePump input, a job file and `run_epump.sh` in `OUTPUT_DIR`, and runs `RunAnalysis` in the container:

The image is on MSU HPCC at `/mnt/research/CT25NLO/ePump_v2.0/src/epump_v2.0.sif`; the CT25NLO group can read it. `src/epump/hpcc_epump.py` runs the analysis there from this computer. It copies the `.in` file and its inputs to `~/ePump/runs/<name>/` on HPCC, runs the driver on a development node and copies `OUTPUT_DIR` back:

```sh
# once per session; log in yourself (password/two-factor or SSH key)
ssh -o ControlMaster=auto -o 'ControlPath=~/.ssh/cm-%r@%h:%p' -o ControlPersist=8h -fN hpcc.msu.edu
python src/epump/hpcc_epump.py connect --folder /mnt/research/CT25NLO     # finds the image, saves .epump_hpcc.json
python src/epump/hpcc_epump.py run examples/epump_C.in --dry-run
python src/epump/hpcc_epump.py run examples/epump_C.in
```

With `SLURM = True` in the `.in` file, the job is submitted with `sbatch`. Collect its results with `python src/epump/hpcc_epump.py fetch examples/epump_C.in` when it ends. The agent asks for the HPCC connection and the image folder at the start of each session.

You can also run without HPCC. Set `export EPUMP_SIF=/path/to/epump_v2.0.sif`, or `export EPUMP_SIF=epump:2.0` for a local Docker image, then run `python src/epump/run_epump_C.py examples/epump_C.in`. Build the image from the ePump 2.0 repository with `bash container/build_sif.sh`.

The outputs in `OUTPUT_DIR` are:

- `epump_chi2.tsv`, with the old and new chi-squared per dataset.
- `epump_observables.tsv`, with the old and new theory and PDF error per point.
- `epump_alphas.tsv`, for alpha-s updates.
- `epump_results.root` and `epump.out`.
- Updated PDFs in `outPDFs/`.
- `manifest.json`, with checksums of every input and of the image.

The same `.in` file and inputs always give byte-identical tables. The example uses ePump's ggHiggsXsec pseudo-measurement, which is not a physics result.

## L2 sensitivity from `.dta` files

`src/epump/run_l2.py` computes the L2 sensitivity of every data set of a Hessian fit from the fitting code's `PREFIX.NN.dta` (chi2 per data set) and `PREFIX.NN.pds` (PDFs) files. It has two engines that give byte-identical tables: ePump's C++ code in the container (`ENGINE = container`, image revision 2.0.1 or later) and a pure-Python port (`ENGINE = python`) for when HPCC or Docker is not available.

```sh
export L2_SET_DIR=~/Documents/CT18up
python3 src/epump/run_l2.py examples/l2_dta.in            # locally (engine from the .in)
python3 src/epump/hpcc_epump.py run examples/l2_dta.in    # on MSU HPCC, C++ engine
```

[`docs/l2_sensitivity.md`](docs/l2_sensitivity.md) explains the formula, the three ways to compute L2 in aCtive (from `.dta`, with ePump's own chi2, from supplied chi2), what each needs, the flavor codes and the validation.

## Prepare inputs

Provide a CSV with `x,member_0,member_1,member_2,...` columns and increasing x in (0, 1]. Each row contains the same PDF flavor at the same Q for the central member and all eigenvector members. Give the observable values in `observable_members` in the JSON in exactly the same member order, with the central value first and members 1/2, 3/4, etc. forming eigenvector pairs. Use total dataset chi-squared values for L2, evaluated for the same fit, eigenvectors and tolerance as the PDF members. Correlation can use any corresponding observable. Set `quantity` to `correlation` or `l2`, and set `pdf_csv`, `output`, and an informative `title` (including flavor, Q, and dataset). Paths are relative to the JSON file.

For each pair, the code uses delta = (member 2 − member 1)/2, as in `EVsets::CalcL2Sensitivity` in ePump. Correlation is the dot product of PDF and observable deltas divided by both norms. Signed L2 is the dot product divided by the PDF norm; it is in the supplied total chi-squared convention, with no per-point or confidence-level rescaling. A vanishing PDF norm is undefined; a vanishing observable norm makes correlation undefined but L2 zero. Undefined points appear as gaps. Replica, symmetric-Hessian, mismatched eigenvector, and alpha-s variations are not supported. Verify provenance and member ordering before interpreting results.
