# 00 · Overview

> **Key idea.** aCtive is an agent that runs inside Claude Code (or Codex) and does the routine work of a CTEQ PDF
> analysis: plots, ePump updates on MSU HPCC, L2 sensitivities, correlations. The language model **never computes
> science itself**. It writes input files, runs tested deterministic programs, looks at their outputs and reports the
> numbers they printed. Every run is recorded.

## What it is

aCtive (Agent for Common Tasks, Inference & Visual Evaluation) is not a new program for physics. It is a layer
that connects a language model with programs the group already trusts:

- **LHAPDF** and the CTEQ `.pds` tables, to read PDF sets;
- **ePump 2.0** (C++, in an Apptainer image on MSU HPCC), for updates, optimization and L2 sensitivity;
- small Python **drivers** written for aCtive, each tested against the reference code (LHAPDF, ePump).

The user asks in plain language ("plot the gluon of CT18 and CT25 at 100 GeV with the ratio"). The model chooses
the right **skill**, writes a configuration file in the user's project, runs the matching command and checks the
figure. The user can read, edit and rerun that configuration file without the agent.

## The principle: the model orchestrates, programs compute

A language model can make arithmetic mistakes and can make up a number that looks right. In a physics analysis that
cannot be allowed, so aCtive splits the work:

| The model does | The drivers do |
| --- | --- |
| Understand the request and ask for missing inputs | Read the PDF sets and data files |
| Choose the skill and write the input file | Compute bands, ratios, correlations, χ², L2 |
| Run the command and look at the figure | Write tables (`%.10e`, fixed order) and figures |
| Explain the result quoting the tables | Record the run: inputs, outputs, checksums |

Drivers are **deterministic**: the same inputs give byte-identical tables. Because of this, a result can always be
checked by running the same configuration again, with or without the agent.

## Two audiences, two rule files

| File | Read by | Content |
| --- | --- | --- |
| `AGENTS.md` | The model, when it serves a user in *their* project | Skills, safety rules, start-up steps, memory rules |
| `CLAUDE.md` | The model, when it works *on* aCtive (development) | Layout, conventions, tests, releases |

When Claude Code is opened in the agent folder itself, the welcome hook detects it and reports **development mode**.
The user start-up steps (connecting to HPCC, creating a project) are then skipped.

## What a user installs

One git clone (the agent folder, for example `~/agents/aCtive`), the conda environment `cteq-active` (LHAPDF, NumPy,
Matplotlib, plotly, PyYAML, MathJax), and Claude Code or Codex. The user then works in any project folder with
`cteq-active`. The agent folder is never written to: results, inputs and memory stay in the project.
