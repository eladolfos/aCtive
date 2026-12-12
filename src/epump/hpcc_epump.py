#!/usr/bin/env python3
"""
Run src/epump/run_epump_C.py on MSU HPCC from this computer, with the ePump image stored there.

    python src/epump/hpcc_epump.py connect --folder /mnt/research/CT25NLO/ePump_v2.0
    python src/epump/hpcc_epump.py run   examples/epump_C.in [--dry-run]
    python src/epump/hpcc_epump.py fetch examples/epump_C.in          (after a SLURM job ends)
    python src/epump/hpcc_epump.py run   examples/epump_optimize.in   (eigenvector optimization:
                                         an .in with OBSERVABLE lines runs run_optimize_C.py)
    python src/epump/hpcc_epump.py status

connect  checks the SSH session to HPCC and finds the .sif image in --folder (or in one of
         its subfolders, e.g. /mnt/research/CT25NLO -> ePump_v2.0/src/epump_v2.0.sif).
         The choice is saved in .epump_hpcc.json (project root) and reused by run/fetch.
run      validates the analysis .in here, copies it and every input it references to
         <workdir>/<name>/ on HPCC (the local folder layout is mirrored, so relative paths
         keep working), runs this project's run_epump_C.py there on a development node with
         the HPCC image (SIF is replaced), and copies OUTPUT_DIR back. With SLURM = True the
         job is submitted with sbatch; use fetch when it has finished.

SSH uses one shared connection (ControlMaster). If no session is open, connect prints the
command to open it (login with password / two-factor once; later calls reuse it).
Only the Python standard library is used.
"""
import argparse
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))       # src/epump
SRC = os.path.dirname(HERE)
AGENT_ROOT = os.path.dirname(SRC)
sys.path[:0] = [HERE, os.path.join(SRC, "core"), os.path.join(SRC, "container")]
import memory  # noqa: E402
CONFIG = os.path.join(memory.active_home(), "hpcc.json")      # per user, shared by all projects
_OLD_CONFIG = os.path.join(AGENT_ROOT, ".epump_hpcc.json")     # before aCtive ran per project
if not os.path.isfile(CONFIG) and os.path.isfile(_OLD_CONFIG):
    os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
    with open(_OLD_CONFIG) as _f, open(CONFIG, "w") as _g:
        _g.write(_f.read())
import run_epump_C as drv  # noqa: E402
import run_l2  # noqa: E402
import run_optimize_C as opt  # noqa: E402

SSH_OPTS = ["-o", "ControlMaster=auto", "-o", "ControlPath=~/.ssh/cm-%r@%h:%p",
            "-o", "ControlPersist=8h", "-o", "ServerAliveInterval=60"]
DEFAULTS = {"host": "hpcc.msu.edu", "dev_node": "dev-amd20", "workdir": "~/active_runs"}
OLD_WORKDIR = "/ePump/runs"            # the default before 1.9.0 (kept for fetching jobs submitted there)


def migrate(cfg):
    """A saved work dir that is the old default (<home>/ePump/runs) becomes <home>/active_runs; the old one is
    kept as legacy_workdir, where fetch still looks for jobs submitted before 1.9.0."""
    w = cfg.get("workdir", "").rstrip("/")
    if w.endswith(OLD_WORKDIR):
        cfg["legacy_workdir"] = w
        cfg["workdir"] = w[:-len(OLD_WORKDIR)] + "/active_runs"
    return cfg


def for_fetch(cfg, base):
    """cfg whose work dir holds the remote folder base: the current one, or the old one if it is only there."""
    old = cfg.get("legacy_workdir")
    if not old or not base.startswith(cfg["workdir"]):
        return cfg
    alt = old + base[len(cfg["workdir"]):]
    r = ssh(cfg, "test -d %s || test ! -d %s" % (shlex.quote(base), shlex.quote(alt)), check=False, capture=True)
    if r.returncode == 0:
        return cfg
    print("Found in the work dir used before aCtive 1.9.0: %s" % old)
    return dict(cfg, workdir=old)


def die(msg):
    print("ERROR: " + msg)
    sys.exit(1)


# Lines HPCC's login nodes print before any command's output; dropped from captured output so that they are never
# read as an answer (e.g. as the result of the software check, or as $HOME).
LOGIN_NOISE = re.compile(r"^WARNING: shell name was not found\..*\n?", re.M)


def ssh(cfg, command, check=True, capture=False, batch=True):
    cmd = ["ssh"] + SSH_OPTS + (["-o", "BatchMode=yes", "-o", "ConnectTimeout=20"] if batch else []) \
        + [cfg["host"], command]
    r = subprocess.run(cmd, stdin=subprocess.DEVNULL,           # never eat the caller's stdin
                       stdout=subprocess.PIPE if capture else None,
                       stderr=subprocess.STDOUT if capture else None, universal_newlines=True)
    if capture and r.stdout:
        r.stdout = LOGIN_NOISE.sub("", r.stdout)
    if check and r.returncode != 0:
        die("command on %s failed (exit %d): %s%s" % (cfg["host"], r.returncode, command,
                                                    ("\n" + r.stdout) if capture and r.stdout else ""))
    return r


def on_dev(cfg, command):
    """Shell command that runs `command` on the development node (gateways have no Apptainer)."""
    return "ssh -o BatchMode=yes %s %s" % (cfg["dev_node"], shlex.quote(command))


def rsync(cfg, args):
    cmd = ["rsync", "-e", " ".join(["ssh"] + SSH_OPTS + ["-o", "BatchMode=yes"])] + args
    r = subprocess.run(cmd, stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        die("rsync failed: " + " ".join(args))


def load_config():
    if not os.path.isfile(CONFIG) or "sif" not in json.load(open(CONFIG)):
        die("aCtive has no HPCC software folder saved yet (this is not about the SSH connection): "
            "`active-hpcc connect` has not been run on this computer. Open the SSH connection, then run:\n"
            "  active-hpcc connect --folder /mnt/research/CT25NLO")
    with open(CONFIG) as f:
        return migrate(json.load(f))


def session_ok(cfg):
    """The SSH connection is open. The first time in a command, it also resolves the work dirs to their real paths
    on HPCC (resolve_workdirs)."""
    if cfg.get("_resolved") or not str(cfg.get("workdir", "")).startswith("/"):
        return ssh(cfg, "true", check=False, capture=True).returncode == 0
    return resolve_workdirs(cfg)


def resolve_workdirs(cfg):
    """Replace the work dirs by their real paths on HPCC: /mnt/home/<user> is a symbolic link owned by another user
    (cvmfs) to /mnt/ffs24/home/<user>, and HPCC's rsync refuses to follow it, so a run copied to
    /mnt/home/<user>/active_runs fails. A change is saved in hpcc.json. False if the SSH connection is not open."""
    keys = [k for k in ("workdir", "legacy_workdir") if str(cfg.get(k, "")).startswith("/")]
    script = "".join('w=%s; [ %s = workdir ] && mkdir -p "$w" 2>/dev/null; '
                     'cd "$w" 2>/dev/null && echo "@real %s $(pwd -P)"; ' % (shlex.quote(cfg[k]), k, k) for k in keys)
    r = ssh(cfg, script + "true", check=False, capture=True)
    if r.returncode != 0:
        return False
    cfg["_resolved"] = True
    changed = {}
    for line in r.stdout.splitlines():
        part = line.split(" ", 2)
        if len(part) == 3 and part[0] == "@real" and part[1] in keys and part[2].startswith("/") \
                and part[2] != cfg[part[1]].rstrip("/"):
            changed[part[1]] = part[2]
    if changed:
        for k, v in changed.items():
            print("HPCC %s: %s is a link to %s; using the real path (HPCC's rsync does not follow that link)"
                  % (k.replace("_", " "), cfg[k], v))
        cfg.update(changed)
        try:
            with open(CONFIG) as f:
                saved = json.load(f)
            if all(saved.get(k) is not None for k in changed):
                saved.update(changed)
                with open(CONFIG, "w") as f:
                    json.dump(saved, f, indent=1, sort_keys=True)
                    f.write("\n")
        except (OSError, ValueError):
            pass
    return True


SOFTWARE_CACHE = os.path.join(memory.active_home(), "hpcc_software")   # read by the status line
DEFAULT_SOFTWARE = "/mnt/research/CT25NLO/software"

# For a path on HPCC: "ok" (readable), "denied <path>" (it, or a folder above it, exists but this account cannot
# open it: a group permission) or "missing" (not there).
# Each answer is "@check <n> ok | denied <path> | missing", so that nothing else the login prints is read as one.
CHECK_PATH = r"""check() { n=$1; p=$2
  if [ -r "$p" ] && { [ ! -d "$p" ] || [ -x "$p" ]; }; then echo "@check $n ok"; return; fi
  if [ -e "$p" ]; then echo "@check $n denied $p"; return; fi
  q=$(dirname "$p"); while [ ! -e "$q" ]; do q=$(dirname "$q"); done
  if [ -r "$q" ] && [ -x "$q" ]; then echo "@check $n missing"; else echo "@check $n denied $q"; fi; }
"""


def check_paths(cfg, paths):
    """{path: 'ok' | 'denied <where>' | 'missing' | 'unknown <output>'} for each path, on the login node."""
    script = CHECK_PATH + "".join("check %d %s\n" % (n, shlex.quote(p)) for n, p in enumerate(paths))
    r = ssh(cfg, script, check=False, capture=True)
    got = {}
    for line in r.stdout.splitlines():
        part = line.split(" ", 2)
        if len(part) == 3 and part[0] == "@check" and part[1].isdigit():
            got[int(part[1])] = part[2].strip()
    return {p: got.get(n, "unknown " + (r.stdout.strip()[-200:] or "exit %d, no output" % r.returncode))
            for n, p in enumerate(paths)}


def login_hint(cfg):
    return ("HPCC connection: the SSH connection to %s is NOT open (this is the login, not the software).\n"
            "Open it (password / two-factor once), in a terminal or after '!' in Claude Code with an SSH key:\n"
            "  ssh -o ControlMaster=auto -o 'ControlPath=~/.ssh/cm-%%r@%%h:%%p' -o ControlPersist=8h -fN %s\n"
            "Later commands reuse that connection." % (cfg["host"], cfg["host"]))


def diagnose(cfg, dev=True):
    """What works on HPCC, item by item: [(item, ok, text)], in the order they depend on each other: the SSH
    connection, the software folder, the ePump image, the development node. Also refreshes the status line's
    'HPCC software' indicator."""
    host = cfg["host"]
    if not session_ok(cfg):
        rows = [("SSH connection", False, "NOT open to %s: log in first (see below)" % host)]
        return rows + [(item, None, "not checked (needs the SSH connection)")
                       for item in ("Software folder", "ePump image") + (("Development node",) if dev else ())]
    rows = [("SSH connection", True, "open to %s" % host)]
    paths = [("Software folder", cfg.get("folder") or DEFAULT_SOFTWARE)]
    if cfg.get("sif"):
        paths.append(("ePump image", cfg["sif"]))
    answers = check_paths(cfg, [path for _, path in paths])
    for item, path in paths:
        answer = answers[path]
        if answer == "ok":
            rows.append((item, True, "%s: readable" % path))
        elif answer.startswith("denied"):
            where = answer.split(" ", 1)[1] if " " in answer else path
            rows.append((item, False, "%s: NO ACCESS. Your HPCC account cannot open %s (a permission of the "
                                      "group's research space): ask the group to add your account" % (path, where)))
        elif answer == "missing":
            rows.append((item, False, "%s: NOT FOUND on %s. Check the folder given to active-hpcc connect"
                                      % (path, host)))
        else:
            rows.append((item, False, "%s: could NOT BE CHECKED (an aCtive problem, not your access): the check "
                                      "gave no answer. Output: %s" % (path, answer.split(" ", 1)[1])))
    if not cfg.get("sif"):
        rows.append(("ePump image", False, "none saved: run active-hpcc connect --folder <folder>"))
    software = all(ok for item, ok, _ in rows if item in ("Software folder", "ePump image"))
    try:
        os.makedirs(os.path.dirname(SOFTWARE_CACHE), exist_ok=True)
        with open(SOFTWARE_CACHE, "w") as f:
            f.write("%d %s\n" % (time.time(), "ok" if software else "no"))
    except OSError:
        pass
    if dev:
        if not software:
            rows.append(("Development node", None, "not checked (needs the software)"))
        else:
            r = ssh(cfg, on_dev(cfg, "command -v apptainer || command -v singularity"), check=False, capture=True)
            if r.returncode == 0:
                rows.append(("Development node", True, "%s: reachable, %s" % (cfg["dev_node"], r.stdout.strip())))
            else:
                rows.append(("Development node", False, "%s: NOT usable from %s (no apptainer/singularity, or it "
                                                        "cannot be reached): %s" % (cfg["dev_node"], host,
                                                                                    r.stdout.strip()[-200:])))
    return rows


def report(rows):
    """Print the checklist; return True if nothing failed."""
    for item, ok, text in rows:
        print("  [%s] %-17s %s" % ({True: "ok", False: "NO", None: "--"}[ok], item, text))
    failed = [(item, text) for item, ok, text in rows if ok is False]
    if failed:
        print("Problem: %s: %s" % failed[0])
    return not failed


def software_ok(cfg):
    """The SSH session can read the group's software (folder and image); cached for the status line."""
    return all(ok for _, ok, _ in diagnose(cfg, dev=False))


def hpcc_ready(cfg):
    """Before a run: the SSH connection, the software folder and the image, saying which one fails."""
    rows = diagnose(cfg, dev=False)
    if all(ok for _, ok, _ in rows):
        return True
    print("HPCC is not ready for this run:")
    report(rows)
    if not rows[0][1]:
        print(login_hint(cfg))
    return False


# --------------------------------------------------------------------------- connect

def newest_image(sifs):
    """Highest revision of epump_vX.Y[.Z].sif (newer images add drivers, e.g. 2.0.1 adds L2FromDta)."""
    def rev(name):
        m = re.search(r"_v(\d+(?:\.\d+)*)\.sif$", name)
        return tuple(int(v) for v in m.group(1).split(".")) if m else ()
    return sorted(sifs, key=lambda n: (rev(n), n))[-1]


def cmd_connect(a):
    cfg = dict(DEFAULTS)
    if os.path.isfile(CONFIG):
        with open(CONFIG) as f:
            cfg.update(migrate(json.load(f)))
        cfg.pop("legacy_workdir", None)
    for k in ("host", "dev_node", "workdir"):
        if getattr(a, k):
            cfg[k] = getattr(a, k)
    cfg["folder"] = a.folder.rstrip("/")
    if not session_ok(cfg):
        print(login_hint(cfg))
        return 1
    print("SSH session to %s: OK" % cfg["host"])
    if cfg["workdir"].startswith("~"):
        home = ssh(cfg, "cd && pwd -P", capture=True).stdout.strip().splitlines()[-1]   # the real path, not a link
        cfg["workdir"] = home + cfg["workdir"][1:]
    resolve_workdirs(cfg)
    cfg.pop("_resolved", None)
    folder = shlex.quote(cfg["folder"])
    # images anywhere up to 4 levels below the folder, e.g. <folder>/software/ePump_v2.0/src/*.sif
    r = ssh(cfg, "cd %s 2>/dev/null || exit 3; find -H \"$PWD\" -maxdepth 4 -name '*.sif' 2>/dev/null | sort" % folder,
            check=False, capture=True)
    if r.returncode == 3:
        print("The SSH connection works, but not the software folder:")
        report(diagnose(dict(cfg, sif=None), dev=False)[:2])
        return 1
    sifs = [s for s in r.stdout.split() if "epump" in s.lower()] or r.stdout.split()
    if not sifs:
        die("ePump image: the SSH connection and the software folder %s are fine, but no .sif image was found "
            "in it or up to 4 levels below it. Check the folder (e.g. /mnt/research/CT25NLO)" % cfg["folder"])
    sif = a.sif or newest_image(sifs)
    if len(sifs) > 1 and not a.sif:
        print("Images found: %s\nUsing the newest revision: %s  (choose another with --sif <name>)"
              % (", ".join(sifs), sif))
    cfg["sif"] = sif if sif.startswith("/") else cfg["folder"] + "/" + sif
    r = ssh(cfg, on_dev(cfg, "command -v apptainer || command -v singularity; python3 --version; "
                             "sha256sum %s" % shlex.quote(cfg["sif"])), check=False, capture=True)
    if r.returncode != 0:
        die("Development node: the SSH connection and the image are fine, but %s cannot be used from %s to run "
            "it (it needs apptainer or singularity):\n%s" % (cfg["dev_node"], cfg["host"], r.stdout))
    lines = r.stdout.strip().splitlines()
    cfg["sif_sha256"] = lines[-1].split()[0]
    with open(CONFIG, "w") as f:
        json.dump(cfg, f, indent=1, sort_keys=True)
        f.write("\n")
    print("Image     : %s:%s" % (cfg["host"], cfg["sif"]))
    print("SHA-256   : %s" % cfg["sif_sha256"])
    print("Dev node  : %s (%s, %s)" % (cfg["dev_node"], lines[0], lines[1]))
    print("Work dir  : %s" % cfg["workdir"])
    print("Saved in %s" % CONFIG)
    software_ok(cfg)                                   # the image was just read: refresh the status line
    return 0


def cmd_status(a):
    cfg = load_config()
    print(json.dumps(cfg, indent=1, sort_keys=True))
    print("HPCC, item by item:")
    rows = diagnose(cfg)
    if report(rows):
        print("Everything needed for HPCC runs works.")
    elif not rows[0][1]:
        print(login_hint(cfg))
    return 0


# --------------------------------------------------------------------------- run / fetch

PATH_KEYS = ["OUTPUT_DIR", "EPUMP_IN", "ALPHAS_EPUMP_IN", "PDF_IN", "ALPHAS_PDF_IN"]


def project_label(in_file):
    """<project>-<id8> of the project holding in_file, or no-project: its folder name on HPCC."""
    root = memory.project_root(os.path.dirname(os.path.abspath(in_file)))
    info = memory.project_info(root) if root else {}
    return "%s-%s" % (re.sub(r"[^A-Za-z0-9_.-]", "_", info.get("name") or "project"), info["id"][:8]) if info.get("id") else "no-project"


def remote_name(in_file):
    """The analysis name on HPCC: the .in path inside the project without '.in', '/' as '_' (ggH/analysis.in ->
    ggH_analysis), so analysis folders holding files of the same name do not share a remote folder."""
    path = os.path.realpath(os.path.abspath(in_file))
    root = memory.project_root(os.path.dirname(path))
    rel = os.path.relpath(path, os.path.realpath(root)) if root else os.path.basename(path)
    if rel.startswith(".."):                        # outside the project
        rel = os.path.basename(path)
    return re.sub(r"[^A-Za-z0-9_.-]", "_", os.path.splitext(rel)[0].replace(os.sep, "_"))


def check_output_dir(in_file, out):
    """OUTPUT_DIR must not hold the .in: copying the results back would replace it with the HPCC copy."""
    o, f = os.path.realpath(out), os.path.realpath(in_file)
    if f.startswith(o.rstrip(os.sep) + os.sep):
        die("OUTPUT_DIR (%s) holds the input file %s: the results copied back from HPCC would overwrite it.\n"
            "Use a subfolder of the analysis folder, e.g. OUTPUT_DIR = results" % (out, os.path.basename(in_file)))


def remote_layout(cfg, in_file):
    """<workdir>/<project>-<id8>/<analysis name>: each aCtive project has its own folder on HPCC too."""
    name = remote_name(in_file)
    proj = project_label(in_file)
    base = "%s/%s/%s" % (cfg["workdir"].rstrip("/"), proj, name)
    return name, base, base + "/m"          # m/ mirrors the local absolute paths


def local_inputs(p):
    """Every local file/folder the analysis reads (validated here first)."""
    main = drv.settings(p, "")
    alphas = drv.settings(p, "ALPHAS_") if (p.get("ALPHAS_EPUMP_IN") or p["ALPHAS_DATASET"]) else None
    errors = drv.validate(main, "main update") + (drv.validate(alphas, "alpha_s update") if alphas else [])
    if errors:
        raise drv.InputError("the analysis cannot run:\n  - " + "\n  - ".join(errors))
    files = []
    for s in [main] + ([alphas] if alphas else []):
        if s["SOURCE"] != p["IN_FILE"]:
            files.append(s["SOURCE"])
        for d in s["DATASETS"]:
            files += [d["path"] + ".data", d["path"] + ".theory"]
        if s.get("PDF_IN"):
            files.append(os.path.dirname(drv.pdf_prefix(s)) + "/")     # the whole PDF folder
    return files


def remote_in_text(p, cfg, mirror):
    """The .in file for HPCC: SIF -> HPCC image, every path -> its mirrored absolute path."""
    def m(path):
        return mirror + drv.resolve(p["IN_DIR"], path)

    out = ["# Copied by hpcc_epump.py from %s (paths mirrored under %s)" % (p["IN_FILE"], mirror)]
    with open(p["IN_FILE"]) as f:
        for line in f:
            body = line.split("#")[0].strip()
            if "=" not in body:
                out.append(line.rstrip("\n"))
                continue
            key, value = [s.strip() for s in body.split("=", 1)]
            key = key.upper()
            if key == "SIF":
                value = cfg["sif"]
            elif key in PATH_KEYS and value:
                value = m(value)
            elif key in ("DATASET", "ALPHAS_DATASET") and value:
                f0 = value.split()
                value = " ".join([m(f0[0])] + f0[1:])
            elif key == "LMSCAN_DRAWLIST" and value:
                value = " ".join(m(t) for t in value.split())
            elif key in ("LMSCAN_OBS", "ALPHAS_LMSCAN_OBS", "ALPHAS_CORRELATION") and value:
                f0 = value.split()
                value = " ".join([m(f0[0])] + f0[1:])
            out.append("%s = %s" % (key, value))
    return "\n".join(out) + "\n"


def fetch(cfg, p, mirror):
    out = drv.resolve(p["IN_DIR"], p["OUTPUT_DIR"])
    os.makedirs(out, exist_ok=True)
    rsync(cfg, ["-a", "--exclude", "inputs/", "%s:%s/" % (cfg["host"], mirror + out), out + "/"])
    return out


def remote_run(base, driver, remote_in):
    """Where and how the driver ran on HPCC (the work log shows it, to repeat the run there by hand)."""
    return {"remote_dir": base, "remote_command": "python3 %s %s" % (driver, shlex.quote(remote_in))}


def remember(cfg, p, out, status, started, seconds, slurm_job=None, remote=None):
    """Record the HPCC run in the local memory (never changes the result)."""
    env = {"where": "hpcc", "host": cfg["host"], "dev_node": cfg["dev_node"], "image": cfg["sif"],
           "image_sha256": cfg.get("sif_sha256"), "slurm_job": slurm_job}
    env.update(remote or {})
    try:
        rec = memory.record_epump(p["IN_FILE"], out, status, env, started, seconds,
                                  command=["hpcc_epump.py", "run", memory.rel(p["IN_FILE"])])
        print("[memory] %s %s" % ("already recorded as" if rec.get("duplicate") else "recorded", rec["id"]))
        return rec
    except Exception as e:
        print("[memory] not recorded: %s" % e)


def push_worklog(cfg, in_file, rec, hpcc_in_text, kind, status, out, command):
    """Copy this execution's work log entry to ~/active_worklog/<project>/ on HPCC and add it to the index
    there. The entry is the project's (<project>/active_worklog/...), with runcard_hpcc.in added; outside a
    project (or if the memory could not record) an entry is built only for HPCC. Never changes a result."""
    try:
        sys.path.insert(0, os.path.join(SRC, "core"))
        import worklog
        entry = rec.get("worklog") if rec else None
        if entry and os.path.isdir(entry):
            with open(os.path.join(entry, "record.json")) as f:
                full = json.load(f)
        else:
            full = {"id": "%s_%s" % (memory.iso(memory.now()).replace("-", "").replace(":", ""), kind), "kind": kind,
                    "created": memory.iso(memory.now()), "status": status, "aCtive_version": memory.version(),
                    "analysis": os.path.splitext(os.path.basename(in_file))[0], "command": command,
                    "environment": {"where": "hpcc", "host": cfg["host"], "dev_node": cfg.get("dev_node"),
                                    "image": cfg.get("sif"), "image_sha256": cfg.get("sif_sha256")},
                    "inputs": [{"role": "analysis_in", "path": os.path.abspath(in_file)}], "outputs": [],
                    "output_dir": out, "user": memory.current_user()[0]}
            entry = worklog.write_entry(tempfile.mkdtemp(prefix="active_worklog_"), full, os.path.dirname(in_file))
        with open(os.path.join(entry, "runcard_hpcc.in"), "w") as f:
            f.write(hpcc_in_text)
        label = project_label(in_file)
        remote = "active_worklog/%s/%s" % (label, os.path.basename(entry))     # relative to the HPCC home
        ssh(cfg, "mkdir -p %s" % shlex.quote(os.path.dirname(remote)))
        rsync(cfg, ["-a", entry + "/", "%s:%s/" % (cfg["host"], remote)])
        line = worklog.index_line(full, "%s/%s" % (label, os.path.basename(entry)), project=label)
        ssh(cfg, "cd ~ && f=active_worklog/%s && { [ -f \"$f\" ] || printf %%s %s > \"$f\"; } && printf %%s %s >> \"$f\""
            % (worklog.INDEX, shlex.quote(worklog.INDEX_HEADER), shlex.quote(line)))
        print("[worklog] HPCC: ~/%s" % remote)
    except Exception as e:
        print("[worklog] HPCC copy not written: %s" % e)


def is_l2_input(path):
    """An L2-from-.dta input (run_l2.py) has SET_DIR; an ePump analysis input does not."""
    try:
        with open(path) as f:
            return any(l.split("#")[0].strip().upper().startswith("SET_DIR") for l in f)
    except OSError:
        return False


def l2_remote_in(p, cfg, mirror, set_dir, out):
    """run_l2 .in for HPCC: set and output mirrored, C++ engine with the HPCC image, no figures
    (they are drawn here after the results come back)."""
    lines = ["# Copied by hpcc_epump.py from %s" % p["IN_FILE"]]
    with open(p["IN_FILE"]) as f:
        for line in f:
            body = line.split("#")[0].strip()
            key = body.split("=", 1)[0].strip().upper() if "=" in body else ""
            if key in ("SET_DIR", "OUTPUT_DIR", "SIF", "ENGINE", "PLOT"):
                continue
            lines.append(line.rstrip("\n"))
    lines += ["SET_DIR = %s" % (mirror + set_dir), "OUTPUT_DIR = %s" % (mirror + out),
              "SIF = %s" % cfg["sif"], "ENGINE = container", "PLOT = N"]
    return "\n".join(lines) + "\n"


def cmd_run_l2(a, cfg):
    try:
        p = run_l2.read_input(a.input)
        set_dir = run_l2.resolve(p["IN_DIR"], p["SET_DIR"])
        prefix, members = run_l2.find_members(set_dir, p.get("PREFIX"))
    except (run_l2.InputError, ValueError) as e:
        die(str(e))
    out = run_l2.resolve(p["IN_DIR"], p["OUTPUT_DIR"])
    check_output_dir(p["IN_FILE"], out)
    name, base, mirror = remote_layout(cfg, p["IN_FILE"])
    remote_in = mirror + p["IN_FILE"]
    files = [f for m in members for f in m]
    print("L2 sensitivity on HPCC (C++ engine): %s" % p["IN_FILE"])
    print("  Image      : %s:%s" % (cfg["host"], cfg["sif"]))
    print("  Remote run : %s:%s" % (cfg["host"], base))
    print("  Set        : %s.00 .. .%02d (%d .dta + .pds files copied)" % (prefix, len(members) - 1, len(files)))
    if not hpcc_ready(cfg):
        return 1
    ssh(cfg, "mkdir -p %s %s" % (shlex.quote(base), shlex.quote(os.path.dirname(remote_in))))
    rsync(cfg, ["-aLR"] + ["/." + f for f in files] + ["%s:%s/" % (cfg["host"], mirror)])
    rsync(cfg, ["-a", os.path.join(HERE, "run_l2.py"), os.path.join(HERE, "l2_dta.py"), "%s:%s/" % (cfg["host"], base)])
    tmp = os.path.join(tempfile.mkdtemp(prefix="active_hpcc_"), name + ".in")
    hpcc_text = l2_remote_in(p, cfg, mirror, set_dir, out)
    with open(tmp, "w") as f:
        f.write(hpcc_text)
    rsync(cfg, ["-a", tmp, "%s:%s" % (cfg["host"], remote_in)])
    os.remove(tmp)
    run = "cd %s && python3 run_l2.py %s%s" % (shlex.quote(base), shlex.quote(remote_in), " --dry-run" if a.dry_run else "")
    print("Running on %s via %s...\n" % (cfg["dev_node"], cfg["host"]), flush=True)
    started, t0 = memory.now(), time.time()
    r = ssh(cfg, on_dev(cfg, run), check=False)
    env = {"where": "hpcc", "host": cfg["host"], "dev_node": cfg["dev_node"], "engine": "container",
           "image": cfg["sif"], "image_sha256": cfg.get("sif_sha256")}
    env.update(remote_run(base, "run_l2.py", remote_in))
    p["SET_DIR_ABS"] = set_dir
    if r.returncode != 0:
        print("ERROR: L2 on HPCC exited with code %d (output above)" % r.returncode)
        if not a.dry_run:
            rec = run_l2.record_in_memory(p, prefix, members, "container", cfg["sif"], out, "failed", started,
                                          round(time.time() - t0, 3), [], env=env)
            push_worklog(cfg, p["IN_FILE"], rec, hpcc_text, "l2-dta", "failed", out, ["hpcc_epump.py", "run", a.input])
        return r.returncode
    if a.dry_run:
        return 0
    os.makedirs(out, exist_ok=True)
    rsync(cfg, ["-a", "%s:%s/" % (cfg["host"], mirror + out), out + "/"])
    print("\nResults copied to %s" % out)
    rows = run_l2.summarize_rows(out)
    if p["PLOT"].upper() == "Y":
        for fig in run_l2.plot(out, int(p["TOP"]), p["FORMATS"], p["INTERACTIVE"].upper() == "Y", p["X_SCALE"],
                               p["X_SPLIT"], p["LATEX"].upper() == "Y"):
            print("  figure: %s" % fig)
    rec = run_l2.record_in_memory(p, prefix, members, "container", cfg["sif"], out, "ok", started,
                                  round(time.time() - t0, 3), rows, env=env)
    push_worklog(cfg, p["IN_FILE"], rec, hpcc_text, "l2-dta", "ok", out, ["hpcc_epump.py", "run", a.input])
    return 0


def is_optimize_input(path):
    """An eigenvector optimization input (run_optimize_C.py) has OBSERVABLE lines; an update does not."""
    try:
        with open(path) as f:
            return any(l.split("#")[0].strip().upper().startswith("OBSERVABLE") for l in f)
    except OSError:
        return False


def optimize_remote_in(p, cfg, mirror):
    """run_optimize_C .in for HPCC: SIF -> HPCC image, paths -> their mirrored absolute paths."""
    out = ["# Copied by hpcc_epump.py from %s (paths mirrored under %s)" % (p["IN_FILE"], mirror),
           "SIF = %s" % cfg["sif"], "OUTPUT_DIR = %s" % (mirror + opt.resolve(p["IN_DIR"], p["OUTPUT_DIR"])),
           "N_EV_PAIRS = %d" % p["N_EV_PAIRS"], "PDF_IN = %s" % (mirror + p["PDF_IN"]),
           "PDF_OUT_NAME = %s" % p["PDF_OUT_NAME"]]
    out += ["OBSERVABLE = %s %d" % (mirror + d["path"], d["n_obs"]) for d in p["OBSERVABLES"]]
    out += ["SLURM = %s" % p["SLURM"], "CPUS = %s" % p["CPUS"], "MEM = %s" % p["MEM"], "TIME = %s" % p["TIME"]]
    return "\n".join(out) + "\n"


def optimize_env(cfg, base, remote_in):
    return dict({"where": "hpcc", "host": cfg["host"], "dev_node": cfg["dev_node"], "runtime": "apptainer",
                 "image": cfg["sif"], "image_sha256": cfg.get("sif_sha256")},
                **remote_run(base, "run_optimize_C.py", remote_in))


def cmd_run_optimize(a, cfg):
    try:
        p = opt.read_input(a.input)
        p["SIF"] = cfg["sif"]                       # validated here against the local files, image on HPCC
        errors = [e for e in opt.validate(p) if not e.startswith("container image")]
    except opt.InputError as e:
        die(str(e))
    if errors:
        die("the optimization cannot run:\n  - " + "\n  - ".join(errors))
    out = opt.resolve(p["IN_DIR"], p["OUTPUT_DIR"])
    check_output_dir(p["IN_FILE"], out)
    name, base, mirror = remote_layout(cfg, p["IN_FILE"])
    remote_in = mirror + p["IN_FILE"]
    files = [d["path"] + ".theory" for d in p["OBSERVABLES"]]
    files += [p["PDF_IN"] + ".%02d.pds" % k for k in range(2 * p["N_EV_PAIRS"] + 1)]
    print("ePump eigenvector optimization on HPCC: %s" % p["IN_FILE"])
    print("  Image      : %s:%s" % (cfg["host"], cfg["sif"]))
    print("  Remote run : %s:%s" % (cfg["host"], base))
    print("  Inputs     : %d observable file(s) and %d .pds members copied" % (len(p["OBSERVABLES"]), len(files) - len(p["OBSERVABLES"])))
    if not hpcc_ready(cfg):
        return 1
    ssh(cfg, "mkdir -p %s %s" % (shlex.quote(base), shlex.quote(os.path.dirname(remote_in))))
    rsync(cfg, ["-aLR"] + ["/." + f for f in files] + ["%s:%s/" % (cfg["host"], mirror)])
    rsync(cfg, ["-a", os.path.join(HERE, "run_optimize_C.py"), "%s:%s/" % (cfg["host"], base)])
    tmp = os.path.join(tempfile.mkdtemp(prefix="active_hpcc_"), name + ".in")
    hpcc_text = optimize_remote_in(p, cfg, mirror)
    with open(tmp, "w") as f:
        f.write(hpcc_text)
    rsync(cfg, ["-a", tmp, "%s:%s" % (cfg["host"], remote_in)])
    os.remove(tmp)
    run = "cd %s && python3 run_optimize_C.py %s%s" % (shlex.quote(base), shlex.quote(remote_in),
                                                        " --dry-run" if a.dry_run else "")
    print("Running on %s via %s...\n" % (cfg["dev_node"], cfg["host"]), flush=True)
    started, t0 = memory.now(), time.time()
    r = ssh(cfg, on_dev(cfg, run), check=False)
    command = ["hpcc_epump.py", "run", memory.rel(p["IN_FILE"])]
    if r.returncode != 0:
        print("ERROR: the optimization on HPCC exited with code %d (output above)" % r.returncode)
        if not a.dry_run:
            rec = opt.record_in_memory(p, out, "failed", optimize_env(cfg, base, remote_in), started, round(time.time() - t0, 3), command)
            push_worklog(cfg, p["IN_FILE"], rec, hpcc_text, "epump-optimize", "failed", out, command)
        return r.returncode
    if a.dry_run or p["SLURM"]:
        if p["SLURM"] and not a.dry_run:
            print("\nWhen the job ends:  python src/epump/hpcc_epump.py fetch %s" % a.input)
        return 0
    os.makedirs(out, exist_ok=True)
    rsync(cfg, ["-a", "--exclude", "inputs/", "%s:%s/" % (cfg["host"], mirror + out), out + "/"])
    print("\nResults copied to %s" % out)
    rec = opt.record_in_memory(p, out, "ok", optimize_env(cfg, base, remote_in), started, round(time.time() - t0, 3), command)
    push_worklog(cfg, p["IN_FILE"], rec, hpcc_text, "epump-optimize", "ok", out, command)
    return 0


def cmd_fetch_optimize(a, cfg):
    p = opt.read_input(a.input)
    name, base, mirror = remote_layout(cfg, p["IN_FILE"])
    if not session_ok(cfg):
        print(login_hint(cfg))
        return 1
    cfg = for_fetch(cfg, base)
    name, base, mirror = remote_layout(cfg, p["IN_FILE"])
    remote_in = mirror + p["IN_FILE"]
    out = opt.resolve(p["IN_DIR"], p["OUTPUT_DIR"])
    os.makedirs(out, exist_ok=True)
    rsync(cfg, ["-a", "--exclude", "inputs/", "%s:%s/" % (cfg["host"], mirror + out), out + "/"])
    if not os.path.isfile(os.path.join(out, opt.TABLES[0])):
        print("No results yet in %s:%s (job still running? check squeue -u $USER on HPCC)" % (cfg["host"], mirror + out))
        return 1
    rc = opt.summarize(out, p)
    command = ["hpcc_epump.py", "fetch", memory.rel(p["IN_FILE"])]
    rec = opt.record_in_memory(p, out, "ok" if rc == 0 else "failed", optimize_env(cfg, base, remote_in), None, None, command)
    push_worklog(cfg, p["IN_FILE"], rec, optimize_remote_in(p, cfg, mirror), "epump-optimize",
                 "ok" if rc == 0 else "failed", out, command)
    return rc


# --------------------------------------------------------------------------- run folders (templates)

def folder_remote(cfg, folder):
    """Remote run folder <workdir>/<project>-<id8>/<folder name>; the runner and the checker sit one level up."""
    parent = "%s/%s" % (cfg["workdir"].rstrip("/"), project_label(folder))
    return "%s/%s" % (parent, os.path.basename(folder.rstrip("/"))), parent


def folder_env(cfg, base, dry_run=False):
    """HPCC environment record and the exact command run in the remote folder (EPUMP_SIF for ePump templates)."""
    examples = os.path.join(os.path.dirname(os.path.dirname(cfg["sif"])), "Examples", "example_ePump")
    command = "EPUMP_SIF=%s EPUMP_EXAMPLES=%s python3 ../run_container.py run.in%s" % (
        shlex.quote(cfg["sif"]), shlex.quote(examples), " --dry-run" if dry_run else "")
    env = {"where": "hpcc", "host": cfg["host"], "dev_node": cfg["dev_node"], "runtime": "apptainer",
           "remote_dir": base, "remote_command": command}
    return env, command


def folder_image(folder, cfg, env):
    """Image and SHA-256 from the manifest the runner wrote on HPCC (copied back)."""
    try:
        with open(os.path.join(folder, "manifest.json")) as f:
            m = json.load(f)
        env.update(image=m.get("image"), image_sha256=m.get("image_sha256"))
    except (OSError, ValueError):
        env.update(image=cfg.get("sif"))
    return env


def folder_record(cfg, folder, status, env, started, seconds, command):
    import runfolder
    rec = runfolder.record(folder, status, folder_image(folder, cfg, env), started, seconds, command)
    with open(os.path.join(folder, "run.in")) as f:
        card_text = f.read()
    push_worklog(cfg, folder, rec, card_text, runfolder.KINDS.get(runfolder.rc.read_card(
        os.path.join(folder, "run.in"))["PROGRAM"], "container-run"), status, folder, command)


def cmd_run_folder(a, cfg):
    """A run folder made from a template: check here, copy it, run run_container.py there, copy it back."""
    import runfolder
    folder = os.path.abspath(a.input)
    try:
        card = runfolder.rc.read_card(os.path.join(folder, "run.in"))
    except runfolder.rc.CardError as e:
        die(str(e))
    print("Run folder %s (%s) on HPCC" % (folder, card["PROGRAM"]))
    if runfolder.report(folder, "folder"):          # files outside the folder are checked on HPCC
        return 1
    base, parent = folder_remote(cfg, folder)
    env, command = folder_env(cfg, base, a.dry_run)
    print("  Remote run : %s:%s" % (cfg["host"], base))
    if not hpcc_ready(cfg):
        return 1
    ssh(cfg, "mkdir -p %s" % shlex.quote(base))
    rsync(cfg, ["-a", folder + "/", "%s:%s/" % (cfg["host"], base)])
    rsync(cfg, ["-a", os.path.join(SRC, "container", "run_container.py"),
                os.path.join(SRC, "container", "check_runfolder.py"), "%s:%s/" % (cfg["host"], parent)])
    print("Running on %s via %s...\n" % (cfg["dev_node"], cfg["host"]), flush=True)
    started, t0 = memory.now(), time.time()
    r = ssh(cfg, on_dev(cfg, "cd %s && %s" % (shlex.quote(base), command)), check=False)
    rsync(cfg, ["-a", "%s:%s/" % (cfg["host"], base), folder + "/"])
    cmd = ["hpcc_epump.py", "run", memory.rel(folder)]
    if a.dry_run:
        return r.returncode
    if r.returncode != 0:
        print("ERROR: the run on HPCC exited with code %d (output above; run.log in %s)" % (r.returncode, folder))
        if os.path.isfile(os.path.join(folder, "manifest.json")):   # it ran (the checks passed)
            folder_record(cfg, folder, "failed", env, started, round(time.time() - t0, 3), cmd)
        return r.returncode
    if card["SLURM"]:
        print("\nWhen the job ends:  active-hpcc fetch %s" % a.input)
        return 0
    print("\nResults copied to %s" % folder)
    folder_record(cfg, folder, "ok", env, started, round(time.time() - t0, 3), cmd)
    return 0


def results_made(folder):
    """Files of a fetched run folder that are not among its inputs (manifest.json)."""
    import runfolder
    with open(os.path.join(folder, "manifest.json")) as f:
        inputs = json.load(f).get("inputs", {})
    return [n for n in runfolder.rc.folder_files(folder) if n not in inputs]


def cmd_fetch_folder(a, cfg):
    """Copy back a run folder whose SLURM job has ended, and record it."""
    import runfolder
    folder = os.path.abspath(a.input)
    base, _ = folder_remote(cfg, folder)
    if not session_ok(cfg):
        print(login_hint(cfg))
        return 1
    cfg = for_fetch(cfg, base)
    base, _ = folder_remote(cfg, folder)
    job = ssh(cfg, "cat %s/slurm_job.txt 2>/dev/null" % shlex.quote(base), check=False, capture=True).stdout.strip()
    if job and ssh(cfg, "squeue -h -j %s 2>/dev/null" % shlex.quote(job), check=False, capture=True).stdout.strip():
        print("Job %s is still in the queue or running (squeue -j %s on HPCC); nothing copied." % (job, job))
        return 1
    rsync(cfg, ["-a", "%s:%s/" % (cfg["host"], base), folder + "/"])
    card = runfolder.rc.read_card(os.path.join(folder, "run.in"))
    made = results_made(folder)
    if not made:
        print("No results in %s:%s (see run_%s.out there)" % (cfg["host"], base, job or "<job>"))
        return 1
    print("Results of %s copied to %s" % (card["PROGRAM"], folder))
    env, _ = folder_env(cfg, base)
    env["slurm_job"] = job or None
    folder_record(cfg, folder, "ok", env, None, None, ["hpcc_epump.py", "fetch", memory.rel(folder)])
    if job:
        try:
            import runtimes
            row = runtimes.record_folder(cfg, folder, job)
            if row:
                print("[runtimes] job %s: %s h (%s CPUs, %s); active-runtimes show"
                      % (job, runtimes.hours(row.get("elapsed_s")), row.get("cpus"), row.get("state")))
        except Exception as e:  # noqa: BLE001
            print("[runtimes] not recorded: %s" % e)
    return 0


def cmd_run(a):
    cfg = load_config()
    if os.path.isdir(a.input):
        return cmd_run_folder(a, cfg)
    if is_l2_input(a.input):
        return cmd_run_l2(a, cfg)
    if is_optimize_input(a.input):
        return cmd_run_optimize(a, cfg)
    try:
        p = drv.read_input(a.input)
        files = local_inputs(p)
    except drv.InputError as e:
        die(str(e))
    check_output_dir(p["IN_FILE"], drv.resolve(p["IN_DIR"], p["OUTPUT_DIR"]))
    name, base, mirror = remote_layout(cfg, p["IN_FILE"])
    remote_in = mirror + p["IN_FILE"]
    print("ePump on HPCC: %s" % p["IN_FILE"])
    print("  Image      : %s:%s" % (cfg["host"], cfg["sif"]))
    print("  Remote run : %s:%s" % (cfg["host"], base))
    print("  Inputs     : %d file(s)/folder(s) copied" % len(files))
    if not hpcc_ready(cfg):
        return 1

    ssh(cfg, "mkdir -p %s" % shlex.quote(base))
    # inputs, mirrored by absolute path (rsync -R keeps the path below '/./')
    rsync(cfg, ["-aLR"] + ["/." + f for f in files] + ["%s:%s/" % (cfg["host"], mirror)])
    rsync(cfg, ["-a", os.path.join(HERE, "run_epump_C.py"), "%s:%s/" % (cfg["host"], base)])
    tmp = os.path.join(tempfile.mkdtemp(prefix="active_hpcc_"), name + ".in")
    hpcc_text = remote_in_text(p, cfg, mirror)
    with open(tmp, "w") as f:
        f.write(hpcc_text)
    ssh(cfg, "mkdir -p %s" % shlex.quote(os.path.dirname(remote_in)))
    rsync(cfg, ["-a", tmp, "%s:%s" % (cfg["host"], remote_in)])
    os.remove(tmp)

    run = "cd %s && python3 run_epump_C.py %s%s" % (shlex.quote(base), shlex.quote(remote_in),
                                                     " --dry-run" if a.dry_run else "")
    print("Running on %s via %s...\n" % (cfg["dev_node"], cfg["host"]), flush=True)
    started, t0 = memory.now(), time.time()
    r = ssh(cfg, on_dev(cfg, run), check=False)
    if r.returncode != 0:
        print("ERROR: ePump on HPCC exited with code %d (output above)" % r.returncode)
        if not a.dry_run:
            out = drv.resolve(p["IN_DIR"], p["OUTPUT_DIR"])
            rec = remember(cfg, p, out, "failed", started, round(time.time() - t0, 3),
                           remote=remote_run(base, "run_epump_C.py", remote_in))
            push_worklog(cfg, p["IN_FILE"], rec, hpcc_text, "epump-run", "failed", out, ["hpcc_epump.py", "run", a.input])
        return r.returncode
    if a.dry_run or p["SLURM"]:
        if p["SLURM"] and not a.dry_run:
            print("\nWhen the job ends:  python src/epump/hpcc_epump.py fetch %s" % a.input)
        return 0
    out = fetch(cfg, p, mirror)
    print("\nResults copied to %s" % out)
    rec = remember(cfg, p, out, "ok", started, round(time.time() - t0, 3), remote=remote_run(base, "run_epump_C.py", remote_in))
    push_worklog(cfg, p["IN_FILE"], rec, hpcc_text, "epump-run", "ok", out, ["hpcc_epump.py", "run", a.input])
    return 0


def cmd_fetch(a):
    cfg = load_config()
    if os.path.isdir(a.input):
        return cmd_fetch_folder(a, cfg)
    if is_optimize_input(a.input):
        return cmd_fetch_optimize(a, cfg)
    p = drv.read_input(a.input)
    name, base, mirror = remote_layout(cfg, p["IN_FILE"])
    if not session_ok(cfg):
        print(login_hint(cfg))
        return 1
    cfg = for_fetch(cfg, base)
    name, base, mirror = remote_layout(cfg, p["IN_FILE"])
    out = fetch(cfg, p, mirror)
    chi2 = os.path.join(out, "epump_chi2.tsv")
    if not os.path.isfile(chi2):
        print("No results yet in %s:%s (job still running? check squeue -u $USER on HPCC)"
              % (cfg["host"], mirror + out))
        return 1
    rc = drv.summarize(out, os.path.isfile(os.path.join(out, "epump_alphas.tsv")))
    logs = sorted(n for n in os.listdir(out) if n.startswith("run_epump_") and n.endswith(".out"))
    job = logs[-1][len("run_epump_"):-len(".out")] if logs else None
    rec = remember(cfg, p, out, "ok" if rc == 0 else "failed", None, None, slurm_job=job,
                   remote=remote_run(base, "run_epump_C.py", mirror + p["IN_FILE"]))
    push_worklog(cfg, p["IN_FILE"], rec, remote_in_text(p, cfg, mirror), "epump-run", "ok" if rc == 0 else "failed", out,
                 ["hpcc_epump.py", "fetch", a.input])
    return rc


def main():
    ap = argparse.ArgumentParser(description="Run ePump on MSU HPCC with the image stored there.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("connect", help="check SSH and locate the ePump image on HPCC")
    c.add_argument("--folder", required=True, help="HPCC folder with the image, e.g. /mnt/research/CT25NLO/ePump_v2.0")
    c.add_argument("--sif", help="image file, if the folder has several")
    c.add_argument("--host", help="default hpcc.msu.edu")
    c.add_argument("--dev-node", dest="dev_node", help="default dev-amd20")
    c.add_argument("--workdir", help="where runs go on HPCC, default ~/active_runs")
    r = sub.add_parser("run", help="run an analysis .in, or a run folder made from a template, on HPCC")
    r.add_argument("input")
    r.add_argument("--dry-run", action="store_true")
    f = sub.add_parser("fetch", help="copy results of a finished SLURM run")
    f.add_argument("input")
    sub.add_parser("status", help="show the saved HPCC settings and the SSH session")
    a = ap.parse_args()
    return {"connect": cmd_connect, "run": cmd_run, "fetch": cmd_fetch, "status": cmd_status}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
