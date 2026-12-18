#!/usr/bin/env python3
"""
Run one program of a container image on a run folder.

    python3 run_container.py run.in              check, then run (or submit with SLURM)
    python3 run_container.py run.in --dry-run    check and write run.sh only

A run folder holds everything a run reads, in the program's own formats (for ePump the classic .in and
job.txt, for DragonWell the .yml files), and the run card run.in:

    PROGRAM = RunAnalysis          program inside the image (RunAnalysis, PDFChi2Scan, PDFFit_Minuit2, ...)
    ARGS    = job.txt              its arguments
    SIF     = ${EPUMP_SIF}         Apptainer/Singularity image (.sif) or a Docker tag
    BIND    = /big/folder          repeatable: a folder of this machine seen inside the image, under the same
    BIND    = /big/folder:/short   path or under a short one
    ENV     = NAME=VALUE           repeatable: environment variable inside the image
    SLURM   = False                True submits run.sh with sbatch
    CPUS, MEM, TIME                SLURM resources
    AFTER   = 12345                SLURM job to wait for (afterany: it starts when that job ends, whatever its exit
                                   code); ignored, with a note, when that job is no longer in the queue
    COPY    = ../fit/ForIterate.yml   repeatable: a file copied into the run folder when the run starts, unless the
                                   folder has it already (e.g. written by the AFTER job); an error if it is missing then
    EXIT_OK = 0 1                  exit codes of a normal end (default 0): run.sh then exits 0, so SLURM marks the
                                   job COMPLETED (DragonWell's programs return 1 when they finish)

Relative paths start at the run folder; ${VAR} and ~ are expanded. The program runs in the run folder, which
is mounted at its own path, and its outputs are written there. The runner writes run.sh (the exact command,
to run again with `bash run.sh`), run.log and manifest.json (SHA-256 of the inputs and of the image).

When check_runfolder.py is beside this file, the program-specific checks run first (ePump's positional
.in, DragonWell's .yml files). Standard library only; the same file runs on a laptop and on MSU HPCC.
"""
import hashlib
import json
import os
import subprocess
import sys

CARD = "run.in"
GENERATED = ("run.sh", "run.log", "manifest.json", "slurm_job.txt")
REPEATABLE = ("BIND", "ENV", "COPY")
KNOWN = set(REPEATABLE) | {"PROGRAM", "ARGS", "SIF", "SLURM", "CPUS", "MEM", "TIME", "AFTER", "EXIT_OK"}
DEFAULTS = {"ARGS": "", "SLURM": "False", "CPUS": "1", "MEM": "8G", "TIME": "01:00:00", "AFTER": "", "EXIT_OK": "0"}


class CardError(Exception):
    pass


def read_card(path):
    """run.in as a dict; BIND and ENV are lists. Unknown keys are errors (a typo must not pass silently)."""
    if not os.path.isfile(path):
        raise CardError("run card not found: %s" % path)
    card = dict(DEFAULTS, BIND=[], ENV=[], COPY=[])
    with open(path) as f:
        for n, line in enumerate(f, 1):
            line = line.split("#")[0].strip()
            if not line:
                continue
            if "=" not in line:
                raise CardError("%s line %d: expected KEY = VALUE" % (path, n))
            key, value = (x.strip() for x in line.split("=", 1))
            key = key.upper()
            if key not in KNOWN:
                raise CardError("%s line %d: unknown key %s (known: %s)" % (path, n, key, ", ".join(sorted(KNOWN))))
            if key in REPEATABLE:
                card[key].append(value)
            else:
                card[key] = value
    for key in ("PROGRAM", "SIF"):
        if not card.get(key):
            raise CardError("%s: %s is missing" % (path, key))
    if card["SLURM"].lower() not in ("true", "false"):
        raise CardError("%s: SLURM must be True or False, not %r" % (path, card["SLURM"]))
    card["SLURM"] = card["SLURM"].lower() == "true"
    if card["AFTER"] and not card["AFTER"].isdigit():
        raise CardError("%s: AFTER must be a SLURM job number, not %r" % (path, card["AFTER"]))
    codes = card["EXIT_OK"].replace(",", " ").split()
    if not codes or not all(c.isdigit() and int(c) < 256 for c in codes):
        raise CardError("%s: EXIT_OK must be exit codes (0 to 255), e.g. 0 1, not %r" % (path, card["EXIT_OK"]))
    card["EXIT_OK"] = " ".join(str(int(c)) for c in codes)
    card["FOLDER"] = os.path.dirname(os.path.abspath(path))
    return card


def expand(value, folder):
    """${VAR}, ~ and a path relative to the run folder; an unset variable is an error."""
    v = os.path.expanduser(os.path.expandvars(value))
    if "$" in v:
        raise CardError("%s: environment variable not set" % value)
    return v if os.path.isabs(v) else os.path.normpath(os.path.join(folder, v))


def image(card):
    """The image path (.sif, expanded) or the Docker tag as written."""
    v = os.path.expandvars(card["SIF"])
    if "$" in v:
        raise CardError("SIF = %s: the environment variable is not set (e.g. export EPUMP_SIF=/path/to/image.sif)"
                        % card["SIF"])
    return expand(v, card["FOLDER"]) if v.endswith(".sif") else v


def binds(card):
    """(source on this machine, path inside the image) for the run folder and every BIND."""
    folder = card["FOLDER"]
    out = [(os.path.realpath(folder), folder)]
    for b in card["BIND"]:
        host, _, inside = b.partition(":")
        host = expand(host, folder)
        inside = inside.strip() or host
        if not os.path.isabs(inside):
            raise CardError("BIND = %s: the path inside the image must be absolute" % b)
        out.append((os.path.realpath(host), inside))
    return out


def env_pairs(card):
    pairs = []
    for e in card["ENV"]:
        name, sep, value = e.partition("=")
        if not sep or not name.strip().isidentifier():
            raise CardError("ENV = %s: expected NAME=VALUE" % e)
        pairs.append((name.strip(), value.strip()))
    return pairs


def to_host(path, card):
    """The file on this machine that the program sees as `path` (relative paths start at the run folder)."""
    if not os.path.isabs(path):
        return os.path.normpath(os.path.join(card["FOLDER"], path))
    for host, inside in sorted(binds(card), key=lambda b: -len(b[1])):
        if path == inside or path.startswith(inside.rstrip("/") + "/"):
            return host + path[len(inside.rstrip("/")):]
    return None                                     # not visible inside the image


def q(s):
    return '"%s"' % s.replace('"', '\\"')


def script(card):
    """The text of run.sh."""
    folder, img = card["FOLDER"], image(card)
    sh = ["#!/bin/bash"]
    if card["SLURM"]:
        name = os.path.basename(folder)
        sh += ["#SBATCH --job-name=%s" % name, "#SBATCH --nodes=1", "#SBATCH --ntasks=1",
               "#SBATCH --cpus-per-task=%s" % card["CPUS"], "#SBATCH --mem=%s" % card["MEM"],
               "#SBATCH --time=%s" % card["TIME"], "#SBATCH --output=%s" % q(os.path.join(folder, "run_%j.out"))]
    sh += ["# Written by run_container.py from run.in; run again with:  bash run.sh", "set -e", "cd %s" % q(folder),
           "export OMP_NUM_THREADS=1"]
    for src, dest in copies(card):
        sh += ['[ -e %s ] || { [ -f %s ] || { echo "COPY: %s not found"; exit 1; }; cp %s %s; }'
               % (q(dest), q(src), src.replace('"', ""), q(src), q(dest))]
    mounts, env = binds(card), env_pairs(card)
    if img.endswith(".sif"):
        for name, value in env:
            sh += ["export APPTAINERENV_%s=%s" % (name, q(value)), "export SINGULARITYENV_%s=%s" % (name, q(value))]
        sh += ["RUNTIME=$(command -v apptainer || command -v singularity || true)",
               '[ -n "$RUNTIME" ] || { echo "apptainer/singularity not found (module load apptainer?)"; exit 1; }',
               "$RUNTIME exec --cleanenv \\"]
        sh += ["  --bind %s \\" % q("%s:%s" % m) for m in mounts]
        sh += ["  --pwd %s \\" % q(folder), "  %s \\" % q(img)]
    else:
        sh += ['docker run --rm --platform linux/amd64 --user "$(id -u):$(id -g)" \\']
        sh += ["  -v %s \\" % q("%s:%s" % m) for m in mounts]
        sh += ["  -e %s \\" % q("%s=%s" % e) for e in env]
        sh += ["  -w %s \\" % q(folder), "  %s \\" % q(img)]
    line = "  %s %s" % (card["PROGRAM"], card["ARGS"])
    if card.get("EXIT_OK", "0") != "0":            # a normal end with another code: run.sh exits 0
        line = line.rstrip() + (' || { code=$?; case " %s " in *" $code "*) echo "%s ended with exit code $code: '
                                'a normal end (EXIT_OK)"; exit 0;; esac; exit $code; }'
                                % (card["EXIT_OK"], card["PROGRAM"]))
    sh.append(line)
    return "\n".join(sh).rstrip() + "\n"


def copies(card):
    """[(source, destination in the run folder)] of the COPY lines."""
    return [(expand(c, card["FOLDER"]), os.path.join(card["FOLDER"], os.path.basename(c.rstrip("/"))))
            for c in card["COPY"]]


def job_waiting(job):
    """True if the SLURM job is still in the queue (pending or running)."""
    try:
        p = subprocess.run(["squeue", "-h", "-j", job], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           universal_newlines=True)
    except OSError:
        return False
    return p.returncode == 0 and bool(p.stdout.strip())


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def folder_files(folder):
    """Every file of the run folder (relative paths, sorted), without the runner's own files."""
    out = []
    for root, dirs, files in os.walk(folder):
        dirs.sort()
        for n in sorted(files):
            rel = os.path.relpath(os.path.join(root, n), folder)
            if rel not in GENERATED and not (rel.startswith("run_") and rel.endswith(".out")):
                out.append(rel)
    return out


def inputs(folder):
    """The inputs of the run: the files listed by an earlier manifest (a rerun), else every file now."""
    m = os.path.join(folder, "manifest.json")
    if os.path.isfile(m):
        with open(m) as f:
            names = sorted(json.load(f).get("inputs", {}))
        return [n for n in names if os.path.isfile(os.path.join(folder, n))]
    return folder_files(folder)


def manifest(card):
    folder, img = card["FOLDER"], image(card)
    return {"schema": "active-run-manifest/1", "program": card["PROGRAM"], "args": card["ARGS"], "image": img,
            "image_sha256": sha256(img) if img.endswith(".sif") and os.path.isfile(img) else None,
            "binds": ["%s:%s" % (h, i) for h, i in binds(card)[1:]], "env": card["ENV"],
            "inputs": {n: sha256(os.path.join(folder, n)) for n in inputs(folder)}}


def generic_problems(card, files="all"):
    """The image and the BIND folders exist (files = all); a variable may stay unset when checking for
    another machine (files = folder or none: HPCC sets EPUMP_SIF)."""
    errors = []
    try:
        env_pairs(card)
        img = image(card)
        for c, (src, dest) in zip(card["COPY"], copies(card)):
            if files == "all" and not os.path.exists(dest) and not os.path.isfile(src) and not card["AFTER"]:
                errors.append("COPY = %s: %s not found (and no AFTER job that could write it)" % (c, src))
        if files == "all" and img.endswith(".sif") and not os.path.isfile(img):
            errors.append("image not found: %s" % img)
        for (host, _), b in zip(binds(card)[1:], card["BIND"]):
            if files == "all" and not os.path.exists(host):
                errors.append("BIND = %s: %s does not exist here" % (b, host))
    except CardError as e:
        if files == "all" or "environment variable" not in str(e):
            errors.append(str(e))
    return errors


def problems(card, files="all"):
    """Generic problems; then the program's own checks when check_runfolder.py is beside this file."""
    errors = generic_problems(card, files)
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import check_runfolder
    except ImportError:
        return errors, []
    e, w, notes = check_runfolder.check_program(card, files)
    return errors + e, ["warning: " + x for x in w] + notes


def run(card, dry_run=False):
    """Exit code of the program (0 for a dry run or a submitted job); None when the checks refuse to run."""
    folder = card["FOLDER"]
    errors, notes = problems(card)
    for line in notes:
        print("  " + line)
    if errors:
        print("The run cannot start:\n  - " + "\n  - ".join(errors))
        return None
    with open(os.path.join(folder, "run.sh"), "w") as f:
        f.write(script(card))
    m = manifest(card)                              # before opening: it reads an earlier manifest
    with open(os.path.join(folder, "manifest.json"), "w") as f:
        json.dump(m, f, indent=1, sort_keys=True)
        f.write("\n")
    print("  Program : %s %s\n  Image   : %s\n  Folder  : %s" % (card["PROGRAM"], card["ARGS"], image(card), folder))
    if dry_run:
        print("Dry run: run.sh written, nothing run.")
        return 0
    if card["SLURM"]:
        cmd = ["sbatch", "--parsable"]
        if card["AFTER"]:
            if job_waiting(card["AFTER"]):
                cmd.append("--dependency=afterany:%s" % card["AFTER"])
                print("  Waits for job %s to end (afterany)" % card["AFTER"])
            else:
                print("  Job %s (AFTER) is no longer in the queue: this job does not wait" % card["AFTER"])
        p = subprocess.run(cmd + ["run.sh"], cwd=folder, stdout=subprocess.PIPE, universal_newlines=True)
        job = p.stdout.strip().split(";")[0]
        if p.returncode != 0 or not job:
            print("ERROR: sbatch failed, nothing was submitted")
            return 1
        with open(os.path.join(folder, "slurm_job.txt"), "w") as f:
            f.write(job + "\n")
        print("Submitted to SLURM: job %s (log run_%s.out). Check: squeue -j %s   Cancel: scancel %s"
              % (job, job, job, job))
        return 0
    print("Running %s...\n" % card["PROGRAM"], flush=True)
    with open(os.path.join(folder, "run.log"), "w") as log:
        p = subprocess.Popen(["bash", "run.sh"], cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             universal_newlines=True, errors="replace")
        for line in p.stdout:
            sys.stdout.write(line)
            log.write(line)
        p.stdout.close()
        rc = p.wait()
    print("\n%s exited with code %d (log: run.log)" % (card["PROGRAM"], rc))
    return rc


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 1 or set(argv) - set(args) - {"--dry-run"}:
        print("usage: python3 run_container.py run.in [--dry-run]")
        return 2
    try:
        code = run(read_card(args[0]), "--dry-run" in argv)
        return 2 if code is None else code
    except CardError as e:
        print("ERROR: %s" % e)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
