"""Add the ePump workflow to an existing PDFPlot tutorial agent."""
import argparse
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("pdfplot", type=Path, help="directory of the built tutorial agent")
target = parser.parse_args().pdfplot.expanduser().resolve()
source = Path(__file__).resolve().parent
skills = Path(".claude/skills")
if not (target / skills / "plot-pdfs/SKILL.md").is_file() or target == source:
    parser.error("Choose the existing PDFPlot agent folder containing .claude/skills/plot-pdfs/SKILL.md.")

guide = Path("docs/cteq-epump.md")
skill = skills / "epump-analysis/SKILL.md"
files = {
    path: (source / path).read_bytes()
    for path in map(Path, ["src/epump/analysis.py", "src/epump/run_epump_plot.py"])
}
files[guide] = ("# ePump input guide\n\n" + (source / "README.md").read_text().split(
    "## Prepare inputs\n\n", 1)[1]).encode()
files[skill] = (source / skill).read_text().replace("`README.md`", f"`{guide}`").replace(
    "documented in the README", f"documented in `{guide}`").encode()

links = {}
for name in ("plot-pdfs", "epump-analysis"):
    link = target / ".agents/skills" / name
    origin = target / skills / name
    if link.resolve() == origin.resolve():
        continue
    if name == "plot-pdfs" and (link / "SKILL.md").is_file():
        continue  # Keep an existing Codex version of the tutorial skill.
    if link.exists() or link.is_symlink():
        parser.error(f"Existing skill path needs review: {link}")
    links[link] = Path("../..") / skills / name

for relative, content in files.items():
    path = target / relative
    if path.exists() or path.is_symlink():
        if not path.is_file() or path.read_bytes() != content:
            parser.error(f"Existing file differs: {path}")

for relative, content in files.items():
    path = target / relative
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as output:
            output.write(content)
for link, destination in links.items():
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(destination, target_is_directory=True)
print(f"Open {target} in Claude Code or Codex to use plot-pdfs and epump-analysis.")
