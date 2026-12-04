---
name: epump-run
description: Run a real ePump update (the C++ ePump 2.0 code in its Apptainer image on MSU HPCC) from an analysis .in file — updated observables, PDF uncertainties and chi2, optional updated PDF sets, alpha_s update, LM scans and L2 sensitivity. Use when the user asks to run ePump, update PDFs or alpha_s with new data, or run ePump on MSU HPCC.
---

# epump-run

Goal: an ePump result produced by `src/epump/run_epump_C.py` and the container, reported from the tables it wrote. Never compute ePump quantities yourself.

1. **Collect the inputs.** For each dataset: the `.data` and `.theory` files (same base name), number of observables, error type (1–3) and weight. The number of eigenvector pairs N (the `.theory` file must hold 2N+1 members). For a PDF update: the CTEQ `.pds` prefix (`PDF_TYPE = C`) or the LHAPDF set folder (`PDF_TYPE = L`); otherwise `PDF_TYPE = N`. Ask for anything missing; never guess files, N, weights or tolerances. If the user already has a classic ePump `.in`, use `EPUMP_IN` instead of inline settings.
2. **HPCC connection.** ePump runs on MSU HPCC with the image stored there. If `python3 src/epump/hpcc_epump.py status` shows no saved folder or a closed session, ask the user to open the SSH connection (command in `AGENTS.md`; they type it, you never handle passwords) and for the image folder (suggest `/mnt/research/CT25NLO`), then run `python3 src/epump/hpcc_epump.py connect --folder <folder>`. Report the image path and SHA-256 it prints. (Without HPCC, `src/epump/run_epump_C.py` can run locally with a `.sif` or a Docker tag in `SIF`.)
3. **Write the analysis `.in`** starting from `examples/epump_C.in` (it documents every key). For a change request, edit the existing file and change only what was asked. Use a new `OUTPUT_DIR` per analysis.
4. **Check the memory, then validate:** `python3 src/core/memory.py find-same path/to/analysis.in` shows earlier runs of the same analysis (same settings and input contents) with their chi2; tell the user before running it again. Then `python3 src/epump/hpcc_epump.py run path/to/analysis.in --dry-run` (validates here, then again on HPCC). Fix the reported problems with the user (missing files, member count, ePump's 80-character path limit, options that need `PDF_TYPE = C`).
5. **Run:** `python3 src/epump/hpcc_epump.py run path/to/analysis.in`. It copies the `.in` and its inputs to HPCC, runs on a development node, and copies `OUTPUT_DIR` back. With `SLURM = True` it submits with `sbatch` and prints the job ID; when the job ends run `python3 src/epump/hpcc_epump.py fetch path/to/analysis.in`. Do not resubmit to check on a job: use `fetch` or `squeue`. Every run (also failed ones) is recorded automatically in the local memory; `fetch` records SLURM runs.
6. **Report** from `OUTPUT_DIR`: `epump_chi2.tsv` (old/new chi2 per dataset), `epump_observables.tsv` (old/new theory and PDF error per point), `epump_alphas.tsv` if any, figures, `outPDFs/` if PDFs were updated. Quote the numbers; give the output folder and `manifest.json` (input checksums) for provenance. If it fails, show the end of `run_epump.log` and `epump.out`.

Limitations (ePump itself): `L2_SENSITIVITY`, `LMSCAN_PDF` and the alpha_s update need CTEQ `.pds` PDFs; datasets with `data? = N` are not supported by ePump's reader (use `Y` with weight 0). The same `.in` and inputs always give byte-identical tables.
