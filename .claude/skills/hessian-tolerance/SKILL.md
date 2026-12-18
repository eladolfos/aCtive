---
name: hessian-tolerance
description: Measure the tolerance of a Hessian PDF error set — how much the fit chi2 rises at each eigenvector member over the central fit (delta chi2 per member and per pair, dynamic tolerance) — and the factor s = sqrt(T^2/delta chi2) that would move every member to a common tolerance such as delta chi2 = 10, with figures. From a CTEQ fit folder (.sum or .dta per member), a DragonWell error set (newpdf_dta_chi2.txt of PDFEVSetOnlydta) or any table with a member column. Use when the user asks for the delta chi2 or tolerance of the members, how asymmetric the pairs are in chi2, or the scale factors to a common tolerance. To build the rescaled LHAPDF set or check the symmetry of the pairs, use hessian-rescale.
---

# hessian-tolerance

Goal: the delta chi2 of every member and its factor s, computed by `active-tolerance` and reported from its table. Never compute delta chi2 or s yourself. Method and assumptions: `docs/hessian_tolerance.md`.

    delta_i = chi2(member i) - chi2(member 0),   s_i = sqrt(T^2 / delta_i)   (members 2i-1 = +, 2i = -)

## Steps

1. **Find the source** and ask for it if it is not clear; never guess:
   - a fit folder with `<set>.<NN>.sum` and/or `<set>.<NN>.dta` per member (CTEQ fitting code);
   - a DragonWell error set: `newpdf_dta_chi2.txt`, written by `PDFEVSetOnlydta` (the `.dta` step of the `dragonwell-errorset` skill; `PDFEVSet` alone writes no per-member chi2 table);
   - any table whose header starts with `member`, one row per member (e.g. a chi2 scan).
2. **List the columns:** `active-tolerance columns <source>`. **Which column defines the tolerance is a physics choice: show the columns and ask the user every time; never pick one.** Explain them:
   - `.sum`: `chi2f` (Chi2F of the `Last` row, the global fit statistic with penalties) or `chi2r` (Chi2R); `.dta`: `chi2_data_sum` (sum over the data sets, tracks Chi2R). Factors from different columns are not interchangeable.
   - DragonWell `newpdf_dta_chi2.txt`: `chi2` (data only), `Tier1` (= chi2 - chi2 of member 0), `Tier2` (the CTEQ Tier-2 penalty), `Total` (Tier1 + Tier2, what `PDFEVSet` placed at `Tolerance`, 100 by default: with `Total` and T^2 = 100 every s should be 1).
3. **Ask the target T^2 every time; never assume it** (the command has no default). Give the user the context: T^2 = 10 is the common tolerance used to compare fits (Jing et al. 2023, "Tolerance conventions"); T^2 = 100 is CTEQ's 90 % CL tolerance and DragonWell's default `Tolerance` (with `Total`, a check that every s is 1); any other value is fine. Say that the factors and the rescaled set depend on it. If the members are not a complete 0..2N sequence, ask the number of pairs too.
4. **Run it** in a folder for this analysis:
   `active-memory exec --kind hessian-tolerance --input <source> --output <name>/tolerance.tsv -- active-tolerance measure <source> --column <C> --target <T2> --output <name>/tolerance.tsv`
   (a folder as `--input` is fine). It prints per pair delta(+), delta(-), s(+), s(-), warns about members without s (delta <= 0), and ends with the `Next:` command of the rescaled set.
5. **Figures** (`cteq-active` environment): `active-tolerance plot <name>/tolerance.tsv --output <name>/plots/tolerance.png [--formats png pdf] [--interactive] [--latex]` writes `tolerance_delta` (delta per member against T^2, and delta+ - delta- per pair) and `tolerance_s` (s, log axis), each with `figure_data/`. Open the PNGs and look at them before reporting.
6. **Report** from the printed table: the column and target used, member 0's value, the pairs farthest from T^2 and the most asymmetric ones (largest |delta+ - delta-|), the members without s and what that means (the formula gives no factor: look at the fit statistic or scan that direction), and the files. s > 1 extrapolates beyond the original member, s < 1 moves it toward the center.
7. **Always end by offering the next step:** "Do you want the LHAPDF set rescaled to delta chi2 = <T2>?" with a proposed name (`<set>_T<T2>`), and the symmetry check of its pairs. On a yes, follow the `hessian-rescale` skill with this table: ask for the LHAPDF folder of the same set if you do not have it (for `.pds` only, `pds-to-lhapdf` first; for a DragonWell `newpdf`, its LHAPDF set from `dragonwell-errorset`).
