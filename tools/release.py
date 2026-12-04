#!/usr/bin/env python3
"""
Make an aCtive release.

    python3 tools/release.py 1.2.0            check, update VERSION, commit, tag v1.2.0
    python3 tools/release.py 1.2.0 --check    only run the checks
    python3 tools/release.py 1.2.0 --co-author "Name <email>"   adds a Co-Authored-By line

Before running it, describe the changes in CHANGELOG.md under "## [Unreleased]". The script:
1. checks that the version is X.Y.Z, newer than VERSION and not tagged yet, and that the
   working tree is clean apart from CHANGELOG.md;
2. runs the test suite;
3. moves the Unreleased notes to "## [X.Y.Z] - <date>", writes VERSION and the version in
   .claude-plugin/plugin.json and .codex-plugin/plugin.json, commits "Release vX.Y.Z" and creates the annotated tag vX.Y.Z.
Nothing is pushed: `git push && git push origin vX.Y.Z` publishes it.
"""
import datetime
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEMVER = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")


def git(*args, check=True):
    r = subprocess.run(["git"] + list(args), cwd=ROOT, stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, universal_newlines=True)
    if check and r.returncode != 0:
        sys.exit("git %s failed:\n%s" % (" ".join(args), r.stdout))
    return r.stdout.strip()


def main():
    argv = sys.argv[1:]
    coauthor = None
    if "--co-author" in argv:
        i = argv.index("--co-author")
        coauthor = argv[i + 1]
        del argv[i:i + 2]
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 1 or not SEMVER.match(args[0]):
        sys.exit("usage: python3 tools/release.py X.Y.Z [--check]")
    new = args[0]
    with open(os.path.join(ROOT, "VERSION")) as f:
        old = f.read().strip()
    if tuple(map(int, new.split("."))) <= tuple(map(int, old.split("."))):
        sys.exit("version %s is not newer than the current %s" % (new, old))
    if git("tag", "--list", "v" + new):
        sys.exit("tag v%s already exists" % new)
    status = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, stdout=subprocess.PIPE,
                            universal_newlines=True).stdout          # not stripped: "XY path" columns
    dirty = [l[3:] for l in status.splitlines() if l[3:] != "CHANGELOG.md"]
    if dirty:
        sys.exit("commit or stash these changes first: " + ", ".join(dirty))

    path = os.path.join(ROOT, "CHANGELOG.md")
    with open(path) as f:
        log = f.read()
    m = re.search(r"## \[Unreleased\]\n(.*?)(?=\n## \[)", log, re.S)
    if not m or not m.group(1).strip():
        sys.exit("describe the changes under '## [Unreleased]' in CHANGELOG.md first")

    tests = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=ROOT)
    if tests.returncode != 0:
        sys.exit("tests failed: nothing was changed")
    if "--check" in sys.argv:
        print("Checks passed for %s -> %s" % (old, new))
        return

    today = datetime.date.today().isoformat()
    log = log.replace("## [Unreleased]\n", "## [Unreleased]\n\n## [%s] - %s\n" % (new, today), 1)
    log = re.sub(r"\n{3,}", "\n\n", log)
    with open(path, "w") as f:
        f.write(log)
    with open(os.path.join(ROOT, "VERSION"), "w") as f:
        f.write(new + "\n")
    files = ["VERSION", "CHANGELOG.md"]
    for rel_manifest in (".claude-plugin/plugin.json", ".codex-plugin/plugin.json"):
        manifest = os.path.join(ROOT, rel_manifest)
        if os.path.isfile(manifest):
            with open(manifest) as f:
                text = f.read()
            with open(manifest, "w") as f:
                f.write(re.sub(r'("version":\s*")[^"]*(")', r"\g<1>%s\g<2>" % new, text, count=1))
            files.append(rel_manifest)
    git("add", *files)
    message = "Release v%s" % new + ("\n\nCo-Authored-By: %s" % coauthor if coauthor else "")
    git("commit", "-m", message)
    git("tag", "-a", "v" + new, "-m", "aCtive v%s" % new)
    print("Released v%s (commit and tag created locally). Publish with:\n  git push && git push origin v%s"
          % (new, new))


if __name__ == "__main__":
    main()
