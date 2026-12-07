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
| `epump-optimize` | Rotate the eigenvectors of a CTEQ `.pds` set so that the first ones carry the PDF uncertainty of chosen observables (ePump's C++ optimization), locally or on MSU HPCC. |
| `l2-sensitivity` | Compute L2 sensitivities of the fitted data sets from a Hessian set's `.dta`/`.pds` files (C++ on HPCC or pure Python). |
| `experiments` | List the experiments used in a fit (CT25NNLO, CT25pd, CT25FlatP, and the CT18 family) in a fixed-structure table, show one experiment (collaboration, energy, npt, chi2, paper, cuts), and pick the data sets of a group (jets, DIS, charge asymmetries) for an L2 study. |

## Quick start: use aCtive in any project folder

aCtive's code lives in its own folder, and you work in your project folders.

**Requirements:** [Claude Code](https://code.claude.com) (or the Codex CLI), git, Python 3, and conda for the PDF plots ([Miniforge](https://conda-forge.org/download/) works). The agent goes wherever you clone it; there is no fixed location. We recommend a folder for agents that you never work in, such as `~/agents/`. The steps for Linux and macOS follow; they differ only in how the tools are installed and in the shell (bash on Linux, zsh on macOS).

### Install on Linux

1. **git and Python 3.** Most distributions have them. Otherwise: `sudo apt install git python3` (Debian, Ubuntu) or `sudo dnf install git python3` (Fedora, RHEL, Rocky).
2. **conda (Miniforge),** if you do not have conda yet:
   ```sh
   curl -L -O "https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-$(uname)-$(uname -m).sh"
   bash Miniforge3-$(uname)-$(uname -m).sh          # accept the licence; let it initialize your shell
   ```
   Open a new terminal afterwards.
3. **Claude Code:** `curl -fsSL https://claude.ai/install.sh | bash`, then run `claude` once to log in (see [the documentation](https://code.claude.com) for other methods).
4. **aCtive:**
   ```sh
   mkdir -p ~/agents && cd ~/agents
   git clone https://github.com/eladolfos/aCtive.git     # the agent: ~/agents/aCtive
   aCtive/cteq-active --install-linux                    # alias cteq-active=~/agents/aCtive/cteq-active in ~/.bashrc
   source ~/.bashrc
   conda env create -f aCtive/environment.yml            # optional now: cteq-active offers it later
   ```
   On a cluster where the login shell reads `~/.bash_profile` and not `~/.bashrc`, use `aCtive/cteq-active --install-alias ~/.bash_profile` instead.
5. **Check:** `cteq-active --check-env` must print `Environment: [OK]`.

To run ePump on your own Linux machine instead of MSU HPCC, Apptainer (`apptainer exec` of the `.sif` image) or Docker is needed; on HPCC nothing else is installed.

### Install on macOS

Tested on Apple Silicon (arm64); Intel Macs work the same way.

1. **git and Python 3:** `xcode-select --install` installs Apple's command line tools, which include both.
2. **conda (Miniforge),** if you do not have conda yet. The same installer as on Linux picks the macOS version by itself:
   ```sh
   curl -L -O "https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-$(uname)-$(uname -m).sh"
   bash Miniforge3-$(uname)-$(uname -m).sh
   ```
   With Homebrew, `brew install --cask miniforge` also works. Open a new terminal afterwards. All the packages of the environment, LHAPDF included, have native Apple Silicon builds on conda-forge.
3. **Claude Code:** `curl -fsSL https://claude.ai/install.sh | bash`, then run `claude` once to log in.
4. **aCtive.** macOS uses zsh, so the alias goes to `~/.zshrc`:
   ```sh
   mkdir -p ~/agents && cd ~/agents
   git clone https://github.com/eladolfos/aCtive.git     # the agent: ~/agents/aCtive
   aCtive/cteq-active --install-alias                    # alias in ~/.zshrc (zsh is the macOS default)
   source ~/.zshrc
   conda env create -f aCtive/environment.yml            # optional now: cteq-active offers it later
   ```
5. **Check:** `cteq-active --check-env` must print `Environment: [OK]`.

To run ePump locally on a Mac instead of MSU HPCC, install Docker Desktop and set `export EPUMP_SIF=epump:2.0.1` (a Docker tag of the ePump image). The image is built for Linux x86-64; on Apple Silicon Docker runs it under emulation, which aCtive requests by itself (`--platform linux/amd64`).

### Other ways to put `cteq-active` on your PATH

`aCtive/cteq-active --install` creates a symbolic link instead, `~/.local/bin/cteq-active` → `~/agents/aCtive/cteq-active`; nothing is copied. It needs `~/.local/bin` on your `PATH` (often already the case on Linux, not on macOS); if it is not, the command tells you, and you add `export PATH="$HOME/.local/bin:$PATH"` to `~/.bashrc` (Linux) or `~/.zshrc` (macOS). The alias of `--install-alias` (and `--install-linux`, which always uses `~/.bashrc`) holds the absolute path of the folder it was run from, between `# >>> aCtive` and `# <<< aCtive` marker lines: running it again, for example after moving the agent folder, replaces it instead of adding another. `--install-alias FILE` writes to FILE.

Where everything goes:

| What | Where |
| --- | --- |
| Agent (code, skills, examples) | The folder you cloned, e.g. `~/agents/aCtive`. It is never written to while you work. Update it with `git pull` |
| The `cteq-active` command | An alias in `~/.bashrc` (Linux) or `~/.zshrc` (macOS) to the agent's launcher, or `~/.local/bin/cteq-active` with `--install` |
| Your settings: name, HPCC connection, registry of projects | `~/.active/` |
| Each project's memory | `<project>/.active/`, created when `cteq-active` asks |
| Conda environment | `cteq-active`, in your conda installation |

**Update.** aCtive updates itself to published releases, the git tags `vX.Y.Z`:

```sh
cteq-active update --check      # is there a newer release?
cteq-active update              # show what changes (CHANGELOG) and update to the latest release
cteq-active update v1.1.0       # a specific release; also to go back
```

When a newer release exists, `cteq-active` says so on start. It asks GitHub at most once a day, with a 5 s timeout, and never prompts for a password. Inside Claude, `/cteq-active:update` does the same.

The update refuses if the agent folder has local changes. Your data is never there: projects keep theirs in `<project>/.active` and settings live in `~/.active`. If `environment.yml` changed, the update offers the `conda env update` command, or runs it with `--update-env`. It never changes the environment on its own. Start a new session after updating so Claude loads the new skills. `cteq-active update --main` follows the development version instead of releases.

To uninstall, remove the alias block (the lines between `# >>> aCtive` and `# <<< aCtive` in `~/.bashrc` or `~/.zshrc`) or the link (`rm ~/.local/bin/cteq-active`), and the agent folder (`rm -rf ~/agents/aCtive`). Optionally also remove `~/.active` and the environment (`conda env remove -n cteq-active`). Projects keep their `.active/` folders until you delete them.

Then, in any project folder:

```sh
cd ~/projects/my_analysis
cteq-active
```

`cteq-active` does the following:

1. Prints the colored logo and the version.
2. Checks the conda environment `cteq-active`. It offers to create the environment if it is missing.
3. Asks whether to make the folder an aCtive project. This creates `.active/`, where the project's memory lives.
4. Starts Claude Code **in that folder** with aCtive loaded as a plugin for this session only (`claude --plugin-dir <agent folder>`).

The skills are then available as `/cteq-active:plot-pdfs`, `/cteq-active:epump-run`, `/cteq-active:epump-optimize`, `/cteq-active:l2-sensitivity` and `/cteq-active:epump-analysis`. Claude also uses them by itself when a request matches. The tools are available as the `active-*` commands; `active-examples` copies an example input into the project. Inputs, results and figures stay in the project folder, and the agent folder is never written to. Without `cteq-active`, a plain `claude` session has no trace of aCtive. Update aCtive with `git pull` in its folder. Extra arguments go to `claude`, as in `cteq-active --resume`.

When the session starts, Claude Code shows the welcome message: a small block logo, the version, the project, the conda environment, the skills and the HPCC connection steps. The status line at the bottom shows the version, the project and whether the SSH connection to HPCC is open. Opening Claude Code in the agent folder itself starts development mode: the project settings in `.claude/` are used, without the plugin. **Codex.** `cteq-active --codex` does the same with the Codex CLI. It shows the welcome in the terminal and starts Codex in the project folder. The rules, the start-up steps and the skills, listed by the path of each `SKILL.md`, go in as `developer_instructions` for that session only. Nothing is installed and `~/.codex/config.toml` is not changed. Ask for a skill by name. A permanent Codex install also works, with the skills shown as `cteq-active:<skill>`: `codex plugin marketplace add ~/agents/aCtive` and then `codex plugin add cteq-active@cteq-active`. It has two drawbacks. Codex copies the whole agent folder, about 300 MB with `pdfsets/`, into its plugin cache. And outside `cteq-active --codex` the `active-*` commands and the rules in `AGENTS.md` are not loaded. Prefer `cteq-active --codex`.

The agent prepares inputs and runs deterministic drivers. Every number it reports comes from their output tables.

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

## Agent layout

| Path | Content |
| --- | --- |
| `cteq-active` | The launcher |
| `.claude-plugin/plugin.json` | The Claude Code plugin manifest (name `cteq-active`) |
| `.codex-plugin/plugin.json`, `.agents/plugins/marketplace.json` | The Codex plugin manifest and local marketplace (`cteq-active --codex` needs neither) |
| `bin/` | The `active-*` commands |
| `src/` | Python drivers and calculations, grouped by topic in `src/epump/`, `src/plot/`, `src/core/` and `src/assets/` (see [`src/README.md`](src/README.md)) |
| `.claude/skills/` | Skills |
| `hooks/hooks.json` and `.claude/hooks/welcome.py` | The welcome hook, which also gives Claude the rules in `AGENTS.md` |
| `.claude/statusline.sh` | The status line |
| `examples/` | Example inputs |
| `tests/` | Tests |
| `tools/` | Maintenance scripts |
| `pdfsets/` | LHAPDF sets bundled for the examples (see `pdfsets/README.txt`) |

## Local memory

aCtive keeps a record of every execution and analysis **per project**, so projects never mix. A small registry per user lists the projects, so you can find where earlier results are. None of this is in the agent folder or on GitHub. Each record carries the name of the user who made it. Set the name once with `active-memory init --user "Your Name"`; the agent asks for it at the first session.

| Path | Content |
| --- | --- |
| `<project>/.active/project.json` | Stable id and name of the project, created by `cteq-active` (after asking) or `active-memory init-project`. A subfolder belongs to the project that contains it. Moving or renaming the folder keeps the id |
| `<project>/.active/memory/runs/YYYY/MM/<id>.json` | One execution per file, written once. It holds the inputs and outputs with SHA-256 checksums, where it ran, the status, the duration, and the numbers read from the result tables (chi2, theory, PDF errors, alpha-s, L2) |
| `<project>/.active/memory/notes/YYYY/MM/<id>.json` | Analyses and interpretations, linked to runs, with tags |
| `<project>/.active/memory/index.sqlite` | SQLite index for fast searches. It is built from the JSON files (`active-memory rebuild`) and ignored by `.active/.gitignore`. Whether the rest of `.active/` goes into the project's git is your choice |
| `~/.active/config.json` | Your name |
| `~/.active/hpcc.json` | The HPCC connection: host and image folder |
| `~/.active/projects.json` | The registry of projects where aCtive ran: path, number of runs and notes, last activity. Only summaries; the results stay in each project |

### Work log (`active_worklog`)

Besides the memory, every recorded execution gets a readable folder, so you (or your advisor) can see what ran without any tool:

```
<project>/active_worklog/                    and, for runs on MSU HPCC, also ~/active_worklog/<project>-<id>/ there
  index.tsv                                  one line per execution: date, run id, kind, analysis, status, where, folder
  2026-12-07_174338_epump-optimize_opt/
    runcard/opt.in                           the .in or configuration as you wrote it
    runcard_hpcc.in                          the .in that ran on HPCC (paths and image there)
    command.txt                              what ran, where, with which image (and its SHA-256), status, duration
    run.log                                  the run's log and console output
    record.json                              the full memory record: inputs and outputs with checksums
    manifest.json                            the driver's manifest
    results/                                 small results: tables (.tsv) and figure data (.data.json)
```

Every execution is logged, also a repeated one whose results are identical to a recorded run (the memory keeps one record; the work log points to it). Heavy files (`.pds`, `.root`, figures) stay in the run's output folder. The hook refuses to delete, move or edit a work log.

Outside a project, nothing is recorded, and the agent asks before creating one. aCtive refuses to create a project in your home folder or in the agent folder. On HPCC, each project also has its own folder: `~/ePump/runs/<project>-<id>/`.

ePump and L2 runs are recorded automatically, including failed runs; HPCC SLURM jobs are recorded at `fetch`. The plotting skills run their tools through `active-memory exec ... -- <command>`. Common commands:

```sh
active-memory where                                  # agent, user settings, project and memory folders
active-memory projects                               # every aCtive project: folder, runs, notes, last use
active-memory search "higgs" --all-projects          # which project has it, and where
active-memory last                                   # most recent runs and notes of this project
active-memory find-same examples/epump_C.in          # was this analysis already run?
active-memory query --dataset ggHiggsXsec --quantity new_chi2
active-memory search "higgs"                         # full text, any part of a word
active-memory note "text" --runs <id> --tags a,b
active-memory show <id>
```

`find-same` compares what is computed, not where: the settings, actions and checksums of the inputs. A change of `SIF`, `OUTPUT_DIR` or SLURM resources still counts as the same analysis.

Records are private. `active-memory share <id>` marks one as shareable, and `active-memory export --out file.jsonl` writes only shareable records, without local absolute paths or host names. That file is meant for a future shared knowledge base.

## Versions

`VERSION` holds the current version, `MAJOR.MINOR.PATCH`. `CHANGELOG.md` lists the changes in each release, and git tags `vX.Y.Z` mark the releases.

- Increase **MAJOR** for changes that break existing inputs: `.in` or JSON formats, skill names.
- Increase **MINOR** for new scientific capabilities, such as a new skill, a new kind of analysis or a new driver.
- Increase **PATCH** for improvements to existing capabilities and for fixes. This includes output formats, interactive plots, plot style, reading more input formats in an existing skill, compatibility with another CLI, and documentation.

The welcome message reads the version from `VERSION`, so it is written in only one place. To make a release:

1. Describe the changes under `## [Unreleased]` in `CHANGELOG.md`.
2. Run `python3 tools/release.py X.Y.Z`.

The script checks the version, runs the tests, updates `VERSION` and `CHANGELOG.md`, and creates the commit and the `vX.Y.Z` tag. Publish them with `git push && git push origin vX.Y.Z`. Users receive a release (`cteq-active update`) only once its tag is pushed.

The logos are generated from `src/assets/logo.png` with half-block characters (▀ ▄ █), the same method as the DragonWell logo. After changing the PNG, run `python3 tools/make_logo.py` for the colored `src/assets/logo.ans` (40 columns, used by `cteq-active`) and `python3 tools/make_logo.py --mono` for the monochrome `src/assets/logo_welcome.txt` (20 columns, used by the welcome message). Both need Pillow. `--width N` changes the size.

## Setup and examples

### Conda environment

aCtive runs in a conda environment named `cteq-active`, defined in [`environment.yml`](environment.yml):

| Package | Version | Use |
| --- | --- | --- |
| python | 3.11 | |
| lhapdf | latest on conda-forge | PDF sets |
| numpy, matplotlib | latest on conda-forge | plots |
| plotly | latest on conda-forge | interactive figures (`.html`) and `active-replot` |
| pyyaml | latest on conda-forge | the experiments database (`active-exp`) |
| pillow | latest on conda-forge | regenerating the logo, optional |

Create it once from the agent folder:

```sh
conda env create -f environment.yml
conda activate cteq-active
```

After a new aCtive version, bring it up to date with `conda env update -f environment.yml --prune`. If you do not have conda, install [Miniforge](https://conda-forge.org/download/).

The environment is checked every time aCtive starts:

- `cteq-active` runs the check. It offers to create the environment if it is missing, or to update it if packages are missing. It then starts the agent inside the environment, so you do not need `conda activate`.
- The welcome message shows the state of the environment: `OK`, `INCOMPLETE`, `MISSING` or `NO CONDA`. The agent repeats the fix in its first message.
- To check by hand, run `cteq-active --check-env` or `active-check-env`. The check uses only the standard library, so it works before the environment exists. It reads the environment name and packages from `environment.yml`, so adding a package there is enough.

PDF plots need the environment. ePump on HPCC and the local memory need only Python 3.

### Examples and tests

For a PDF comparison, give the set locations and ask the agent to make a plot. It writes a configuration in your project and runs `active-plot plot.json`, as in the tutorial. To try the ePump plotting examples in a project folder:

```sh
active-examples correlation.json && active-examples pdf.csv
active-epump-plot correlation.json
```

Run the tests from the agent folder with `python3 -m unittest discover -s tests`.

The examples contain invented values only; their plots are not scientific results. The driver saves images relative to the JSON file. It uses Matplotlib's noninteractive backend.

## Run the C++ ePump (container)

`src/epump/run_epump_C.py` runs the real ePump 2.0 update, not a reimplementation, inside its container. It reads one analysis `.in` file; `examples/epump_C.in` documents every key. The driver uses only the Python standard library and runs on the host. It validates the inputs, writes the classic ePump input, a job file and `run_epump.sh` in `OUTPUT_DIR`, and runs `RunAnalysis` in the container:

The image is on MSU HPCC at `/mnt/research/CT25NLO/ePump_v2.0/src/epump_v2.0.sif`; the CT25NLO group can read it. `src/epump/hpcc_epump.py` runs the analysis there from this computer. It copies the `.in` file and its inputs to `~/ePump/runs/<name>/` on HPCC, runs the driver on a development node and copies `OUTPUT_DIR` back:

```sh
# once per session; log in yourself (password/two-factor or SSH key)
ssh -o ControlMaster=auto -o 'ControlPath=~/.ssh/cm-%r@%h:%p' -o ControlPersist=8h -fN hpcc.msu.edu
active-hpcc connect --folder /mnt/research/CT25NLO     # finds the image, saves .epump_hpcc.json
active-hpcc run examples/epump_C.in --dry-run
active-hpcc run examples/epump_C.in
```

With `SLURM = True` in the `.in` file, the job is submitted with `sbatch`. Collect its results with `active-hpcc fetch examples/epump_C.in` when it ends. The agent asks for the HPCC connection and the image folder at the start of each session.

You can also run without HPCC. Set `export EPUMP_SIF=/path/to/epump_v2.0.sif`, or `export EPUMP_SIF=epump:2.0` for a local Docker image, then run `active-epump examples/epump_C.in`. Build the image from the ePump 2.0 repository with `bash container/build_sif.sh`.

The outputs in `OUTPUT_DIR` are:

- `epump_chi2.tsv`, with the old and new chi-squared per dataset.
- `epump_observables.tsv`, with the old and new theory and PDF error per point.
- `epump_alphas.tsv`, for alpha-s updates.
- `epump_results.root` and `epump.out`.
- Updated PDFs in `outPDFs/`.
- `manifest.json`, with checksums of every input and of the image.

The same `.in` file and inputs always give byte-identical tables. The example uses ePump's ggHiggsXsec pseudo-measurement, which is not a physics result.

## Optimize the eigenvectors of a set (ePump `OptimizePDF`)

`src/epump/run_optimize_C.py` (command `active-optimize`) runs ePump's eigenvector optimization in the same container. The Hessian eigenvectors of a CTEQ `.pds` set are rotated so that the first ones carry the PDF uncertainty of chosen observables; only their `.theory` files are needed. It is a separate driver with its own input, `examples/epump_optimize.in`:

```sh
active-optimize opt.in --dry-run      # validate
active-optimize opt.in                # local image (EPUMP_SIF)
active-hpcc run opt.in                # on MSU HPCC (recognized by its OBSERVABLE lines)
```

The outputs are the optimized members in `outPDFs/`, `epump_optimize_eigenvalues.tsv`, `epump_optimize_fractions.tsv`, `epump_optimize_residuals.tsv` and ePump's figures. [`docs/epump_optimization.md`](docs/epump_optimization.md) explains the method, how to read the tables, the validation and the limitations (CTEQ `.pds` only), and why the other C++ programs of the image are not used.

## Figure data: every figure comes with its numbers

Every figure (PDF comparisons, L2, correlation cosines) is written together with `<figure>.data.json`: its panels with axis labels and scales, and its curves with `x`, `y` and, for bands, `y_low`/`y_high` (schema `active-figure-data/1`, described in `src/plot/figstyle.py`). Use it for your own analysis (`json.load`, pandas) or to remake the figure:

```sh
active-replot plots/pdf_comparison.data.json        # interactive plotly .html: plots/pdf_comparison.replot.html
```

The file is deterministic (the same figure gives the same bytes) and never overwrites a file that is not figure data, such as a configuration with the same name.

## Plot a PDF set that is still `.pds` (fit output)

Sets do not need to be converted to LHAPDF before they are plotted. In the `plot-pdfs` configuration, a set given as `{"pds": folder, "prefix": "CT18ev"}` is read from its CTEQ `.pds` tables (`PREFIX.00.pds`, `PREFIX.01.pds`, …) with ePump's interpolation, ported to Python in `src/epump/l2_dta.py`. It can be compared with LHAPDF sets in the same figure, ratios included:

```json
{"sets": {"CT18NNLO": "pdfsets",
          "CT18up": {"pds": "/path/to/CT18up", "prefix": "CT18ev", "error_cl": 90}},
 "Q": 100, "cl": 90, "output": "plots/ct18up_vs_ct18nnlo.png"}
```

The uncertainty bands use LHAPDF's asymmetric Hessian formula. Compared with `uncertainty()` of LHAPDF on CT18NNLO, they agree to 10⁻¹¹. A `.pds` file does not record the confidence level of its eigenvectors, so `error_cl` gives it; the default, 90, is the CTEQ convention. Converting a finished set to LHAPDF format is a separate step, for example with DragonWell's `p2lFullSet`.

## Figures: formats, interactive plots and style

Every plotting tool shares the same options and style through `src/plot/figstyle.py`. The tools are `plot-pdfs`, the L2 figures and `epump-analysis`.

- **Formats.** In JSON, use `"formats": ["png", "pdf"]`; in `.in` files, `FORMATS = png pdf`. The choices are `png`, `pdf`, `svg`, `eps` and `jpg`. PDF and SVG are vector formats for papers.
- **Interactive.** `"interactive": true` (or `INTERACTIVE = Y`) also writes a plotly `.html` with zoom, pan and values on hover. The file includes the plotly library, about 5 MB, so it opens in any browser without internet, also on HPCC.
- **Scientific style.** Ticks on all four borders, pointing in, with minor ticks. Log axes use powers of ten, in both the static and the interactive figures.

## L2 sensitivity from `.dta` files

`src/epump/run_l2.py` computes the L2 sensitivity of every data set of a Hessian fit from the fitting code's `PREFIX.NN.dta` (chi2 per data set) and `PREFIX.NN.pds` (PDFs) files. It has two engines that give byte-identical tables: ePump's C++ code in the container (`ENGINE = container`, image revision 2.0.1 or later) and a pure-Python port (`ENGINE = python`) for when HPCC or Docker is not available.

```sh
export L2_SET_DIR=~/Documents/CT18up
active-l2 examples/l2_dta.in            # locally (engine from the .in)
active-hpcc run examples/l2_dta.in    # on MSU HPCC, C++ engine
```

[`docs/l2_sensitivity.md`](docs/l2_sensitivity.md) explains the formula, the three ways to compute L2 in aCtive (from `.dta`, with ePump's own chi2, from supplied chi2), what each needs, the flavor codes and the validation.

## Prepare inputs

Provide a CSV with `x,member_0,member_1,member_2,...` columns and increasing x in (0, 1]. Each row contains the same PDF flavor at the same Q for the central member and all eigenvector members. Give the observable values in `observable_members` in the JSON in exactly the same member order, with the central value first and members 1/2, 3/4, etc. forming eigenvector pairs. Use total dataset chi-squared values for L2, evaluated for the same fit, eigenvectors and tolerance as the PDF members. Correlation can use any corresponding observable. Set `quantity` to `correlation` or `l2`, and set `pdf_csv`, `output`, and an informative `title` (including flavor, Q, and dataset). Paths are relative to the JSON file.

For each pair, the code uses delta = (member 2 − member 1)/2, as in `EVsets::CalcL2Sensitivity` in ePump. Correlation is the dot product of PDF and observable deltas divided by both norms. Signed L2 is the dot product divided by the PDF norm; it is in the supplied total chi-squared convention, with no per-point or confidence-level rescaling. A vanishing PDF norm is undefined; a vanishing observable norm makes correlation undefined but L2 zero. Undefined points appear as gaps. Replica, symmetric-Hessian, mismatched eigenvector, and alpha-s variations are not supported. Verify provenance and member ordering before interpreting results.
