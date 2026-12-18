# 01 · Architecture

> **Key idea.** aCtive is built in layers. The **launcher** starts Claude Code with aCtive loaded as a **plugin**.
> The plugin brings **hooks** (code Claude Code runs at fixed moments) and **skills** (instructions for one kind of
> task). A skill tells the model which **command** to run, and each command runs one **driver**, a tested Python
> program. Drivers write the results in the user's project and record the run in the **memory** and **work log**.

```mermaid
flowchart TD
    U["User in a project folder<br/>cteq-active"] --> L["Launcher cteq-active<br/>logo, conda check, project"]
    L --> C["Claude Code (or Codex)<br/>with the aCtive plugin"]
    C -->|SessionStart| HW["Hook welcome.py<br/>message + AGENTS.md rules"]
    C -->|before every Bash/Write/Edit| HP["Hook protect_agent.py<br/>refuses dangerous changes"]
    C -->|request matches| S["Skill SKILL.md<br/>steps for one task"]
    S --> J["Configuration in the project<br/>plot.json, analysis.in"]
    S --> B["Command bin/active-*"]
    B --> D["Driver src/…/*.py<br/>deterministic"]
    J --> D
    D --> O["Results in the project<br/>tables, figures, figure_data/"]
    D --> M["Memory .active/memory<br/>Work log active_worklog/"]
    D -.->|ePump| H["MSU HPCC<br/>Apptainer image of ePump"]
```

## The layers

| Layer | Where | What it does |
| --- | --- | --- |
| **Launcher** | `cteq-active` (bash) | Finds the agent folder, prints the logo, checks the conda environment, offers to make the folder a project, and runs `claude --plugin-dir <agent folder>` (or Codex with `--codex`). Also `update`, `--install`, `--check-env` |
| **Plugin** | `.claude-plugin/plugin.json`; for Codex `.codex-plugin/` | Tells Claude Code where the skills and hooks are. Loaded for this session only: nothing is installed in Claude Code |
| **Hooks** | `hooks/hooks.json`, `.claude/hooks/*.py` | Welcome and rules at start-up, protection before every command. See [02](02_hooks.md) |
| **Rules** | `AGENTS.md` | What the model must and must not do with users. Given to the model by the welcome hook |
| **Skills** | `.claude/skills/<skill>/SKILL.md` | One file per task: when to use it, the steps, what to report. See [06](06_skills.md) |
| **Commands** | `bin/active-*` | One per tool. They find the agent folder and the conda Python, so they work from any project folder |
| **Drivers** | `src/epump/`, `src/plot/`, `src/hessian/`, `src/core/` | The programs that compute. Standard library where possible; plots in the conda environment |
| **Runner** | `src/container/` | Runs a program of a container image (ePump, DragonWell) on a run folder, after checking its files: `run_container.py`, `check_runfolder.py`, and `runfolder.py` (`active-run`), `dragonwell_scan.py` (`active-dw-scan`), `dragonwell_param.py` (`active-dw-param`), `dragonwell_errorset.py` (`active-dw-errorset`), `dragonwell_images.py` (`active-dw-image`), `dragonwell_programs.py` (`active-dw-programs`, DragonWell's catalog of programs). See [11](11_design_container_runs.md) |
| **Templates** | `templates/<program>/<task>/` | Run folders known to work, copied for each run; `TEMPLATE.md` says what may change |
| **Data** | `src/experimentsDB/`, `pdfsets/`, `examples/` | Experiments database, bundled PDF sets for the examples, example inputs |
| **Maintenance** | `tools/` | Environment check, self-update, releases, logo |

## The commands in `bin/`

> **In short.** The commands in `bin/` give each tool of aCtive a **short, fixed name** that works from any folder,
> without knowing where aCtive is installed or which Python the tool needs. The drivers in `src/` are the machinery;
> the commands are the labelled buttons that the model and people press, without opening the machine.

Without `bin/`, an L2 analysis would be run as

```
~/miniforge3/envs/cteq-active/bin/python ~/agents/aCtive/src/epump/run_l2.py l2.in
```

which needs three facts: where aCtive is installed on this computer, where the conda environment is and whether this
driver needs it, and in which folder of `src/` the driver is and what it is called. With `bin/` it is

```
active-l2 l2.in
```

and the script finds those three facts by itself. In practice:

- **The model makes fewer mistakes.** Skills say "run `active-plot plot.json`"; they do not build paths or choose a
  Python.
- **What the agent did can be repeated by hand.** The work log's `command.txt` says `active-pdf-corr corr.json`, and
  anyone can run the same in a terminal.
- **aCtive can change inside without breaking anything.** If a driver is renamed or moved, only its command changes;
  skills, documentation and users' habits stay the same.
- **It works in any installation**, in `~/agents/aCtive`, in another folder or on another computer, because each
  command finds its own location.

### What they are

`bin/` holds one small **bash script** per tool: `active-plot`, `active-l2`, `active-memory`, …. The name follows
the Unix habit of calling the folder of executables `bin` (from *binaries*), but nothing here is compiled and nothing
is generated: each script is a few lines **written by hand** and kept in git with its executable bit (git stores the
file mode `100755`). There is no build step. `bin/_common.sh` is not a command: it is a helper the others read
(`source`), so it is not executable.

A typical command, `bin/active-l2`, in full:

```bash
#!/bin/bash
# L2 sensitivity from .dta/.pds files: active-l2 l2.in [--dry-run]            ← usage, shown to people and the model
set -e                                                                         ← stop at the first error
source "$(dirname "$(readlink -f "$0" …)")/_common.sh" … || source …           ← find the agent folder: ACTIVE_ROOT
active_env_python                                                              ← choose the Python: PY
exec "$PY" "$ACTIVE_ROOT/src/epump/run_l2.py" "$@"                             ← run the driver with all arguments
```

`_common.sh` follows symbolic links back to the real `bin/` folder, sets `ACTIVE_ROOT` to the agent folder, and
`active_env_python` sets `PY` to the Python of the conda environment `cteq-active` (or `python3` if there is none).
`exec` replaces the script by the driver, so the exit code and the output are the driver's own.

### Line by line

| Piece | Meaning |
| --- | --- |
| `#!/bin/bash` | The *shebang*: the first two bytes `#!` tell the operating system which program runs this file. Here bash |
| `# L2 sensitivity …: active-l2 l2.in [--dry-run]` | A comment (`#`): what the command does and how to call it. Read by people and by the model |
| `set -e` | Stop at the first command that fails, instead of going on with a half-done setup |
| `$0` | The path by which the script was called, e.g. `/Users/me/agents/aCtive/bin/active-l2`, or `~/.local/bin/active-l2` if it is a link |
| `readlink -f "$0"` | Follows symbolic links to the real file, so the script finds its own folder even when called through a link |
| `2>/dev/null \|\| echo "$0"` | Some older systems (older macOS) have no `readlink -f`: hide its error (`2>/dev/null` discards error messages) and use `$0` as it is (`\|\|` means "if the previous failed, do this") |
| `dirname …` | The folder of that path: `…/aCtive/bin` |
| `$( … )` | Run what is inside and put its output here: `"$(dirname "$(readlink -f "$0")")"` becomes the folder of the script. The quotes keep paths with spaces in one piece |
| `source …/_common.sh` | Read `_common.sh` into this script, as if its lines were written here. It defines `ACTIVE_ROOT`, `PY` and the function `active_env_python` |
| `… \|\| source "$(dirname "$0")/_common.sh"` | If the first `source` failed, try the folder of `$0` without resolving links |
| `active_env_python` | A function from `_common.sh`: if the session is already in the conda environment `cteq-active`, `PY=python3`; otherwise it asks `tools/check_env.py --prefix` where the environment is and uses its `bin/python`; if there is none, `python3` |
| `exec` | Replace this script by the program that follows: no extra process, and the driver's exit code is the command's exit code |
| `"$PY"` | The Python chosen above |
| `"$ACTIVE_ROOT/src/epump/run_l2.py"` | The driver, by its full path in the agent folder |
| `"$@"` | Every argument the user gave (`l2.in --dry-run`), passed on unchanged, each one kept whole even if it has spaces |

`_common.sh` does one more thing before that: it looks at `BASH_SOURCE[1]` (the script that sourced it) and follows
its links in a loop, so `ACTIVE_ROOT` is the real agent folder whatever the way the command was called. A value of
`ACTIVE_ROOT` already set (by the launcher) is kept.

### Files without an extension

The commands have no `.sh` on purpose. On Linux and macOS a file's extension does not decide how it runs; two other
things do:

1. **The shebang** (`#!/bin/bash`) names the interpreter. The same mechanism runs a Python script whose first line
   is `#!/usr/bin/env python3`.
2. **The executable permission.** `ls -l` shows it as `x`:

   ```
   -rwxr-xr-x  bin/active-l2       executable: a command
   -rw-r--r--  bin/_common.sh      not executable: only read by the others (source)
   ```

   It is set once with `chmod +x bin/active-l2`. Git stores it as the file mode (`git ls-files -s` shows `100755`
   for a command and `100644` for `_common.sh`), so every clone and `cteq-active update` brings it back.

Inside, a command is plain text; `file bin/active-l2` says *"Bourne-Again shell script text executable, ASCII text"*.
Leaving out the extension is the usual convention for commands (`git`, `ls`, `python3`, `conda` have none): the user
types a name, not a file type, and the implementation could change language without renaming the command.
`_common.sh` keeps `.sh` because it is not a command but a bash file read by others.

### Is this because aCtive is a local plugin?

No. Claude Code plugins provide skills and hooks; the commands are aCtive's own choice, and they would be the same if
aCtive were installed from a plugin marketplace, used from Codex, or used with no agent at all:

- **Without any agent.** In a terminal, `~/agents/aCtive/bin/active-plot plot.json` makes the same figure; the
  commands are how a person reruns what the agent did (`command.txt` in the work log names them).
- **Wherever aCtive is.** A plugin installed from a marketplace is copied to a folder Claude Code chooses. Because
  each command finds the agent folder from its own location, nothing in aCtive needs to know where it was installed.
- **Any front end.** Codex has no plugin hooks, and the same commands serve it unchanged.

What *is* tied to running as a local plugin (`claude --plugin-dir`) is only how `bin/` gets on `PATH`: the launcher
adds it for the session. Without the launcher, the welcome hook gives the model the full path of `bin/`.

### What they are for

| Without `bin/` | With `bin/` |
| --- | --- |
| `/Users/me/agents/aCtive/src/epump/run_l2.py l2.in`, and the right Python: `~/miniforge3/envs/cteq-active/bin/python …` | `active-l2 l2.in`, from any folder |
| Skills, `AGENTS.md` and users' habits depend on where each driver file is | They depend on the command name; a driver can move inside `src/` without changing them |
| Each call must know whether the driver needs LHAPDF (conda) or only the standard library | The command chooses the Python |
| The model must be told where aCtive is installed | `ACTIVE_ROOT` is found by the command itself |

So the commands are aCtive's **stable interface**. Skills, `AGENTS.md`, the documentation, `active-memory exec` and
the work log's `command.txt` all name commands, not files.

### How they reach the session

Nothing is installed in the user's system except `cteq-active` itself (a link in `~/.local/bin`, or an alias). The
launcher adds `bin/` to `PATH` **for the session it starts**:

```bash
export ACTIVE_ROOT="$AGENT"
export PATH="$AGENT/bin:$ENV_PREFIX/bin:$PATH"     # aCtive's commands, then the conda environment's programs
```

Claude Code (or Codex) inherits this environment, and so does every Bash command the model runs: that is why the
model can type `active-plot plot.json`. When the session ends, the change is gone; the user's own shell is not
touched. In a session not started with `cteq-active`, the welcome hook gives the model the full path of `bin/`.

### The commands

| Command | Runs | Python |
| --- | --- | --- |
| `active-plot` | `src/plot/run_plot.py` | conda (LHAPDF, Matplotlib) |
| `active-pdf-corr` | `src/plot/run_pdf_correlation.py` | conda |
| `active-tolerance` | `src/hessian/hessian_tolerance.py` | standard library (`plot`: conda) |
| `active-rescale` | `src/hessian/hessian_rescale.py` | conda (NumPy, Matplotlib) |
| `active-replot` | `src/plot/replot.py` | conda (plotly) |
| `active-epump-plot` | `src/epump/run_epump_plot.py` | conda |
| `active-l2` | `src/epump/run_l2.py` | conda if present (plots); the L2 engine needs only the standard library |
| `active-pds2lhapdf` | `src/epump/pds2lhapdf.py` | conda if present; standard library only |
| `active-dw-info` | `src/container/dragonwell_info.py` | standard library only |
| `active-runtimes` | `src/container/runtimes.py` | standard library only |
| `active-dw-image` | `src/container/dragonwell_images.py` | standard library only |
| `active-dw-programs` | `src/container/dragonwell_programs.py` | standard library only |
| `active-exp` | `src/core/expdb.py` | conda (PyYAML) |
| `active-epump` | `src/epump/run_epump_C.py` | any `python3`: it starts the ePump container |
| `active-optimize` | `src/epump/run_optimize_C.py` | any `python3` |
| `active-hpcc` | `src/epump/hpcc_epump.py` | any `python3`: SSH and copies |
| `active-memory` | `src/core/memory.py` | any `python3` (standard library) |
| `active-check-env` | `tools/check_env.py` | any `python3` |
| `active-update` | `tools/update.py` | any `python3` |
| `active-examples` | (bash only) lists `examples/` or copies one into the current folder, never overwriting | — |

Tools that need only the standard library run with any `python3` on purpose: the memory, HPCC and updates keep
working even when the conda environment is missing or broken.

### Adding one

Copy a command with the same kind of Python, change the comment and the driver path, make it executable
(`chmod +x bin/active-new`; git records the mode), and add its name to the list of commands in `AGENTS.md`.
Chapter [07](07_adding_a_skill.md) has the full checklist.

## Paths in the agent folder

| Path | Content |
| --- | --- |
| `cteq-active` | The launcher |
| `.claude-plugin/plugin.json` | The Claude Code plugin manifest (name `cteq-active`) |
| `.codex-plugin/plugin.json`, `.agents/plugins/marketplace.json` | The Codex plugin manifest and local marketplace (`cteq-active --codex` needs neither) |
| `bin/` | The `active-*` commands |
| `src/` | Python drivers and calculations, grouped by topic in `src/epump/`, `src/plot/`, `src/core/` and `src/assets/` (see [`src/README.md`](../src/README.md)) |
| `.claude/skills/` | Skills |
| `hooks/hooks.json`, `.claude/hooks/welcome.py`, `.claude/hooks/protect_agent.py` | The hooks: welcome (also gives the model the rules in `AGENTS.md`) and protection |
| `AGENTS.md`, `CLAUDE.md` | Rules for the model: serving users, and developing aCtive |
| `docs/`, `developer/` | User documentation, and how aCtive works |
| `.claude/statusline.sh` | The status line |
| `examples/` | Example inputs |
| `tests/` | Tests |
| `tools/` | Maintenance scripts |
| `pdfsets/` | LHAPDF sets bundled for the examples (see `pdfsets/README.txt`) |

## The agent folder and the project folder

```
~/agents/aCtive/                 the agent: code only, changed only by `cteq-active update`
~/projects/my_analysis/          a project: where the user works
  .active/                       project id and memory (runs, notes, search index)
  active_worklog/                readable record of every run
  plot.json, analysis.in         configurations written by the agent, editable by the user
  plots/  figure_data/           results
~/.active/                       per user: name, HPCC settings, list of projects
```

The separation is enforced twice: `AGENTS.md` tells the model, and the protection hook refuses commands that would
change the agent folder from a user session.

## Claude Code and Codex

The same agent folder serves both. With Claude Code it is a plugin (skills and hooks found automatically). Codex has
no equivalent hooks, so `cteq-active --codex` runs the welcome script itself and passes the rules and the list of
skills (by file path) as `developer_instructions`. The protection hook therefore exists only in Claude Code; in Codex
the rules in `AGENTS.md` are the only guard.
