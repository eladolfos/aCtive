#!/usr/bin/env python3
"""
Check, and correct, the .info of an LHAPDF set that DragonWell wrote itself (its .dat files need no conversion).

    active-dw-info check <folder> [--prefix P] [--conf-level CL]
    active-dw-info fix   <folder> [--prefix P] [--name SET] [--out DIR] [--conf-level CL]

DragonWell writes the .dat files of a set from its evolution (a fit's mypdf_bestfit, an error set's newpdf,
p2lFullSet's output), but its .info has fixed values whatever the run used
(HoppetInterface::OutputLHAPDFTable):
  NumMembers 59                      -> the number of NAME_NNNN.dat files in the folder
  MCharm 1.3, MBottom 4.75, MTop 172 -> mc, mb, mt of the folder's Config.yml (QCDParameter)
  OrderQCD 2, AlphaS_OrderQCD 2      -> EvolveOrder - 1 and AlphaSOrder - 1 of Config.yml (HOPPET's nloop)
  ErrorConfLevel 90                  -> --conf-level; without it 90 is kept, with a warning when the
                                        error set's Tolerance is not 100 (CTEQ's 90 % CL)
It also warns about what editing the .info cannot correct: DragonWell's Q grid starts at 1.295 GeV and is
split at 1.3 and 4.75 GeV whatever Qini, mc and mb are.

`check` only reports. `fix` writes the corrected set as a new folder, <out>/<name>/ (default: inside the folder,
named after it), with the .info corrected and copies of the .dat files renamed; DragonWell's files are not
changed. Nothing is computed. Standard library only.
"""
import argparse
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(SRC, "core")]
import check_runfolder as chk  # noqa: E402

PREFERRED = ("newpdf", "mypdf_bestfit")      # an error-set folder also holds mypdf_bestfit: newpdf first
QMIN, SPLITS = 1.295, (1.3, 4.75)            # DragonWell's fixed LHAPDF Q grid (OutputLHAPDFTable)
FORMATS = {"MCharm": "MCharm: %8.4f", "MBottom": "MBottom: %8.4f", "MTop": "MTop: %7.3f",
           "OrderQCD": "OrderQCD: %5d", "AlphaS_OrderQCD": "AlphaS_OrderQCD: %5d",
           "NumMembers": "NumMembers: %d", "ErrorConfLevel": "ErrorConfLevel: %g"}


class InfoError(Exception):
    pass


def sets_in(folder):
    """Prefixes P of the folder with a P.info and P_0000.dat."""
    out = []
    for n in sorted(os.listdir(folder)):
        if n.endswith(".info"):
            p = n[:-5]
            if os.path.isfile(os.path.join(folder, p + "_0000.dat")):
                out.append(p)
    return out


def choose(folder, prefix=None):
    found = sets_in(folder)
    if prefix:
        if prefix not in found:
            raise InfoError("no %s.info with %s_0000.dat in %s (sets there: %s)"
                            % (prefix, prefix, folder, ", ".join(found) or "none"))
        return prefix
    for p in PREFERRED:
        if p in found:
            return p
    if len(found) == 1:
        return found[0]
    raise InfoError("%s in %s: give --prefix" % ("several sets (%s)" % ", ".join(found) if found
                                                 else "no LHAPDF set (NAME.info with NAME_0000.dat)", folder))


def members(folder, prefix):
    """The NNNN of prefix_NNNN.dat, sorted."""
    return sorted(int(m.group(1)) for m in (re.match(re.escape(prefix) + r"_(\d{4})\.dat$", n)
                                            for n in os.listdir(folder)) if m)


def info_value(text, key):
    m = re.search(r"(?m)^%s:\s*(\S+)" % re.escape(key), text)
    return m.group(1) if m else None


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def check(folder, prefix=None, conf_level=None):
    """{"prefix", "members", "fixes": [(key, old, new, why)], "warnings": [...], "notes": [...]}."""
    folder = os.path.abspath(folder)
    prefix = choose(folder, prefix)
    with open(os.path.join(folder, prefix + ".info")) as f:
        text = f.read()
    idx = members(folder, prefix)
    fixes, warnings, notes = [], [], []

    def want(key, new, why):
        old = info_value(text, key)
        if old is None or num(old) is None or abs(num(old) - new) > 1e-6:
            fixes.append((key, old, new, why))

    n = len(idx)
    if idx != list(range(n)):
        missing = sorted(set(range(idx[-1] + 1)) - set(idx))
        warnings.append("members %s are missing: the .dat files are not 0000 ... %04d" % (missing, idx[-1]))
    want("NumMembers", n, "%d %s_NNNN.dat file(s) in the folder (DragonWell writes 59)" % (n, prefix))
    if n > 1 and n % 2 == 0:
        warnings.append("%d members: a Hessian set has 2N+1 (central + N pairs)" % n)

    cfg_path = os.path.join(folder, "Config.yml")
    cfg = chk.yaml_subset(cfg_path) if os.path.isfile(cfg_path) else None
    if cfg is None:
        notes.append("no Config.yml in the folder: the masses and the QCD order cannot be checked. DragonWell writes "
                     "MCharm 1.3, MBottom 4.75, MTop 172 and OrderQCD 2 whatever the run used; ask the user for them")
    else:
        qcd = cfg.get("QCDParameter") or {}
        for key, label in (("mc", "MCharm"), ("mb", "MBottom"), ("mt", "MTop")):
            v = num(qcd.get(key))
            if v is not None:
                want(label, v, "%s of Config.yml" % key)
        for key, label in (("EvolveOrder", "OrderQCD"), ("AlphaSOrder", "AlphaS_OrderQCD")):
            v = num(qcd.get(key))
            if v is not None:
                want(label, int(round(v)) - 1, "%s %d of Config.yml (HOPPET loops) - 1" % (key, int(round(v))))
        mc, mb, qini = num(qcd.get("mc")), num(qcd.get("mb")), num(qcd.get("Qini"))
        qmin = num(info_value(text, "QMin")) or QMIN
        if qini is not None and abs(qini - qmin) > 1e-6:
            warnings.append("Qini = %g in Config.yml but the .dat grid starts at QMin = %g (DragonWell's fixed grid): "
                            "this cannot be corrected in the .info" % (qini, qmin))
        for label, v, split in (("mc", mc, SPLITS[0]), ("mb", mb, SPLITS[1])):
            if v is not None and qmin < v < 1e5 and abs(v - split) > 1e-6:
                warnings.append("%s = %g lies inside DragonWell's Q grid, which is split at %g GeV, not at %s: the "
                                "threshold falls inside a subgrid of the .dat files (not correctable in the .info)"
                                % (label, v, split, label))
        tol = num((cfg.get("ErrorSet") or {}).get("Tolerance"))
        if conf_level is None and n > 1 and tol is not None and abs(tol - 100) > 1e-9:
            warnings.append("ErrorConfLevel %s but Tolerance is %g (CTEQ's 90 %% CL is 100): give --conf-level"
                            % (info_value(text, "ErrorConfLevel"), tol))
        elif conf_level is None and n > 1:
            notes.append("ErrorConfLevel %s kept (DragonWell's fixed value%s)"
                         % (info_value(text, "ErrorConfLevel"), "; Tolerance 100, CTEQ's 90 % CL" if tol else ""))
    if conf_level is not None:
        want("ErrorConfLevel", conf_level, "--conf-level")
    if n == 1:
        notes.append("one member only (a fit's central PDF): ErrorType and ErrorConfLevel do not apply")
    return {"folder": folder, "prefix": prefix, "members": n, "fixes": fixes, "warnings": warnings, "notes": notes,
            "info": text}


def corrected(text, fixes):
    for key, old, new, _ in fixes:
        line = FORMATS[key] % new
        if old is None:
            text = text.rstrip("\n") + "\n" + line + "\n"
        else:
            text = re.sub(r"(?m)^%s:.*$" % re.escape(key), line.replace("\\", "\\\\"), text, count=1)
    return text


def fix(folder, prefix=None, name=None, out=None, conf_level=None):
    r = check(folder, prefix, conf_level)
    folder, prefix = r["folder"], r["prefix"]
    if name is None:
        base = re.sub(r"[^A-Za-z0-9_.-]", "_", os.path.basename(folder))
        name = base if prefix != "mypdf_bestfit" or "newpdf" not in sets_in(folder) else base + "_bestfit"
    if not re.match(r"^[A-Za-z0-9_.+-]+$", name):
        raise InfoError("--name may contain only letters, digits and _ . + -")
    dest = os.path.join(os.path.abspath(out) if out else folder, name)
    if os.path.abspath(dest) == folder:
        raise InfoError("the corrected set must go to a new folder, not %s itself" % folder)
    if os.path.exists(dest):
        shutil.rmtree(dest)
    os.makedirs(dest)
    with open(os.path.join(dest, name + ".info"), "w") as f:
        f.write(corrected(r["info"], r["fixes"]))
    for i in members(folder, prefix):
        shutil.copy2(os.path.join(folder, "%s_%04d.dat" % (prefix, i)), os.path.join(dest, "%s_%04d.dat" % (name, i)))
    r["dest"], r["name"] = dest, name
    return r


def report(r, fixed=False):
    lines = ["%s/%s.info: %d member(s)" % (r["folder"], r["prefix"], r["members"])]
    if r["fixes"]:
        lines.append("Wrong in DragonWell's .info%s:" % (" (corrected in the new set)" if fixed else ""))
        lines += ["  %s: %s -> %s  (%s)" % (k, o if o is not None else "missing", ("%g" % n) if isinstance(n, float) else n, w)
                  for k, o, n, w in r["fixes"]]
    else:
        lines.append("The .info agrees with the folder (NumMembers, masses, QCD order).")
    lines += ["warning: " + w for w in r["warnings"]]
    lines += ["note: " + n for n in r["notes"]]
    if fixed:
        lines.append("Corrected LHAPDF set: %s (%s.info and %d .dat copied; DragonWell's files unchanged)"
                     % (r["dest"], r["name"], r["members"]))
    elif r["fixes"]:
        lines.append("To write a corrected set: active-dw-info fix %s" % r["folder"])
    return lines


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for cmd in ("check", "fix"):
        p = sub.add_parser(cmd)
        p.add_argument("folder")
        p.add_argument("--prefix", help="the set's file prefix (default: newpdf, then mypdf_bestfit, or the only one)")
        p.add_argument("--conf-level", type=float, help="ErrorConfLevel (DragonWell writes 90)")
        if cmd == "fix":
            p.add_argument("--name", help="name of the corrected set (default: the folder's name)")
            p.add_argument("--out", help="folder in which <name>/ is written (default: the run folder)")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "check":
            r = check(a.folder, a.prefix, a.conf_level)
            print("\n".join(report(r)))
            return 1 if r["fixes"] or r["warnings"] else 0
        r = fix(a.folder, a.prefix, a.name, a.out, a.conf_level)
        print("\n".join(report(r, fixed=True)))
        return 0
    except (InfoError, OSError, ValueError) as e:
        print("ERROR: %s" % e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
