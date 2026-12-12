# runtimesDB

`hpcc_runtimes.tsv`: the group's reference SLURM jobs on MSU HPCC (one row per job, sorted by job ID), read by `src/container/runtimes.py` (`active-runtimes show`, and the `Earlier runs of …` line before a run is sent) together with each user's own `~/.active/runtimes.tsv`. Columns and how to add rows: `docs/hpcc_runtimes.md`.
