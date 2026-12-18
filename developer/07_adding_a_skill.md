# 07 · Adding a skill

> **Key idea.** A new capability is a **driver** (tested, deterministic) plus a **command** that runs it, a
> **skill** that tells the model how to use it, an **example** input, **tests** and **documentation**. The model only
> learns the skill; everything that computes is written and checked by people. `pdf-correlation` (v1.6.0) is the
> worked example below.

> **A DragonWell program is not a skill.** DragonWell lists its programs in its catalog (`PROGRAMS.json`, published on
> HPCC with its images and guides); the `dragonwell` skill and `active-dw-programs` run any program of it. A new
> DragonWell program is an entry and a guide in DragonWell ([docs/dragonwell_programs.md](../docs/dragonwell_programs.md)).
> Code in aCtive only for checks the entry cannot express (`check_runfolder.PROGRAMS`) or a workflow of several runs.

> A shorter walk-through for newcomers, with a small `.dta` reader as the example: [docs/tutorials/add_a_skill](../docs/tutorials/add_a_skill/README.md).

## Checklist

| # | Step | Files (`pdf-correlation`) |
| --- | --- | --- |
| 1 | Validate the method against reference code before writing the driver | LHAPDF `PDFSet::correlation`, ePump `CalcCorrelation` |
| 2 | Write the driver in the `src/` folder of what it is built on | `src/plot/run_pdf_correlation.py` |
| 3 | Add the command | `bin/active-pdf-corr` |
| 4 | Add an example input | `examples/pdf_correlation.json` |
| 5 | Write the tests | `tests/test_pdf_correlation.py` |
| 6 | Write the skill | `.claude/skills/pdf-correlation/SKILL.md` |
| 7 | Document the method, format and validation | `docs/pdf_correlation.md` |
| 8 | List it where users and the model see it | `README.md` (skills table), `AGENTS.md` (skills and commands), `.claude/hooks/welcome.py` |
| 9 | CHANGELOG under `[Unreleased]`, then a MINOR release | `CHANGELOG.md`, `tools/release.py` |

## 1–2. The driver

A driver is a plain Python script that reads one configuration file and writes results in the user's project.

- **Configuration in, files out.** Read JSON (or ePump-style `.in`), validate every key and refuse unknown ones with
  a clear message (`ConfigError`). Offer `--dry-run`.
- **Deterministic.** Tables written with `%.10e`, in a fixed order, no timestamps in results.
- **Paths.** Relative paths are relative to the configuration file; outputs go to the project, never to the agent
  folder.
- **Imports.** No packages or relative imports: add sibling `src/` folders to `sys.path` from the driver's own
  location. Heavy libraries (LHAPDF, NumPy, Matplotlib) only in drivers that run in the conda environment.
- **Figures** through `src/plot/figstyle.py`, written with `figure_data/<figure>.data.json` ([08](08_conventions.md)).
- **Print what the model should quote**: a short table of the key numbers (the correlation driver prints cos φ at
  x = 0.001, 0.01, 0.1, 0.5), so the report comes from the driver.

## 3. The command

```bash
#!/bin/bash
# Correlation between PDF flavors over the (x1, x2) plane: active-pdf-corr corr.json [--dry-run]
set -e
source "$(dirname "$(readlink -f "$0" 2>/dev/null || echo "$0")")/_common.sh" 2>/dev/null || source "$(dirname "$0")/_common.sh"
active_env_python
exec "$PY" "$ACTIVE_ROOT/src/plot/run_pdf_correlation.py" "$@"
```

`_common.sh` finds the agent folder and the Python of the conda environment. Leave out `active_env_python` if the
driver needs only the standard library. Make it executable (`chmod +x`) and add the command name to the list in
`AGENTS.md`. What the commands are and how they reach the session: [01](01_architecture.md#the-commands-in-bin).

## 4. The example

A small, working input that runs with the PDF sets bundled in `pdfsets/` (`${ACTIVE_ROOT}/pdfsets`). Users and the
model copy it with `active-examples pdf_correlation.json`.

## 5. Tests

- Configuration checks that need only the standard library (they run everywhere).
- Agreement with the reference (to 10 decimals against LHAPDF, for the correlation).
- Properties: symmetry, diagonal = 1, refusing replica sets.
- A full run in a temporary folder, run twice: **byte-identical tables**.
- Tests that need LHAPDF are skipped outside the conda environment; tests never write to `~/.active`
  ([10](10_testing_and_releases.md)).

## 6. The skill

See [06](06_skills.md). Write the description with the words users will use ("correlation between flavors",
"surface plot"), and say when to use a neighbouring skill instead. The run goes through
`active-memory exec --kind <skill> --input <config> --output <main output> -- <command>`, so it is recorded.

## 7–9. Documentation and release

`docs/<topic>.md` explains the method with its formula, the input keys, the outputs and how it was validated. Add the
skill to the README table with a link to the doc, to `AGENTS.md` and to the welcome message. Describe the change under
`## [Unreleased]` in `CHANGELOG.md`. A new skill is a MINOR release.

Before releasing: run the full suite and `claude plugin validate .`, then start a session in a test project and ask
for the task in plain words, to check that the model picks the skill.
