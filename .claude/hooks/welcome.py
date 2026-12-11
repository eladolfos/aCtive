#!/usr/bin/env python3
"""SessionStart hook of aCtive: welcome message for the user, and start-up instructions plus
the agent rules (AGENTS.md) for Claude. Prints one JSON object on stdout.

Runs as a plugin hook (cteq-active launcher: claude --plugin-dir <agent>, in the user's
project folder), from .claude/settings.json when Claude Code is opened in the agent folder
itself (development), and with --codex for `cteq-active --codex`: then it prints
{"welcome", "instructions"}; the launcher shows the welcome in the terminal and passes the
instructions to Codex (developer_instructions), with the skills listed by file path, the way
Codex lists the skills of installed plugins. The agent folder is found from this file; the project folder is the one
Claude Code runs in. Claude Code shows the message without colors and caps hook output at
10,000 characters per field, so the logo is the small monochrome src/assets/logo_welcome.txt.
"""
import json
import os
import re
import subprocess
import sys

AGENT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WORK = os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
PLUGIN = bool(os.environ.get("CLAUDE_PLUGIN_ROOT"))
CODEX = "--codex" in sys.argv[1:]
sys.path[:0] = [os.path.join(AGENT, "tools"), os.path.join(AGENT, "src", "core")]


def read(path, default=""):
    try:
        with open(os.path.join(AGENT, path), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return default


def skill(name):
    return "/cteq-active:" + name if PLUGIN else name


def skills_index():
    """[(name, description, absolute SKILL.md path)] from the skills' frontmatter."""
    out = []
    base = os.path.join(AGENT, ".claude", "skills")
    for d in sorted(os.listdir(base)) if os.path.isdir(base) else []:
        path = os.path.join(base, d, "SKILL.md")
        if not os.path.isfile(path):
            continue
        meta = {}
        with open(path, encoding="utf-8") as f:
            lines = f.read().split("\n")
        if lines and lines[0].strip() == "---":
            for l in lines[1:]:
                if l.strip() == "---":
                    break
                if ":" in l:
                    k, v = l.split(":", 1)
                    meta[k.strip()] = v.strip()
        out.append((meta.get("name", d), meta.get("description", ""), path,
                    meta.get("disable-model-invocation", "").lower() == "true"))
    return out


version = read("VERSION", "unknown").strip()
if re.match(r"^\d+\.\d+\.\d+b\d+$", version):
    version += " (beta)"                     # a test version: cteq-active update stable goes back
try:                                         # the welcome message must never fail
    import check_env
    env = check_env.status()
except Exception as e:
    env = {"code": 9, "message": "environment check failed: %s" % e}
try:
    import memory
    root = memory.project_root(WORK)
    info = memory.project_info(root) if root else {}
    user = memory.load_config().get("user")
    hpcc_cfg = os.path.isfile(os.path.join(memory.active_home(), "hpcc.json"))
except Exception:
    root, info, user, hpcc_cfg = None, {}, None, False
in_agent = os.path.realpath(WORK) == os.path.realpath(AGENT)

env_mark = {0: "OK", 1: "INCOMPLETE", 2: "MISSING", 3: "NO CONDA"}.get(env["code"], "UNKNOWN")
env_line = "Conda environment: [%s] %s" % (env_mark, env["message"])
if env.get("fix") and env["code"] != 0:
    env_line += "\n  fix: %s   (or start with cteq-active, which offers to do it)" % env["fix"]
if in_agent:
    proj_line = "Folder: the aCtive agent folder itself (development). Work on analyses in a project folder: cteq-active there."
elif root:
    proj_line = "Project: %s  (%s; memory in .active/memory)" % (info.get("name"), root)
else:
    proj_line = "Project: none yet in %s  (the agent will ask before creating .active/ here)" % WORK

welcome = "\n".join([
    "",                       # Claude Code prefixes "SessionStart:startup says:": start the logo
    "",                       # on its own line, after a blank one
    read("src/assets/logo_welcome.txt").rstrip("\n"),
    "",
    "aCtive v%s — Agent for Common Tasks, Inference & Visual Evaluation" % version,
    "Authors: Elser Lopez, Claude, and Codex",
    "",
    proj_line,
    env_line,
    "",
    "Skills",
    "  %s — Compare LHAPDF sets: ratios and uncertainty bands." % skill("plot-pdfs"),
    "  %s — Correlation cosines or L2 from supplied member values." % skill("epump-analysis"),
    "  %s — Correlation maps between two PDF flavors in the (x1, x2) plane." % skill("pdf-correlation"),
    "  %s — The C++ ePump update on MSU HPCC from an analysis .in file." % skill("epump-run"),
    "  %s — L2 sensitivities from a Hessian set's .dta/.pds files." % skill("l2-sensitivity"),
    "",
    "ePump runs on MSU HPCC. Open a connection in a terminal%s:" % ("" if CODEX else " (or after ! if you log in with an SSH key)"),
    "  ssh -o ControlMaster=auto -o ControlPath=~/.ssh/cm-%r@%h:%p -o ControlPersist=8h -fN hpcc.msu.edu",
    "",
    "Try asking: “What inputs do I need to compare two PDF sets?”",
    "Basic PDF plotting tutorial: https://github.com/eladolfos/Agentic_PDF_Plot_Tutorial",
])

steps = []
if not in_agent and not root:
    steps.append("this folder (%s) is not an aCtive project yet: ask the user whether to make it one, then run "
                 "`active-memory init-project` (never in the home folder or the agent folder); until then runs "
                 "are not recorded" % WORK)
if not user:
    steps.append("ask for the user's name for the memory records and run `active-memory init --user \"<name>\"`")
steps.append("ask the user to connect to MSU HPCC (command in rule 6) and %s; users who only want PDF plots may "
             "skip this" % ("show `active-hpcc status` and ask them to confirm the image folder" if hpcc_cfg else
                            "for the HPCC folder that holds the ePump image (suggest /mnt/research/CT25NLO), then run "
                            "`active-hpcc connect --folder <folder>`"))
if env["code"] != 0:
    steps.append("tell the user the conda environment problem (%s) and its fix (%s)" % (env["message"], env.get("fix", "")))

context = ("This is aCtive v%s. Agent folder (code, never data): %s. Project folder (the user's work): %s. "
           "The active-* commands are in %s/bin (on PATH when started with cteq-active; otherwise call them with "
           "that path). In your first message, greet the user and: %s.\n\n%s"
           % (version, AGENT, WORK, AGENT, "; ".join("(%d) %s" % (i + 1, s) for i, s in enumerate(steps)),
              read("AGENTS.md")))
if in_agent and not CODEX:
    # Development session in the agent folder itself: CLAUDE.md applies, not the user start-up steps.
    context = ("This session is in the aCtive agent folder (%s): DEVELOPMENT mode, aCtive v%s. Follow CLAUDE.md "
               "(layout, commands, conventions, testing safety, release rules). Do NOT run the user start-up steps "
               "of AGENTS.md (HPCC connection, user name, creating .active/ projects): AGENTS.md describes how aCtive "
               "behaves for its users and is the text being developed here." % (AGENT, version))

if CODEX:
    lines = ["", "aCtive skills. Read the SKILL.md file and follow it when a request matches its description "
             "(the ones marked 'user request only' only when the user explicitly asks):"]
    for name, desc, path, manual in skills_index():
        lines.append("- %s: %s%s (file: %s)" % (name, desc, " [user request only]" if manual else "", path))
    instructions = context.replace("(on PATH when started with cteq-active; otherwise call them with that path)",
                                   "(on PATH: this session was started with cteq-active --codex)") + "\n".join(lines)
    print(json.dumps({"welcome": welcome.replace("Skills\n", "Skills (Codex: ask for them by name)\n", 1),
                      "instructions": instructions}, ensure_ascii=False))
    sys.exit(0)

welcome = welcome[:9900]           # never exceed the hook limit (the message would be replaced by a file path)
context = context[:9900]
print(json.dumps({"systemMessage": welcome,
                  "hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": context}},
                 ensure_ascii=False))
