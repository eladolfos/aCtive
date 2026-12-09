"""python src/plot/run_plot.py plot.json: make the plot described by the file and print numbers to quote."""
import json
import os
import sys

import numpy as np

from pdfplot import plot

# 1. Read the JSON file named on the command line (python src/plot/run_plot.py plot.json) into a dictionary.
config = json.load(open(sys.argv[1]))
# 2. Relative paths in the file (set folders, "output") start at the file's folder, as in the other drivers,
#    so an analysis folder holds its plot.json and its plots wherever the command is run from.
here, start = os.path.dirname(os.path.abspath(sys.argv[1])), os.getcwd()
os.chdir(here)
# 3. `**` hands every key of the dictionary to plot() as an argument: "Q": 2 becomes Q=2.
x, curves, files = plot(**config)
for f in files:
    print("Saved", os.path.relpath(os.path.join(here, f), start))

first = next(iter(config["sets"]))  # the first set is the reference of the ratios
for flavor in curves[first]:
    for name in config["sets"]:
        cells = []
        for xi in (0.001, 0.01, 0.1, 0.5):
            central, lower, upper = (np.interp(np.log(xi), np.log(x), c) for c in curves[name][flavor])
            ref = np.interp(np.log(xi), np.log(x), curves[first][flavor][0])
            cells.append(f"x={xi:g}: ratio {central / ref:.3f}, band +-{50 * (upper - lower) / abs(central):.1f}%")
        print(f"[{flavor}] {name}: " + " | ".join(cells))
