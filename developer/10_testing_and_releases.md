# 10 · Testing and releases

> **Key idea.** Every driver and hook is tested, tests never touch the user's real data or environment, and a release
> is a git tag that users receive with `cteq-active update`. Versions follow Python and ROOT: the MAJOR number stays
> for years, new work goes into MINOR releases, and breaking changes come only after a deprecation period.

## Tests

```sh
python3 -m unittest discover -s tests                         # quick: tests needing lhapdf/matplotlib/plotly skip
P=$(python3 tools/check_env.py --prefix)
L2_SET_DIR=<folder of a .pds Hessian set> $P/bin/python -m unittest discover -s tests   # full suite
claude plugin validate .                                      # manifest and skills
```

| Module | What it checks |
| --- | --- |
| `test_protect_agent.py` | The protection hook against many commands (allowed and refused) |
| `test_memory.py`, `test_projects.py`, `test_worklog.py` | Records, search, projects, work log |
| `test_l2_dta.py`, `test_analysis.py`, `test_pdf_correlation.py`, `test_pds_plot.py` | Science against references (ePump, LHAPDF), determinism |
| `test_figstyle.py` | Figure style, hybrid axis, figure data, LaTeX labels |
| `test_run_epump_C.py`, `test_run_optimize_C.py`, `test_hpcc_epump.py` | ePump drivers and HPCC commands (no real HPCC) |
| `test_update.py`, `test_version.py`, `test_check_env.py`, `test_expdb.py` | Self-update, versions, environment, experiments database |

**Safety rules.** Tests set `ACTIVE_HOME` and `ACTIVE_MEMORY_DIR` to temporary folders and never write to `~/.active`;
they never run `conda` against the real environment; `update.py` is tested against a local bare clone, never against
GitHub.

## Versions

`VERSION` holds `MAJOR.MINOR.PATCH`; each number is an independent integer, so 1.9 is followed by 1.10.

| Number | When |
| --- | --- |
| MAJOR | Only a change of era decided on purpose (a redesign of all inputs or of the agent). No rule raises it |
| MINOR | A new scientific capability (skill, analysis, driver); a visible change of behaviour, such as a new default; a breaking change after its deprecation period |
| PATCH | Fixes and small improvements that keep the defaults (formats, interactivity, style, more input formats, compatibility) |

**Deprecation.** What is replaced keeps working with a warning naming its replacement for at least two MINOR
releases (`### Deprecated` in the CHANGELOG, with the version that removes it), then it is removed in a MINOR release
(`### Removed`). A renamed skill stays as an alias.

## Releasing

A release is a commit that sets the version, plus a git **tag** `vX.Y.Z` that points to it. Users receive a release
only when its tag is on GitHub. The steps, with the commands:

**1. Choose the number** with the table above, starting from the current version:

```sh
cat VERSION                      # e.g. 1.6.1
git tag --list 'v*' | sort -V    # the releases already made
```

A new skill after 1.6.1 is `1.7.0`; a fix is `1.6.2`.

**2. Commit the work** of the release. `release.py` refuses to run if anything other than `CHANGELOG.md` is
uncommitted:

```sh
git status
git add <files>
git commit -m "Short description of the change"
```

**3. Describe the release** under `## [Unreleased]` in `CHANGELOG.md`, in the sections `### Added`, `### Changed`,
`### Deprecated`, `### Removed` and `### Fixed`. Leave it uncommitted: the script moves it into the release.

**4. Check, then make the release:**

```sh
python3 tools/release.py 1.7.0 --check     # only the checks: number valid, newer, not tagged, tree clean, tests
python3 tools/release.py 1.7.0             # the release
python3 tools/release.py 1.7.0 --co-author "Name <email>"   # the same, adding a Co-Authored-By line
```

The script checks that `1.7.0` has the form `X.Y.Z`, is newer than `VERSION` and has no tag yet, runs the tests, and
then:

- renames `## [Unreleased]` to `## [1.7.0] - <date>` in `CHANGELOG.md`;
- writes `1.7.0` in `VERSION`, `.claude-plugin/plugin.json` and `.codex-plugin/plugin.json`;
- commits them as `Release v1.7.0`;
- creates the annotated tag `v1.7.0` on that commit (the same as `git tag -a v1.7.0 -m "aCtive v1.7.0"`).

Nothing is sent to GitHub yet, so the release can still be undone locally: `git tag -d v1.7.0` deletes the tag and
`git reset --soft HEAD~1` undoes the commit, keeping its changes.

**5. Publish it on GitHub.** The commits and the tag are pushed separately, since `git push` does not send tags:

```sh
git push origin main          # the commits, including "Release v1.7.0"
git push origin v1.7.0        # the tag: from now on, cteq-active update offers 1.7.0
```

**6. Check** that GitHub has it:

```sh
git ls-remote --tags origin v1.7.0     # prints the tag's commit if it is on GitHub
git status -sb                         # "## main...origin/main" with nothing ahead
```

A tag that is published is **never moved or deleted**: users may already have that version. A mistake is fixed with
a new release (`1.7.1`).

## How users update

`cteq-active update` reads the tags on GitHub, moves the agent folder to the latest release, and, if
`environment.yml` changed, offers `conda env update` (it never changes the environment without a yes or
`--update-env`). The launcher prints one line when a newer release is known (`update.py --notify`, cached in
`~/.active/update_check.json`).

## Logo

The logos are generated from `src/assets/logo.png` with half-block characters (▀ ▄ █), the same method as the DragonWell logo. After changing the PNG, run `python3 tools/make_logo.py` for the colored `src/assets/logo.ans` (40 columns, used by `cteq-active`) and `python3 tools/make_logo.py --mono` for the monochrome `src/assets/logo_welcome.txt` (20 columns, used by the welcome message). Both need Pillow. `--width N` changes the size.
