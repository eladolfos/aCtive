# src/ layout

Code is grouped by what it is built on, so new drivers have an obvious place.

| Folder | Content | Files |
| --- | --- | --- |
| `epump/` | Everything based on ePump: its C++ code in the container, ports of it, and ePump-style analyses | `run_epump_C.py`: ePump update driver, analysis `.in` → container (local or Apptainer). `run_optimize_C.py`: ePump's eigenvector optimization (`OptimizePDF`), its own `.in` → container; self-contained, uploaded alone to HPCC. `hpcc_epump.py`: run ePump, optimization or L2 inputs on MSU HPCC. `run_l2.py` + `l2_dta.py`: L2 sensitivity from `.dta`/`.pds`, C++ or Python engine. `pds2lhapdf.py`: a `.pds` set to an LHAPDF set, port of DragonWell's `p2lFullSet` (byte-identical `.dat`). `run_epump_plot.py` + `analysis.py`: correlation and L2 from supplied values |
| `plot/` | Plots that are not based on ePump, and the shared figure style | `run_plot.py` + `pdfplot.py`: LHAPDF set comparisons, bands and ratios. `figstyle.py`: style, formats, plotly, and the `.data.json` written with every figure. `replot.py`: a figure rebuilt in plotly from its `.data.json`. `run_pdf_correlation.py`: correlation maps between two flavors of a Hessian set |
| `container/` | Programs of container images run on run folders made from `templates/` (ePump, DragonWell) | `run_container.py`: runs `run.in` (mounts, `run.sh`, `manifest.json`, SLURM). `check_runfolder.py`: checks ePump's classic `.in`/`job.txt` and DragonWell's `.yml` files. Both standard library, uploaded alone to HPCC. `runfolder.py`: `active-run` (list, new, check, run, memory record). `dragonwell_scan.py`: `active-dw-scan`, one run folder per point of a scan over masses, Qini or parametrizations. `dragonwell_param.py`: `active-dw-param`, the forms of a `Parameters.yml`, and some flavors' parametrization taken from another file. `runtimes.py`: `active-runtimes`, SLURM's times of earlier runs and their averages, shown before sending. `dragonwell_info.py`: `active-dw-info`, the `.info` of a set DragonWell wrote, checked against its folder and corrected. `dragonwell_errorset.py`: `active-dw-errorset`, the error set of a fit (`new`, `finish`) |
| `core/` | Infrastructure shared by all drivers | `memory.py`: local memory, with JSON records and a SQLite index. `worklog.py`: the readable `active_worklog/` folder of every execution. `expdb.py`: queries the experiments database (YAML, needs PyYAML, so the conda env) |
| `experimentsDB/` | Data, not code: the measurements used in PDF fits (`experiments/`) and the fits and variants that use them (`fits/`); see its `README.md` | `active-exp` reads it |
| `assets/` | Logos and images | `logo.png`, `logo.txt`, `logo.ans` and `logo_welcome.txt` (made by `tools/make_logo.py`), and the README SVGs |

Maintenance scripts that are not drivers, such as the environment check, the logo generator and
releases, live in `tools/` at the project root.

## Conventions for new drivers

- **Placement.** Put a driver in the folder of what it is built on. Create a new topic folder (for example `fitting/` or `dragonwell/`) when a new family of drivers appears, and add it to the table above.
- **Run as commands.** Each user-facing driver has a command in `bin/` (`active-l2`, `active-memory`, …) that finds the agent folder and the right Python, so it works from any project folder. Add one for every new driver. Underneath, drivers are plain scripts (`python3 src/<folder>/<driver>.py <input>`). A driver imports helpers from its own folder by name, and from other folders by adding them to `sys.path` from its own location, as `hpcc_epump.py` does with `../core`. There are no packages or relative imports, so a driver can also be copied and run alone.
- **Memory and files.** Write outputs in the user's project folder, never in the agent folder. Record runs in the project's memory through `core/memory.py`, either directly or with `active-memory exec`. Outside an aCtive project nothing is recorded, and a failure to record must never change a result.
- **Files shared with other repositories.** `epump/run_epump_C.py` is identical to `ePump2.0/run/run_epump_C.py` and to the copy on HPCC; edit it in one place and copy it to the others. `epump/run_l2.py` and `epump/l2_dta.py` are uploaded to HPCC by `hpcc_epump.py`, so they must not import anything outside their folder except the optional `memory`.
