# DragonWell parametrizations

The functional forms of the PDFs at the starting scale `Qini` that DragonWell can fit. They are the `case`s of
`gfuns::fcn` in `MainCode/src/CTEQHelper/gfuns.C` (DragonWell v1.0.3.e-beta.1; the file in the image
`dragonwell_v1.0.3.e-beta.1.sif` is identical to the one in `~/Documents/Dragonwellv1.0.2.e/MainCode/`). This page
describes that code; the code is the reference.

Choosing or changing a parametrization is a physics choice: the agent does it only when the user asks for it
explicitly, and says so in the report.

## Where it is chosen: `Parameters.yml`

```yaml
Parameter:                     # the fit parameters: [id, name, start, step, low, high]
  - parameter: [ 1,  A1glu,   0.53101,  0.05,   0.0,   1.0]
  ...
PDFParameterization:
  IFun: 1                      # the framework, see below
ShapeMatch:                    # [flavor, functional form, [ids of the parameters used as a1 ... a15]]
  - parameter: [gluon, 406, [  1,  2,  3,  4,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0,  0]]
  ...
CentralValue:                  # [flavor, momentum fraction, B0, [values of a1 ... a15]]
  - parameter: [gluon, 0.3596852,  0.0000000,  [ 1.96973, 2.34865, 5.25003, -2.14729, 0.0, ...]]
```

- **`ShapeMatch`** gives each flavor a functional form (the number, from the table below) and says which fit
  parameter is its `a1`, `a2`, … `a15`. Position *k* of the list is `ak`; a parameter id there makes `ak` that fit
  parameter (two flavors may share one, as `dmu` and `dpu` do), and `0` keeps `ak` fixed at its `CentralValue`.
- **`Parameter`** lists the fit parameters: `[id, name, start, step, low, high]`. A `step` of 0 fixes the
  parameter. `PDFFit_Minuit2` does not use `low` and `high` (`SetLimits` is commented out in
  `GlobalFittingCore.h`), and a parameter linked in `ShapeMatch` starts from its `CentralValue`, not from `start`:
  several of DragonWell's own example files have starts outside the limits for that reason.
- **`CentralValue`** holds, in the same flavor order, the momentum fraction, `B0` (for `str`, the strange fraction of
  the sea), and the values of `a1` … `a15` used where `ShapeMatch` has a `0`. It also gives the starting value of
  the linked parameters.
- **`IFun`** chooses the framework that builds the partons from these flavors:

| `IFun` | Framework |
| --- | --- |
| 1 | CT18 (the default, and every template) |
| 2 | CT18As (adds `svl`, the strange valence `s - sbar`) |
| 3 | CT25As |
| 999 | Fantomas CT18 (its own forms, not `gfuns`; `ShapeMatch` uses parton codes) |
| 99901 | Fantomas combined with `gfuns` |

**Flavors** with `IFun = 1`: `dv`, `uv` (valence), `gluon`, `str` (strange), `dpu` = d̄ + ū and `dmu`, a function of
the ratio r = d̄/ū:

$$\texttt{dmu} = \tan\left(\frac{\pi}{2}\,\frac{r-1}{r+1}\right),\qquad r = 1 \Leftrightarrow \texttt{dmu} = 0 .$$

The `dpu` and `dmu` forms contain the same d̄ and ū (with the same parameters), the first returns their sum and the
second their ratio in this form. In the CT18 framework the normalizations come from the sum rules: `uv` integrates to
2 and `dv` to 1, the gluon carries the momentum of its `CentralValue`, the strange sea (B0/3) of the rest, and `dpu`
what is left.

## Common pieces

All forms below use the same building blocks:

- **Prefactor** P(x) = x^(a1 - 1) (1 - x)^ã2, where ã2 is a2 mapped to be positive (a soft-plus):
  ã2 = a2 if a2 > 4; 0.1 e^(10 a2) if a2 < -4; 0.1 ln(1 + e^(10 a2)) otherwise. Some forms map a3 or a4 the same way;
  they are marked ã3, ã4.
- **Bernstein polynomials** in a variable y(x) between 0 and 1: B^n_k(y) = C(n,k) y^k (1 - y)^(n-k). A form either
  multiplies P by a sum of them, or puts the sum in an exponential.
- **`sinh` and `exp` maps.** `sinh(ak)` lets a coefficient take any sign with a smooth scale; `exp(ak)` keeps it
  positive.
- **Positivity.** In the d̄/ū forms, a negative d̄ or ū is set to 0; `dmu` returns 10^15 when ū = 0.
- **x stretch** (forms 310, 705, 205, 204, 3319): when 15 parameters are given and a13 or a14 is not zero, x is first
  replaced by xstretch(x; a13, a14) = [1 / (1/(x^6 + a13^6) + (1 - a14^6)/a14^6)]^(1/6).

## The forms

| Form | Flavor | Family (comment in the code) | y(x) | Shape | Parameters used |
| --- | --- | --- | --- | --- | --- |
| 11849 | any | CT14-style | 1 - (1 - x^(1-a3))^(1+a3) | P · [a4, a5, a6, (3+2a1)/3, 1] · B⁴ | a1–a6 |
| 60 | charm | BHPS intrinsic charm | – | x²[(1-x)(1+10x+x²)/3 + 2x(1+x) ln x] | none |
| 848 | gluon | CT18NNLO | √x | P · [sinh a3, sinh a4, (3+2a1)/3, 1] · B³ | a1–a4 |
| 981 | uv, dv | CT18NNLO | √x | P · [sinh a3, sinh a4, sinh a5, 1 + a1/2, 1] · B⁴ | a1–a5 |
| 218 | dpu | CT18NNLO | 1 - (1 - √x)^a3 | d̄ + ū | a1–a12 |
| 219 | dmu | CT18NNLO | 1 - (1 - √x)^a3 | tan form of d̄/ū | a1–a12 |
| 220 | str (and svl with IFun 2) | CT18NNLO | 1 - (1 - √x)^a3 | P · [1, a4, a5, a6, a7, a8] · B⁵ | a1–a8 |
| 310 | dv | CT25prel | x^2.5 (after the stretch) | x^(a1-1)(1-x)^(ã2 + a6(1-x)) · [sinh a3, sinh a4, sinh a5, 1 + (a1-1)/10, 1] · B⁴ | a1–a6, a13, a14 |
| 705 | uv | CT25prel | √x (after the stretch) | P · exp([a3, a4, a5, 0.9(a1-1), 0.4(a1-1), 0] · B⁵) | a1–a5, a13, a14 |
| 406 | gluon | CT25prel | x^0.1 | P · e^(c(y-1)) · [sinh a3, sinh a4, 1] · B², c = 2(sinh a4 - 1) + 10(1 - a1) | a1–a4 |
| 1406 | gluon | CT25 (Fortran `pn25`), DragonWell v1.0.3.e-beta.6 and newer | x^0.1 | the 406 form − a6 · x^a7 · (1−x)^25 (a second low-x pole, MSHT style) | a1–a4, a6, a7 |
| 205 | dmu | CT25prel | 1 - (1 - √x)^(e^a4) (after the stretch) | tan form; d̄, ū below | a1–a14 |
| 204 | dpu | CT25prel | as 205 | d̄ + ū of 205 | a1–a14 |
| 3319 | str | CT25prel | x^a3 (after the stretch) | P · [1, a4, a5, a6, a7, a8] · B⁵ | a1–a8, a13, a14 |
| 881 | uv | CT25 candidate 072 | √x | P · [sinh a3, sinh a4, sinh a5, (a1+1)/2, 1] · B⁴ | a1–a5 |
| 215 | dmu | CT25 candidate 072 | √x (e^a4 + (1 - e^a4)√x) | tan form; d̄, ū below | a1–a12 |
| 214 | dpu | CT25 candidate 072 | as 215 | d̄ + ū of 215 | a1–a12 |
| 99400 | dv, uv, gluon, str | CT25 candidate 118 | x^a3 | P · exp([a4, a5, a6, a7, a8] · B⁴) | a1–a8 |
| 99403 | dmu | CT25 candidate 118 | x^a5 | tan form; d̄, ū below | a1–a9, a11–a14 |
| 99404 | dpu | CT25 candidate 118 | x^a5 | d̄ + ū of 99403 | a1–a9, a11–a14 |
| 704 | dv (uv in 243) | CT25 candidate 156 | x | P · exp([a3, a4, a5, (9/20)(a1-1), (a1-1)/5, 0] · B⁵) | a1–a5 |
| 253 | gluon | CT25 candidate 156 | x | P · exp([a3, a4, (7/12)(a1-1), (a1-1)/4, 0] · B⁴) | a1–a4 |
| 203 | dmu | CT25 candidate 156 | 1 - (1 - √x)^a3 | tan form; d̄, ū below | a1–a12 |
| 202 | dpu | CT25 candidate 156 | as 203 | d̄ + ū of 203 | a1–a12 |
| 586 | dv | CT25 candidate 169 | √x | x^(a1-1)(1-x)^1.6 · exp([a3, a4, (2/3)(a1-1), 0] · B³) · [1 + e^a5 (1-x)^(ã2-1.6)] | a1–a5 |
| 996 | str | CT25 candidate 169 | 1 - (1 - √x)^a3 | P · [(1-y)⁴ + y] | a1–a3 |
| 285 | dmu | CT25 candidate 243 | √x (e^a3 + (1 - e^a3)√x) | tan form; d̄, ū below | a1–a12 |
| 284 | dpu | CT25 candidate 243 | as 285 | d̄ + ū of 285 | a1–a12 |
| 8424 | s - sbar | CT25As | x^a3 (typically a3 = 0.5) | P · (y - xmin)(y - x0)(y - xmax): one zero crossing | a1–a6 |

`[c0, c1, …, cn] · Bⁿ` means c0 B^n_0(y) + c1 B^n_1(y) + … + cn B^n_n(y).

### d̄ and ū of the sea forms

| Forms | d̄ | ū |
| --- | --- | --- |
| 218, 219 (CT18NNLO) | P · [1, a4, a5, a6, a7, 1] · B⁵ | P · [1, a8, a9, a10, a11, a12] · B⁵ |
| 205, 204 (CT25prel) | x^(a1-1)(1-x)^ã2 e^(2(1-a1)√x) · [1, sinh a5, sinh a6, sinh a7, e^a8, e^a8] · B⁵ | x^(a1-1)(1-x)^ã3 e^(2(1-a1)√x) · [1, sinh a9, sinh a10, sinh a11, e^a12, e^a12] · B⁵ |
| 215, 214 (candidate 072) | x^(a1-1)(1-x)^ã2 · exp([0, a5, a6, a7, a8, a8 + 0.4(a1-1)/(e^a4 - 2)] · B⁵) | x^(a1-1)(1-x)^ã3 · [1, sinh a9, sinh a10, sinh a11, e^a12] · B⁴ |
| 99403, 99404 (candidate 118) | x^(a3-1)(1-x)^ã4 · exp([a11, a12, a13, a14, 0] · B⁴) | x^(a1-1)(1-x)^ã2 · exp([a6, a7, a8, a9, 0] · B⁴) |
| 203, 202 (candidate 156) | P e^(2(1-a1)√x) · [1, a4, a5, a6, a7, a7] · B⁵ | P e^(2(1-a1)√x) · [1, a8, a9, a10, a11, a12] · B⁵ |
| 285, 284 (candidate 243) | P e^(c_d √x) · [1, a4, a5, a6, a7, a8] · B⁵, c_d = 2 - 2a1 + 5(e^a3 - 2)(1 - a7/a8) | P e^(c_u √x) · [1, a9, a10, a11, a12] · B⁴, c_u = 2 - 2a1 + 4(e^a3 - 2)(1 - a11/a12) |

In the candidate 118 forms d̄ and ū have their own small-x and large-x exponents (a1, ã2 for ū; a3, ã4 for d̄), and
a10 and a15 are not used. Form 8424: x0 = 1/(1 + e^a4) is between 0 and 1; xmin and xmax are a5 and a6 in order,
with xmin ≥ 10^-6 and xmax ≤ 1 (usually fixed).

## Example parametrization files

DragonWell ships complete `Parameters.yml` files of the CTEQ fits and candidates in
`MainCode/src/Calculation/Input/` of its code (inside the image, `/opt/software/MainCode/src/Calculation/Input/`).
The 17 files of v1.0.3.e-beta.1 are copied, for the group only, to
`/mnt/research/CT25NLO/software/DragonWell_v1.0.2.e/Examples/Parameters/` on MSU HPCC:

| File | IFun | dv | uv | gluon | dmu | dpu | str |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `Parameters.yml` | 1 | 981 | 981 | 848 | 219 | 218 | 220 |
| `Parameters_CT25.yml`, `_003`, `_288`, `_pp928a016`; the aCtive templates | 1 | 310 | 705 | 406 | 205 | 204 | 3319 |
| `Parameters_072.yml` | 1 | 310 | 881 | 848 | 215 | 214 | 3319 |
| `Parameters_118.yml`, `_163`, `_197`, `_287` | 1 | 99400 | 99400 | 99400 | 99403 | 99404 | 99400 |
| `Parameters_156.yml` | 1 | 704 | 705 | 253 | 203 | 202 | 3319 |
| `Parameters_169.yml` | 1 | 586 | 705 | 406 | 205 | 204 | 996 |
| `Parameters_243.yml` | 1 | 704 | 704 | 848 | 285 | 284 | 996 |
| `Parameters_281.yml` | 1 | 704 | 705 | 253 | 203 | 202 | 996 |
| `Parameters_286.yml` | 1 | 981 | 981 | 848 | 219 | 218 | 996 |
| `Parameters_CT18As.yml` (adds `svl` = 220) | 2 | 981 | 981 | 848 | 219 | 218 | 220 |
| `Parameters_Fantomas.yml` (`dbar`, `ubar` instead of `dmu`, `dpu`) | 999 | Fantomas | | | | | |

Files with the same forms differ in which parameters are free, their starting values and limits.

## Choosing a parametrization: `active-dw-param`

DragonWell chooses the form flavor by flavor, so a fit can mix them (`Parameters_169.yml` does). Changing a flavor's
form means changing three blocks together: its `ShapeMatch` line, its `CentralValue` values (they differ from form to
form) and the `Parameter` lines of the ids it links. `active-dw-param` does it by copying them from another file, an
example of the group's or a file the user gives, so that no value is written by hand:

```sh
active-dw-param examples                              # the group's examples on HPCC and their forms
active-dw-param show Parameters_072.yml               # one file: form, family and parameters of each flavor
active-dw-param show fit                              # the Parameters.yml of a run folder
active-dw-param take fit --from Parameters_072.yml --flavor gluon             # gluon of 072, the rest unchanged
active-dw-param take fit --from my_params.yml --flavor dmu --out alt.yml      # dmu (and dpu) of a given file, to a new file
```

- `--from` is a path (a file or a run folder) or the name of an example, read over the open SSH connection.
- `dmu` and `dpu` build the same d̄ and ū from the same parameters, so naming one takes both.
- The source and the target must have the same `IFun`.
- Parameters only the replaced forms used are removed; every other line, comments included, stays as it is. When a
  taken parameter is also used by a flavor that keeps its form (the valence pair `A1uvl`, `A2uvl`, or `A1dpu` in
  the strange), it says so: the fit starts such a parameter from the `CentralValue` of the last flavor in
  `ShapeMatch` that links it.
- It lists every change and checks the result. It refuses a run folder that has already run.
- A whole file is used as it is: copy it as the run folder's `Parameters.yml`, or give several to a scan
  (`active-dw-scan prepare <base> --out <scan> --parameters A.yml B.yml`).

By hand on a development node: `singularity exec $SIF cat /opt/software/MainCode/src/Calculation/Input/Parameters_072.yml`.

## What `active-run check` verifies

- Every `ShapeMatch` form is one of the table above (for `IFun` 1, 2 and 3), and `dmu`/`dpu` are a pair
  (219/218, 205/204, 215/214, 99403/99404, 203/202, 285/284).
- Every id it links is in the `Parameter` list; a warning if a parameter is linked to an `ak` its form does not read.
- `CentralValue` lists the same flavors in the same order, with a value for every linked entry.
- A start outside `[low, high]` is only a warning: `PDFFit_Minuit2` does not apply the limits.

It prints the forms it read (`parametrization: IFun 1, dv 310, uv 705, ...`). The 17 example files all pass.
