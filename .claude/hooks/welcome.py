#!/usr/bin/env python3
"""SessionStart hook of aCtive: version and first steps (shown to the user), plus the
start-up instructions for the agent. Prints one JSON object on stdout.

The version comes from the VERSION file. Claude Code shows this message without colors and
caps it at 10,000 characters, so it uses the small monochrome block logo
src/logo_welcome.txt (tools/make_logo.py --mono). The colored logo is printed by ./active.
"""
import json
import os

ROOT = os.environ.get("CLAUDE_PROJECT_DIR") or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def read(path, default=""):
    try:
        with open(os.path.join(ROOT, path), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return default


version = read("VERSION", "unknown").strip()
logo = read("src/logo_welcome.txt").rstrip("\n")

welcome = "\n".join([
    "",                       # Claude Code prefixes "SessionStart:startup says:": start the logo
    "",                       # on its own line, after a blank one
    logo,
    "",
    "aCtive v%s — Agent for Common Tasks, Inference & Visual Evaluation" % version,
    "Authors: Elser Lopez, Claude, and Codex",
    "",
    "Available skills",
    "  plot-pdfs — Compare LHAPDF sets and plot PDF ratios and uncertainty bands.",
    "  epump-analysis — Plot correlation cosines or L2 sensitivities from matched eigenvector inputs.",
    "  epump-run — Run the C++ ePump update on MSU HPCC from an analysis .in file.",
    "",
    "ePump runs on MSU HPCC. First open a connection in a terminal (or after ! in Claude Code if you log in with an SSH key):",
    "  ssh -o ControlMaster=auto -o ControlPath=~/.ssh/cm-%r@%h:%p -o ControlPersist=8h -fN hpcc.msu.edu",
    "then tell the agent the HPCC folder with the ePump image, e.g. /mnt/research/CT25NLO",
    "",
    "Try asking: “What inputs do I need to compare two PDF sets?”",
    "",
    "Basic PDF plotting tutorial: https://github.com/eladolfos/Agentic_PDF_Plot_Tutorial",
    "Already built the tutorial agent? From aCtive, run:",
    "  python3 combine-tutorial.py \"/path/to/PDFPlot\"",
    "Replace the path with your existing agent folder.",
])

context = (
    "This is aCtive v%s. Session start, before anything else: greet the user and ask them (1) to connect to MSU HPCC "
    "by running `ssh -o ControlMaster=auto -o ControlPath=~/.ssh/cm-%%r@%%h:%%p -o ControlPersist=8h -fN hpcc.msu.edu` "
    "in a terminal, or after ! in Claude Code if they use an SSH key; they log in with their own credentials, never ask "
    "for passwords, and (2) for the HPCC folder that holds the ePump image (suggest /mnt/research/CT25NLO). Then run "
    "`python3 src/hpcc_epump.py connect --folder <their folder>` and report the image path and SHA-256 it prints. "
    "If .epump_hpcc.json already exists, show `python3 src/hpcc_epump.py status` and ask them to confirm or change "
    "the folder instead. If the user only wants PDF plots, they may skip this." % version)

welcome = welcome[:9900]           # never exceed the hook limit (the message would be replaced by a file path)
print(json.dumps({"systemMessage": welcome,
                  "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": context}},
                 ensure_ascii=False))
