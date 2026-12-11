# Installing and updating aCtive

aCtive's code lives in its own folder, and you work in your project folders.

**Requirements:** [Claude Code](https://code.claude.com) (or the Codex CLI), git, Python 3, and conda for the PDF plots ([Miniforge](https://conda-forge.org/download/) works). The agent goes wherever you clone it; there is no fixed location. We recommend a folder for agents that you never work in, such as `~/agents/`. The steps for Linux and macOS follow; they differ only in how the tools are installed and in the shell (bash on Linux, zsh on macOS).

## Install on Linux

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

## Install on macOS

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

## Other ways to put `cteq-active` on your PATH

`aCtive/cteq-active --install` creates a symbolic link instead, `~/.local/bin/cteq-active` → `~/agents/aCtive/cteq-active`; nothing is copied. It needs `~/.local/bin` on your `PATH` (often already the case on Linux, not on macOS); if it is not, the command tells you, and you add `export PATH="$HOME/.local/bin:$PATH"` to `~/.bashrc` (Linux) or `~/.zshrc` (macOS). The alias of `--install-alias` (and `--install-linux`, which always uses `~/.bashrc`) holds the absolute path of the folder it was run from, between `# >>> aCtive` and `# <<< aCtive` marker lines: running it again, for example after moving the agent folder, replaces it instead of adding another. `--install-alias FILE` writes to FILE.

## Where everything goes

| What | Where |
| --- | --- |
| Agent (code, skills, examples) | The folder you cloned, e.g. `~/agents/aCtive`. It is never written to while you work. Update it with `cteq-active update` |
| The `cteq-active` command | An alias in `~/.bashrc` (Linux) or `~/.zshrc` (macOS) to the agent's launcher, or `~/.local/bin/cteq-active` with `--install` |
| Your settings: name, HPCC connection, registry of projects | `~/.active/` |
| Each project's memory | `<project>/.active/`, created when `cteq-active` asks |
| Conda environment | `cteq-active`, in your conda installation |

## Updating

aCtive updates itself to published releases, the git tags `vX.Y.Z`:

```sh
cteq-active update --check      # is there a newer release?
cteq-active update              # show what changes (CHANGELOG) and update to the latest release
cteq-active update v1.1.0       # a specific release; also to go back
cteq-active update beta         # test versions too (betas, e.g. v1.10.0b1), before their release
cteq-active update stable       # back to stable releases only
```

When a newer release exists, `cteq-active` says so on start. It asks GitHub at most once a day, with a 5 s timeout, and never prompts for a password. Inside Claude, `/cteq-active:update` does the same.

Switching versions downloads only what is new: every version already downloaded stays in the agent folder's git history, so `update stable`, `update beta` or `update vX.Y.Z` to a version you had works without internet (the update then says it could not reach GitHub). The update refuses if the agent folder has local changes. Your data is never there: projects keep theirs in `<project>/.active` and settings live in `~/.active`. If `environment.yml` changed, the update offers the `conda env update` command, or runs it with `--update-env`. It never changes the environment on its own. Start a new session after updating so Claude loads the new skills. `cteq-active update --main` follows the development version instead of releases.

## Uninstalling

To uninstall, remove the alias block (the lines between `# >>> aCtive` and `# <<< aCtive` in `~/.bashrc` or `~/.zshrc`) or the link (`rm ~/.local/bin/cteq-active`), and the agent folder (`rm -rf ~/agents/aCtive`). Optionally also remove `~/.active` and the environment (`conda env remove -n cteq-active`). Projects keep their `.active/` folders until you delete them.

## Starting a session

In any project folder:

```sh
cd ~/projects/my_analysis
cteq-active
```

`cteq-active` does the following:

1. Prints the colored logo and the version.
2. Checks the conda environment `cteq-active`. It offers to create the environment if it is missing.
3. Asks whether to make the folder an aCtive project. This creates `.active/`, where the project's memory lives.
4. Starts Claude Code **in that folder** with aCtive loaded as a plugin for this session only (`claude --plugin-dir <agent folder>`).

The skills are then available as `/cteq-active:<skill>` (`plot-pdfs`, `epump-run`, `dragonwell`, `epump-optimize`, `l2-sensitivity`, `epump-analysis`, `pdf-correlation`, `experiments`). Claude also uses them by itself when a request matches. The tools are available as the `active-*` commands; `active-examples` copies an example input into the project. Inputs, results and figures stay in the project folder, and the agent folder is never written to. Without `cteq-active`, a plain `claude` session has no trace of aCtive. Extra arguments go to `claude`, as in `cteq-active --resume`.

When the session starts, Claude Code shows the welcome message: a small block logo, the version, the project, the conda environment, the skills and the HPCC connection steps. The status line at the bottom shows the version, the project and two HPCC indicators: **HPCC connected** (the SSH connection to MSU HPCC is open) and **HPCC software** (that connection can read the group's software folder and the ePump image, `/mnt/research/CT25NLO/software` or the folder given to `active-hpcc connect`; red when it cannot, for example without access to the group's research space). The software check runs in the background at most every 5 minutes; `active-hpcc status` checks it at once. Opening Claude Code in the agent folder itself starts development mode: the project settings in `.claude/` are used, without the plugin.

## Codex

`cteq-active --codex` does the same with the Codex CLI. It shows the welcome in the terminal and starts Codex in the project folder. The rules, the start-up steps and the skills, listed by the path of each `SKILL.md`, go in as `developer_instructions` for that session only. Nothing is installed and `~/.codex/config.toml` is not changed. Ask for a skill by name. A permanent Codex install also works, with the skills shown as `cteq-active:<skill>`: `codex plugin marketplace add ~/agents/aCtive` and then `codex plugin add cteq-active@cteq-active`. It has two drawbacks. Codex copies the whole agent folder, about 300 MB with `pdfsets/`, into its plugin cache. And outside `cteq-active --codex` the `active-*` commands and the rules in `AGENTS.md` are not loaded. Prefer `cteq-active --codex`.

The agent prepares inputs and runs deterministic drivers. Every number it reports comes from their output tables.

## Conda environment

aCtive runs in a conda environment named `cteq-active`, defined in [`environment.yml`](../environment.yml):

| Package | Version | Use |
| --- | --- | --- |
| python | 3.11 | |
| lhapdf | latest on conda-forge | PDF sets |
| numpy, matplotlib | latest on conda-forge | plots |
| plotly | latest on conda-forge | interactive figures (`.html`) and `active-replot` |
| pyyaml | latest on conda-forge | the experiments database (`active-exp`) |
| pillow | latest on conda-forge | regenerating the logo, optional |
| mathjax | 3.x | LaTeX in the interactive figures with `latex: true`, optional |

An environment created before aCtive 1.6.1 lacks `mathjax`; `cteq-active update` offers to add it, or run `conda env update -f environment.yml --prune`.

### LaTeX (optional)

With `latex: true` the static figures are typeset by a real LaTeX installation if one is found (otherwise matplotlib's mathtext, which looks almost the same, is used). It is not installed through conda:

- macOS: [MacTeX](https://www.tug.org/mactex/) (or `brew install --cask mactex-no-gui`) and `brew install ghostscript`.
- Linux (Debian/Ubuntu): `sudo apt install texlive-latex-extra cm-super dvipng ghostscript`.

Create the environment once from the agent folder:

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
