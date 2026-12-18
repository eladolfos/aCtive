# DragonWell's programs: the catalog (`active-dw-programs`)

DragonWell describes its own programs in a catalog, `PROGRAMS.json`, kept in the DragonWell repository and published
on MSU HPCC beside the index of images, with the guide of each program:

```
/mnt/research/CT25NLO/software/DragonWell_v1.0.2.e/src/PROGRAMS.json
/mnt/research/CT25NLO/software/DragonWell_v1.0.2.e/src/docs/<guide>.md
```

aCtive reads it, so a new DragonWell program needs no new skill, template or code in aCtive: its entry and its
guide in DragonWell are enough. The `dragonwell` skill finds the program in the catalog, reads its guide, makes the
run folder from its entry, checks it, and runs it on HPCC after you approve the paths and resources.

## Ask for

- "What can DragonWell do?" or "Is there a DragonWell tool to convert a Fortran `.inp`?"
- "Convert `ppb16c.new` into a `Parameters.yml` with DragonWell."

## The commands

```sh
active-dw-programs list [--all]              # the programs of the image in use (--all: those of newer images too)
active-dw-programs find convert fortran inp  # the programs that match a request, best first
active-dw-programs show ConvertCTfitinp      # usage, arguments, files, resources, what to check after the run
active-dw-programs doc ConvertCTfitinp       # its guide in DragonWell
active-dw-programs new ConvertCTfitinp conv_ppb16c --args "ppb16c.new Parameters.yml" --input ~/fits/ppb16c.new
active-hpcc run conv_ppb16c                   # after the check; then active-hpcc fetch conv_ppb16c with SLURM
```

`new` copies the template `dragonwell/program` into a new run folder and fills `run.in` from the program's entry: the
program, its arguments (`--args`), the image in use (`active-dw-image`), the exit codes of a normal end (`EXIT_OK`)
and the SLURM resources. For a program that reads the data, grids or LHAPDF sets, it adds their `BIND` and `ENV`
lines. Each `--input` is copied into the folder. `--set TIME=00:10:00` changes a key of `run.in`.

A fit, a chi2 scan, an error set and its `.dta` files keep their own workflows (`dragonwell`, `dragonwell-scan`,
`dragonwell-errorset`): `new` refuses them and `show` says which one to use.

## What the catalog says of each program

| Field | Used for |
| --- | --- |
| `name`, `summary`, `keywords` | `find` and `list` |
| `since` | the first image that has it: `list` hides it for older images, `new` and `active-run check` refuse an older image |
| `usage`, `arguments` | `active-run check`: input arguments must exist, an output argument that exists is warned about (it is overwritten), too few arguments is an error |
| `reads` | files the run folder must have |
| `data` | `new` mounts the data, grids and LHAPDF sets |
| `exit_ok` | `EXIT_OK` in `run.in`: a normal end exits 0 in `run.sh`, so SLURM says `COMPLETED` |
| `resources` | `CPUS`, `MEM`, `TIME`, `SLURM` of the new folder |
| `doc` | `doc` |
| `after` | what the agent checks or fixes after the run, and reports |

Runs are recorded in the memory with the kind `dragonwell-<program>` (e.g. `dragonwell-convertctfitinp`), and their
SLURM times are kept by `active-runtimes` like those of the other DragonWell programs.

## Where the catalog is read

Over the SSH connection of `active-hpcc`, each time a command needs it; the last copy read is kept in
`~/.active/dragonwell_programs.json` (and the guides in `~/.active/dragonwell_docs/`) for when HPCC cannot be
reached. On HPCC, the run folder's check reads the catalog there. `ACTIVE_DW_PROGRAMS=<PROGRAMS.json>` and
`ACTIVE_DW_DOCS=<a DragonWell checkout>` use local copies instead.

## Adding a program (in DragonWell)

1. Write its guide in `docs/` of the DragonWell repository.
2. Add its entry to `PROGRAMS.json` (the fields above; `about` in the file explains them) and run
   `scripts/check_programs.py`.
3. Publish: `scripts/publish_hpcc.py <version>` with a new image, or `scripts/publish_hpcc.py --catalog` for the
   catalog and its guides alone.

aCtive's users see it from their next command. Only a program that needs checks of its own beyond what the entry
says (like the `.yml` files of a fit) or a workflow of several runs needs code in aCtive.
