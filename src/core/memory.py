#!/usr/bin/env python3
"""
aCtive local memory: a record of every execution and analysis, kept per project, for fast searches.

    active-memory init --user "Name"            once per user: who signs the records
    active-memory init-project [--name N]       once per project folder: creates .active/
    active-memory whoami | where | projects     user, current project, all aCtive projects
    active-memory exec --kind plot-pdfs --input plot.json --output plots/a.png -- active-plot plot.json
    active-memory find-same analysis.in          was this exact ePump analysis already run?
    active-memory note "text" [--runs ID ...] [--tags a,b] [--shareable]
    active-memory search "text" [--all-projects]
    active-memory query [--dataset X] [--quantity new_chi2] [--kind K] [--user U] [--since D] [--all-projects]
    active-memory last [N] [--all-projects] | show ID | share ID | rebuild | export --out FILE.jsonl
(active-memory = python3 src/core/memory.py, installed in bin/.)

Per project (the folder where aCtive is started; found by walking up to .active/project.json):
    <project>/.active/project.json            stable id and name of the project
    <project>/.active/memory/runs/YYYY/MM/ID.json   one execution per file, written once
    <project>/.active/memory/notes/YYYY/MM/ID.json  analyses / interpretations, linked to runs
    <project>/.active/memory/index.sqlite     search index, rebuilt from the JSON files with `rebuild`
Per user (~/.active, or $ACTIVE_HOME), shared by all projects:
    config.json     {"user": ...}
    projects.json   registry of the projects where aCtive ran: path, counts, last activity.
                    Only summaries: results stay in each project (searched with --all-projects).

Records of one project never go to another project's memory. Numbers (chi2, theory, PDF errors,
alpha_s, L2) are read from the tables the drivers write, never typed by hand. Only the Python
standard library is used.
"""
import argparse
import contextlib
import datetime
import getpass
import hashlib
import json
import os
import socket
import sqlite3
import subprocess
import sys
import time
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))       # src/core
SRC = os.path.dirname(HERE)                               # src
AGENT_ROOT = os.path.dirname(SRC)                         # the aCtive folder (code, never data)
SCHEMA = 1
MAX_STDOUT = 20000
_OVERRIDE = []                                            # memory folder forced by --all-projects


class NoProject(Exception):
    pass


def active_home():
    return os.environ.get("ACTIVE_HOME") or os.path.expanduser("~/.active")


def project_root(start=None):
    """Folder holding .active/project.json: $ACTIVE_PROJECT_DIR, else the nearest one up from start."""
    if os.environ.get("ACTIVE_PROJECT_DIR"):
        return os.path.abspath(os.environ["ACTIVE_PROJECT_DIR"])
    d = os.path.abspath(start or os.getcwd())
    while True:
        if os.path.isfile(os.path.join(d, ".active", "project.json")):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            return None
        d = parent


def project_info(root):
    try:
        with open(os.path.join(root, ".active", "project.json")) as f:
            return json.load(f)
    except (OSError, ValueError, TypeError):
        return {}


def memory_dir():
    if _OVERRIDE:
        return _OVERRIDE[-1]
    if os.environ.get("ACTIVE_MEMORY_DIR"):
        return os.environ["ACTIVE_MEMORY_DIR"]
    root = project_root()
    if not root:
        raise NoProject("no aCtive project in %s or its parents: run `active-memory init-project` "
                        "in the project folder (or start aCtive there with cteq-active)" % os.getcwd())
    return os.path.join(root, ".active", "memory")


def base_dir():
    """Paths in records are relative to the project (they stay valid if the project moves)."""
    return project_root() or os.getcwd()


def version():
    try:
        with open(os.path.join(AGENT_ROOT, "VERSION")) as f:
            return f.read().strip()
    except OSError:
        return "unknown"


def now():
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_json(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def rel(path):
    """Path relative to the project when inside it, else absolute."""
    a, base = os.path.abspath(path), base_dir()
    return os.path.relpath(a, base) if (a + os.sep).startswith(base + os.sep) else a


def rel_cwd():
    """The folder a command runs in, relative to the project (links resolved: /var is /private/var on macOS)."""
    cwd, base = os.path.realpath(os.getcwd()), os.path.realpath(base_dir())
    return os.path.relpath(cwd, base) if (cwd + os.sep).startswith(base + os.sep) else cwd


def file_entry(role, path):
    e = {"role": role, "path": rel(path)}
    if os.path.isfile(path):
        e["sha256"] = sha256_file(path)
    elif os.path.isdir(path):                       # folders (PDF sets): names and sizes only
        listing = sorted((n, os.path.getsize(os.path.join(path, n))) for n in os.listdir(path)
                         if os.path.isfile(os.path.join(path, n)))
        e["listing_sha256"] = sha256_json(listing)
    return e


def _write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=1, sort_keys=True)
        f.write("\n")
    os.replace(tmp, path)


# --------------------------------------------------------------------------- user

def config_path():
    return os.path.join(active_home(), "config.json")


def load_config():
    try:
        with open(config_path()) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def current_user():
    """(name, source): the configured name, else git user.name, else the login name."""
    name = load_config().get("user")
    if name:
        return name, "config"
    try:
        g = subprocess.run(["git", "config", "user.name"], stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL, universal_newlines=True).stdout.strip()
        if g:
            return g, "git"
    except OSError:
        pass
    return getpass.getuser(), "login"


# --------------------------------------------------------------------------- projects (global registry)

def registry_path():
    return os.path.join(active_home(), "projects.json")


def load_registry():
    try:
        with open(registry_path()) as f:
            r = json.load(f)
        r.setdefault("projects", {})
        return r
    except (OSError, ValueError):
        return {"projects": {}}


def register_project(root, info, db=None, last=None):
    """Update the user's registry entry of a project (summary only: path, counts, last activity)."""
    if not info.get("id"):
        return
    r = load_registry()
    e = r["projects"].setdefault(info["id"], {})
    e.update({"name": info.get("name"), "path": root, "created": info.get("created")})
    e["last_used"] = iso(now())
    if db is not None:
        e["runs"] = db.execute("SELECT count(*) FROM runs").fetchone()[0]
        e["notes"] = db.execute("SELECT count(*) FROM notes").fetchone()[0]
    if last:
        e["last_record"] = last
    _write_json(registry_path(), r)


def current_project():
    """(root, info) of the project of the current memory, or (None, {})."""
    if _OVERRIDE or os.environ.get("ACTIVE_MEMORY_DIR"):
        root = os.environ.get("ACTIVE_PROJECT_DIR")
        return (root, project_info(root)) if root else (None, {})
    root = project_root()
    return (root, project_info(root)) if root else (None, {})


def unsafe_project_folder(root):
    """Reason why `root` must not hold an aCtive project, or None."""
    root = os.path.realpath(root)
    home = os.path.realpath(os.path.expanduser("~"))
    agent = os.path.realpath(AGENT_ROOT)
    if root in ("/", home):
        return "it is %s; use a project folder" % ("the root folder" if root == "/" else "your home folder")
    if root == agent or (root + os.sep).startswith(agent + os.sep):
        return "it is inside the aCtive agent folder (%s): keep projects outside the agent" % agent
    if (root + os.sep).startswith(os.path.realpath(active_home()) + os.sep) or root == os.path.realpath(active_home()):
        return "it is inside %s (aCtive's per-user folder)" % active_home()
    return None


# --------------------------------------------------------------------------- index

DDL = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS runs (
  id TEXT PRIMARY KEY, kind TEXT, user TEXT, created TEXT, status TEXT, seconds REAL,
  input_hash TEXT, outputs_hash TEXT, aCtive_version TEXT, location TEXT, analysis TEXT,
  output_dir TEXT, visibility TEXT, json_path TEXT);
CREATE TABLE IF NOT EXISTS files (run_id TEXT, direction TEXT, role TEXT, path TEXT, sha256 TEXT);
CREATE TABLE IF NOT EXISTS metrics (run_id TEXT, dataset TEXT, quantity TEXT, point INTEGER, value REAL);
CREATE TABLE IF NOT EXISTS notes (
  id TEXT PRIMARY KEY, user TEXT, created TEXT, text TEXT, visibility TEXT, json_path TEXT);
CREATE TABLE IF NOT EXISTS note_runs (note_id TEXT, run_id TEXT);
CREATE TABLE IF NOT EXISTS tags (item_id TEXT, tag TEXT);
CREATE INDEX IF NOT EXISTS runs_hash ON runs(input_hash);
CREATE INDEX IF NOT EXISTS metrics_q ON metrics(dataset, quantity);
CREATE INDEX IF NOT EXISTS files_sha ON files(sha256);
"""


_OPEN = []                                          # connections closed at the end of main()


def connect():
    path = os.path.join(memory_dir(), "index.sqlite")
    fresh = not os.path.isfile(path)
    os.makedirs(memory_dir(), exist_ok=True)
    db = sqlite3.connect(path)
    _OPEN.append(db)
    db.executescript(DDL)
    # Full-text index: trigram FTS5 finds any substring of 3+ characters ("higgs" in
    # "ggHiggsXsec"); older SQLite falls back to word FTS5, then to a plain table + LIKE.
    for ddl in ("CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(item_id UNINDEXED, kind UNINDEXED, text, tokenize='trigram')",
                "CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(item_id UNINDEXED, kind UNINDEXED, text)",
                "CREATE TABLE IF NOT EXISTS search (item_id TEXT, kind TEXT, text TEXT)"):
        try:
            db.execute(ddl)
            break
        except sqlite3.OperationalError:
            continue
    db.execute("INSERT OR REPLACE INTO meta VALUES ('schema', ?)", (str(SCHEMA),))
    if fresh:
        reindex(db)
    return db


def search_mode(db):
    sql = db.execute("SELECT sql FROM sqlite_master WHERE name='search'").fetchone()[0].lower()
    return "trigram" if "trigram" in sql else ("fts" if "fts5" in sql else "like")


def index_run(db, r, json_path):
    db.execute("DELETE FROM runs WHERE id=?", (r["id"],))
    for t in ("files", "metrics"):
        db.execute("DELETE FROM %s WHERE run_id=?" % t, (r["id"],))
    db.execute("DELETE FROM tags WHERE item_id=?", (r["id"],))
    db.execute("DELETE FROM search WHERE item_id=?", (r["id"],))
    env = r.get("environment", {})
    db.execute("INSERT INTO runs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
               (r["id"], r["kind"], r["user"], r["created"], r["status"], r.get("seconds"),
                r.get("input_hash"), r.get("outputs_hash"), r.get("aCtive_version"), env.get("where"),
                r.get("analysis"), r.get("output_dir"), r.get("visibility", "private"), rel(json_path)))
    for d, key in (("in", "inputs"), ("out", "outputs")):
        for f in r.get(key, []):
            db.execute("INSERT INTO files VALUES (?,?,?,?,?)",
                       (r["id"], d, f.get("role"), f.get("path"), f.get("sha256") or f.get("listing_sha256")))
    db.executemany("INSERT INTO metrics VALUES (?,?,?,?,?)",
                   [(r["id"], m.get("dataset"), m["quantity"], m.get("point"), m["value"]) for m in r.get("metrics", [])])
    db.executemany("INSERT INTO tags VALUES (?,?)", [(r["id"], t) for t in r.get("tags", [])])
    datasets = sorted(set(m.get("dataset") or "" for m in r.get("metrics", [])))
    text = " ".join([r["kind"], r["user"], r["status"], r.get("analysis") or "", env.get("where") or "",
                     " ".join(datasets), " ".join(r.get("tags", [])), " ".join(f["path"] for f in r.get("inputs", [])),
                     " ".join(r.get("command", []))])
    db.execute("INSERT INTO search VALUES (?,?,?)", (r["id"], "run", text))


def index_note(db, n, json_path):
    db.execute("DELETE FROM notes WHERE id=?", (n["id"],))
    db.execute("DELETE FROM note_runs WHERE note_id=?", (n["id"],))
    db.execute("DELETE FROM tags WHERE item_id=?", (n["id"],))
    db.execute("DELETE FROM search WHERE item_id=?", (n["id"],))
    db.execute("INSERT INTO notes VALUES (?,?,?,?,?,?)",
               (n["id"], n["user"], n["created"], n["text"], n.get("visibility", "private"), rel(json_path)))
    db.executemany("INSERT INTO note_runs VALUES (?,?)", [(n["id"], r) for r in n.get("runs", [])])
    db.executemany("INSERT INTO tags VALUES (?,?)", [(n["id"], t) for t in n.get("tags", [])])
    db.execute("INSERT INTO search VALUES (?,?,?)", (n["id"], "note", n["text"] + " " + " ".join(n.get("tags", []))))


def records(sub):
    base = os.path.join(memory_dir(), sub)
    for root, _, names in sorted(os.walk(base)):
        for name in sorted(names):
            if name.endswith(".json"):
                path = os.path.join(root, name)
                with open(path) as f:
                    yield json.load(f), path


def reindex(db):
    for t in ("runs", "files", "metrics", "notes", "note_runs", "tags", "search"):
        db.execute("DELETE FROM %s" % t)
    n = 0
    for r, path in records("runs"):
        index_run(db, r, path)
        n += 1
    for r, path in records("notes"):
        index_note(db, r, path)
        n += 1
    db.commit()
    return n


def write_record(sub, rec):
    created = datetime.datetime.strptime(rec["created"], "%Y-%m-%dT%H:%M:%SZ")
    folder = os.path.join(memory_dir(), sub, created.strftime("%Y"), created.strftime("%m"))
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, rec["id"] + ".json")
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(rec, f, indent=1, sort_keys=True)
        f.write("\n")
    os.replace(tmp, path)                          # atomic: never a half-written record
    return path


def new_id(t, kind, seed):
    return "%s_%s_%s" % (t.strftime("%Y%m%dT%H%M%SZ"), kind, sha256_json([seed, iso(t), os.getpid()])[:6])


# --------------------------------------------------------------------------- recording

def record_run(kind, status, inputs=(), outputs=(), metrics=(), environment=None, command=(),
               started=None, seconds=None, analysis=None, output_dir=None, input_hash=None,
               tags=(), stdout=None, extra=None):
    """Write one run record and index it. Returns the record (an existing identical one is reused)."""
    t = started or now()
    user, source = current_user()
    inputs, outputs = list(inputs), list(outputs)
    if input_hash is None:
        input_hash = sha256_json([kind, list(command), [(f["role"], f.get("sha256") or f.get("listing_sha256")) for f in inputs]])
    outputs_hash = sha256_json(sorted((f["path"], f.get("sha256")) for f in outputs)) if outputs else None
    rec = {"schema": SCHEMA, "id": new_id(t, kind, input_hash), "kind": kind, "user": user,
           "user_source": source, "created": iso(t), "aCtive_version": version(), "status": status,
           "seconds": seconds, "input_hash": input_hash, "outputs_hash": outputs_hash,
           "analysis": analysis, "output_dir": rel(output_dir) if output_dir else None,
           "command": list(command), "cwd": rel_cwd(), "environment": environment or {"where": "local", "host": socket.gethostname()},
           "inputs": inputs, "outputs": outputs, "metrics": list(metrics), "tags": sorted(set(tags)),
           "visibility": "private"}
    root, info = current_project()
    rec["project"] = {"id": info.get("id"), "name": info.get("name")}
    if stdout is not None:
        rec["stdout"] = stdout[-MAX_STDOUT:]
    if extra:
        rec.update(extra)
    db = connect()
    if outputs_hash:                               # the same result files recorded twice (e.g. fetch repeated)
        same = db.execute("SELECT id FROM runs WHERE kind=? AND input_hash=? AND outputs_hash=? AND status=?",
                          (kind, input_hash, outputs_hash, status)).fetchone()
        if same:
            db.close()
            logged = dict(rec, id=same[0], duplicate_of=same[0])   # the work log keeps every execution
            return {"id": same[0], "duplicate": True, "worklog": log_execution(root, logged, stdout)}
    path = write_record("runs", rec)
    index_run(db, rec, path)
    db.commit()
    if root:
        register_project(root, info, db, {"id": rec["id"], "kind": kind, "created": rec["created"],
                                          "analysis": analysis, "status": status})
    db.close()
    rec["worklog"] = log_execution(root, rec, stdout)
    return rec


def log_execution(root, rec, stdout=None):
    """Folder of this execution in <project>/active_worklog (None outside a project or on failure)."""
    if not root:
        return None
    try:
        import worklog
        return worklog.write_entry(os.path.join(root, worklog.FOLDER), rec, root, stdout)
    except Exception as e:                         # the work log never changes a result
        print("[worklog] not written: %s" % e)
        return None


def _drv():
    sys.path.insert(0, os.path.join(SRC, "epump"))
    import run_epump_C
    return run_epump_C


def epump_fingerprint(in_file):
    """Inputs and input_hash of an ePump analysis .in: what is computed (settings, actions and
    input contents), not where (SIF, OUTPUT_DIR, SLURM resources are excluded)."""
    drv = _drv()
    p = drv.read_input(in_file)
    inputs = [file_entry("analysis_in", p["IN_FILE"])]
    science = {"actions": {k: p[k] for k in drv.ACTION_KEYS},
               "correlation_cosine": p["CORRELATION_COSINE"].upper()}
    for prefix, label in (("", "main"), ("ALPHAS_", "alphas")):
        if prefix and not (p.get("ALPHAS_EPUMP_IN") or p["ALPHAS_DATASET"]):
            continue
        s = drv.settings(p, prefix)
        datasets = []
        for d in s["DATASETS"]:
            data, theory = file_entry(label + "_data", d["path"] + ".data"), file_entry(label + "_theory", d["path"] + ".theory")
            inputs += [data, theory]
            datasets.append([d["n_obs"], d["data"], d["error_type"], d["weight_text"],
                             data.get("sha256"), theory.get("sha256")])
        pdf = None
        if s.get("PDF_IN"):
            pre = drv.pdf_prefix(s)
            pdf = file_entry(label + "_pdf", os.path.dirname(pre))
            inputs.append(pdf)
        science[label] = {"n_ev_pairs": s["N_EV_PAIRS"], "pdf_type": s["PDF_TYPE"],
                          "diagonal_quad": s["DIAGONAL_QUAD"], "dynamic_tol": s["DYNAMIC_TOL"],
                          "tolerance_sq": s["TOLERANCE_SQ"], "datasets": datasets,
                          "pdf": pdf and pdf.get("listing_sha256")}
    return p, inputs, sha256_json(["epump-run", science])


def is_optimize_in(in_file):
    """An eigenvector optimization input (run_optimize_C.py) has OBSERVABLE lines."""
    try:
        with open(in_file) as f:
            return any(l.split("#")[0].strip().upper().startswith("OBSERVABLE") for l in f)
    except OSError:
        return False


def optimize_fingerprint(in_file):
    """Inputs and input_hash of an eigenvector optimization .in: the set, its members and the observables
    (with their contents), not where (SIF, OUTPUT_DIR, SLURM resources are excluded)."""
    sys.path.insert(0, os.path.join(SRC, "epump"))
    import run_optimize_C as opt
    p = opt.read_input(in_file)
    inputs = [file_entry("optimize_in", p["IN_FILE"])]
    observables = []
    for d in p["OBSERVABLES"]:
        t = file_entry("observable", d["path"] + ".theory")
        inputs.append(t)
        observables.append([d["n_obs"], t.get("sha256")])
    pdf = file_entry("pdf_set", os.path.dirname(p["PDF_IN"]))
    inputs.append(pdf)
    science = {"n_ev_pairs": p["N_EV_PAIRS"], "pdf_prefix": os.path.basename(p["PDF_IN"]),
               "pdf": pdf.get("listing_sha256"), "pdf_out_name": p["PDF_OUT_NAME"], "observables": observables}
    return p, inputs, sha256_json(["epump-optimize", science])


def optimize_metrics(out):
    """Per optimized eigenvector (point = 1, 2, ...): eigenvalue, share and largest residual."""
    path = os.path.join(out, "epump_optimize_eigenvalues.tsv")
    if not os.path.isfile(path):
        return []
    m = []
    for k, r in enumerate(read_tsv(path), 1):
        for q in ("eigenvalue", "share", "residual_max"):
            m.append({"dataset": None, "quantity": q, "point": k, "value": float(r[q])})
    return m


def record_optimize(in_file, out, status, environment, started=None, seconds=None, command=()):
    """Record an eigenvector optimization (called by run_optimize_C.py and hpcc_epump.py)."""
    p, inputs, h = optimize_fingerprint(in_file)
    names = ("epump_optimize_eigenvalues.tsv", "epump_optimize_fractions.tsv", "epump_optimize_residuals.tsv",
             "manifest.json")
    outputs = [file_entry("result", os.path.join(out, n)) for n in names if os.path.isfile(os.path.join(out, n))]
    return record_run("epump-optimize", status, inputs, outputs, optimize_metrics(out) if status == "ok" else [],
                      environment, command or ["run_optimize_C.py", rel(in_file)], started, seconds,
                      analysis=os.path.splitext(os.path.basename(in_file))[0], output_dir=out, input_hash=h)


def read_tsv(path):
    with open(path) as f:
        rows = [l.rstrip("\n").split("\t") for l in f if l.strip()]
    return [dict(zip(rows[0], r)) for r in rows[1:]]


def epump_metrics(out):
    """Metrics from the tables RunAnalysis wrote (dataset = file name without the inputs/ prefix)."""
    m = []

    def num(v):
        try:
            return float(v)
        except ValueError:
            return None

    chi2 = os.path.join(out, "epump_chi2.tsv")
    if os.path.isfile(chi2):
        for r in read_tsv(chi2):
            ds = os.path.basename(r["dataset"])
            for q in ("npoints", "old_chi2", "new_chi2"):
                m.append({"dataset": ds, "quantity": q, "point": None, "value": num(r[q])})
    obs = os.path.join(out, "epump_observables.tsv")
    if os.path.isfile(obs):
        for r in read_tsv(obs):
            ds = os.path.basename(r["dataset"])
            for q in ("data", "old_theory", "old_pdf_error", "new_theory", "new_pdf_error"):
                if num(r[q]) is not None:
                    m.append({"dataset": ds, "quantity": q, "point": int(r["point"]), "value": num(r[q])})
    als = os.path.join(out, "epump_alphas.tsv")
    if os.path.isfile(als):
        for r in read_tsv(als):
            for side in ("old", "new"):
                m.append({"dataset": None, "quantity": "%s_%s" % (side, r["quantity"]), "point": None, "value": num(r[side])})
    return m


def record_epump(in_file, out, status, environment, started=None, seconds=None, command=()):
    """Record an ePump run (called by run_epump_C.py and hpcc_epump.py)."""
    p, inputs, h = epump_fingerprint(in_file)
    outputs = [file_entry("result", os.path.join(out, n)) for n in
               ("epump_chi2.tsv", "epump_observables.tsv", "epump_alphas.tsv", "epump_results.root", "manifest.json")
               if os.path.isfile(os.path.join(out, n))]
    return record_run("epump-run", status, inputs, outputs, epump_metrics(out) if status == "ok" else [],
                      environment, command or ["run_epump_C.py", rel(in_file)], started, seconds,
                      analysis=os.path.splitext(os.path.basename(in_file))[0], output_dir=out, input_hash=h)


# --------------------------------------------------------------------------- commands

def cmd_init(a):
    cfg = load_config()
    cfg["user"] = a.user.strip()
    _write_json(config_path(), cfg)
    print("Records will be signed by %s (saved in %s)" % (cfg["user"], config_path()))


def cmd_init_project(a):
    root = os.path.abspath(os.path.expanduser(a.path or os.getcwd()))
    if not os.path.isdir(root):
        sys.exit("ERROR: %s is not a folder" % root)
    existing = project_root(root)
    if existing:
        info = project_info(existing)
        register_project(existing, info)
        where = "" if existing == root else " (a parent folder; projects are not nested)"
        print("Already an aCtive project: %s, id %s, at %s%s" % (info.get("name"), info.get("id", "")[:8], existing, where))
        return 0
    reason = unsafe_project_folder(root)
    if reason and not a.force:
        sys.exit("ERROR: not creating an aCtive project in %s: %s." % (root, reason))
    info = {"id": uuid.uuid4().hex, "name": a.name or os.path.basename(root.rstrip("/")),
            "created": iso(now()), "aCtive_version": version()}
    _write_json(os.path.join(root, ".active", "project.json"), info)
    with open(os.path.join(root, ".active", ".gitignore"), "w") as f:
        f.write("# derived from the JSON records; rebuilt with `active-memory rebuild`\nmemory/index.sqlite\n")
    register_project(root, info)
    print("aCtive project %r created in %s/.active (id %s); registered in %s"
          % (info["name"], root, info["id"][:8], registry_path()))
    return 0


def cmd_where(a):
    root, info = current_project()
    print("Agent (code)   : %s" % AGENT_ROOT)
    print("User settings  : %s" % active_home())
    if root:
        print("Project        : %s (id %s)" % (info.get("name"), info.get("id", "")[:8]))
        print("Project folder : %s" % root)
    else:
        print("Project        : none here (active-memory init-project)")
    try:
        print("Memory         : %s" % memory_dir())
    except NoProject:
        pass
    return 0 if root or os.environ.get("ACTIVE_MEMORY_DIR") else 3


def cmd_projects(a):
    r = load_registry()["projects"]
    if not r:
        print("No aCtive projects registered yet (%s)." % registry_path())
        return 1
    print("%-22s %-9s %5s %5s  %-20s %s" % ("project", "id", "runs", "notes", "last used", "folder"))
    for pid, e in sorted(r.items(), key=lambda kv: kv[1].get("last_used") or "", reverse=True):
        ok = os.path.isfile(os.path.join(e.get("path", ""), ".active", "project.json"))
        print("%-22s %-9s %5s %5s  %-20s %s%s" % ((e.get("name") or "?")[:22], pid[:8], e.get("runs", 0),
              e.get("notes", 0), e.get("last_used", ""), e.get("path"), "" if ok else "  (missing)"))
        last = e.get("last_record")
        if last and a.verbose:
            print("    last: %s %s %s %s" % (last.get("created"), last.get("kind"), last.get("analysis") or "", last.get("id")))
    return 0


def all_projects(fn, a):
    """Run a read command in every registered project (each keeps its own memory) and show
    only the projects with results, so the answer says where things are."""
    import io
    hits, searched = 0, 0
    for pid, e in sorted(load_registry()["projects"].items(), key=lambda kv: kv[1].get("name") or ""):
        mem = os.path.join(e.get("path", ""), ".active", "memory")
        if not os.path.isdir(mem):
            continue
        searched += 1
        buf = io.StringIO()
        _OVERRIDE.append(mem)
        try:
            with contextlib.redirect_stdout(buf):
                rc = fn(a)
        finally:
            _OVERRIDE.pop()
            while _OPEN:
                _OPEN.pop().close()
        if not rc and buf.getvalue().strip():
            hits += 1
            print("== project %s  (%s)" % (e.get("name"), e.get("path")))
            sys.stdout.write(buf.getvalue())
    if not hits:
        print("Nothing found in the %d registered project(s) (active-memory projects lists them)." % searched)
    return 0 if hits else 1


def cmd_whoami(a):
    name, source = current_user()
    print("%s  (%s)" % (name, "set with init" if source == "config" else
                        "not set: from %s; run: active-memory init --user \"Your Name\"" % source))
    root, info = current_project()
    print("project: %s" % ("%s (%s)" % (info.get("name"), root) if root else "none in this folder"))
    return 0 if source == "config" else 3


def cmd_exec(a):
    cmd = a.command[1:] if a.command[:1] == ["--"] else a.command
    if not cmd:
        sys.exit("give the command after --")
    inputs = [file_entry("input", f) for f in a.input]
    shown = list(cmd)
    bin_dir = os.path.join(os.path.realpath(AGENT_ROOT), "bin")
    if os.path.dirname(os.path.realpath(shown[0])) == bin_dir:   # an aCtive command: its name, not this install's path
        shown[0] = os.path.basename(shown[0])
    t0, started = time.time(), now()
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    out = []
    for line in proc.stdout:
        sys.stdout.write(line)
        out.append(line)
    rc = proc.wait()
    outputs = [file_entry("output", f) for f in a.output if os.path.exists(f)]
    rec = record_run(a.kind, "ok" if rc == 0 else "failed", inputs, outputs, [], None, shown, started,
                     round(time.time() - t0, 3), analysis=a.analysis, tags=split_tags(a.tags),
                     stdout="".join(out), extra={"exit_code": rc})
    print("[memory] %s %s" % ("already recorded as" if rec.get("duplicate") else "recorded", rec["id"]))
    return rc


def split_tags(s):
    return [t.strip() for t in (s or "").split(",") if t.strip()]


def cmd_note(a):
    db = connect()
    for r in a.runs:
        if not db.execute("SELECT 1 FROM runs WHERE id=?", (r,)).fetchone():
            sys.exit("unknown run id: %s" % r)
    t = now()
    user, source = current_user()
    n = {"schema": SCHEMA, "id": new_id(t, "note", a.text), "kind": "note", "user": user,
         "user_source": source, "created": iso(t), "aCtive_version": version(), "text": a.text,
         "runs": a.runs, "tags": sorted(set(split_tags(a.tags))),
         "visibility": "shareable" if a.shareable else "private"}
    root, info = current_project()
    n["project"] = {"id": info.get("id"), "name": info.get("name")}
    path = write_record("notes", n)
    index_note(db, n, path)
    db.commit()
    if root:
        register_project(root, info, db, {"id": n["id"], "kind": "note", "created": n["created"]})
    print("[memory] note %s" % n["id"])


def run_line(db, rid):
    r = db.execute("SELECT id, kind, user, created, status, location, analysis FROM runs WHERE id=?", (rid,)).fetchone()
    return "%s  %-12s %-8s %-6s %-10s %s  (%s)" % (r[3], r[1], r[4], r[5] or "", r[6] or "", r[0], r[2])


def cmd_find_same(a):
    optimize = is_optimize_in(a.input)
    p, inputs, h = (optimize_fingerprint if optimize else epump_fingerprint)(a.input)
    db = connect()
    rows = db.execute("SELECT id FROM runs WHERE input_hash=? ORDER BY created", (h,)).fetchall()
    if not rows:
        print("No earlier run of this analysis (input hash %s)." % h[:12])
        return 1
    print("This analysis was already run %d time(s) (same settings and input contents):" % len(rows))
    for (rid,) in rows:
        print("  " + run_line(db, rid))
        if optimize:
            for k, v in db.execute("SELECT point, value FROM metrics WHERE run_id=? AND quantity='share' "
                                   "ORDER BY point LIMIT 3", (rid,)):
                print("      EV%02d share %.4g" % (k, v))
            continue
        for ds, q, v in db.execute("SELECT dataset, quantity, value FROM metrics WHERE run_id=? AND quantity IN "
                                   "('old_chi2','new_chi2') ORDER BY dataset, quantity", (rid,)):
            print("      %-24s %-9s %.6g" % (ds, q, v))
    return 0


def cmd_search(a):
    db = connect()
    mode = search_mode(db)
    words = a.text.split()
    if mode == "fts" or (mode == "trigram" and all(len(w) >= 3 for w in words)):
        q = " ".join('"%s"' % w.replace('"', '""') for w in words)
        rows = db.execute("SELECT item_id, kind FROM search WHERE search MATCH ? ORDER BY rank LIMIT ?", (q, a.limit)).fetchall()
    else:
        like = "%" + a.text + "%"
        rows = db.execute("SELECT item_id, kind FROM search WHERE text LIKE ? LIMIT ?", (like, a.limit)).fetchall()
    if not rows:
        print("Nothing found for %r." % a.text)
        return 1
    for iid, kind in rows:
        if kind == "run":
            print("run   " + run_line(db, iid))
        else:
            n = db.execute("SELECT created, user, text FROM notes WHERE id=?", (iid,)).fetchone()
            print("note  %s  %s  (%s): %s" % (n[0], iid, n[1], n[2][:160].replace("\n", " ")))
    return 0


def cmd_query(a):
    db = connect()
    sql = ("SELECT r.created, r.id, r.kind, r.user, m.dataset, m.quantity, m.point, m.value "
           "FROM metrics m JOIN runs r ON r.id = m.run_id WHERE 1=1")
    args = []
    for col, val in (("m.dataset", a.dataset), ("m.quantity", a.quantity), ("r.kind", a.kind), ("r.user", a.user)):
        if val:
            sql += " AND %s LIKE ?" % col
            args.append(val)
    if a.since:
        sql += " AND r.created >= ?"
        args.append(a.since)
    sql += " ORDER BY r.created, m.dataset, m.quantity, m.point LIMIT ?"
    args.append(a.limit)
    rows = db.execute(sql, args).fetchall()
    if not rows:
        print("No metrics match.")
        return 1
    print("%-20s %-38s %-20s %-16s %5s %16s" % ("created", "run", "dataset", "quantity", "point", "value"))
    for c, rid, kind, user, ds, q, pt, v in rows:
        print("%-20s %-38s %-20s %-16s %5s %16.10g" % (c, rid, ds or "-", q, "" if pt is None else pt, v))
    return 0


def cmd_last(a):
    db = connect()
    for (rid,) in db.execute("SELECT id FROM runs ORDER BY created DESC LIMIT ?", (a.n,)):
        print(run_line(db, rid))
    for row in db.execute("SELECT created, id, user, text FROM notes ORDER BY created DESC LIMIT ?", (a.n,)):
        print("%s  note  %s  (%s): %s" % (row[0], row[1], row[2], row[3][:100].replace("\n", " ")))


def find_json(db, iid):
    row = db.execute("SELECT json_path FROM runs WHERE id=? UNION SELECT json_path FROM notes WHERE id=?", (iid, iid)).fetchone()
    if not row:
        sys.exit("unknown id: %s" % iid)
    if os.path.isabs(row[0]):
        return row[0]
    path = os.path.join(base_dir(), row[0])
    if not os.path.isfile(path):                    # --all-projects: relative to that project
        path = os.path.join(os.path.dirname(os.path.dirname(memory_dir())), row[0])
    return path


def cmd_show(a):
    with open(find_json(connect(), a.id)) as f:
        sys.stdout.write(f.read())


def cmd_share(a):
    db = connect()
    path = find_json(db, a.id)
    with open(path) as f:
        rec = json.load(f)
    rec["visibility"] = "private" if a.private else "shareable"
    with open(path, "w") as f:
        json.dump(rec, f, indent=1, sort_keys=True)
        f.write("\n")
    (index_note if rec["kind"] == "note" else index_run)(db, rec, path)
    db.commit()
    print("%s is now %s" % (a.id, rec["visibility"]))


def cmd_rebuild(a):
    path = os.path.join(memory_dir(), "index.sqlite")
    while _OPEN:
        _OPEN.pop().close()
    if os.path.isfile(path):
        os.remove(path)
    db = connect()
    n = db.execute("SELECT (SELECT count(*) FROM runs) + (SELECT count(*) FROM notes)").fetchone()[0]
    print("Index rebuilt from %d record(s): %s" % (n, path))


def cmd_export(a):
    """Records for a future shared knowledge base: shareable only, no absolute local paths."""
    def clean(rec):
        rec = json.loads(json.dumps(rec))
        for key in ("inputs", "outputs"):
            for f in rec.get(key, []):
                if os.path.isabs(f["path"]):
                    f["path"] = os.path.basename(f["path"])
        env = rec.get("environment", {})
        for k in ("host", "remote_dir", "remote_command"):
            env.pop(k, None)
        rec.pop("stdout", None) if not a.with_stdout else None
        rec.pop("user_source", None)
        if os.path.isabs(rec.get("cwd") or ""):
            rec["cwd"] = os.path.basename(rec["cwd"])
        if rec.get("output_dir") and os.path.isabs(rec["output_dir"]):
            rec["output_dir"] = os.path.basename(rec["output_dir"])
        rec["command"] = [os.path.basename(c) if os.path.isabs(c) else c for c in rec.get("command", [])]
        return rec

    n = 0
    with open(a.out, "w") as f:
        for sub in ("runs", "notes"):
            for rec, _ in records(sub):
                if rec.get("visibility") != "shareable" and not a.include_private:
                    continue
                if a.since and rec["created"] < a.since:
                    continue
                f.write(json.dumps(clean(rec), sort_keys=True) + "\n")
                n += 1
    print("Exported %d record(s) to %s" % (n, a.out))


def main(argv=None):
    ap = argparse.ArgumentParser(description="aCtive local memory (JSON records + SQLite index).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("init", help="set the user name that signs the records")
    s.add_argument("--user", required=True)
    sub.add_parser("whoami", help="show the user name used in the records and the current project")
    s = sub.add_parser("init-project", help="make this folder an aCtive project (.active/)")
    s.add_argument("--name", help="project name (default: the folder name)")
    s.add_argument("--path", help="project folder (default: current folder)")
    s.add_argument("--force", action="store_true", help="allow a folder normally refused (home, agent folder)")
    sub.add_parser("where", help="show the agent, user-settings, project and memory folders")
    s = sub.add_parser("projects", help="list the projects where aCtive ran (global registry)")
    s.add_argument("-v", "--verbose", action="store_true", help="also show the last record of each")
    s = sub.add_parser("exec", help="run a command and record it")
    s.add_argument("--kind", required=True, help="e.g. plot-pdfs, epump-analysis")
    s.add_argument("--input", action="append", default=[], help="input file (repeat)")
    s.add_argument("--output", action="append", default=[], help="output file (repeat)")
    s.add_argument("--analysis", help="short name of the analysis")
    s.add_argument("--tags", help="comma-separated")
    s.add_argument("command", nargs=argparse.REMAINDER)
    s = sub.add_parser("find-same", help="earlier runs of the same ePump analysis .in")
    s.add_argument("input")
    s.add_argument("--all-projects", action="store_true")
    s = sub.add_parser("note", help="save an analysis or interpretation")
    s.add_argument("text")
    s.add_argument("--runs", nargs="*", default=[])
    s.add_argument("--tags")
    s.add_argument("--shareable", action="store_true")
    s = sub.add_parser("search", help="full-text search in runs and notes")
    s.add_argument("text")
    s.add_argument("--limit", type=int, default=20)
    s.add_argument("--all-projects", action="store_true", help="search every registered project")
    s = sub.add_parser("query", help="numbers recorded from results (LIKE patterns allowed)")
    for k in ("dataset", "quantity", "kind", "user", "since"):
        s.add_argument("--" + k)
    s.add_argument("--limit", type=int, default=200)
    s.add_argument("--all-projects", action="store_true")
    s = sub.add_parser("last", help="most recent runs and notes")
    s.add_argument("n", nargs="?", type=int, default=10)
    s.add_argument("--all-projects", action="store_true")
    s = sub.add_parser("show", help="print a record")
    s.add_argument("id")
    s = sub.add_parser("share", help="mark a record shareable (for export)")
    s.add_argument("id")
    s.add_argument("--private", action="store_true", help="mark it private again")
    sub.add_parser("rebuild", help="rebuild the SQLite index from the JSON records")
    s = sub.add_parser("export", help="JSONL of shareable records for a shared knowledge base")
    s.add_argument("--out", required=True)
    s.add_argument("--since")
    s.add_argument("--include-private", action="store_true")
    s.add_argument("--with-stdout", action="store_true")
    a = ap.parse_args(argv)
    fn = {"init": cmd_init, "init-project": cmd_init_project, "where": cmd_where, "projects": cmd_projects,
          "whoami": cmd_whoami, "exec": cmd_exec, "find-same": cmd_find_same,
          "note": cmd_note, "search": cmd_search, "query": cmd_query, "last": cmd_last, "show": cmd_show,
          "share": cmd_share, "rebuild": cmd_rebuild, "export": cmd_export}[a.cmd]
    try:
        if getattr(a, "all_projects", False):
            return all_projects(fn, a)
        return fn(a) or 0
    except NoProject as e:
        print("ERROR: %s" % e)
        return 4
    finally:
        while _OPEN:
            _OPEN.pop().close()


if __name__ == "__main__":
    sys.exit(main())
