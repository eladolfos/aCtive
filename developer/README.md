# How aCtive works

This folder explains how aCtive is built and how to extend it. The user documentation (what each skill does,
its inputs and outputs) is in [`../docs/`](../docs/).

Each chapter opens with its key idea in a few lines, so it can be read alone or turned into a slide.

| # | Chapter | What it explains |
| --- | --- | --- |
| 00 | [Overview](00_overview.md) | What aCtive is, the principle behind it, and its two audiences |
| 01 | [Architecture](01_architecture.md) | The layers: launcher, plugin, hooks, skills, commands, drivers, outputs |
| 02 | [The harness and hooks](02_hooks.md) | What the harness is; hooks versus permission rules in settings.json versus instructions; why hooks are Python and not in the skills |
| 03 | [A request, step by step](03_a_request_step_by_step.md) | What happens from "compare CT18 and CT25" to the figure and its record |
| 04 | [Memory and work log](04_memory_and_worklog.md) | The idea behind the memory, how it is stored, and the work log |
| 05 | [Related tools: AiiDA, REANA and Snakemake](05_related_tools.md) | What they do, why aCtive does not use them (yet), and where Snakemake would fit |
| 06 | [Skills](06_skills.md) | Anatomy of a skill, and how the model decides to use one |
| 07 | [Adding a skill](07_adding_a_skill.md) | Step-by-step guide and checklist, with `pdf-correlation` as the example |
| 08 | [Conventions](08_conventions.md) | Determinism, files, imports, figures, parton numbering |
| 09 | [HPCC and ePump](09_hpcc_and_epump.md) | Running ePump's C++ in its container on MSU HPCC |
| 10 | [Testing and releases](10_testing_and_releases.md) | Tests, the version policy, releases and updates |
| 11 | [Design: run folders for container programs](11_design_container_runs.md) | *Partly implemented.* Templates of each program's own input files; the skill copies one and changes parameters, a checker verifies, one short runner mounts and runs it here or on HPCC |

**Reading paths.**

- To understand what aCtive does and whether to trust its numbers: 00, 01, 03, 04, 05, 08.
- To add a skill or change aCtive: 00, 01, 02, 06, 07, 08, 10.
