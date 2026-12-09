# Local memory and work log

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

## Work log (`active_worklog`)

Besides the memory, every recorded execution gets a readable folder, so anyone with access to the project can see what ran without any tool (the analysis folder, with its input and its outputs, is the work itself; it is edited and run again, so the results there are always the last ones. The work log is the light history beside it: one folder per execution, never changed, with the input as it was, the command, the log and the small results, without the heavy files):

```
<project>/active_worklog/                    and, for runs on MSU HPCC, also ~/active_worklog/<project>-<id>/ there
  index.tsv                                  one line per execution: date, run id, kind, analysis, status, where, folder
  2026-12-07_174338_epump-optimize_opt/
    runcard/opt.in                           the .in or configuration as you wrote it
    runcard_hpcc.in                          the .in that ran on HPCC (paths and image there)
    command.txt                              what ran, where, with which image (and its SHA-256), status, duration,
                                             and how to run it again by hand (here, without aCtive, and on HPCC)
    run.log                                  the run's log and console output
    record.json                              the full memory record: inputs and outputs with checksums
    manifest.json                            the driver's manifest
    results/                                 small results: tables (.tsv) and figure data (.data.json)
```

Every execution is logged, also a repeated one whose results are identical to a recorded run (the memory keeps one record; the work log points to it). Heavy files (`.pds`, `.root`, figures) stay in the run's output folder. The hook refuses to delete, move or edit a work log.

Outside a project, nothing is recorded, and the agent asks before creating one. aCtive refuses to create a project in your home folder or in the agent folder. On HPCC, each project also has its own folder: `~/active_runs/<project>-<id>/`.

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
