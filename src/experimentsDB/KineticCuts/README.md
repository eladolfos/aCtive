# Kinematic Cut Configurations

Each `E###.yml` describes one experiment's observables, binning, selection, and
data-table layout. The filename must match `ExpID`. Keys are case-sensitive;
keep the existing spelling `COLABORATION`. Use spaces for indentation and YAML
`null` for an open cut boundary.

There are two workflows:

- **Collider (`TYPE: DY`):** apply cuts to Resbos ROOT events, histogram weighted
  cross sections, and compute W321/NLO K-factors.
- **Fixed target (`TYPE: FT`):** inspect measurement metadata and original table
  coordinates. These configurations do not yet generate K-factors.

## Collider configuration fields

The loader is implemented in [config.py](../kf_tools/config.py).

| Field | Meaning |
| --- | --- |
| `ExpID` | Experiment identifier, for example `E249`; must match the filename. |
| `COLABORATION` | Collaboration label used in output filenames; provide it for each experiment. |
| `RefUrl` | Paper URL or reference identifier; documentation only. |
| `iBeam` | Beam token used in ROOT filenames, normally `pp` or `ppbar`. |
| `ECM` | Center-of-mass energy in GeV, for example `8000`. |
| `TYPE` | `DY` for collider configurations; `FT` selects the separate fixed-target workflow. |
| `PDFSet` | Optional PDF token; defaults to `CT25NLO`. A command-line override takes precedence. |
| `NOTES` | Optional explanation of sources, conventions, or qualifications. |
| `RESBOS_FOLDERS` | Optional mapping `{NLO: <folder>, resNLO: <folder>}` (`W321` is accepted as a synonym of `resNLO`; each value is a folder or a list of folders) naming where `extract_tables.py` looks for the NLO and resNLO `.root` files of this experiment. Relative paths are relative to `Simulations/` (`ResbosR2W` = `Simulations/ResbosR2W`), or absolute. A calculation that is not named uses `--data-dir` (default `Simulations/ResbosLegacy`); a named one is looked up ONLY in its folders, with no silent fall-back to another generator. It can also be written inside a dataset block, which then overrides the file level key by key. The table header marks files that are not from `ResbosLegacy/` (`[ResbosR2W]`). `extract_tables.py --ignore-yml-folders` disables it. |
| `DATASETS` | Optional list of observable blocks with different processes, cuts, or bins. |
| `DATATABLE` | Optional instructions for appending K-factors to an original data table. |

For a single observable, place the following fields at the top level. With
`DATASETS`, put them in **each dataset block**: the loader does not inherit these
fields from the top level.

| Field | Meaning |
| --- | --- |
| `PROCESS` | Comma-separated string containing `Wp`, `Wm`, or `Z0`, such as `Wp, Wm`. Do not use a YAML list. |
| `BinVariable` | Variable to histogram. |
| `BINS` | Strictly increasing numerical bin edges; N edges define N−1 bins. |
| `ScaleFactor` | Divisor in the differential cross-section normalization. |
| `CUTS` | Mapping of variables to `[minimum, maximum]`; use `{}` for no cuts. |
| `ASYMMETRY` | Optional non-null mapping enabling W charge-asymmetry output. |
| `PROVISIONAL_NORMALIZATION_DIVISOR` | Optional, default 1. Extra divisor multiplied into `ScaleFactor`. **Provisional**: set to 2 in every `Z0` block because the Z0 sample of the Legacy/resbos chain is ~2x the expected cross section (CDF 1.96 TeV total: 509.5 pb simulated vs 256.6 pb measured; E212 fiducial sum/2 = 708 pb vs 699 pb measured). The cause is not found; remove the key once it is fixed in the code. A `UserWarning` is issued whenever it is applied. |

### Variables, bounds, and normalization

| Variable | Interpretation |
| --- | --- |
| `pT_d1`, `pT_d2` | Decay-particle transverse momenta in GeV. For W decay, d1 is the charged lepton and d2 the neutrino. |
| `y_d1`, `y_d2` | Decay-particle rapidities; equivalent to pseudorapidity for massless leptons. |
| `pT_B`, `y_B`, `M_B` | Boson transverse momentum, rapidity, and invariant mass; momenta and masses are in GeV. |
| `D_phi`, `cos_the_`, `phi_sta`, `DelR34` | Stored angular variables from the ROOT tree. Consult the branch comments in the existing YAML files for their conventions. |
| `WT00` | Event cross-section weight, used automatically in histogramming. |
| `abs_<branch>` | Absolute value of a stored branch, such as `abs_y_d1` or `abs_y_B`. |
| `M_T` | Derived transverse mass: `sqrt(2*pT_d1*pT_d2*(1-cos(D_phi)))`, in GeV. |

All cuts are combined with AND. Numerical cut bounds are inclusive; `null`
removes that bound. Histogram bins include their lower edge and exclude their
upper edge, except that the final bin includes its upper edge.

The extracted density is `sum(WT00) / (ScaleFactor * bin_width)`.
`ScaleFactor: 2` is commonly used when folding both rapidity hemispheres into
an absolute-rapidity distribution expressed per hemisphere. Signed-rapidity
and transverse-momentum distributions commonly use `1`. Choose the value from
the measured observable's normalization, rather than from the variable name alone.
For Z dilepton selections, specify cuts on both decay particles when required.

### Single-dataset example

This follows the schema used by [E249.yml](E249.yml); its bins come from the Yao
histogram used with the data tables.

```yaml
ExpID: E249
COLABORATION: CMS
RefUrl: INSPIRE-texkey:Khachatryan:2016pev
iBeam: pp
ECM: 8000
TYPE: DY
PROCESS: Wp, Wm
BinVariable: abs_y_d1
BINS: [0.0, 0.2, 0.4, 0.6, 0.8, 1.0, 1.2, 1.4, 1.6, 1.85, 2.1, 2.4]
ScaleFactor: 2
CUTS:
  pT_d1: [25.0, null]
  abs_y_d1: [null, 2.4]
ASYMMETRY:
  TYPE: charge
  PLUS: Wp
  MINUS: Wm
```

The current implementation always calculates `A = (Wp-Wm)/(Wp+Wm)` and requires
both processes. `TYPE`, `PLUS`, and `MINUS` document that convention; they do not
select arbitrary processes or formulas. An empty `ASYMMETRY:` is YAML `null`
and does not enable asymmetry. The asymmetry K-factor is `A_W321/A_NLO` and is
dimensionless, even when the measured asymmetry is tabulated as a percentage.

### Multiple datasets

[E250.yml](E250.yml) contains W and Z blocks under `DATASETS`. Its `ASYMMETRY`
belongs inside the W block. Dataset indices are zero-based and follow list
order. Python callers must select a dataset explicitly:

```python
from kf_tools.config import get_experiment_cuts, list_datasets

print(list_datasets("E250"))
w_config = get_experiment_cuts("E250", dataset=0)
z_config = get_experiment_cuts("E250", dataset=1)
```

A process string can also select a uniquely matching block. Use an index when
several blocks have the same process, as in E253.

## Mapping extracted bins to original data tables

`DATATABLE` is read by [datatables.py](../kf_tools/datatables.py) through
`make_final_tables.py`. It is separate from the fixed-target `DATA_TABLE` key.

| Field | Meaning |
| --- | --- |
| `FILE` | Original table filename relative to `data2025d/`. |
| `SKIPROWS` | Number of physical header lines before numerical data. |
| `HEADER` | Informational flag describing the original column header. |
| `MERGE_ON` | `center`: original column 0 locates the extracted bin; `edges`: original columns 1 and 2 match its edges. |
| `KCOLUMNS` | `single` appends `KW321/NLO`; `asy4` appends W+, W−, their K-factor ratio, and the asymmetry K-factor. `asy4` requires only `Asy` blocks. |
| `BLOCKS` | List identifying each contiguous observable block in the original table. |

Each block has inclusive, zero-based `rows: [first, last]`, a `dataset` index
(default `0`), and `quantity: Wp`, `Wm`, `Z0`, or `Asy`. Optional
`units: percent` supports asymmetry sanity checks; it does not rescale K-factors.
Blocks must cover the table and match its detected observable boundaries.
For experimental-value extraction, `VALUE_KIND: bin_integral` converts an
integrated cross section to a density by dividing by the matched bin width.
`VALUE_KIND: density` (the default) leaves already differential values unchanged.
Asymmetry blocks cannot use `bin_integral`.

For example, E250 maps its original table as follows:

```yaml
DATATABLE:
  FILE: LHCb8WZ_up2025
  SKIPROWS: 6
  HEADER: true
  MERGE_ON: center
  KCOLUMNS: single
  BLOCKS:
    - {rows: [0, 7], dataset: 0, quantity: Wp, VALUE_KIND: bin_integral}
    - {rows: [8, 15], dataset: 0, quantity: Wm, VALUE_KIND: bin_integral}
    - {rows: [16, 33], dataset: 1, quantity: Z0, VALUE_KIND: bin_integral}
    - {rows: [34, 41], dataset: 0, quantity: Asy, units: percent}
```

Keep `BINS` as edges even when `MERGE_ON: center` is used. Preserve the Yao bin
definitions already used for these tables; published representative coordinates
are not automatically bin midpoints or boundaries.

## Running the collider workflow

Run from the repository root:

```bash
python extract_tables.py --only E250 --no-notify
python make_final_tables.py --only E250
```

Extraction requires both ROOT orders for every requested process, with names
such as `pp_8TeV_CT25NLO_Wp_nocuts_NLO.root` and
`pp_8TeV_CT25NLO_Wp_nocuts_resNLO.root`. The `resNLO` file supplies W321.
The default energy selection is 7 and 8 TeV; use `--ecm` with energies in GeV
or `--ecm all` to change it. Use `--pdfset` and `--data-dir` to select other
PDF tokens or simulation directories. Consult each script's `--help`.

Intermediate tables go to `DataTablesFromResbos/`; final tables go to
`KResults/`. E250's intermediate filename is `E250_LHCb8TeV_WpWmZ0Asy.txt`.
Existing outputs are skipped unless `--overwrite` is supplied. Re-extract after
changing cuts, bins, or asymmetry settings, then regenerate final tables.

### Including experimental central values

```bash
python extract_tables.py --only E250 --include-experimental --overwrite --no-notify
```

`--include-experimental` appends one column, `exp_value`, from numerical column
3 (zero-based) of the original table named by `DATATABLE.FILE`. It defaults to
`data2025d/`; select another folder with `--experimental-data-dir /path/to/data`.
Matching uses the YAML dataset, quantity, and `MERGE_ON` bin coordinates, so it
does not depend on simulation row order. Experimental uncertainties and
covariance information are not included. Existing simulation uncertainty
columns remain available.

Blocks marked `VALUE_KIND: bin_integral` are divided by the physical bin width
using the full-precision matched edges. E217, E245, and E250 use this conversion;
E246 already supplies a density and is unchanged. A leading English `#` comment
identifies each converted dataset/quantity and explains that the original data
file contained integrated values. No additional `ScaleFactor` or legacy `BW`
column is applied to experimental values. Already differential cross sections
and asymmetries are unchanged; percentage asymmetries remain percentages.
Check the original table comments and measurement cuts before comparing
`exp_value` with `dcross_NLO` or `dcross_W321`. Bins or quantities with no experimental
measurement receive `nan`, including W+/W− simulation rows for asymmetry-only
data. The log reports how many rows have experimental values.

Missing files or invalid layouts fail before ROOT processing. Unmatched,
ambiguous, or duplicate experimental bin mappings fail without writing the
new table. Without this option, the extracted columns remain unchanged.

Read generated tables with `pd.read_csv(path, sep=r'\s+', comment='#')` so that
normalization comments are skipped. `make_final_tables.py` supports these comments.

Normalization references:

| Experiment | Original convention |
| --- | --- |
| E217 | [arXiv:1608.01484](https://arxiv.org/pdf/1608.01484), Tables 2–3: W cross sections integrated over each pseudorapidity bin. |
| E245 | [arXiv:1505.07024](https://arxiv.org/pdf/1505.07024), Tables 3 and 6: integrated Z and W bin cross sections. |
| E250 | [arXiv:1511.08039](https://arxiv.org/pdf/1511.08039), Tables 4–5: integrated W and Z bin cross sections. |
| E246 | [arXiv:1503.00963](https://arxiv.org/pdf/1503.00963), Table 1: already differential `dσ/dy`; no division. |

Bin-width conversion does not correct fiducial-selection differences. In
particular, the current E245/E250 Z blocks specify boson rapidity cuts, whereas
the measurements also select both leptons. Their cross-section comparison can
still differ after normalization. Percentage asymmetries must be converted to
fractions separately when compared with simulated asymmetries.

## Fixed-target fields and inspection

[FIXED_TARGET_README.md](FIXED_TARGET_README.md) documents the papers, numerical
cuts, bin sources, and remaining requirements for E201, E203, E204, and E206.
The inspection implementation is in [fixed_target.py](../kf_tools/fixed_target.py).

These files retain `ExpID`, `COLABORATION`, `RefUrl`, `iBeam`, `ECM` (including
fractional GeV values), `TYPE: FT`, `PROCESS: gamma_star`, and `NOTES`.
Additional fields describe the measurement:

| Field or group | Meaning and current use |
| --- | --- |
| `SOURCE_LOCATION`, `HEPData`, `BIN_SOURCE`, `YAO_TABLE` | Source references or local table paths; provenance metadata. |
| `BEAM` | `particle` and `energy_GeV` or `momentum_GeV`; metadata. |
| `TARGET`, `TARGETS` | Target material/properties or a list of targets; metadata. |
| `OBSERVABLE` | `expression` and `units`; metadata. |
| `FRAME`, `ScaleFactor`, `CUTS` | Frame, normalization, and selection information; not applied by the inspection loader. |
| `EXCLUDE_WINDOWS`, `MASS_WINDOWS`, `MASS_WINDOWS_BY_SETTING` | Excluded mass ranges or accepted windows, possibly dependent on spectrometer setting; metadata. |
| `BinVariable`, `BINS`, `BINS_BY_WINDOW`, `BinVariable2`, `BINS2` | Observable names and published boundaries; interpretation depends on `BINNING.MODE`. |
| `BINNING` | Binning mode and its row-to-bin mapping, described below. |
| `DATA_TABLE` | Local numerical table and column mapping used to load data points. |
| `NORMALIZATION`, `TARGET_RATIO`, `ACCEPTANCE` | Normalization/nuclear corrections, ratio formulas, and required acceptance folding; metadata only. |
| `PIPELINE` | `STATUS` and `REQUIRES` record implementation status and missing inputs. |

`DATA_TABLE` requires `FILE`, `SKIPROWS`, `NPOINTS`, `COORDINATE_COLUMNS`
(variable-to-column mapping), and `VALUE_COLUMN`. Column indices are zero-based.
Optional `EXISTING_K_COLUMNS`, `MATCH_ON`, and `NOTES` describe existing table
contents and future matching; the loader does not recompute those K-factors.

Supported inspection modes are:

- `point_grid` (E201): return actual coordinate pairs without inventing edges.
  `BINS: null` records unverified boundaries. `VARIABLES`, `EDGE_STATUS`,
  `RAPIDITY_CENTERS`, and `MASS_CENTERS_GEV` describe the grid.
- `edges` (E203/E206): attach `BINS` boundaries and `BINNING.MEAN_X2` to rows in
  table order. `MEAN_X1`, when present, is descriptive metadata.
- `mass_xF` (E204): use `BINS_BY_WINDOW.low/high` and `BINNING.XF_BLOCKS`.
  Each block supplies inclusive `rows`, an `x_F` interval, and zero-based
  `HIGH_BIN_INDICES` selecting the high-mass bins present in that block.

`BINNING.SOURCE` and `BINNING.NOTES` document these choices. Load the original
coordinates and any verified bounds with:

```python
from kf_tools.fixed_target import load_fixed_target_config, load_fixed_target_points

config = load_fixed_target_config("E206")
points = load_fixed_target_points("E206")
print(points.head())
```

## Current limits and editing checks

Collider extraction rejects fixed-target files and multidimensional
`BinVariable2`/`BINS2` configurations such as E214. Extra metadata keys do not
add execution support; neither loader is a complete YAML schema validator.
Fixed-target inspection checks point counts and implemented bin mappings, but
does not apply cuts, fold acceptance, or calculate target ratios.

When editing a configuration, verify units, increasing edges, normalization,
dataset indices, and original-table row order. Record the paper/table or Yao
histogram used for each choice. Do not infer fixed-target boundaries from
centers or substitute collider Z samples for low-mass Drell–Yan production.
