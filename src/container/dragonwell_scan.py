#!/usr/bin/env python3
"""
Scans of DragonWell runs: the same run repeated over quark masses, Qini and/or parametrizations, one run folder
per point (the loop of DragonWell's run/scan_masses.py, in aCtive's run folders).

    active-dw-scan prepare <base> --out <scan> [--mc ...] [--mb ...] [--mt ...]
                           [--qini ... | --qini-below-mc D] [--parameters A.yml B.yml ...]
    active-dw-scan list <scan>              the points, their folders and their state
    active-dw-scan submit <scan> [--yes]    send every prepared point to MSU HPCC (active-hpcc run)
    active-dw-scan fetch <scan>             copy back the points whose job has ended (active-hpcc fetch)

<base> is a run folder made from a DragonWell template (active-run new dragonwell/fit <base>, edited and checked),
not yet run. `prepare` sends nothing: for every combination (parametrization x mc x mb x mt x Qini) it copies the
base into <scan>/<scan>_<point>/, changes mc, mb, mt and Qini in its Config.yml (the rest of the file, comments
included, stays as it is), copies the chosen parametrization as Parameters.yml, checks the folder like
`active-run check`, and lists the folders in <scan>/scan.tsv. The user reviews them; `submit` sends them only after
a yes at the terminal or --yes (given by the agent only after the user approved the folders it showed).

Values: a list (--mc 1.25 1.3 1.35) or a range start:stop:step, stop included (--mc 1.2:1.5:0.05). A value not
given keeps the base's. --qini-below-mc D sets Qini = mc - D for each mc (the templates have mc = 1.3,
Qini = 1.295: D = 0.005). Standard library only.
"""
import argparse
import csv
import itertools
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import check_runfolder as chk  # noqa: E402
import run_container as rc  # noqa: E402

MASS_KEYS = ["mc", "mb", "mt", "Qini"]
COLUMNS = ["point", "parameters", "mc", "mb", "mt", "Qini", "folder"]
NOT_COPIED = shutil.ignore_patterns(*rc.GENERATED, "run_*.out", "run_*.err", "__pycache__")
HPCC = [sys.executable, os.path.join(SRC, "epump", "hpcc_epump.py")]


class ScanError(Exception):
    pass


def values(tokens):
    """['1.2:1.5:0.1'] -> [1.2, 1.3, 1.4, 1.5];  ['1.3', '1.4'] -> [1.3, 1.4]"""
    out = []
    for tok in tokens:
        if ":" in tok:
            start, stop, step = (float(t) for t in tok.split(":"))
            if step <= 0 or stop < start:
                raise ScanError("bad range %s (use start:stop:step, step > 0)" % tok)
            n = int(round((stop - start) / step))
            out += [round(start + i * step, 10) for i in range(n + 1)]
        else:
            out.append(float(tok))
    return out


def read_config_value(text, key):
    m = re.search(r"^\s+%s:\s*([-+0-9.eE]+)" % key, text, re.M)
    if not m:
        raise ScanError("%s not found in Config.yml" % key)
    return float(m.group(1))


def set_config_value(text, key, value):
    """Change 'key: old' keeping indentation and comments."""
    new, n = re.subn(r"^(\s+%s:\s*)[-+0-9.eE]+" % key, lambda m: m.group(1) + ("%g" % value), text, count=1,
                     flags=re.M)
    if n != 1:
        raise ScanError("could not set %s in Config.yml" % key)
    return new


def points(base_config, args):
    """The scan's points: [{'parameters': file or None, 'mc': .., 'mb': .., 'mt': .., 'Qini': ..}]."""
    default = {k: read_config_value(base_config, k) for k in MASS_KEYS}
    grid = {k: values(getattr(args, k.lower())) if getattr(args, k.lower()) else [default[k]] for k in MASS_KEYS}
    varied = [k for k in MASS_KEYS if getattr(args, k.lower())]
    if args.qini_below_mc is not None:
        varied.append("Qini")
    if not varied and not args.parameters:
        raise ScanError("nothing to vary: give --mc, --mb, --mt, --qini, --qini-below-mc or --parameters")
    pars = [os.path.abspath(f) for f in args.parameters] if args.parameters else [None]
    for f in pars:
        if f and not os.path.isfile(f):
            raise ScanError("parametrization file %s not found" % f)
    stems = [os.path.splitext(os.path.basename(f))[0] for f in pars if f]
    if len(set(stems)) != len(stems):
        raise ScanError("two --parameters files have the same name; rename one")
    out = []
    for par, mc, mb, mt, qini in itertools.product(pars, grid["mc"], grid["mb"], grid["mt"], grid["Qini"]):
        if args.qini_below_mc is not None:
            qini = round(mc - args.qini_below_mc, 10)
        p = {"parameters": par, "mc": mc, "mb": mb, "mt": mt, "Qini": qini}
        if p not in out:                                   # Qini = mc - D can repeat a point
            out.append(p)
    for p in out:
        p["point"] = "_".join(([os.path.splitext(os.path.basename(p["parameters"]))[0]] if p["parameters"] else [])
                              + ["%s%g" % ("Q" if k == "Qini" else k, p[k]) for k in MASS_KEYS if k in varied])
    return out


def read_scan(scan):
    path = os.path.join(scan, "scan.tsv")
    if not os.path.isfile(path):
        raise ScanError("%s is not a scan folder (no scan.tsv); make one with active-dw-scan prepare" % scan)
    with open(path) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def state(folder):
    """prepared (not sent), sent (job N), results (copied back) or ran here."""
    if not os.path.isdir(folder):
        return "missing"
    job_file = os.path.join(folder, "slurm_job.txt")
    if not os.path.isfile(os.path.join(folder, "manifest.json")):
        return "prepared"
    job = open(job_file).read().strip() if os.path.isfile(job_file) else ""
    with open(os.path.join(folder, "manifest.json")) as f:
        inputs = json.load(f).get("inputs", {})
    made = [n for n in rc.folder_files(folder) if n not in inputs and n not in rc.GENERATED
            and not re.match(r"run_.*\.(out|err)$", n)]
    if made:
        return "results (%d files)" % len(made)
    return "sent (job %s)" % job if job else "sent"


def show(scan, rows):
    print("Scan folder : %s  (%d points)" % (os.path.abspath(scan), len(rows)))
    width = max(len(r["point"]) for r in rows)
    print("  %-*s  %-10s  %s" % (width, "point", "state", "local folder (what is sent)"))
    for r in rows:
        folder = os.path.join(scan, r["folder"])
        print("  %-*s  %-10s  %s" % (width, r["point"], state(folder), os.path.abspath(folder)))


# --------------------------------------------------------------------------- commands

def cmd_prepare(args):
    base = os.path.abspath(args.base)
    card = rc.read_card(os.path.join(base, "run.in"))
    if card["PROGRAM"] not in ("PDFFit_Minuit2", "PDFChi2Scan"):
        raise ScanError("%s runs %s: a scan needs a DragonWell run folder (active-run new dragonwell/fit ...)"
                        % (base, card["PROGRAM"]))
    if os.path.isfile(os.path.join(base, "manifest.json")):
        raise ScanError("%s has already run: make the scan from a fresh run folder" % base)
    with open(os.path.join(base, "Config.yml")) as f:
        config = f.read()
    pts = points(config, args)
    scan = os.path.abspath(args.out)
    if os.path.exists(scan):
        raise ScanError("%s exists: a new scan is a new folder" % scan)
    if os.path.commonpath([scan, base]) == base:
        raise ScanError("the scan folder cannot be inside the base folder")
    name = os.path.basename(scan)
    os.makedirs(scan)
    rows, failed = [], []
    for p in pts:
        folder = "%s_%s" % (name, p["point"])           # unique on HPCC, where run folders go by name
        target = os.path.join(scan, folder)
        shutil.copytree(base, target, ignore=NOT_COPIED)
        text = config
        for k in MASS_KEYS:
            text = set_config_value(text, k, p[k])
        with open(os.path.join(target, "Config.yml"), "w") as f:
            f.write(text)
        if p["parameters"]:
            shutil.copy2(p["parameters"], os.path.join(target, "Parameters.yml"))
        with open(os.path.join(target, "scan_point.json"), "w") as f:
            json.dump({"scan": name, "point": p["point"], "base": base, "parameters": p["parameters"] or "base",
                       "mc": p["mc"], "mb": p["mb"], "mt": p["mt"], "Qini": p["Qini"]}, f, indent=1, sort_keys=True)
            f.write("\n")
        errors, warnings, _ = chk.check_folder(target, "folder")
        if errors:
            failed.append((p["point"], errors))
        if p["Qini"] >= p["mc"]:
            print("warning: %s: Qini = %g is not below mc = %g" % (p["point"], p["Qini"], p["mc"]))
        rows.append({"point": p["point"], "parameters": p["parameters"] or "base", "mc": "%g" % p["mc"],
                     "mb": "%g" % p["mb"], "mt": "%g" % p["mt"], "Qini": "%g" % p["Qini"], "folder": folder})
    with open(os.path.join(scan, "scan.tsv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print("Base folder : %s (%s)" % (base, card["PROGRAM"]))
    for line in image_notice(card):
        print(line)
    show(scan, rows)
    print("Point list  : %s" % os.path.join(scan, "scan.tsv"))
    for point, errors in failed:
        print("ERROR in %s:\n  - %s" % (point, "\n  - ".join(errors)))
    if failed:
        print("Nothing was sent. Fix the base folder and prepare the scan again in a new folder.")
        return 1
    print(chk.color(chk.resources(card) + ", for each of the %d points" % len(rows), "33"))
    earlier = runfolder_earlier(card)
    if earlier:
        print(chk.color(earlier, "33"))
    print("\nNothing was sent yet. Review the folders above (Config.yml, Parameters.yml, run.in in each);\n"
          "to send them to MSU HPCC:  active-dw-scan submit %s" % args.out)
    return 0


def image_notice(card):
    """Every point runs the base folder's image; say which, and whether a newer one is on HPCC."""
    try:
        import dragonwell_images
        return dragonwell_images.folder_notice(card["SIF"])
    except Exception:  # noqa: BLE001
        return []


def runfolder_earlier(card):
    try:
        import runtimes
        return runtimes.summary_line(card["PROGRAM"], card.get("TIME") if card.get("SLURM") else None)
    except Exception:  # noqa: BLE001
        return None


def cmd_list(args):
    show(args.scan, read_scan(args.scan))
    return 0


def cmd_submit(args):
    rows = read_scan(args.scan)
    todo = [r for r in rows if state(os.path.join(args.scan, r["folder"])) == "prepared"]
    show(args.scan, rows)
    if not todo:
        print("Nothing to send: every point was sent already.")
        return 0
    card = rc.read_card(os.path.join(args.scan, todo[0]["folder"], "run.in"))
    print(chk.color("\n>>> %d run folder(s) above, state 'prepared', would be copied to MSU HPCC and run there."
                    % len(todo), "33"))
    print(chk.color(">>> " + chk.resources(card) + " (each)", "33"))
    earlier = runfolder_earlier(card)
    if earlier:
        print(chk.color(">>> " + earlier, "33"))
    if not args.yes:
        if not sys.stdin.isatty():
            print("Not sent: show the user these folders, and after they approve run again with --yes.")
            return 1
        if input("Send them now? [y/N] ").strip().lower() != "y":
            print("Not sent.")
            return 1
    failed = []
    for r in todo:
        folder = os.path.join(args.scan, r["folder"])
        print("\n=== %s ===" % r["point"], flush=True)
        if subprocess.call(HPCC + ["run", folder]) != 0:
            failed.append(r["point"])
            if len(failed) == 1 and state(folder) == "prepared":     # it did not even start: stop here
                print("Stopped: the first point could not be sent (see above); nothing else was sent.")
                return 1
    print()
    show(args.scan, rows)
    if failed:
        print("Failed: %s" % ", ".join(failed))
        return 1
    print("When the jobs end:  active-dw-scan fetch %s" % args.scan)
    return 0


def cmd_fetch(args):
    rows = read_scan(args.scan)
    waiting = []
    for r in rows:
        folder = os.path.join(args.scan, r["folder"])
        if state(folder).startswith("sent"):
            print("\n=== %s ===" % r["point"], flush=True)
            if subprocess.call(HPCC + ["fetch", folder]) != 0:
                waiting.append(r["point"])
    print()
    show(args.scan, rows)
    if waiting:
        print("Not copied yet (still running, or failed: see above): %s" % ", ".join(waiting))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare", help="make one run folder per point (sends nothing)")
    p.add_argument("base", help="a DragonWell run folder (active-run new dragonwell/fit ...), not yet run")
    p.add_argument("--out", required=True, help="the new scan folder")
    for k in ("mc", "mb", "mt"):
        p.add_argument("--" + k, nargs="+", help="%s values (GeV): list or start:stop:step" % k)
    q = p.add_mutually_exclusive_group()
    q.add_argument("--qini", nargs="+", help="Qini values (GeV)")
    q.add_argument("--qini-below-mc", type=float, metavar="D", help="Qini = mc - D for each mc")
    p.add_argument("--parameters", nargs="+", metavar="FILE", help="parametrizations, each used as Parameters.yml")
    for name in ("list", "submit", "fetch"):
        s = sub.add_parser(name)
        s.add_argument("scan")
        if name == "submit":
            s.add_argument("--yes", action="store_true", help="the user approved the folders: send without asking")
    args = ap.parse_args(argv)
    try:
        return {"prepare": cmd_prepare, "list": cmd_list, "submit": cmd_submit, "fetch": cmd_fetch}[args.cmd](args)
    except (ScanError, rc.CardError) as e:
        print("ERROR: %s" % e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
