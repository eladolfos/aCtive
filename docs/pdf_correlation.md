# Correlation between PDF flavors (`pdf-correlation`)

`src/plot/run_pdf_correlation.py` (command `active-pdf-corr`) maps how the PDF uncertainties of two flavors, or of
two x regions of one flavor, are tied together in a Hessian set.

## What is computed

A Hessian set has a central member and N eigenvector directions. For a quantity A (here a PDF at one x and Q) the
change along direction i is

- Hessian with pairs (members central, 1+, 1−, 2+, 2−, …; CTEQ, LHAPDF `hessian`): ΔA_i = (A(i+) − A(i−)) / 2
- symmetric Hessian (LHAPDF `symmhessian`): ΔA_i = A(i) − A(0)

and the correlation of A and B is the cosine of the angle between those N-vectors:

  cos φ = Σ_i ΔA_i ΔB_i / (|ΔA| |ΔB|)

With A = f_a(x₁, Q₁) and B = f_b(x₂, Q₂), cos φ is a function of two variables, drawn as a map in the (x₁, x₂)
plane. +1: the uncertainties move together; −1: in opposite directions; 0: unrelated. |cos φ| > 0.7 is the usual
mark of a strong correlation in CTEQ papers, drawn as contours. For a = b the diagonal x₁ = x₂ is 1 by construction.
f is x f(x, Q); the factor x cancels.

This is the same cosine as ePump's `CalcCorrelation` and LHAPDF's `PDFSet::correlation`. The correlation of a PDF
with an observable (a curve in x) is the `epump-analysis` skill ([`epump_analysis.md`](epump_analysis.md)). Monte
Carlo (replica) sets, such as NNPDF, need the replica (Pearson) correlation and are refused.

## Input

```json
{
  "set": {"CT18NNLO": "pdfsets"},
  "pairs": [["g", "g"], ["g", "u"], ["u", "dbar"]],
  "Q": 100,
  "x": {"min": 1e-5, "max": 0.9, "n": 60, "scale": "hybrid", "split": 0.1},
  "output": "plots/pdf_correlation_CT18NNLO_Q100.png",
  "formats": ["png", "pdf"],
  "interactive": true
}
```

| Key | Meaning |
| --- | --- |
| `set` | One set: `{"NAME": folder containing it}` for LHAPDF, or `{"NAME": {"pds": folder, "prefix": "CT18ev"}}` for CTEQ `.pds` members |
| `pairs` | `[a, b]` pairs of flavor names: `g u d s c b ubar dbar sbar cbar bbar uv dv` (as in `plot-pdfs`; names, not codes: see [`parton_numbering.md`](parton_numbering.md)) |
| `Q`, or `Q1` and `Q2` | Scale in GeV (100); `Q1` for flavor a and `Q2` for flavor b |
| `x` | `min`, `max`, `n`, `scale` (`hybrid`, `log` or `linear`), `split`; the same grid and axes for x₁ and x₂ (1e-5, 0.9, 60, hybrid, 0.1). Hybrid: log below `split`, linear above, `split` at the centre of each axis, with half of the grid points on each side |
| `output` | Base name of the figures: `<output>_<a>_<b>.<format>` |
| `formats`, `interactive` | As in every figure ([`figures.md`](figures.md)) |
| `contours` | Levels drawn as lines ([-0.7, 0.7]) |
| `title` | Text added to the titles |

```sh
active-examples pdf_correlation.json corr.json
active-pdf-corr corr.json --dry-run
active-pdf-corr corr.json
```

## Output

| File | Content |
| --- | --- |
| `<output>.tsv` | `flavor_a, flavor_b, Q1, Q2, x1, x2, cos`, `%.10e`, fixed order: the numbers to report |
| `<output>_<a>_<b>.png` (and `formats`) | The map: x₁ horizontal (flavor a), x₂ vertical (flavor b), blue −1 to red +1, contours |
| `<output>_<a>_<b>.html` | With `interactive`: the plotly map, values on hover |
| `figure_data/<output>_<a>_<b>.data.json` | The map's numbers (`"kind": "map"`, `x`, `y`, `z[j][i]` at x[i], y[j]); `active-replot` rebuilds it |

The driver also prints, for each pair, cos φ at x = 0.001, 0.01, 0.1 and 0.5 (computed there, not interpolated)
and the minimum and maximum over the grid. Same inputs, same bytes.

## Validation

- `tests/test_pdf_correlation.py`: on CT18NNLO, the cosine agrees with LHAPDF's `PDFSet::correlation` to 10 decimals
  for g(x₁, 100 GeV) against d_v(x₂, 10 GeV); the diagonal of g–g is 1; swapping the flavors transposes the map; a
  `.pds` set (CT18up) works; replica sets are refused; the table is byte-identical between runs.
- CT18NNLO, g–g at Q = 100 GeV (`examples/pdf_correlation.json`): the gluon below x ≈ 10⁻³ is strongly correlated
  with itself, and g(10⁻³) against g(0.1) gives cos φ = −0.586: the anticorrelation between small and large x that
  the momentum sum rule requires.
