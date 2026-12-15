# DragonWell error sets

A fit with `PDFFit_Minuit2` gives only the central PDF. Its Hessian error set is made by a second DragonWell
program, `PDFEVSet`, from the fit's best parameters. aCtive runs it with the template `dragonwell/errorset`, the
command `active-dw-errorset` and the skill `dragonwell-errorset`. This page describes DragonWell v1.0.3.e-beta.1
(`util/PDFEVSet.C`, `src/Calculation/Iterate.C`); the code is the reference.

```
Parameters.yml ──> PDFFit_Minuit2 ──> ForIterate.yml ──> PDFEVSet ──> newpdf_0000.dat ... newpdf_<2N>.dat
   (fit folder)                         (copied)          (error-set folder)
```

## Running it

```sh
active-dw-errorset new errorset_mc1.05 --from-fit mc_scan_fit_mc1.05    # its own run folder; nothing is sent
active-hpcc run errorset_mc1.05                                        # after reviewing it: sends the job
active-hpcc fetch errorset_mc1.05                                      # when the job has ended
active-dw-errorset finish errorset_mc1.05 [--name CT25mc105] [--conf-level 90]
```

Ask the agent: "make the error set of the fit mc_scan_fit_mc1.05".

`new` copies from the fit's folder `Config.yml` and `DataList.yml` (unchanged), `ForIterate.yml`, and, into `run.in`,
its image, `BIND`, `ENV`, `CPUS` and `MEM`. The fit's folder is never written. `errorset_from.json` records which fit
it comes from. The two folders must be in the same project.

- **A finished fit** (copied back with `active-hpcc fetch`): `ForIterate.yml` is copied now. `new` reads the fit's
  log and says whether it converged: its last `Delta Chi2` must be below 0.1 in absolute value, the criterion at
  which `PDFFit_Minuit2` stops. The error set of a fit that is not at its minimum is not meaningful.
- **A fit still running** (sent, its `slurm_job.txt` here): `run.in` gets `AFTER = <fit job>` and
  `COPY = ../<fit folder>/ForIterate.yml`. The error-set job waits in the queue until the fit's job ends
  (`afterany`: the fit ends with exit code 1 even when it succeeds, so `afterok` would never start it) and copies the
  fit's `ForIterate.yml` when it starts. On HPCC both folders are in the same project folder, so the relative path
  works there. Whether the fit converged is seen afterwards, in its log.

`AFTER` and `COPY` are keys of any run card (`docs/run_folders.md`).

## What PDFEVSet does

1. **Initialize** reads `ForIterate.yml` in place of `Parameters.yml` and computes the starting chi2. The
   parameters with a nonzero fit error are the free ones, N in total. `N71`, `N72`, `N73` and the
   `OtherParameters` are written there with error 0, so they stay fixed at their best-fit values.
2. **IterateHessian** finds the Hessian of the chi2 iteratively. Each iteration measures the second derivatives by
   finite differences in the current basis, moves the center if it finds a lower chi2, diagonalizes and updates the
   basis so that the chi2 grows by 1 for a unit step in every direction, and saves `Hessian.save`. It stops when
   `dmeas` (the largest deviation from the identity) is below `dmeasTol`; after 100 iterations it prints
   `WARNING! Iterate doesn't converge` and goes on anyway.
3. **ProduceEVSet** writes member 0 (the center), then two members per eigenvector: member `i` is eigenvector
   `(i+1)/2`, odd members in the `+` direction, even ones in `-`. The distance along the eigenvector solves
   `chi2 - chi2(best fit) + Tier2 = Tolerance`. **2N + 1 members.** If no solution is found between 0 and
   sqrt(`Tolerance`), the log says `must be bracketed`, the distance is 0, and that member is a copy of the central
   one, without any other warning.

## Settings: `ErrorSet` in `Config.yml`

| Key | Template | Meaning |
| --- | --- | --- |
| `Tolerance` | 100.0 | Allowed increase of chi2 + Tier-2 along each eigenvector (default 10 if missing) |
| `Tier2Type` | CTEQ | `CTEQ`, `MSTW`, `MSTWS` or `None`; with `-T2Only`, only the Tier-2 penalty is compared with `Tolerance` |
| `dmeasTol` | 0.008 | Convergence of the Hessian (default 1e-5 if missing) |
| `CalcLevel` | Full | `Full` also computes and prints the chi2 of each member; `PDFOnly` does not |

They are physics choices: the agent changes them only when you ask (`--set Config.yml:ErrorSet.Tolerance=10`).

## Time, and continuing

One Hessian iteration needs at least 2N + 2N(N-1) chi2 evaluations. For N = 33 that is about 2200, about 1.5 h at
the ~2.5 s per evaluation of the mc = 1.05 and 1.1 fits on HPCC (64 CPUs, December 2026). Several iterations are needed, then two
root searches per eigenvector. The template asks for 48 hours.

If the job reaches its time limit, send the same folder again (`active-hpcc run <folder>`): it continues from
`Hessian.save` and does not search again for members that already have a `newpdf.NN.yml`. This folder is the one
exception to "one run folder is one run". **Those files are reused without any check**: after a new fit or other
settings, make a new error-set folder.

## Checking the result: `active-dw-errorset finish`

`finish` reads what PDFEVSet wrote, after `active-hpcc fetch`, and computes nothing:

| It reports | From |
| --- | --- |
| Members written, against 2N + 1 (fewer: the job did not finish; send the folder again) | `newpdf_NNNN.dat`, `ForIterate.yml` |
| The Hessian's last `dmeas`, against `dmeasTol`, and "Iterate doesn't converge" | the logs `run_<job>.out` |
| Members at distance 0 (copies of the central member) and members whose `Delta Chi2` is more than 5 % away from `Tolerance` | the `EV set i: distance = ... Delta Chi2 = ...` lines |

It writes:

- `errorset_members.tsv`: member, eigenvector, direction, distance, Tier-1 and Tier-2 chi2 and `Delta Chi2` of each
  member, as written in the log;
- the LHAPDF set `<name>/` (`<name>.info`, `<name>_NNNN.dat`; the name is the folder's unless `--name` is given)
  with `NumMembers` corrected: DragonWell writes 59 whatever the number of members, so LHAPDF would ignore the rest
  (or fail). `ErrorConfLevel` is DragonWell's 90 whatever `Tolerance` is; `--conf-level` changes it.
  The `.info` is corrected by the same code as `active-dw-info` ([`dragonwell_lhapdf.md`](dragonwell_lhapdf.md)):
  `MCharm`, `MBottom` and `MTop` come from the folder's `Config.yml`, the QCD order from `EvolveOrder`: DragonWell writes 1.3, 4.75 and 172 in
  `newpdf.info` and in the header of every `newpdf.NN.pds`, whatever the fit used (see
  [`pds_to_lhapdf.md`](pds_to_lhapdf.md)). These values are only labels; the PDFs are those of the fit's masses.
  `finish` names the values it changed, and warns when mc lies inside DragonWell's Q grid (above 1.295 GeV and not
  1.3), where the charm threshold falls inside a subgrid of the `.dat` files.

DragonWell's own `newpdf.*` files are left as they are.

**SLURM says `FAILED` (exit code 1) for every DragonWell job**, also when it finished: the `main` of `PDFEVSet` and
of `PDFFit_Minuit2` ends with `return 1`. Judge the job by `finish`, not by `sacct`.

A member at distance 0 is a copy of the central member. The log shows why, before its `EV set` line: `Root must be
bracketed for ZBRNT` after `Try distance = -10 ... Tier2Chi2 = ...`. The chi2 did not rise by `Tolerance` within
the 10 units of distance the root finder tries, so the PDF uncertainty in that direction is missing from the set.

## Outputs of PDFEVSet

| File | Content |
| --- | --- |
| `newpdf_NNNN.dat`, `newpdf.info` | The set in LHAPDF format (`NumMembers` and the masses wrong: use the set made by `finish`) |
| `newpdf.NN.pds` | The same members as CTEQ tables (the header's masses are always 1.3, 4.75, 172) |
| `newpdf.NN.yml` | The parameters of each member |
| `newpdf.ev` | Eigenvalues, eigenvectors, shift and the basis |
| `Hessian.save` | State of the iteration, to continue an interrupted job |
| `IterK_dmeasX.ev` | `newpdf.ev` at each iteration with `dmeas` < 0.1 |

PDFEVSet also writes `mypdf_bestfit.*` and `NewParameters.yml` in its folder when it starts (in the error-set folder,
not the fit's).

## The `.dta` of each member: `active-dw-errorset dta`

`PDFEVSet` computes the chi2 of every dataset for every member but writes no `.dta` per member, and the L2
sensitivity (skill `l2-sensitivity`) needs one `.dta` and one `.pds` per member. DragonWell's `PDFEVSetOnlydta`
(image v1.0.3.e-beta.3 and newer) writes them from the members' `newpdf.NN.yml`, with the K-factors fixed by the
fit's best parameters as in `PDFEVSet`. It does not fit and does not compute the Hessian: 67 members took 4 minutes
on 64 CPUs. The error set itself may come from an older image.

```sh
active-dw-errorset dta errorset_mc1.05_dta --from-errorset errorset_mc1.05   # run folder, template dragonwell/errorset-dta
active-hpcc run errorset_mc1.05_dta                                          # after the user approves it
active-hpcc fetch errorset_mc1.05_dta
active-dw-errorset dta-check errorset_mc1.05_dta
```

- **Error set finished and copied back:** `dta` copies its `Config.yml`, `DataList.yml`, `ForIterate.yml`, and every member's `newpdf.NN.yml` and `newpdf.NN.pds`. The `.pds` are not read by `PDFEVSetOnlydta`; they are there so that the folder is a complete set for the L2 sensitivity.
- **Error set still running:** `run.in` gets `AFTER = <its job>` and one `COPY` per file, and the job takes the files when it starts. The number of members, `2N + 1`, comes from the fit's `ForIterate.yml`. The error set must have been sent first, since the job ID is needed.
- **The image:** the one chosen with `active-dw-image`. It must be v1.0.3.e-beta.3 or newer, otherwise `dta` stops and says so.
- **`dta-check`:**
  - counts the `.dta` and `.pds` against the members;
  - reads `newpdf_dta_chi2.txt` (per member: chi2, Tier-1 = chi2 minus that of member 0, Tier-2, and their sum, which is about `Tolerance` for a member at its eigenvector's limit);
  - lists the members whose sum is 0, copies of the central member (see above), and those more than 5 % away from `Tolerance`;
  - gives the `SET_DIR` and `PREFIX` for the L2 sensitivity.

`PDFChi2Scan` on the LHAPDF set of an error set also writes a `.dta` per member (v1.0.3.e-beta.2 and newer). Its
normalizations and K-factors are those of a chi2 scan, not of the fit, so for an error set use `dta`.
