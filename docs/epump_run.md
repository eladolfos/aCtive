# Running the C++ ePump update (`epump-run`)

`src/epump/run_epump_C.py` runs the real ePump 2.0 update, not a reimplementation, inside its container. It reads one analysis `.in` file; `examples/epump_C.in` documents every key. The driver uses only the Python standard library and runs on the host. It validates the inputs, writes the classic ePump input, a job file and `run_epump.sh` in `OUTPUT_DIR`, and runs `RunAnalysis` in the container.

The image is on MSU HPCC at `/mnt/research/CT25NLO/software/ePump_v2.0/src/` (`epump_v2.0.1.sif`); the CT25NLO group can read it. `src/epump/hpcc_epump.py` runs the analysis there from this computer. It copies the `.in` file and its inputs to `~/ePump/runs/<project>-<id>/<name>/` on HPCC, runs the driver on a development node and copies `OUTPUT_DIR` back:

```sh
# once per session; log in yourself (password/two-factor or SSH key)
ssh -o ControlMaster=auto -o 'ControlPath=~/.ssh/cm-%r@%h:%p' -o ControlPersist=8h -fN hpcc.msu.edu
active-hpcc connect --folder /mnt/research/CT25NLO     # finds the image, saves .epump_hpcc.json
active-hpcc run examples/epump_C.in --dry-run
active-hpcc run examples/epump_C.in
```

With `SLURM = True` in the `.in` file, the job is submitted with `sbatch`. Collect its results with `active-hpcc fetch examples/epump_C.in` when it ends. The agent asks for the HPCC connection and the image folder at the start of each session.

You can also run without HPCC. Set `export EPUMP_SIF=/path/to/epump_v2.0.sif`, or `export EPUMP_SIF=epump:2.0` for a local Docker image, then run `active-epump examples/epump_C.in`. Build the image from the ePump 2.0 repository with `bash container/build_sif.sh`.

The outputs in `OUTPUT_DIR` are:

- `epump_chi2.tsv`, with the old and new chi-squared per dataset.
- `epump_observables.tsv`, with the old and new theory and PDF error per point.
- `epump_alphas.tsv`, for alpha-s updates.
- `epump_results.root` and `epump.out`.
- Updated PDFs in `outPDFs/`.
- `manifest.json`, with checksums of every input and of the image.

Every run is also logged in `<project>/active_worklog/` and in `~/active_worklog/` on HPCC ([`memory_and_worklog.md`](memory_and_worklog.md)). The same `.in` file and inputs always give byte-identical tables. ePump's flavor codes (0 is the gluon, 21 is Rs) are compared with LHAPDF's in [`parton_numbering.md`](parton_numbering.md). The example uses ePump's ggHiggsXsec pseudo-measurement, which is not a physics result.
