# Hessian tolerance and rescaling to a common tolerance

A Hessian PDF set holds a central fit and two error members per eigenvector direction. With a dynamic tolerance
the members sit at different increases of the fit statistic. Two skills study this and move every member to a
**common tolerance**, e.g. delta chi2 = 10 (T = sqrt(10)):

| Skill | Command | What it does |
| --- | --- | --- |
| `hessian-tolerance` | `active-tolerance` | delta chi2 of every member over member 0, and the factor s per member; figures |
| `hessian-rescale` | `active-rescale` | the rescaled LHAPDF set; the symmetry of each pair (maps and x profiles) |

Drivers: `src/hessian/hessian_tolerance.py` (standard library; figures need matplotlib) and
`src/hessian/hessian_rescale.py` (NumPy, matplotlib). They are ported from the scripts in
`CT25NNLChi2Tolerance` (E. López), whose note this page follows. Fixed-tolerance sets made inside the fit are
discussed in Refs. [1, 2].

## 1. The increases

Members are paired as ePump and LHAPDF do: member 0 is central, members 2i-1 and 2i are the + and - variations of
direction i [3, 4]. For each member

    D_i± = chi2(f_i±) - chi2(f_0)

with the **same** statistic for the central fit and every member. Sources:

| Source | Columns | Notes |
| --- | --- | --- |
| fit folder, `<set>.<NN>.sum` | `chi2f`, `chi2r` | Chi2F / Chi2R of the `Last` row under `# RUNS` |
| fit folder, `<set>.<NN>.dta` | `chi2_data_sum` | sum of the chi^2 of every `DATA SET`; the data sets and points must agree across members; tracks Chi2R |
| table with a `member` header | its columns | e.g. DragonWell's `newpdf_dta_chi2.txt` (`chi2`, `Tier1`, `Tier2`, `Total`), a chi2 scan |

`--source auto` (default) takes the `.sum` files only when they cover every member. Factors from different columns
define different rescalings and are not interchangeable. The column is never chosen by default when there are
several: the agent asks the user (`active-tolerance columns <source>` lists them). The target T^2 has no default
either (`--target` is required): 10 is the common tolerance used to compare fits [1], 100 is CTEQ's 90 % CL tolerance
and DragonWell's default `Tolerance`. `measure` ends by printing the `active-rescale set` command of the next step,
and the agent offers it; in a later session the `hessian-rescale` skill finds the table in the project memory.

For a DragonWell error set: `PDFEVSet` places the members where `Tier1 + Tier2 = Tolerance` (100 by default), so
with `Total` and T^2 = 100 every s is 1 (a check). `chi2` or `Tier1` give the data-only increase.

## 2. The factors and the rescaled members

Along one direction let u be the fraction of the original displacement (u = 0 central, u = 1 the member). In the
quadratic approximation delta chi2(u) ≈ u² D_i±, so the factor that reaches a target D* = T² is

    s_i± = sqrt(D* / D_i±)                       (no real factor when D_i± <= 0: the member is copied unchanged)

and, with the PDF response taken as linear in the displacement, at every flavor, x and Q

    f~_i± = f_0 + s_i± (f_i± - f_0)

applied to every stored grid value (the grids store x f(x, Q)), in every subgrid. s < 1 moves a member toward the
center; s > 1 extrapolates beyond it. Example (CT25 `ppa21b026ev`, Chi2F, central 4906): pair 1 has D+ = 6,
D- = 14, so s+ = sqrt(10/6) = 1.2910 and s- = sqrt(10/14) = 0.8452.

`active-rescale set` writes the new set in a new folder (its name is the set name; nothing is overwritten): member 0
copied byte for byte, members without s copied unchanged with a warning, the `.info` copied with `SetDesc`
extended and `SetIndex` dropped, and `rescaling_map.txt` (s per member). `ErrorType` and `ErrorConfLevel` are
kept; the confidence level is **not** revalidated for the new tolerance. Grids are written with `%.16e`.

Whether the new members reach T² can only be checked by recomputing the fit statistic for them (for DragonWell,
`PDFChi2Scan` on the new LHAPDF set). With access to the fit, the exact alternative is to scan both sides of each
eigenvector and take the PDFs at the two crossings of chi2 - chi2_0 = D* [2].

## 3. Symmetry of the pairs

Write the displacements δ± = f~± - f0 and split each pair into

    M_i = (δ+ + δ-)/2 = (f+ + f-)/2 - f0        (shift of the pair midpoint from the central PDF)
    D_i = (δ+ - δ-)/2 = (f+ - f-)/2             (half the distance: the only part the symmetric formula uses)

so that δ± = M_i ± D_i. One pair uses three members only (0, 2i-1, 2i); nothing is summed over pairs.

| Case | Meaning |
| --- | --- |
| \|M\| << \|D\| | nearly symmetric pair |
| \|M\| ≈ \|D\| | one member close to the central PDF |
| \|M\| > \|D\| | both members on the same side of f0 |

`active-rescale symmetry` condenses each pair and flavor to

    R_i = rms(M_i) / rms(D_i),     rms(g) = sqrt( (1/N_x) Σ_k g(x_k)² )

over the grid nodes in [xmin, xmax] (default 1e-4 to 0.9, equal weights: small x weighs more, since the nodes are
equally spaced in log x) at the Q node nearest `--q`. A pointwise M/D is not used: it diverges where D crosses zero.
With several subgrids (DragonWell's sets have one per flavor threshold) the subgrid that holds the Q node is used;
at a threshold shared by two, the upper one. `--profile` also writes M and D at every x node.

Figures: `plot-map` draws R as a pair × flavor map (log color scale 0.01–10, white line at R = 1 on the color bar,
gray where D = 0), one panel per table (original and rescaled, made with the same Q and x range). `plot-profile`
draws, per pair, one panel per flavor: the gray band ±|D_i(x)| of the first table and M_i(x) of each table (solid,
dashed, dotted); the x axis is hybrid by default. A curve inside the band and near zero is a symmetric pair.

## 4. Using the rescaled set

Keep `ErrorType: hessian` when the set stores both endpoints per direction, and give `NumMembers` the real total.
LHAPDF's symmetric formula, δX = ½ sqrt(Σ_i [X(f~_i+) - X(f~_i-)]²), uses only D_i; `PDFSet.uncertainty(values, -1)`
gives it at the set's declared confidence level without converting it. A fixed delta chi2 target specifies an
increase of the fit statistic; reading it as a confidence level needs a separate prescription. With
`ErrorType: symmhessian` one effective member per direction, f0 + (f~+ - f~-)/2, reproduces the paired symmetric
result for PDFs and for observables linear in the PDFs.

## Commands

```sh
active-tolerance columns SOURCE
active-tolerance measure SOURCE --column C --target T2 --output t.tsv [--pairs N] [--source auto|sum|dta]
active-tolerance plot t.tsv --output plots/tolerance.png [--formats png pdf] [--interactive] [--latex] [--title T]
active-rescale set SET_DIR t.tsv --output NEW_SET_DIR
active-rescale symmetry SET_DIR --output sym.tsv [--profile prof.tsv] [--q 100] [--xmin 1e-4] [--xmax 0.9] [--pairs N]
active-rescale plot-map sym.tsv [sym2.tsv] --output plots/symmetry.png
active-rescale plot-profile prof.tsv [prof2.tsv] --pair 1 33 --output plots/profile.png [--flavors g u d s] [--x-scale hybrid|log|linear] [--xmin 1e-5]
```

Flavors are names (`g u d s c b ubar dbar sbar cbar bbar`); the grids' PDG codes (21 or 0 for the gluon) are mapped.

## Outputs

| File | Columns |
| --- | --- |
| `measure` TSV | `member sign pair chi2 delta s` (blank s where delta <= 0); comment lines give the input, source, column, target and pairs |
| `symmetry` TSV | `pair flavor rms_M rms_D ratio`; comments give the set, the Q node and the x range |
| `--profile` TSV | `pair flavor x M D` (every x node, all pairs and flavors) |
| figures | `<output>_delta`, `<output>_s`, the map, `<output>_pair<N>`, each with `figure_data/<name>.data.json` |

Tables are written with `%.10e` in a fixed order, without timestamps: the same inputs give the same bytes. The
figures follow `src/plot/figstyle.py` (the + member blue, the - member red).

## Validation

Against the original scripts and their outputs for `ppa21b026ev` (69 members, 34 pairs) and `pq125a_interp`
(329 members), December 2026:

| Check | Result |
| --- | --- |
| delta and s from `.sum` (Chi2F), `.dta` and the pq125a table | same as the original TSVs to 5e-11 (the `%.10e` rounding) |
| central values | Chi2F 4906, Chi2R 4899, `.dta` sum 4898.912164, as in the original |
| rescaled set (Chi2F) | 68 members rescaled, member 0 byte-identical, `.info` identical except `SetDesc`; (f~ - f0)/(f - f0) = s to 6e-13 |
| symmetry, original and rescaled set (Q = 104.7 GeV, x 1.01e-4 to 0.897) | rms(M), rms(D), R equal to the original tables to 5e-11 and 3e-9; gluon R of pair 1: 0.228 → 0.021 |
| figures | pair 33, gluon: M ≈ 0.4 at x = 1e-5 against a band of about 0.05 (R > 1), as in the note |

Tests (`tests/test_hessian_tolerance.py`) use small synthetic sets: known factors, members without s, `.dta`
consistency, a DragonWell table (`Total`, T² = 100 → s = 1), the rescaled grids, M = 0 for a mirror pair and R = 3 for
a pair with both members on one side, the subgrid at a threshold, byte-identical tables, and the figures.

## References

1. X. Jing et al., *Quantifying the interplay of experimental constraints in analyses of parton distributions*,
   Phys. Rev. D **108**, 034029 (2023), section "Tolerance conventions". [arXiv:2306.03918](https://arxiv.org/abs/2306.03918)
2. A. Accardi, T. J. Hobbs, X. Jing, P. M. Nadolsky, *Deuterium scattering experiments in CTEQ global QCD analyses: a
   comparative investigation*, Eur. Phys. J. C **81**, 603 (2021), appendix Eq. (10). [arXiv:2102.01107](https://arxiv.org/abs/2102.01107)
3. A. Buckley et al., *LHAPDF6: parton density access in the LHC precision era*, Eur. Phys. J. C **75**, 132 (2015),
   section 6. [arXiv:1412.7420](https://arxiv.org/abs/1412.7420)
4. LHAPDF documentation: [set metadata](https://www.lhapdf.org/config.html),
   [PDFSet uncertainty API](https://www.lhapdf.org/classLHAPDF_1_1PDFSet.html).
