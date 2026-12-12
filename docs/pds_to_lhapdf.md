# CTEQ `.pds` tables to an LHAPDF set

`active-pds2lhapdf` turns the `.pds` tables of a fit (the central member and the eigenvector members, `PREFIX.00.pds`, `.01`, …) into an LHAPDF set (`NAME/NAME.info` and `NAME_0000.dat`, …). It is a Python port of DragonWell's `p2lFullSet`. It needs neither DragonWell nor a container, and its `.dat` files are byte-identical to DragonWell's.

```sh
active-pds2lhapdf ~/fits/CT18up --name CT18up            # PREFIX.NN.pds in the folder (prefix found)
active-pds2lhapdf ~/fits/CT18up --prefix CT18ev --name CT18up --out ~/pdf_sets
active-pds2lhapdf pdslist.txt --name CT18up               # one .pds path per line, in member order (as p2lFullSet)
active-pds2lhapdf ... --cl 68                             # ErrorConfLevel (default 90, CTEQ)
active-pds2lhapdf ... --as-dragonwell                     # the .info exactly as DragonWell writes it
```

Then `export LHAPDF_DATA_PATH=<out>:$LHAPDF_DATA_PATH`, or copy the set folder into LHAPDF's data folder. aCtive's plotting tools also read `.pds` sets directly, without a conversion (`plot-pdfs`, `pdf-correlation`).

## What it computes

Exactly what `p2lFullSet` does: `util/p2lFullSet.C` reads each `.pds` with `pdsReader` and calls `HoppetInterface::OutputLHAPDFTable` in its CTEQ-input mode.

- **PDFs.** `pdsReader::xfxQ` of each member's table, which is CTEQ's own interpolation (the same port, `src/epump/l2_dta.py`, that the L2 engine uses). It is evaluated on DragonWell's fixed grid: 180 x points from 9.26 × 10⁻¹⁰ to 1, and three Q subgrids, 1.295–1.3, 1.3–4.75 and 4.75–10⁵ GeV.
- **α_s.** `AlphaS_MZ` is the α_s(M_Z) of the `.pds` header. `AlphaS_Vals` is `pdsReader::CT14Alphas(Q)`: the α_s table of the `.pds` file (the third column of the Q table), interpolated at each `AlphaS_Qs`.

### Never use the `.txt` files of the CTEQ fitting code for α_s

The CTEQ fitting code writes a `PREFIX.NN.txt` beside each `.pds`. It contains a section "For info file for sub" with `AlphaS_Qs` and `AlphaS_Vals`. Those `AlphaS_Vals` are **not** a running coupling: they hold one constant per Q subgrid, the α_s at the top of that subgrid.

For CT18ev.00 they are 0.3777 up to 1.3 GeV, 0.21576 from 1.3 to 4.75 GeV (α_s(4.75)), and 0.05780 from 4.75 GeV to 10⁵ GeV (α_s(10⁵ GeV)). A `.info` copied from them gives α_s(M_Z) = 0.0578. The `.pds` file holds the right values, and this tool reads only the `.pds`.

## The `.info`: where it differs from DragonWell

DragonWell writes some values of the `.info` as constants. Here they come from the set; `--as-dragonwell` writes DragonWell's constants, for comparisons.

| Key | DragonWell | `active-pds2lhapdf` |
|---|---|---|
| `NumMembers` | always 59 | the number of members given (CT18up: 57) |
| `MUp`, `MDown`, `MStrange`, `MCharm`, `MBottom`, `MTop` | 0.001, 0.001, 0.2, 1.3, 4.75, 172 | the quark masses of the `.pds` header; mc, mb, mt from DragonWell's `Config.yml` (`--config`, or `Config.yml` beside the `.pds` files) or `--mc`/`--mb`/`--mt` |
| `OrderQCD`, `AlphaS_OrderQCD` | 2 | the order in the `.pds` header minus one (3, NNLO → 2) |
| `ErrorConfLevel` | 90 | `--cl`, 90 by default |
| `AlphaS_Vals` | from the last member (each member rewrites the `.info`) | from the central member |

The `.dat` files are the same in both modes.

The command prints the `ErrorConfLevel` used and a line naming the keys where its `.info` differs from DragonWell's (for CT18up: `NumMembers 57 (DragonWell writes 59)`); the agent reports both. A set already made by DragonWell (`p2lFullSet`, or a fit's `mypdf_bestfit`) always says `NumMembers: 59`, `MCharm: 1.3000`, `MBottom: 4.7500` and `ErrorConfLevel: 90`, whatever the set is.

## The masses of DragonWell's `.pds` files

**The `.pds` files written by DragonWell (a fit's `mypdf_bestfit.pds`, an error set's `newpdf.NN.pds`) always say `1.300  4.750  172.000` in their header, whatever masses the fit used.**
- `pdsReader`'s constructor sets these masses (`pdsReader.C`, `amass[4] = 1.300`, …). The table that DragonWell writes is built in memory (`HoppetInterface::PrepareCTEQTable`), and nothing sets its masses, so `OutputPDF` writes the constructor's values.
- The masses of the header are not used in any computation, in DragonWell or in ePump: they are only read and written. The PDFs and α_s in the tables are those of the fit's masses.
- The masses of the fit are in its `Config.yml` (`QCDParameter: mc, mb, mt`).

`active-pds2lhapdf` therefore takes mc, mb and mt from a `Config.yml` beside the `.pds` files (a DragonWell run folder) or given with `--config`. When it does, it prints a note naming the header values it replaced.

Without a `Config.yml`, and when the header says 1.3, 4.75, 172, it warns that DragonWell writes these for every fit. `active-dw-errorset finish` also takes the masses of the folder's `Config.yml`.

**For a DragonWell set, use DragonWell's own `.dat` files** and correct only their `.info` with `active-dw-info` ([`dragonwell_lhapdf.md`](dragonwell_lhapdf.md); `active-dw-errorset finish` does it for error sets). DragonWell writes those from HOPPET's evolution, and the `.pds` files are an interpolated table of the same PDFs.

Converting the `.pds` files again gives PDFs within 0.3 % of the `.dat` files. This was measured on the error set of a fit with mc = 1.05, for 10⁻⁵ < x < 0.8. The largest differences are just above the bottom threshold, and the b quark exactly at Q = 4.75 GeV is not comparable.

`active-pds2lhapdf` is for sets that exist only as `.pds` tables, such as those of the CTEQ fitting code.

## Limits it inherits from DragonWell

- **The Q grid is fixed.** It starts at 1.295 GeV and is split at 1.3 and 4.75 GeV, the CT18 values of Qini, mc and mb. LHAPDF interpolates within each subgrid, so a heavy-quark threshold should sit on a split.
  - If mc or mb lies **inside** the grid but not on its split, the tool warns: the threshold falls inside a subgrid. Fits with mc below Qini, such as mc = 1.05 or 1.1 with Qini = 1.295, are not affected.
  - If the tables start above 1.295 GeV, the lowest Q are extrapolated, and the tool warns.
- `MZ` is 91.1876, `SetIndex` 14000 and `Reference` a placeholder, as in DragonWell.

## Validation

`tests/test_pds2lhapdf.py` compares the tool with DragonWell (image `dragonwell_v1.0.3.e-beta.1`, `p2lFullSet` on the 57 members of CT18up, 2026-12-12). With `L2_SET_DIR` pointing to CT18up, members 0, 1 and 56 and the `.info` written with `--as-dragonwell` must have the sha256 of DragonWell's files.

When the tool was built, all 57 `.dat` files and the `.info` were byte-identical. Python took 35 s for the 57 members.

To repeat the comparison with the image:

```sh
for i in $(seq -w 0 56); do echo /pds/CT18ev.$i.pds; done > out/pdslist.txt
docker run --rm --platform linux/amd64 -v <CT18up>:/pds:ro -v $PWD/out:/work -w /work \
  dragonwell:v1.0.3.e-beta.1 p2lFullSet pdslist.txt CT18up
active-pds2lhapdf <CT18up> --name CT18up --out py --as-dragonwell
for f in out/CT18up_*.dat out/CT18up.info; do cmp "$f" "py/CT18up/$(basename $f)"; done
```

On HPCC the same program is `apptainer exec <DragonWell image> p2lFullSet pdslist.txt NAME`.
