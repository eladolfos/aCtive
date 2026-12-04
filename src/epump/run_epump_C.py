#!/usr/bin/env python3
"""
ePump (C++) driver.

    python3 run_epump_C.py analysis.in            prepare, run and summarize
    python3 run_epump_C.py analysis.in --dry-run  prepare and validate only

The analysis .in file describes one ePump analysis with 'KEY = VALUE' lines (see
epump_analysis.in for every key). Relative paths are relative to the folder of the .in file.

1. read_input:    reads the .in file; an existing classic ePump .in (EPUMP_IN) can be used
                  instead of the inline settings.
2. validate:      checks every input file before anything runs (dataset .data/.theory, PDF
                  members, tolerance file, ePump's 80-character path limit).
3. prepare:       writes in OUTPUT_DIR: inputs/ (short symlinks to the inputs), epump.in,
                  epump_alphas.in, job.txt (for RunAnalysis), run_epump.sh, manifest.json.
4. run_epump.sh   runs RunAnalysis inside the container (Apptainer/Singularity .sif, or a
                  Docker image tag) in this terminal or as a SLURM job.
5. summarize:     prints the chi2 / alpha_s tables written by RunAnalysis.

The same .in file and inputs always give the same files: no timestamps, no randomness,
fixed ordering and fixed numeric formatting ("%.10e") in the tables.
Only the Python standard library is used.
"""
import datetime
import hashlib
import json
import os
import shlex
import subprocess
import sys
import time

EPUMP_PATH_LIMIT = 79          # ePump keeps file names in char[80] buffers
ACTION_KEYS = ["LMSCAN_DRAWLIST", "LMSCAN_PDF", "LMSCAN_OBS", "L2_SENSITIVITY",
               "ALPHAS_LMSCAN_PDF", "ALPHAS_LMSCAN_OBS", "ALPHAS_CORRELATION"]
REPEATABLE = set(["DATASET", "ALPHAS_DATASET"] + ACTION_KEYS)
KNOWN = REPEATABLE | set([
    "SIF", "OUTPUT_DIR", "EPUMP_IN", "ALPHAS_EPUMP_IN",
    "N_EV_PAIRS", "PDF_TYPE", "PDF_IN", "PDF_OUT_NAME", "DIAGONAL_QUAD", "DYNAMIC_TOL",
    "TOLERANCE_SQ", "CORRELATION_COSINE",
    "ALPHAS_N_EV_PAIRS", "ALPHAS_PDF_IN", "ALPHAS_DYNAMIC_TOL", "ALPHAS_TOLERANCE_SQ",
    "SLURM", "CPUS", "MEM", "TIME"])
DEFAULTS = {"PDF_TYPE": "N", "DIAGONAL_QUAD": "N", "DYNAMIC_TOL": "N", "TOLERANCE_SQ": "100.0",
            "CORRELATION_COSINE": "N", "SLURM": "False", "CPUS": "1", "MEM": "8G",
            "TIME": "01:00:00"}


class InputError(Exception):
    pass


# --------------------------------------------------------------------------- reading

def read_input(filename):
    """Read 'KEY = VALUE' lines. '#' starts a comment. Repeatable keys become lists."""
    if not os.path.isfile(filename):
        raise InputError("input file %s not found" % filename)
    p = dict(DEFAULTS)
    for k in REPEATABLE:
        p[k] = []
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
                raise InputError("%s line %d: unknown key %s" % (filename, n, key))
            if key in REPEATABLE:
                if value:
                    p[key].append(value)
            else:
                p[key] = value
    p["IN_FILE"] = os.path.abspath(filename)
    p["IN_DIR"] = os.path.dirname(p["IN_FILE"])
    for key in ["SIF", "OUTPUT_DIR"]:
        if not p.get(key):
            raise InputError("%s is missing in %s" % (key, filename))
    p["SLURM"] = p["SLURM"].lower() == "true"
    return p


def resolve(base, path):
    """Absolute path; a relative one is relative to base. $VARS and ~ are expanded."""
    return os.path.abspath(os.path.join(base, os.path.expanduser(os.path.expandvars(path))))


def yn(value, key):
    v = value.strip().upper()
    if v not in ("Y", "N"):
        raise InputError("%s must be Y or N, got %r" % (key, value))
    return v


def parse_dataset(value, base, key):
    """'path n_obs Y/N error_type weight' -> dict (path resolved relative to base)."""
    f = value.split()
    if len(f) != 5:
        raise InputError("%s needs 5 fields (path n_obs data? error_type weight): %r" % (key, value))
    try:
        d = {"path": resolve(base, f[0]), "name": f[0], "n_obs": int(f[1]),
             "data": yn(f[2], key), "error_type": int(f[3]), "weight": float(f[4])}
    except ValueError:
        raise InputError("%s: n_obs and error_type must be integers, weight a number: %r" % (key, value))
    if d["error_type"] not in (1, 2, 3):
        raise InputError("%s: error type must be 1, 2 or 3: %r" % (key, value))
    if d["data"] == "N":
        # ePump's reader (ReadIn.C) consumes the next line's tokens for 'N' datasets
        raise InputError("%s: datasets with data? = N are not supported by ePump's input reader; "
                         "use Y with weight 0 to include a dataset without fitting it: %r" % (key, value))
    d["weight_text"] = f[4]
    return d


def read_classic(filename):
    """Parse a classic ePump .in file into the inline settings (paths relative to its folder)."""
    base = os.path.dirname(os.path.abspath(filename))
    with open(filename) as f:
        lines = [l.rstrip("\n") for l in f]
    body = [l for l in lines if l.strip()]
    if len(body) < 3 or not body[0].lstrip().startswith("+++"):
        raise InputError("%s is not a classic ePump .in file" % filename)
    g = body[1].split()
    s = {"N_EV_PAIRS": g[0], "PDF_TYPE": g[2], "DIAGONAL_QUAD": g[3], "DYNAMIC_TOL": g[4],
         "TOLERANCE_SQ": g[5] if len(g) > 5 else "100.0", "DATASET": []}
    ndata = int(g[1])
    for l in body[3:3 + ndata]:
        f = l.split()
        s["DATASET"].append(" ".join([resolve(base, f[0])] + f[1:5]))
    rest = body[3 + ndata:]
    if len(rest) >= 2 and rest[0].lstrip().startswith("+++"):
        f = rest[1].split()
        s["PDF_IN"] = resolve(base, f[0])
        if len(f) > 1:
            s["PDF_OUT_NAME"] = os.path.basename(f[1])
    return s


def settings(p, prefix):
    """Update settings of the main ('') or alpha_s ('ALPHAS_') ePump run."""
    base = p["IN_DIR"]
    classic = p.get(prefix + "EPUMP_IN")
    if classic:
        cfile = resolve(base, classic)
        if not os.path.isfile(cfile):
            raise InputError("%sEPUMP_IN file not found: %s" % (prefix, cfile))
        s = read_classic(cfile)
        s["SOURCE"] = cfile
        base = "/"
    else:
        # Own keys first (ALPHAS_N_EV_PAIRS, ...); the alpha_s run inherits DYNAMIC_TOL,
        # TOLERANCE_SQ and DIAGONAL_QUAD from the main run and always uses CTEQ .pds PDFs.
        s = {"SOURCE": p["IN_FILE"]}
        for k in ["N_EV_PAIRS", "PDF_IN", "DATASET", "DYNAMIC_TOL", "TOLERANCE_SQ"]:
            v = p.get(prefix + k)
            if v in (None, "", []) and k in ("DYNAMIC_TOL", "TOLERANCE_SQ"):
                v = p.get(k)
            if v not in (None, "", []):
                s[k] = v
        s["DIAGONAL_QUAD"] = p["DIAGONAL_QUAD"]
        s["PDF_TYPE"] = "C" if prefix else p["PDF_TYPE"]
        if not prefix and p.get("PDF_OUT_NAME"):
            s["PDF_OUT_NAME"] = p["PDF_OUT_NAME"]
    if not s.get("N_EV_PAIRS"):
        raise InputError("%sN_EV_PAIRS is missing" % prefix)
    if not s.get("DATASET"):
        raise InputError("at least one %sDATASET line is needed" % prefix)
    try:
        s["N_EV_PAIRS"] = int(s["N_EV_PAIRS"])
        float(s.get("TOLERANCE_SQ", "100.0"))
    except ValueError:
        raise InputError("%sN_EV_PAIRS must be an integer and TOLERANCE_SQ a number" % prefix)
    s["PDF_TYPE"] = s.get("PDF_TYPE", "N").upper()
    if s["PDF_TYPE"] not in ("C", "L", "N"):
        raise InputError("PDF_TYPE must be C (CTEQ .pds), L (LHAPDF) or N (no PDF update)")
    s["DIAGONAL_QUAD"] = yn(s.get("DIAGONAL_QUAD", "N"), "DIAGONAL_QUAD")
    s["DYNAMIC_TOL"] = yn(s.get("DYNAMIC_TOL", "N"), prefix + "DYNAMIC_TOL")
    s["TOLERANCE_SQ"] = s.get("TOLERANCE_SQ", "100.0")
    s["DATASETS"] = [parse_dataset(v, base, prefix + "DATASET") for v in s["DATASET"]]
    if s.get("PDF_IN"):
        s["PDF_IN"] = resolve(base, s["PDF_IN"])
    return s


# --------------------------------------------------------------------------- validation

def pdf_prefix(s):
    """Path prefix ePump expects (…/NAME), from PDF_IN (a .pds prefix or an LHAPDF set folder)."""
    pin = s["PDF_IN"].rstrip("/")
    if s["PDF_TYPE"] == "L" and os.path.isdir(pin):
        return os.path.join(pin, os.path.basename(pin))
    return pin


def validate(s, label):
    errors = []
    n = s["N_EV_PAIRS"]
    if n < 1:
        errors.append("%s: N_EV_PAIRS must be positive" % label)
    for d in s["DATASETS"]:
        for ext in (".data", ".theory"):
            if not os.path.isfile(d["path"] + ext):
                errors.append("%s: dataset file not found: %s%s" % (label, d["path"], ext))
        theory = d["path"] + ".theory"
        if os.path.isfile(theory):
            with open(theory) as f:
                blocks = sum(1 for l in f if l.strip().startswith("Data :"))
            if blocks and blocks != 2 * n + 1:
                errors.append("%s: %s has %d members ('Data :' blocks), N_EV_PAIRS = %d needs %d"
                              % (label, theory, blocks, n, 2 * n + 1))
    needs_pdf = s["PDF_TYPE"] != "N" or s["DYNAMIC_TOL"] == "Y"
    if needs_pdf:
        if not s.get("PDF_IN"):
            errors.append("%s: PDF_IN is required for PDF_TYPE = %s / DYNAMIC_TOL = %s"
                          % (label, s["PDF_TYPE"], s["DYNAMIC_TOL"]))
        else:
            pre = pdf_prefix(s)
            want = []
            if s["PDF_TYPE"] == "C":
                want = [pre + ".%02d.pds" % k for k in range(2 * n + 1)]
            elif s["PDF_TYPE"] == "L":
                want = [pre + ".info"] + [pre + "_%04d.dat" % k for k in range(2 * n + 1)]
            if s["DYNAMIC_TOL"] == "Y":
                want.append(pre + ".tol")
            missing = [w for w in want if not os.path.isfile(w)]
            if missing:
                errors.append("%s: %d PDF file(s) missing, first: %s" % (label, len(missing), missing[0]))
    return errors


# --------------------------------------------------------------------------- preparation

def link(src, dst):
    """Create/refresh the symlink dst -> src."""
    if os.path.islink(dst):
        if os.readlink(dst) == src:
            return
        os.remove(dst)
    elif os.path.exists(dst):
        raise InputError("%s exists and is not a symlink; remove it or choose another OUTPUT_DIR" % dst)
    os.symlink(src, dst)


def stage(s, out, tag):
    """Symlink inputs into OUTPUT_DIR/inputs/<tag>/ and return the names ePump will see."""
    rel = os.path.join("inputs", tag)
    os.makedirs(os.path.join(out, rel), exist_ok=True)
    names, used = {}, set()
    for d in s["DATASETS"]:
        label = os.path.basename(d["path"])
        k = 2
        while label in used:
            label = "%s_%d" % (os.path.basename(d["path"]), k)
            k += 1
        used.add(label)
        for ext in (".data", ".theory"):
            link(d["path"] + ext, os.path.join(out, rel, label + ext))
        d["epump_name"] = os.path.join(rel, label)
        names[d["name"]] = d["epump_name"]
        names[d["path"]] = d["epump_name"]
    s["EPUMP_PDF_IN"] = s["EPUMP_PDF_OUT"] = ""
    if s.get("PDF_IN"):
        pre = pdf_prefix(s)
        link(os.path.dirname(pre), os.path.join(out, rel, "pdf"))
        s["EPUMP_PDF_IN"] = os.path.join(rel, "pdf", os.path.basename(pre))
    if s["PDF_TYPE"] != "N":
        name = s.get("PDF_OUT_NAME") or (os.path.basename(pdf_prefix(s)) + "_ePump")
        if s["PDF_TYPE"] == "L":            # LHAPDF set folder outPDFs/NAME/NAME_0000.dat ...
            sub = os.path.join("outPDFs", name)
            os.makedirs(os.path.join(out, sub), exist_ok=True)
        else:                               # outPDFs/NAME.00.pds ...; the alpha_s update
            sub = "outPDFs"                 # writes to outPDFs_AlphaS/ (ePump's convention)
            for d in ("outPDFs", "outPDFs_AlphaS"):
                os.makedirs(os.path.join(out, d), exist_ok=True)
        s["EPUMP_PDF_OUT"] = os.path.join(sub, name)
    return names


def classic_text(s):
    """The classic ePump .in text for settings s (paths relative to OUTPUT_DIR)."""
    t = ["+++ N(EV pairs)  N(Data Sets)  PDFtype(C/L/N)  DiagonalQuad(Y/N)  Dyn_Tol?(Y/N)  Tol_squared",
         "  %d  %d  %s  %s  %s  %s" % (s["N_EV_PAIRS"], len(s["DATASETS"]), s["PDF_TYPE"],
                                       s["DIAGONAL_QUAD"], s["DYNAMIC_TOL"], s["TOLERANCE_SQ"]),
         "+++ ObservableFile  N(Observables)  Data?(Y/N)  Error_type  Weight"]
    for d in s["DATASETS"]:
        t.append("%s  %d  %s  %d  %s" % (d["epump_name"], d["n_obs"], d["data"], d["error_type"], d["weight_text"]))
    if s["PDF_TYPE"] != "N" or s["DYNAMIC_TOL"] == "Y":
        t.append("+++ PDFname  PDFout")
        t.append("%s  %s" % (s["EPUMP_PDF_IN"], s["EPUMP_PDF_OUT"] or "none"))
    return "\n".join(t) + "\n"


def check_lengths(s, base):
    """ePump stores file names in char[80]: fail early instead of overflowing."""
    longest = [base + ".out", base + ".root", base + "_AlphaS.out"]
    for d in s["DATASETS"]:
        longest.append(d["epump_name"] + ".theory")
    if s["EPUMP_PDF_IN"]:
        longest += [s["EPUMP_PDF_IN"] + "_0000.dat", s["EPUMP_PDF_IN"] + ".00.pds", s["EPUMP_PDF_IN"] + ".info"]
    if s["EPUMP_PDF_OUT"]:
        longest += [s["EPUMP_PDF_OUT"].replace("outPDFs", "outPDFs_AlphaS") + "_0000.dat"]
    bad = [x for x in longest if len(x) > EPUMP_PATH_LIMIT]
    if bad:
        raise InputError("path longer than ePump's %d-character limit: %s (shorten the dataset or PDF name)"
                         % (EPUMP_PATH_LIMIT, bad[0]))


def actions(p, names):
    """Action lines of job.txt, with dataset names translated to the staged names."""
    def ds(name):
        if name in names:
            return names[name]
        absn = resolve(p["IN_DIR"], name)
        if absn in names:
            return names[absn]
        raise InputError("dataset %r used in an action is not one of the DATASET lines" % name)

    lines = []
    for key in ACTION_KEYS:
        for v in p[key]:
            f = v.split()
            try:
                if key == "LMSCAN_DRAWLIST":
                    f = [ds(x) for x in f]
                elif key == "LMSCAN_PDF":
                    f = [str(int(f[0])), repr(float(f[1])), repr(float(f[2])), str(int(f[3]))]
                elif key == "L2_SENSITIVITY":
                    f = [str(int(f[0])), repr(float(f[1])), str(int(f[2]))]
                elif key == "ALPHAS_LMSCAN_PDF":
                    f = [str(int(f[0])), repr(float(f[1])), repr(float(f[2]))]
                elif key == "LMSCAN_OBS":
                    f = [ds(f[0]), str(int(f[1])), str(int(f[2]))] + f[3:]
                else:  # ALPHAS_LMSCAN_OBS, ALPHAS_CORRELATION
                    f = [ds(f[0]), str(int(f[1]))] + f[2:]
            except (IndexError, ValueError):
                raise InputError("bad values for %s: %r (see epump_analysis.in for the format)" % (key, v))
            lines.append(key + " " + " ".join(f))
    return lines


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def container_cmd(p, out, binds):
    """Shell lines that run RunAnalysis inside the container."""
    image = p["SIF_PATH"]
    if image.endswith(".sif"):
        b = "".join('  --bind "%s:%s" \\\n' % (d, d) for d in binds)
        return ("RUNTIME=$(command -v apptainer || command -v singularity)\n"
                '[ -n "$RUNTIME" ] || { echo "apptainer/singularity not found (module load apptainer?)"; exit 1; }\n'
                "$RUNTIME exec --cleanenv \\\n" + b +
                '  --pwd "%s" \\\n  "%s" \\\n  RunAnalysis job.txt\n' % (out, image))
    b = "".join('  -v "%s:%s" \\\n' % (d, d) for d in binds)
    return ("docker run --rm --platform linux/amd64 --user \"$(id -u):$(id -g)\" \\\n" + b +
            '  -w "%s" \\\n  "%s" \\\n  RunAnalysis job.txt\n' % (out, image))


def prepare(p):
    out = resolve(p["IN_DIR"], p["OUTPUT_DIR"])
    main = settings(p, "")
    alphas = settings(p, "ALPHAS_") if (p.get("ALPHAS_EPUMP_IN") or p["ALPHAS_DATASET"]) else None

    errors = validate(main, "main update")
    if alphas:
        if main["PDF_TYPE"] != "C":
            errors.append("the alpha_s update needs CTEQ .pds PDFs (PDF_TYPE = C)")
        errors += validate(alphas, "alpha_s update")
    if (p["L2_SENSITIVITY"] or p["LMSCAN_PDF"]) and main["PDF_TYPE"] != "C":
        errors.append("L2_SENSITIVITY and LMSCAN_PDF need CTEQ .pds PDFs (PDF_TYPE = C)")
    if any(p[k] for k in ACTION_KEYS if k.startswith("ALPHAS_")) and not alphas:
        errors.append("ALPHAS_* actions need an alpha_s update (ALPHAS_EPUMP_IN or ALPHAS_DATASET)")
    image = os.path.expandvars(p["SIF"])
    if "$" in image:
        errors.append("SIF = %s: the environment variable is not set (e.g. export EPUMP_SIF=/path/to/epump_v2.0.sif)"
                      % p["SIF"])
    elif image.endswith(".sif"):
        image = resolve(p["IN_DIR"], image)
        if not os.path.isfile(image):
            errors.append("container image not found: %s" % image)
    p["SIF_PATH"] = image
    if errors:
        raise InputError("the analysis cannot run:\n  - " + "\n  - ".join(errors))

    os.makedirs(out, exist_ok=True)
    names = stage(main, out, "main")
    check_lengths(main, "epump")
    files = {"epump.in": classic_text(main)}
    job = ["# Written by run_epump_C.py from %s" % os.path.basename(p["IN_FILE"]),
           "EPUMP_IN epump", "ROOT_FILE epump_results.root", "RESULTS epump",
           "CORRELATION_COSINE %s" % yn(p["CORRELATION_COSINE"], "CORRELATION_COSINE")]
    if alphas:
        names_a = stage(alphas, out, "alphas")
        check_lengths(alphas, "epump_alphas")
        files["epump_alphas.in"] = classic_text(alphas)
        job.append("ALPHAS_IN epump_alphas")
        for k, v in names_a.items():
            names.setdefault(k, v)
    job += actions(p, names)
    files["job.txt"] = "\n".join(job) + "\n"

    # Folders the container must see: OUTPUT_DIR and the targets of the symlinks
    binds = {out}
    for s in [main] + ([alphas] if alphas else []):
        for d in s["DATASETS"]:
            binds.add(os.path.dirname(os.path.realpath(d["path"] + ".data")))
            binds.add(os.path.dirname(os.path.realpath(d["path"] + ".theory")))
        if s.get("PDF_IN"):
            binds.add(os.path.realpath(os.path.dirname(pdf_prefix(s))))
    binds = sorted(binds)

    name = "run_epump"
    sh = ["#!/bin/bash"]
    if p["SLURM"]:
        sh += ["#SBATCH --job-name=epump", "#SBATCH --nodes=1", "#SBATCH --ntasks=1",
               "#SBATCH --cpus-per-task=%s" % p["CPUS"], "#SBATCH --mem=%s" % p["MEM"],
               "#SBATCH --time=%s" % p["TIME"],
               '#SBATCH --output="%s/%s_%%j.out"' % (out, name),
               '#SBATCH --error="%s/%s_%%j.err"' % (out, name)]
    sh += ["# Written by run_epump_C.py; run again with:  bash %s.sh" % name,
           "set -e", 'cd "%s"' % out, "export OMP_NUM_THREADS=1"]
    files[name + ".sh"] = "\n".join(sh) + "\n" + container_cmd(p, out, binds)

    for fname, text in files.items():
        with open(os.path.join(out, fname), "w") as f:
            f.write(text)

    manifest = {
        "analysis_in": {"path": p["IN_FILE"], "sha256": sha256(p["IN_FILE"])},
        "container": {"image": image,
                      "sha256": sha256(image) if image.endswith(".sif") else "docker image (not hashed)"},
        "inputs": {},
        "generated": {f: hashlib.sha256(t.encode()).hexdigest() for f, t in sorted(files.items())},
    }
    for s in [main] + ([alphas] if alphas else []):
        for d in s["DATASETS"]:
            for ext in (".data", ".theory"):
                manifest["inputs"][d["epump_name"] + ext] = {"path": d["path"] + ext,
                                                              "sha256": sha256(d["path"] + ext)}
    with open(os.path.join(out, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=1, sort_keys=True)
        f.write("\n")
    return out, os.path.join(out, name + ".sh"), main, alphas


# --------------------------------------------------------------------------- summary

def summarize(out, alphas):
    def table(fname):
        path = os.path.join(out, fname)
        if not os.path.isfile(path):
            return None
        with open(path) as f:
            return [l.rstrip("\n").split("\t") for l in f]

    chi2 = table("epump_chi2.tsv")
    if chi2 is None:
        print("ERROR: RunAnalysis wrote no result tables; see the messages above and %s/epump.out" % out)
        return 1
    print("\nchi2 per dataset (epump_chi2.tsv):")
    print("  %-34s %6s %15s %15s" % ("dataset", "npt", "old chi2", "new chi2"))
    for r in chi2[1:]:
        print("  %-34s %6s %15.6g %15.6g" % (r[0], r[1], float(r[4]), float(r[5])))
    if alphas:
        a = table("epump_alphas.tsv")
        if a:
            print("\nalpha_s (epump_alphas.tsv):")
            for r in a[1:]:
                print("  %-18s old %.6g   new %.6g" % (r[0], float(r[1]), float(r[2])))
    print("\nOutputs in %s:" % out)
    print("  epump_observables.tsv  epump_chi2.tsv%s  epump_results.root  epump.out"
          % ("  epump_alphas.tsv" if alphas else ""))
    return 0


def record_in_memory(p, out, status, started, seconds):
    """Record the run in aCtive's local memory when its memory.py is found (next to this
    script, or in ../core as in aCtive's src/epump layout); elsewhere (ePump repository,
    HPCC) nothing happens."""
    core = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core")
    if os.path.isfile(os.path.join(core, "memory.py")) and core not in sys.path:
        sys.path.insert(0, core)
    try:
        import memory
    except ImportError:
        return
    try:
        image = p["SIF_PATH"]
        env = {"where": "local", "runtime": "apptainer" if image.endswith(".sif") else "docker",
               "image": image, "image_sha256": sha256(image) if image.endswith(".sif") else None}
        rec = memory.record_epump(p["IN_FILE"], out, status, env, started, seconds)
        print("[memory] %s %s" % ("already recorded as" if rec.get("duplicate") else "recorded", rec["id"]))
    except Exception as e:  # the analysis result never depends on the memory
        print("[memory] not recorded: %s" % e)


def main(argv):
    args = [a for a in argv[1:] if not a.startswith("--")]
    dry = "--dry-run" in argv
    if len(args) != 1:
        print("usage: python3 run_epump_C.py analysis.in [--dry-run]")
        return 2
    try:
        p = read_input(args[0])
        out, script, main_s, alphas = prepare(p)
    except InputError as e:
        print("ERROR: %s" % e)
        return 1
    print("ePump analysis: %s" % p["IN_FILE"])
    print("  Output dir : %s" % out)
    print("  Datasets   : %d (PDF type %s, %d EV pairs)%s"
          % (len(main_s["DATASETS"]), main_s["PDF_TYPE"], main_s["N_EV_PAIRS"],
             ", with alpha_s update" if alphas else ""))
    print("  Script     : %s" % script)
    if dry:
        print("Dry run: inputs are valid; nothing was run.")
        return 0
    if p["SLURM"]:
        r = subprocess.run(["sbatch", "--parsable", script], stdout=subprocess.PIPE, universal_newlines=True)
        job_id = r.stdout.strip().split(";")[0]
        if r.returncode != 0 or not job_id:
            print("ERROR: sbatch failed, nothing was submitted")
            return 1
        print("Submitted to SLURM: job %s   (squeue -j %s; logs %s/run_epump_%s.out)"
              % (job_id, job_id, out, job_id))
        print("When it finishes, the tables are in %s" % out)
        return 0
    print("Running ePump...\n", flush=True)
    started = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
    t0 = time.time()
    with open(os.path.join(out, "run_epump.log"), "w") as log:
        proc = subprocess.Popen(["bash", script], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                universal_newlines=True)
        for line in proc.stdout:
            log.write(line)
        rc = proc.wait()
    print("  full ePump log: %s" % os.path.join(out, "run_epump.log"))
    if rc != 0:
        with open(os.path.join(out, "run_epump.log")) as f:
            tail = f.readlines()[-25:]
        print("ERROR: ePump exited with code %d. Last lines of the log:\n%s" % (rc, "".join(tail)))
        record_in_memory(p, out, "failed", started, round(time.time() - t0, 3))
        return rc
    rc = summarize(out, alphas)
    record_in_memory(p, out, "ok" if rc == 0 else "failed", started, round(time.time() - t0, 3))
    return rc


if __name__ == "__main__":
    sys.exit(main(sys.argv))
