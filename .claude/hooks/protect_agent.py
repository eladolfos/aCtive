#!/usr/bin/env python3
"""
PreToolUse hook: keep sessions from deleting or changing protected software folders.

Protected folders:
- the aCtive agent folder (this file's folder, two levels up): no deletions, moves or edits from a user session;
  a development session (the project folder is the agent folder) is not restricted there;
- the shared CT25NLO software on MSU HPCC, /mnt/research/CT25NLO/software (ePump images): never deleted, moved or
  overwritten in place (rm, mv, sed -i, rsync --delete, git reset, ...), from any session. Copying a file into it
  (cp, scp, rsync without --delete) is allowed only in a development session (CLAUDE.md: run_epump_C.py is copied
  there after a change). Commands sent through ssh, bash -c and the like are read as well.
- every work log, a folder named active_worklog (in a project, or ~/active_worklog on HPCC): the record of what
  ran. It is written only by aCtive's tools; deletions and moves are refused in every session, edits by hand in
  user sessions.
More folders can be added with ACTIVE_PROTECTED (paths separated by ':'), treated as the shared software.

What is refused: Write, Edit, MultiEdit and NotebookEdit on a protected file; a Bash command that runs a deleting
or changing program (rm, rmdir, mv, unlink, shred, truncate, chmod, find -delete, sed -i, git clean/reset/..., dd
of=, cp/rsync/scp into, rsync --delete, redirections > >> and tee) on a protected path, written as an absolute path,
with ~, $ACTIVE_ROOT, $CLAUDE_PLUGIN_ROOT, host:/path, relative, or after cd. `cteq-active update` is allowed.

This is a safety net that reads the command text, not a sandbox: AGENTS.md states the same rule for the model.
Standard library only; any error lets the call through (a broken guard must not stop the user's work).
"""
import json
import os
import posixpath
import re
import shlex
import sys

AGENT = os.path.realpath(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
SHARED = ["/mnt/research/CT25NLO/software"] + [p.rstrip("/") for p in os.environ.get("ACTIVE_PROTECTED", "").split(":") if p]
EDIT_TOOLS = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
DELETE_ANY = {"rm", "rmdir", "mv", "unlink", "shred", "truncate", "srm", "trash", "chmod", "chown", "chgrp"}
WRITE_ANY = {"touch", "patch", "tee", "mkdir"}             # change a protected path given as any argument
WRITE_DEST = {"cp", "ln", "install", "rsync", "scp"}       # change the destination (last argument)
GIT_CHANGES = {"clean", "reset", "checkout", "restore", "rm", "mv", "stash", "switch", "rebase", "merge", "pull",
               "commit", "apply", "am", "revert", "cherry-pick", "init", "add"}
PREFIXES = {"sudo", "command", "nice", "nohup", "time", "env", "xargs", "exec", "srun", "apptainer", "singularity"}
OPERATORS = {";", "&&", "||", "|", "&", "(", ")", "|&"}


def resolve(path, cwd):
    """Absolute, normalized form of a path written in a command (host: prefix, ~ and variables expanded)."""
    env = dict(os.environ, ACTIVE_ROOT=AGENT, CLAUDE_PLUGIN_ROOT=AGENT)
    p = re.sub(r"^[\w.@-]+:(?=/|~)", "", path)                # rsync/scp host:/path
    p = re.sub(r"\$\{?(\w+)\}?", lambda m: env.get(m.group(1), m.group(0)), os.path.expanduser(p))
    return posixpath.normpath(p if posixpath.isabs(p) else posixpath.join(cwd, p))


def owner(path, cwd):
    """'agent', 'shared', 'worklog' or None: which protected folder the path is in."""
    if not path or path.startswith("-"):
        return None
    p = resolve(path, cwd)
    if "active_worklog" in p.split("/"):
        return "worklog"
    for q in {p, os.path.realpath(p)}:
        if q == AGENT or q.startswith(AGENT + "/"):
            return "agent"
        for s in SHARED:
            for r in {s, os.path.realpath(s)}:
                if q == r or q.startswith(r + "/"):
                    return "shared"
    return None


def segments(command):
    """The simple commands of a command line: lists of words, with redirection targets as ('>', path)."""
    lex = shlex.shlex(command.replace("\n", " ; "), posix=True, punctuation_chars=";&|()<>")
    lex.whitespace_split = True
    try:
        tokens = list(lex)
    except ValueError:
        tokens = command.split()
    seg, out = [], []
    it = iter(tokens)
    for t in it:
        if t in OPERATORS:
            out.append(seg)
            seg = []
        elif set(t) <= set("<>&") and ">" in t:             # > >> &> >&: the next word is written to
            if seg and isinstance(seg[-1], str) and re.fullmatch(r"\d", seg[-1]):
                seg.pop()                                    # the 2 of 2>
            target = next(it, "")
            if not (t.endswith("&") and re.fullmatch(r"\d|-", target)):   # 2>&1 writes no file
                seg.append((">", target))
        else:
            seg.append(t)
    out.append(seg)
    return [s for s in out if s]


def scan(command, cwd, found, depth=0):
    """Add (kind, what, owner, path) to found for every change of a protected path; kind is 'delete' or 'write'."""
    for seg in segments(command):
        words = [w for w in seg if not isinstance(w, tuple)]
        for _, p in (w for w in seg if isinstance(w, tuple)):
            if owner(p, cwd):
                found.append(("write", "output redirection", owner(p, cwd), p))
        while words and (re.fullmatch(r"\w+=.*", words[0]) or os.path.basename(words[0]) in PREFIXES):
            words = words[1:]
        if not words:
            continue
        prog, args = os.path.basename(words[0]), words[1:]
        if depth < 3:                                        # ssh host "...", bash -c "...", eval "..."
            remote = prog in ("ssh", "gsissh")
            for a in args:
                if re.search(r"\s", a):
                    scan(a, "~" if remote else cwd, found, depth + 1)
        if prog == "cd":                                     # later commands run there
            cwd = resolve(args[0] if args else "~", cwd)
            continue
        paths = [a for a in args if not a.startswith("-")]
        here = owner(cwd, "/")
        hit = lambda a: owner(a.split("=", 1)[1] if a.startswith(("of=", "--git-dir=", "--work-tree=")) else a, cwd)
        inner = [a for a in args if hit(a)]
        if prog in DELETE_ANY and (inner or (here and paths)):
            for a in inner or paths[:1]:
                found.append(("delete", prog, hit(a) or here, a))
        elif prog in WRITE_ANY and inner:
            for a in inner:
                found.append(("write", prog, hit(a), a))
        elif prog in WRITE_DEST and paths and owner(paths[-1], cwd):
            deleting = prog == "rsync" and any(a.startswith("--delete") or a == "--remove-source-files" for a in args)
            found.append(("delete" if deleting else "write", prog + (" --delete" if deleting else ""),
                          owner(paths[-1], cwd), paths[-1]))
        elif prog == "dd" and any(a.startswith("of=") for a in inner):
            found.append(("write", "dd of=", hit(inner[0]), inner[0]))
        elif prog == "find" and (inner or here) and {"-delete", "-exec", "-execdir", "-ok"} & set(args):
            found.append(("delete", "find -delete/-exec", (hit(inner[0]) if inner else here), inner[0] if inner else cwd))
        elif prog in ("sed", "perl", "ruby") and (inner or (here and paths)) and \
                any(a.startswith(("-i", "-pi", "--in-place")) for a in args):
            found.append(("delete", prog + " -i", hit(inner[0]) if inner else here, inner[0] if inner else cwd))
        elif prog == "git" and GIT_CHANGES & set(args) and (inner or here):
            found.append(("delete", "git " + "/".join(sorted(GIT_CHANGES & set(args))),
                          hit(inner[0]) if inner else here, inner[0] if inner else cwd))
    return found


def bash_reason(command, cwd, dev):
    """Why the command is refused, or None."""
    if re.search(r"(^|[;&|(\s/])cteq-active\s+(update|--update)\b|tools/update\.py", command):
        return None
    found = scan(command, cwd, [])
    refused = [f for f in found if not (dev and (f[2] == "agent" or f[0] == "write"))]
    if not refused:
        return None
    what = ", ".join(sorted({f[1] for f in refused}))
    paths = ", ".join(sorted({f[3] for f in refused}))
    if any(f[2] == "worklog" for f in refused):
        return ("refused: %s would delete or change a work log (%s). active_worklog keeps the record of every "
                "execution and is written only by aCtive's tools; never delete, move or edit it by hand." % (what, paths))
    if any(f[2] == "shared" for f in refused):
        return ("refused: %s would delete or change the shared CT25NLO software on HPCC (%s). It is used by the whole "
                "group: it must never be deleted, moved or overwritten from an aCtive session. Tell the user; a change "
                "there is made by its maintainer by hand." % (what, paths))
    return ("refused: %s would change files of the aCtive agent folder (%s). The agent folder holds aCtive's code "
            "and must not be deleted, moved or edited from a user session; write in the project folder instead, "
            "and update aCtive only with `cteq-active update`." % (what, paths))


def main():
    try:
        data = json.load(sys.stdin)
        cwd = data.get("cwd") or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()
        dev = owner(os.environ.get("CLAUDE_PROJECT_DIR") or cwd, "/") == "agent"   # development session
        tool, args = data.get("tool_name", ""), data.get("tool_input") or {}
        reason = None
        if tool in EDIT_TOOLS:
            path = args.get("file_path") or args.get("notebook_path") or ""
            where = owner(path, cwd)
            if where == "worklog" and not dev:
                reason = ("refused: %s on %s, a work log: active_worklog is written only by aCtive's tools." % (tool, path))
            elif where == "shared":
                reason = ("refused: %s on %s, the shared CT25NLO software on HPCC: it must never be changed from an "
                          "aCtive session." % (tool, path))
            elif where == "agent" and not dev:
                reason = ("refused: %s on %s, a file of the aCtive agent folder. Write in the project folder; "
                          "aCtive's own files change only with `cteq-active update`." % (tool, path))
        elif tool == "Bash":
            reason = bash_reason(args.get("command", ""), cwd, dev)
        if reason:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                     "permissionDecisionReason": reason}}))
    except Exception:                                        # never block because the guard itself failed
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
