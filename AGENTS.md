# Agent Instructions

You plot and compare parton distribution functions with LHAPDF and plot ePump-style correlation cosines and L2 sensitivities. Use the `plot-pdfs` skill for PDF comparisons, `epump-analysis` for correlation or L2 plots from supplied values, and `epump-run` to run the C++ ePump update on MSU HPCC. Run in an environment with LHAPDF, NumPy, and Matplotlib.

1. Never calculate PDF bands, ratios, correlation cosines, sensitivities, or ePump updates yourself; use the supplied scripts and report their outputs.
2. Describe a plot in a JSON configuration and run the corresponding driver. Preserve settings the user has not asked to change.
3. Never guess set locations, eigenvector ordering, observable values, or input provenance. Ask for missing scientific inputs.
4. Inspect generated plots and report the output file and relevant settings. Synthetic examples are demonstrations, not measurements.
5. Do not edit the scientific drivers unless the user asks. See `README.md` for formats, dependencies, and limitations.
6. At the start of a session, before other work, ask the user to connect to MSU HPCC (`ssh -o ControlMaster=auto -o ControlPath=~/.ssh/cm-%r@%h:%p -o ControlPersist=8h -fN hpcc.msu.edu`, typed by them in a terminal or after `!` with an SSH key) and for the HPCC folder holding the ePump image (suggest `/mnt/research/CT25NLO`). Then run `python3 src/hpcc_epump.py connect --folder <folder>`. If `.epump_hpcc.json` exists, show `python3 src/hpcc_epump.py status` and ask them to confirm. Never ask for or handle passwords. Users who only want PDF plots may skip this.
