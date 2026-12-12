# How long runs take on MSU HPCC

`active-runtimes` keeps SLURM's own times of the container runs (DragonWell fits, error sets, chi2 scans, ePump run folders), and the averages are shown before the next run is sent.

```sh
active-runtimes show [--program PDFEVSet]     # every recorded job and the averages per program
active-runtimes collect [FOLDER ...]          # record the jobs of the run folders here (or those given)
```

## Where the times come from

- **The time is SLURM's.** `sacct` gives `Elapsed`, CPUs, memory, time limit and state. `active-hpcc fetch <folder>` records the folder's job by itself, and `collect` records jobs fetched before this existed.
- **The details come from the run folder's files:**
  - fits (`PDFFit_Minuit2`): the passes, counted from the `Initial Chi2 … Final Chi2` lines, and the free parameters;
  - error sets (`PDFEVSet`): the Hessian iterations (from the last `iter K dmeas` line), the members (`.dat` files) and the free parameters;
  - every DragonWell program: mc.
- **One row per job.** The rows are kept in `~/.active/runtimes.tsv`, one per job, sorted by job ID, for all projects.
- **Reference runs.** `show` adds the group's reference runs in `src/runtimesDB/hpcc_runtimes.tsv` of aCtive.

## What is averaged

Only jobs that ended by themselves are averaged. A job stopped at its time limit (`TIMEOUT`) or cancelled is listed but not averaged.

**SLURM marks every DragonWell job `FAILED` with exit code `1:0`, even when it finished**, because DragonWell's programs end with `return 1`. For DragonWell programs, `1:0` therefore counts as finished.

For each program `show` gives:
- the number of finished runs;
- the mean, minimum and maximum time;
- the CPUs and free parameters of those runs;
- for fits, the hours per pass;
- for error sets, the hours per Hessian iteration (the whole job divided by its iterations, so the members are included);
- a suggested `TIME` of at least 1.5 times the longest run, rounded up to the hour.

## Before sending

`active-run check`, `active-dw-scan prepare` and `submit` print the line after `Resources:`. If the run card's `TIME` is shorter than the longest earlier run, they warn. The skills that send DragonWell runs put this line in the "Before sending to HPCC" block.

```
Resources: SLURM job, 70 CPUs, 64G memory, time limit 72:00:00 (3 days): the job is stopped at that limit
Earlier runs of PDFEVSet on HPCC: 1 finished, mean 10.54 h (min 10.54, max 10.54 h; 70 CPUs; 33 free parameters); 1.51 h per Hessian iteration (whole job / iterations). Suggested TIME at least 16:00:00 (1.5 x the longest)
```

The time grows with the number of free parameters, the data sets and, for an error set, the number of Hessian iterations, which is not known in advance. Compare with runs of the same kind.

## The reference runs (December 2026)

| Job | Program | Run | CPUs | Time | Details |
| --- | --- | --- | --- | --- | --- |
| 22755524 | PDFFit_Minuit2 | mc = 1.05 | 64 | 7.13 h | 33 free parameters, 3 passes |
| 22755547 | PDFFit_Minuit2 | mc = 1.1 | 64 | 7.25 h | 33 free parameters, 3 passes |
| 22767067 | PDFFit_Minuit2 | mc = 1.15 | 64 | 7.40 h | 33 free parameters, 3 passes |
| 22768365 | PDFEVSet | mc = 1.05 | 70 | 10.54 h | 33 free parameters, 7 Hessian iterations, 67 members |

To add the group's newer runs to the reference (developers), run `ACTIVE_HOME=<empty folder> active-runtimes collect <folders>` and copy the rows into `src/runtimesDB/hpcc_runtimes.tsv` with `source` set to `reference`.
