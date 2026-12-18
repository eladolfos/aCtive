#!/usr/bin/env python3
"""
Check a run folder before it runs: the run card and the program's own input files.

    python3 check_runfolder.py <folder>                 every check, files included
    python3 check_runfolder.py <folder> --files folder  files inside the run folder only (before copying
                                                        to HPCC, where the BIND folders are)
    python3 check_runfolder.py <folder> --files none    the formats only

Programs with their own checks:
  RunAnalysis (ePump)            epump.in (classic, positional) and job.txt
  PDFFit_Minuit2, PDFChi2Scan,   DragonWell's Config.yml, DataList.yml, Parameters.yml (ForIterate.yml) and ARGS
  PDFEVSet, PDFEVSetOnlydta
Any other program of DragonWell's catalog (PROGRAMS.json, see program_catalog) gets the checks the catalog allows:
the first image that has it, its input arguments present, its output arguments not overwriting a file, the files
it reads. Other programs get the generic checks of run_container.py only.

It prints what it understood, so a misread positional file shows before anything runs. Exit code 0 when the
folder can run, 1 when it cannot. Standard library only (a small reader for the YAML subset DragonWell uses).
"""
import json
import os
import re
import shlex
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run_container as rc  # noqa: E402

EPUMP_PATH_LIMIT = 79              # ePump keeps file names in char[80] buffers
EPUMP_DIRECTIVES = {"EPUMP_IN", "ALPHAS_IN", "ROOT_FILE", "RESULTS", "CORRELATION_COSINE", "LMSCAN_DRAWLIST",
                    "LMSCAN_PDF", "LMSCAN_OBS", "L2_SENSITIVITY", "ALPHAS_LMSCAN_PDF", "ALPHAS_LMSCAN_OBS",
                    "ALPHAS_CORRELATION"}


class Report:
    def __init__(self, card, files):
        self.card, self.files = card, files
        self.errors, self.warnings, self.notes = [], [], []

    def host(self, path):
        """The file on this machine, or None when it is not to be checked here."""
        if self.files == "none":
            return None
        try:
            h = rc.to_host(path, self.card)
        except rc.CardError:                        # a BIND with an unset variable: checked where it is set
            return None
        if h is None:
            self.errors.append("%s is not visible inside the image (not in the run folder or a BIND)" % path)
            return None
        inside = (h + os.sep).startswith(self.card["FOLDER"] + os.sep) or \
            (os.path.realpath(h) + os.sep).startswith(os.path.realpath(self.card["FOLDER"]) + os.sep)
        return h if (self.files == "all" or inside) else None

    def need(self, path, what=None):
        h = self.host(path)
        if h is not None and not os.path.exists(h):
            self.errors.append("%s not found%s" % (path, " (%s)" % what if what else ""))
            return False
        return True


def number(text, kind, err, label):
    try:
        return kind(text)
    except (TypeError, ValueError):
        err.append("%s: %r is not %s" % (label, text, "an integer" if kind is int else "a number"))
        return None


# --------------------------------------------------------------------------- ePump (RunAnalysis)

def read_job(path, r):
    job = {"actions": []}
    with open(path) as f:
        for n, line in enumerate(f, 1):
            f_ = line.split("#")[0].split()
            if not f_:
                continue
            key = f_[0].upper()
            if key not in EPUMP_DIRECTIVES:
                r.errors.append("job.txt line %d: unknown directive %s" % (n, f_[0]))
            elif key in ("EPUMP_IN", "ALPHAS_IN", "ROOT_FILE", "RESULTS", "CORRELATION_COSINE"):
                if len(f_) != 2:
                    r.errors.append("job.txt line %d: %s takes one value" % (n, key))
                else:
                    job[key] = f_[1]
            else:
                job["actions"].append((n, key, f_[1:]))
    return job


def read_classic(path, r, label):
    """ePump's classic input: two header blocks, the dataset lines, the optional PDF block."""
    with open(path) as f:
        body = [l.strip() for l in f if l.strip()]
    s = {"datasets": []}
    if len(body) < 3 or not body[0].startswith("+++") or not body[2].startswith("+++"):
        r.errors.append("%s: expected '+++' header, the settings line, and '+++' before the datasets" % label)
        return None
    g = body[1].split()
    if len(g) != 6:
        r.errors.append("%s line 2: expected 6 values (N pairs, N datasets, PDF type, diagonal quad, dynamic "
                        "tolerance, tolerance^2), found %d" % (label, len(g)))
        return None
    s["n"] = number(g[0], int, r.errors, label + ": N(EV pairs)")
    ndata = number(g[1], int, r.errors, label + ": N(Data Sets)")
    s["pdf_type"], s["diag"], s["dyn"] = g[2], g[3], g[4]
    s["tol"] = number(g[5], float, r.errors, label + ": Tol_squared")
    for v, ok, name in ((g[2], "CLN", "PDFtype"), (g[3], "YN", "DiagonalQuad"), (g[4], "YN", "Dyn_Tol")):
        if v not in tuple(ok):
            r.errors.append("%s: %s must be one of %s, not %r" % (label, name, "/".join(ok), v))
    rest = body[3:]
    lines = []
    while rest and not rest[0].startswith("+++"):
        lines.append(rest.pop(0))
    if ndata is not None and ndata != len(lines):
        r.errors.append("%s: N(Data Sets) = %d but %d dataset line(s)" % (label, ndata, len(lines)))
    for l in lines:
        f = l.split()
        if len(f) != 5:
            r.errors.append("%s: dataset line %r: expected file, N(observables), data? (Y/N), error type, weight"
                            % (label, l))
            continue
        d = {"path": f[0], "nobs": number(f[1], int, r.errors, f[0] + ": N(Observables)"), "data": f[2],
             "err": number(f[3], int, r.errors, f[0] + ": Error_type"),
             "weight": number(f[4], float, r.errors, f[0] + ": Weight")}
        if d["data"] not in ("Y", "N"):
            r.errors.append("%s: Data? must be Y or N, not %r" % (f[0], d["data"]))
        elif d["data"] == "N":
            r.errors.append("%s: Data? = N is not supported by ePump's reader (use Y with weight 0)" % f[0])
        if d["err"] is not None and d["err"] not in (1, 2, 3):
            r.errors.append("%s: Error_type must be 1, 2 or 3, not %d" % (f[0], d["err"]))
        if d["nobs"] is not None and d["nobs"] < 1:
            r.errors.append("%s: N(Observables) must be at least 1" % f[0])
        s["datasets"].append(d)
    s["pdf"] = s["pdf_out"] = None
    if rest:
        if len(rest) < 2:
            r.errors.append("%s: '+++ PDFname PDFout' block without its line" % label)
        else:
            f = rest[1].split()
            s["pdf"], s["pdf_out"] = f[0], (f[1] if len(f) > 1 else None)
    if (s["pdf_type"] in ("C", "L") or s["dyn"] == "Y") and not s["pdf"]:
        r.errors.append("%s: PDFtype %s%s needs the '+++ PDFname PDFout' block"
                        % (label, s["pdf_type"], " with Dyn_Tol = Y" if s["dyn"] == "Y" else ""))
    return s


def check_classic_files(s, r, label):
    longest = []
    for d in s["datasets"]:
        r.need(d["path"] + ".theory")
        if d["data"] == "Y":
            r.need(d["path"] + ".data")
        longest.append(d["path"] + ".theory")
    if s["pdf"] and s["n"] is not None:
        members = 2 * s["n"] + 1
        if s["pdf_type"] == "C":
            longest.append(s["pdf"] + ".00.pds")
            if r.host(s["pdf"] + ".00.pds") is not None:
                missing = [k for k in range(members) if not os.path.exists(r.host(s["pdf"] + ".%02d.pds" % k))]
                if missing:
                    r.errors.append("%s: N = %d needs the members %s.00.pds to .%02d.pds; %d missing (first: .%02d.pds)"
                                    % (label, s["n"], s["pdf"], members - 1, len(missing), missing[0]))
        elif s["pdf_type"] == "L":
            name = os.path.basename(s["pdf"])
            longest.append(os.path.join(s["pdf"], name + "_0000.dat"))
            r.need(os.path.join(s["pdf"], name + ".info"), "LHAPDF set folder")
        if s["dyn"] == "Y":
            r.need(s["pdf"] + ".tol", "tolerance file for Dyn_Tol = Y")
    if s["pdf_out"] and s["pdf_out"] != "none":
        longest.append(s["pdf_out"] + "_0000.dat")
        out_dir = os.path.dirname(s["pdf_out"])
        if out_dir and r.host(out_dir) is not None and not os.path.isdir(r.host(out_dir)):
            r.errors.append("%s: the folder of PDFout, %s/, must exist (mkdir it in the run folder)" % (label, out_dir))
    for p in longest:
        if len(p) > EPUMP_PATH_LIMIT:
            r.errors.append("path longer than ePump's %d-character limit: %s" % (EPUMP_PATH_LIMIT, p))


def check_epump(r):
    folder, card = r.card["FOLDER"], r.card
    jobname = card["ARGS"].split()[0] if card["ARGS"].split() else ""
    if not jobname:
        r.errors.append("ARGS must name the job file (ARGS = job.txt)")
        return
    jobpath = os.path.join(folder, jobname)
    if not os.path.isfile(jobpath):
        r.errors.append("job file %s not found" % jobname)
        return
    job = read_job(jobpath, r)
    if "EPUMP_IN" not in job:
        r.errors.append("job.txt: EPUMP_IN is missing")
        return
    main = alphas = None
    for key, label in (("EPUMP_IN", "main"), ("ALPHAS_IN", "alpha_s")):
        if key in job:
            path = os.path.join(folder, job[key] + ".in")
            if not os.path.isfile(path):
                r.errors.append("%s %s: %s.in not found in the run folder" % (key, job[key], job[key]))
                continue
            s = read_classic(path, r, job[key] + ".in")
            if s:
                check_classic_files(s, r, job[key] + ".in")
                if key == "EPUMP_IN":
                    main = s
                else:
                    alphas = s
    if not main:
        return
    if alphas and main["pdf_type"] != "C":
        r.errors.append("the alpha_s update needs CTEQ .pds PDFs (PDFtype C in %s.in)" % job["EPUMP_IN"])
    if alphas and r.files != "none" and not os.path.isdir(os.path.join(folder, "outPDFs_AlphaS")):
        r.errors.append("the alpha_s update writes to outPDFs_AlphaS/: mkdir it in the run folder")
    names = {d["path"] for s in (main, alphas) if s for d in s["datasets"]}
    names |= {os.path.basename(n) for n in names}
    for n, key, args in job["actions"]:
        where = "job.txt line %d (%s)" % (n, key)
        if key in ("L2_SENSITIVITY", "LMSCAN_PDF") and main["pdf_type"] != "C":
            r.errors.append("%s needs CTEQ .pds PDFs (PDFtype C)" % where)
        if key.startswith("ALPHAS_") and not alphas:
            r.errors.append("%s needs ALPHAS_IN" % where)
        shapes = {"L2_SENSITIVITY": (int, float, int), "LMSCAN_PDF": (int, float, float, int),
                  "ALPHAS_LMSCAN_PDF": (int, float, float)}
        if key in shapes:
            if len(args) != len(shapes[key]):
                r.errors.append("%s: expected %d values" % (where, len(shapes[key])))
            else:
                for a, kind in zip(args, shapes[key]):
                    number(a, kind, r.errors, where)
        elif key == "LMSCAN_DRAWLIST":
            for a in args:
                if a not in names:
                    r.errors.append("%s: dataset %r is not in the .in files" % (where, a))
        else:                                       # LMSCAN_OBS, ALPHAS_LMSCAN_OBS, ALPHAS_CORRELATION
            if len(args) < 2 or args[0] not in names:
                r.errors.append("%s: the first value must be a dataset of the .in files" % where)
            else:
                number(args[1], int, r.errors, where + " point")
    one = lambda d: "%s (%s obs., error type %s, weight %s)" % (os.path.basename(d["path"]), d["nobs"], d["err"], d["weight"])
    if len(main["datasets"]) <= 6:
        ds = ", ".join(one(d) for d in main["datasets"])
    else:                                           # long lists: the datasets that enter the update
        used = [d for d in main["datasets"] if d["weight"]]
        ds = "%d with weight > 0: %s; %d with weight 0 (predicted, not fitted)" % (
            len(used), ", ".join(one(d) for d in used) or "none", len(main["datasets"]) - len(used))
    pdf = {"N": "no PDF update (observables only)", "C": "CTEQ .pds set %s" % main["pdf"],
           "L": "LHAPDF set %s" % main["pdf"]}.get(main["pdf_type"], main["pdf_type"])
    r.notes.append("ePump: %s eigenvector pairs, %s; tolerance %s" % (
        main["n"], pdf, "dynamic" if main["dyn"] == "Y" else "T^2 = %s" % main["tol"]))
    r.notes.append("  %d dataset(s): %s" % (len(main["datasets"]), ds))
    if alphas:
        r.notes.append("  alpha_s update: %d dataset(s), set %s" % (len(alphas["datasets"]), alphas["pdf"]))
    acts = sorted({k for _, k, _ in job["actions"]})
    r.notes.append("  actions: %s" % (", ".join(acts) if acts else "none (update only)"))


# --------------------------------------------------------------------------- DragonWell

def yaml_subset(path):
    """The YAML subset of DragonWell's files: nested maps, '- item' lists, inline [..] kept as text."""
    root = {}
    stack = [(-1, root)]                            # (indent, container)
    with open(path) as f:
        lines = f.readlines()
    for n, raw in enumerate(lines, 1):
        text = raw.split(" #")[0].rstrip() if not raw.lstrip().startswith("#") else ""
        if not text.strip():
            continue
        indent = len(text) - len(text.lstrip())
        body = text.strip()
        while indent <= stack[-1][0]:
            stack.pop()
        parent = stack[-1][1]
        if body.startswith("- ") or body == "-":
            item = body[2:].strip()
            if not isinstance(parent, list):
                raise ValueError("%s line %d: list item outside a list" % (path, n))
            if re.match(r"^[A-Za-z_][\w.]*:\s", item + " ") and not item.startswith("["):
                k, v = (x.strip() for x in item.split(":", 1))
                parent.append({k: v})
            else:
                parent.append(item)
            continue
        if ":" not in body:
            raise ValueError("%s line %d: expected 'key: value'" % (path, n))
        k, v = (x.strip() for x in body.split(":", 1))
        if not isinstance(parent, dict):
            raise ValueError("%s line %d: key inside a list" % (path, n))
        if v:
            parent[k] = v
        else:                                       # a map or a list follows (or nothing)
            nxt = next((l for l in lines[n:] if l.strip() and not l.lstrip().startswith("#")), "")
            child = [] if nxt.strip().startswith("-") and len(nxt) - len(nxt.lstrip()) >= indent else {}
            parent[k] = child
            stack.append((indent, child))
    return root


def inline_list(text):
    return [x.strip() for x in text.strip().strip("[]").split(",") if x.strip()]


# DragonWell's catalog of programs, PROGRAMS.json, written in the DragonWell repository and copied beside IMAGES.json
# on HPCC by its scripts/publish_hpcc.py. aCtive keeps the last copy read in $ACTIVE_HOME/dragonwell_programs.json
# (dragonwell_programs.py); ACTIVE_DW_PROGRAMS=<file> replaces both (tests, a local copy).
DW_CATALOG = "/mnt/research/CT25NLO/software/DragonWell_v1.0.2.e/src/PROGRAMS.json"
# The first DragonWell image that has a program, when the catalog cannot be read
FIRST_IMAGE = {"PDFEVSetOnlydta": "1.0.3.e-beta.3"}


def catalog_paths():
    if os.environ.get("ACTIVE_DW_PROGRAMS"):
        return [os.environ["ACTIVE_DW_PROGRAMS"]]
    home = os.environ.get("ACTIVE_HOME") or os.path.join(os.path.expanduser("~"), ".active")
    return [os.path.join(home, "dragonwell_programs.json"), DW_CATALOG]


def program_catalog():
    """{name: entry} of DragonWell's PROGRAMS.json (the first copy found of catalog_paths), or {}."""
    for path in catalog_paths():
        try:
            with open(path) as f:
                return {p["name"]: p for p in json.load(f).get("programs", []) if isinstance(p, dict) and p.get("name")}
        except (OSError, ValueError, TypeError, AttributeError, KeyError):
            continue
    return {}


def version_tuple(version):
    """1.0.3.e-beta.3 -> (1, 0, 3, 0, 3); a stable 1.0.3.e -> (1, 0, 3, 1, 0): above all its betas; else None."""
    m = re.match(r"^v?(\d+)\.(\d+)\.(\d+)\.e(?:-beta\.(\d+))?$", str(version).strip())
    if not m:
        return None
    return tuple(int(v) for v in m.groups()[:3]) + ((0, int(m.group(4))) if m.group(4) else (1, 0))


def image_version(sif):
    """dragonwell_v1.0.3.e-beta.3.sif -> (1, 0, 3, 0, 3); a stable 1.0.3.e -> (1, 0, 3, 1, 0); else None."""
    m = re.search(r"dragonwell_v(\d[^/]*?)\.sif$", str(sif))
    return version_tuple(m.group(1)) if m else None


def first_image(program, catalog=None):
    """The version string of the first image that has the program, or None (any image)."""
    entry = (program_catalog() if catalog is None else catalog).get(program)
    return entry.get("since") if entry else FIRST_IMAGE.get(program)


def check_image(r, card, catalog):
    first = first_image(card["PROGRAM"], catalog)
    v, f = image_version(card["SIF"]), version_tuple(first) if first else None
    if v is not None and f is not None and v < f:
        r.errors.append("SIF = %s: %s is in DragonWell v%s and newer images only (active-dw-image list)"
                        % (card["SIF"], card["PROGRAM"], first))


def check_catalog_program(r, entry):
    """A DragonWell program known only from the catalog: its arguments and the files it reads."""
    card, folder = r.card, r.card["FOLDER"]
    try:
        args = shlex.split(card["ARGS"])
    except ValueError as e:
        r.errors.append("ARGS = %s: %s" % (card["ARGS"], e))
        return
    spec = entry.get("arguments") or []
    needed = [a for a in spec if not a.get("optional")]
    if len(args) < len(needed):
        r.errors.append("ARGS = %s: %s needs %d argument(s): %s" % (card["ARGS"] or "(empty)", entry["name"],
                        len(needed), entry.get("usage") or ", ".join(a["name"] for a in needed)))
    elif len(args) > len(spec) and not any(a.startswith("-") for a in args[len(spec):]):
        r.warnings.append("ARGS = %s: more arguments than the catalog lists (%s)" % (card["ARGS"], entry.get("usage")))
    shown = []
    for a, value in zip(spec, args):
        shown.append("%s = %s" % (a["name"], value))
        if a.get("kind") == "input":
            r.need(value, a["name"])
        elif a.get("kind") == "output":
            h = rc.to_host(value, card) if not os.path.isabs(value) or r.files != "none" else None
            if os.path.isabs(value) and h is None:
                r.errors.append("%s = %s is not visible inside the image: write it in the run folder" % (a["name"], value))
            elif h and os.path.exists(h):
                r.warnings.append("%s %s exists already: %s overwrites it without asking" % (a["name"], value,
                                                                                            entry["name"]))
    copied = set(os.path.basename(c.rstrip("/")) for c in card["COPY"])
    for name in entry.get("reads") or []:
        if "NN" in name:
            continue                                # a member pattern (newpdf.NN.yml): checked by its own program
        if not os.path.isfile(os.path.join(folder, name)) and name not in copied:
            r.errors.append("%s not found in the run folder (%s reads it)" % (name, entry["name"]))
    r.notes.append("DragonWell %s: %s" % (entry["name"], entry.get("summary", "")))
    if shown:
        r.notes.append("  " + "; ".join(shown))
    if entry.get("doc"):
        r.notes.append("  guide: %s of DragonWell (active-dw-programs doc %s)" % (entry["doc"], entry["name"]))


def check_evset_dta(r, card, ptype, par, later):
    """PDFEVSetOnlydta: one .dta per member of a finished PDFEVSet error set (NAME.NN.yml in the folder)."""
    name = card["ARGS"].strip() or "newpdf"
    if len(name.split()) > 1:
        r.errors.append("ARGS = %s: PDFEVSetOnlydta takes only the name of the error set (default newpdf)" % name)
    if ptype != "None":
        r.errors.append("PDFEVSetOnlydta needs PDFInputType: None in Config.yml (the same Config.yml as the fit)")
    folder = card["FOLDER"]
    copied = set(os.path.basename(c.rstrip("/")) for c in card["COPY"])
    members = 0
    while True:
        f = "%s.%02d.yml" % (name, members)
        if not (os.path.isfile(os.path.join(folder, f)) or f in copied):
            break
        members += 1
    if not members:
        r.errors.append("%s.00.yml not found in the run folder (nor in COPY): PDFEVSetOnlydta reads the members' "
                        "parameters that PDFEVSet wrote (%s.00.yml, %s.01.yml, ...)" % (name, name, name))
    if os.path.isfile(os.path.join(folder, "%s.00.dta" % name)):
        r.warnings.append("%s.00.dta is already in the run folder: PDFEVSetOnlydta will overwrite the members' .dta"
                          % name)
    free = [v for v in (inline_list(p.get("parameter", "")) for p in (par or {}).get("Parameter") or []
                        if isinstance(p, dict)) if len(v) == 6 and (number(v[3], float, [], "") or 0) != 0]
    if free and members and members != 2 * len(free) + 1:
        r.warnings.append("%d members %s.NN.yml, but ForIterate.yml has %d free parameters (2N + 1 = %d)"
                          % (members, name, len(free), 2 * len(free) + 1))
    return "one .dta per member of the error set %s: %d members%s" % (
        name, members, " (copied from the error set when the job starts, after job %s)" % card["AFTER"]
        if card["AFTER"] else " (copied when the job starts)" if later or copied else "")


def check_dragonwell(r):
    folder, card = r.card["FOLDER"], r.card
    evset = card["PROGRAM"] == "PDFEVSet"
    evdta = card["PROGRAM"] == "PDFEVSetOnlydta"
    pfile = "ForIterate.yml" if evset or evdta else "Parameters.yml"   # both start from the fit's best parameters
    y, later = {}, None
    for name in ("Config.yml", "DataList.yml", pfile):
        path = os.path.join(folder, name)
        if not os.path.isfile(path):
            later = next((c for c in card["COPY"] if os.path.basename(c.rstrip("/")) == name), None)
            if later:
                y[name] = {}
                continue
            r.errors.append("%s not found in the run folder%s" % (name, " (an error set starts from a finished fit: "
                            "active-dw-errorset new <folder> --from-fit <fit folder>)" if evset else
                            " (the .dta of an error set: active-dw-errorset dta <folder> --from-errorset <error set>)"
                            if evdta else ""))
            continue
        try:
            y[name] = yaml_subset(path)
        except ValueError as e:
            r.errors.append(str(e))
    if len(y) < 3:
        return
    cfg, dl, par = y["Config.yml"], y["DataList.yml"], y[pfile]
    pdf = cfg.get("PDFInput") or {}
    ptype, pset = pdf.get("PDFInputType", ""), pdf.get("PDFInput", "")
    if ptype not in ("None", "CTEQ", "LHAPDF"):
        r.errors.append("Config.yml PDFInput.PDFInputType must be None, CTEQ or LHAPDF, not %r" % ptype)
    algo = cfg.get("Algorithm") or {}
    lfit = number(algo.get("LFit"), int, r.errors, "Config.yml Algorithm.LFit")
    thr = cfg.get("Thread") or {}
    nthreads = sum(number(thr.get(k), int, r.errors, "Config.yml Thread." + k) or 0 for k in ("nDISThread", "nVBPThread"))
    if card["SLURM"]:
        cpus = number(card["CPUS"], int, r.errors, "run.in CPUS")
        if cpus and nthreads and cpus < nthreads:          # the DIS and VBP threads run at the same time
            r.warnings.append("CPUS = %d but Config.yml runs %d threads at the same time (nDISThread + nVBPThread): "
                              "threads will share cores; set CPUS = %d" % (cpus, nthreads, nthreads))

    # what to run
    what, first, last = "", None, None
    if card["PROGRAM"] == "PDFChi2Scan":
        if ptype != "LHAPDF":
            r.errors.append("PDFChi2Scan needs PDFInputType: LHAPDF in Config.yml (the set whose members are scanned)")
        a = card["ARGS"].split()
        norm, normfile, nodta = None, None, False
        nums = []
        while a and not a[0].startswith("--"):
            nums.append(a.pop(0))
        if len(nums) not in (0, 2):
            r.errors.append("ARGS: give the first and the last member (e.g. 1 288), or none for all members")
        elif nums:
            first, last = (number(x, int, r.errors, "ARGS member") for x in nums)
            if first is not None and last is not None and not 0 <= first <= last:
                r.errors.append("ARGS: members must satisfy 0 <= first <= last, got %s %s" % (first, last))
        while a:
            opt = a.pop(0)
            if opt == "--norm" and a:
                norm = a.pop(0)
                if norm not in ("fixed", "file", "fit"):
                    r.errors.append("ARGS: --norm must be fixed, file or fit, not %r" % norm)
            elif opt == "--norm-file" and a:
                normfile = a.pop(0)
                r.need(normfile, "--norm-file")
            elif opt == "--no-dta":
                nodta = True
            else:
                r.errors.append("ARGS: unknown or incomplete option %s" % opt)
        if norm == "file" and not normfile:
            r.errors.append("ARGS: --norm file needs --norm-file <file>")
        mode = norm or ("file" if normfile else "fixed")
        what = "chi2 of the members %s of the LHAPDF set %s, normalization %s%s" % (
            "%s-%s" % (first, last) if first is not None else "(all)", pset, mode,
            " (%s)" % normfile if normfile else "")
        v = image_version(card["SIF"])
        if not nodta and (v is None or v >= (1, 0, 3, 0, 2)):     # PDFChi2Scan writes them from v1.0.3.e-beta.2 on
            what += "; one <set>.NN.dta per member (--no-dta to leave them out)"
    elif evset:
        if card["ARGS"].strip():
            r.warnings.append("ARGS = %s: PDFEVSet takes no arguments" % card["ARGS"])
        if ptype != "None":
            r.errors.append("PDFEVSet needs PDFInputType: None in Config.yml (the same Config.yml as the fit)")
        es = cfg.get("ErrorSet") or {}
        tol = number(es.get("Tolerance", "10"), float, r.errors, "Config.yml ErrorSet.Tolerance")
        number(es.get("dmeasTol", "1e-5"), float, r.errors, "Config.yml ErrorSet.dmeasTol")
        if es.get("CalcLevel", "Full") not in ("Full", "PDFOnly"):
            r.errors.append("Config.yml ErrorSet.CalcLevel must be Full or PDFOnly, not %r" % es.get("CalcLevel"))
        t2 = es.get("Tier2Type", "CTEQ")
        if t2.replace("-T2Only", "") not in ("CTEQ", "MSTW", "MSTWS", "None"):
            r.errors.append("Config.yml ErrorSet.Tier2Type must be CTEQ, MSTW, MSTWS or None (optionally with "
                            "-T2Only), not %r" % t2)
        if later:
            what = "Hessian error set; ForIterate.yml is copied from %s when the job starts%s" % (
                later, " (after job %s)" % card["AFTER"] if card["AFTER"] else "")
        else:
            free = [v for v in (inline_list(p.get("parameter", "")) for p in par.get("Parameter") or []
                                if isinstance(p, dict)) if len(v) == 6 and (number(v[3], float, [], "") or 0) != 0]
            what = "Hessian error set of %d free parameters: %d members" % (len(free), 2 * len(free) + 1)
            if not free:
                r.errors.append("ForIterate.yml has no free parameter (no nonzero fit error): it is not from a "
                                "finished pass of a fit")
        what += ", Tolerance %s, Tier2Type %s, dmeasTol %s, CalcLevel %s" % (
            es.get("Tolerance", "10 (default)"), t2, es.get("dmeasTol", "1e-5 (default)"), es.get("CalcLevel", "Full"))
        if tol is not None and tol <= 0:
            r.errors.append("Config.yml ErrorSet.Tolerance must be positive")
        if os.path.isfile(os.path.join(folder, "Hessian.save")):
            what += "; continues from Hessian.save (an earlier job of this folder)"
    elif evdta:
        what = check_evset_dta(r, card, ptype, par, later)
    else:
        if card["ARGS"].strip():
            r.warnings.append("ARGS = %s: PDFFit_Minuit2 takes no arguments in the templates" % card["ARGS"])
        what = "fit, %s, %s iterations (LFit)" % (
            "parametrization fitted" if ptype == "None" else "starting from %s set %s member %s"
            % (ptype, pset, pdf.get("PDFiSet")), lfit)
    if ptype == "LHAPDF":
        pdfdir = dict(rc.env_pairs(card)).get("LHAPDF_PDF_DIR")
        if not pdfdir:
            r.errors.append("an LHAPDF input needs ENV = LHAPDF_PDF_DIR=<folder of the sets> (and that folder bound)")
        else:
            info = os.path.join(pdfdir, pset, pset + ".info")
            if r.need(info, "LHAPDF set %s" % pset):
                h = r.host(info)
                if h and card["PROGRAM"] == "PDFChi2Scan":
                    m = re.search(r"NumMembers:\s*(\d+)", open(h).read())
                    if m and last is not None and last >= int(m.group(1)):
                        r.errors.append("ARGS: member %d does not exist (%s has NumMembers %s)" % (last, pset, m.group(1)))

    # data
    gp = dl.get("GlobalPath") or {}
    if not isinstance(gp, dict) or "data" not in gp:
        r.errors.append("DataList.yml: GlobalPath with at least 'data' is needed")
        gp = gp if isinstance(gp, dict) else {}
    for k, v in sorted(gp.items()):
        if os.path.isabs(v) and rc.to_host(v, card) is None:
            r.errors.append("DataList.yml GlobalPath %s = %s is not bound: add BIND = %s to run.in" % (k, v, v.rstrip("/")))
        else:
            r.need(v, "GlobalPath " + k)
    info = dl.get("DataInformation") or {}
    ids = {}
    for name, d in sorted(info.items()):
        if not isinstance(d, dict):
            r.errors.append("DataList.yml %s: expected its fields (Path, DataType, CalcMode, DataID, ...)" % name)
            continue
        for k in ("Path", "DataType", "CalcMode", "DataID"):
            if not d.get(k):
                r.errors.append("DataList.yml %s: %s is missing" % (name, k))
        did = number(d.get("DataID"), int, r.errors, "DataList.yml %s DataID" % name)
        if did is not None:
            if did in ids:
                r.errors.append("DataList.yml: DataID %d used by %s and %s" % (did, ids[did], name))
            ids[did] = name
        if d.get("Path") and "data" in gp:
            r.need(os.path.join(gp["data"], d["Path"]), "data of %s" % name)
        for mode, key in (("ApplGrid", "ApplGrid"), ("FastNLO", "FastNLO")):
            if d.get("CalcMode") == mode:
                grids = d.get(key)
                if not isinstance(grids, list) or not grids:
                    r.errors.append("DataList.yml %s: CalcMode %s needs its %s list" % (name, mode, key))
                elif key.lower() in gp:
                    for g in grids:
                        r.need(os.path.join(gp[key.lower()], g), "grid of %s" % name)
    params = par.get("Parameter") or []
    outside = []
    for p in params:
        v = inline_list(p.get("parameter", "")) if isinstance(p, dict) else []
        if len(v) != 6:
            r.errors.append("Parameters.yml: %r: expected [id, name, start, step, low, high]" % p)
            continue
        start, lo, hi = (number(v[i], float, r.errors, "Parameters.yml " + v[1]) for i in (2, 4, 5))
        number(v[3], float, r.errors, "Parameters.yml " + v[1])
        if None not in (start, lo, hi) and not lo <= start <= hi:
            outside.append(v[1])
    if outside and not evset:      # PDFFit_Minuit2 does not apply the limits (SetLimits is commented out in DragonWell)
        r.warnings.append("Parameters.yml: start outside [low, high] for %s. PDFFit_Minuit2 does not use these "
                          "limits, and a parameter linked in ShapeMatch starts from its CentralValue"
                          % (", ".join(outside) if len(outside) <= 6 else "%d parameters (%s, ...)"
                             % (len(outside), ", ".join(outside[:4]))))
    r.notes.append("DragonWell %s: %s" % (card["PROGRAM"], what))
    r.notes.append("  %d dataset(s) (IDs %s), %d parameter(s), threads %d" % (
        len(info), " ".join(str(i) for i in sorted(ids)) if len(ids) <= 12 else
        "%d ... %d" % (min(ids), max(ids)) if ids else "-", len(params), nthreads)
        if not later else "  %d dataset(s) (IDs %s), threads %d; parameters from the fit's ForIterate.yml" % (
            len(info), " ".join(str(i) for i in sorted(ids)) if len(ids) <= 12 else
            "%d ... %d" % (min(ids), max(ids)) if ids else "-", nthreads))
    if par:
        check_parametrization(r, par, params)


# The functional forms of DragonWell's gfuns.C (v1.0.3.e-beta.1), used by ShapeMatch when IFun is 1, 2 or 3
# (docs/dragonwell_parametrizations.md): form -> (family, the positions k of a1..a15 the form reads). The x stretch
# (a13, a14) of the CT25prel forms is optional. IFun 999 and 99901 are the Fantomas forms, not checked here.
def _k(*ranges):
    return frozenset(k for lo, hi in ranges for k in range(lo, hi + 1))


GFUNS = {
    11849: ("no comment in the code", _k((1, 6))), 60: ("BHPS intrinsic charm", _k()),
    848: ("CT18NNLO gluon", _k((1, 4))), 981: ("CT18NNLO valence", _k((1, 5))),
    218: ("CT18NNLO dpu", _k((1, 12))), 219: ("CT18NNLO dmu", _k((1, 12))), 220: ("CT18NNLO strange", _k((1, 8))),
    310: ("CT25prel d valence", _k((1, 6), (13, 14))), 705: ("CT25prel u valence", _k((1, 5), (13, 14))),
    406: ("CT25prel gluon", _k((1, 4))), 1406: ("CT25 gluon, 406 with a second low-x pole", _k((1, 4), (6, 7))),
    205: ("CT25prel dmu", _k((1, 14))), 204: ("CT25prel dpu", _k((1, 14))),
    3319: ("CT25prel strange", _k((1, 8), (13, 14))),
    881: ("CT25 candidate 072 u valence", _k((1, 5))), 215: ("CT25 candidate 072 dmu", _k((1, 12))),
    214: ("CT25 candidate 072 dpu", _k((1, 12))),
    99400: ("CT25 candidate 118 valence, gluon, strange", _k((1, 8))),
    99403: ("CT25 candidate 118 dmu", _k((1, 9), (11, 14))), 99404: ("CT25 candidate 118 dpu", _k((1, 9), (11, 14))),
    704: ("CT25 candidate 156 valence", _k((1, 5))), 253: ("CT25 candidate 156 gluon", _k((1, 4))),
    203: ("CT25 candidate 156 dmu", _k((1, 12))), 202: ("CT25 candidate 156 dpu", _k((1, 12))),
    586: ("CT25 candidate 169 d valence", _k((1, 5))), 996: ("CT25 candidate 169 strange", _k((1, 3))),
    285: ("CT25 candidate 243 dmu", _k((1, 12))), 284: ("CT25 candidate 243 dpu", _k((1, 12))),
    8424: ("CT25As s-sbar", _k((1, 6))),
}
GFUNS_FORMS = set(GFUNS)
FORM_SINCE = {1406: "1.0.3.e-beta.6"}           # forms added after v1.0.3.e-beta.1: the first image that has them
SEA_PAIRS = {219: 218, 205: 204, 215: 214, 99403: 99404, 203: 202, 285: 284}    # dmu form -> its dpu form


def shape_lines(par):
    """[(flavor, form, [15 linked ids as strings])] of ShapeMatch; None for a malformed line."""
    out = []
    for p in par.get("ShapeMatch") or []:
        m = re.match(r"\[\s*(\w+)\s*,\s*(-?\d+)\s*,\s*\[(.*)\]\s*\]\s*$", p.get("parameter", "") if isinstance(p, dict) else "")
        out.append((m.group(1), int(m.group(2)), [i.strip() for i in m.group(3).split(",")]) if m else None)
    return out


def check_parametrization(r, par, params):
    """ShapeMatch: known functional forms, linked parameters that exist and that the form reads, dmu and dpu of the
    same family, CentralValue in the same flavor order."""
    ifun = str((par.get("PDFParameterization") or {}).get("IFun", "1"))
    ids = {inline_list(p.get("parameter", ""))[0] for p in params if isinstance(p, dict) and p.get("parameter")}
    lines = shape_lines(par)
    if None in lines:
        r.errors.append("Parameters.yml ShapeMatch: expected [flavor, form, [parameter ids]] on every line")
    shape = [x for x in lines if x]
    gfuns = ifun in ("1", "2", "3")
    for flavor, form, linked in shape:
        if gfuns and form not in GFUNS:
            r.errors.append("Parameters.yml ShapeMatch %s: form %s is not one of DragonWell's parametrizations "
                            "(docs/dragonwell_parametrizations.md)" % (flavor, form))
        elif gfuns and form in FORM_SINCE:
            v = image_version(r.card["SIF"])
            if v is not None and v < version_tuple(FORM_SINCE[form]):
                r.errors.append("Parameters.yml ShapeMatch %s: form %s is in DragonWell v%s and newer images only (an "
                                "older image gives a zero %s): active-dw-image list" % (flavor, form, FORM_SINCE[form],
                                                                                       flavor))
        missing = sorted({i for i in linked if i not in ("", "0")} - ids, key=int)
        if missing:
            r.errors.append("Parameters.yml ShapeMatch %s uses parameter id(s) %s, not in the Parameter list"
                            % (flavor, ", ".join(missing)))
        if gfuns and form in GFUNS:
            unread = [k + 1 for k, i in enumerate(linked) if i not in ("", "0") and k + 1 not in GFUNS[form][1]]
            if unread:
                r.warnings.append("Parameters.yml ShapeMatch %s: form %s does not read %s, but a parameter is linked "
                                  "there (it has no effect on %s)" % (flavor, form, ", ".join("a%d" % k for k in unread), flavor))
    forms = {f: form for f, form, _ in shape}
    if gfuns and "dmu" in forms and "dpu" in forms and SEA_PAIRS.get(forms["dmu"]) != forms["dpu"]:
        r.errors.append("Parameters.yml ShapeMatch: dmu %s and dpu %s are not a pair; they build the same dbar and ubar "
                        "and must be of the same family (%s)" % (forms["dmu"], forms["dpu"], ", ".join(
                            "%d/%d" % kv for kv in sorted(SEA_PAIRS.items()))))
    central = [inline_list(p.get("parameter", ""))[0] for p in par.get("CentralValue") or []
               if isinstance(p, dict) and p.get("parameter")]
    for p in par.get("CentralValue") or []:          # Config.C reads a value for every ShapeMatch entry of the flavor
        m = re.match(r"\[\s*(\w+)\s*,[^\[]*\[(.*)\]\s*\]\s*$", p.get("parameter", "") if isinstance(p, dict) else "")
        sm = [x for x in shape if m and x[0] == m.group(1)]
        if m and sm and len([v for v in m.group(2).split(",") if v.strip()]) < len(sm[0][2]):
            r.errors.append("Parameters.yml %s: CentralValue has fewer values than its ShapeMatch list has entries"
                            % m.group(1))
    if shape and central != [f for f, _, _ in shape]:
        r.errors.append("Parameters.yml: CentralValue must list the flavors of ShapeMatch in the same order (%s), "
                        "not %s" % (", ".join(f for f, _, _ in shape), ", ".join(central)))
    if shape:
        r.notes.append("  parametrization: IFun %s, %s" % (ifun, ", ".join("%s %s" % (f, form) for f, form, _ in shape)))


def color(text, code):
    """text in an ANSI color (yellow 33, green 32, red 31) when written to a terminal; NO_COLOR turns it off,
    ACTIVE_COLOR=1 forces it."""
    on = os.environ.get("ACTIVE_COLOR") == "1" or (sys.stdout.isatty() and not os.environ.get("NO_COLOR"))
    return "\033[1;%sm%s\033[0m" % (code, text) if on else text


def duration(t):
    """'48:00:00' -> '2 days'; '04:00:00' -> '4 h'; SLURM's D-HH:MM:SS too. The text itself if it is not a time."""
    m = re.match(r"^(?:(\d+)-)?(\d+):(\d\d)(?::(\d\d))?$", str(t).strip())
    if not m:
        return str(t)
    hours = int(m.group(1) or 0) * 24 + int(m.group(2)) + int(m.group(3)) / 60.0
    if hours >= 24 and hours % 24 == 0:
        return "%d day%s" % (hours // 24, "s" if hours != 24 else "")
    return "%g h" % round(hours, 2)


def resources(card):
    """What the run asks of HPCC, said before it is sent."""
    if not card.get("SLURM"):
        return "Resources: runs on the development node, not as a SLURM job (SLURM = False): short tests only"
    return "Resources: SLURM job, %s CPUs, %s memory, time limit %s (%s): the job is stopped at that limit" % (
        card.get("CPUS"), card.get("MEM"), card.get("TIME"), duration(card.get("TIME")))


PROGRAMS = {"RunAnalysis": check_epump, "PDFFit_Minuit2": check_dragonwell, "PDFChi2Scan": check_dragonwell,
            "PDFEVSet": check_dragonwell, "PDFEVSetOnlydta": check_dragonwell}


def check_program(card, files="all"):
    """(errors, warnings, notes) of the program's own files. files: all | folder | none."""
    r = Report(card, files)
    r.notes.append(resources(card))
    catalog = program_catalog()
    check_image(r, card, catalog)
    f = PROGRAMS.get(card["PROGRAM"])
    if f:
        f(r)
    elif card["PROGRAM"] in catalog:
        check_catalog_program(r, catalog[card["PROGRAM"]])
    else:
        r.notes.append("%s: no program-specific checks (generic checks only)" % card["PROGRAM"])
    return r.errors, r.warnings, r.notes


def check_folder(folder, files="all"):
    """Every problem of a run folder: (errors, warnings, notes)."""
    card = rc.read_card(os.path.join(folder, rc.CARD))
    e, w, n = check_program(card, files)
    return rc.generic_problems(card, files) + e, w, n


def main(argv):
    files = "all"
    if "--files" in argv:
        i = argv.index("--files")
        files = argv[i + 1] if i + 1 < len(argv) else ""
        argv = argv[:i] + argv[i + 2:]
    if len(argv) != 1 or files not in ("all", "folder", "none"):
        print("usage: python3 check_runfolder.py <folder> [--files all|folder|none]")
        return 2
    try:
        errors, warnings, notes = check_folder(argv[0], files)
    except rc.CardError as e:
        print("ERROR: %s" % e)
        return 1
    for line in notes:
        print(color(line, "33") if line.startswith("Resources:") else line)
    for w in warnings:
        print("warning: %s" % w)
    if errors:
        print("The run folder cannot run:\n  - " + "\n  - ".join(errors))
        return 1
    print("Check passed%s." % {"all": "", "folder": " (files in the run folder; the others are checked where it runs)",
                              "none": " (formats only)"}[files])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
