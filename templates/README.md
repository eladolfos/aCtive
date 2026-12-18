# Templates

A template is a **complete, working run folder** for one task of one program: the program's own input files and
the run card `run.in`. Every run starts as a copy of one, so what runs is a known-good setup with a few values
changed, never a file written from memory. Each template's `TEMPLATE.md` says what may change, where, and what not.

| Template | Program | What it does | Where it runs |
| --- | --- | --- | --- |
| `epump/update` | ePump `RunAnalysis` | Update an observable with new data, no PDF update (ePump's ggHiggsXsec; data included) | here (Apptainer/Docker) or MSU HPCC |
| `epump/pdf-update` | ePump `RunAnalysis` | Update a CTEQ `.pds` set (CT18Am248, 54 datasets, dynamic tolerance), with LM scans and L2 (ePump 2.0's example; data in `EPUMP_EXAMPLES`) | here or MSU HPCC |
| `epump/alphas` | ePump `RunAnalysis` | The same plus the alpha_s update, its LM scan and the alpha_s–observable correlation | here or MSU HPCC |
| `dragonwell/fit` | DragonWell `PDFFit_Minuit2` | A PDF fit | MSU HPCC |
| `dragonwell/chi2scan` | DragonWell `PDFChi2Scan` | chi2 per dataset of every member of an LHAPDF set | MSU HPCC |
| `dragonwell/errorset` | DragonWell `PDFEVSet` | Hessian error set of a fit; made from the fit's folder with `active-dw-errorset new <folder> --from-fit <fit>`, not alone | MSU HPCC |
| `dragonwell/errorset-dta` | DragonWell `PDFEVSetOnlydta` | one `.dta` per member of an error set (`PDFEVSet` writes none); made with `active-dw-errorset dta <folder> --from-errorset <error set>`, not alone | MSU HPCC |
| `dragonwell/program` | any program of DragonWell's catalog (e.g. `ConvertCTfitinp`) | one run of a program without a workflow of its own; filled from the catalog with `active-dw-programs new <program> <folder>`, not alone | MSU HPCC |

```sh
active-run list                                    # the templates
active-run new dragonwell/chi2scan chi2_pq125a     # a new run folder (one folder = one run)
active-run check chi2_pq125a --files folder        # what was understood, and every problem found
active-hpcc run chi2_pq125a                        # copy to HPCC, run there, copy back, record
active-run run epump_ggH                           # or run here
```

Inside a run folder, `python3 run_container.py run.in` (`src/container/`) runs it by hand, with or without aCtive; it
writes `run.sh`, the exact container command. The design is in `developer/11_design_container_runs.md`.

**Adding a template.** Copy a working run folder here (`templates/<program>/<task>/`), make its paths either relative
(inside the folder) or absolute where the program runs, write its `TEMPLATE.md` (the first line is its title in
`active-run list`), and check that `active-run check` passes on it: the tests check every template.
