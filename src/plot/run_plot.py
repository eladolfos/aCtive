"""python src/plot/run_plot.py plot.json: make the plot described by the file and print numbers to quote."""
import json
import sys

import numpy as np

from pdfplot import plot

# 1. Read the JSON file named on the command line (python src/plot/run_plot.py plot.json) into a dictionary.
config = json.load(open(sys.argv[1]))
# 2. `**` hands every key of the dictionary to plot() as an argument: "Q": 2 becomes Q=2.
x, curves = plot(**config)
print("Saved", config.get("output", "plots/pdf_comparison.png"))

first = next(iter(config["sets"]))  # the first set is the reference of the ratios
for flavor in curves[first]:
    for name in config["sets"]:
        cells = []
        for xi in (0.001, 0.01, 0.1, 0.5):
            central, lower, upper = (np.interp(np.log(xi), np.log(x), c) for c in curves[name][flavor])
            ref = np.interp(np.log(xi), np.log(x), curves[first][flavor][0])
            cells.append(f"x={xi:g}: ratio {central / ref:.3f}, band +-{50 * (upper - lower) / abs(central):.1f}%")
        print(f"[{flavor}] {name}: " + " | ".join(cells))
