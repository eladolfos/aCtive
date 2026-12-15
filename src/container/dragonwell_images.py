#!/usr/bin/env python3
"""
Which DragonWell image runs: the group's index of images on MSU HPCC, and the user's choice.

    active-dw-image check                  the image in use, and whether a newer one is on HPCC (ask the user)
    active-dw-image list                   every image of the index, newest first
    active-dw-image use VERSION            use this image from now on (e.g. 1.0.3.e-beta.3, or "latest")
    active-dw-image channel beta|stable    follow the betas (default) or only the stable releases

The index is IMAGES.json beside the images (INDEX below), written by DragonWell's release script
(scripts/publish_hpcc.py in the DragonWell repository) when it copies a new image to HPCC:

    {"images": [{"version": "1.0.3.e-beta.3", "channel": "beta", "date": "2026-12-12",
                 "sif": "dragonwell_v1.0.3.e-beta.3.sif", "sha256": "...", "changes": "..."}, ...]}

`sif` is relative to the folder of IMAGES.json. A stable X.Y.Z.e is newer than its betas X.Y.Z.e-beta.N.

The choice is kept per user in $ACTIVE_HOME/dragonwell_image.json. With no choice, aCtive proposes the newest image
of the channel: the beta channel (the default) takes the newest of all images, stable or beta; the stable channel
only the stable ones. When a stable release is newer than the newest beta, `check` says so. aCtive never changes
the image by itself: it reports the newer one and the agent asks the user, who answers with `use`.

`active-run new dragonwell/...`, `active-dw-scan prepare` and `active-dw-errorset new` write the image in use into
run.in (a concrete path, never "latest", so a run folder always says which image it used). The index is read over
the SSH connection of `active-hpcc`; the last copy read is kept in $ACTIVE_HOME/dragonwell_images.json for when
HPCC cannot be reached. ACTIVE_DW_IMAGES=<local IMAGES.json> replaces HPCC (tests, a local copy). Standard library.
"""
import argparse
import json
import os
import re
import shlex
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(HERE)
sys.path[:0] = [HERE, os.path.join(SRC, "core"), os.path.join(SRC, "epump")]

SOFTWARE = "/mnt/research/CT25NLO/software/DragonWell_v1.0.2.e"
INDEX = SOFTWARE + "/src/IMAGES.json"
CHANNELS = ("beta", "stable")
DEFAULT_CHANNEL = "beta"


class ImageError(Exception):
    pass


def home():
    return os.environ.get("ACTIVE_HOME") or os.path.join(os.path.expanduser("~"), ".active")


def choice_path():
    return os.path.join(home(), "dragonwell_image.json")


def cache_path():
    return os.path.join(home(), "dragonwell_images.json")


# --------------------------------------------------------------------------- versions

def version_key(version):
    """1.0.3.e-beta.3 -> (1, 0, 3, 0, 3); the stable 1.0.3.e -> (1, 0, 3, 1, 0): above all its betas."""
    m = re.match(r"^v?(\d+(?:\.\d+)*)\.e(?:-beta\.(\d+))?$", str(version).strip())
    if not m:
        raise ImageError("%r is not a DragonWell version (X.Y.Z.e or X.Y.Z.e-beta.N)" % version)
    nums = tuple(int(v) for v in m.group(1).split("."))
    return nums + ((0, int(m.group(2))) if m.group(2) else (1, 0))


def channel_of(version):
    return "beta" if "-beta." in version else "stable"


def parse_index(text, folder=None):
    """The images of an IMAGES.json text, newest first, with "path" (absolute) added."""
    try:
        data = json.loads(text)
    except ValueError as e:
        raise ImageError("IMAGES.json is not valid JSON: %s" % e)
    images = []
    for im in data.get("images", []):
        if not im.get("version") or not im.get("sif"):
            raise ImageError("IMAGES.json: every image needs version and sif: %r" % im)
        version_key(im["version"])
        im = dict(im)
        im.setdefault("channel", channel_of(im["version"]))
        im["path"] = im["sif"] if im["sif"].startswith("/") else "%s/%s" % (folder or os.path.dirname(INDEX), im["sif"])
        images.append(im)
    return sorted(images, key=lambda im: version_key(im["version"]), reverse=True)


def newest(images, channel=None):
    for im in images:
        if channel in (None, "beta") or im["channel"] == channel:
            return im
    return None


# --------------------------------------------------------------------------- the index and the choice

def read_remote():
    """IMAGES.json on HPCC through the open SSH connection, or None (no connection, no file)."""
    cfg_file = os.path.join(home(), "hpcc.json")
    if not os.path.isfile(cfg_file):
        return None
    try:
        import hpcc_epump as hp
        with open(cfg_file) as f:
            cfg = json.load(f)
        r = hp.ssh(cfg, "cat %s" % shlex.quote(INDEX), check=False, capture=True)
        return r.stdout if r.returncode == 0 and r.stdout.strip() else None
    except (Exception, SystemExit):  # noqa: BLE001  (never stop a command because HPCC cannot be reached)
        return None


def load_index():
    """(images, source): from ACTIVE_DW_IMAGES, from HPCC (kept as the cache), or from the cache; ([], None)."""
    local = os.environ.get("ACTIVE_DW_IMAGES")
    if local:
        with open(local) as f:
            return parse_index(f.read(), os.path.dirname(os.path.abspath(local))), local
    text = read_remote()
    if text is not None:
        images = parse_index(text)
        try:
            os.makedirs(home(), exist_ok=True)
            with open(cache_path(), "w") as f:
                f.write(text)
        except OSError:
            pass
        return images, "HPCC"
    if os.path.isfile(cache_path()):
        with open(cache_path()) as f:
            return parse_index(f.read()), "the copy read last time (HPCC not reached)"
    return [], None


def load_choice():
    try:
        with open(choice_path()) as f:
            c = json.load(f)
    except (OSError, ValueError):
        c = {}
    c.setdefault("channel", DEFAULT_CHANNEL)
    return c


def save_choice(c):
    os.makedirs(home(), exist_ok=True)
    with open(choice_path(), "w") as f:
        json.dump(c, f, indent=1, sort_keys=True)
        f.write("\n")


# --------------------------------------------------------------------------- what to use, what to say

def status(images, choice):
    """{"image": the image in use or None, "chosen": bool, "newer": newer image of the channel or None,
    "stable_ahead": newest stable when it is newer than the newest beta, else None}."""
    channel = choice.get("channel", DEFAULT_CHANNEL)
    latest = newest(images, channel)
    current = next((im for im in images if im["version"] == choice.get("version")), None)
    chosen = current is not None
    if not chosen and choice.get("version") and choice.get("sif"):      # chosen, no longer in the index
        current = {"version": choice["version"], "path": choice["sif"], "channel": channel_of(choice["version"]),
                   "missing": True}
        chosen = True
    newer = None
    if latest and (not chosen or version_key(latest["version"]) > version_key(current["version"])):
        newer = latest
    stable, beta = newest(images, "stable"), next((im for im in images if im["channel"] == "beta"), None)
    ahead = stable if stable and beta and version_key(stable["version"]) > version_key(beta["version"]) else None
    return {"image": current if chosen else latest, "chosen": chosen, "newer": newer, "stable_ahead": ahead,
            "channel": channel}


def describe(im):
    bits = [im["version"], im.get("date") or ""]
    return "%s (%s)" % (bits[0], ", ".join(b for b in [im["channel"], bits[1]] if b))


def notices(st, source):
    """The lines for the user. A line starting with 'ASK:' means the agent asks the user before going on."""
    lines = []
    im = st["image"]
    if im is None:
        return ["DragonWell image: no index of images (%s); the run folder keeps the template's image."
                % ("HPCC not reached and nothing read before" if source is None else source)]
    how = "chosen by the user" if st["chosen"] else "newest of the %s channel, not confirmed yet" % st["channel"]
    lines.append("DragonWell image: %s, %s: %s" % (describe(im), how, im["path"]))
    if im.get("missing"):
        lines.append("WARNING: %s is no longer in the index of images on HPCC" % im["version"])
    if source and source != "HPCC" and not os.environ.get("ACTIVE_DW_IMAGES"):
        lines.append("(index of images: %s)" % source)
    new = st["newer"]
    if new and st["chosen"]:
        lines.append("ASK: a newer DragonWell image is on HPCC: %s. Changes: %s. Use it from now on "
                     "(active-dw-image use %s), or keep %s?" % (describe(new), new.get("changes") or "-",
                                                                new["version"], im["version"]))
    elif new:
        lines.append("ASK: confirm the DragonWell image %s (changes: %s): active-dw-image use %s"
                     % (describe(new), new.get("changes") or "-", new["version"]))
    ahead = st["stable_ahead"]
    if ahead and st["channel"] == "beta":
        lines.append("NOTE: the stable release %s is newer than the newest beta: the betas were promoted to it."
                     % describe(ahead))
    return lines


def image_for_new_folder():
    """(path or None, lines): the image a new DragonWell run folder gets, and what to tell the user."""
    try:
        images, source = load_index()
        st = status(images, load_choice())
    except (ImageError, OSError) as e:
        return None, ["DragonWell image: the index cannot be read (%s); the run folder keeps the template's image." % e]
    return (st["image"]["path"] if st["image"] else None), notices(st, source)


def is_dragonwell_template(template):
    return str(template).startswith("dragonwell/")


def version_of(sif):
    """The version in an image's file name (dragonwell_v1.0.3.e-beta.3.sif -> 1.0.3.e-beta.3), or None."""
    m = re.search(r"dragonwell_v(\d[^/]*\.e(?:-beta\.\d+)?)\.sif$", str(sif))
    return m.group(1) if m else None


def folder_notice(sif, same_as=None):
    """Lines on the image of an existing run folder (a scan's base, an error set's fit): which one it is, and a
    newer one of the channel if there is. `same_as` names the run whose image it keeps on purpose."""
    v = version_of(sif)
    lines = ["DragonWell image: %s%s" % (sif, " (the same as %s)" % same_as if same_as else "")]
    try:
        images, _ = load_index()
        latest = newest(images, load_choice()["channel"])
    except (ImageError, OSError):
        return lines
    if v and latest and version_key(latest["version"]) > version_key(v):
        if same_as:
            lines.append("NOTE: %s is newer, but this run keeps the image of %s so that both use the same code."
                         % (describe(latest), same_as))
        else:
            lines.append("ASK: this folder uses %s, and %s is on HPCC (changes: %s). Keep it, or use the newer "
                         "one (active-dw-image use %s, then make the folder again, or --set SIF=%s)?"
                         % (v, describe(latest), latest.get("changes") or "-", latest["version"], latest["path"]))
    return lines


# --------------------------------------------------------------------------- commands

def cmd_check():
    images, source = load_index()
    st = status(images, load_choice())
    for line in notices(st, source):
        print(line)
    return 0


def cmd_list():
    images, source = load_index()
    if not images:
        print("No index of images (%s)." % (source or "HPCC not reached and nothing read before"))
        return 1
    c = load_choice()
    print("DragonWell images (%s), newest first; channel: %s" % (source, c["channel"]))
    for im in images:
        mark = "*" if im["version"] == c.get("version") else " "
        print(" %s %-18s %-6s %-10s %s" % (mark, im["version"], im["channel"], im.get("date", ""), im["path"]))
        if im.get("changes"):
            print("     %s" % im["changes"])
    return 0


def cmd_use(version):
    images, source = load_index()
    c = load_choice()
    if version == "latest":
        im = newest(images, c["channel"])
        if im is None:
            raise ImageError("no index of images to take the latest from")
    else:
        version_key(version)
        version = version[1:] if version.startswith("v") else version
        im = next((x for x in images if x["version"] == version), None)
        if im is None:
            raise ImageError("%s is not in the index of images (%s): see active-dw-image list"
                             % (version, source or "not read"))
    c.update(version=im["version"], sif=im["path"], sha256=im.get("sha256"))
    save_choice(c)
    print("DragonWell image from now on: %s: %s" % (describe(im), im["path"]))
    print("New run folders use it. Folders made before keep theirs (run.in, SIF).")
    return 0


def cmd_channel(channel):
    c = load_choice()
    c["channel"] = channel
    save_choice(c)
    print("DragonWell channel: %s (%s)." % (channel, "betas and stable releases" if channel == "beta"
                                             else "stable releases only"))
    return cmd_check()


def main(argv=None):
    ap = argparse.ArgumentParser(description="The DragonWell image aCtive uses (index on MSU HPCC).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check", help="the image in use and whether a newer one is on HPCC")
    sub.add_parser("list", help="every image of the index")
    u = sub.add_parser("use", help="use this image from now on")
    u.add_argument("version", help="e.g. 1.0.3.e-beta.3, or latest")
    ch = sub.add_parser("channel", help="beta (default) or stable")
    ch.add_argument("channel", choices=CHANNELS)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "check":
            return cmd_check()
        if a.cmd == "list":
            return cmd_list()
        if a.cmd == "use":
            return cmd_use(a.version)
        return cmd_channel(a.channel)
    except (ImageError, OSError) as e:
        print("ERROR: %s" % e)
        return 2


if __name__ == "__main__":
    sys.exit(main())
