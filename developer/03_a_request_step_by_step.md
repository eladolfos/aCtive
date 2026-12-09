# 03 · A request, step by step

> **Key idea.** Following one request from start to end shows every layer: the hook gives the rules, the skill gives
> the steps, a configuration file describes the plot, a driver computes it, and the memory and work log record it.
> At the end there is nothing the user cannot rerun or check without the agent.

The request: *"Compare the gluon and the u quark of CT18NNLO and CT25NNLO at Q = 100 GeV, with ratios."*

```mermaid
sequenceDiagram
    actor U as User
    participant C as Claude Code
    participant H as Hooks
    participant M as Model
    participant D as active-plot (driver)
    participant P as Project folder
    U->>C: cteq-active (in ~/projects/my_analysis)
    C->>H: SessionStart
    H-->>U: welcome message
    H-->>M: AGENTS.md rules
    U->>M: "Compare the gluon and u of CT18 and CT25 at 100 GeV"
    M->>M: matches skill plot-pdfs, reads SKILL.md
    M->>P: writes plot.json
    M->>H: PreToolUse (Bash: active-memory exec … -- active-plot plot.json)
    H-->>M: allowed
    M->>D: runs the command
    D->>P: plots/cmp.png, cmp.html, figure_data/cmp.data.json
    D->>P: .active/memory/runs/…json, active_worklog/…/
    M->>P: opens the PNG to check it
    M-->>U: files, settings, what stands out
```

## 1. Start

The user runs `cteq-active` in the project folder. The launcher checks the conda environment and that the folder is
an aCtive project (`.active/project.json`; it asks before creating one), then starts Claude Code with the plugin. The
welcome hook shows the message and gives the model the rules (chapter [02](02_hooks.md)).

## 2. Choosing the skill

Claude Code shows the model the `description` of every skill. The request mentions PDF sets and a comparison, which
matches `plot-pdfs`: *"Plot or compare LHAPDF parton distribution function (PDF) sets … Use when the user asks to
plot, compare or modify PDFs."* The model then reads the full `SKILL.md` with its steps.

## 3. The configuration file

Following the skill, the model writes `plot.json` in the project. It does not compute anything:

```json
{"sets": {"CT18NNLO": "/…/pdfsets", "CT25NNLO": "/…/pdfsets"},
 "flavors": ["g", "u"], "Q": 100, "show": "both",
 "output": "plots/cmp.png", "interactive": true}
```

The first set is the reference of the ratios. If something is missing (where the sets are, which Q), the skill tells
the model to ask instead of guessing.

## 4. Running the driver

The model runs `active-memory exec --kind plot-pdfs --input plot.json --output plots/cmp.png -- active-plot plot.json`.
Before it runs, the protection hook checks the command. `active-memory exec` runs the command and records it;
`active-plot` finds the conda Python and starts `src/plot/run_plot.py`, which reads the sets with LHAPDF, computes the
bands (LHAPDF's own formula) and ratios, and writes:

```
plots/cmp.png                     the figure (also .pdf/.svg with "formats")
plots/cmp.html                    interactive plotly figure, self-contained
plots/figure_data/cmp.data.json   every number in the figure: curves, bands, axes
```

## 5. The record

`memory.record_run` writes `.active/memory/runs/YYYY/MM/<id>.json` with the inputs and outputs and their SHA-256
checksums, and `active_worklog/<date>_plot-pdfs_cmp/` with a copy of `plot.json`, the command, the log and the figure
data. Chapter [04](04_memory_and_worklog.md) explains both.

## 6. Checking and reporting

The skill asks the model to **open the image** and check it (axes, bands, legend) before answering, and to report the
files and settings. Any number it quotes comes from the driver's output, never from its own estimate.

## A follow-up

*"Now at Q = 2 GeV and only the ratio."* The model edits only `Q` and `show` in `plot.json` and reruns. The memory now
holds both runs, and `active-memory last` lists them.
