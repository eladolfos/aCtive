"""
L2 sensitivity from the .dta and .pds files of a Hessian eigenvector set, in pure Python.

This is a line-by-line port of the ePump 2.0 C++ code that the container driver
L2FromDta uses, so both engines give the same numbers:
  - read_dta_chi2   <- dtaReader::ReadFile    (chi2 of each DATA SET in a .dta file)
  - PdsPDF          <- pdsReader::Initialize, PartonX12, Polint4F, xfxQ, Getf, CT14Alphas (.pds tables)
  - l2_sensitivity  <- EVsets::CalcL2Sensitivity(DataID, flavor, x, Q)

    L2 = sum_i dchi2_i * df_i / sqrt(sum_i df_i^2)
    dchi2_i = (chi2[2i+2] - chi2[2i+1]) / 2,  df_i = (f[2i+2] - f[2i+1]) / 2

Members are ordered central, 1+, 1-, 2+, 2-, ... (file suffixes .00, .01, .02, ...).
Flavor codes are ePump's (FittingHelper::DefineCombination): 0 gluon, 1 d, 2 u, 3 s, 4 c, 5 b,
negative = antiquark, 6 uv, 7 dv, 8 sv, ..., 21 Rs = (s+sbar)/(ubar+dbar). Only the standard
library is used.
"""
import math
import re

FLAVOR_NAMES = {0: "gluon", 1: "d", 2: "u", 3: "s", 4: "c", 5: "b", -1: "dbar", -2: "ubar",
                -3: "sbar", -4: "cbar", -5: "bbar", 6: "uv", 7: "dv", 8: "sv", 9: "ubouv",
                10: "dbodv", 11: "ubou", 12: "dbod", 13: "gluon5", 14: "uod", 15: "ubodb",
                16: "uvodv", 17: "dbou", 18: "ubod", 19: "dboub", 20: "dou", 21: "Rs"}

_HEADER = re.compile(r"^\s*DATA SET\s+(-?\d+)\s*; NORM Fac =\s*\S+\s*; # of pts =\s*(\d+)\s*; chi\^2 =\s*(\S+)\s*S=")


def read_dta_chi2(path):
    """[(data set ID, number of points, chi2)] in file order, from the 'DATA SET' header lines."""
    out = []
    with open(path, errors="replace") as f:
        for line in f:
            m = _HEADER.match(line)
            if m:
                out.append((int(m.group(1)), int(m.group(2)), float(m.group(3))))
    if not out:
        raise ValueError("%s: no 'DATA SET ... chi^2 =' lines (is it a CTEQ .dta file?)" % path)
    return out


class _Stream:
    """Emulates the C++ ifstream calls of pdsReader::Initialize (>> tokens and getline)."""

    def __init__(self, text):
        self.t, self.p = text, 0

    def getline(self):
        i = self.t.find("\n", self.p)
        line = self.t[self.p:] if i < 0 else self.t[self.p:i]
        self.p = len(self.t) if i < 0 else i + 1
        return line

    def token(self):
        n = len(self.t)
        while self.p < n and self.t[self.p] in " \t\r\n":
            self.p += 1
        s = self.p
        while self.p < n and self.t[self.p] not in " \t\r\n":
            self.p += 1
        return self.t[s:self.p]

    def num(self):
        return float(self.token())

    def int(self):
        return int(self.token())


def _polint4f(xa, ya, x):
    h1, h2, h3, h4 = xa[0] - x, xa[1] - x, xa[2] - x, xa[3] - x
    w = ya[1] - ya[0]; den = w / (h1 - h2); d1 = h2 * den; c1 = h1 * den
    w = ya[2] - ya[1]; den = w / (h2 - h3); d2 = h3 * den; c2 = h2 * den
    w = ya[3] - ya[2]; den = w / (h3 - h4); d3 = h4 * den; c3 = h3 * den
    w = c2 - d1; den = w / (h1 - h3); cd1 = h3 * den; cc1 = h1 * den
    w = c3 - d2; den = w / (h2 - h4); cd2 = h4 * den; cc2 = h2 * den
    w = cc2 - cd1; den = w / (h1 - h4); dd1 = h4 * den; dc1 = h1 * den
    if h3 + h4 < 0.0:
        return ya[3] + d3 + cd2 + dd1
    if h2 + h3 < 0.0:
        return ya[2] + d2 + cd1 + dc1
    if h1 + h2 < 0.0:
        return ya[1] + c2 + cd1 + dc1
    return ya[0] + c1 + cc1 + dc1


class PdsPDF:
    """One CTEQ .pds table (pdsReader)."""
    MXX, MXQ, MXF, MAXVAL = 310, 40, 6, 5
    XPOW, ONEP, NQVEC = 1.0 / 3.0, 1.00001, 4

    def __init__(self, path):
        with open(path) as f:
            s = _Stream(f.read())
        s.getline()
        line = s.getline()
        self.order, self.qalfa, self.alfaq, self.amass = None, None, None, [None] * 7
        if "ipk, Ordr" in line:
            fmt = 10
            s.num(); self.order = s.num()                  # ipk Dr
            self.qalfa, self.alfaq = s.num(), s.num()      # Qalfa AlfaQ (alpha_s(MZ) of the header)
            self.amass = [None] + [s.num() for _ in range(6)]
            s.getline()
            line = s.getline()
            if "  IMASS" in line:
                fmt = 11
                s.num(); s.num(); s.int(); s.int(); s.int()   # aimass fswitch IPD0 IHDN IKNL
                self.nfmx, self.mxval = s.int(), s.int()
            else:
                s.int(); s.int(); s.int()
                self.nfmx, self.mxval = s.int(), s.int()
            s.getline()
        else:
            fmt = 6
            self.order = s.num(); s.num(); s.num()         # Dr fl Alambda
            self.amass = [None] + [s.num() for _ in range(6)]
            s.getline()
            s.getline()
            s.num(); s.num(); s.num()
            self.nfmx, self.mxval = s.int(), s.int()
            s.int()
            s.getline()
        s.getline()
        self.nx, self.nt = s.int(), s.int()
        s.int(); ng = s.int(); s.int()                     # JT NG NTL
        s.getline()
        if ng > 0:
            for _ in range(ng + 1):
                s.getline()
        s.getline()
        self.qini, self.qmax = s.num(), s.num()
        self.qv, self.tv, self.als = [], [], []
        for _ in range(self.nt + 1):
            self.qv.append(s.num())
            self.tv.append(s.num())
            self.als.append(s.num() if fmt >= 11 else 0.0)  # alpha_s at each Q of the table
        self.fmt = fmt
        s.getline()
        self.qbase = 0.1                                   # as in pdsReader (fixed)
        s.getline()
        s.num(); s.num()                                   # XMIN aa
        self.xv = [0.0] + [s.num() for _ in range(self.nx)]
        s.getline()
        npts = (self.nx + 1) * (self.nt + 1) * (self.nfmx + 1 + self.mxval)
        s.getline()
        size = (self.MXF + 1 + self.MAXVAL) * self.MXQ * self.MXX + 1
        upd = [0.0] * max(size, npts + 1)
        for i in range(1, npts + 1):
            upd[i] = s.num()
        self.upd = upd
        self.xvpow = [0.0] + [v ** self.XPOW for v in self.xv[1:]]
        self._xc = (0.0,) * 9                              # pdsReader.h initial values

    def _partonx12(self, iparton, x, q):
        nx, nt, xv, tv, upd, xvpow = self.nx, self.nt, self.xv, self.tv, self.upd, self.xvpow
        tt = math.log(math.log(q / self.qbase))
        jlx, ju = -1, nx + 1
        while ju - jlx > 1:
            jm = (ju + jlx) // 2
            if x >= xv[jm]:
                jlx = jm
            else:
                ju = jm
        if jlx <= -1:
            return 0.0
        elif jlx == 0:
            jx = 0
        elif jlx <= nx - 2:
            jx = jlx - 1
        elif jlx == nx - 1 or x < self.ONEP:
            jx = jlx - 2
        else:
            return 0.0
        ss = x ** self.XPOW
        if 2 <= jlx <= nx - 2:
            sv1, sv2, sv3, sv4 = xvpow[jx], xvpow[jx + 1], xvpow[jx + 2], xvpow[jx + 3]
            s12, s13, s23, s24, s34 = sv1 - sv2, sv1 - sv3, sv2 - sv3, sv2 - sv4, sv3 - sv4
            sy2, sy3 = ss - sv2, ss - sv3
            c1, c2, c3, c4 = s13 / s23, s12 / s23, s34 / s23, s24 / s23
            s1213, s2434 = s12 + s13, s24 + s34
            sdet = s12 * s34 - s1213 * s2434
            tmp = sy2 * sy3 / sdet
            c5 = (s34 * sy2 - s2434 * sy3) * tmp / s12
            c6 = (s1213 * sy2 - s12 * sy3) * tmp / s34
            self._xc = (c1, c2, c3, c4, c5, c6, sy2, sy3, s23)
        else:
            # pdsReader keeps const1..const6, sy2, sy3 and s23 as members: outside the interior
            # bins they hold the previous call's values (used at x = 1, where jx = nx - 2).
            c1, c2, c3, c4, c5, c6, sy2, sy3, s23 = self._xc
        jlq, ju = -1, nt + 1
        while ju - jlq > 1:
            jm = (ju + jlq) // 2
            if tt >= tv[jm]:
                jlq = jm
            else:
                ju = jm
        if jlq <= 0:
            jq = 0
        elif jlq <= nt - 2:
            jq = jlq - 1
        else:
            jq = nt - 3
        if 1 <= jlq <= nt - 2:
            tv1, tv2, tv3, tv4 = tv[jq], tv[jq + 1], tv[jq + 2], tv[jq + 3]
            t12, t13, t23, t24, t34 = tv1 - tv2, tv1 - tv3, tv2 - tv3, tv2 - tv4, tv3 - tv4
            ty2, ty3 = tt - tv2, tt - tv3
            tmp1, tmp2 = t12 + t13, t24 + t34
            tdet = t12 * t34 - tmp1 * tmp2
        ip = -iparton if iparton > self.mxval else iparton
        jtmp = ((ip + self.nfmx) * (nt + 1) + (jq - 1)) * (nx + 1) + jx + 1
        fvec = [0.0] * 5
        for i in range(1, self.NQVEC + 1):
            j1 = jtmp + i * (nx + 1)
            if jx == 0:
                fij = [0.0, upd[j1 + 1] * xv[1] ** 2.0, upd[j1 + 2] * xv[2] ** 2.0, upd[j1 + 3] * xv[3] ** 2.0]
                fx = _polint4f(xvpow[0:4], fij, ss)
                if x > 0.0:
                    fvec[i] = fx / x ** 2.0
            elif jlx == nx - 1:
                fvec[i] = _polint4f(xvpow[nx - 3:nx + 1], upd[j1:j1 + 4], ss)
            else:
                sf2, sf3 = upd[j1 + 1], upd[j1 + 2]
                g1 = sf2 * c1 - sf3 * c2
                g4 = -1.0 * sf2 * c3 + sf3 * c4
                fvec[i] = (c5 * (upd[j1] - g1) + c6 * (upd[j1 + 3] - g4) + sf2 * sy3 - sf3 * sy2) / s23
        if jlq <= 0:
            return _polint4f(tv[0:4], fvec[1:5], tt)
        if jlq >= nt - 1:
            return _polint4f(tv[nt - 3:nt + 1], fvec[1:5], tt)
        tf2, tf3 = fvec[2], fvec[3]
        g1 = (tf2 * t13 - tf3 * t12) / t23
        g4 = (-1.0 * tf2 * t34 + tf3 * t24) / t23
        h00 = ((t34 * ty2 - tmp2 * ty3) * (fvec[1] - g1) / t12 + (tmp1 * ty2 - t12 * ty3) * (fvec[4] - g4) / t34)
        return (h00 * ty2 * ty3 / tdet + tf2 * ty3 - tf3 * ty2) / t23

    def ct14alphas(self, q):
        """pdsReader::CT14Alphas: alpha_s(Q) interpolated in the table of the .pds file."""
        if self.fmt < 11:
            raise ValueError("this .pds table has an older format without alpha_s values")
        nt, tv = self.nt, self.tv
        tt = math.log(math.log(q / self.qbase))
        jlq, ju = -1, nt + 1
        while ju - jlq > 1:
            jm = (ju + jlq) // 2
            if tt >= tv[jm]:
                jlq = jm
            else:
                ju = jm
        if jlq <= 0:
            jq = 0
        elif jlq <= nt - 2:
            jq = jlq - 1
        else:
            jq = nt - 3
        return _polint4f(tv[jq:jq + 4], self.als[jq:jq + 4], tt)

    def ct14pdf(self, iparton, x, q):
        if x < 0.0 or (x - 1.0) > 1e-10 or q < 0.3 or abs(iparton) > self.nfmx:
            return 0.0
        v = self._partonx12(iparton, x, q)
        return 0.0 if v < 0.0 else v

    def xfxq(self, flavor, x, q):
        """x f(x, Q) with LHAPDF numbering (1 = d, 2 = u)."""
        ct = {1: 2, 2: 1, -1: -2, -2: -1}.get(flavor, flavor)
        v = self.ct14pdf(ct, x, q) * x
        return v if math.isfinite(v) else 0.0

    def getf(self, flavor, x, q):
        """pdsReader::Getf (muF = 1): f(x, Q) or the combination of ePump flavor code `flavor`."""
        f = lambda k: self.xfxq(k, x, q) / x          # noqa: E731
        if abs(flavor) <= 5:
            return f(flavor)
        if flavor == 6: return f(2) - f(-2)
        if flavor == 7: return f(1) - f(-1)
        if flavor == 8: return f(3) - f(-3)
        if flavor == 9:
            d = f(2) - f(-2); return f(-2) / d if abs(d) > 1e-20 else 0.0
        if flavor == 10:
            d = f(1) - f(-1); return f(-1) / d if abs(d) > 1e-20 else 0.0
        if flavor == 11: return f(-2) / f(2) if abs(f(2)) > 1e-20 else 0.0
        if flavor == 12: return f(-1) / f(1) if abs(f(1)) > 1e-20 else 0.0
        if flavor == 13: return f(0) / 5.0
        if flavor == 14: return f(2) / f(1) if abs(f(1)) > 1e-20 else 0.0
        if flavor == 15: return f(-2) / f(-1) if abs(f(-1)) > 1e-20 else 0.0
        if flavor == 16:
            d = f(1) - f(-1); return (f(2) - f(-2)) / d if abs(d) > 1e-20 else 0.0
        if flavor == 17: return f(-1) / f(2) if abs(f(2)) > 1e-20 else 0.0
        if flavor == 18: return f(-2) / f(1) if abs(f(1)) > 1e-20 else 0.0
        if flavor == 19: return f(-1) / f(-2) if abs(f(-2)) > 1e-20 else 0.0
        if flavor == 20: return f(1) / f(2) if abs(f(2)) > 1e-20 else 0.0
        if flavor == 21:
            ss, ud = f(3) + f(-3), f(-2) + f(-1)
            if abs(ud) < 1e-16:
                ud = ud / abs(ud) * 1e-16
            return ss / ud
        return 0.0


def l2_sensitivity(chi2, f):
    """EVsets::CalcL2Sensitivity for one data set: chi2[m] and f[m] over the 2N+1 members."""
    numer = denom2 = 0.0
    for i in range((len(chi2) - 1) // 2):
        dr = (chi2[2 * i + 2] - chi2[2 * i + 1]) / 2.0
        df = (f[2 * i + 2] - f[2 * i + 1]) / 2.0
        numer += dr * df
        denom2 += df * df
    denom = math.sqrt(denom2)
    value = numer / denom if abs(denom) > 1e-20 else 0.0
    return value if math.isfinite(value) else 0.0


def compute(members, flavors, qs, xs, datasets=None, out_prefix="dta"):
    """members: [(dta, pds)] in member order. Writes <out_prefix>_chi2.tsv and _l2.tsv in the
    same format as the C++ L2FromDta driver. Returns (chi2 rows, l2 rows)."""
    if len(members) < 3 or len(members) % 2 == 0:
        raise ValueError("need 2N+1 members (central + N pairs), got %d" % len(members))
    tables = [read_dta_chi2(d) for d, _ in members]
    central = tables[0]
    ids = [i for i, _, _ in central if not datasets or i in set(datasets)]
    missing = [d for d in (datasets or []) if d not in ids]
    if missing:
        raise ValueError("data set(s) %s not in %s" % (missing, members[0][0]))
    chi2 = {}
    npts = {i: n for i, n, _ in central}
    for m, t in enumerate(tables):
        d = {i: c for i, _, c in t}
        for i in ids:
            if i not in d:
                raise ValueError("data set %d missing in member %d (%s)" % (i, m, members[m][0]))
            chi2.setdefault(i, []).append(d[i])
    pdfs = [PdsPDF(p) for _, p in members]
    fval = {(fl, q, x): [pdf.getf(fl, x, q) for pdf in pdfs] for fl in flavors for q in qs for x in xs}

    chi_rows = [(i, npts[i], m, chi2[i][m]) for i in ids for m in range(len(members))]
    l2_rows = [(i, fl, FLAVOR_NAMES.get(fl, str(fl)), q, x, l2_sensitivity(chi2[i], fval[(fl, q, x)]))
               for i in ids for fl in flavors for q in qs for x in xs]
    with open(out_prefix + "_chi2.tsv", "w") as f:
        f.write("dataset\tnpoints\tmember\tchi2\n")
        for r in chi_rows:
            f.write("%d\t%d\t%d\t%.10e\n" % r)
    with open(out_prefix + "_l2.tsv", "w") as f:
        f.write("dataset\tflavor\tflavor_name\tQ\tx\tL2\n")
        for r in l2_rows:
            f.write("%d\t%d\t%s\t%.10e\t%.10e\t%.10e\n" % r)
    return chi_rows, l2_rows
