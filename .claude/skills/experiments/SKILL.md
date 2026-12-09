---
name: experiments
description: Look up the experimental data sets used in PDF fits (the CT25NNLO fit and its variants CT25pd and CT25FlatP, and the CT18 family CT18NNLO, CT18ANNLO, CT18XNNLO and CT18ZNNLO): which experiments a fit used, their collaboration, energy, process, number of points, chi2, paper and theory settings. Use when the user asks which experiments, data sets or measurements a fit includes, or about one experiment by name or CTEQ ID (for example E211 or ATLAS 8 TeV W).
---

# experiments

Goal: answer from the experiments database (`src/experimentsDB`, one YAML file per experiment and per fit, read with `active-exp`), never from memory. The numbers (npt, chi2, S_E) are those of the CT25 paper at the global minimum, not recomputed. Table and column reference: `src/experimentsDB/README.md`.

1. **Which fit.** `active-exp fits` lists the fits and variants in the database (CT25NNLO is the full fit and CT25pd and CT25FlatP are variants that list their own experiments; CT18NNLO, CT18ANNLO, CT18XNNLO and CT18ZNNLO are the CT18 family, which differs in data sets: A has the ATLAS 7 TeV W/Z 4.6 fb-1 set (248) instead of the 35 pb-1 one (268), X has the same data as CT18 with another DIS scale, Z is like A without the CDHSW sets (108, 109)). Names are case-insensitive and a variant is used by its own name: `CT25pd` is enough. The chi2 and S_E are the paper's values; `-` means the paper gives none for that set (CT18A and CT18X mostly), and for CT25pd and CT25FlatP they are CT25NNLO's, not a refit. The last line of the table says which case applies. The database's chi2 describes the paper's fit, not a user's set: use the `.dta` for the set being analyzed. If the user asks for a fit that is not listed (CT18NNLO, CT14, ...), say it is not in the database yet; do not invent its list.
2. **A list of experiments.** `active-exp table <fit-or-variant>`, with the optional filters `--type DIS|DY|FT|jets|top`, `--tag <tag>` (repeat to require several; `active-exp tags` lists them, for example `charge_asymmetry`, `Z_rapidity`, `inclusive_jet`), `--collab ATLAS`, `--ecm 8000` (GeV). The table has the same columns every time, one row per experiment sorted by ID, and a last line with the number of experiments and the totals. `-` means unknown or not applicable. The `Sets` column says which fits contain each experiment. Show the table as the tool prints it (`--format md` is the default); add `--format csv|tsv|json` or `--out file.csv` when the user wants a file in the project (the extension picks the format). Do not drop columns or reorder rows unless the user asks.
3. **One experiment.** `active-exp show 211 [--fit CT25NNLO]` (an ID such as `211` or `E211`; find the ID with `table --collab ... --ecm ...` when the user names it in words). It adds the cuts of the paper by observable block, the data file, the theory settings (fast table, NLO code, K-factor source, scale) and the sets that contain it.
4. **Cuts.** The cuts printed by `show` are those of the measurement (fiducial region); fit cuts appear marked `(fit ...)`. The cuts the fit applied beyond that (`cuts_status: unconfirmed` in `fits/CT25NNLO.yml`) are not checked yet, and DIS Q/W cuts are not recorded: say so when the user asks for the cuts used in a fit.
5. **Notes.** If `show` prints a `note:` (a discrepancy between sources), repeat it.

## L2 sensitivity of a group of data sets (jets, DIS, charge asymmetries, ...)

When the user asks for L2 of only some data (for example "L2 of jets for CT18up", "DIS and jets separately", "only charge asymmetries"):

1. Find the set's `.dta` (the central file `PREFIX.00.dta`) as `l2-sensitivity` says; never guess it.
2. Get the numbers with `active-exp ids all --type jets --in-dta <PREFIX.00.dta>` (or `--tag charge_asymmetry`, or a fit/variant instead of `all` to restrict to the data of that fit). It keeps only the data sets in that file.
3. **Read stderr.** It lists the data sets of the file that are not in the database; they cannot be classified and are not selected. Tell the user which ones, so they do not assume the group is complete. The data sets of the CT18 and CT25 papers are all in the database, so a `.dta` of those families is normally fully known; do not assume a user's set is the paper's fit. If the command fails with "no data set matches", say so; do not run L2 with an empty list.
4. Write the `.in` as `l2-sensitivity` does, with `DATASETS = <the numbers>`, in a folder of its own for the group (`l2_jets/l2.in`, `l2_DIS/l2.in`, ..., each with `OUTPUT_DIR = results`). For "separately", make one `.in` and one run per group. Then continue with that skill (dry run, run, report).
5. In the report name each data set with the table (`active-exp table all --type jets --format md` filtered to the IDs used), so the user sees collaboration, energy and process instead of bare numbers.

Only report what the commands print. The database does not hold L2 values: L2 always comes from `l2-sensitivity` on the user's `.dta`/`.pds` files.
