# Parton numbering: LHAPDF, ePump and CTEQ `.pds`

Three numberings meet in aCtive. They agree on the light quarks as seen by the user, and differ on the gluon and on
everything above 5:

| Parton | LHAPDF / PDG | ePump flavor code | CTEQ `.pds` table (internal) |
| --- | --- | --- | --- |
| gluon | **21** (0 also accepted) | **0** | 0 |
| d, u | 1, 2 | 1, 2 | **2, 1** (u stored first) |
| s, c, b | 3, 4, 5 | 3, 4, 5 | 3, 4, 5 |
| antiquarks | −1 … −5 | −1 … −5 | −2, −1, −3, −4, −5 |
| top | 6 | — | — |
| photon | 22 | — | — |
| uv, dv, s − s̄ | combinations | 6, 7, 8 | — |
| ratios (ū/uv, d̄/dv, ū/u, d/u, …) | — | 9–12, 14–20 | — |
| g/5 | — | 13 | — |
| Rs = (s + s̄)/(ū + d̄) | — | **21** | — |

The trap: **21 is the gluon in LHAPDF and Rs in ePump**, and 6–8 are top/combinations respectively.

## Where each numbering is used

| Where | Numbering | Notes |
| --- | --- | --- |
| `plot-pdfs` (`flavors` in the JSON) | names: `g u d s c b ubar dbar sbar cbar bbar uv dv` | Translated to LHAPDF codes in `src/plot/pdfplot.py` (`FLAVORS`). For a `.pds` set, the gluon 21 is passed as 0 |
| `.pds` reader (`l2_dta.PdsPDF.xfxq`, port of `pdsReader::xfxQ`) | LHAPDF codes in, CTEQ internal inside | Swaps 1↔2 and −1↔−2, as ePump does; codes above 5 give 0 |
| `l2-sensitivity` (`FLAVORS` in the `.in`) | ePump codes, or names (`g`, `u`, `dbar`, `uv`, `Rs`, …) | A numeric 21 is accepted (it is Rs) and flagged with a warning; the gluon is `0` or `g` |
| `epump-run` actions (`LMSCAN_PDF`, `L2_SENSITIVITY` in the `.in`) | ePump codes | Passed unchanged to ePump's C++ |
| ePump's C++ (`pdsReader::Getf`, `PDFFigure::Getf`) | ePump codes | With LHAPDF sets ePump calls `xfxQ(0, …)` for the gluon, which LHAPDF accepts |
| Tables `dta_l2.tsv`, `l2_summary.tsv` | ePump code and its name (`flavor`, `flavor_name`) | |

## Validation

- `src/epump/l2_dta.py` is a line-by-line port of `pdsReader::xfxQ` and `pdsReader::Getf`
  (`ePump2.0/src/CTEQHelper/pdsReader.C`), including the 1↔2 swap and every combination 6–21.
- `tests/test_pds_plot.py::test_parton_numbering_pds_vs_lhapdf` reads a CT18-like `.pds` set (`L2_SET_DIR`, e.g.
  CT18up) and LHAPDF's CT18NNLO with the same codes: every flavor (g as 21 and 0, d, u, s, ū, d̄, s̄, c, b) agrees
  within 10 % at x = 0.01, 0.1, 0.3 and Q = 100 GeV, while d against u differs by more than 30 %, so a swap would fail.
- ePump's uv, dv and Rs from the `.pds` set agree with u − ū, d − d̄ and (s + s̄)/(ū + d̄) built from LHAPDF's
  CT18NNLO to the level of the difference between the two fits (≈ 1–2 %).
- `tests/test_l2_dta.py` checks the code table (21 is Rs) and the names accepted by `FLAVORS`.
