# The `.info` of DragonWell's LHAPDF sets

DragonWell writes its PDFs as LHAPDF sets itself:

| Program | Set | Folder |
| --- | --- | --- |
| `PDFFit_Minuit2` (a fit) | `mypdf_bestfit.info`, `mypdf_bestfit_0000.dat` | the fit's run folder |
| `PDFEVSet` (an error set) | `newpdf.info`, `newpdf_0000.dat` … `newpdf_2N.dat` | the error set's run folder |
| `p2lFullSet` (`.pds` → LHAPDF) | `NAME.info`, `NAME_NNNN.dat` | where it ran |

The `.dat` files of a fit and of an error set come straight from DragonWell's evolution (HOPPET) with the run's masses, so they need no conversion. Converting the `.pds` files again would only add an interpolation (`docs/pds_to_lhapdf.md`).

The `.info`, however, is written by `HoppetInterface::OutputLHAPDFTable` with fixed values, whatever the run used.

## What is wrong, and how `active-dw-info` corrects it

| Key | DragonWell writes | Correct value, taken from the run folder |
| --- | --- | --- |
| `NumMembers` | 59 | the number of `NAME_NNNN.dat` files (a fit: 1) |
| `MCharm`, `MBottom`, `MTop` | 1.3, 4.75, 172 | `QCDParameter: mc, mb, mt` of `Config.yml` |
| `OrderQCD`, `AlphaS_OrderQCD` | 2 | `EvolveOrder - 1`, `AlphaSOrder - 1` (HOPPET's number of loops; 3 is NNLO, LHAPDF's 2) |
| `ErrorConfLevel` | 90 | `--conf-level`; 90 is CTEQ's CL for `Tolerance` 100. With another `Tolerance`, a warning asks for it |

The same fixed masses are in the header of every `.pds` file DragonWell writes (`1.300 4.750 172.000`). These masses are labels: no computation uses them, in DragonWell or in ePump.

```sh
active-dw-info check <run folder> [--prefix NAME]        # report only
active-dw-info fix   <run folder> [--name SET] [--out DIR] [--conf-level CL]
```

- **Which set.** In an error-set folder `newpdf` is taken first (PDFEVSet also writes `mypdf_bestfit` there), then `mypdf_bestfit`, then the only set of the folder; `--prefix` chooses another.
- **What `fix` writes.** A new folder, `<run folder>/<folder name>/` by default, holding the corrected `.info` and copies of the `.dat` files with the new name. DragonWell's files are not changed. The same inputs give the same files.
- **Exit code.** `check` exits with 1 when something is wrong or a warning is printed, and with 0 when the `.info` agrees with the folder.

`active-dw-errorset finish` uses the same code for the error set it makes (`docs/dragonwell_errorsets.md`).

## What the `.info` cannot correct

DragonWell's LHAPDF Q grid is fixed: it starts at 1.295 GeV and is split at 1.3 and 4.75 GeV, the CT18 values of Qini, mc and mb. `check` warns when:

- mc or mb lies inside the grid but not on its split: the heavy-quark threshold falls inside a subgrid, where LHAPDF interpolates smoothly across it. mc below 1.295 (1.05, 1.1) is outside the grid and safe;
- `Qini` is not 1.295: the `.dat` grid still starts at 1.295.

Correcting these needs a change in DragonWell (`OutputLHAPDFTable`, `PrepareCTEQTable`, `pdsReader`), not in the `.info`.

## Example: the error set of a fit with mc = 1.05

```
newpdf.info: 67 member(s)
Wrong in DragonWell's .info (corrected in the new set):
  NumMembers: 59 -> 67  (67 newpdf_NNNN.dat file(s) in the folder (DragonWell writes 59))
  MCharm: 1.3000 -> 1.05  (mc of Config.yml)
note: ErrorConfLevel 90 kept (DragonWell's fixed value; Tolerance 100, CTEQ's 90 % CL)
```
