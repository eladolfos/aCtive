#!/usr/bin/env python3
"""
Run folders made from templates: aCtive's side of run_container.py.

    active-run list                                   the templates
    active-run new <template> <folder> [--set ...]    copy a template into a new run folder
    active-run check <folder> [--files all|folder|none]
    active-run run <folder> [--dry-run]               check and run here (Apptainer or Docker), then record

A template (templates/<program>/<task>/) is a complete run folder known to work: the program's own input
files and the run card run.in. TEMPLATE.md beside it says which parameters may change. `new` copies it and
can change named values:

    --set KEY=VALUE                       a key of run.in (SIF, ARGS, SLURM, CPUS, MEM, TIME, ...)
    --set Config.yml:Algorithm.LFit=10    a key of a YAML file, by its path

Lists and positional values (ePump's dataset lines, job.txt actions, DragonWell's datasets) are edited in the
files, following TEMPLATE.md; `check` verifies them. One run folder is one run: a new run is a new folder.
To run on MSU HPCC: active-hpcc run <folder>. Standard library only.
"""
import json
import os
import re
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(HERE)
AGENT_ROOT = os.path.dirname(SRC)
TEMPLATES = os.path.join(AGENT_ROOT, "templates")
sys.path[:0] = [HERE, os.path.join(SRC, "core")]
import run_container as rc  # noqa: E402
import check_runfolder as chk  # noqa: E402

ORIGIN = "template.json"
KINDS = {"RunAnalysis": "epump-run", "OptimizePDF": "epump-optimize", "L2FromDta": "l2-dta",
         "PDFFit_Minuit2": "dragonwell-fit", "PDFChi2Scan": "dragonwell-chi2scan",
         "PDFEVSet": "dragonwell-errorset", "PDFEVSetOnlydta": "dragonwell-errorset-dta"}
FROM_RUN = {"dragonwell/errorset": "active-dw-errorset new <folder> --from-fit <fit folder>",   # made from a run
            "dragonwell/errorset-dta": "active-dw-errorset dta <folder> --from-errorset <error-set folder>",
            "dragonwell/program": "active-dw-programs new <program> <folder> --args \"...\""}    # from the catalog
RUNCARD_EXT = (".in", ".yml", ".yaml", ".txt", ".json")


class UsageError(Exception):
    pass


def load_json(path):
    with open(path) as f:
        return json.load(f)


def templates():
    """Template names (epump/update, dragonwell/chi2scan, ...) with the first line of their TEMPLATE.md."""
    out = {}
    for root, dirs, files in os.walk(TEMPLATES):
        dirs.sort()
        if rc.CARD in files:
            name = os.path.relpath(root, TEMPLATES).replace(os.sep, "/")
            title = ""
            doc = os.path.join(root, "TEMPLATE.md")
            if os.path.isfile(doc):
                with open(doc) as f:
                    title = f.readline().lstrip("# ").strip()
            out[name] = title
            dirs[:] = []
    return out


def set_card(path, key, value):
    """Change (or add) KEY = VALUE in run.in, keeping the comment of that line."""
    key = key.upper()
    if key not in rc.KNOWN or key in rc.REPEATABLE:
        raise UsageError("--set %s: run.in keys that can be set are %s (BIND and ENV: edit run.in)"
                         % (key, ", ".join(sorted(rc.KNOWN - set(rc.REPEATABLE)))))
    with open(path) as f:
        lines = f.readlines()
    for i, line in enumerate(lines):
        m = re.match(r"^(\s*%s\s*=\s*)([^#\n]*?)(\s*(#.*)?)$" % key, line.rstrip("\n"), re.I)
        if m:
            lines[i] = m.group(1).rstrip() + " " + value + (("   " + m.group(4)) if m.group(4) else "") + "\n"
            break
    else:
        lines.append("%s = %s\n" % (key, value))
    with open(path, "w") as f:
        f.writelines(lines)


def set_yaml(path, keys, value):
    """Change the value of a nested key (Algorithm.LFit) in a YAML file, keeping its comment."""
    with open(path) as f:
        lines = f.readlines()
    start, end, indent = 0, len(lines), -1
    for depth, key in enumerate(keys):
        for i in range(start, end):
            m = re.match(r"^(\s*)%s:(.*)$" % re.escape(key), lines[i].rstrip("\n"))
            if m and len(m.group(1)) > indent:
                indent = len(m.group(1))
                if depth == len(keys) - 1:
                    rest = m.group(2)
                    comment = (" #" + rest.split(" #", 1)[1]) if " #" in rest else ""
                    lines[i] = "%s%s: %s%s\n" % (m.group(1), key, value, comment)
                    with open(path, "w") as f:
                        f.writelines(lines)
                    return
                start = i + 1
                end = next((j for j in range(start, end) if lines[j].strip() and not lines[j].lstrip().startswith("#")
                            and len(lines[j]) - len(lines[j].lstrip()) <= indent), end)
                break
        else:
            raise UsageError("--set: %s has no key %s" % (os.path.basename(path), ".".join(keys[:depth + 1])))


def apply_set(folder, item):
    target, eq, value = item.partition("=")
    if not eq:
        raise UsageError("--set %s: expected KEY=VALUE or File.yml:Parent.Key=VALUE" % item)
    if ":" in target:
        fname, _, path = target.partition(":")
        full = os.path.join(folder, fname)
        if not os.path.isfile(full) or not fname.endswith((".yml", ".yaml")):
            raise UsageError("--set %s: %s is not a YAML file of the run folder" % (item, fname))
        set_yaml(full, path.split("."), value.strip())
    else:
        set_card(os.path.join(folder, rc.CARD), target.strip(), value.strip())


def version():
    try:
        with open(os.path.join(AGENT_ROOT, "VERSION")) as f:
            return f.read().strip()
    except OSError:
        return None


def kind_of(program):
    """The memory kind of a run of `program`: its own, dragonwell-<program> for DragonWell's catalog, or
    container-run."""
    if program in KINDS:
        return KINDS[program]
    return "dragonwell-" + program.lower() if program in chk.program_catalog() else "container-run"


def new(template, folder, sets=(), from_run=False, image=None):
    """Copy a template into a new run folder. A DragonWell folder gets the image in use (dragonwell_images) unless
    it is made from a run (it keeps that run's image); image=True or False decides it instead."""
    names = templates()
    if template not in names:
        raise UsageError("unknown template %r; templates: %s" % (template, ", ".join(sorted(names))))
    if template in FROM_RUN and not from_run:
        raise UsageError("%s is made from a finished run, not alone: %s" % (template, FROM_RUN[template]))
    if os.path.exists(folder):
        raise UsageError("%s exists: one run folder is one run, choose a new folder name" % folder)
    src = os.path.join(TEMPLATES, template)
    shutil.copytree(src, folder, ignore=shutil.ignore_patterns("TEMPLATE.md", "__pycache__"))
    origin = {"template": template, "aCtive_version": version()}
    if template.startswith("dragonwell/") and (not from_run if image is None else image):   # an error set keeps
                                                                                            # its fit's image
        import dragonwell_images
        sif, lines = dragonwell_images.image_for_new_folder()
        if sif:
            set_card(os.path.join(folder, rc.CARD), "SIF", sif)
        for line in lines:
            print(line)
    with open(os.path.join(folder, ORIGIN), "w") as f:
        json.dump(origin, f, indent=1, sort_keys=True)
        f.write("\n")
    try:
        for item in sets:
            apply_set(folder, item)
    except UsageError:
        shutil.rmtree(folder)                       # nothing half-made is left behind
        raise
    return folder


def earlier_runs(folder):
    """The line on how long this program took on HPCC before (runtimes.py), or None."""
    try:
        import runtimes
        card = rc.read_card(os.path.join(folder, rc.CARD))
        return runtimes.summary_line(card["PROGRAM"], card.get("TIME") if card.get("SLURM") else None)
    except Exception:  # noqa: BLE001
        return None


def report(folder, files):
    errors, warnings, notes = chk.check_folder(folder, files)
    for line in notes:
        print(chk.color(line, "33") if line.startswith("Resources:") else line)
        if line.startswith("Resources:"):
            earlier = earlier_runs(folder)
            if earlier:
                print(chk.color(earlier, "33"))
    for w in warnings:
        print("warning: %s" % w)
    if errors:
        print("The run folder cannot run:\n  - " + "\n  - ".join(errors))
    return errors


# --------------------------------------------------------------------------- memory

def roles(rel):
    top = os.sep not in rel
    return "runcard" if top and rel.endswith(RUNCARD_EXT) and rel != "manifest.json" else "data"


def record(folder, status, environment, started, seconds, command):
    """Record a run folder's execution in the memory and the work log (never changes the result)."""
    try:
        import memory
        card = rc.read_card(os.path.join(folder, rc.CARD))
        mpath = os.path.join(folder, "manifest.json")
        man = load_json(mpath) if os.path.isfile(mpath) else {"inputs": {}}
        names = sorted(man.get("inputs", {}))
        inputs = [memory.file_entry(roles(n), os.path.join(folder, n)) for n in names
                  if os.path.isfile(os.path.join(folder, n))]
        made = [n for n in rc.folder_files(folder) if n not in man.get("inputs", {})]
        outputs = [memory.file_entry("result", os.path.join(folder, n)) for n in made]
        outputs += [memory.file_entry("log", os.path.join(folder, n)) for n in ("run.sh", "run.log")
                    if os.path.isfile(os.path.join(folder, n))]
        kind = kind_of(card["PROGRAM"])
        h = memory.sha256_json([kind, card["PROGRAM"], card["ARGS"], man.get("image_sha256"),
                                [(n, man["inputs"][n]) for n in names if n not in (rc.CARD, ORIGIN)]])
        metrics = memory.epump_metrics(folder) if kind == "epump-run" and status == "ok" else []
        extra = {"program": card["PROGRAM"]}
        if os.path.isfile(os.path.join(folder, ORIGIN)):
            extra["template"] = load_json(os.path.join(folder, ORIGIN)).get("template")
        rec = memory.record_run(kind, status, inputs, outputs, metrics, environment, command, started, seconds,
                                analysis=os.path.basename(os.path.abspath(folder)), output_dir=folder,
                                input_hash=h, extra=extra)
        print("[memory] %s %s" % ("already recorded as" if rec.get("duplicate") else "recorded", rec["id"]))
        return rec
    except Exception as e:                          # the result never depends on the memory
        print("[memory] not recorded: %s" % e)


# --------------------------------------------------------------------------- commands

def cmd_run(folder, dry_run):
    card = rc.read_card(os.path.join(folder, rc.CARD))
    t0 = time.time()
    try:
        import memory
        started = memory.now()
    except ImportError:
        started = None
    code = rc.run(card, dry_run)
    if code is None:                                # refused by the checks: nothing ran
        return 2
    if dry_run or card["SLURM"]:                    # a local SLURM job is not followed here
        return code
    img = rc.image(card)
    try:
        man = load_json(os.path.join(folder, "manifest.json"))
    except (OSError, ValueError):
        man = {}
    env = {"where": "local", "runtime": "apptainer" if img.endswith(".sif") else "docker", "image": img,
           "image_sha256": man.get("image_sha256")}
    record(folder, "ok" if code == 0 else "failed", env, started, round(time.time() - t0, 3),
           ["active-run", "run", folder])
    return code


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(description="Run folders made from templates (see templates/README.md).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("list", help="the templates")
    n = sub.add_parser("new", help="copy a template into a new run folder")
    n.add_argument("template")
    n.add_argument("folder")
    n.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    c = sub.add_parser("check", help="check a run folder")
    c.add_argument("folder")
    c.add_argument("--files", choices=("all", "folder", "none"), default="all")
    r = sub.add_parser("run", help="check and run a run folder here")
    r.add_argument("folder")
    r.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "list":
            for name, title in sorted(templates().items()):
                print("%-22s %s" % (name, title))
            return 0
        if a.cmd == "new":
            new(a.template, a.folder, a.set)
            print("Run folder %s made from the template %s (see templates/%s/TEMPLATE.md).\n"
                  % (a.folder, a.template, a.template))
            return 1 if report(a.folder, "folder") else 0
        if a.cmd == "check":
            errors = report(a.folder, a.files)
            if not errors:
                print("Check passed.")
            return 1 if errors else 0
        return cmd_run(a.folder, a.dry_run)
    except (UsageError, rc.CardError) as e:
        print("ERROR: %s" % e)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
