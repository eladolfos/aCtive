# 02 · The harness and hooks

> **Key idea.** The **harness** (Claude Code, or Codex) is the program around the language model: it sends it the
> conversation, runs the tools it asks for, and applies the rules. A **hook** is a small program that the harness runs
> at a fixed moment of a session (when it starts, before a tool is used, …), not the model, so the model cannot skip
> it. aCtive uses hooks for two things the model should not be trusted with alone: giving it the rules at the start of
> every session, and refusing commands that would damage the agent, the shared HPCC software or the record of what
> ran. Instructions (`AGENTS.md`, skills) are advice the model reads; hooks are enforced.

## First: the harness

A language model on its own only reads text and writes text. It cannot open a file, run a command or remember the
previous session. The program around it that does those things is called the **harness**. For aCtive the harness is
**Claude Code** (or the Codex CLI). The skills, hooks and commands we write are **not** the harness: they are what
the harness loads and runs.

Three layers make the agent:

| Layer | What it is | Made by |
| --- | --- | --- |
| **Model** (Claude) | Reads text, writes text, nothing else | Anthropic |
| **Harness** (Claude Code, or Codex) | The program around the model: the conversation loop, the basic tools (Bash, Read, Edit, …), the permission system, the machinery that runs hooks and loads skills | Anthropic, or OpenAI for Codex |
| **aCtive** (the plugin) | What we give the harness: skills, `AGENTS.md`, the hook scripts, the `bin/` commands and the drivers | Us |

**The agent = model + harness + aCtive.** The harness is like an operating system and aCtive like an application
installed on it: Claude Code knows how to run hooks, but has none until aCtive brings `protect_agent.py`; it knows how
to load skills, but has no `plot-pdfs`; it knows how to run Bash, but does not know `active-plot` until the launcher
puts `bin/` on `PATH`.

*Two meanings of the word.* Some writing on agents calls "harness" everything around the model: the program plus
its prompts, tools and skills. In that wider sense aCtive would be part of the harness. There is no single official
definition; this documentation uses the narrow one, the program (Claude Code or Codex).

```mermaid
flowchart LR
    U["User"] <--> H
    subgraph H["Harness: Claude Code"]
        direction TB
        L["Loop: send the conversation to the model,<br/>read its answer"]
        T["Tools: Bash, Read, Write, Edit, …"]
        P["Permissions<br/>settings.json"]
        K["Hooks"]
        S["Skills, plugins, context"]
    end
    H <--> M["Language model<br/>(text in, text out)"]
    H --> F["Files, commands, HPCC"]
```

In every turn the harness sends the conversation to the model. The model answers with text, or with a request to use
a tool, such as "run `active-plot plot.json`". The **harness** decides whether that request is allowed, runs it and
sends the result back to the model. The harness is also what:

- loads the plugin, the skills' descriptions and the rules (`AGENTS.md`) into the model's context;
- applies the **permission rules** of `settings.json` and asks the user when a rule says so;
- runs the **hooks** at fixed events;
- draws the status line, keeps the session history, compacts long conversations.

So there are two kinds of things in aCtive. **Text for the model** (`AGENTS.md`, skills, documentation) is advice:
the model reads it and usually follows it. **Configuration and code for the harness** (hooks, permission rules) is
enforced: it runs whatever the model decides.

## How much of aCtive depends on the harness

Little, and on purpose: the harness-specific parts are a thin layer at the edge, and the science does not know which
harness, or whether any agent, is running it.

| Part | Depends on the harness? | Why |
| --- | --- | --- |
| Drivers (`src/`), commands (`bin/`), memory, work log, HPCC, examples, tests | **No** | Plain Python and bash. They run the same from a terminal with no agent at all; no file in `src/` or `bin/` mentions Claude or Codex |
| `AGENTS.md`, `SKILL.md` files, `docs/` | **Little** | Text. `AGENTS.md` is a convention several harnesses read, and the skills are Markdown that Claude Code loads as skills and Codex receives by path |
| Plugin manifests (`.claude-plugin/`, `.codex-plugin/`) | **Yes** | One per harness, a few lines each |
| Hooks (`hooks/hooks.json`, the JSON they read and print) | **Yes** | Claude Code's hook system; aCtive's hooks do not run under Codex, where only the rules in `AGENTS.md` apply |
| Launcher (`cteq-active`), status line | **Yes** | One branch per harness: `claude --plugin-dir …` or `codex -c developer_instructions=…` |

Consequences:

- **The numbers do not depend on the harness.** A figure or an L2 table is the same whoever ran the command, Claude
  Code, Codex or a person, because it comes from the drivers.
- **What changes between harnesses is the safety net and the comfort**: under Codex there is no protection hook and
  no status line; the rules are still given to the model.
- **Changing or adding a harness** means writing its thin adapter (a manifest, a branch of the launcher, perhaps a
  hook wrapper), not rewriting skills or drivers. Codex support was added this way.
- **Harnesses change.** When Claude Code or Codex changes its hook or plugin format, only this layer has to follow.

## What a hook is

Claude Code emits **events** during a session. A plugin or a settings file can attach a command to an event:

| Event | When | What the hook can do |
| --- | --- | --- |
| `SessionStart` | A session starts or resumes | Show a message to the user and add context for the model |
| `PreToolUse` | Before the model runs a tool (Bash, Write, Edit, …) | Allow it, or deny it with a reason the model reads |
| `PostToolUse`, `Stop`, … | After a tool, at the end of a turn, … | Not used by aCtive |

The hook receives a JSON description of the event on its standard input (for `PreToolUse`: the tool name and its
arguments, such as the Bash command) and answers with JSON on its standard output. Since it is a normal program, it
is deterministic and testable: `tests/test_protect_agent.py` feeds it many commands, allowed and refused.

aCtive declares its hooks in [`hooks/hooks.json`](../hooks/hooks.json), referenced by the plugin manifest:

```json
"SessionStart": [{"matcher": "startup|resume",
                  "hooks": [{"type": "command", "command": "python3 \"${CLAUDE_PLUGIN_ROOT}/.claude/hooks/welcome.py\""}]}],
"PreToolUse":   [{"matcher": "Bash|Write|Edit|MultiEdit|NotebookEdit",
                  "hooks": [{"type": "command", "command": "python3 \"${CLAUDE_PLUGIN_ROOT}/.claude/hooks/protect_agent.py\""}]}]
```

## Hook 1: welcome (`SessionStart`)

[`.claude/hooks/welcome.py`](../.claude/hooks/welcome.py) answers with two fields:

- `systemMessage`, shown to the **user**: the logo, version, project, conda environment, skills and HPCC steps;
- `additionalContext`, given to the **model**: the rules of `AGENTS.md` and the start-up steps.

This is how the rules reach the model: a plugin cannot load a `CLAUDE.md` into the user's session, so the hook
delivers `AGENTS.md` instead. The hook also detects **development mode**, when the session is opened in the agent
folder, and then gives development instructions.

## Hook 2: protection (`PreToolUse`)

[`.claude/hooks/protect_agent.py`](../.claude/hooks/protect_agent.py) reads every Bash command and every file edit
before it runs, and denies it when it would:

| Protected | Refused | Allowed |
| --- | --- | --- |
| The agent folder, in a user session | Edits, deletions, moves (`rm`, `mv`, `sed -i`, `git reset`, redirections `>`…) | Reading, copying examples out, `cteq-active update` |
| The shared HPCC software `/mnt/research/CT25NLO/software` | Deleting, moving, overwriting in place, in every session, also inside `ssh …` or `bash -c …` | Reading; copying a file in, only in a development session |
| Every work log (`active_worklog/`) | Deleting or moving, in every session; editing by hand in user sessions | Writing by aCtive's tools |

A denial looks like this to the model:

```json
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                        "permissionDecisionReason": "refused: rm on /mnt/research/CT25NLO/software/…"}}
```

The model reads the reason and, as `AGENTS.md` asks, explains it to the user and works in the project folder instead.
More folders can be protected with `ACTIVE_PROTECTED=/path/a:/path/b`.

**What it is not.** The hook reads command text; it is a safety net, not a sandbox. A determined script could hide a
deletion from it. It exists to stop the realistic mistake (a model "cleaning up" the wrong folder), and it fails open:
an error in the hook lets the command through, so a broken guard never blocks the user's work.

## Hooks, permission rules and instructions

Claude Code has three ways to control what happens in a session. aCtive uses two of them.

| | Instructions (`AGENTS.md`, skills) | Permission rules (`settings.json`) | Hooks (`protect_agent.py`) |
| --- | --- | --- | --- |
| Who applies them | The model, by reading them | The harness | The harness, by running a program |
| Can the model skip them? | Yes: it can misread, forget after a long conversation, or be misled by a document | No | No |
| What they can express | Anything in words | Allow, ask or deny a tool, matched by name and a pattern: `Bash(rm:*)`, `Edit(/path/**)` | Any check a program can make |
| Knows the context? | Yes, loosely | No: the same rule everywhere | Yes: development or user session, current folder, `$ACTIVE_ROOT` |
| Tells the model why | — | A generic "denied" | Its own reason, which the model explains to the user |
| Belongs to | aCtive | The user (or the organization) | aCtive, shipped in the plugin |
| Used by aCtive | Yes | No (left to the user) | Yes |

A permission rule in `settings.json` looks like this:

```json
{"permissions": {"deny": ["Bash(rm -rf:*)", "Edit(/Users/me/agents/aCtive/**)"],
                 "ask":  ["Bash(git push:*)"]}}
```

It is simple and fast, and it is the right tool for a user's own preferences ("always ask before `git push`"). It is
not enough for aCtive's protection:

- **It matches text patterns.** `Bash(rm:*)` matches a command that starts with `rm`. The same deletion can be written
  as `cd ~/agents && rm -r aCtive/src`, `bash -c "rm …"`, `ssh hpcc.msu.edu 'rm /mnt/research/…'`, `find … -delete`,
  `mv`, `sed -i`, or `> file`. The hook splits the command, follows `cd`, expands `~`, `$ACTIVE_ROOT` and
  `host:/path`, and looks inside `ssh` and `bash -c`.
- **It does not know where aCtive is.** A path in a rule is fixed text, but every user installs aCtive in a different
  folder. The hook finds the agent folder from its own location.
- **It cannot tell sessions apart.** The same edit is wrong in a user's project and right when developing aCtive. The
  hook checks which session it is in.
- **It cannot explain.** The hook's reason ("a work log: written only by aCtive's tools") lets the model tell the user
  what happened and do the right thing instead.
- **It belongs to the user.** `~/.claude/settings.json` and a project's `.claude/settings.json` are the user's files;
  aCtive should not rewrite them. A plugin brings its own hooks, which are removed with it.

Both run together: Claude Code applies the user's permission rules **and** aCtive's hooks. A user (or an
organization) can add rules of their own, and they still hold in an aCtive session.

## Why Python, and not a Markdown file

`AGENTS.md` already says "never delete files of the agent folder". The hook says the same thing as code, because the
two do different jobs:

- **Text can be ignored, code cannot.** The model follows instructions most of the time, but not always: a long
  conversation is compacted and details are lost, a document it reads may tell it otherwise, or it may simply misjudge
  a command. The hook runs on *every* Bash command and edit, whatever the model concluded.
- **The harness runs programs, not text.** A hook is a command that receives JSON and prints JSON. It could be
  written in any language; Python is used because:
  - `python3` is on every Mac, every Linux machine and HPCC, and the hook uses only the standard library, so it works
    even without the conda environment;
  - it is the language of the rest of aCtive;
  - it is tested like any driver (`tests/test_protect_agent.py`);
  - it is fast enough to run before each tool call (a few tens of milliseconds).

The two layers are kept together on purpose: the rule in `AGENTS.md` makes the model avoid the mistake, and the hook
catches it if the model makes it anyway. When the hook refuses, its reason tells the model what to do instead.

## Why not in the skills

- **A skill is loaded only for its task.** Claude Code shows the model only the skills' descriptions, and reads the
  full `SKILL.md` when a request matches. A deletion can happen in any task, or in no task at all; protection must
  apply to every tool call.
- **A skill is text.** It has the same weakness as `AGENTS.md`: the model can fail to follow it.
- **A skill cannot stop a tool call.** Only the harness sees a command before it runs, and only hooks and permission
  rules can act at that moment.

So each piece has one job: skills say *how to do a task*, `AGENTS.md` says *the rules of every session*, and hooks
*enforce* the few rules that must never be broken.

## The status line

[`.claude/statusline.sh`](../.claude/statusline.sh) is not an event hook but works the same way: Claude Code runs it
to draw the bottom line: version, project, **HPCC connected** (the SSH control socket is open, a local check) and
**HPCC software** (the connection can read the software folder and the image saved in `~/.active/hpcc.json`; a
remote `test` run in the background at most every 5 minutes and cached in `~/.active/hpcc_software`, which
`active-hpcc connect` and `status` also refresh). The line never waits for the network. Plugins cannot set a status
line, so the launcher passes it with `--settings`.

## Adding a hook

Add the entry to `hooks/hooks.json` (and, if it should run in development sessions, to `.claude/settings.json`),
write the script with the standard library only, make every error harmless, and add tests that feed it JSON on
standard input. Keep in mind that Codex does not run Claude Code hooks.
