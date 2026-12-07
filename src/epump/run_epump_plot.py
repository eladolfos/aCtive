"""Plot paired-Hessian correlation cosines or ePump L2 sensitivities."""
import argparse
import csv
import json
import math
from pathlib import Path

from analysis import calculate


def run(config_path):
    config_path = Path(config_path).resolve()
    cfg = json.loads(config_path.read_text())
    kind = cfg['quantity']
    if kind not in ('correlation', 'l2'):
        raise ValueError('quantity must be correlation or l2')
    source = config_path.parent / cfg['pdf_csv']
    with source.open(newline='') as stream:
        reader = csv.DictReader(stream)
        expected = ['x'] + [f'member_{i}' for i in range(len(cfg['observable_members']))]
        if reader.fieldnames != expected:
            raise ValueError(f'CSV columns must be {expected}')
        points = []
        for row in reader:
            x = float(row['x'])
            if not math.isfinite(x) or not 0 < x <= 1:
                raise ValueError('x must be finite and in (0, 1]')
            cosine, l2 = calculate([row[name] for name in expected[1:]], cfg['observable_members'])
            points.append((x, cosine if kind == 'correlation' else l2))
    if not points or any(a[0] >= b[0] for a, b in zip(points, points[1:])):
        raise ValueError('CSV needs at least one row with strictly increasing x values')
    if all(value is None for _, value in points):
        raise ValueError('Quantity is undefined at every x value')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'plot'))
    import figstyle  # shared style and output of aCtive's figures
    figstyle.mpl_style(bool(cfg.get('latex')))
    output = config_path.parent / cfg['output']
    output.parent.mkdir(parents=True, exist_ok=True)
    xs = figstyle.XScale(cfg.get('xscale', 'hybrid'), points[0][0], points[-1][0], float(cfg.get('x_split', 0.1)))
    fig, ax = plt.subplots()
    ax.plot([x for x, _ in points], [v if v is not None else math.nan for _, v in points])
    ax.axhline(0, color='black', linewidth=0.7)
    ax.set_xlabel('x')
    ax.set_ylabel('Correlation cosine' if kind == 'correlation' else r'$L_2$ sensitivity')
    ax.set_title(cfg.get('title', ''))
    if kind == 'correlation':
        ax.set_ylim(-1.05, 1.05)
    figstyle.science_axes(ax)
    xs.apply(ax)
    fig.tight_layout()
    files = figstyle.save_figure(fig, str(output), cfg.get('formats'))
    plt.close(fig)
    label = 'Correlation cosine' if kind == 'correlation' else 'L2 sensitivity'
    curve = figstyle.series(label, [x for x, _ in points], [v for _, v in points])
    data_file = figstyle.save_data(str(output), cfg.get('title', ''),
                                   [figstyle.panel([curve], '', 'x', label, xs,
                                                   y_range=(-1.05, 1.05) if kind == 'correlation' else None,
                                                   hlines=[0.0])],
                                   {'tool': 'epump-analysis', 'quantity': kind, 'source': cfg['pdf_csv']})
    files.append(data_file)
    if cfg.get('interactive'):
        if not figstyle.plotly_available():
            raise ImportError('interactive: true needs plotly (conda environment cteq-active)')
        latex = figstyle.html_latex(bool(cfg.get('latex')))
        pf = figstyle.plotly_from_data(figstyle.load_data(data_file), latex)    # the same numbers as the figure
        pf.update_layout(width=800, height=500, hovermode='closest')
        files.append(figstyle.save_html(pf, figstyle.html_path(str(output)), latex))
    for f in files:
        print(f'Saved {f}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('config', help='JSON plot configuration')
    args = parser.parse_args()
    run(args.config)


if __name__ == '__main__':
    main()
