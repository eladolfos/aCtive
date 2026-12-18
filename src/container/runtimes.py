#!/usr/bin/env python3
"""
How long container runs took on MSU HPCC: a small database of SLURM jobs, and their averages.

    active-runtimes show [--program PROGRAM]      every recorded run and the averages per program
    active-runtimes collect [FOLDER ...]          record the run folders' jobs (default: every run folder here)

Each row is one SLURM job of a run folder (run.in + slurm_job.txt). The time is SLURM's own (`sacct`: Elapsed,
CPUs, memory, time limit, state), and the details come from the folder's files, without computing anything:
  - PDFFit_Minuit2   passes of the fit (its "Initial Chi2 ... Final Chi2" lines) and free parameters;
  - PDFEVSet         Hessian iterations (the last "iter K dmeas" line), members (.dat files), free parameters;
  - other programs   the time only.
`active-hpcc fetch <folder>` records its job by itself. The rows are kept in $ACTIVE_HOME/runtimes.tsv (one row per
job, sorted by job), and `show` adds the group's reference runs of src/runtimesDB/hpcc_runtimes.tsv.

The averages use only the jobs that ended by themselves: a job stopped at its time limit (TIMEOUT) or cancelled
is listed but not averaged. SLURM marks every DragonWell job FAILED (exit code 1:0) even when it finished:
DragonWell's programs end with `return 1`, so 1:0 counts as finished. Standard library only.
"""
import argparse
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(SRC, "core"), os.path.join(SRC, "epump")]
import check_runfolder as chk  # noqa: E402
import run_container as rc  # noqa: E402
import check_runfolder as chk  # noqa: E402

REFERENCE = os.path.join(SRC, "runtimesDB", "hpcc_runtimes.tsv")
COLUMNS = ["job", "program", "run", "cpus", "mem", "timelimit_s", "elapsed_s", "state", "exit_code", "end",
           "free_params", "passes", "hessian_iterations", "members", "mc", "source"]
DRAGONWELL = ("PDFFit_Minuit2", "PDFEVSet", "PDFChi2Scan", "PDFEVSetOnlydta")
SAFETY = 1.5          # suggested time limit: this times the longest finished run


def store_path():
    home = os.environ.get("ACTIVE_HOME") or os.path.join(os.path.expanduser("~"), ".active")
    return os.path.join(home, "runtimes.tsv")


def seconds(text):
    """SLURM durations: [D-]HH:MM:SS, MM:SS, or 'UNLIMITED'/'' (None)."""
    text = (text or "").strip()
    m = re.match(r"^(?:(\d+)-)?(?:(\d+):)?(\d+):(\d+)$", text)
    if not m:
        return None
    d, h, mi, s = (int(x) if x else 0 for x in m.groups())
    return ((d * 24 + h) * 60 + mi) * 60 + s


def hours(s):
    return "%.2f" % (s / 3600.0) if s is not None else "-"


def finished(row):
    """The job ended by itself (DragonWell's normal end is exit code 1)."""
    st = row.get("state", "")
    if st == "COMPLETED":
        return True
    if st != "FAILED" or row.get("exit_code") != "1:0":
        return False
    prog = row.get("program")
    return prog in DRAGONWELL or 1 in (chk.program_catalog().get(prog, {}).get("exit_ok") or [])


# --------------------------------------------------------------------------- the details of a run folder

def details(folder):
    """{"program", "run", "free_params", "passes", "hessian_iterations", "members", "mc"} from the folder's files."""
    card = rc.read_card(os.path.join(folder, rc.CARD))
    prog = card.get("PROGRAM", "")
    out = {"program": prog, "run": os.path.basename(os.path.abspath(folder))}
    text = ""
    for n in sorted(os.listdir(folder)):
        if re.match(r"^run_\d+\.out$", n):
            with open(os.path.join(folder, n), errors="replace") as f:
                text += f.read()
    par = os.path.join(folder, "ForIterate.yml")
    if prog in ("PDFFit_Minuit2", "PDFEVSet") and os.path.isfile(par):
        import dragonwell_errorset as des
        out["free_params"] = len(des.free_parameters(par))
    if prog == "PDFFit_Minuit2" and text:                 # no log copied back yet: unknown, not 0
        out["passes"] = len(re.findall(r"Initial Chi2 = \S+ Final Chi2 = \S+ Delta Chi2 = \S+", text))
    if prog == "PDFEVSet":
        it = re.findall(r"INFO\| iter (\d+) dmeas = \S+", text)
        out["hessian_iterations"] = int(it[-1]) if it else None
        out["members"] = len([n for n in os.listdir(folder) if re.match(r"^newpdf_\d{4}\.dat$", n)])
    cfg = os.path.join(folder, "Config.yml")
    if prog in DRAGONWELL and os.path.isfile(cfg):
        mc = ((chk.yaml_subset(cfg) or {}).get("QCDParameter") or {}).get("mc")
        out["mc"] = mc
    return out


def sacct_rows(text):
    """{job: {...}} from `sacct -X -P -o JobID,State,ExitCode,Elapsed,NCPUS,ReqMem,Timelimit,End`."""
    out = {}
    for line in text.splitlines():
        f = line.strip().split("|")
        if len(f) != 8 or not f[0].isdigit():
            continue
        out[f[0]] = {"job": f[0], "state": f[1].split()[0], "exit_code": f[2], "elapsed_s": seconds(f[3]),
                     "cpus": f[4], "mem": f[5], "timelimit_s": seconds(f[6]), "end": f[7]}
    return out


SACCT = "sacct -X -P -n -o JobID,State,ExitCode,Elapsed,NCPUS,ReqMem,Timelimit,End -j %s"


# --------------------------------------------------------------------------- the database

def read(path):
    if not os.path.isfile(path):
        return {}
    rows = {}
    with open(path) as f:
        head = f.readline().rstrip("\n").split("\t")
        for line in f:
            v = line.rstrip("\n").split("\t")
            row = {k: (x if x != "-" else None) for k, x in zip(head, v)}
            for k in ("timelimit_s", "elapsed_s", "free_params", "passes", "hessian_iterations", "members"):
                row[k] = int(row[k]) if row.get(k) not in (None, "") else None
            rows[row["job"]] = row
    return rows


def write(path, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write("\t".join(COLUMNS) + "\n")
        for job in sorted(rows, key=lambda j: int(j)):
            r = rows[job]
            f.write("\t".join("-" if r.get(k) in (None, "") else str(r[k]) for k in COLUMNS) + "\n")


def add(rows_in, path=None):
    """Add or replace rows (by job) in the user's database. Returns the database."""
    path = path or store_path()
    rows = read(path)
    for r in rows_in:
        rows[r["job"]] = dict(r, source=r.get("source") or "local")
    write(path, rows)
    return rows


def all_rows():
    rows = read(REFERENCE)
    for r in rows.values():
        r["source"] = "reference"
    rows.update(read(store_path()))
    return rows


def record_folder(cfg, folder, job):
    """After `active-hpcc fetch`: record the folder's job (never fails the fetch). Returns the row or None."""
    try:
        import hpcc_epump as hp
        r = hp.ssh(cfg, SACCT % job, check=False, capture=True)
        row = sacct_rows(r.stdout or "").get(str(job))
        if not row:
            return None
        row.update(details(folder))
        add([row])
        return row
    except Exception as e:  # noqa: BLE001
        print("[runtimes] not recorded: %s" % e)
        return None


# --------------------------------------------------------------------------- averages

def summary(rows, program):
    """{"n", "mean", "min", "max", "per_pass", "per_iteration", "suggested", "free_params", "cpus"} of finished runs."""
    done = [r for r in rows.values() if r.get("program") == program and finished(r) and r.get("elapsed_s")]
    if not done:
        return None
    t = [r["elapsed_s"] for r in done]
    out = {"n": len(done), "mean": sum(t) / len(t), "min": min(t), "max": max(t),
           "free_params": sorted({r["free_params"] for r in done if r.get("free_params")}),
           "cpus": sorted({str(r["cpus"]) for r in done if r.get("cpus")}, key=int)}
    per = [r["elapsed_s"] / r["passes"] for r in done if r.get("passes")]
    out["per_pass"] = sum(per) / len(per) if per else None
    per = [r["elapsed_s"] / r["hessian_iterations"] for r in done if r.get("hessian_iterations")]
    out["per_iteration"] = sum(per) / len(per) if per else None
    out["suggested"] = int(math.ceil(SAFETY * out["max"] / 3600.0)) * 3600
    return out


def hms(s):
    s = int(s)
    return "%02d:%02d:%02d" % (s // 3600, s % 3600 // 60, s % 60)


def summary_line(program, timelimit=None, rows=None):
    """One line for the review before sending, or None when no run of the program is recorded."""
    s = summary(rows if rows is not None else all_rows(), program)
    if not s:
        return None
    line = ("Earlier runs of %s on HPCC: %d finished, mean %s h (min %s, max %s h; %s CPUs%s)"
            % (program, s["n"], hours(s["mean"]), hours(s["min"]), hours(s["max"]), ", ".join(s["cpus"]) or "?",
               "; %s free parameters" % ", ".join(map(str, s["free_params"])) if s["free_params"] else ""))
    if s["per_pass"]:
        line += "; %s h per fit pass" % hours(s["per_pass"])
    if s["per_iteration"]:
        line += "; %s h per Hessian iteration (whole job / iterations)" % hours(s["per_iteration"])
    line += ". Suggested TIME at least %s (%.1f x the longest)" % (hms(s["suggested"]), SAFETY)
    tl = seconds(timelimit) if timelimit else None
    if tl is not None and tl < s["max"]:
        line += ". WARNING: TIME %s is shorter than the longest earlier run" % timelimit
    return line


def show(program=None):
    rows = all_rows()
    keep = [r for r in rows.values() if not program or r.get("program") == program]
    if not keep:
        return ["No run recorded%s. `active-hpcc fetch <folder>` records each job, or `active-runtimes collect`."
                % (" of " + program if program else "")]
    lines = ["job\tprogram\trun\tcpus\telapsed_h\ttime_limit_h\tstate\tfinished\tfree_params\tpasses\thessian_iter\tmembers\tmc\tsource"]
    for r in sorted(keep, key=lambda r: (r.get("program") or "", int(r["job"]))):
        lines.append("\t".join(str(x) if x not in (None, "") else "-" for x in (
            r["job"], r.get("program"), r.get("run"), r.get("cpus"), hours(r.get("elapsed_s")), hours(r.get("timelimit_s")),
            r.get("state"), "yes" if finished(r) else "no", r.get("free_params"), r.get("passes"),
            r.get("hessian_iterations"), r.get("members"), r.get("mc"), r.get("source"))))
    lines.append("")
    for p in sorted({r.get("program") for r in keep if r.get("program")}):
        line = summary_line(p, rows=rows)
        lines.append(line or "%s: no finished run yet" % p)
    return lines


def run_folders(paths):
    out = []
    for p in paths:
        for root, dirs, files in os.walk(p):
            dirs[:] = sorted(d for d in dirs if not d.startswith("."))
            if rc.CARD in files and "slurm_job.txt" in files:
                out.append(root)
    return out


def collect(paths):
    import hpcc_epump as hp
    folders = run_folders(paths or ["."])
    jobs = {}
    for f in folders:
        with open(os.path.join(f, "slurm_job.txt")) as fh:
            j = fh.read().strip()
        if j.isdigit():
            jobs[j] = f
    if not jobs:
        return ["No run folder with a SLURM job (slurm_job.txt) under %s" % ", ".join(paths or ["."])]
    cfg = hp.load_config()
    if not hp.session_ok(cfg):
        return [hp.login_hint(cfg)]
    acct = sacct_rows(hp.ssh(cfg, SACCT % ",".join(sorted(jobs, key=int)), check=False, capture=True).stdout or "")
    rows, lines = [], []
    for j, f in sorted(jobs.items(), key=lambda kv: int(kv[0])):
        if j not in acct:
            lines.append("job %s (%s): not in sacct" % (j, f))
            continue
        row = dict(acct[j], **details(f))
        rows.append(row)
        lines.append("job %s %s %s: %s h, %s" % (j, row["program"], row["run"], hours(row["elapsed_s"]), row["state"]))
    add(rows)
    lines.append("Recorded in %s" % store_path())
    return lines


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("show")
    s.add_argument("--program")
    c = sub.add_parser("collect")
    c.add_argument("folders", nargs="*")
    a = ap.parse_args(argv)
    print("\n".join(show(a.program) if a.cmd == "show" else collect(a.folders)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
