# DragonWell program: any program of DragonWell's catalog, one run (active-dw-programs new)

A run folder for one DragonWell program that has no workflow of its own in aCtive, e.g. `ConvertCTfitinp`
(`Parameters.yml` from a Fortran fit input). It is never made with `active-run new`: `active-dw-programs new
<program> <folder> --args "..." [--input <file>]` copies it and fills `run.in` from the program's entry in DragonWell's
catalog (`PROGRAMS.json` beside `IMAGES.json` on HPCC, published with DragonWell's images):

```
run.in          PROGRAM, ARGS, the image, EXIT_OK and the SLURM resources of the catalog;
                BIND and ENV of the data, grids and LHAPDF sets for a program whose entry says data: true
<inputs>        the files given with --input, copied in (refer to them in ARGS by their name)
template.json   the template and the program
```

`active-dw-programs show <program>` prints the entry (usage, arguments, files read and written, resources, what to
check after the run) and `active-dw-programs doc <program>` the program's guide in DragonWell. `active-run check
<folder> --files folder` checks the folder from the entry: the image has the program, the input arguments exist,
the output arguments do not overwrite a file, the files it reads are there. Run with `active-hpcc run <folder>`;
with `SLURM = True`, `active-hpcc fetch <folder>` when the job ends.

## What may change

| Parameter | Where | Allowed | Default |
| --- | --- | --- | --- |
| Arguments | `run.in` `ARGS` (`--args` of `active-dw-programs new`, or `--set "ARGS=..."`) | as in the program's usage; files relative to the run folder | none |
| Input files | the run folder (`--input`) | the files its input arguments and `reads` name | none |
| Resources | `run.in` `SLURM`, `CPUS`, `MEM`, `TIME` | `SLURM = False` only for short runs on the development node | the catalog's |

## What does not change

`PROGRAM` (another program is another folder), `EXIT_OK` (the catalog's normal exit codes), the BIND and ENV lines
of the data.

## Outputs (in the run folder)

What the entry lists under `writes` (`active-dw-programs show`), plus `run.sh`, `run.log` (or `run_<job>.out` with
SLURM) and `manifest.json`. Then do what the entry lists under `after`, and report from the files the program wrote.
