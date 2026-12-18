---
name: hessian-rescale
description: Build a new LHAPDF Hessian set whose error members are rescaled to a common tolerance (f0 + s (f - f0), with the factors s of hessian-tolerance), and check how symmetric each eigenvector pair is about the central PDF (midpoint M against half-difference D, maps per pair and flavor and profiles in x), comparing the original and the rescaled set. Use when the user asks to rescale a Hessian set to delta chi2 = 10 (or another T^2), for a fixed-tolerance version of a dynamic-tolerance set, or whether the + and - members of the pairs are symmetric. The delta chi2 and the factors themselves come from hessian-tolerance.
---

# hessian-rescale

Goal: the rescaled set and the symmetry tables and figures, all made by `active-rescale` and reported from what it printed. Never rescale grids or compute M, D yourself. Method, assumptions and how to read the figures: `docs/hessian_tolerance.md`.

    f~ = f0 + s (f - f0)      M_i = (f+ + f-)/2 - f0      D_i = (f+ - f-)/2      R_i = rms(M_i) / rms(D_i)

Needs the `cteq-active` environment (NumPy, matplotlib).

## Rescaled set

1. **Inputs:** the LHAPDF set folder (`NAME.info` + `NAME_NNNN.dat`) and the table of `hessian-tolerance` made **from the same set** (its members must match). If the user does not give the table, look in the project memory for one: `active-memory search hessian-tolerance`, then `active-memory show <id>` for its output and command (column and `--target`). Tell the user which table, column and T^2 you found and ask them to confirm it before using it; the factors depend on both. A set that exists only as `.pds` is converted first (`pds-to-lhapdf`). A DragonWell set's `.info` is wrong (NumMembers 59, masses): fix it first (`dragonwell-lhapdf`). If there is no table yet, run `hessian-tolerance` first (it asks the column and T^2).
2. **Ask the new set's name**: it is the output folder's name (e.g. `<set>_T10`); an existing folder is never overwritten.
3. **Run:** `active-memory exec --kind hessian-rescale --input <set folder> --input <tolerance.tsv> --output <new set folder> -- active-rescale set <set folder> <tolerance.tsv> --output <new set folder>`.
4. **Report** from its output: members rescaled and unchanged (members without s are copied as they were: say which), that member 0 is unchanged, and that `ErrorType` and `ErrorConfLevel` are kept but the confidence level is **not** revalidated for the new tolerance. The rescaling assumes a quadratic chi2 and a linear PDF response along each direction: the new members only approximately reach T^2. To check it, the chi2 of the new set must be recomputed with the fit (for DragonWell, `PDFChi2Scan` on the new LHAPDF set with the `dragonwell` skill); offer it.

## Symmetry of the pairs

1. **Run** on the original and on the rescaled set, with the same `--q` (GeV, nearest grid node; default 100), `--xmin`, `--xmax` (default 1e-4, 0.9):
   `active-rescale symmetry <set folder> --output <name>/<set>_symmetry.tsv [--profile <name>/<set>_profile.tsv] [--q Q]`.
   `--profile` (M and D at every x node) is needed only for profile figures. It prints R for g, u, d, s per pair and the largest R overall.
2. **Figures:** `active-rescale plot-map <original sym.tsv> <rescaled sym.tsv> --output <name>/plots/symmetry.png` (pair x flavor maps, shared log color scale; white line at R = 1), and for chosen pairs `active-rescale plot-profile <rescaled profile.tsv> <original profile.tsv> --pair 1 33 --output <name>/plots/profile.png [--flavors g u d s] [--x-scale hybrid|log|linear]` (gray band ±|D| of the first table, M of each). Open the PNGs before reporting.
3. **Report** with the printed numbers: R << 1 is a symmetric pair; R ~ 1 one member near f0; R > 1 both members on the same side of f0. Name the pairs and flavors with R > 1 and how rescaling changed R. M and D are on the stored x f(x, Q); one pair's band is that pair's D, not the uncertainty of the set.
