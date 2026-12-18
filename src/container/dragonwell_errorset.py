#!/usr/bin/env python3
"""
DragonWell Hessian error sets (PDFEVSet) of finished fits.

    active-dw-errorset new <folder> --from-fit <fit folder> [--set KEY=VALUE ...]
    active-dw-errorset finish <folder> [--name SET] [--conf-level CL]
    active-dw-errorset dta <folder> --from-errorset <error-set folder> [--set KEY=VALUE ...]
    active-dw-errorset dta-check <folder>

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
  - the LHAPDF set <name>/ (default: the folder's name): DragonWell's .dat files with the .info corrected by
    dragonwell_info (active-dw-info): NumMembers, the masses and the QCD order of Config.yml, and, with
    --conf-level, ErrorConfLevel (DragonWell writes 59, 1.3/4.75/172, 2 and 90 whatever the run used).
The original newpdf files are not changed.

`dta` makes the run folder of DragonWell's PDFEVSetOnlydta (template dragonwell/errorset-dta): one .dta per member
of the error set (PDFEVSet writes none), which with the members' .pds is what the L2 sensitivity needs. It copies
the error set's Config.yml, DataList.yml, ForIterate.yml, newpdf.NN.yml and newpdf.NN.pds, or, while the error
set's job is running, waits for it (AFTER) and copies them when it starts (one COPY per file). The image is the one
chosen with active-dw-image, which must be v1.0.3.e-beta.3 or newer (the error set may come from an older one).
`dta-check`, after `active-hpcc fetch`, compares the .dta files and newpdf_dta_chi2.txt with the members.
Standard library only.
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
import dragonwell_info as dwinfo  # noqa: E402
import run_container as rc  # noqa: E402
import runfolder  # noqa: E402

TEMPLATE = "dragonwell/errorset"
TEMPLATE_DTA = "dragonwell/errorset-dta"
FROM = "errorset_from.json"
FROM_DTA = "dta_from.json"
SET = "newpdf"           # the name PDFEVSet gives the error set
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


def rewrite_card(path, fit_card, after=None, copy=None, keep_sif=False):
    """run.in of the template with the fit's SIF, BIND, ENV, CPUS, MEM (and AFTER, COPY when waiting for it).
    copy: a file or a list of files; keep_sif: keep the template's SIF (a program the fit's image may not have)."""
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
        for c in ([copy] if isinstance(copy, str) else copy or []):
            out.append("COPY    = %s\n" % c)
    with open(path, "w") as f:
        f.writelines(out)
    for key in ("CPUS", "MEM") if keep_sif else ("SIF", "CPUS", "MEM"):
        runfolder.set_card(path, key, fit_card[key])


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
    try:
        import dragonwell_images
        lines += dragonwell_images.folder_notice(fcard["SIF"], same_as="the fit")
    except Exception:  # noqa: BLE001
        pass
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


# --------------------------------------------------------------------------- the .dta of the members

def members_of(folder, name=SET, ext="yml"):
    """NAME.00.EXT, NAME.01.EXT, ... in the folder, up to the first missing."""
    n = 0
    while os.path.isfile(os.path.join(folder, "%s.%02d.%s" % (name, n, ext))):
        n += 1
    return n


def expected_members(errorset):
    """2N + 1 from the free parameters of the error set's ForIterate.yml, or of its fit's; None if unknown."""
    for path in (os.path.join(errorset, "ForIterate.yml"), fit_foriterate(errorset)):
        if path and os.path.isfile(path):
            free = free_parameters(path)
            return 2 * len(free) + 1 if free else None
    return None


def fit_foriterate(errorset):
    try:
        with open(os.path.join(errorset, FROM)) as f:
            fit = json.load(f)["fit"]
    except (OSError, ValueError, KeyError):
        return None
    return os.path.join(os.path.dirname(os.path.abspath(errorset)), fit, "ForIterate.yml")


def dta_image():
    """(SIF or None to keep the template's, lines): the chosen image, which must have PDFEVSetOnlydta."""
    import dragonwell_images
    sif, lines = dragonwell_images.image_for_new_folder()
    first = chk.first_image("PDFEVSetOnlydta")
    v = chk.image_version(sif) if sif else None
    if v is not None and first and v < chk.version_tuple(first):
        raise ErrorSetError("the DragonWell image in use, %s, has no PDFEVSetOnlydta (v%s and newer): ask the user "
                            "to choose a newer one (active-dw-image list, active-dw-image use ...)" % (sif, first))
    return sif, lines


def dta(folder, errorset, sets=()):
    """Make the PDFEVSetOnlydta run folder of an error set; returns the lines to show the user."""
    es = os.path.abspath(errorset)
    try:
        ecard = rc.read_card(os.path.join(es, rc.CARD))
    except rc.CardError as e:
        raise ErrorSetError("%s is not a run folder: %s" % (es, e))
    if ecard["PROGRAM"] != "PDFEVSet":
        raise ErrorSetError("%s runs %s; the .dta files are made from an error set (PDFEVSet)" % (es, ecard["PROGRAM"]))
    if project_of(es) != project_of(folder):
        raise ErrorSetError("the error set %s and the .dta folder %s must be in the same project" % (es, folder))
    want = expected_members(es)
    have = members_of(es)
    job = fit_job(es)
    finished = have > 0 and (want is None or have >= want)
    if not finished:
        if have:
            raise ErrorSetError("the error set %s has %d of %d members (%s.NN.yml): it has not finished; send it "
                                "again (active-hpcc run) or fetch it when it ends" % (es, have, want, SET))
        if not job:
            raise ErrorSetError("the error set %s has not been sent (no slurm_job.txt) and has no %s.NN.yml: run it "
                                "first" % (es, SET))
        if want is None:
            raise ErrorSetError("cannot tell how many members the error set %s will have (no ForIterate.yml in it "
                                "or in its fit)" % es)
    sif, image_lines = dta_image()
    runfolder.new(TEMPLATE_DTA, folder, from_run=True)
    base = os.path.basename(es.rstrip("/"))
    n = have if finished else want
    files = ["%s.%02d.%s" % (SET, i, ext) for i in range(n) for ext in ("yml", "pds")]
    try:
        for name in ("Config.yml", "DataList.yml"):
            shutil.copy2(os.path.join(es, name), os.path.join(folder, name))
        card = os.path.join(folder, rc.CARD)
        if finished:
            for name in ["ForIterate.yml"] + files:
                if os.path.isfile(os.path.join(es, name)):
                    shutil.copy2(os.path.join(es, name), os.path.join(folder, name))
            rewrite_card(card, ecard, keep_sif=True)
        else:
            later = [] if os.path.isfile(os.path.join(es, "ForIterate.yml")) else ["ForIterate.yml"]
            if not later:
                shutil.copy2(os.path.join(es, "ForIterate.yml"), os.path.join(folder, "ForIterate.yml"))
            rewrite_card(card, ecard, after=job, copy=["../%s/%s" % (base, f) for f in later + files], keep_sif=True)
        if sif:
            runfolder.set_card(card, "SIF", sif)
        for item in sets:
            runfolder.apply_set(folder, item)
    except Exception:
        shutil.rmtree(folder)
        raise
    info = {"errorset": os.path.relpath(es, os.path.dirname(os.path.abspath(folder))), "errorset_job": job,
            "errorset_finished_here": finished, "members": n}
    with open(os.path.join(folder, FROM_DTA), "w") as f:
        json.dump(info, f, indent=1, sort_keys=True)
        f.write("\n")
    lines = ["Run folder of the .dta files %s, from the error set %s" % (os.path.abspath(folder), es)] + image_lines
    if finished:
        lines.append("%d members: %s.NN.yml and .pds copied from the error set." % (n, SET))
    else:
        lines.append("The error set's job %s has not been copied back: this run waits for it (AFTER = %s) and takes "
                     "its %d members' %s.NN.yml and .pds when it starts." % (job, job, n, SET))
    return lines


def dta_check(folder):
    """(lines, problems) of a finished PDFEVSetOnlydta run, from its files only."""
    folder = os.path.abspath(folder)
    card = rc.read_card(os.path.join(folder, rc.CARD))
    name = card["ARGS"].strip() or SET
    ymls, dtas, pdss = (members_of(folder, name, e) for e in ("yml", "dta", "pds"))
    table = os.path.join(folder, "%s_dta_chi2.txt" % name)
    if not os.path.isfile(table):
        raise ErrorSetError("no %s in %s: the job has not ended or failed (active-hpcc fetch %s; see run_<job>.out)"
                            % (os.path.basename(table), folder, folder))
    rows = []
    with open(table) as f:
        for line in f:
            v = line.split()
            if v and not line.lstrip().startswith("#") and len(v) >= 5:
                rows.append((int(v[0]), float(v[1]), float(v[4])))
    cfg = chk.yaml_subset(os.path.join(folder, "Config.yml"))
    tol = float((cfg.get("ErrorSet") or {}).get("Tolerance", "10"))
    lines = ["%s: %d member(s) (%s.NN.yml), %d .dta, %d .pds; %s: %d row(s)"
             % (folder, ymls, name, dtas, pdss, os.path.basename(table), len(rows))]
    problems = []
    if dtas < ymls:
        problems.append("only %d .dta for %d members: the job did not finish (see run_<job>.out)" % (dtas, ymls))
    if pdss < ymls:
        problems.append("%d .pds for %d members: the L2 sensitivity needs both .dta and .pds of every member"
                        % (pdss, ymls))
    if rows:
        lines.append("Member 0 (central): chi2 = %s" % ("%.4f" % rows[0][1] if rows[0][0] == 0 else "-"))
    copies = [m for m, _, total in rows if m > 0 and total == 0]
    if copies:
        problems.append("member(s) %s: Tier-1 + Tier-2 = 0, copies of the central member (PDFEVSet found no "
                        "solution along that direction)" % ", ".join(map(str, copies)))
    far = [m for m, _, total in rows if m > 0 and total != 0 and abs(total - tol) > 0.05 * tol]
    if far:
        problems.append("member(s) %s: Tier-1 + Tier-2 more than 5 %% away from Tolerance %g" % (
            ", ".join(map(str, far)), tol))
    if dtas and pdss >= dtas:
        lines.append("Ready for the L2 sensitivity (skill l2-sensitivity): SET_DIR = %s, PREFIX = %s"
                     % (folder, name))
    return lines, problems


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
        i = int(m.group(1))
        # DragonWell writes two lines per member, the second without the distance: the last line counts,
        # and a line without a distance keeps the one of the line before
        distance = m.group(2) or (members[i][0] if i in members else "")
        members[i] = (distance, m.group(3), m.group(4), m.group(5))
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
    # the LHAPDF set: DragonWell's .dat files with the .info corrected (dragonwell_info)
    r = dwinfo.fix(folder, "newpdf", name, None, conf_level)
    lines += dwinfo.report(r, fixed=True)
    problems += r["warnings"]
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
    d = sub.add_parser("dta", help="make the run folder of the .dta files of an error set (PDFEVSetOnlydta)")
    d.add_argument("folder")
    d.add_argument("--from-errorset", required=True)
    d.add_argument("--set", action="append", default=[], metavar="KEY=VALUE")
    dc = sub.add_parser("dta-check", help="check the .dta files PDFEVSetOnlydta wrote")
    dc.add_argument("folder")
    a = ap.parse_args(argv)
    try:
        if a.cmd in ("dta", "dta-check"):
            lines, problems = (dta(a.folder, a.from_errorset, a.set), None) if a.cmd == "dta" \
                else dta_check(a.folder)
            for line in lines:
                print(line)
            if a.cmd == "dta":
                print()
                errors = runfolder.report(a.folder, "folder")
                if not errors:
                    print("\nNothing was sent. To send it: active-hpcc run %s" % a.folder)
                return 1 if errors else 0
            if problems:
                print("Problems:\n  - " + "\n  - ".join(problems))
                return 1
            print("No problem found.")
            return 0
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
    except (ErrorSetError, dwinfo.InfoError, runfolder.UsageError, rc.CardError, ValueError, OSError) as e:
        print("ERROR: %s" % e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
