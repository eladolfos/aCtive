#!/usr/bin/env python3
"""
DragonWell's programs, from the catalog DragonWell publishes on MSU HPCC: what each one does and how to run it.

    active-dw-programs list [--all]                 the programs of the image in use (--all: also newer ones)
    active-dw-programs find WORDS...                the programs that match a request (e.g. "convert fortran inp")
    active-dw-programs show PROGRAM                 its entry: usage, arguments, files, resources, what to check after
    active-dw-programs doc PROGRAM                  its guide (the doc of the DragonWell repository it names)
    active-dw-programs new PROGRAM FOLDER [--args "..."] [--input FILE ...] [--set KEY=VALUE ...]
                                                    a run folder for it (template dragonwell/program)

The catalog is PROGRAMS.json beside IMAGES.json (check_runfolder.DW_CATALOG), written in the DragonWell repository
(PROGRAMS.json, checked by scripts/check_programs.py) and copied to HPCC with the docs it names (src/docs/) by
DragonWell's scripts/publish_hpcc.py. A new DragonWell program needs only its entry and its doc there: aCtive finds
it, checks its run folder from the entry (check_runfolder.check_catalog_program) and records its runs, without a new
skill or template. Programs with a workflow of their own in aCtive (a fit, a chi2 scan, an error set and its .dta)
keep it: `new` points to it (WORKFLOWS).

The catalog is read over the SSH connection of `active-hpcc`; the last copy read is kept in
$ACTIVE_HOME/dragonwell_programs.json (check_runfolder reads it too) and the docs in $ACTIVE_HOME/dragonwell_docs/.
ACTIVE_DW_PROGRAMS=<local PROGRAMS.json> and ACTIVE_DW_DOCS=<local folder of docs, e.g. a DragonWell checkout>
replace HPCC (tests, a local copy). Standard library only.
"""
import argparse
import json
import os
import re
import shlex
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(SRC, "core"), os.path.join(SRC, "epump")]
import check_runfolder as chk  # noqa: E402

TEMPLATE = "dragonwell/program"
SOFTWARE = os.path.dirname(os.path.dirname(chk.DW_CATALOG))
DATA_BINDS = ["%s/src/Input" % SOFTWARE, "%s/src/pdf_sets" % SOFTWARE]
DATA_ENV = "LHAPDF_PDF_DIR=%s/src/pdf_sets" % SOFTWARE
# Programs with a workflow of their own in aCtive: (what to use, whether `new` refuses the generic folder)
WORKFLOWS = {
    "PDFFit_Minuit2": ("template dragonwell/fit (skill dragonwell): active-run new dragonwell/fit <folder>; loops "
                       "over masses, Qini or parametrizations: skill dragonwell-scan", True),
    "PDFChi2Scan": ("template dragonwell/chi2scan (skill dragonwell): active-run new dragonwell/chi2scan <folder>",
                    True),
    "PDFEVSet": ("skill dragonwell-errorset: active-dw-errorset new <folder> --from-fit <fit folder>", True),
    "PDFEVSetOnlydta": ("skill dragonwell-errorset: active-dw-errorset dta <folder> --from-errorset <error set>",
                        True),
    "p2lFullSet": ("aCtive's port, without HPCC: active-pds2lhapdf (skill pds-to-lhapdf); this program runs too",
                   False),
}


class ProgramError(Exception):
    pass


def home():
    return os.environ.get("ACTIVE_HOME") or os.path.join(os.path.expanduser("~"), ".active")


def cache_path():
    return os.path.join(home(), "dragonwell_programs.json")


def ssh_cat(path):
    """A file on HPCC through the open SSH connection, or None (no connection, no file)."""
    cfg_file = os.path.join(home(), "hpcc.json")
    if not os.path.isfile(cfg_file):
        return None
    try:
        import hpcc_epump as hp
        with open(cfg_file) as f:
            cfg = json.load(f)
        r = hp.ssh(cfg, "cat %s" % shlex.quote(path), check=False, capture=True)
        return r.stdout if r.returncode == 0 and r.stdout.strip() else None
    except (Exception, SystemExit):  # noqa: BLE001  (never stop a command because HPCC cannot be reached)
        return None


def parse(text):
    try:
        data = json.loads(text)
        programs = [p for p in data["programs"] if isinstance(p, dict) and p.get("name")]
    except (ValueError, KeyError, TypeError) as e:
        raise ProgramError("PROGRAMS.json cannot be read: %s" % e)
    return {p["name"]: p for p in programs}


def load_catalog():
    """({name: entry}, source): from ACTIVE_DW_PROGRAMS, from HPCC (kept as the cache), or from the cache."""
    local = os.environ.get("ACTIVE_DW_PROGRAMS")
    if local:
        with open(local) as f:
            return parse(f.read()), local
    text = ssh_cat(chk.DW_CATALOG)
    if text is not None:
        catalog = parse(text)
        try:
            os.makedirs(home(), exist_ok=True)
            with open(cache_path(), "w") as f:
                f.write(text)
        except OSError:
            pass
        return catalog, "HPCC"
    if os.path.isfile(cache_path()):
        with open(cache_path()) as f:
            return parse(f.read()), "the copy read last time (HPCC not reached)"
    raise ProgramError("no catalog of DragonWell programs: HPCC not reached and nothing read before (open the SSH "
                       "connection: active-hpcc status)")


def image_in_use():
    """(version or None, path or None) of the DragonWell image new run folders get."""
    try:
        import dragonwell_images as di
        images, _ = di.load_index()
        st = di.status(images, di.load_choice())
    except Exception:  # noqa: BLE001
        return None, None
    im = st.get("image")
    return (im["version"], im["path"]) if im else (None, None)


def has(entry, version):
    """True if the image `version` has the program (unknown version: True)."""
    v, first = chk.version_tuple(version) if version else None, chk.version_tuple(entry.get("since", ""))
    return v is None or first is None or v >= first


def get(catalog, name):
    if name in catalog:
        return catalog[name]
    low = {k.lower(): k for k in catalog}
    if name.lower() in low:
        return catalog[low[name.lower()]]
    raise ProgramError("%s is not in DragonWell's catalog of programs; known: %s (active-dw-programs find <words>)"
                       % (name, ", ".join(sorted(catalog))))


def score(entry, words):
    """How well an entry matches the words of a request: name and keywords count more than the summary."""
    keys = [entry["name"].lower()] + [k.lower() for k in entry.get("keywords", [])]
    summary = (entry.get("summary", "") + " " + entry.get("usage", "")).lower()
    s = 0
    for w in words:
        if any(w == k or (len(k) >= 3 and k in w) or (len(w) >= 3 and w in k) for k in keys):
            s += 2
        elif len(w) >= 3 and w in summary:
            s += 1
    return s


# --------------------------------------------------------------------------- commands

def line(entry, version):
    mark = "" if has(entry, version) else "   (needs image v%s or newer)" % entry["since"]
    return "  %-18s %s%s" % (entry["name"], entry.get("summary", ""), mark)


def cmd_list(show_all):
    catalog, source = load_catalog()
    version, _ = image_in_use()
    shown = [e for _, e in sorted(catalog.items(), key=lambda kv: kv[0].lower()) if show_all or has(e, version)]
    print("DragonWell programs (catalog: %s; image in use: %s)" % (source, version or "unknown"))
    for e in shown:
        print(line(e, version))
    hidden = len(catalog) - len(shown)
    if hidden:
        print("(%d more in newer images: active-dw-programs list --all)" % hidden)
    return 0


def cmd_find(words):
    catalog, _ = load_catalog()
    version, _ = image_in_use()
    words = [w.lower() for w in re.findall(r"[\w.+-]+", " ".join(words))]
    hits = sorted(((score(e, words), n.lower(), e) for n, e in catalog.items()), key=lambda t: (-t[0], t[1]))
    hits = [h for h in hits if h[0] > 0]
    if not hits:
        print("No DragonWell program matches %r. All of them: active-dw-programs list --all" % " ".join(words))
        return 1
    print("DragonWell programs for %r, best first:" % " ".join(words))
    for _, _, e in hits[:5]:
        print(line(e, version))
    print("Next: active-dw-programs show <program>")
    return 0


def cmd_show(name):
    catalog, source = load_catalog()
    e = get(catalog, name)
    version, _ = image_in_use()
    print("%s: %s" % (e["name"], e.get("summary", "")))
    print("  usage     : %s" % e.get("usage", e["name"]))
    for a in e.get("arguments") or []:
        print("  argument  : %s (%s%s)" % (a["name"], a.get("kind"), ", optional" if a.get("optional") else ""))
    if e.get("reads"):
        print("  reads     : %s (in the run folder)" % ", ".join(e["reads"]))
    print("  data      : %s" % ("the data, grids and LHAPDF sets on HPCC (mounted)" if e.get("data") else "none"))
    if e.get("outputs"):
        print("  writes    : %s" % ", ".join(e["outputs"]))
    print("  normal end: exit code %s" % " or ".join(str(c) for c in e.get("exit_ok") or [0]))
    r = e.get("resources") or {}
    print("  resources : CPUs %s, memory %s, time limit %s%s" % (r.get("cpus"), r.get("mem"), r.get("time"),
                                                         "" if r.get("slurm", True) else ", no SLURM"))
    print("  image     : v%s or newer%s" % (e.get("since"), "" if has(e, version) else
                                            "; the image in use, %s, does not have it" % version))
    print("  guide     : %s" % ("%s (active-dw-programs doc %s)" % (e["doc"], e["name"]) if e.get("doc") else
                                "none in DragonWell"))
    for a in e.get("after") or []:
        print("  after     : %s" % a)
    if e["name"] in WORKFLOWS:
        print("  in aCtive : %s" % WORKFLOWS[e["name"]][0])
    else:
        print("  in aCtive : active-dw-programs new %s <folder> --args \"...\" [--input <file>]" % e["name"])
    print("(catalog: %s)" % source)
    return 0


def cmd_doc(name):
    catalog, _ = load_catalog()
    e = get(catalog, name)
    if not e.get("doc"):
        raise ProgramError("%s has no guide in DragonWell: use its entry (active-dw-programs show %s)"
                           % (e["name"], e["name"]))
    base = os.path.basename(e["doc"])
    local = os.environ.get("ACTIVE_DW_DOCS")
    cache = os.path.join(home(), "dragonwell_docs", base)
    if local:
        path = next((p for p in (os.path.join(local, e["doc"]), os.path.join(local, base)) if os.path.isfile(p)), None)
        if path is None:
            raise ProgramError("%s not found in ACTIVE_DW_DOCS=%s" % (e["doc"], local))
        with open(path) as f:
            text = f.read()
    else:
        text = ssh_cat("%s/docs/%s" % (os.path.dirname(chk.DW_CATALOG), base))
        if text is not None:
            try:
                os.makedirs(os.path.dirname(cache), exist_ok=True)
                with open(cache, "w") as f:
                    f.write(text)
            except OSError:
                pass
        elif os.path.isfile(cache):
            with open(cache) as f:
                text = f.read()
        else:
            raise ProgramError("the guide %s cannot be read: HPCC not reached and no copy read before" % e["doc"])
    sys.stdout.write(text if text.endswith("\n") else text + "\n")
    return 0


def append_lines(path, lines):
    with open(path, "a") as f:
        f.write("\n# The data, grids and LHAPDF sets of DragonWell on HPCC (the program reads them)\n")
        f.writelines(l + "\n" for l in lines)


def new(name, folder, args="", inputs=(), sets=()):
    """A run folder for a program of the catalog; returns the lines to show the user."""
    import runfolder
    catalog, _ = load_catalog()
    e = get(catalog, name)
    if e["name"] in WORKFLOWS and WORKFLOWS[e["name"]][1]:
        raise ProgramError("%s has its own workflow in aCtive: %s" % (e["name"], WORKFLOWS[e["name"]][0]))
    for i in inputs:
        if not os.path.isfile(i):
            raise ProgramError("--input %s: not found" % i)
    if os.path.exists(folder):
        raise ProgramError("%s exists: one run folder is one run, choose a new folder name" % folder)
    try:
        runfolder.new(TEMPLATE, folder, (), from_run=True, image=True)
    except runfolder.UsageError as err:
        raise ProgramError(str(err))
    try:
        card = os.path.join(folder, runfolder.rc.CARD)
        r = e.get("resources") or {}
        for key, value in (("PROGRAM", e["name"]), ("ARGS", args), ("EXIT_OK", " ".join(str(c) for c in
                           e.get("exit_ok") or [0])), ("SLURM", "True" if r.get("slurm", True) else "False"),
                           ("CPUS", str(r.get("cpus", 1))), ("MEM", r.get("mem", "8G")),
                           ("TIME", r.get("time", "01:00:00"))):
            runfolder.set_card(card, key, value)
        if e.get("data"):
            append_lines(card, ["BIND    = %s" % b for b in DATA_BINDS] + ["ENV     = %s" % DATA_ENV])
        for i in inputs:
            shutil.copy2(i, os.path.join(folder, os.path.basename(i)))
        origin = os.path.join(folder, runfolder.ORIGIN)
        info = runfolder.load_json(origin)
        info["program"] = e["name"]
        with open(origin, "w") as f:
            json.dump(info, f, indent=1, sort_keys=True)
            f.write("\n")
        for item in sets:
            runfolder.apply_set(folder, item)
        sif = runfolder.rc.read_card(card)["SIF"]
        v = chk.image_version(sif)
        if v is not None and chk.version_tuple(e["since"]) and v < chk.version_tuple(e["since"]):
            raise ProgramError("the DragonWell image of the folder, %s, has no %s (v%s and newer): ask the user to "
                               "choose a newer one (active-dw-image list, active-dw-image use ...)"
                               % (sif, e["name"], e["since"]))
    except (runfolder.UsageError, runfolder.rc.CardError, OSError) as err:
        shutil.rmtree(folder, ignore_errors=True)
        raise ProgramError(str(err))
    except ProgramError:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    out = ["Run folder %s for DragonWell %s (template %s)" % (folder, e["name"], TEMPLATE)]
    if inputs:
        out.append("  copied in: %s" % ", ".join(os.path.basename(i) for i in inputs))
    if e.get("after"):
        out.append("After the run, check: " + "; ".join(e["after"]))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="DragonWell's programs, from its catalog on MSU HPCC.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("list", help="the programs of the image in use")
    s.add_argument("--all", action="store_true", help="also those of newer images")
    s = sub.add_parser("find", help="the programs that match a request")
    s.add_argument("words", nargs="+")
    s = sub.add_parser("show", help="one program's entry")
    s.add_argument("program")
    s = sub.add_parser("doc", help="one program's guide")
    s.add_argument("program")
    s = sub.add_parser("new", help="a run folder for a program")
    s.add_argument("program")
    s.add_argument("folder")
    s.add_argument("--args", default="", help="the program's arguments, as in its usage")
    s.add_argument("--input", action="append", default=[], help="a file to copy into the run folder (repeatable)")
    s.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", help="a run.in key (TIME, CPUS, ...)")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "list":
            return cmd_list(a.all)
        if a.cmd == "find":
            return cmd_find(a.words)
        if a.cmd == "show":
            return cmd_show(a.program)
        if a.cmd == "doc":
            return cmd_doc(a.program)
        for out in new(a.program, a.folder, a.args, a.input, a.set):
            print(out)
        import runfolder
        print()
        return 1 if runfolder.report(a.folder, "folder") else 0
    except (ProgramError, OSError) as e:
        print("ERROR: %s" % e)
        return 2


if __name__ == "__main__":
    sys.exit(main())
