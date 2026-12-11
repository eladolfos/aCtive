# Tutorial: adding a skill to aCtive for the nuisance parameters of `.dta` files

The commands below run from the aCtive folder. The example file, `CT18ev.00.dta`, is in this folder.

This tutorial shows, step by step, how aCtive is taught something new. The example is reading the *nuisance
parameters* in the `.dta` files of the CTEQ fit.

aCtive's central idea fits in one sentence:

> **The model does not compute; it uses programs that we write and check.**

That is why a new skill always has three parts:

| Part | What it is | Who writes it |
| --- | --- | --- |
| 1. Program (driver) | A Python script that does the calculation | Us |
| 2. Command | `bin/active-nuisance`, the way to call the program | Us |
| 3. Skill | `SKILL.md`, text instructions for the model: when and how to use the command | Us; the model only reads it |

---

## Step 0. What is in the `.dta`

Each data set in a `.dta` file starts with a header like this one (from `CT18ev.00.dta`, the central
member of the CT18up fit, included in this folder):

```text
 DATA SET 101 ; NORM Fac =   0.96800 ; # of pts =  337 ; chi^2 =   375.777639 ...
R^2, r(k) =    9.790  -2.521  -0.482   0.727  -1.546  -0.535
```

The CTEQ fit treats the correlated systematic errors with nuisance parameters $r_k$:

$$
\chi^2 = \sum_i \frac{\left(D_i - T_i - \sum_k \beta_{ik}\, r_k\right)^2}{s_i^2} \;+\; \sum_k r_k^2 .
$$

- $r_k$ is the optimal shift of systematic $k$, **in units of its standard deviation**. We expect $|r_k| \lesssim 1$;
  a value with $|r_k| > 2$ is worth a look.
- The first number, $R^2$, **is not the sum of the $r_k$ but the sum of their squares**. It is the penalty
  $\sum_k r_k^2$ added to $\chi^2$.

  Check with E101:
  $(-2.521)^2 + (-0.482)^2 + 0.727^2 + (-1.546)^2 + (-0.535)^2 = 9.793 \approx 9.790$.

  The small difference comes from rounding to three decimals.
- Some data sets have no such line: they have no correlated systematics.
- The number of $r_k$ varies a lot from one set to another: E124 has 1 and E160 (HERA) has 170. They are all on a
  single line.

To see them in the terminal:

```bash
grep -n "DATA SET\|r(k)" docs/tutorials/add_a_skill/CT18ev.00.dta | head
```

---

## Step 1. Read the line with Python

It is enough to go through the file line by line and remember which data set we are in:

```python
def read_nuisance(path):
    """Return {data set: [R^2, r1, r2, ...]} from the 'R^2, r(k) =' lines."""
    result = {}
    dataset = None
    with open(path) as f:
        for line in f:
            if "DATA SET" in line:
                # " DATA SET 101 ; NORM Fac = ..."  ->  101
                dataset = int(line.split("DATA SET")[1].split(";")[0])
            if line.startswith("R^2, r(k)"):
                numbers = [float(v) for v in line.split("=")[1].split()]
                result[dataset] = numbers  # [R^2, r1, r2, ...]
    return result
```

To try it in the interpreter:

```python
>>> data = read_nuisance("docs/tutorials/add_a_skill/CT18ev.00.dta")
>>> data[101]
[9.79, -2.521, -0.482, 0.727, -1.546, -0.535]
>>> len(data)          # data sets with nuisance parameters
31
```

---

## Step 2. Check $R^2 = \sum_k r_k^2$ and flag the large $r_k$

It is always a good idea for the program to check something we already know is true. Here we recompute $R^2$ and
compare it with the value in the file. We also list the $r_k$ with $|r_k|$ above a limit, 2 by default.

```python
def main():
    path = sys.argv[1]
    limit = float(sys.argv[2]) if len(sys.argv) > 2 else 2.0

    data = read_nuisance(path)

    print(f"{'set':>5} {'N_k':>4} {'R^2':>9} {'sum r_k^2':>10}  r_k with |r_k| > {limit}")
    for dataset, numbers in data.items():
        R2 = numbers[0]
        r = numbers[1:]
        check = sum(x * x for x in r)
        big = [f"r{k}={x:+.3f}" for k, x in enumerate(r, start=1) if abs(x) > limit]
        print(f"{dataset:>5} {len(r):>4} {R2:9.3f} {check:10.3f}  {' '.join(big)}")
```

---

## Step 3. Save a table

The model must not copy numbers by hand: the program writes a file, and the model reports from it.

```python
    with open("nuisance.csv", "w") as out:
        out.write("dataset,k,r_k\n")
        for dataset, numbers in data.items():
            for k, x in enumerate(numbers[1:], start=1):
                out.write(f"{dataset},{k},{x:.3f}\n")
    print("Saved nuisance.csv")
```

### The complete program: `src/epump/dta_nuisance.py`

It goes in `src/epump/`, next to `l2_dta.py`, the other `.dta` reader.

```python
"""Read the nuisance parameters r(k) of a CTEQ .dta file.

Usage: python dta_nuisance.py FILE.dta [LIMIT]
"""
import sys


def read_nuisance(path):
    """Return {data set: [R^2, r1, r2, ...]} from the 'R^2, r(k) =' lines."""
    result = {}
    dataset = None
    with open(path) as f:
        for line in f:
            if "DATA SET" in line:
                dataset = int(line.split("DATA SET")[1].split(";")[0])
            if line.startswith("R^2, r(k)"):
                numbers = [float(v) for v in line.split("=")[1].split()]
                result[dataset] = numbers
    return result


def main():
    path = sys.argv[1]
    limit = float(sys.argv[2]) if len(sys.argv) > 2 else 2.0

    data = read_nuisance(path)

    print(f"{'set':>5} {'N_k':>4} {'R^2':>9} {'sum r_k^2':>10}  r_k with |r_k| > {limit}")
    for dataset, numbers in data.items():
        R2 = numbers[0]
        r = numbers[1:]
        check = sum(x * x for x in r)
        big = [f"r{k}={x:+.3f}" for k, x in enumerate(r, start=1) if abs(x) > limit]
        print(f"{dataset:>5} {len(r):>4} {R2:9.3f} {check:10.3f}  {' '.join(big)}")

    with open("nuisance.csv", "w") as out:
        out.write("dataset,k,r_k\n")
        for dataset, numbers in data.items():
            for k, x in enumerate(numbers[1:], start=1):
                out.write(f"{dataset},{k},{x:.3f}\n")
    print("Saved nuisance.csv")


main()
```

### Try it

```bash
python3 src/epump/dta_nuisance.py docs/tutorials/add_a_skill/CT18ev.00.dta
```

Output (trimmed):

```text
  set  N_k       R^2  sum r_k^2  r_k with |r_k| > 2.0
  101    5     9.790      9.793  r1=-2.521
  102    5    11.979     11.982  r2=-3.095
  104    5     2.023      2.023
  ...
  160  170    89.304     89.307  r53=+2.296 r114=-2.145 r135=+2.017 r164=+2.160
  ...
  250    9    22.334     22.331  r3=+3.221 r4=-2.938
  ...
  545   28    36.821     36.824  r9=+2.178 r14=+3.290 r24=+2.717 r28=-2.104
Saved nuisance.csv
```

The `R^2` and `sum r_k^2` columns agree in all 31 data sets, up to rounding: this tells us the program reads the
file correctly. `nuisance.csv` has 704 rows, one per $r_k$.

---

## Step 4. The command: `bin/active-nuisance`

The command is a three-line wrapper. `_common.sh` finds the aCtive folder from any project.

```bash
#!/bin/bash
# Nuisance parameters r(k) of a .dta file: active-nuisance FILE.dta [LIMIT]
source "$(dirname "$(readlink -f "$0" 2>/dev/null || echo "$0")")/_common.sh" 2>/dev/null || source "$(dirname "$0")/_common.sh"
exec python3 "$ACTIVE_ROOT/src/epump/dta_nuisance.py" "$@"
```

```bash
chmod +x bin/active-nuisance
active-nuisance CT18ev.00.dta 2.5      # from any project folder
```

---

## Step 5. The skill: `.claude/skills/nuisance-params/SKILL.md`

The skill has no code: it is text instructions for the model. The most important part is `description`: the model
uses it to decide **when** to use the skill, so it must contain the words a user would use.

```markdown
---
name: nuisance-params
description: Read the nuisance parameters (the shifts r(k) of the correlated systematic errors) of every data set in a CTEQ .dta file, with their penalty R^2, and list the large ones. Use when the user asks for nuisance parameters, systematic shifts, r(k), R^2, or which systematics of a data set are pulled far in a fit.
---

# nuisance-params

1. Find the `.dta` file the user means (for a Hessian set, the central one is `PREFIX.00.dta`). Never guess it: ask if it is not clear.
2. Run `active-nuisance <file.dta> [limit]` in the user's analysis folder (the limit is 2 by default).
3. Report from the printed table and `nuisance.csv` only. Never compute r(k) or R^2 by hand.
4. Explain briefly: r(k) is the shift of systematic k in units of its standard deviation; R^2 is the sum of the r(k)^2, the penalty added to chi^2. If R^2 and `sum r_k^2` differ by more than rounding, say so.
5. A data set that is missing from the table has no correlated systematics in that file.
```

---

## Step 6. Try it with the agent

Open aCtive in a project folder (`cteq-active`) and ask in plain words, without naming the skill:

> Which systematics are strongly shifted in CT18ev.00.dta?

The model reads the `description`, picks `nuisance-params`, runs `active-nuisance` and answers with the program's
numbers. For example: "E545 has four $r_k$ with $|r_k| > 2$; the largest is $r_{14} = +3.29$".

---

## Step 7. Add it to aCtive

Steps 1–5 made the three files. To make the skill part of aCtive, it also needs a document and to be listed where
users and the model see it. The full checklist is in `developer/07_adding_a_skill.md`.

### 7.1 A document: `docs/nuisance_params.md`

The document covers:
- what $r_k$ and $R^2$ are, with the formula of Step 0;
- how to run `active-nuisance`;
- the columns of the table and of `nuisance.csv`;
- how it was checked: $R^2 = \sum_k r_k^2$ in all 31 data sets of `CT18ev.00.dta`.

### 7.2 List it where it is seen

| File | What to add |
| --- | --- |
| `README.md` | A row in the skills table: `` `nuisance-params` \| Nuisance parameters r(k) and R^2 of the data sets in a .dta file \| [nuisance_params](docs/nuisance_params.md) `` |
| `AGENTS.md` | A line in the skills list: `` - `nuisance-params` for the nuisance parameters r(k) of a `.dta` file (`docs/nuisance_params.md`). `` |
| `.claude/hooks/welcome.py` | A line in the welcome message: `"  %s — Nuisance parameters r(k) of a .dta file." % skill("nuisance-params"),` |

### 7.3 Check and commit

```bash
python3 -m unittest discover -s tests       # aCtive's existing tests still pass
claude plugin validate .                    # the plugin and its skills are valid
git add src/epump/dta_nuisance.py bin/active-nuisance .claude/skills/nuisance-params \
        docs/nuisance_params.md README.md AGENTS.md .claude/hooks/welcome.py
git commit -m "Add the nuisance-params skill: r(k) and R^2 of a .dta file"
```

---

## Step 8. Release a new version

aCtive's versions are `MAJOR.MINOR.PATCH`, like Python and ROOT:

| Change | Number that goes up | Example |
| --- | --- | --- |
| A fix, or a small improvement that keeps the defaults | PATCH | 1.9.0 → 1.9.1 |
| **A new skill**, analysis or driver, or a new default | **MINOR** | **1.9.0 → 1.10.0** |
| A change of era, decided on purpose | MAJOR | 1.x → 2.0.0 |

A new skill is a MINOR release. After 1.9 comes 1.10, not 2.0.

### 8.1 Describe the change in `CHANGELOG.md`

Write it under `## [Unreleased]`, at the top:

```markdown
## [Unreleased]

### Added
- **`nuisance-params` skill**: the nuisance parameters r(k) and their penalty R^2 of every data set in a `.dta` file, with the large shifts listed (`active-nuisance`, `src/epump/dta_nuisance.py`, `docs/nuisance_params.md`).
```

### 8.2 Make the release

First as a **beta**, so the testers try it before everyone else gets it:

```bash
python3 tools/release.py 1.10.0b1           # a beta (tag v1.10.0b1)
git push origin main && git push origin v1.10.0b1
```

The testers install it with `cteq-active update beta`; other users do not see it. If something needs fixing, the
next beta is `1.10.0b2`. When the testers approve it, make the stable release:

```bash
python3 tools/release.py 1.10.0
```

The script does everything:
1. It checks that 1.10.0 is newer than the current version and that only `CHANGELOG.md` has uncommitted changes.
2. It runs all the tests. If one fails, it stops.
3. It moves the notes from `[Unreleased]` to `## [1.10.0] - <date>`.
4. It writes the new number in `VERSION` and in the two plugin manifests.
5. It commits "Release v1.10.0" and creates the tag `v1.10.0`.

### 8.3 Publish it

```bash
git push origin main && git push origin v1.10.0
```

The other users get the new version and the new skill with:

```bash
cteq-active update
```

---

## Summary

| File | Lines | What it does |
| --- | --- | --- |
| `src/epump/dta_nuisance.py` | ~40 | Reads the $r_k$, checks $R^2$ and writes `nuisance.csv` |
| `bin/active-nuisance` | 3 | Calls the program from any folder |
| `.claude/skills/nuisance-params/SKILL.md` | ~10 | Tells the model when and how to use it |
| `docs/nuisance_params.md`, `README.md`, `AGENTS.md`, `welcome.py` | a few | Tell users and the model that the skill exists |
| `CHANGELOG.md` + `tools/release.py 1.10.0` | — | The new version |

**The calculation is an ordinary program that anyone can read and test; the model only decides when to use it and
explains the result.**
