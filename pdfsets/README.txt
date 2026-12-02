Place each unpacked LHAPDF set in its own directory here. Example:

pdfsets/CT18NNLO/CT18NNLO.info
pdfsets/CT18NNLO/CT18NNLO_0000.dat
pdfsets/CT18NNLO/CT18NNLO_0001.dat
...

Keep the original directory name and all member grids. Run the PDF driver
from the project root with this entry in your plot configuration:
"sets": {"CT18NNLO": "pdfsets"}

For ePump sensitivity plots, also supply the matching per-member dataset
chi-squared values and PDF member CSV described in the project README.
