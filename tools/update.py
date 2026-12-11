#!/usr/bin/env python3
"""
Update aCtive (the agent folder, a git clone) to a published release.

    cteq-active update              latest release of your channel; shows what changes first
    cteq-active update beta         join the beta channel: the latest release, beta (vX.Y.ZbN) or stable
    cteq-active update stable       back to the stable channel: the latest stable release (vX.Y.Z),
                                    even if it is older than the beta you have
    cteq-active update --check      only say whether a newer release exists
    cteq-active update v1.1.0       a specific release (also to go back; v1.2.0b1 for a beta)
    cteq-active update --main       the development version (branch main), for developers
    cteq-active update --yes        do not ask before updating the agent
    cteq-active update --update-env also update the conda environment if environment.yml changed
                                    (without it, the command is only offered or printed)
(also: active-update ..., or python3 tools/update.py ...)

Channels: stable (the default) sees only stable releases, tags vX.Y.Z. Beta also sees betas, tags vX.Y.ZbN,
made to be tested before the stable release of the same number (1.10.0b1 < 1.10.0b2 < 1.10.0). `beta` and
`stable` are remembered in ~/.active/update_channel; plain `update`, `--check` and the launcher's notice follow it.
Versions before 1.10.0 ignore beta tags.

Every version already downloaded is in the clone's git history, so switching to it needs no network: the
update first asks GitHub for new tags and, if that fails (offline, a node without internet), goes on with the
versions on this computer.

Rules: the agent folder must be a git clone with no local changes (your data never lives
there: projects keep theirs in <project>/.active, settings are in ~/.active). After the
update the conda environment is checked, and if environment.yml changed the command to
update it is offered. Start a new aCtive session afterwards so Claude loads the new skills.

`--notify` (used by the cteq-active launcher) prints one line when a newer release is known.
It asks the remote at most once a day, with a short timeout and never prompting for
credentials; the answer is cached in ~/.active/update_check.json.
Only the Python standard library is used.
"""
import datetime
import json
import os
import re
import subprocess
import sys

AGENT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAG = re.compile(r"^v(\d+)\.(\d+)\.(\d+)(?:b(\d+))?$")          # v1.10.0 (stable) or v1.10.0b1 (beta)
GIT_ENV = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_ASKPASS="true", SSH_ASKPASS="true")


def git(*args, check=True, timeout=120):
    r = subprocess.run(["git", "-C", AGENT] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       stdin=subprocess.DEVNULL, universal_newlines=True, env=GIT_ENV, timeout=timeout)
    if check and r.returncode != 0:
        raise RuntimeError("git %s failed: %s" % (" ".join(args), (r.stderr or r.stdout).strip()))
    return r.stdout.strip()


def vkey(tag):
    """Sort key: (major, minor, patch, 0, N) for a beta bN, (major, minor, patch, 1, 0) for the stable release,
    so 1.10.0b1 < 1.10.0b2 < 1.10.0 < 1.10.1b1."""
    m = TAG.match(tag)
    if not m:
        return None
    major, minor, patch, beta = m.groups()
    if beta is None:
        return (int(major), int(minor), int(patch), 1, 0)
    return (int(major), int(minor), int(patch), 0, int(beta))


def is_beta(tag):
    k = vkey(tag)
    return bool(k) and k[3] == 0


def channel_path():
    return os.path.join(os.environ.get("ACTIVE_HOME") or os.path.expanduser("~/.active"), "update_channel")


def channel():
    """'beta' or 'stable' (the default)."""
    try:
        with open(channel_path()) as f:
            return "beta" if f.read().strip() == "beta" else "stable"
    except OSError:
        return "stable"


def set_channel(name):
    os.makedirs(os.path.dirname(channel_path()), exist_ok=True)
    with open(channel_path(), "w") as f:
        f.write(name + "\n")


def latest(tags, chan):
    """The newest tag the channel sees, or None."""
    tags = [t for t in tags if vkey(t) and (chan == "beta" or not is_beta(t))]
    return max(tags, key=vkey) if tags else None


def version_file(ref=None):
    if ref:
        try:
            return git("show", "%s:VERSION" % ref).strip()
        except RuntimeError:
            return "unknown"
    try:
        with open(os.path.join(AGENT, "VERSION")) as f:
            return f.read().strip()
    except OSError:
        return "unknown"


def releases():
    """Release tags known locally, oldest first."""
    tags = [t for t in git("tag", "--list", "v*").split() if vkey(t)]
    return sorted(tags, key=vkey)


def changelog_between(old, new_ref):
    """CHANGELOG sections of the versions after `old` up to the target, from the target's file."""
    try:
        text = git("show", "%s:CHANGELOG.md" % new_ref)
    except RuntimeError:
        return ""
    parts = re.split(r"(?m)^## \[", text)
    out = []
    old_k = vkey("v" + old) or (0, 0, 0, 0, 0)
    for p in parts[1:]:
        name = p.split("]", 1)[0]
        k = vkey("v" + name)
        if k and k > old_k:
            out.append("## [" + p.rstrip())
        elif name == "Unreleased" and is_beta(new_ref) and p.split("\n", 1)[-1].strip():
            out.append("## [" + p.rstrip())          # a beta's notes stay under Unreleased until its release
    return "\n\n".join(out)


def check_ready():
    if not os.path.isdir(os.path.join(AGENT, ".git")):
        raise RuntimeError("%s is not a git clone, so it cannot update itself. Reinstall it with git clone "
                           "(see README.md), or replace the folder with a newer copy." % AGENT)
    dirty = [l for l in git("status", "--porcelain").splitlines() if l.strip()]
    if dirty:
        raise RuntimeError("the agent folder has local changes, so it is not updated:\n  %s\n"
                           "Keep them with git (commit or stash) or discard them, then update again."
                           % "\n  ".join(dirty[:10]))


def fetch():
    git("fetch", "--tags", "--force", "--quiet", "origin", timeout=60)


def env_followup(old_ref, new_ref, update_env):
    """The conda environment is never changed by --yes: only with --update-env or when the user
    answers yes at the terminal."""
    changed = subprocess.run(["git", "-C", AGENT, "diff", "--quiet", old_ref, new_ref, "--", "environment.yml"],
                             stdin=subprocess.DEVNULL).returncode != 0
    sys.path.insert(0, os.path.join(AGENT, "tools"))
    import check_env
    st = check_env.status()
    if changed or st["code"] in (1, 2):
        fix = "conda env update -f %s --prune" % os.path.join(AGENT, "environment.yml") if st["code"] != 2 \
            else "conda env create -f %s" % os.path.join(AGENT, "environment.yml")
        print("\nThe conda environment %s: %s" % ("definition changed (environment.yml)" if changed else "needs attention",
                                                  st["message"]))
        if st.get("conda") and (update_env or ask("Run `%s` now?" % fix)):
            subprocess.call(fix, shell=True)
        else:
            print("Run it when convenient:  %s" % fix)


def ask(question):
    if not sys.stdin.isatty():
        return False
    return input("%s [y/N] " % question).strip().lower() == "y"


def cache_path():
    return os.path.join(os.environ.get("ACTIVE_HOME") or os.path.expanduser("~/.active"), "update_check.json")


def latest_remote_release(timeout=5):
    out = subprocess.run(["git", "-C", AGENT, "ls-remote", "--tags", "--refs", "origin"], stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, universal_newlines=True,
                         env=GIT_ENV, timeout=timeout).stdout
    tags = [l.split("refs/tags/")[-1] for l in out.splitlines() if "refs/tags/" in l]
    return latest(tags, "stable"), latest(tags, "beta")


def notify():
    """One line when a newer release exists; asks the remote at most once a day. Never fails."""
    try:
        if not os.path.isdir(os.path.join(AGENT, ".git")):
            return 0
        now = datetime.datetime.now(datetime.timezone.utc)
        cache = {}
        try:
            with open(cache_path()) as f:
                cache = json.load(f)
        except (OSError, ValueError):
            pass
        last = cache.get("checked")
        fresh = last and "latest_beta" in cache and \
            (now - datetime.datetime.fromisoformat(last)).total_seconds() < 86400
        if fresh:
            newest = {"stable": cache.get("latest"), "beta": cache.get("latest_beta")}
        else:
            stable, beta = latest_remote_release()
            newest = {"stable": stable, "beta": beta}
            os.makedirs(os.path.dirname(cache_path()), exist_ok=True)
            with open(cache_path(), "w") as f:
                json.dump({"checked": now.isoformat(), "latest": stable, "latest_beta": beta}, f)
        cur = version_file()
        new = newest[channel()]
        if new and vkey("v" + cur) and vkey(new) > vkey("v" + cur):
            print("  A new aCtive %s is available: %s (you have v%s). Update with:  cteq-active update"
                  % ("beta" if is_beta(new) else "release", new, cur))
    except Exception:
        pass
    return 0


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    flags = set(a for a in argv if a.startswith("--"))
    if "--notify" in flags:
        return notify()
    if "--help" in flags or "-h" in argv:
        print(__doc__)
        return 0
    try:
        if not os.path.isdir(os.path.join(AGENT, ".git")):
            check_ready()
        print("aCtive in %s: v%s (%s)" % (AGENT, version_file(), git("describe", "--tags", "--always", "--dirty")))
        print("Fetching releases from %s ..." % (git("remote", "get-url", "origin", check=False) or "origin"))
        try:
            fetch()
        except (RuntimeError, subprocess.TimeoutExpired) as e:          # offline: the local versions still work
            print("WARNING: could not reach %s, so only the versions already on this computer are used (%s)."
                  % (git("remote", "get-url", "origin", check=False) or "origin",
                     str(e).strip().splitlines()[-1] if str(e).strip() else "timeout"))
        rels = releases()
        cur = version_file()
        explicit_channel = args and args[0] in ("beta", "stable")
        if explicit_channel:
            set_channel(args[0])
            print("Update channel: %s%s" % (args[0], " (betas are test versions)" if args[0] == "beta" else ""))
            args = args[1:]
        chan = channel()
        if "--main" in flags:
            target, label = "origin/main", "the development version (main)"
        elif args:
            target = args[0] if args[0].startswith("v") else "v" + args[0]
            if target not in rels:
                raise RuntimeError("no release %s; available: %s" % (target, ", ".join(rels) or "none"))
            label = "release %s" % target
        else:
            target = latest(rels, chan)
            if not target:
                raise RuntimeError("no releases (tags vX.Y.Z) in the repository yet")
            label = "the latest %s %s" % ("beta" if is_beta(target) else "release", target)
            if not explicit_channel and vkey("v" + cur) and vkey(target) < vkey("v" + cur):
                print("You have v%s, newer than %s. To go back to it:  cteq-active update %s"
                      % (cur, label, "stable" if chan == "stable" else target))
                return 0
        new_ver = version_file(target)
        head = git("rev-parse", "HEAD")
        tgt = git("rev-parse", target + "^{commit}")
        if "--check" in flags:
            if head == tgt:
                print("Up to date: v%s is %s." % (cur, label))
            elif vkey("v" + new_ver) and vkey("v" + cur) and vkey("v" + new_ver) > vkey("v" + cur):
                print("Available: %s (v%s); you have v%s. Update with: cteq-active update" % (label, new_ver, cur))
            else:
                print("You have v%s; %s is v%s (no newer release)." % (cur, label, new_ver))
            return 0
        if head == tgt:
            print("Already at %s (v%s). Nothing to do." % (label, cur))
            return 0
        check_ready()
        older = vkey("v" + new_ver) and vkey("v" + cur) and vkey("v" + new_ver) < vkey("v" + cur)
        print("\nUpdate v%s -> v%s (%s)%s" % (cur, new_ver, label, "  [this is an OLDER version]" if older else ""))
        notes = changelog_between(cur, target) if not older else ""
        if notes:
            print("\nWhat changes (CHANGELOG.md):\n\n" + notes + "\n")
        if not ("--yes" in flags or ask("Update now?")):
            print("Not updated.")
            return 1
        if "--main" in flags:
            git("checkout", "--quiet", "main")
            git("merge", "--ff-only", "--quiet", "origin/main")
        else:
            git("checkout", "--quiet", target)          # a release: detached HEAD at the tag
        print("Updated to v%s (%s)." % (version_file(), git("describe", "--tags", "--always")))
        env_followup(head, tgt, "--update-env" in flags)
        print("\nStart a new session (exit Claude, then run cteq-active again) to load the new skills and hooks.")
        print("To go back:  cteq-active update v%s" % cur if TAG.match("v" + cur) else "")
        return 0
    except (RuntimeError, subprocess.TimeoutExpired) as e:
        print("ERROR: %s" % e)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
