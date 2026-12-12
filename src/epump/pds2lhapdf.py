#!/usr/bin/env python3
"""
Convert a set of CTEQ .pds tables (central + eigenvector members) into an LHAPDF set.

    python3 pds2lhapdf.py SET_DIR --prefix CT18ev --name CT18up [--out DIR] [--cl 90]
    python3 pds2lhapdf.py LIST.txt --name CT18up            LIST.txt: one .pds path per line, in member order
    python3 pds2lhapdf.py ... --as-dragonwell                the .info exactly as DragonWell writes it

This is a port of DragonWell's p2lFullSet (util/p2lFullSet.C ->
HoppetInterface::OutputLHAPDFTable in its CTEQ-input mode, with pdsReader), so nothing is
computed here that DragonWell does not compute:
  - the PDFs of each member are pdsReader::xfxQ of its .pds table (CTEQ's interpolation,
    src/epump/l2_dta.py) on DragonWell's fixed x grid and its three Q subgrids
    (1.295-1.3, 1.3-4.75, 4.75-1e5 GeV), written with the same format ("%14.6E");
  - AlphaS_MZ is the alpha_s(MZ) of the .pds header, and AlphaS_Vals is
    pdsReader::CT14Alphas(Q), the alpha_s table of the .pds file interpolated at AlphaS_Qs.
    The "For info file" section of the CTEQ .txt files is never read: its AlphaS_Vals hold
    one constant per Q subgrid, the alpha_s at the top of that subgrid.

The .dat files are the same as DragonWell's. The .info differs only where DragonWell writes
fixed values; here they come from the set itself (--as-dragonwell writes DragonWell's):
  NumMembers       the number of members given (DragonWell: always 59)
  MUp ... MTop     the quark masses of the .pds header (DragonWell: 0.001, 0.001, 0.2, 1.3, 4.75, 172);
                   mc, mb, mt from DragonWell's Config.yml instead when there is one (--config, or
                   Config.yml beside the .pds files), or from --mc/--mb/--mt. DragonWell's .pds headers
                   always say 1.3, 4.75 and 172, whatever masses the fit used.
  OrderQCD, AlphaS_OrderQCD   the order of the .pds header minus one (DragonWell: 2)
  ErrorConfLevel   --cl (default 90, as DragonWell)
  AlphaS_Vals      from the central member (DragonWell: from the last member, because each
                   member rewrites the .info)

Writes OUT/NAME/NAME.info and NAME_0000.dat, NAME_0001.dat, ... Only the standard library.
"""
import argparse
import datetime
import glob
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))       # src/epump in aCtive
sys.path.insert(0, HERE)
CORE = os.path.join(os.path.dirname(HERE), "core")
if os.path.isfile(os.path.join(CORE, "memory.py")):
    sys.path.insert(1, CORE)
import l2_dta  # noqa: E402

# The x grid and the Q subgrids of DragonWell's HoppetInterface::OutputLHAPDFTable, verbatim.
XGRID = [
    9.261360E-10, 1.131185E-09, 1.381633E-09, 1.687530E-09, 2.061154E-09, 2.517499E-09, 3.074880E-09, 3.755667E-09,
    4.587182E-09, 5.602796E-09, 6.843271E-09, 8.358390E-09, 1.020896E-08, 1.246925E-08, 1.522998E-08, 1.860194E-08,
    2.272046E-08, 2.775083E-08, 3.389494E-08, 4.139938E-08, 5.056531E-08, 6.176061E-08, 7.543458E-08, 9.213601E-08,
    1.125352E-07, 1.374508E-07, 1.678828E-07, 2.050525E-07, 2.504516E-07, 3.059023E-07, 3.736299E-07, 4.563526E-07,
    5.573904E-07, 6.807981E-07, 8.315287E-07, 1.015631E-06, 1.240495E-06, 1.515144E-06, 1.850601E-06, 2.260329E-06,
    2.760773E-06, 3.372015E-06, 4.118589E-06, 5.030456E-06, 6.144212E-06, 7.504558E-06, 9.166088E-06, 1.119548E-05,
    1.367420E-05, 1.670170E-05, 2.039950E-05, 2.491601E-05, 3.043248E-05, 3.717032E-05, 4.539993E-05, 5.545160E-05,
    6.772874E-05, 8.272407E-05, 1.010394E-04, 1.234098E-04, 1.507331E-04, 1.841058E-04, 2.248673E-04, 2.746536E-04,
    3.354626E-04, 4.097350E-04, 5.004514E-04, 6.112528E-04, 7.465858E-04, 9.118820E-04, 1.113775E-03, 1.360368E-03,
    1.661557E-03, 2.029431E-03, 2.478752E-03, 3.027555E-03, 3.697864E-03, 4.516581E-03, 5.516564E-03, 6.737947E-03,
    8.229747E-03, 1.005184E-02, 1.227734E-02, 1.499558E-02, 1.831564E-02, 2.237077E-02, 2.732372E-02, 3.337327E-02,
    4.076220E-02, 4.978707E-02, 6.081006E-02, 7.427358E-02, 9.071795E-02, 1.108032E-01, 1.353353E-01, 1.446652E-01,
    1.546383E-01, 1.652989E-01, 1.766944E-01, 1.888756E-01, 2.018965E-01, 2.158151E-01, 2.306932E-01, 2.465970E-01,
    2.635971E-01, 2.817693E-01, 3.011942E-01, 3.219583E-01, 3.441538E-01, 3.678794E-01, 3.932407E-01, 4.203504E-01,
    4.493290E-01, 4.803053E-01, 5.134171E-01, 5.488116E-01, 5.611440E-01, 5.737534E-01, 5.866462E-01, 5.998287E-01,
    6.133075E-01, 6.270891E-01, 6.411804E-01, 6.555883E-01, 6.703200E-01, 6.853828E-01, 7.007840E-01, 7.165313E-01,
    7.326325E-01, 7.490954E-01, 7.659283E-01, 7.831395E-01, 8.007374E-01, 8.187308E-01, 8.248179E-01, 8.309504E-01,
    8.371284E-01, 8.433524E-01, 8.496227E-01, 8.559395E-01, 8.623034E-01, 8.687145E-01, 8.751733E-01, 8.816802E-01,
    8.882354E-01, 8.948393E-01, 9.014924E-01, 9.081949E-01, 9.149472E-01, 9.217498E-01, 9.286029E-01, 9.355070E-01,
    9.424624E-01, 9.494695E-01, 9.518168E-01, 9.541699E-01, 9.565287E-01, 9.588935E-01, 9.612640E-01, 9.636404E-01,
    9.660227E-01, 9.684109E-01, 9.708050E-01, 9.732050E-01, 9.756110E-01, 9.780229E-01, 9.804407E-01, 9.828646E-01,
    9.852944E-01, 9.877302E-01, 9.889504E-01, 9.901721E-01, 9.913953E-01, 9.926200E-01, 9.938462E-01, 9.950739E-01,
    9.963031E-01, 9.975339E-01, 9.987662E-01, 1.000000E+00,
]

QSUB1 = [
    1.295000E+00, 1.296656E+00, 1.298323E+00, 1.300000E+00 - 1e-15,
]

QSUB2 = [
    1.300000E+00 + 1e-15, 1.368242E+00, 1.454507E+00, 1.564755E+00, 1.707516E+00, 1.895298E+00, 2.146972E+00, 2.491923E+00,
    2.977567E+00, 3.683559E+00, 4.750000E+00 - 1e-15,
]

QSUB3 = [
    4.750000E+00 + 1e-15, 5.061854E+00, 5.408199E+00, 5.793870E+00, 6.224518E+00, 6.706769E+00, 7.248423E+00, 7.858693E+00,
    8.548497E+00, 9.330833E+00, 1.022123E+01, 1.123831E+01, 1.240454E+01, 1.374706E+01, 1.529891E+01, 1.710042E+01,
    1.920110E+01, 2.166202E+01, 2.455891E+01, 2.798620E+01, 3.206225E+01, 3.693635E+01, 4.279787E+01, 4.988856E+01,
    5.851898E+01, 6.909086E+01, 8.212734E+01, 9.831471E+01, 1.185599E+02, 1.440707E+02, 1.764687E+02, 2.179489E+02,
    2.715086E+02, 3.412769E+02, 4.329957E+02, 5.547267E+02, 7.179028E+02, 9.389066E+02, 1.241469E+03, 1.660352E+03,
    2.247073E+03, 3.078914E+03, 4.273266E+03, 6.010798E+03, 8.573365E+03, 1.240693E+04, 1.822752E+04, 2.720251E+04,
    4.126543E+04, 6.367217E+04, 1.000000E+05,
]
FLAVORS = list(range(-5, 6))                             # LHAPDF codes; 0 is written as 21
FLAVOR_LINE = "            -5            -4            -3            -2            -1            21             1             2             3             4             5"


def e14(v):
    return "%14.6E" % v


def write_dat(path, pdf, central):
    """One member: HoppetInterface::OutputLHAPDFTable, the .dat part."""
    out = ["PdfType: %s" % ("central" if central else "error"), "Format: lhagrid1"]
    xline = "".join(e14(x) for x in XGRID)
    for qs in (QSUB1, QSUB2, QSUB3):
        out += ["---", xline, "".join(e14(q) for q in qs), FLAVOR_LINE]
        for x in XGRID:
            for q in qs:
                out.append("".join(e14(pdf.xfxq(f, x, q)) for f in FLAVORS))
    out.append("---")
    with open(path, "w") as f:
        f.write("\n".join(out) + "\n")


def alphas_qs():
    """The AlphaS_Qs of DragonWell: the three subgrids joined at 1.3 and 4.75."""
    qs = [q for q in QSUB1[:-1]] + [QSUB1[-1] + 1e-15]
    for i in range(1, len(QSUB2)):
        qs.append(QSUB2[i] if i != len(QSUB2) - 1 else QSUB2[i] + 1e-15)
    qs += QSUB3[1:]
    return qs


def bracket(name, values):
    return "%s: [%13.6E," % (name, values[0]) + "".join("%14.6E," % v for v in values[1:-1]) + "%14.6E]" % values[-1]


def config_masses(path):
    """mc, mb, mt of the QCDParameter block of a DragonWell Config.yml ({} when absent)."""
    out, inside = {}, False
    with open(path) as f:
        for line in f:
            text = line.split("#", 1)[0].rstrip()
            if not text.strip():
                continue
            if not text.startswith((" ", "\t")):
                inside = text.strip() == "QCDParameter:"
                continue
            m = re.match(r"^\s+(mc|mb|mt)\s*:\s*([0-9.eE+-]+)\s*$", text)
            if inside and m:
                out[m.group(1)] = float(m.group(2))
    return out


def masses_of(central, override=None):
    """(mu, md, ms, mc, mb, mt): the .pds header, with mc/mb/mt replaced by `override`."""
    m = list(central.amass[1:7]) if central.amass[1] is not None else [0.001, 0.001, 0.2, 1.3, 4.75, 172.0]
    for k, i in (("mc", 3), ("mb", 4), ("mt", 5)):
        if override and override.get(k) is not None:
            m[i] = override[k]
    return tuple(m)


def info_text(central, alphas_pdf, members, cl, as_dragonwell, override=None):
    """HoppetInterface::OutputLHAPDFTable, the .info part."""
    if as_dragonwell:
        nmem, order, masses, cl = 59, 2, (0.001, 0.001, 0.2, 1.3, 4.75, 172.0), 90
    else:
        nmem = members
        order = int(round(central.order)) - 1 if central.order else 2
        masses = masses_of(central, override)
    qs = alphas_qs()
    lines = [
        "SetDesc: ''", "Authors:", "Reference: arXiv:22xx.xxxxx", "Format: lhagrid1",
        "DataVersion:     1", "NumMembers: %5d" % nmem, "SetIndex: 14000",
        "Flavors: [-5, -4, -3, -2, -1, 21, 1, 2, 3, 4, 5]", "OrderQCD: %5d" % order,
        "FlavorScheme: variable", "NumFlavors: 5", "ErrorType: hessian",
        "ErrorConfLevel: %s" % ("%g" % cl), "ForcePositive: 0",
        "XMin:" + e14(XGRID[0]), "XMax:" + e14(XGRID[-1]),
        "QMin:" + e14(QSUB1[0]), "QMax:" + e14(QSUB3[-1]),
        "MZ:  91.1876",
        "MUp: %8.4f" % masses[0], "MDown: %8.4f" % masses[1], "MStrange: %8.4f" % masses[2],
        "MCharm: %8.4f" % masses[3], "MBottom: %8.4f" % masses[4], "MTop: %7.3f" % masses[5],
        "AlphaS_MZ:  %.6f" % central.alfaq, "AlphaS_OrderQCD: %5d" % order, "AlphaS_Type: ipol",
        bracket("AlphaS_Qs", qs), bracket("AlphaS_Vals", [alphas_pdf.ct14alphas(q) for q in qs]),
        bracket("xs", XGRID),
    ]
    return "\n".join(lines) + "\n"


def find_members(source, prefix):
    """The .pds files in member order: from a list file, or PREFIX.00.pds, .01, ... in a folder."""
    if os.path.isfile(source):
        base = os.path.dirname(os.path.abspath(source))
        paths = []
        with open(source) as f:
            for tok in f.read().split():
                paths.append(tok if os.path.isabs(tok) else os.path.join(base, tok))
        return paths
    if not os.path.isdir(source):
        raise SystemExit("error: %s is neither a list of .pds files nor a folder" % source)
    if not prefix:
        found = sorted({re.sub(r"\.\d+\.pds$", "", os.path.basename(p)) for p in glob.glob(os.path.join(source, "*.[0-9]*.pds"))})
        if len(found) != 1:
            raise SystemExit("error: give --prefix (prefixes in %s: %s)" % (source, ", ".join(found) or "none"))
        prefix = found[0]
    by_index = {}
    for p in glob.glob(os.path.join(source, prefix + ".*.pds")):
        m = re.match(re.escape(prefix) + r"\.(\d+)\.pds$", os.path.basename(p))
        if m:
            by_index[int(m.group(1))] = p
    if not by_index:
        raise SystemExit("error: no %s.NN.pds files in %s" % (prefix, source))
    n = max(by_index) + 1
    missing = [i for i in range(n) if i not in by_index]
    if missing:
        raise SystemExit("error: members %s of %s are missing in %s" % (missing, prefix, source))
    return [by_index[i] for i in range(n)]


def notes_for(central, pdfs, n, masses=None):
    """Warnings about what DragonWell's fixed grid and the set may not match."""
    notes = []
    if n % 2 == 0:
        notes.append("%d members: a Hessian set has 2N+1 (central + N pairs)" % n)
    mc, mb = (masses[3], masses[4]) if masses else (central.amass[4], central.amass[5])
    if mc is not None and abs(mc - 1.3) > 1e-6 and QSUB1[0] < mc < QSUB3[-1]:
        notes.append("mc = %g lies inside DragonWell's Q grid, which is split at 1.3 GeV, "
                     "not at mc: the charm threshold falls inside a subgrid" % mc)
    if mb is not None and abs(mb - 4.75) > 1e-6 and QSUB1[0] < mb < QSUB3[-1]:
        notes.append("mb = %g lies inside DragonWell's Q grid, which is split at 4.75 GeV, "
                     "not at mb: the bottom threshold falls inside a subgrid" % mb)
    if central.qini > QSUB1[0] + 1e-9:
        notes.append("the .pds tables start at Q = %g GeV, above the grid's QMin = %g: the lowest Q are extrapolated"
                     % (central.qini, QSUB1[0]))
    if any(abs(p.alfaq - central.alfaq) > 1e-12 or p.als != central.als for p in pdfs[1:]):
        notes.append("the members do not all have the same alpha_s table; the .info has the central member's")
    return notes


def dragonwell_differences(central, n, a, override=None):
    """Where this .info differs from the one DragonWell's p2lFullSet writes for the same tables."""
    if a.as_dragonwell:
        return ["as DragonWell: NumMembers 59%s, masses 1.3/4.75/172, OrderQCD 2"
                % ("" if n == 59 else " although the set has %d members (LHAPDF will look for missing members)" % n)]
    diffs = []
    if n != 59:
        diffs.append("NumMembers %d (DragonWell writes 59)" % n)
    masses = masses_of(central, override)
    for label, k, dw in (("MCharm", 3, 1.3), ("MBottom", 4, 4.75), ("MTop", 5, 172.0)):
        v = masses[k]
        if v is not None and abs(v - dw) > 1e-6:
            diffs.append("%s %g (DragonWell writes %g)" % (label, v, dw))
    order = int(round(central.order)) - 1 if central.order else 2
    if order != 2:
        diffs.append("OrderQCD %d (DragonWell writes 2)" % order)
    if a.cl != 90:
        diffs.append("ErrorConfLevel %g (DragonWell writes 90)" % a.cl)
    if not diffs:
        return ["same .info as DragonWell's p2lFullSet"]
    return ["differs from DragonWell's p2lFullSet, which writes fixed values: " + "; ".join(diffs)]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1], formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog="Port of DragonWell's p2lFullSet. See docs/pds_to_lhapdf.md.")
    ap.add_argument("source", help="folder with PREFIX.NN.pds, or a text file listing the .pds files in member order")
    ap.add_argument("--prefix", help="file prefix in the folder, e.g. CT18ev (found when there is only one)")
    ap.add_argument("--name", required=True, help="name of the LHAPDF set")
    ap.add_argument("--out", default=".", help="folder in which the set folder NAME/ is written (default: here)")
    ap.add_argument("--cl", type=float, default=90.0, help="ErrorConfLevel of the .info (default 90, CTEQ)")
    ap.add_argument("--config", help="DragonWell Config.yml of the fit: mc, mb, mt from it (default: Config.yml beside the .pds files, if any)")
    ap.add_argument("--mc", type=float, help="charm mass for the .info (instead of the .pds header)")
    ap.add_argument("--mb", type=float, help="bottom mass for the .info")
    ap.add_argument("--mt", type=float, help="top mass for the .info")
    ap.add_argument("--as-dragonwell", action="store_true", help="write DragonWell's fixed .info values (for comparisons)")
    ap.add_argument("--force", action="store_true", help="overwrite an existing set folder")
    a = ap.parse_args(argv)
    if not re.match(r"^[A-Za-z0-9_.+-]+$", a.name):
        raise SystemExit("error: --name may contain only letters, digits and _ . + -")
    paths = find_members(a.source, a.prefix)
    for p in paths:
        if not os.path.isfile(p):
            raise SystemExit("error: %s not found" % p)
    setdir = os.path.join(os.path.abspath(a.out), a.name)
    if os.path.exists(setdir) and os.listdir(setdir) and not a.force:
        raise SystemExit("error: %s exists; use --force to overwrite it" % setdir)
    os.makedirs(setdir, exist_ok=True)
    config = a.config
    if config is None:
        beside = os.path.join(os.path.dirname(os.path.abspath(paths[0])), "Config.yml")
        config = beside if os.path.isfile(beside) else None
    override, source = {}, "the .pds header"
    if config:
        if not os.path.isfile(config):
            raise SystemExit("error: %s not found" % config)
        override = config_masses(config)
        if override:
            source = config
    for k in ("mc", "mb", "mt"):
        if getattr(a, k) is not None:
            override[k] = getattr(a, k)
            source = "the command line" if not config else source + " and the command line"
    started, t0 = datetime.datetime.now(), time.time()
    pdfs = [l2_dta.PdsPDF(p) for p in paths]
    central = pdfs[0]
    if central.fmt < 11:
        raise SystemExit("error: %s has an older .pds format without alpha_s values" % paths[0])
    for i, (p, pdf) in enumerate(zip(paths, pdfs)):
        write_dat(os.path.join(setdir, "%s_%04d.dat" % (a.name, i)), pdf, i == 0)
        print("  member %2d  %s" % (i, os.path.basename(p)), flush=True)
    alphas_pdf = pdfs[-1] if a.as_dragonwell else central
    with open(os.path.join(setdir, a.name + ".info"), "w") as f:
        f.write(info_text(central, alphas_pdf, len(pdfs), a.cl, a.as_dragonwell, override))
    masses = (0.001, 0.001, 0.2, 1.3, 4.75, 172.0) if a.as_dragonwell else masses_of(central, override)
    notes = notes_for(central, pdfs, len(pdfs), None if a.as_dragonwell else masses)
    header = (central.amass[4], central.amass[5], central.amass[6])
    if not a.as_dragonwell and override and any(abs(x - y) > 1e-6 for x, y in zip(masses[3:], header)):
        notes.append("the .pds headers say mc = %g, mb = %g, mt = %g (DragonWell writes these for every fit); "
                     "the .info has the masses of %s" % (header + (source,)))
    elif not a.as_dragonwell and not override and header == (1.3, 4.75, 172.0):
        notes.append("masses from the .pds header (1.3, 4.75, 172). DragonWell writes these whatever the fit used: "
                     "for a DragonWell set give --config <its Config.yml> or --mc/--mb/--mt")
    seconds = round(time.time() - t0, 1)
    print("LHAPDF set: %s  (%d members, alpha_s(MZ) = %.6f, mc = %g, mb = %g, mt = %g from %s)"
          % (setdir, len(pdfs), central.alfaq, masses[3], masses[4], masses[5],
             "DragonWell's fixed values" if a.as_dragonwell else source))
    print("ErrorConfLevel: %g%%%s" % (90 if a.as_dragonwell else a.cl,
          " (DragonWell's fixed value)" if a.as_dragonwell else
          " (--cl; CTEQ sets are 90% CL)" if a.cl == 90 else " (--cl; CTEQ sets are 90% CL, this is not)"))
    for line in dragonwell_differences(central, len(pdfs), a, override):
        print(line)
    for n in notes:
        print("note: " + n)
    record(paths, setdir, a, len(pdfs), central, notes, started, seconds)
    return 0


def record(paths, setdir, a, n, central, notes, started, seconds):
    """Record the run in the project memory; never changes the result."""
    try:
        import memory
    except ImportError:
        return
    try:
        inputs = [memory.file_entry("set_dir", os.path.dirname(os.path.abspath(paths[0])))]
        outputs = [memory.file_entry("lhapdf_info", os.path.join(setdir, a.name + ".info"))]
        metrics = [{"dataset": None, "quantity": "members", "point": None, "value": n},
                   {"dataset": None, "quantity": "alphas_mz", "point": None, "value": central.alfaq}]
        rec = memory.record_run("pds2lhapdf", "ok", inputs, outputs, metrics, None,
                                ["pds2lhapdf.py", a.source, "--name", a.name] + (["--as-dragonwell"] if a.as_dragonwell else []),
                                started, seconds, output_dir=setdir, extra={"notes": notes})
        print("[memory] %s %s" % ("already recorded as" if rec.get("duplicate") else "recorded", rec["id"]))
    except Exception as e:  # noqa: BLE001
        print("[memory] not recorded: %s" % e)


if __name__ == "__main__":
    sys.exit(main())
