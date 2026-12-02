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
    output = config_path.parent / cfg['output']
    output.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots()
    ax.plot([x for x, _ in points], [v if v is not None else math.nan for _, v in points])
    ax.axhline(0, color='black', linewidth=0.7)
    ax.set_xscale('log')
    ax.set_xlabel('x')
    ax.set_ylabel('Correlation cosine' if kind == 'correlation' else r'$L_2$ sensitivity')
    ax.set_title(cfg.get('title', ''))
    if kind == 'correlation':
        ax.set_ylim(-1.05, 1.05)
    fig.tight_layout()
    fig.savefig(output)
    plt.close(fig)
    print(f'Saved {output}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('config', help='JSON plot configuration')
    args = parser.parse_args()
    run(args.config)


if __name__ == '__main__':
    main()
