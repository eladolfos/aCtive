# Fixed-target Drell-Yan configurations

`E201.yml`, `E203.yml`, `E204.yml`, and `E206.yml` describe low-mass
`gamma_star -> mu+ mu-` measurements. They document cuts, bins and data coordinates. The collider ROOT backend does not handle them
(`get_experiment_cuts` reports them as unsupported); they go through the per-point pipeline instead: the files of `Simulations/`
(`pCu_38.8GeV_CT25NLO_DY_E201_NLO.txt`, ...) -> `extract_tables.py` -> `DataTablesFromResbos/E201_E605_38.8GeV_DY.txt` -> `plot_dcross.py`
(`kf_tools/ft_results.py`; plot readout in `fixed_target_plots.yml`; naming in `Simulations/README.md`). The `PIPELINE: STATUS: metadata_only`
keys of the YAML refer to the ROOT/event route, which is not implemented; the per-point route computes the cross sections at the (y, Q)
of the data table, without acceptance folding for E206.

## Sources and selections

| ID | Target / observable | Source |
|---|---|---|
| E201 | 800 GeV proton on copper; `M^3 d2sigma/(dM dy)` per nucleon | [Moreno et al., Table VIII and Section IV.A](https://lss.fnal.gov/archive/1990/pub/Pub-90-223-E.pdf); [HEPData, Tables 1–7](https://www.hepdata.net/record/ins302822) |
| E203 | 800 GeV/c proton on hydrogen/deuterium; `sigma(pd)/(2 sigma(pp))` | [Towell et al., Tables III and XI](https://arxiv.org/abs/hep-ex/0103030) |
| E204 | 800 GeV/c proton on hydrogen; `M^3 d2sigma/(dM dxF)` | [Webb et al.](https://arxiv.org/abs/hep-ex/0302019); explicit bins in [Webb's thesis, Table 5.1, pp.103–115](https://arxiv.org/abs/hep-ex/0301031) |
| E206 | 120 GeV/c proton on hydrogen/deuterium; `sigma(pd)/(2 sigma(pp))` | [SeaQuest, Table 1, Methods and Extended Data Table 3](https://arxiv.org/abs/2103.04024) |

For E201, exclude `9 < M < 10.5 GeV`. Its 119 local coordinate pairs are a sparse
rapidity/mass grid. The available paper table lists sampling coordinates; bin
edges have not been verified. `BINS: null` explicitly records this limitation.
The HEPData record was accessible during this review, but its numerical export
was not. Do not invent edges from adjacent centres. The `xF` range `[-0.1,0.2]`
belongs to the separate transverse-momentum measurement, not this dataset.

E203 uses 15 published `x2` bins from `0.015` to `0.350`. Preserve the three
spectrometer selections: low mass `4.0–8.8`, intermediate `4.3–8.8` or `>10.8`,
and high `4.5–9.0` or `>10.7 GeV`. The combined-bin mean mass can fall inside
the excluded resonance region; do not discard a table row based on its mean.

E204 uses separate mass windows `4.20–8.70` and `10.85–16.85 GeV`, and 16 `xF`
intervals spanning `-0.05–0.80`. `XF_BLOCKS` maps the original 184 rows to the
published rectangles. All blocks have nine low-mass bins, but high-mass coverage
varies. In `0.70 <= xF < 0.75`, the `11.85–12.85` bin is absent. Do not fill the
resonance gap or unmeasured bins.

E206 requires `M > 4.5 GeV` and six `xt = x2` intervals:
`[0.130, 0.160, 0.195, 0.240, 0.290, 0.350, 0.450]`. Its theory prediction needs
the acceptance in Extended Data Table 3; a rectangular beam-x cut is insufficient.

## Coordinate and bin conventions

Keep Yao bins for the existing collider measurements. The available Yao ROOT
files contain no E201/E203/E204/E206 histograms. Yao text tables for E201/E203/E204
exist under `data2025d/other/DY/FixedTarget/`; their coordinates match the main
tables. Their K-column definitions differ and must not be relabelled W321/NLO.

`DATA_TABLE` is fixed-target metadata, **not** the collider `DATATABLE` schema.
Column numbers and row intervals are zero-based, excluding the six header lines.
The first three columns are `y, Q, sqrt(tau)` for E201 and `y, Q, xF` otherwise.
E203/E206 bins are in target `x2`, even though the first table column is rapidity.
Published event means and stored theory coordinates are retained separately.

```python
from kf_tools import load_fixed_target_config, load_fixed_target_points

cfg = load_fixed_target_config('E204')
points = load_fixed_target_points('E204')
# Original coordinates plus verified M_B_low/high and x_F_low/high.
```

`list_datasets` preserves fractional CM energies: `38.8`, `38.76`, `38.75`, and
`15.07 GeV`. Do not round these to integers or confuse them with beam momentum.
All longitudinal quantities refer to the hadron CM frame. Future ROOT inputs
must establish their frame and `xF`/`x2` definitions before event selection.

## Requirements for K-factor generation

For copper, preserve target weighting and per-nucleon normalization. For the
deuterium ratios, the documented approximation is `sigma(pd) = sigma(pp) +
sigma(pn)`. Compute `R = (sigma(pp)+sigma(pn))/(2 sigma(pp))` independently at
each order, with the same selection/acceptance, then form `K_R = R_W321/R_NLO`.
Neither the neutron K-factor nor `K_pn/K_pp` alone corrects this ratio.
Absolute cross sections also require both differential widths and the appropriate
Jacobian/unit conversion. Existing data and K columns remain unchanged.

## E250 correction and verification

`E250.yml` now declares `ASYMMETRY` inside its W dataset only. The published W
cuts are `pT_mu > 20 GeV` and `2 < eta_mu < 4.5`
([LHCb, Section 1](https://arxiv.org/abs/1511.08039)). Yao bin edges are unchanged.
The intermediate filename is now `E250_LHCb8TeV_WpWmZ0Asy.txt`, supplying eight
asymmetry rows for final-table rows 34–41. Existing outputs were not regenerated;
the development log records that older simulation tables may be stale.

Run focused checks with `python -m unittest discover -s tests -v`. They validate
all 324 FT coordinate rows, published bin coverage, resonance gaps, and E250's
asymmetry calculation through final-table writing using synthetic cross sections.
