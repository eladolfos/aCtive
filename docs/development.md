# Developing aCtive

## Agent layout

| Path | Content |
| --- | --- |
| `cteq-active` | The launcher |
| `.claude-plugin/plugin.json` | The Claude Code plugin manifest (name `cteq-active`) |
| `.codex-plugin/plugin.json`, `.agents/plugins/marketplace.json` | The Codex plugin manifest and local marketplace (`cteq-active --codex` needs neither) |
| `bin/` | The `active-*` commands |
| `src/` | Python drivers and calculations, grouped by topic in `src/epump/`, `src/plot/`, `src/core/` and `src/assets/` (see [`src/README.md`](../src/README.md)) |
| `.claude/skills/` | Skills |
| `hooks/hooks.json` and `.claude/hooks/welcome.py` | The welcome hook, which also gives Claude the rules in `AGENTS.md` |
| `.claude/statusline.sh` | The status line |
| `examples/` | Example inputs |
| `tests/` | Tests |
| `tools/` | Maintenance scripts |
| `pdfsets/` | LHAPDF sets bundled for the examples (see `pdfsets/README.txt`) |

## Versions

`VERSION` holds the current version, `MAJOR.MINOR.PATCH`. `CHANGELOG.md` lists the changes in each release, and git tags `vX.Y.Z` mark the releases.

The policy follows Python's and ROOT's: the MAJOR number stays for years, new work goes into MINOR releases, and a breaking change is announced before it happens instead of forcing a new MAJOR. Each number is an independent integer, so 1.9 is followed by 1.10, and 1.25 is normal (Python is at 3.13, with 3 since 2008; ROOT at 6.3x, with 6 since 2014). `tools/update.py` and `tools/release.py` compare versions as numbers.

- Increase **MAJOR** only for a change of era decided on purpose, such as a redesign of all input formats or of the agent's structure. No rule raises it by itself.
- Increase **MINOR** for:
  - new scientific capabilities: a new skill, a new kind of analysis or a new driver;
  - visible changes of behaviour, such as a new default;
  - breaking changes, after a deprecation period (below).
- Increase **PATCH** for fixes and small improvements that do not change what the user gets by default: output formats, interactive plots, plot style, reading more input formats in an existing skill, compatibility with another CLI, and documentation.

**Deprecation.** A key, value, input format, command or skill name that is replaced keeps working for at least **two MINOR releases**, with a warning that names its replacement (as `xlog` → `xscale` in `plot-pdfs`; a renamed skill stays as an alias that warns and points to the new one). It is listed under `### Deprecated` in the CHANGELOG with the version in which it will be removed, and it is removed in a later MINOR release, listed under `### Removed`.

The welcome message reads the version from `VERSION`, so it is written in only one place. To make a release:

1. Describe the changes under `## [Unreleased]` in `CHANGELOG.md`.
2. Run `python3 tools/release.py X.Y.Z`.

The script checks the version, runs the tests, updates `VERSION` and `CHANGELOG.md`, and creates the commit and the `vX.Y.Z` tag. Publish them with `git push && git push origin vX.Y.Z`. Users receive a release (`cteq-active update`) only once its tag is pushed.

The logos are generated from `src/assets/logo.png` with half-block characters (▀ ▄ █), the same method as the DragonWell logo. After changing the PNG, run `python3 tools/make_logo.py` for the colored `src/assets/logo.ans` (40 columns, used by `cteq-active`) and `python3 tools/make_logo.py --mono` for the monochrome `src/assets/logo_welcome.txt` (20 columns, used by the welcome message). Both need Pillow. `--width N` changes the size.

## Tests

Run the tests from the agent folder with `python3 -m unittest discover -s tests`; the tests that need LHAPDF, Matplotlib or plotly are skipped outside the `cteq-active` environment. `CLAUDE.md` lists the full suite.
