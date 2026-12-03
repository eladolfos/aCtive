# Changelog

All notable changes to aCtive. Versions follow [semantic versioning](https://semver.org): MAJOR for changes that break existing inputs (`.in`/JSON formats, skill names), MINOR for new features, PATCH for fixes. Each release is a git tag `vX.Y.Z`; make one with `python3 tools/release.py X.Y.Z`.

## [Unreleased]

## [1.1.0] - 2026-12-03

### Added
- `epump-run` skill: runs the C++ ePump 2.0 update (observables, chi2, updated PDFs, alpha_s, LM scans, L2) in its Apptainer image on MSU HPCC.
- `src/run_epump_C.py`: deterministic driver that reads an analysis `.in` file (`examples/epump_C.in` documents every key) and writes byte-identical result tables.
- `src/hpcc_epump.py`: connects to HPCC (`connect`), runs an analysis there from this computer (`run`), and collects the results of SLURM jobs (`fetch`).
- `active` launcher: prints the colored logo (`src/logo.ans`, half blocks made from `src/logo.png` by `tools/make_logo.py`) and the version, then starts Claude Code or Codex.
- Status line with the name, the version and the HPCC connection state.
- The welcome message shows a small monochrome block logo (`src/logo_welcome.txt`, `tools/make_logo.py --mono`) and the version. At session start, the agent asks for the HPCC connection and the folder with the ePump image (`/mnt/research/CT25NLO`).
- README header with the full logo (`src/active_full_logo.svg`, and `src/active_full_logo_dark.svg` for GitHub's dark theme).
- Versioning: `VERSION`, this changelog, `tools/release.py`, and tests that keep them consistent.
- Conda environment `cteq-active` defined in `environment.yml`. `tools/check_env.py` (or `./active --check-env`) checks that it exists and that its packages import. `./active` offers to create or update it and starts the agent inside it. The welcome message shows its state.
- Local memory (`src/memory.py`, folder `memory/`, never committed). It keeps one JSON record per execution and note, signed with the user's name (`memory.py init --user`). A SQLite index with trigram full-text search supports `search`, `query` for numbers by dataset and quantity, `find-same` for earlier runs of the same analysis, `last`, `show` and `rebuild`. `share` and `export` prepare records for a future shared knowledge base.
- ePump runs are recorded automatically: local runs by `run_epump_C.py`, HPCC runs by `hpcc_epump.py`. Plot drivers are recorded through `memory.py exec`. The agent asks for the user name at the first session and checks the memory before repeating an analysis.

### Changed
- The project is renamed from CTEQ-AInalysis to **aCtive** (Agent for Common Tasks, Inference & Visual Evaluation).

## [1.0.0]

First release, published as CTEQ-AInalysis v1.0.0: the `plot-pdfs` and `epump-analysis` skills.
