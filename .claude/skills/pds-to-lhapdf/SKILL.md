---
name: pds-to-lhapdf
description: Convert a CTEQ PDF set that exists only as .pds tables (the central member and the eigenvector members PREFIX.00.pds, .01, ..., e.g. CT18ev from the CTEQ fitting code) into an LHAPDF set (.info + .dat), with active-pds2lhapdf, a port of DragonWell's p2lFullSet. Use when the user asks to make an LHAPDF set, .info or .dat files from .pds files. For a set that DragonWell already wrote as .dat files (a fit's mypdf_bestfit, an error set's newpdf), use dragonwell-lhapdf instead: no conversion is needed.
---

# pds-to-lhapdf

Goal: an LHAPDF set made by `active-pds2lhapdf` from the user's `.pds` files, reported from what it printed. Never write a converter yourself. Never take α_s from the `.txt` files of the CTEQ fitting code: their `AlphaS_Vals` are one constant per Q subgrid, so α_s(MZ) would read 0.0578. Details: `docs/pds_to_lhapdf.md`.

1. **Which files.** Ask for the folder with `PREFIX.NN.pds` (or a list of `.pds` files in member order). Never guess it. If the folder also has DragonWell's `.dat` files with an `.info` (`newpdf_0000.dat`, `mypdf_bestfit_0000.dat`, or another `NAME_0000.dat`), stop: the set exists already, so use the `dragonwell-lhapdf` skill.
2. **Where the `.pds` come from.** The masses of the `.info` are taken from the `.pds` header. That is right for the CTEQ fitting code, which writes the masses it used. **DragonWell writes `1.300 4.750 172.000` in every `.pds` header whatever the fit used.** If the files come from DragonWell, or the user does not know, ask for the run's `Config.yml` (`--config`) or for mc, mb, mt (`--mc --mb --mt`). A `Config.yml` beside the `.pds` files is used by itself.
3. **The CL.** `ErrorConfLevel` is 90 by default, CTEQ's. Ask before using another (`--cl`).
4. **Run** in the project: `active-pds2lhapdf <folder> --name <set> [--prefix P] [--out <folder>] [--cl CL] [--config Config.yml]`. It takes about 0.6 s per member. Choose the set's name with the user; the default `--out` is the current folder, so give a folder of the project.
5. **Report** from its output:
   - the set folder, the members and α_s(MZ);
   - mc, mb, mt and where they came from (the `.pds` header, `Config.yml` or the command line);
   - the `ErrorConfLevel` line;
   - the line on how the `.info` differs from DragonWell's `p2lFullSet` (for example `NumMembers 57 (DragonWell writes 59)`);
   - every `note:` in its words, in particular a mass inside DragonWell's Q grid (a threshold inside a subgrid), and the reminder that DragonWell's headers always say 1.3, 4.75, 172.
   The run is recorded in the project memory. To use the set: `LHAPDF_DATA_PATH=<out>` or the `plot-pdfs` skill.
