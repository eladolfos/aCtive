# 09 · HPCC and ePump

> **Key idea.** ePump's C++ code runs in an Apptainer image stored in the group's folder on MSU HPCC. aCtive runs it
> from the user's computer over one shared SSH connection: it copies the input and everything it references, runs the
> image on a development node (or submits a SLURM job), copies the results back and records the run, with the image's
> SHA-256. The user logs in once; aCtive never handles passwords.

```mermaid
flowchart LR
    A["Project on the laptop<br/>analysis.in + inputs"] -->|scp over the shared SSH connection| B["HPCC ~/ePump/runs/&lt;project&gt;-&lt;id&gt;/"]
    B --> C["apptainer exec epump_v2.0.sif<br/>dev node, or sbatch (SLURM)"]
    C --> D["OUTPUT_DIR on HPCC"]
    D -->|copy back| E["Project: results, memory record, work log"]
    D --> F["~/active_worklog/ on HPCC"]
```

## Connection

The user opens one SSH master connection themselves (password and two-factor once):

```sh
ssh -o ControlMaster=auto -o ControlPath=~/.ssh/cm-%r@%h:%p -o ControlPersist=8h -fN hpcc.msu.edu
```

Every later `ssh`/`scp` of aCtive reuses it. `active-hpcc connect --folder /mnt/research/CT25NLO` finds the image and
saves the choice in `~/.active/hpcc.json`; the status line shows whether the connection is open.

## Running

`src/epump/hpcc_epump.py` (`active-hpcc run analysis.in`):

1. validates the `.in` locally;
2. copies it and every input it references to `~/ePump/runs/<project>-<id>/` on HPCC, mirroring the local layout so
   relative paths keep working;
3. runs this aCtive's `run_epump_C.py` there with the HPCC image (`SIF` replaced), on a development node such as
   `dev-amd20` (Apptainer works only on dev nodes), or submits it with `sbatch` when `SLURM = True` (then
   `active-hpcc fetch`);
4. copies `OUTPUT_DIR` back, records the run with the image's SHA-256, and writes the work log here and on HPCC.

An `.in` with `OBSERVABLE` lines runs the eigenvector optimization (`run_optimize_C.py`); L2 inputs run `run_l2.py`.

## The image and the shared software

The images are built by `~/Documents/ePump2.0/container/build_sif.sh` (linux/amd64, ROOT and LHAPDF from
Dragonwell's prebuilt packages) and stored in `/mnt/research/CT25NLO/software/ePump_v2.0/src/` (revisions 2.0 and
2.0.1). This folder is shared by the group, so the protection hook ([02](02_hooks.md)) refuses any deletion, move or
in-place change there from every session, also inside `ssh` commands.

## Locally

The same drivers run the image locally with Apptainer or Docker when the user has one
([`docs/epump_run.md`](../docs/epump_run.md)). L2 sensitivity also has a pure-Python engine (`l2_dta.py`, a line-by-line
port of ePump's readers) that gives the same numbers without the container.
