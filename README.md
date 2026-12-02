# CTEQ-AInalysis v1.0.0

Welcome to CTEQ-AInalysis for Claude Code and Codex. Authors are Elser Lopez, Claude, and Codex.

| Available skill | What you can ask for |
| --- | --- |
| `plot-pdfs` | Compare LHAPDF sets at a chosen scale, including uncertainty bands and ratios. |
| `epump-analysis` | Plot a correlation cosine or L2 sensitivity from matched eigenvector inputs. |

Open the project in Claude Code to see the welcome message. For Codex, first run `sh setup-skill-discovery.sh` from the project root to register the skills and welcome hook. The message appears when you start or resume a session with project hooks enabled.

The agent prepares inputs and runs deterministic Python drivers. The ePump driver uses supplied member values and requires external chi-squared inputs for L2.

## Combine with an existing tutorial agent

### Ask Claude Code to install from a repository link

Open Claude Code in the `PDFPlot` folder where you completed the tutorial. Paste the prompt below, replacing `<NEW_REPOSITORY_URL>` with the URL of the **CTEQ-AInalysis** repository. Your existing folder stays the working project.

```text
Add CTEQ-AInalysis from <NEW_REPOSITORY_URL> to this PDFPlot project.
Download it into a temporary directory, inspect combine-tutorial.py,
and run it with my current PDFPlot folder as the target.

Preserve my plotting skill, PDF sets, configurations, and local edits.
If a file conflicts, show me the conflict before changing it.

Update my existing welcome message to list plot-pdfs and epump-analysis.
Include the CTEQ-AInalysis version, its authors, and the basic PDF plotting
tutorial link. Keep the rest of my welcome content.

Verify that both skills are discoverable and that the ePump driver starts.
Show me how to invoke each skill from this folder.
```

### Run the installer yourself

If you built a `PDFPlot` agent using the [basic PDF plotting tutorial](https://github.com/eladolfos/Agentic_PDF_Plot_Tutorial), run this command from the CTEQ-AInalysis directory. Replace the path with the folder containing your agent’s `.claude/skills/plot-pdfs/SKILL.md`.

```sh
python3 combine-tutorial.py "/path/to/PDFPlot"
```

Reopen your PDFPlot project in Claude Code or Codex. Its existing plotting workflow and the new `epump-analysis` skill are available together. The installer adds the ePump drivers and input guide, registers the skills for Codex, and flags conflicting files before installation.

## Project layout

Python drivers and calculations live in `src/`. Place unpacked LHAPDF sets in `pdfsets/` as shown in `pdfsets/README.txt`. Agent procedures live in `.claude/skills/`, example inputs in `examples/`, and numerical tests in `tests/`. Run commands from the project root.

## Setup and examples

Create the tutorial environment with `conda create -n pdfplot -c conda-forge python=3.11 lhapdf numpy matplotlib`, then run `conda activate pdfplot`. Open this directory in Claude Code. `CLAUDE.md` loads the shared agent instructions, and `.claude/skills/` supplies the PDF and ePump procedures. For a PDF comparison, provide set locations and ask the agent to make a plot; it creates a configuration and runs `python src/run_plot.py plot.json` as in the tutorial.

For the ePump examples, from this directory:

```sh
python -m unittest discover -s tests
python src/run_epump_plot.py examples/correlation.json
python src/run_epump_plot.py examples/l2.json
```

The examples contain invented values only; their plots are not scientific results. The driver saves images relative to the JSON file. It uses Matplotlib's noninteractive backend.

## Prepare inputs

Provide a CSV with `x,member_0,member_1,member_2,...` columns and increasing x in (0, 1]. Each row contains the same PDF flavor at the same Q for the central member and all eigenvector members. Give the observable values in `observable_members` in the JSON in exactly the same member order, with the central value first and members 1/2, 3/4, etc. forming eigenvector pairs. Use total dataset chi-squared values for L2, evaluated for the same fit, eigenvectors and tolerance as the PDF members. Correlation can use any corresponding observable. Set `quantity` to `correlation` or `l2`, and set `pdf_csv`, `output`, and an informative `title` (including flavor, Q, and dataset). Paths are relative to the JSON file.

For each pair, the code uses delta = (member 2 − member 1)/2, as in `EVsets::CalcL2Sensitivity` in ePump. Correlation is the dot product of PDF and observable deltas divided by both norms. Signed L2 is the dot product divided by the PDF norm; it is in the supplied total chi-squared convention, with no per-point or confidence-level rescaling. A vanishing PDF norm is undefined; a vanishing observable norm makes correlation undefined but L2 zero. Undefined points appear as gaps. Replica, symmetric-Hessian, mismatched eigenvector, and alpha-s variations are not supported. Verify provenance and member ordering before interpreting results.
