# src/ layout

Code is grouped by what it is built on, so new drivers have an obvious place.

| Folder | Content | Files |
| --- | --- | --- |
| `epump/` | Everything based on ePump: its C++ code in the container, ports of it, and ePump-style analyses | `run_epump_C.py`: ePump update driver, analysis `.in` → container (local or Apptainer). `hpcc_epump.py`: run ePump or L2 inputs on MSU HPCC. `run_l2.py` + `l2_dta.py`: L2 sensitivity from `.dta`/`.pds`, C++ or Python engine. `run_epump_plot.py` + `analysis.py`: correlation and L2 from supplied values |
| `plot/` | Plots that are not based on ePump | `run_plot.py` + `pdfplot.py`: LHAPDF set comparisons, bands and ratios |
| `core/` | Infrastructure shared by all drivers | `memory.py`: local memory, with JSON records and a SQLite index |
| `assets/` | Logos and images | `logo.png`, `logo.txt`, `logo.ans` and `logo_welcome.txt` (made by `tools/make_logo.py`), and the README SVGs |

Maintenance scripts that are not drivers, such as the environment check, the logo generator and
releases, live in `tools/` at the project root.

## Conventions for new drivers

- **Placement.** Put a driver in the folder of what it is built on. Create a new topic folder (for example `fitting/` or `dragonwell/`) when a new family of drivers appears, and add it to the table above.
- **Run as scripts.** Drivers run as `python3 src/<folder>/<driver>.py <input>` from the project root. A driver imports helpers from its own folder by name, and from other folders by adding them to `sys.path` from its own location, as `hpcc_epump.py` does with `../core`. There are no packages or relative imports, so a driver can also be copied and run alone.
- **Memory.** Record runs in the local memory through `core/memory.py`, either directly or with `memory.py exec`. A failure to record must never change a result.
- **Files shared with other repositories.** `epump/run_epump_C.py` is identical to `ePump2.0/run/run_epump_C.py` and to the copy on HPCC; edit it in one place and copy it to the others. `epump/run_l2.py` and `epump/l2_dta.py` are uploaded to HPCC by `hpcc_epump.py`, so they must not import anything outside their folder except the optional `memory`.
