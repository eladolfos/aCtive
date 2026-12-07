#!/usr/bin/env python3
"""
Check the conda environment of aCtive (name and packages from environment.yml).

    python3 tools/check_env.py            report and fix commands
    python3 tools/check_env.py --create   create the environment if it does not exist
    python3 tools/check_env.py --json     machine-readable (used by the welcome hook)
    python3 tools/check_env.py --prefix   print the environment folder (used by cteq-active)
    python3 tools/check_env.py --launcher report without the "conda activate" hint (cteq-active)

Exit code: 0 ready, 1 packages missing, 2 environment missing, 3 conda not found.
Runs with any Python 3 (standard library only), so it works before the environment exists.
"""
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
YML = os.path.join(ROOT, "environment.yml")
# import name of each package; optional ones are only needed by maintenance tools
IMPORTS = {"lhapdf": "lhapdf", "numpy": "numpy", "matplotlib": "matplotlib", "plotly": "plotly", "pillow": "PIL", "pyyaml": "yaml",
           "mathjax": None}
FILES = {"mathjax": "lib/mathjax/es5/tex-svg.js"}   # packages that are files, not Python modules
OPTIONAL = {"pillow", "mathjax"}
OPTIONAL_USE = {"pillow": "tools/make_logo.py", "mathjax": "LaTeX in interactive figures, latex: true; "
                "add it with: conda env update -f environment.yml --prune"}


def env_spec():
    """Environment name and package names from environment.yml (simple parser, no PyYAML)."""
    name, pkgs, in_deps = "cteq-active", [], False
    with open(YML) as f:
        for line in f:
            line = line.split("#")[0].rstrip()
            m = re.match(r"^name:\s*(\S+)", line)
            if m:
                name = m.group(1)
            if re.match(r"^dependencies:", line):
                in_deps = True
                continue
            if in_deps:
                m = re.match(r"^\s+-\s*([A-Za-z0-9_.\-]+)", line)
                if m:
                    pkgs.append(m.group(1))
                elif line and not line.startswith(" "):
                    in_deps = False
    return name, [p for p in pkgs if p != "python"]


def find_conda():
    for c in (os.environ.get("CONDA_EXE"), shutil.which("conda"), shutil.which("mamba"),
              os.path.expanduser("~/miniforge3/bin/conda"), os.path.expanduser("~/miniconda3/bin/conda"),
              os.path.expanduser("~/anaconda3/bin/conda"), "/opt/anaconda3/bin/conda", "/opt/miniconda3/bin/conda"):
        if c and os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return None


def env_prefix(conda, name):
    try:
        out = subprocess.run([conda, "env", "list", "--json"], stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, universal_newlines=True, timeout=60).stdout
        for p in json.loads(out).get("envs", []):
            if os.path.basename(p) == name:
                return p
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    return None


def check_packages(prefix, pkgs):
    """Versions of the packages importable by the environment's Python (None if missing)."""
    py = os.path.join(prefix, "bin", "python")
    if not os.path.isfile(py):
        py = os.path.join(prefix, "python.exe")
    code = ("import glob, importlib, json, os, sys\nr = {'python': sys.version.split()[0]}\n"
            "for pkg, mod in %r.items():\n"
            "    try:\n        m = importlib.import_module(mod)\n"
            "        r[pkg] = str(getattr(m, '__version__', None) or getattr(m, 'version', lambda: 'ok')())\n"
            "    except Exception:\n        r[pkg] = None\n"
            "for pkg, rel in %r.items():\n"
            "    meta = sorted(glob.glob(os.path.join(sys.prefix, 'conda-meta', pkg + '-[0-9]*.json')))\n"
            "    r[pkg] = (os.path.basename(meta[-1])[len(pkg) + 1:].split('-')[0] if meta else 'ok') \\\n"
            "        if os.path.isfile(os.path.join(sys.prefix, rel)) else None\n"
            "print(json.dumps(r))\n"
            % ({p: IMPORTS.get(p) or p for p in pkgs if p not in FILES}, {p: FILES[p] for p in pkgs if p in FILES}))
    try:
        out = subprocess.run([py, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             universal_newlines=True, timeout=120).stdout
        return json.loads(out.strip().splitlines()[-1])
    except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
        return {p: None for p in pkgs}


def status():
    name, pkgs = env_spec()
    r = {"name": name, "conda": find_conda(), "prefix": None, "active": os.environ.get("CONDA_DEFAULT_ENV") == name,
         "packages": {}, "missing": [], "optional_missing": []}
    if not r["conda"]:
        r["code"], r["message"] = 3, "conda not found (install Miniforge: https://conda-forge.org/download/)"
        return r
    r["prefix"] = env_prefix(r["conda"], name)
    if not r["prefix"]:
        r["code"], r["message"] = 2, "conda environment %s does not exist" % name
        r["fix"] = "conda env create -f environment.yml"
        return r
    r["packages"] = check_packages(r["prefix"], pkgs)
    r["missing"] = [p for p in pkgs if r["packages"].get(p) is None and p not in OPTIONAL]
    r["optional_missing"] = [p for p in pkgs if r["packages"].get(p) is None and p in OPTIONAL]
    if r["missing"]:
        r["code"], r["message"] = 1, "%s lacks: %s" % (name, ", ".join(r["missing"]))
        r["fix"] = "conda env update -f environment.yml --prune"
    else:
        r["code"], r["message"] = 0, "%s ready (python %s, %s)" % (
            name, r["packages"].get("python"),
            ", ".join("%s %s" % (p, r["packages"][p]) for p in pkgs if r["packages"].get(p)))
        if not r["active"]:
            r["fix"] = "conda activate %s   (cteq-active does this for you)" % name
    return r


def main():
    args = sys.argv[1:]
    r = status()
    if "--prefix" in args:
        if r["prefix"]:
            print(r["prefix"])
        return 0 if r["code"] == 0 else r["code"]
    if "--json" in args:
        print(json.dumps(r, sort_keys=True))
        return r["code"]
    if "--create" in args and r["code"] == 2:
        print("Creating conda environment %s from environment.yml (this downloads the packages)..." % r["name"])
        rc = subprocess.call([r["conda"], "env", "create", "-f", YML])
        if rc != 0:
            return rc
        r = status()
    mark = {0: "OK", 1: "INCOMPLETE", 2: "MISSING", 3: "NO CONDA"}[r["code"]]
    print("Environment: [%s] %s" % (mark, r["message"]))
    if r["optional_missing"]:
        print("  optional, missing: %s" % ", ".join("%s (%s)" % (p, OPTIONAL_USE.get(p, "optional"))
                                                    for p in r["optional_missing"]))
    if r.get("fix") and not (r["code"] == 0 and "--launcher" in args):   # cteq-active activates it itself
        print("  fix: %s" % r["fix"])
    return r["code"]


if __name__ == "__main__":
    sys.exit(main())
