---
name: epump-optimize
description: Optimize the Hessian eigenvectors of a CTEQ PDF set for chosen observables with ePump 2.0's C++ OptimizePDF (in its container, on MSU HPCC or locally) — a rotated set of .pds members whose first eigenvectors carry the PDF uncertainty of, e.g., a Higgs cross section or a distribution, with tables of each eigenvector's share. Use when the user asks to optimize eigenvectors or error PDFs, reduce a Hessian set to a few eigenvectors for an observable, or run ePump's optimization.
---

# epump-optimize

Goal: an optimized `.pds` set and its tables, produced by `src/epump/run_optimize_C.py` (command `active-optimize`) with ePump's `OptimizePDF` in the container. Never compute eigenvalues, shares or rotations yourself; report the tables the driver wrote. The method, the outputs and the limitations are in `docs/epump_optimization.md` (agent folder); read it before answering questions about them.

This is not an ePump update: no data are used and the PDF uncertainty of the observables does not change. For an update with new data use the skill `epump-run`.

1. **Ask the user for the inputs, one message, and wait for the answers.** Never guess a file, a path or a number:
   - **The Hessian PDF set as CTEQ `.pds` members** (`NAME.00.pds` ... `NAME.2N.pds` in one folder): the folder and the name, i.e. the prefix for `PDF_IN`. An LHAPDF set is not enough: `OptimizePDF` needs `.pds` members, and ePump's converter (`l2pFullSet`) is broken in the image. If the user only has LHAPDF, say so and stop.
   - **N, the number of eigenvector pairs** (members = 2N+1; CT18 has 29 pairs).
   - **The observables:** for each one, its `.theory` file in ePump's format (one `Data :` block per member, computed with this same set) and its number of points. No `.data` file is needed. Several observables are optimized together; to describe one observable with few members, optimize for it alone.
   - **Where to run:** MSU HPCC (default) or a local image (`EPUMP_SIF`: a `.sif`, or a Docker tag such as `epump:2.0.1`).
   - Optionally a name for the optimized members (`PDF_OUT_NAME`, default `NAME_opt`).
2. **Check what you were given** before writing anything: list the `.pds` folder (count the members: 2N+1, numbered 00 to 2N) and count the `Data :` blocks of each `.theory` file (also 2N+1). Report a mismatch to the user instead of changing N.
3. **HPCC connection** (if running there): as in the skill `epump-run`. `active-hpcc status`; if needed, the user opens the SSH session themselves (command in `AGENTS.md`), then `active-hpcc connect --folder <folder>`.
4. **Write the `.in`** in a new folder of the project for this optimization, starting from `examples/epump_optimize.in` in the agent folder (`active-examples epump_optimize.in <name>/` copies it there). Fill `N_EV_PAIRS`, `PDF_IN`, one `OBSERVABLE = path n_points` line per observable (paths start at the folder: `../` for data elsewhere), `PDF_OUT_NAME` if given, and `OUTPUT_DIR = results`. For a change request, edit the existing file and change only what was asked.
5. **Check the memory, then validate:** `active-memory find-same opt.in` lists earlier runs of the same optimization (same set, observables and file contents); tell the user before running it again. Then validate with `active-hpcc run opt.in --dry-run` (HPCC) or `active-optimize opt.in --dry-run` (local). Fix the reported problems with the user.
6. **Run:** Before it, in a block headed `🟡 **Before sending to HPCC**`, give the user the full path of the local folder (or `.in` file and its inputs) that will be sent to HPCC and wait for their approval. `active-hpcc run opt.in` (with `SLURM = True`, `active-hpcc fetch opt.in` when the job ends) or `active-optimize opt.in`. Runs are recorded in the memory automatically.
7. **Report** from `OUTPUT_DIR`:
   - `epump_optimize_eigenvalues.tsv`: the share of the first eigenvectors and `residual_max`, the largest fraction of PDF variance that any point still has outside the first i eigenvectors. Say how many optimized eigenvectors leave less than 1% (the driver prints it).
   - `epump_optimize_fractions.tsv` when the user asks which eigenvector carries which observable or bin.
   - The optimized members `outPDFs/<name>.00-2N.pds` (00 is the unchanged central set), the figures in `figures/` (ePump labels them "CT18NNLO" whatever the set is; say so if you show them), and `manifest.json` for provenance.
   If it fails, show the end of `run_optimize.log` and `epump.out`.

Limitations: CTEQ `.pds` sets only; figures only at Q = 100 GeV; the same input always gives byte-identical tables and members. Other C++ programs of the image (`l2pFullSet`, `WriteFiles`, ...) are not available through aCtive; `docs/epump_optimization.md` says why.
