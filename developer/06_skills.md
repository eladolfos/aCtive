# 06 · Skills

> **Key idea.** A skill is a Markdown file that teaches the model one task. Its **description** decides when the
> model uses it; its **steps** say what to ask, which file to write, which command to run, what to check and what to
> report. A skill contains no science: the science is in the driver it calls.

## Where skills live

```
.claude/skills/
  plot-pdfs/SKILL.md          epump-run/SKILL.md        l2-sensitivity/SKILL.md
  pdf-correlation/SKILL.md    epump-optimize/SKILL.md   epump-analysis/SKILL.md
  experiments/SKILL.md        update/SKILL.md           dragonwell/SKILL.md
  dragonwell-scan/SKILL.md    dragonwell-errorset/SKILL.md  dragonwell-lhapdf/SKILL.md
  pds-to-lhapdf/SKILL.md      hessian-tolerance/SKILL.md  hessian-rescale/SKILL.md
```

The plugin manifest points Claude Code to this folder (`"skills": "./.claude/skills/"`). For users the skills appear
as `/cteq-active:<skill>`, and the model also uses them by itself when a request matches. Codex receives the same
files by path from the launcher.

## Anatomy of `SKILL.md`

```markdown
---
name: pdf-correlation
description: Map the correlation between two PDF flavors of a Hessian set (LHAPDF or CTEQ .pds) over the (x1, x2)
  plane … Use when the user asks for the correlation between flavors, between two x regions of a PDF, or for a
  PDF-PDF correlation map or surface plot.
---

# pdf-correlation

Goal: correlation maps made by the tested driver, looked at, and explained with the numbers it printed.

## Steps
1. Ask for what is missing: the set, the flavor pairs, Q …
2. Write corr.json in the project from `active-examples pdf_correlation.json` …
3. Check: `active-pdf-corr corr.json --dry-run`.
4. Run it: `active-memory exec --kind pdf-correlation … -- active-pdf-corr corr.json`.
5. Open the PNGs and check …
6. Report: the files, and what stands out quoting the printed table …
```

| Part | Role |
| --- | --- |
| `name` | The skill's name (`/cteq-active:pdf-correlation`). Changing it breaks users' habits: it follows the deprecation rule ([10](10_testing_and_releases.md)) |
| `description` | **Always visible to the model**; the rest is read only when the skill is chosen. Say what it does, with the words users use, and end with "Use when …". Say what it is not, if another skill is close |
| Goal | One line: what a good result is |
| Steps | Ask → write the configuration → dry run → run through `active-memory exec` → look at the output → report |
| Limits | What the model must not do: compute by hand, present a trivial result as a finding, guess paths |

## Good practice

- **Ask, do not guess** scientific inputs: set locations, eigenvector order, Q, observable values.
- **One configuration file per run, in the project**, from an example (`active-examples <name>`). For a follow-up,
  edit only what the user asked; the file is the user's record of the settings.
- **Dry run first** when the driver offers it: it validates the input without computing.
- **Always look at the figure** before describing it.
- **Report from the outputs**: files written, settings, numbers quoted from the tables the driver printed.
- **Point to the docs** (`docs/<topic>.md`) for formats and methods instead of repeating them in the skill; keep the
  skill short, since every word costs context when it is loaded.
