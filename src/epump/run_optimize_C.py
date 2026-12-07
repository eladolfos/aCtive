#!/usr/bin/env python3
"""
ePump eigenvector optimization (C++ OptimizePDF) driver.

    python3 run_optimize_C.py optimize.in            prepare, run and summarize
    python3 run_optimize_C.py optimize.in --dry-run  prepare and validate only

ePump's optimization rotates the Hessian eigenvectors of a PDF set so that the first optimized
eigenvectors carry as much as possible of the PDF uncertainty of chosen observables (a Higgs cross
section, a distribution, ...). The PDF uncertainty of those observables is unchanged; it is only
concentrated in fewer eigenvectors, so a few members are enough to describe it.

The .in file has 'KEY = VALUE' lines (examples/epump_optimize.in documents every key):
    SIF, OUTPUT_DIR       container image (Apptainer .sif or Docker tag) and output folder
    N_EV_PAIRS            eigenvector pairs of the PDF set (members = 2N+1)
    PDF_IN                prefix of the CTEQ .pds members (…/NAME for NAME.00.pds …)
    PDF_OUT_NAME          name of the optimized members (default NAME_opt)
    OBSERVABLE            path n_points   (repeatable; path without .theory)
    SLURM, CPUS, MEM, TIME
Relative paths are relative to the folder of the .in file.

Outputs in OUTPUT_DIR: outPDFs/<PDF_OUT_NAME>.00-NN.pds (optimized members), epump_optimize_eigenvalues.tsv,
epump_optimize_fractions.tsv, epump_optimize_residuals.tsv (read from ePump's epump.out), figures/ (ePump's
before/after comparison of the first three eigenvectors), epump.out, save.root, manifest.json.

The same .in file and inputs give the same tables ("%.10e", fixed order, no timestamps).
Only the Python standard library is used, and the file is self-contained: it can be copied alone
(for example to MSU HPCC). It does not change run_epump_C.py, the update driver.
"""
import datetime
import hashlib
import json
import os
import subprocess
import sys
import time

EPUMP_PATH_LIMIT = 79          # ePump keeps file names in char[80] buffers
KNOWN = {"SIF", "OUTPUT_DIR", "N_EV_PAIRS", "PDF_IN", "PDF_OUT_NAME", "OBSERVABLE", "SLURM", "CPUS", "MEM", "TIME"}
DEFAULTS = {"SLURM": "False", "CPUS": "1", "MEM": "8G", "TIME": "01:00:00"}
TABLES = ("epump_optimize_eigenvalues.tsv", "epump_optimize_fractions.tsv", "epump_optimize_residuals.tsv")


class InputError(Exception):
    pass


def resolve(base, path):
    """Absolute path; a relative one is relative to base. $VARS and ~ are expanded."""
    return os.path.abspath(os.path.join(base, os.path.expanduser(os.path.expandvars(path))))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def link(src, dst):
    """Create/refresh the symlink dst -> src."""
    if os.path.islink(dst):
        if os.readlink(dst) == src:
            return
        os.remove(dst)
    elif os.path.exists(dst):
        raise InputError("%s exists and is not a symlink; remove it or choose another OUTPUT_DIR" % dst)
    os.symlink(src, dst)


# --------------------------------------------------------------------------- reading and validation

def read_input(filename):
    """Read and check the .in file; returns the settings with absolute paths."""
    if not os.path.isfile(filename):
        raise InputError("input file %s not found" % filename)
    p = dict(DEFAULTS, OBSERVABLE=[])
    with open(filename) as f:
        for n, line in enumerate(f, 1):
            line = line.split("#")[0].strip()
            if not line:
                continue
            if "=" not in line:
                raise InputError("%s line %d: expected KEY = VALUE, got: %s" % (filename, n, line))
            key, value = [s.strip() for s in line.split("=", 1)]
            key = key.upper()
            if key not in KNOWN:
                hint = " (an ePump update key: use run_epump_C.py / active-epump for updates)" if key in (
                    "DATASET", "PDF_TYPE", "DYNAMIC_TOL", "TOLERANCE_SQ", "EPUMP_IN", "L2_SENSITIVITY") else ""
                raise InputError("%s line %d: unknown key %s%s" % (filename, n, key, hint))
            if key == "OBSERVABLE":
                if value:
                    p[key].append(value)
            else:
                p[key] = value
    p["IN_FILE"] = os.path.abspath(filename)
    p["IN_DIR"] = os.path.dirname(p["IN_FILE"])
    for key in ("SIF", "OUTPUT_DIR", "N_EV_PAIRS", "PDF_IN"):
        if not p.get(key):
            raise InputError("%s is missing in %s" % (key, filename))
    if not p["OBSERVABLE"]:
        raise InputError("at least one OBSERVABLE = path n_points line is needed in %s" % filename)
    try:
        p["N_EV_PAIRS"] = int(p["N_EV_PAIRS"])
    except ValueError:
        raise InputError("N_EV_PAIRS must be an integer, got %r" % p["N_EV_PAIRS"])
    p["SLURM"] = p["SLURM"].lower() == "true"
    p["PDF_IN"] = resolve(p["IN_DIR"], p["PDF_IN"])
    p["PDF_OUT_NAME"] = p.get("PDF_OUT_NAME") or os.path.basename(p["PDF_IN"]) + "_opt"
    if "/" in p["PDF_OUT_NAME"]:
        raise InputError("PDF_OUT_NAME is a name, not a path: %r" % p["PDF_OUT_NAME"])
    obs = []
    for v in p["OBSERVABLE"]:
        f = v.split()
        if len(f) != 2:
            raise InputError("OBSERVABLE needs 2 fields (path n_points): %r" % v)
        try:
            obs.append({"path": resolve(p["IN_DIR"], f[0]), "name": f[0], "n_obs": int(f[1])})
        except ValueError:
            raise InputError("OBSERVABLE: n_points must be an integer: %r" % v)
    p["OBSERVABLES"] = obs
    return p


def theory_members(path):
    """Number of members ('Data :' blocks) in a .theory file."""
    with open(path) as f:
        return sum(1 for line in f if line.strip().startswith("Data :"))


def validate(p):
    errors = []
    n = p["N_EV_PAIRS"]
    if n < 1:
        errors.append("N_EV_PAIRS must be positive")
    for d in p["OBSERVABLES"]:
        theory = d["path"] + ".theory"
        if not os.path.isfile(theory):
            errors.append("observable file not found: %s" % theory)
            continue
        blocks = theory_members(theory)
        if blocks and blocks != 2 * n + 1:
            errors.append("%s has %d members ('Data :' blocks); N_EV_PAIRS = %d needs %d" % (theory, blocks, n, 2 * n + 1))
    missing = [p["PDF_IN"] + ".%02d.pds" % k for k in range(2 * n + 1) if not os.path.isfile(p["PDF_IN"] + ".%02d.pds" % k)]
    if missing:
        errors.append("%d of the %d .pds members are missing, first: %s" % (len(missing), 2 * n + 1, missing[0]))
    image = os.path.expandvars(p["SIF"])
    if "$" in image:
        errors.append("SIF = %s: the environment variable is not set (e.g. export EPUMP_SIF=/path/to/epump_v2.0.sif)"
                      % p["SIF"])
    elif image.endswith(".sif"):
        image = resolve(p["IN_DIR"], image)
        if not os.path.isfile(image):
            errors.append("container image not found: %s" % image)
    p["SIF_PATH"] = image
    return errors


# --------------------------------------------------------------------------- preparation

def stage(p, out):
    """Short symlinks in OUTPUT_DIR/inputs/ (ePump's 80-character limit) and the names ePump sees."""
    os.makedirs(os.path.join(out, "inputs"), exist_ok=True)
    os.makedirs(os.path.join(out, "outPDFs"), exist_ok=True)
    used = set()
    for d in p["OBSERVABLES"]:
        label, k = os.path.basename(d["path"]), 2
        while label in used:
            label = "%s_%d" % (os.path.basename(d["path"]), k)
            k += 1
        used.add(label)
        # real paths: the container mounts the real folders, so a link through a symlinked folder
        # (/var on macOS, /mnt/research on HPCC) would be broken inside it
        link(os.path.realpath(d["path"] + ".theory"), os.path.join(out, "inputs", label + ".theory"))
        d["epump_name"] = os.path.join("inputs", label)
    link(os.path.realpath(os.path.dirname(p["PDF_IN"])), os.path.join(out, "inputs", "pdf"))
    p["EPUMP_PDF_IN"] = os.path.join("inputs", "pdf", os.path.basename(p["PDF_IN"]))
    p["EPUMP_PDF_OUT"] = os.path.join("outPDFs", p["PDF_OUT_NAME"])
    longest = ["epump.out", p["EPUMP_PDF_IN"] + ".00.pds", p["EPUMP_PDF_OUT"] + ".00.pds"]
    longest += [d["epump_name"] + ".theory" for d in p["OBSERVABLES"]]
    bad = [x for x in longest if len(x) > EPUMP_PATH_LIMIT]
    if bad:
        raise InputError("path longer than ePump's %d-character limit: %s (shorten the name)" % (EPUMP_PATH_LIMIT, bad[0]))


def epump_in_text(p):
    """ePump's optimization input (ReadInTheory_Optimize): header, observables, PDF in/out."""
    t = ["+++ N(EV pairs)  N(Observable sets)  PDFtype(C)",
         "  %d  %d  C" % (p["N_EV_PAIRS"], len(p["OBSERVABLES"])),
         "+++ ObservableFile  N(Observables)"]
    t += ["%s  %d" % (d["epump_name"], d["n_obs"]) for d in p["OBSERVABLES"]]
    t += ["+++ PDFname  PDFout", "%s  %s" % (p["EPUMP_PDF_IN"], p["EPUMP_PDF_OUT"])]
    return "\n".join(t) + "\n"


def script_text(p, out):
    """run_optimize.sh: optional SLURM header, OptimizePDF in the container, figures to figures/."""
    binds = sorted({out, os.path.realpath(os.path.dirname(p["PDF_IN"]))} |
                   {os.path.dirname(os.path.realpath(d["path"] + ".theory")) for d in p["OBSERVABLES"]})
    sh = ["#!/bin/bash"]
    if p["SLURM"]:
        sh += ["#SBATCH --job-name=epump_opt", "#SBATCH --nodes=1", "#SBATCH --ntasks=1",
               "#SBATCH --cpus-per-task=%s" % p["CPUS"], "#SBATCH --mem=%s" % p["MEM"], "#SBATCH --time=%s" % p["TIME"],
               '#SBATCH --output="%s/run_optimize_%%j.out"' % out, '#SBATCH --error="%s/run_optimize_%%j.err"' % out]
    sh += ["# Written by run_optimize_C.py; run again with:  bash run_optimize.sh",
           'cd "%s" || exit 1' % out, "export OMP_NUM_THREADS=1"]
    image = p["SIF_PATH"]
    if image.endswith(".sif"):
        sh += ["RUNTIME=$(command -v apptainer || command -v singularity)",
               '[ -n "$RUNTIME" ] || { echo "apptainer/singularity not found (module load apptainer?)"; exit 1; }',
               "$RUNTIME exec --cleanenv \\"] + ['  --bind "%s:%s" \\' % (d, d) for d in binds] + \
              ['  --pwd "%s" \\' % out, '  "%s" \\' % image, "  OptimizePDF epump"]
    else:
        sh += ['docker run --rm --platform linux/amd64 --user "$(id -u):$(id -g)" \\'] + \
              ['  -v "%s:%s" \\' % (d, d) for d in binds] + ['  -w "%s" \\' % out, '  "%s" \\' % image, "  OptimizePDF epump"]
    # OptimizePDF's main() returns 1 when it succeeds: 0 and 1 are both accepted here, and the driver
    # checks the outputs afterwards.
    sh += ["rc=$?", "mkdir -p figures",
           'for f in BeforeOptimize_AfterOptimize_*.pdf; do [ -e "$f" ] && mv -f "$f" figures/; done',
           '[ "$rc" -eq 0 ] || [ "$rc" -eq 1 ] || exit "$rc"', "exit 0"]
    return "\n".join(sh) + "\n"


def prepare(p):
    errors = validate(p)
    if errors:
        raise InputError("the optimization cannot run:\n  - " + "\n  - ".join(errors))
    out = resolve(p["IN_DIR"], p["OUTPUT_DIR"])
    os.makedirs(out, exist_ok=True)
    stage(p, out)
    files = {"epump.in": epump_in_text(p), "run_optimize.sh": script_text(p, out)}
    for name, text in files.items():
        with open(os.path.join(out, name), "w") as f:
            f.write(text)
    image = p["SIF_PATH"]
    manifest = {
        "optimize_in": {"path": p["IN_FILE"], "sha256": sha256(p["IN_FILE"])},
        "container": {"image": image, "sha256": sha256(image) if image.endswith(".sif") else "docker image (not hashed)"},
        "inputs": {d["epump_name"] + ".theory": {"path": d["path"] + ".theory", "sha256": sha256(d["path"] + ".theory")}
                   for d in p["OBSERVABLES"]},
        "pdf_in": {"prefix": p["PDF_IN"], "members": 2 * p["N_EV_PAIRS"] + 1,
                   "sha256_00": sha256(p["PDF_IN"] + ".00.pds")},
        "generated": {f: hashlib.sha256(t.encode()).hexdigest() for f, t in sorted(files.items())},
    }
    with open(os.path.join(out, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=1, sort_keys=True)
        f.write("\n")
    return out, os.path.join(out, "run_optimize.sh")


# --------------------------------------------------------------------------- results

def read_block(lines, title):
    """Rows (set, point, values) and the closing lines (Totals, Eigenvalues, Max) of one epump.out table."""
    i = next(k for k, l in enumerate(lines) if title in l)
    head = next(k for k in range(i, len(lines)) if lines[k].strip().startswith("DataSet Obs"))
    rows, extra = [], {}
    for l in lines[head + 1:]:
        f = l.split()
        if not f:
            continue
        if f[0] in ("Totals", "Eigenvalues", "Max"):
            extra[f[0]] = [float(x) for x in f[1:]]
            if f[0] in ("Eigenvalues", "Max"):
                break
            continue
        if not f[0].isdigit():
            break
        rows.append((int(f[0]), int(f[1]), [float(x) for x in f[2:]]))
    return rows, extra


def num(v):
    """Fixed format of the tables; ePump prints -0.00000000 for zero, written here as 0."""
    return "%.10e" % (v if v != 0 else 0.0)


def write_tables(out):
    """Write the three TSV tables from epump.out; returns (eigenvalues, residual max, n points)."""
    with open(os.path.join(out, "epump.out")) as f:
        lines = [l.rstrip("\n") for l in f]
    with open(os.path.join(out, "epump.in")) as f:
        body = [l.split() for l in f if l.strip() and not l.startswith("+++")]
    names = {k: os.path.basename(f[0]) for k, f in enumerate(body[1:-1], 1)}
    frac, fx = read_block(lines, "Fractional contribution of Optimized EV")
    res, rx = read_block(lines, "Residual error from reduced set of EVs")
    eig, rmax, rtot = fx["Eigenvalues"], rx["Max"], rx["Totals"]
    n, npts = len(eig), len(frac)
    ev = ["EV%02d" % (i + 1) for i in range(n)]

    def write(fname, header, rows):
        with open(os.path.join(out, fname), "w") as f:
            f.write("\t".join(header) + "\n")
            for r in rows:
                f.write("\t".join(r) + "\n")

    write(TABLES[0], ["eigenvector", "eigenvalue", "share", "residual_total", "residual_max"],
          [[ev[i], num(eig[i]), num(eig[i] / npts), num(rtot[i]), num(rmax[i])] for i in range(n)])
    write(TABLES[1], ["observable", "point"] + ev,
          [[names[d], str(a)] + [num(v) for v in vals] for d, a, vals in frac])
    write(TABLES[2], ["observable", "point"] + ["EV01-%02d" % (i + 1) for i in range(n)],
          [[names[d], str(a)] + [num(v) for v in vals] for d, a, vals in res])
    return eig, rmax, npts


def summarize(out, p):
    n = p["N_EV_PAIRS"]
    pds = [os.path.join(out, "outPDFs", "%s.%02d.pds" % (p["PDF_OUT_NAME"], k)) for k in range(2 * n + 1)]
    missing = [x for x in pds if not os.path.isfile(x)]
    if missing or not os.path.isfile(os.path.join(out, "epump.out")):
        print("ERROR: OptimizePDF did not write all its outputs (%d of %d .pds members missing); see %s/run_optimize.log"
              % (len(missing), len(pds), out))
        return 1
    try:
        eig, rmax, npts = write_tables(out)
    except (StopIteration, KeyError, ValueError, IndexError) as e:
        print("ERROR: could not read the optimization tables of %s/epump.out (%s)" % (out, e))
        return 1
    print("\nOptimized eigenvectors (%s), %d observable point(s):" % (TABLES[0], npts))
    print("  %-5s %14s %8s %20s" % ("EV", "eigenvalue", "share", "max residual (1..i)"))
    for i in range(min(len(eig), 8)):
        print("  EV%02d  %14.6g %7.1f%% %20.4g" % (i + 1, eig[i], 100 * eig[i] / npts, rmax[i]))
    keep = next((i + 1 for i, m in enumerate(rmax) if m < 0.01), len(rmax))
    print("\n  With the first %d optimized eigenvector(s), less than 1%% of the PDF variance of every point is left."
          % keep)
    print("\nOutputs in %s:" % out)
    print("  outPDFs/%s.00-%02d.pds   (optimized members)" % (p["PDF_OUT_NAME"], 2 * n))
    print("  %s" % "  ".join(TABLES))
    print("  figures/ (ePump's before/after figures, Q = 100 GeV)  epump.out  save.root  manifest.json")
    return 0


def record_in_memory(p, out, status, env, started, seconds, command=None):
    """Record the run in aCtive's local memory when its memory.py is found (../core in aCtive's src/
    layout); elsewhere (HPCC, the ePump repository) nothing happens. Never changes the result."""
    core = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core")
    if os.path.isfile(os.path.join(core, "memory.py")) and core not in sys.path:
        sys.path.insert(0, core)
    try:
        import memory
    except ImportError:
        return
    try:
        rec = memory.record_optimize(p["IN_FILE"], out, status, env, started, seconds,
                                     command or ["run_optimize_C.py", memory.rel(p["IN_FILE"])])
        print("[memory] %s %s" % ("already recorded as" if rec.get("duplicate") else "recorded", rec["id"]))
        return rec
    except Exception as e:  # the result never depends on the memory
        print("[memory] not recorded: %s" % e)


def main(argv):
    args = [a for a in argv[1:] if not a.startswith("--")]
    dry = "--dry-run" in argv
    if len(args) != 1:
        print("usage: python3 run_optimize_C.py optimize.in [--dry-run]")
        return 2
    try:
        p = read_input(args[0])
        out, script = prepare(p)
    except InputError as e:
        print("ERROR: %s" % e)
        return 1
    print("ePump eigenvector optimization: %s" % p["IN_FILE"])
    print("  Output dir   : %s" % out)
    print("  Observables  : %s" % ", ".join("%s (%d)" % (os.path.basename(d["path"]), d["n_obs"]) for d in p["OBSERVABLES"]))
    print("  PDF set      : %s.00-%02d.pds (%d EV pairs)" % (p["PDF_IN"], 2 * p["N_EV_PAIRS"], p["N_EV_PAIRS"]))
    print("  Script       : %s" % script)
    if dry:
        print("Dry run: inputs are valid; nothing was run.")
        return 0
    if p["SLURM"]:
        r = subprocess.run(["sbatch", "--parsable", script], stdout=subprocess.PIPE, universal_newlines=True)
        job_id = r.stdout.strip().split(";")[0]
        if r.returncode != 0 or not job_id:
            print("ERROR: sbatch failed, nothing was submitted")
            return 1
        print("Submitted to SLURM: job %s   (squeue -j %s; logs %s/run_optimize_%s.out)" % (job_id, job_id, out, job_id))
        return 0
    print("Running ePump's OptimizePDF...\n", flush=True)
    started = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    t0 = time.time()
    with open(os.path.join(out, "run_optimize.log"), "w") as log:
        rc = subprocess.call(["bash", script], stdout=log, stderr=subprocess.STDOUT)
    print("  full log: %s" % os.path.join(out, "run_optimize.log"))
    image = p["SIF_PATH"]
    env = {"where": "local", "runtime": "apptainer" if image.endswith(".sif") else "docker", "image": image,
           "image_sha256": sha256(image) if image.endswith(".sif") else None}
    if rc != 0:
        with open(os.path.join(out, "run_optimize.log")) as f:
            tail = f.readlines()[-25:]
        print("ERROR: OptimizePDF exited with code %d. Last lines of the log:\n%s" % (rc, "".join(tail)))
        record_in_memory(p, out, "failed", env, started, round(time.time() - t0, 3))
        return rc
    rc = summarize(out, p)
    record_in_memory(p, out, "ok" if rc == 0 else "failed", env, started, round(time.time() - t0, 3))
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv))
