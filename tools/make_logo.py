#!/usr/bin/env python3
"""
Make the colored terminal logo src/assets/logo.ans from src/assets/logo.png.

    python3 tools/make_logo.py                    colored, src/assets/logo.ans (40 columns, cteq-active)
    python3 tools/make_logo.py --mono             monochrome, src/assets/logo_welcome.txt (20 columns,
                                                  welcome message: Claude Code shows no colors there)

Same method as the DragonWell logo: every character is a half block (▀ or ▄) whose
foreground and background colors are two vertically stacked pixels of the image, so one
character cell shows two pixels and the drawing is a small true-color picture. The PNG is
cropped to the logo, scaled to --width columns, and its light background is left
transparent (terminal background), so it looks right on light and dark terminals.
With --mono the blocks (▀ ▄ █) have no colors: the dark (navy) part is drawn and the light
parts (the C and the curve) are left empty. Needs Pillow.
"""
import argparse
import os

from PIL import Image

SRC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "assets")


def close(p, bg):
    return sum(abs(a - b) for a, b in zip(p[:3], bg)) < 60


def clear_outside(im, bg):
    """Make transparent the background connected to the image border (flood fill), so light
    parts inside the logo (the white C) are kept even if their color is close to it."""
    px = im.load()
    w, h = im.size
    todo = [(x, y) for x in range(w) for y in (0, h - 1)] + [(x, y) for x in (0, w - 1) for y in range(h)]
    seen = set()
    while todo:
        x, y = todo.pop()
        if (x, y) in seen or not (0 <= x < w and 0 <= y < h):
            continue
        seen.add((x, y))
        if px[x, y][3] < 128 or close(px[x, y], bg):
            px[x, y] = (0, 0, 0, 0)
            todo += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]


def is_bg(p, bg=None):
    return p[3] < 128


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--mono", action="store_true", help="monochrome blocks for the welcome message")
    ap.add_argument("--width", type=int, help="columns (default 40, or 20 with --mono)")
    ap.add_argument("--output", help="file to write (default src/assets/logo.ans, or src/assets/logo_welcome.txt with --mono)")
    a = ap.parse_args()
    a.width = a.width or (20 if a.mono else 40)
    a.output = a.output or os.path.join(SRC, "logo_welcome.txt" if a.mono else "logo.ans")

    im = Image.open(os.path.join(SRC, "logo.png")).convert("RGBA")
    bg = im.getpixel((0, 0))[:3]                                  # background around the logo
    clear_outside(im, bg)
    px = im.load()
    pts = [(x, y) for y in range(im.height) for x in range(im.width) if not is_bg(px[x, y], bg)]
    box = (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts) + 1, max(p[1] for p in pts) + 1)
    im = im.crop(box)
    w = a.width
    h = max(2, round(im.height * w / im.width / 2) * 2)          # 2 pixel rows per text row
    im = im.resize((w, h), Image.BOX)                             # average: no ringing at edges
    px = im.load()

    if a.mono:
        def ink(p):                                               # dark and opaque: drawn
            return p[3] >= 128 and 0.299 * p[0] + 0.587 * p[1] + 0.114 * p[2] < 110
        blocks = {(True, True): "█", (True, False): "▀", (False, True): "▄", (False, False): " "}
        lines = ["".join(blocks[(ink(px[x, y]), ink(px[x, y + 1]))] for x in range(w)).rstrip()
                 for y in range(0, h, 2)]
        with open(a.output, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        print("wrote %s (%d columns x %d lines)" % (a.output, w, len(lines)))
        return

    lines = []
    for y in range(0, h, 2):
        out, state = [], None
        for x in range(w):
            top, bot = px[x, y], px[x, y + 1]
            t, b = not is_bg(top, bg), not is_bg(bot, bg)
            if t and b:
                code, ch = "\033[38;2;%d;%d;%dm\033[48;2;%d;%d;%dm" % (top[:3] + bot[:3]), "▀"
            elif t:
                code, ch = "\033[0m\033[38;2;%d;%d;%dm" % top[:3], "▀"
            elif b:
                code, ch = "\033[0m\033[38;2;%d;%d;%dm" % bot[:3], "▄"
            else:
                code, ch = "\033[0m", " "
            if code != state:                                     # write colors only on change
                out.append(code)
                state = code
            out.append(ch)
        lines.append(("".join(out)).rstrip() + "\033[0m")
    path = a.output
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("wrote %s (%d columns x %d lines, %d bytes)" % (path, w, len(lines), os.path.getsize(path)))


if __name__ == "__main__":
    main()
