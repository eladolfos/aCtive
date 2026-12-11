#!/usr/bin/env python3
"""
DragonWell parametrizations: see which functional form each flavor uses, and take the parametrization of some
flavors from another Parameters.yml (an example of the group's, or a file the user gives) without writing any value
by hand.

    active-dw-param show <run folder | Parameters.yml | example name>
    active-dw-param examples                      the group's example files on MSU HPCC and their forms
    active-dw-param take <run folder | Parameters.yml> --from <file or example> --flavor gluon [--flavor dmu ...]
                         [--out new.yml]

`take` copies, for each flavor named, from the source into the target: its ShapeMatch line (functional form and
linked parameters), its CentralValue line (momentum, B0, values of a1..a15) and the Parameter lines of the ids it
links (start, step, limits). dmu and dpu build the same dbar and ubar, so naming one takes both. Parameters that only
the replaced flavors used, and that nothing uses afterwards, are removed. Every other line of the target, comments
included, stays as it is. The result is checked like `active-run check`.

--from is a path, or the name of one of the group's examples (Parameters_072.yml, ...), read over the open SSH
connection from /mnt/research/CT25NLO/software/DragonWell_v1.0.2.e/Examples/Parameters/ on MSU HPCC.
The functional forms: docs/dragonwell_parametrizations.md. Standard library only.
"""
import argparse
import os
import re
import shlex
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import check_runfolder as chk  # noqa: E402

EXAMPLES = "/mnt/research/CT25NLO/software/DragonWell_v1.0.2.e/Examples/Parameters"
LINE = re.compile(r"^(\s*-\s*parameter:\s*)\[\s*([^,\]]+?)\s*,(.*)$")


class ParamError(Exception):
    pass


# --------------------------------------------------------------------------- reading

def blocks(text):
    """{top-level key: [line numbers of its '- parameter:' lines]} and the line where each block starts."""
    lines = text.splitlines(True)
    out, start, key = {}, {}, None
    for n, line in enumerate(lines):
        if line.strip() and not line[0].isspace() and not line.lstrip().startswith("#"):
            key = line.split(":", 1)[0].strip()
            out.setdefault(key, [])
            start[key] = n
        elif key and LINE.match(line):
            out[key].append(n)
    return lines, out, start


def key_of(line):
    """The first item of a '- parameter: [first, ...]' line: the flavor, or the parameter id."""
    return LINE.match(line).group(2).strip()


def parse(text, label):
    """IFun, {flavor: (form, [15 ids])}, the flavors in order, and the line numbers of each block."""
    lines, bl, start = blocks(text)
    for k in ("Parameter", "ShapeMatch", "CentralValue"):
        if not bl.get(k):
            raise ParamError("%s has no %s block" % (label, k))
    m = re.search(r"^\s+IFun:\s*(-?\d+)", text, re.M)
    shape = {}
    for n in bl["ShapeMatch"]:
        m2 = re.match(r"\s*-\s*parameter:\s*\[\s*(\w+)\s*,\s*(-?\d+)\s*,\s*\[(.*)\]\s*\]", lines[n])
        if not m2:
            raise ParamError("%s line %d: cannot read the ShapeMatch line" % (label, n + 1))
        shape[m2.group(1)] = (int(m2.group(2)), [i.strip() for i in m2.group(3).split(",")])
    return {"ifun": m.group(1) if m else "1", "shape": shape, "order": [key_of(lines[n]) for n in bl["ShapeMatch"]],
            "lines": lines, "blocks": bl, "start": start}


def linked(ids):
    return [i for i in ids if i not in ("", "0")]


def read_source(name):
    """Text of a Parameters.yml: a local file, a run folder, or one of the group's examples on HPCC."""
    if os.path.isdir(name):
        name = os.path.join(name, "Parameters.yml")
    if os.path.isfile(name):
        with open(name) as f:
            return f.read(), os.path.abspath(name)
    if os.sep in name or not name.endswith((".yml", ".yaml")):
        raise ParamError("%s not found" % name)
    return remote("cat %s" % shlex.quote("%s/%s" % (EXAMPLES, name)), name), "%s/%s (MSU HPCC)" % (EXAMPLES, name)


def remote(command, what):
    """Run a command on MSU HPCC over the open SSH connection (as active-hpcc does)."""
    sys.path.insert(0, os.path.join(SRC, "epump"))
    import hpcc_epump as hp
    cfg = hp.load_config()
    if not hp.session_ok(cfg):
        raise ParamError("%s is one of the group's examples on MSU HPCC, but the SSH connection is not open.\n%s"
                         % (what, hp.login_hint(cfg)))
    r = hp.ssh(cfg, command, check=False, capture=True)
    if r.returncode != 0:
        raise ParamError("could not read %s on MSU HPCC (%s): %s" % (what, EXAMPLES, r.stdout.strip()[-300:]))
    return r.stdout


# --------------------------------------------------------------------------- show

def describe(text, label):
    p = parse(text, label)
    names = {key_of(p["lines"][n]): p["lines"][n].split(",")[1].strip() for n in p["blocks"]["Parameter"]}
    out = ["%s  (IFun %s)" % (label, p["ifun"]),
           "  %-6s %-6s  %-38s %s" % ("flavor", "form", "family", "linked parameters (ak = id name)")]
    for flavor in p["order"]:
        form, ids = p["shape"][flavor]
        family = chk.GFUNS[form][0] if form in chk.GFUNS else ("Fantomas" if p["ifun"] in ("999", "99901") else "?")
        links = " ".join("a%d=%s" % (k + 1, names.get(i, i)) for k, i in enumerate(ids) if i not in ("", "0"))
        out.append("  %-6s %-6s  %-38s %s" % (flavor, form, family, links))
    return "\n".join(out)


def cmd_show(a):
    text, label = read_source(a.target)
    print(describe(text, label))
    return 0


def cmd_examples(a):
    text = remote("cd %s && for f in *.yml; do echo \"=== $f\"; cat \"$f\"; done" % shlex.quote(EXAMPLES),
                  "the examples")
    print("The group's example parametrizations in %s (MSU HPCC):\n" % EXAMPLES)
    for part in text.split("=== ")[1:]:
        name, body = part.split("\n", 1)
        try:
            p = parse(body, name)
        except ParamError as e:
            print("  %-26s %s" % (name, e))
            continue
        print("  %-26s IFun %-5s %s" % (name, p["ifun"], ", ".join("%s %s" % (f, p["shape"][f][0]) for f in p["order"])))
    print("\nOne file in detail: active-dw-param show Parameters_072.yml")
    return 0


# --------------------------------------------------------------------------- take

def take(target_text, source_text, flavors, src_label="source", tgt_label="target"):
    """The target's text with the flavors' parametrization taken from the source, and a list of what changed."""
    t, s = parse(target_text, tgt_label), parse(source_text, src_label)
    if t["ifun"] != s["ifun"]:
        raise ParamError("the source has IFun %s and the target IFun %s: their flavors are built differently"
                         % (s["ifun"], t["ifun"]))
    flavors = list(dict.fromkeys(flavors))
    for f in ("dmu", "dpu"):                            # the sea forms come in pairs
        if f in flavors:
            other = "dpu" if f == "dmu" else "dmu"
            if other not in flavors and other in t["shape"]:
                flavors.append(other)
    for f in flavors:
        if f not in s["shape"]:
            raise ParamError("%s has no flavor %s (it has %s)" % (src_label, f, ", ".join(s["order"])))
        if f not in t["shape"]:
            raise ParamError("%s has no flavor %s (it has %s)" % (tgt_label, f, ", ".join(t["order"])))
    lines = list(t["lines"])
    report = []
    # ShapeMatch and CentralValue lines of each flavor
    for block in ("ShapeMatch", "CentralValue"):
        src = {key_of(s["lines"][n]): s["lines"][n] for n in s["blocks"][block]}
        for n in t["blocks"][block]:
            f = key_of(lines[n])
            if f in flavors:
                if f not in src:
                    raise ParamError("%s has no %s line for %s" % (src_label, block, f))
                lines[n] = src[f] if src[f].endswith("\n") else src[f] + "\n"
    for f in flavors:
        report.append("%s: form %s -> %s" % (f, t["shape"][f][0], s["shape"][f][0]))
    # Parameter lines: the source's for every id the taken flavors link
    s_par = {key_of(s["lines"][n]): s["lines"][n] for n in s["blocks"]["Parameter"]}
    t_par = {key_of(lines[n]): n for n in t["blocks"]["Parameter"]}
    new_ids = {i for f in flavors for i in linked(s["shape"][f][1])}
    kept_users = {i for f, (_, ids) in t["shape"].items() if f not in flavors for i in linked(ids)}
    for i in sorted(new_ids, key=int):
        if i not in s_par:
            raise ParamError("%s links parameter id %s but has no Parameter line for it" % (src_label, i))
        line = s_par[i] if s_par[i].endswith("\n") else s_par[i] + "\n"
        if i in t_par:
            if lines[t_par[i]].split() != line.split():
                report.append("parameter %s: %s -> %s" % (i, " ".join(lines[t_par[i]].split()[2:]),
                                                           " ".join(line.split()[2:])))
            lines[t_par[i]] = line
        else:
            report.append("parameter %s added: %s" % (i, " ".join(line.split()[2:])))
            t_par[i] = None
            lines.append(("insert", int(i), line))
        if i in kept_users:
            users = [f for f, (_, ids) in t["shape"].items() if f not in flavors and i in ids]
            last = [f for f in t["order"] if i in t["shape"][f][1]][-1]      # DragonWell: the last one sets the start
            report.append("note: parameter %s is also used by %s, which keeps its form; the fit starts it from the "
                          "CentralValue of %s (the last flavor in ShapeMatch that links it)"
                          % (i, ", ".join(users), last))
    # Parameters only the replaced flavors used, that nothing uses now
    old_ids = {i for f in flavors for i in linked(t["shape"][f][1])}
    drop = sorted(old_ids - new_ids - kept_users, key=int)
    for i in drop:
        report.append("parameter %s removed (only the replaced form used it): %s"
                      % (i, " ".join(lines[t_par[i]].split()[2:])))
        lines[t_par[i]] = None
    # put the new Parameter lines in id order inside the Parameter block
    inserts = sorted([x for x in lines if isinstance(x, tuple)], key=lambda x: x[1])
    body = [x for x in lines if not isinstance(x, tuple)]
    if inserts:
        par_rows = [n for n in t["blocks"]["Parameter"]]
        out = []
        for n, line in enumerate(body):
            if n in par_rows and line is not None:
                while inserts and inserts[0][1] < int(key_of(line)):
                    out.append(inserts.pop(0)[2])
            out.append(line)
            if n == par_rows[-1]:
                out.extend(x[2] for x in inserts)
                inserts = []
        body = out
    return "".join(x for x in body if x is not None), flavors, report


def cmd_take(a):
    target = a.target
    if os.path.isdir(target):
        if os.path.isfile(os.path.join(target, "manifest.json")):
            raise ParamError("%s has already run: one run folder is one run, make a new one" % target)
        target = os.path.join(target, "Parameters.yml")
    if not os.path.isfile(target):
        raise ParamError("%s not found" % target)
    with open(target) as f:
        target_text = f.read()
    source_text, src_label = read_source(a.source)
    text, flavors, report = take(target_text, source_text, a.flavor, src_label, target)
    out = os.path.abspath(a.out or target)
    if a.out and os.path.exists(out):
        raise ParamError("%s exists; choose a new file name" % out)
    with open(out, "w") as f:
        f.write(text)
    print("Took %s from %s\ninto %s" % (", ".join(flavors), src_label, out))
    for line in report:
        print("  " + line)
    # check the result like active-run check (the parametrization part)
    par = chk.yaml_subset(out)
    r = type("R", (), {})()
    r.errors, r.warnings, r.notes = [], [], []
    chk.check_parametrization(r, par, par.get("Parameter") or [])
    for n in r.notes:
        print(n.strip())
    for w in r.warnings:
        print("warning: " + w)
    if r.errors:
        print("The result has problems:\n  - " + "\n  - ".join(r.errors))
        return 1
    print(describe(text, os.path.basename(out)))
    if os.path.basename(out) == "Parameters.yml":
        print("\nCheck the run folder too:  active-run check %s --files folder" % os.path.dirname(out))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("show", help="the functional form and linked parameters of each flavor")
    s.add_argument("target")
    sub.add_parser("examples", help="the group's example parametrizations on MSU HPCC")
    t = sub.add_parser("take", help="take the parametrization of some flavors from another file")
    t.add_argument("target", help="a run folder (its Parameters.yml) or a Parameters.yml file")
    t.add_argument("--from", dest="source", required=True, help="a file, a run folder, or an example name")
    t.add_argument("--flavor", action="append", required=True, help="dv, uv, gluon, dmu, dpu, str, ... (repeat)")
    t.add_argument("--out", help="write a new file instead of changing the target")
    a = ap.parse_args(argv)
    try:
        return {"show": cmd_show, "examples": cmd_examples, "take": cmd_take}[a.cmd](a)
    except (ParamError, ValueError) as e:
        print("ERROR: %s" % e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
