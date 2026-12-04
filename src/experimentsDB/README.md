# Experiments database

The measurements used in PDF fits, and which fits use them. One YAML file per measurement and one per fit or variant, read with `active-exp` (`src/core/expdb.py`, needs PyYAML from the `cteq-active` conda env).

```sh
active-exp fits                                          # fits and variants
active-exp tags                                          # allowed tags
active-exp table CT25pd                                  # experiments of a fit or variant, always the same columns
active-exp table CT25NNLO --type DY --ecm 8000           # filters: --type --tag (repeatable) --collab --ecm
active-exp table CT25pd --out ct25pd.csv                 # to a file (format from the extension: md, text, csv, tsv, json)
active-exp ids all --type jets --in-dta CT18ev.00.dta    # data set numbers for DATASETS of an L2 input
active-exp show 211 --fit CT25NNLO                       # one experiment in detail, with its cuts
```

`table` prints the same columns in the same order for any query (`ID, Name, Type, Tags, Collab, ECM_GeV, Beam, Lumi_fb, Npt, Chi2, Chi2_per_Npt, S_E, Sets, Arxiv, Data_file, Description`), sorted by ID, with a last line giving the number of experiments and the totals. `-` is an unknown or not applicable value (no ECM for DIS, no Npt for `all`). `Sets` lists the fits and variants that contain the experiment. `Chi2` and `S_E` are the paper's values for that set; where the paper gives none, or only its parent's (CT25pd, CT25FlatP), the last line says so (`-` = not reported). With `--out` the file is recorded in the project memory when run inside an aCtive project.

`ids` prints the numbers separated by spaces, ready for `DATASETS = ...`. With `--in-dta` it keeps only the data sets present in that `.dta` and **reports on stderr those that the database does not know** (they cannot be classified, so they are never selected silently). It exits with an error if nothing matches.

## Layout

```
experiments/E211.yml   one measurement; the file is found from the CTEQ ID alone
fits/CT25NNLO.yml      a fit: the details of each experiment, once
fits/CT25pd.yml        a variant: only the list of its experiment IDs (parent: CT25NNLO)
fits/CT25FlatP.yml
fits/CT18family.yml    a data catalog (member: false): the details of the 40 data sets used by any CT18 fit, once
fits/CT18NNLO.yml      its members: only their lists of IDs (parent: CT18family), plus their settings
fits/CT18ANNLO.yml
fits/CT18XNNLO.yml
fits/CT18ZNNLO.yml
tags.yml               allowed tags
KineticCuts/           K-factor setup of KfactorsCT25NLO (not part of the database; will move to recipes/kfactor/)
```

The key is the CTEQ experiment ID (211 = ATLAS 8 TeV W), the number that heads each data set in a `.dta` file, so the database joins with the L2 sensitivity results by ID. To add a fit, add `fits/<FIT>.yml`; `experiments/` only grows when the fit has a measurement that is not there yet. To add a variant, copy `CT25pd.yml`, change `fit`, `description`, `rule` and the list (every ID must be in the parent's file; a test checks it).

A family whose members use different data (CT18, CT18A, CT18X and CT18Z: none contains all the others) needs a **catalog**: a file with the details of the union of their data sets and `member: false`, so it is not listed as a fit. Each member is then a variant of the catalog. `active-exp table CT18family` refuses and names its members.

### `experiments/E<ID>.yml`

| Key | Meaning |
| --- | --- |
| `id`, `name`, `type` | CTEQ ID; short name (`ATLAS 8 TeV W`); `DIS`, `DY` (collider), `FT` (fixed target), `jets` or `top`. |
| `tags` | Words from `tags.yml` that describe the physics (`charge_asymmetry`, `Z_rapidity`, `inclusive_jet`, ...). A measurement with W and Z data has both `W` and `Z`. A test checks that every tag is in `tags.yml` and none is unused. |
| `collab`, `beam`, `ecm_GeV`, `lumi_fb`, `process` | Collaboration; beam (`pp`, `ppbar`, `pCu`, `mu p`, ...); energy per nucleon pair (null for DIS); luminosity; ResBos process names (`Wp`, `Wm`, `Z0`, `Zgamma`), only for the Drell-Yan sets with a K-factor setup. |
| `description`, `paper` | One line from the paper table; `bibkey`, `arxiv`, `journal`, `doi`, and `url`/`hepdata` when the K-factor YAML has them. |
| `paper_cuts_text` | The original sentences of the measurement paper (from `KineticCuts`). |
| `cuts` | The same cuts as numbers: `block: {variable: [min, max]}`, `null` = open bound; the paper's `<` and `<=` are not distinguished. `all` is the whole experiment; other blocks are observables with different cuts (`W`/`Z`, the three mass windows of E253). Cuts of one block are combined with AND. |
| `exclude` | Regions removed from the data (`m_ll: [[9.0, 10.5]]` for the Upsilon in E605). |
| `cuts_source`, `cuts_notes` | Where the cuts come from, and discrepancies between sources. |
| `data_file`, `notes` | Default data file in `data2025d/` (from `dat25lis`; the fit steering card can override it); other discrepancies found. |

Variables of `cuts`: `pT_l`, `pT_nu`, `eta_l`, `abs_eta_l`, `abs_y_l`, `mT`, `m_ll`, `abs_mll_minus_mZ`, `y_Z`, `abs_y_Z`, `abs_y_ll`, `pT_ll`, `abs_y_jet`, `pT_jet`.

### `fits/<FIT>.yml`

A fit has `experiments: {ID: {npt, chi2, S_E, paper_flag, theory, cuts, notes}}`. `npt`, `chi2` and `S_E` are the paper's values at the global minimum. In a catalog, `chi2` and `S_E` are mappings `{set: value}` (the CT18 paper gives them for CT18 and CT18Z, and for E248 in CT18A); a set with no entry gets `-`, and a data set that a set does not fit has no entry for it even if the paper prints a prediction (it is in `notes`); `theory` is as printed (fast table, NLO code, NNLO K-factor source, scale); `paper_flag` is the star or dagger of the paper; `cuts` (optional) are cuts the fit applies beyond the measurement's own, same format as above. `cuts_status: unconfirmed` and `global_cuts: null` mean the cuts of the fit are not checked yet: the paper tables do not state them, nor the global ones (DIS Q and W cuts).

A variant has `parent`, `description`, `rule`, `n_experiments` and `experiments: [IDs]`, each with a comment with its name; optionally `settings` (CT18: DIS factorization scale and pole charm mass, shown by `active-exp fits`) and `baseline: true` (listed first in its family). It inherits the entry of every ID from the parent.

## Sources and known issues

CT25NNLO was built from `CT25mainpaper` (tables `datasets-1/2` and `theory-1/2`), `data2025d/dat25lis` and the K-factor YAML (identity, paper cuts). The CT18 family was built from the CT18 paper (arXiv:1912.10053: tables EXP_1, EXP_2 and the table of alternative fits; the theory tables of Sec. 3; references from `main.bbl`) and `dat25lis`; the 10 data sets that CT18 uses and CT25 does not (108-111, 145, 147, 169, 268, 542, 545) were added to `experiments/`. CT18NNLO has 39 data sets and 3681 points, CT18ANNLO 39 and 3674, CT18XNNLO 39 and 3681, CT18ZNNLO 37 and 3493. The 39 data sets and numbers of points of CT18NNLO agree with the central `.dta` of the CT18up set at hand (whether CT18up is the same fit as the paper's CT18 is not known). Cuts of the DY/FT sets with a K-factor YAML come from its `PAPER_CUTS` (the measurement paper); the others from the CT25 table (`cuts_source` says which). Where sources disagree it is written in `notes` or `cuts_notes`: E206 (npt printed as 6.0), E554 (Table 2 prints a CMS bib key for an ATLAS set; the text's `ATLAS:2017ble` is used), E555 (33.5 vs 36.5 fb-1), and E211 (|eta| < 2.4 or 2.5) and E212 (pT_l 25 or 20 GeV) between the paper table and the measurement.

CT18 specifics: only 34 of the 61 published points of E248 are fitted (note in its entry); the paper's chi2 of a set that a member does not fit (E248 in CT18, E268 in CT18Z, E108 and E109 in CT18Z) is a prediction and is not recorded as that member's chi2. The paper does not state the global cuts (DIS Q and W) of CT18 either (`cuts_status: unconfirmed`); the only fit cut recorded is pT_ll in [45, 150] GeV of E253. **The chi2 of the paper is not the chi2 of a user's set**: the database's chi2 describes the paper's fit, and `.dta` files are the source for a set being analyzed. (For the CT18up `.dta` at hand, 16 of the 39 central chi2 differ from the paper's CT18 values by more than 2% plus one unit; the cause is not known.)

## Not yet covered

Other fits (CT14, CT10, ...). `ids --in-dta` reports the data sets of a file that the database does not know instead of dropping them.
