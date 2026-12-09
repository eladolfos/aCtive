"""Work log: one readable folder per execution, in the project (<project>/active_worklog/) and, for runs on
MSU HPCC, also in the user's HPCC home (~/active_worklog/<project>/, written by hpcc_epump.py).

    active_worklog/
      index.tsv                                    one line per execution
      2026-12-07_174338_epump-optimize_opt/
        runcard/<the .in or configuration as written>
        runcard_hpcc.in                            the .in that ran on HPCC (HPCC runs)
        command.txt                                what ran, where, with which image, status, times,
                                                   and how to run it again by hand (here and on HPCC)
        record.json                                the full memory record (inputs and outputs with checksums)
        run.log                                    the log of the run (and its console output when recorded)
        manifest.json                              the driver's manifest, when it wrote one
        results/                                   small text results: tables (.tsv), figure data (.data.json)

Called by memory.record_run for every recorded execution (a repeated execution with identical results is
logged too, pointing to the existing record). Heavy files (.pds, .root, figures) stay in the run's output
folder. Standard library only; a failure here never changes a result (record_run catches it).
"""
import json
import os
import re
import shlex
import shutil

FOLDER = "active_worklog"
INDEX = "index.tsv"
INDEX_HEADER = "created\trun_id\tkind\tanalysis\tstatus\twhere\tproject\tfolder\n"
RUNCARD_ROLES = ("analysis_in", "optimize_in", "input", "runcard")
RESULT_EXT = (".tsv", ".csv", ".json", ".txt", ".dat")
MAX_COPY = 2 * 1024 * 1024        # bytes: larger runcards or results are listed in record.json, not copied


def folder_name(rec):
    """2026-12-07_174338_<kind>_<analysis>: sorts by time; readable."""
    t = (rec.get("created") or "").replace("-", "").replace(":", "")
    stamp = "%s-%s-%s_%s" % (t[0:4], t[4:6], t[6:8], t[9:15]) if len(t) >= 15 else "run"
    parts = [stamp, rec.get("kind") or "run"] + ([rec["analysis"]] if rec.get("analysis") else [])
    return re.sub(r"[^A-Za-z0-9_.+-]", "_", "_".join(parts))


def _abs(path, base):
    return path if os.path.isabs(path) else os.path.join(base, path)


def _copy(src, dst):
    if os.path.isfile(src) and os.path.getsize(src) <= MAX_COPY:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)
        return True
    return False


# aCtive command -> its driver (bin/active-* runs src/<driver> <same arguments>); drivers recorded by name
COMMANDS = {"active-epump": "src/epump/run_epump_C.py", "active-optimize": "src/epump/run_optimize_C.py",
            "active-l2": "src/epump/run_l2.py", "active-hpcc": "src/epump/hpcc_epump.py",
            "active-plot": "src/plot/run_plot.py", "active-pdf-corr": "src/plot/run_pdf_correlation.py",
            "active-epump-plot": "src/epump/run_epump_plot.py", "active-replot": "src/plot/replot.py",
            "active-run": "src/container/runfolder.py"}
DRIVERS = {os.path.basename(v): k for k, v in COMMANDS.items()}


def rerun_text(rec, base=None):
    """How to repeat this execution by hand: the aCtive command, the same driver without aCtive, and for
    HPCC runs the folder and command on the development node. Empty when the command is unknown."""
    cmd = list(rec.get("command") or [])
    if not cmd:
        return []
    name = os.path.basename(cmd[0])
    active = [DRIVERS.get(name, name)] + cmd[1:]
    driver = COMMANDS.get(active[0])
    q = lambda c: " ".join(shlex.quote(x) for x in c)
    cwd = rec.get("cwd")
    where = (_abs(cwd, base) if base else cwd) if cwd else (base or "the project folder")
    lines = ["", "to run it again", "  here, from the folder it ran in:", "    cd %s" % shlex.quote(os.path.normpath(where)),
             "    %s" % q(active)]
    if driver:
        lines += ["  the same without the agent (the driver reads the same input; plots need the cteq-active Python):",
                  "    python3 <aCtive folder>/%s %s" % (driver, q(active[1:]))]
    env = rec.get("environment") or {}
    if env.get("where") == "hpcc" and env.get("remote_dir") and env.get("remote_command"):
        lines += ["  on HPCC, where the driver and its input were copied (runcard_hpcc.in is that input):",
                  "    ssh %s" % env.get("host", "hpcc.msu.edu"), "    ssh %s" % env.get("dev_node", "dev-amd20"),
                  "    cd %s" % shlex.quote(env["remote_dir"]), "    %s" % env["remote_command"]]
    cards = [f["path"] for f in rec.get("inputs", []) if f.get("role") in RUNCARD_ROLES]
    if any(f.get("role") == "runcard" for f in rec.get("inputs", [])):
        lines += ["  runcard/ keeps the run card and the program's input files as they were; to repeat that version,",
                  "  copy the run folder to a new name (one folder is one run) and run it the same way."]
    elif cards:
        lines += ["  runcard/ keeps the input as it was then; to repeat that version, copy it beside %s"
                  % ", ".join(cards), "  under a new name (its relative paths start from its own folder) and run that."]
    return lines


def command_text(rec, base=None):
    env = rec.get("environment") or {}
    lines = ["run id      : %s%s" % (rec.get("id"), "  (memory record of identical results: this execution repeated it)"
                                       if rec.get("duplicate_of") else ""),
             "kind        : %s" % rec.get("kind"),
             "analysis    : %s" % (rec.get("analysis") or "-"),
             "status      : %s" % rec.get("status"),
             "started     : %s" % rec.get("created"),
             "seconds     : %s" % ("-" if rec.get("seconds") is None else rec.get("seconds")),
             "user        : %s" % rec.get("user"),
             "aCtive      : %s" % rec.get("aCtive_version"),
             "command     : %s" % " ".join(rec.get("command") or []),
             "output dir  : %s" % (rec.get("output_dir") or "-"),
             "where       : %s" % env.get("where", "-")]
    for k in sorted(env):
        if k != "where" and env[k] not in (None, ""):
            lines.append("  %-10s: %s" % (k, env[k]))
    lines.append("inputs      :")
    lines += ["  %-12s %s%s" % (f.get("role"), f.get("path"), ("  sha256 " + f["sha256"][:16]) if f.get("sha256") else "")
              for f in rec.get("inputs", [])]
    lines.append("outputs     :")
    lines += ["  %-12s %s" % (f.get("role"), f.get("path")) for f in rec.get("outputs", [])]
    lines += rerun_text(rec, base)
    return "\n".join(lines) + "\n"


def write_entry(log_root, rec, base, stdout=None, extra_files=None):
    """Write one entry under log_root (created if needed) and add it to log_root/index.tsv; returns its folder.
    base is the folder the record's relative paths start from (the project root)."""
    name = folder_name(rec)
    entry = os.path.join(log_root, name)
    if os.path.exists(entry):                      # two executions in the same second
        entry = os.path.join(log_root, "%s_%s" % (name, (rec.get("id") or "x")[-6:]))
    os.makedirs(entry)
    for f in rec.get("inputs", []):
        if f.get("role") in RUNCARD_ROLES:
            src = _abs(f["path"], base)
            _copy(src, os.path.join(entry, "runcard", os.path.basename(src)))
    with open(os.path.join(entry, "command.txt"), "w") as f:
        f.write(command_text(rec, base))
    with open(os.path.join(entry, "record.json"), "w") as f:
        json.dump(rec, f, indent=1, sort_keys=True)
        f.write("\n")
    out = _abs(rec["output_dir"], base) if rec.get("output_dir") else None
    logs = []
    if out and os.path.isdir(out):
        logs = sorted(n for n in os.listdir(out) if n.endswith(".log") and os.path.isfile(os.path.join(out, n)))
        _copy(os.path.join(out, "manifest.json"), os.path.join(entry, "manifest.json"))
    text = stdout if stdout is not None else rec.get("stdout")
    with open(os.path.join(entry, "run.log"), "w") as f:
        for n in logs:
            p = os.path.join(out, n)
            if os.path.getsize(p) <= MAX_COPY:
                with open(p, errors="replace") as g:
                    f.write("==> %s <==\n%s\n" % (n, g.read()))
            else:
                f.write("==> %s: %d bytes, not copied (see the output folder) <==\n" % (n, os.path.getsize(p)))
        if text:
            f.write("==> console <==\n%s" % text)
        if not logs and not text:
            f.write("(the run wrote no log; see command.txt and record.json)\n")
    for fe in rec.get("outputs", []):
        src = _abs(fe["path"], base)
        candidates = [src]
        if os.path.splitext(src)[1].lower() in (".png", ".pdf", ".svg", ".eps", ".jpg", ".html"):
            folder, name = os.path.split(os.path.splitext(src)[0])            # a figure: its numbers
            candidates = [os.path.join(folder, "figure_data", name + ".data.json"),
                          os.path.join(folder, name + ".data.json")]                 # (beside it before 1.6)
        for c in candidates:
            if c.lower().endswith(RESULT_EXT) and os.path.basename(c) != "manifest.json":
                _copy(c, os.path.join(entry, "results", os.path.basename(c)))
    for fname, text in (extra_files or {}).items():
        with open(os.path.join(entry, fname), "w") as f:
            f.write(text)
    append_index(log_root, rec, os.path.basename(entry))
    return entry


def index_line(rec, folder, project=None):
    env = rec.get("environment") or {}
    proj = project or (rec.get("project") or {}).get("name") or "-"
    vals = [rec.get("created"), rec.get("id"), rec.get("kind"), rec.get("analysis") or "-", rec.get("status"),
            env.get("where", "-"), proj, folder]
    return "\t".join(str(v).replace("\t", " ") for v in vals) + "\n"


def append_index(log_root, rec, folder):
    path = os.path.join(log_root, INDEX)
    new = not os.path.isfile(path)
    with open(path, "a") as f:
        if new:
            f.write(INDEX_HEADER)
        f.write(index_line(rec, folder))
