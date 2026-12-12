#!/usr/bin/env python3
"""
DragonWell Hessian error sets (PDFEVSet) of finished fits.

    active-dw-errorset new <folder> --from-fit <fit folder> [--set KEY=VALUE ...]
    active-dw-errorset finish <folder> [--name SET] [--conf-level CL]

`new` makes a run folder from the template dragonwell/errorset and the fit's own files: Config.yml and DataList.yml
(unchanged), ForIterate.yml (the fit's best parameters and errors) and, in run.in, the fit's image, BIND, ENV, CPUS
and MEM. If the fit's job is still running (sent, not copied back), run.in waits for it (AFTER = <job>) and copies
its ForIterate.yml when the job starts (COPY = ../<fit>/ForIterate.yml: on HPCC both folders are in the same project
folder). It says whether the fit converged (its last Delta Chi2 below 0.1). Nothing is sent: `active-hpcc run`.

`finish`, after `active-hpcc fetch`, reads what PDFEVSet wrote, without computing anything:
  - the members written against the 2N + 1 expected (fewer: the job ran out of time; send the folder again);
  - the Hessian convergence (the last `dmeas` against dmeasTol, and "Iterate doesn't converge");
  - every member line of the log ("EV set i: distance = ... Delta Chi2 = ..."; member i is eigenvector (i+1)/2,
    odd members +, even -), in errorset_members.tsv; a member at
    distance 0 is a copy of the central one (the root finder found no solution: "must be bracketed");
  - the LHAPDF set <name>/ (default: the folder's name) with NumMembers corrected (DragonWell writes 59 whatever the
    number of members) and, with --conf-level, ErrorConfLevel (DragonWell writes 90 whatever Tolerance is).
The original newpdf files are not changed. Standard library only.
"""
import argparse
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(SRC, "core")]
import check_runfolder as chk  # noqa: E402
import run_container as rc  # noqa: E402
import runfolder  # noqa: E402

TEMPLATE = "dragonwell/errorset"
FROM = "errorset_from.json"
CONVERGED = 0.1          # PDFFit_Minuit2 stops when a pass changes the chi2 by less than this


class ErrorSetError(Exception):
    pass


# --------------------------------------------------------------------------- the fit

def logs(folder):
    """The SLURM logs run_<job>.out of a folder, oldest job first."""
    out = [n for n in os.listdir(folder) if re.match(r"^run_\d+\.out$", n)]
    return [os.path.join(folder, n) for n in sorted(out, key=lambda n: int(re.findall(r"\d+", n)[0]))]


def fit_passes(fit):
    """The Delta Chi2 of every finished pass of the fit, as written in its logs."""
    out = []
    for path in logs(fit):
        with open(path, errors="replace") as f:
            out += re.findall(r"Initial Chi2 = (\S+) Final Chi2 = (\S+) Delta Chi2 = (\S+)", f.read())
    return out


def fit_job(fit):
    path = os.path.join(fit, "slurm_job.txt")
    if os.path.isfile(path):
        with open(path) as f:
            return f.read().strip() or None
    return None


def project_of(folder):
    try:
        import memory
        return memory.project_root(os.path.dirname(os.path.abspath(folder)))
    except ImportError:
        return None


def rewrite_card(path, fit_card, after=None, copy=None):
    """run.in of the template with the fit's SIF, BIND, ENV, CPUS, MEM (and AFTER, COPY when waiting for it)."""
    with open(path) as f:
        lines = f.readlines()
    out, placed = [], False
    for line in lines:
        key = line.split("=", 1)[0].strip().upper() if "=" in line.split("#")[0] else ""
        if key in ("BIND", "ENV"):
            if not placed:
                out += ["BIND    = %s\n" % b for b in fit_card["BIND"]] + ["ENV     = %s\n" % e for e in fit_card["ENV"]]
                placed = True
            continue
        out.append(line)
    if after or copy:
        out.append("\n# Waits for the fit's job and takes its best parameters when it starts (active-dw-errorset new)\n")
        if after:
            out.append("AFTER   = %s\n" % after)
        if copy:
            out.append("COPY    = %s\n" % copy)
    with open(path, "w") as f:
        f.writelines(out)
    for key in ("SIF", "CPUS", "MEM"):
        runfolder.set_card(path, key, fit_card[key] if key != "SIF" else fit_card["SIF"])


def new(folder, fit, sets=()):
    """Make the error-set run folder; returns the lines to show the user."""
    fit = os.path.abspath(fit)
    try:
        fcard = rc.read_card(os.path.join(fit, rc.CARD))
    except rc.CardError as e:
        raise ErrorSetError("%s is not a run folder: %s" % (fit, e))
    if fcard["PROGRAM"] != "PDFFit_Minuit2":
        raise ErrorSetError("%s runs %s; an error set is made from a fit (PDFFit_Minuit2)" % (fit, fcard["PROGRAM"]))
    if project_of(fit) != project_of(folder):
        raise ErrorSetError("the fit %s and the error set %s must be in the same project" % (fit, folder))
    finished = os.path.isfile(os.path.join(fit, "ForIterate.yml"))
    job = fit_job(fit)
    if not finished and not job:
        raise ErrorSetError("the fit %s has not been sent (no slurm_job.txt) and has no ForIterate.yml: run the fit "
                            "first (or send both: active-hpcc run the fit, then make the error set)" % fit)
    passes = fit_passes(fit)
    runfolder.new(TEMPLATE, folder, from_run=True)
    try:
        for name in ("Config.yml", "DataList.yml") + (("ForIterate.yml",) if finished else ()):
            shutil.copy2(os.path.join(fit, name), os.path.join(folder, name))
        card = os.path.join(folder, rc.CARD)
        if finished:
            rewrite_card(card, fcard)
        else:
            rewrite_card(card, fcard, after=job, copy="../%s/ForIterate.yml" % os.path.basename(fit.rstrip("/")))
        for item in sets:
            runfolder.apply_set(folder, item)
    except Exception:
        shutil.rmtree(folder)
        raise
    last = passes[-1][2] if passes else None
    info = {"fit": os.path.relpath(fit, os.path.dirname(os.path.abspath(folder))), "fit_job": job,
            "fit_finished_here": finished, "fit_passes": len(passes), "fit_last_delta_chi2": last}
    with open(os.path.join(folder, FROM), "w") as f:
        json.dump(info, f, indent=1, sort_keys=True)
        f.write("\n")
    lines = ["Error-set run folder %s, from the fit %s" % (os.path.abspath(folder), fit)]
    if finished:
        lines.append("ForIterate.yml copied from the fit (%d pass(es) in its log)." % len(passes))
        if last is None:
            lines.append("WARNING: the fit's log shows no finished pass (no 'Delta Chi2'): check that the fit ended "
                         "and was copied back (active-hpcc fetch)")
        elif abs(float(last)) >= CONVERGED:
            lines.append("WARNING: the fit had not converged: its last Delta Chi2 = %s (it stops below %g). The "
                         "error set of a fit that is not at its minimum is not meaningful: ask the user"
                         % (last, CONVERGED))
        else:
            lines.append("The fit converged: last Delta Chi2 = %s (below %g)." % (last, CONVERGED))
    else:
        lines.append("The fit's job %s has not been copied back: this error set waits for it (AFTER = %s) and takes "
                     "its ForIterate.yml when it starts. Whether the fit converged can only be seen afterwards "
                     "(active-dw-errorset finish reports it)." % (job, job))
    return lines


# --------------------------------------------------------------------------- finish

def free_parameters(path):
    par = chk.yaml_subset(path)
    out = []
    for p in par.get("Parameter") or []:
        v = chk.inline_list(p.get("parameter", "")) if isinstance(p, dict) else []
        try:
            if len(v) == 6 and float(v[3]) != 0:
                out.append(v[1])
        except ValueError:
            pass
    return out


def read_log(folder):
    """What PDFEVSet printed, from every log of the folder (a continued job appends a log)."""
    text = ""
    for path in logs(folder):
        with open(path, errors="replace") as f:
            text += f.read()
    dmeas = re.findall(r"INFO\| iter (\d+) dmeas = (\S+)", text)
    members = {}
    for m in re.finditer(r"INFO\| EV set (\d+): (?:distance = (\S+) )?Tier1Chi2 = (\S+) Tier2Chi2 = (\S+) "
                         r"Delta Chi2 = (\S+)", text):
        members[int(m.group(1))] = (m.group(2) or "", m.group(3), m.group(4), m.group(5))   # the last one counts
    return {"dmeas": dmeas, "members": members, "no_converge": len(re.findall(r"Iterate doesn't converge", text)),
            "bracketed": len(re.findall(r"must be bracketed", text)), "logs": len(logs(folder))}


def finish(folder, name=None, conf_level=None):
    folder = os.path.abspath(folder)
    dats = sorted(n for n in os.listdir(folder) if re.match(r"^newpdf_\d{4}\.dat$", n))
    if not dats or not os.path.isfile(os.path.join(folder, "newpdf.info")):
        raise ErrorSetError("no newpdf_NNNN.dat / newpdf.info in %s: the job has not written the set yet "
                            "(active-hpcc fetch %s copies it back when the job ends)" % (folder, folder))
    cfg = chk.yaml_subset(os.path.join(folder, "Config.yml"))
    es = cfg.get("ErrorSet") or {}
    tol = float(es.get("Tolerance", "10"))
    dtol = float(es.get("dmeasTol", "1e-5"))
    free = free_parameters(os.path.join(folder, "ForIterate.yml")) if os.path.isfile(
        os.path.join(folder, "ForIterate.yml")) else []
    want = 2 * len(free) + 1 if free else None
    log = read_log(folder)
    lines, problems = [], []
    lines.append("Error set in %s: %d member(s)%s; Tolerance %g, Tier2Type %s, dmeasTol %g; %d log(s)"
                 % (folder, len(dats), " of %d expected (%d free parameters)" % (want, len(free)) if want else "",
                    tol, es.get("Tier2Type", "CTEQ"), dtol, log["logs"]))
    if want and len(dats) < want:
        problems.append("only %d of %d members: the job did not finish (time limit?). Send the folder again "
                        "(active-hpcc run): it continues from Hessian.save" % (len(dats), want))
    if log["dmeas"]:
        it, last = log["dmeas"][-1]
        ok = float(last) < dtol
        lines.append("Hessian: last iteration %s, dmeas = %s (%s dmeasTol %g)" % (it, last, "below" if ok else "NOT below", dtol))
        if not ok:
            problems.append("the Hessian did not reach dmeasTol (last dmeas = %s)" % last)
    else:
        problems.append("no 'dmeas' line in the log: the Hessian iteration did not run or the log is missing")
    if log["no_converge"]:
        problems.append("the log says \"Iterate doesn't converge\" (%d time(s)): DragonWell went on anyway"
                        % log["no_converge"])
    zero = [i for i, m in sorted(log["members"].items()) if m[0] and float(m[0]) == 0]
    if zero:
        problems.append("member(s) %s at distance 0: copies of the central member (no solution found, \"must be "
                        "bracketed\")" % ", ".join(map(str, zero)))
    elif log["bracketed"]:
        problems.append("the log says \"must be bracketed\" %d time(s): check the members in errorset_members.tsv"
                        % log["bracketed"])
    far = [i for i, m in sorted(log["members"].items()) if abs(float(m[3]) - tol) > 0.05 * tol]
    if far:
        problems.append("member(s) %s: Delta Chi2 more than 5 %% away from Tolerance %g (see errorset_members.tsv)"
                        % (", ".join(map(str, far)), tol))
    with open(os.path.join(folder, "errorset_members.tsv"), "w") as f:
        f.write("member\teigenvector\tdirection\tdistance\ttier1_chi2\ttier2_chi2\tdelta_chi2\n")
        for i, m in sorted(log["members"].items()):       # "EV set i" is member i: eigenvector (i+1)/2, odd +
            f.write("%d\t%d\t%s\t%s\n" % (i, (i + 1) // 2, "+" if i % 2 else "-", "\t".join(x or "-" for x in m)))
    # the LHAPDF set, corrected
    name = name or re.sub(r"[^A-Za-z0-9_.-]", "_", os.path.basename(folder))
    out = os.path.join(folder, name)
    if os.path.exists(out):
        shutil.rmtree(out)
    os.makedirs(out)
    with open(os.path.join(folder, "newpdf.info")) as f:
        info = f.read()
    info = re.sub(r"(?m)^NumMembers:.*$", "NumMembers: %d" % len(dats), info)
    if conf_level is not None:
        info = re.sub(r"(?m)^ErrorConfLevel:.*$", "ErrorConfLevel: %g" % conf_level, info)
    cl = re.search(r"(?m)^ErrorConfLevel:\s*(\S+)", info)
    with open(os.path.join(out, name + ".info"), "w") as f:
        f.write(info)
    for n in dats:
        shutil.copy2(os.path.join(folder, n), os.path.join(out, "%s_%s" % (name, n.split("_", 1)[1])))
    lines.append("LHAPDF set: %s (%s.info with NumMembers %d, ErrorConfLevel %s%s)"
                 % (out, name, len(dats), cl.group(1) if cl else "?",
                    "" if conf_level is not None else ": DragonWell writes 90 whatever Tolerance is"))
    lines.append("Members from the log: %s" % os.path.join(folder, "errorset_members.tsv"))
    return lines, problems


# --------------------------------------------------------------------------- command line

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    n = sub.add_parser("new", help="make an error-set run folder from a fit")
    n.add_argument("folder")
    n.add_argument("--from-fit", required=True)
    n.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    f = sub.add_parser("finish", help="check what PDFEVSet wrote and make the LHAPDF set")
    f.add_argument("folder")
    f.add_argument("--name", help="name of the LHAPDF set (default: the folder's name)")
    f.add_argument("--conf-level", type=float, help="ErrorConfLevel of the set (DragonWell writes 90)")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "new":
            for line in new(a.folder, a.from_fit, a.set):
                print(line)
            print()
            errors = runfolder.report(a.folder, "folder")
            if not errors:
                print("\nNothing was sent. To send it: active-hpcc run %s" % a.folder)
            return 1 if errors else 0
        lines, problems = finish(a.folder, a.name, a.conf_level)
        for line in lines:
            print(line)
        if problems:
            print("Problems:\n  - " + "\n  - ".join(problems))
            return 1
        print("No problem found in the log.")
        return 0
    except (ErrorSetError, runfolder.UsageError, rc.CardError, ValueError, OSError) as e:
        print("ERROR: %s" % e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
