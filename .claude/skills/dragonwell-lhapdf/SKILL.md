---
name: dragonwell-lhapdf
description: Check and correct the .info of an LHAPDF set that DragonWell wrote itself (.dat files already there; no conversion) — a fit's mypdf_bestfit, an error set's newpdf, or p2lFullSet's output — with active-dw-info. DragonWell's .info always says NumMembers 59, MCharm 1.3, MBottom 4.75, MTop 172, OrderQCD 2 and ErrorConfLevel 90 whatever the run used. Use when the user wants to use, share, check or plot a DragonWell set as LHAPDF, asks whether its .info is right, or after fetching a DragonWell fit. For a set that exists only as .pds files, use pds-to-lhapdf.
---

# dragonwell-lhapdf

Goal: a DragonWell LHAPDF set whose `.info` agrees with the run, made by `active-dw-info` from DragonWell's own `.dat` files, which are never converted again. Never edit an `.info` by hand. Details: `docs/dragonwell_lhapdf.md`.

1. **Which folder.** Ask for the DragonWell run folder that holds `NAME.info` and `NAME_0000.dat` (a fit: `mypdf_bestfit`; an error set: `newpdf`, then use `active-dw-errorset finish`, which does this and checks the log too). Its `Config.yml` must be there: it holds the masses and the order the run used. Without it, say that the masses cannot be checked and ask the user for them.
2. **Check:** `active-dw-info check <folder> [--prefix NAME]`. It compares the `.info` with the folder:
   - `NumMembers` with the number of `.dat` files;
   - `MCharm`, `MBottom`, `MTop` with mc, mb, mt of `Config.yml`;
   - `OrderQCD` and `AlphaS_OrderQCD` with `EvolveOrder - 1` and `AlphaSOrder - 1`;
   - `ErrorConfLevel` with the error set's `Tolerance` (100 is CTEQ's 90 % CL).
   **Tell the user every line under "Wrong in DragonWell's .info"**, with the value DragonWell wrote and the right one. For example: "the `.info` says MCharm 1.3, but the fit used mc = 1.05 (Config.yml)". Say that these are labels: DragonWell computed the PDFs with the run's masses.
3. **What the `.info` cannot fix.** Report every `warning:` in its words:
   - mc or mb inside DragonWell's Q grid but not on its splits (1.3, 4.75 GeV): the threshold falls inside a subgrid of the `.dat` files;
   - a `Qini` other than 1.295: the grid always starts at 1.295.
   Do not correct the `.dat` files yourself. Correcting them needs a change in DragonWell (`HoppetInterface::OutputLHAPDFTable`).
4. **The CL.** If `Tolerance` is not 100, ask the user for the confidence level and pass `--conf-level`. For a single member (a fit's central PDF), the CL does not apply.
5. **Fix:** `active-dw-info fix <folder> [--name SET] [--out DIR] [--conf-level CL]`. It writes a new set folder (default `<folder>/<folder name>/`) with the corrected `.info` and copies of the `.dat` files. DragonWell's own files are left as they are. Report the set folder and what it corrected. To use it: `LHAPDF_DATA_PATH=<the folder above it>`, or the `plot-pdfs` skill.
