# 04 · Memory and work log

> **Key idea.** A language model forgets everything when the session ends, and a physicist forgets which input
> produced which figure. aCtive keeps a **memory per project**: every execution is recorded with its inputs, outputs,
> checksums and the numbers read from its result tables, and can be searched later ("did we already run this
> analysis?", "which run gave this χ²?"). Next to it, a **work log** keeps the same information as plain folders that
> anyone can read without aCtive.

## Why a memory

| Problem | What the memory does |
| --- | --- |
| The model has no memory between sessions | `active-memory search/query/last` let it answer questions about earlier work from records, not from guesses |
| The same ePump analysis is run twice | `active-memory find-same analysis.in` compares the settings and the checksums of the inputs before running |
| "Which input made this figure?" months later | Each record has the input files and their SHA-256, the command, where it ran, the status and duration |
| Results of different projects mix | One memory per project folder; a small per-user registry only points to the projects |
| A number in a report must be traceable | The numbers in a record (χ², theory values, PDF errors, α_s, L2) are read from the drivers' tables, never typed |

The memory is a **provenance record**: it answers *where did this come from*. It is not a cache of results and not a
place where the model writes its opinions. Interpretations go in separate **notes**, saved only when the user asks or
approves the text.

## How it is stored

```
<project>/.active/project.json                      stable id and name of the project
<project>/.active/memory/runs/YYYY/MM/<id>.json     one execution per file, written once, never edited
<project>/.active/memory/notes/YYYY/MM/<id>.json    interpretations, linked to runs, with tags
<project>/.active/memory/index.sqlite               search index, rebuilt from the JSON files
~/.active/config.json                               the user's name (signs every record)
~/.active/projects.json                             registry: where each project is, counts, last use
```

Design choices:

- **JSON files are the truth; SQLite is only an index.** A record is a small JSON file written once. The index can
  be deleted and rebuilt (`active-memory rebuild`), so it can never disagree with the records for long.
- **Plain files, standard library.** No database server, no service to keep running. The project folder can go into
  git, be copied or archived, and the records travel with it.
- **Private by default.** Records stay in the project. `active-memory share <id>` marks one as shareable, and
  `export` writes only those, without local paths or host names: the start of a future shared knowledge base for the
  group.
- **Never in the way.** Outside a project nothing is recorded. A failure to record never changes or stops a result.

## Checksums and SHA-256

A **checksum** is a short fingerprint computed from the bytes of a file. The same bytes always give the same
fingerprint; a change of a single byte gives a completely different one. Comparing two fingerprints tells whether
two files are identical without comparing, or even having, the files.

**SHA-256** is the checksum aCtive uses. It is a *cryptographic hash function*, standardized by NIST (FIPS 180-4)
and used by git, software downloads and container registries. It turns a file of any size into 256 bits, written as
64 hexadecimal characters. Two files that differ only in `Q = 100` and `Q = 101`:

```
$ shasum -a 256 a.txt b.txt
df7ea4e097e535243704405c8f71da2c006cd4af00cb5f1e33b28dda79d62d2a  a.txt     Q = 100
6aa8cafc5ebce9e3d3db19eb82f44d0dd9463f7d171d837d9930e7b26776ee3e  b.txt     Q = 101
```

Its properties are what make it useful as evidence:

| Property | What it means |
| --- | --- |
| Deterministic | The same file gives the same SHA-256 on any computer, at any time (`shasum -a 256`, `sha256sum`, Python's `hashlib`) |
| Sensitive | Changing one character changes about half of the bits: the two fingerprints above have nothing in common |
| Collision resistant | Nobody knows how to make two different files with the same SHA-256, even on purpose, so equal fingerprints mean equal files |
| One way | The fingerprint does not contain the file and the file cannot be rebuilt from it; it is not encryption, only identification |

**Why it matters for aCtive.**

- **Exact provenance.** A record does not say "it used `CT18up.dta`"; it says which *content*. If someone edits a
  data file and keeps its name, the checksum changes and the record shows that the run used a different file.
- **Without copying the inputs.** PDF sets and `.root` files are large. A 64-character fingerprint identifies them
  exactly; the record stays small.
- **Recognising the same analysis.** `find-same` builds `input_hash` (itself a SHA-256 of the settings and of the
  inputs' checksums) and looks it up: equal hash, same calculation, whatever the file names or folders.
- **Recognising the same result.** `outputs_hash` says whether two runs produced byte-identical tables, which is how
  the determinism of the drivers is checked and how a repeated `fetch` is not recorded twice.
- **The ePump image.** The record of an HPCC run holds the SHA-256 of the `.sif` image, so it is known exactly which
  build of ePump computed the result, even if a file with the same name is replaced later.
- **Checking by hand.** Anyone can verify a record with `shasum -a 256 <file>` and compare it with the record,
  without aCtive.

## A run record (JSON)

One file per execution, `runs/YYYY/MM/<id>.json`, written once and never edited. This is a real record, made by
`active-memory exec --kind pdf-correlation --input corr.json --output plots/c.tsv -- active-pdf-corr corr.json` in a
test project (the console output is shortened):

```json
{
 "schema": 1,
 "id": "20261209T014053Z_pdf-correlation_36043d",
 "kind": "pdf-correlation",
 "project": {"id": "883692897ba8465096ce24a64837fc6a", "name": "demo"},
 "user": "Demo User", "user_source": "config",
 "created": "2026-12-09T01:40:53Z", "seconds": 5.192,
 "aCtive_version": "1.6.1",
 "status": "ok", "exit_code": 0,
 "command": ["/Users/elser/Documents/aCtive/bin/active-pdf-corr", "corr.json"],
 "environment": {"where": "local", "host": "eladolfosMac.local"},
 "inputs":  [{"role": "input",  "path": "corr.json",   "sha256": "277ff9dd…3b676"}],
 "outputs": [{"role": "output", "path": "plots/c.tsv", "sha256": "f577fe1f…780e7"}],
 "input_hash": "ed71c28b…c8125", "outputs_hash": "520f75b1…0af",
 "analysis": null, "output_dir": null,
 "metrics": [], "tags": [],
 "stdout": "PDF correlation: CT18NNLO (hessian, 29 eigenvector directions), pairs g-u, Q1 = …",
 "visibility": "private"
}
```

| Field | Meaning |
| --- | --- |
| `schema` | Version of the record format (1). A future format change can still read old records |
| `id` | `<UTC time>_<kind>_<6 hex>`: sorts by time, says what ran, and the 6 characters of a SHA-256 make it unique |
| `kind` | The skill or tool: `plot-pdfs`, `epump-run`, `epump-optimize`, `l2-dta`, `pdf-correlation`, … |
| `project` | The project's stable id and name, from `.active/project.json` |
| `user`, `user_source` | Who ran it, and where the name came from (`config`: `~/.active/config.json`) |
| `created`, `seconds` | Start time (UTC) and duration |
| `aCtive_version` | The aCtive release that ran it |
| `status`, `exit_code` | `ok` or `failed`; failed runs are recorded too |
| `command`, `environment` | The exact command, and where it ran: `local`, or `hpcc` with the host, the image and its SHA-256 |
| `inputs`, `outputs` | Files with role, path (relative to the project when inside it) and SHA-256. A folder, such as a PDF set, gets `listing_sha256`: a checksum of its file names and sizes |
| `input_hash` | Fingerprint of *what was computed*. By default the SHA-256 of the kind, the command and the input checksums. For ePump it is built from the scientific settings only (actions, data, theory, PDF, tolerance), leaving out `SIF`, `OUTPUT_DIR` and SLURM resources, so the same analysis run elsewhere has the same hash |
| `outputs_hash` | Fingerprint of the output files: two runs with the same `input_hash` and `outputs_hash` gave the same result |
| `analysis`, `output_dir` | ePump: the analysis name and its output folder |
| `metrics` | Numbers read from the driver's result tables, one entry per number (below) |
| `tags`, `stdout`, `visibility` | Labels; the last 20 000 characters of the console output; `private` or `shareable` |

**Metrics.** ePump, optimization and L2 runs list the numbers of their tables, each as
`{"dataset": …, "quantity": …, "point": …, "value": …}`:

| From the table | `dataset` | `quantity` | `point` |
| --- | --- | --- | --- |
| `epump_chi2.tsv` | the data file | `npoints`, `old_chi2`, `new_chi2` | — |
| `epump_observables.tsv` | the data file | `data`, `old_theory`, `old_pdf_error`, `new_theory`, `new_pdf_error` | the data point |
| `epump_alphas.tsv` | — | `old_<quantity>`, `new_<quantity>` | — |
| optimization | — | `share` of each eigenvector | the eigenvector |

The values are copied from the tables by code, never typed. Runs made through `active-memory exec` (plots,
correlation maps) have no metrics: their numbers stay in their own tables and figure data.

## A note (JSON)

`notes/YYYY/MM/<id>.json` holds an interpretation, linked to runs. It is written only when the user asks or approves
the text:

```json
{
 "schema": 1, "id": "20261209T014058Z_note_30d2c5", "kind": "note",
 "project": {"id": "883692897ba8465096ce24a64837fc6a", "name": "demo"},
 "user": "Demo User", "user_source": "config", "created": "2026-12-09T01:40:58Z", "aCtive_version": "1.6.1",
 "text": "g-u correlation is weak above x=0.1",
 "runs": ["20261209T014053Z_pdf-correlation_36043d"],
 "tags": ["demo"], "visibility": "private"
}
```

## The SQLite index

`.active/memory/index.sqlite` holds the same information as tables, so that searches do not have to open every JSON
file. The tables (`DDL` in `src/core/memory.py`):

```sql
CREATE TABLE meta      (key TEXT PRIMARY KEY, value TEXT);                -- schema version of the index
CREATE TABLE runs      (id TEXT PRIMARY KEY, kind TEXT, user TEXT, created TEXT, status TEXT, seconds REAL,
                        input_hash TEXT, outputs_hash TEXT, aCtive_version TEXT, location TEXT, analysis TEXT,
                        output_dir TEXT, visibility TEXT, json_path TEXT);   -- one row per run
CREATE TABLE files     (run_id TEXT, direction TEXT, role TEXT, path TEXT, sha256 TEXT);   -- 'in' / 'out'
CREATE TABLE metrics   (run_id TEXT, dataset TEXT, quantity TEXT, point INTEGER, value REAL);
CREATE TABLE notes     (id TEXT PRIMARY KEY, user TEXT, created TEXT, text TEXT, visibility TEXT, json_path TEXT);
CREATE TABLE note_runs (note_id TEXT, run_id TEXT);                       -- which runs a note talks about
CREATE TABLE tags      (item_id TEXT, tag TEXT);                          -- tags of runs and notes
CREATE INDEX runs_hash ON runs(input_hash);                               -- find-same
CREATE INDEX metrics_q ON metrics(dataset, quantity);                     -- query
CREATE INDEX files_sha ON files(sha256);                                  -- which run used/made this file
CREATE VIRTUAL TABLE search USING fts5(item_id UNINDEXED, kind UNINDEXED, text, tokenize='trigram');
```

```mermaid
erDiagram
    runs ||--o{ files : "inputs and outputs"
    runs ||--o{ metrics : "numbers from tables"
    runs ||--o{ tags : ""
    notes ||--o{ note_runs : ""
    runs ||--o{ note_runs : ""
    notes ||--o{ tags : ""
    runs ||--|| search : "text"
    notes ||--|| search : "text"
```

`search` is a full-text table (SQLite's FTS5). The `trigram` tokenizer indexes every group of three characters, so
`search "higgs"` finds `ggHiggsXsec`. Each run's row holds its kind, user, status, analysis, place, data sets, tags,
input paths and command; each note's row its text and tags. If the SQLite library has no trigram tokenizer, word
FTS5 is used, and without FTS5 a plain table searched with `LIKE`.

`json_path` points back to the record: the index says *which* record, the JSON file says *everything*.

### What happens when a run is recorded

`memory.record_run` (also used by `record_epump` and `record_optimize`):

1. Computes the checksums of the inputs and outputs, `input_hash` and `outputs_hash`, and builds the record.
2. `connect()` opens `index.sqlite` and runs the `CREATE … IF NOT EXISTS` statements. If the file did not exist, it
   rebuilds the whole index from the JSON files first.
3. Checks for the same result recorded before:
   `SELECT id FROM runs WHERE kind=? AND input_hash=? AND outputs_hash=? AND status=?`.
   If found (a repeated `fetch`, say), no new record is written; the work log still logs the execution and points to
   the existing record.
4. Writes the JSON file atomically: to `<id>.json.tmp`, then renamed, so a record is never half-written.
5. `index_run` deletes any rows of that id and inserts the new ones:
   `INSERT INTO runs …`, one `INSERT INTO files` per input and output, `metrics`, `tags`, and one `search` row.
6. `COMMIT`, then updates the per-user registry `~/.active/projects.json` and writes the work log folder.

### How the commands use it

| Command | SQL |
| --- | --- |
| `active-memory find-same analysis.in` | `SELECT id FROM runs WHERE input_hash=?` (the fingerprint of the `.in`), then its χ² from `metrics` |
| `active-memory search "higgs"` | `SELECT item_id, kind FROM search WHERE search MATCH '"higgs"' ORDER BY rank` |
| `active-memory query --dataset X --quantity new_chi2` | `SELECT … FROM metrics m JOIN runs r ON r.id = m.run_id WHERE m.dataset LIKE ? AND m.quantity LIKE ? ORDER BY r.created …` |
| `active-memory last` | `SELECT id FROM runs ORDER BY created DESC LIMIT ?` |
| `active-memory show <id>` | `SELECT json_path FROM runs WHERE id=?`, then prints the JSON file |
| `active-memory rebuild` | `DELETE FROM` every table, then reads every JSON file and indexes it again |

### Why SQLite, and not a CSV or another text file

The records themselves *are* plain text (JSON), and people get a plain-text index too: `active_worklog/index.tsv`,
one line per execution. SQLite is only the **search index** for the tools, and was chosen for what a text file would
make us write by hand:

| Need | With SQLite | With CSV or text files |
| --- | --- | --- |
| Combine tables: the χ² of data set X in every run since a date, with the run's kind and user | One `JOIN` with filters | Read several files and join them in code |
| Search any part of a word in thousands of rows, ranked | FTS5 trigram index | Read and scan every line, every time |
| Find a run by its `input_hash` without reading all records | `runs_hash` index | Scan everything |
| Several values per run (an ePump run has a metric per data point: thousands of rows) | A `metrics` table | One CSV per kind of row, or nested values that CSV cannot hold |
| Two sessions, or a `fetch` and a plot, writing at the same time | Transactions and locking: never a broken file | Two appends can interleave lines |
| Notes with commas, quotes or new lines | Stored as they are | Quoting rules, easy to break |
| Installation | `sqlite3` is in Python's standard library; one file, no server | — |

And because the JSON files are the truth, the index costs nothing to lose: deleting `index.sqlite` only means the
next command rebuilds it (`active-memory rebuild` does it on demand). It is binary, so `.active/.gitignore` keeps it
out of git while the JSON records can be versioned.

### Limits

- `active-memory exec` checksums only the files it is given (`--input`, `--output`): for a plot, the configuration
  and the main output, not the PDF set files it read. ePump, optimization and L2 runs record all their inputs,
  including the PDF set (`listing_sha256`).
- Only ePump, optimization and L2 runs have `metrics`, so `query` finds numbers from those.

## How runs are recorded

ePump, optimization and L2 runs are recorded by their drivers (`memory.record_epump`, `record_optimize`,
`record_run`), including failed runs; SLURM jobs on HPCC are recorded when their results are fetched. The plotting
tools are run through `active-memory exec … -- <command>`, which runs the command and records it. Every new driver
must be recorded one of these two ways (chapter [07](07_adding_a_skill.md)).

## The work log

The memory is made for searching. The **work log** is made for people: one readable folder per execution, written by
`src/core/worklog.py` every time `memory.record_run` records a run.

```
<project>/active_worklog/
  index.tsv                                   one line per execution
  2026-12-07_174338_epump-optimize_opt/
    runcard/opt.in                            the input as written
    runcard_hpcc.in                           the input that ran on HPCC (HPCC runs only)
    command.txt                               what ran, where, which image (and its SHA-256), status, duration,
                                              and how to run it again by hand
    run.log                                   the log and console output
    record.json                               the full memory record
    manifest.json                             the driver's own list of what it wrote (when it writes one)
    results/                                  small results: tables and figure data
```

Runs on HPCC also get a copy in `~/active_worklog/<project>-<id8>/` there, so collaborators with access to HPCC see
them too. The protection hook refuses to delete, move or hand-edit a work log.

### Why the names

**`active_worklog/`.** A *work log* is the old lab-notebook term for a record of what was done. The `active_` prefix
keeps it apart from any `logs/` or `worklog/` folder of the user, and gives it a name that is unique enough for the
protection hook to recognise **by name alone**, in any project and in the HPCC home, without a list of paths.

**The folder of one execution: `<date>_<time>_<kind>_<analysis>`.** For example
`2026-12-07_174338_epump-optimize_opt`:

| Part | Example | Why |
| --- | --- | --- |
| Date | `2026-12-07` | Year first, so alphabetical order is chronological: `ls` shows the runs in the order they ran |
| Time | `174338` | Hour, minute, second (17:43:38), in **UTC** like every time aCtive records, so runs from a laptop and from HPCC in another time zone still sort correctly. It can differ from the local clock (Michigan is UTC−5 in winter, UTC−4 in summer) |
| Kind | `epump-optimize` | Which tool ran: `plot-pdfs`, `epump-run`, `epump-optimize`, `l2-dta`, `pdf-correlation`, … (the record's `kind`) |
| Analysis | `opt` | The name of the input without its extension (`opt.in` → `opt`), for ePump, optimization and L2 runs, or `--analysis` given to `active-memory exec`. Plots usually have none, and the part is left out |

Characters other than letters, digits and `_ . + -` become `_`, so the name works in every shell and file system.
Two executions in the same second get the last 6 characters of the run id appended.

**Why not just the memory id?** The record id, `20261209T014053Z_pdf-correlation_36043d`, is made for programs: a
compact ISO time (`T` separates date and time, `Z` means UTC) and a hash suffix that makes it unique. The work log
folder is made for people: dashes in the date, no hash, and the analysis name. Both are linked: `index.tsv` has the
run id next to the folder, and `record.json` inside the folder is the full record.

**The files inside.**

| Name | Why it is called that |
| --- | --- |
| `runcard/` | *Run card* is the HEP name for the file that configures a run (as MadGraph's `run_card.dat`). A folder, because a run can have more than one |
| `runcard_hpcc.in` | The same run card as it ran on HPCC: aCtive replaces the image path and the folders there, so both versions are kept |
| `command.txt` | The command line, and around it what is needed to repeat it: where, which image and its SHA-256, status, times; it ends with *to run it again* (below) |
| `run.log` | The program's log files and its console output, in one place |
| `record.json` | The same JSON as the memory record (`.active/memory/runs/…`), so the folder is complete on its own, e.g. when copied to HPCC |
| `manifest.json` | Written by the ePump drivers themselves: their own list of what they produced |
| `results/` | Copies of the small text results (`.tsv`, `.csv`, `.json`, up to 2 MB each) and of the figure data; heavy files (`.pds`, `.root`, figures) stay in the run's output folder |

### Running it again by hand

Every driver is `python3 <driver> <file>` and every aCtive command is a name for one (`active-l2` runs
`src/epump/run_l2.py`), so a run can be repeated without the agent. The end of `command.txt` says how:

```
to run it again
  here, from the folder it ran in:
    cd /Users/me/CT18L2Sensitivity
    active-hpcc run l2.in
  the same without the agent (the driver reads the same input; plots need the cteq-active Python):
    python3 <aCtive folder>/src/epump/hpcc_epump.py run l2.in
  on HPCC, where the driver and its input were copied (runcard_hpcc.in is that input):
    ssh hpcc.msu.edu
    ssh dev-amd20
    cd /mnt/home/me/active_runs/CT18L2Sensitivity-740a9b44/l2
    python3 run_l2.py /mnt/home/me/active_runs/CT18L2Sensitivity-740a9b44/l2/m/Users/me/CT18L2Sensitivity/l2.in
  runcard/ keeps the input as it was then; to repeat that version, copy it beside l2.in
  under a new name (its relative paths start from its own folder) and run that.
```

For this the record keeps `cwd`, the folder the command ran in (relative to the project), and HPCC runs keep
`remote_dir` and `remote_command` in `environment`. Drivers record their own file name (`run_l2.py l2.in`), shown
as the command (`active-l2 l2.in`); `active-memory exec` records an aCtive command by its name, not by the path of
this installation. `active-memory export` removes the HPCC folder and command, which are personal paths.

**`index.tsv`.** One line per execution with the columns `created run_id kind analysis status where project folder`.
TSV (tab-separated values) rather than CSV, because paths and names may contain commas but never tabs; it opens in a
spreadsheet and works with `grep`, `sort` and `awk`.

**`<project>-<id8>` on HPCC.** All of a user's projects share one HPCC home, so each gets a folder named after the
project plus the first 8 characters of its id (for example `demo-88369289`). Two projects called `test` on two
laptops do not mix.

## How the model uses it

`AGENTS.md` tells the model to run `find-same` before an ePump analysis, to answer questions about earlier work with
`search`, `query`, `last` and `show` and to quote what they print, and never to edit memory files by hand.
