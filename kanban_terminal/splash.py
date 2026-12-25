"""The welcome (#29, #30, #36): played over the board, already shown and
usable (a key or a click ends it), in pure ASCII; between its characters
the board stays visible.

  1. « KANBAN » made of random characters (letters, punctuation) that
     flicker, then settle one by one; « t e r m i n a l » decodes below.
  2. « by coda » is born from the title: six of its characters leave it,
     fly down and turn into b y c o d a.
  3. They go back into the title,
  4. which explodes: every character flies off, in every direction.

Colours: the title settles in one solid colour, and the characters flash
in the board's own colours while they flicker (the section colours).

The animation is computed in advance: frames(width, height, colors, seed)
→ for each frame, the runs of characters to draw, (x, y, Text) — the app
puts one small widget on each run (KanbanApp.play_splash); plain() shows a
frame as text, for the tests.
"""
from __future__ import annotations

import math
import random
import string

from rich.text import Text

CHARSET = string.ascii_letters + string.digits + "!#$%&*+-/:;<=>?@[]^_{|}~"   # while flickering
HEAVY = "#@%&$8BMWNQ0"   # where they settle: dense enough for the letters to read
COLORS = ["#4f8ff7", "#6f86f0", "#8f7de9", "#af74e2", "#c678dd", "#e06c75"]   # a colour a letter
MUTED = "bright_black"
WORD, SUBTITLE, BYLINE = "kanban", "t e r m i n a l", "by coda"

# Two bitmap fonts: 5 rows when there's room, 3 in a short panel.
BIG = {"k": ["X...X", "X..X.", "XXX..", "X..X.", "X...X"],
       "a": [".XXX.", "X...X", "XXXXX", "X...X", "X...X"],
       "n": ["X...X", "XX..X", "X.X.X", "X..XX", "X...X"],
       "b": ["XXXX.", "X...X", "XXXX.", "X...X", "XXXX."]}
SMALL = {"k": ["X..X", "XXX.", "X..X"], "a": [".XX.", "XXXX", "X..X"],
         "n": ["X..X", "XX.X", "X.XX"], "b": ["XXX.", "XXXX", "XXX."]}

DECODE = 12      # frames for the title to settle
FLY = 10         # « by coda » coming out of the title
HOLD = 10        # all still
BACK = 7         # « by coda » going back in
BOOM = 24        # the explosion

Run = tuple[int, int, Text]   # x, y, the characters (side by side)


class P:
    """A character on screen: where it is, what it shows, its colour."""
    __slots__ = ("x", "y", "ch", "color", "home", "settle", "vx", "vy")

    def __init__(self, x: float, y: float, ch: str, color: str, settle: int = 0):
        self.x, self.y, self.ch, self.color = x, y, ch, color
        self.home = (x, y)
        self.settle = settle      # the frame it stops flickering
        self.vx = self.vy = 0.0


def wide(font: dict) -> dict:
    """Each « X » twice as wide: a cell is twice as high as wide."""
    return {c: ["".join(b * 2 for b in line) for line in rows] for c, rows in font.items()}


def layout(width: int, height: int) -> tuple[dict, int, int, int] | None:
    """The font that fits, the title's top-left corner and its width; None:
    too small for any (the one-line welcome)."""
    for font in (wide(BIG), BIG, wide(SMALL), SMALL):
        rows = len(font["k"])
        w = sum(len(font[c][0]) for c in WORD) + 2 * (len(WORD) - 1)
        h = rows + 4                       # title, a blank, terminal, a blank, by coda
        if width >= w + 2 and height >= h:
            return font, (width - w) // 2, max(0, (height - h) // 2), w
    return None


def plain(frame: list[Run], width: int, height: int) -> str:
    """A frame as text (spaces where the board shows through)."""
    grid = [[" "] * width for _ in range(height)]
    for x, y, t in frame:
        for i, ch in enumerate(t.plain):
            if 0 <= x + i < width and 0 <= y < height:
                grid[y][x + i] = ch
    return "\n".join("".join(r).rstrip() for r in grid)


def frames(width: int = 80, height: int = 20, colors: list[str] | None = None,
           seed: int | None = None) -> list[list[Run]]:
    rnd = random.Random(seed)
    flash = colors or COLORS          # the board's colours, while flickering
    solid = flash[0]                  # the title, once settled
    lay = layout(width, height)
    if lay is None:
        line = Text.assemble(("kanban", f"bold {solid}"), ("-terminal", "bold"), ("  by coda", "italic"))
        return [[(max(0, (width - line.cell_len) // 2), height // 2, line)]] * 30
    font, x0, y0, w = lay
    rows = len(font["k"])

    # the title: each « X » of the font is a random character
    title: list[P] = []
    x = x0
    for i, c in enumerate(WORD):
        for r, line in enumerate(font[c]):
            for dx, bit in enumerate(line):
                if bit == "X":
                    title.append(P(x + dx, y0 + r, rnd.choice(HEAVY), f"bold {solid}", rnd.randint(3, DECODE - 2)))
        x += len(font[c][0]) + 2
    sub_y, by_y = y0 + rows + 1, y0 + rows + 3
    sx = x0 + (w - len(SUBTITLE)) // 2
    sub = [P(sx + i, sub_y, ch, "bold", rnd.randint(6, DECODE)) for i, ch in enumerate(SUBTITLE) if ch != " "]
    bx = x0 + (w - len(BYLINE)) // 2
    slots = [(bx + i, ch) for i, ch in enumerate(BYLINE) if ch != " "]
    # « by coda »: six characters of the title, spread along it
    srcs = [title[int((k + 0.5) * len(title) / len(slots))] for k in range(len(slots))]

    out: list[list[Run]] = []

    def draw(ps: list[P], f: int) -> list[Run]:
        """The characters, joined in runs of neighbours on a line."""
        grid: dict[tuple[int, int], tuple[str, str]] = {}
        for p in ps:
            cx, cy = round(p.x), round(p.y)
            if 0 <= cx < width and 0 <= cy < height:
                if f >= p.settle:
                    grid[(cx, cy)] = (p.ch, p.color)
                else:   # flickering: any character, in one of the board's colours
                    grid[(cx, cy)] = (rnd.choice(CHARSET), rnd.choice(flash))
        runs: list[Run] = []
        for (x, y) in sorted(grid, key=lambda k: (k[1], k[0])):
            ch, st = grid[(x, y)]
            if runs and runs[-1][1] == y and runs[-1][0] + runs[-1][2].cell_len == x:
                runs[-1][2].append(ch, style=st)
            else:
                runs.append((x, y, Text(ch, style=st)))
        return runs

    # 1. decode: a character appears, flickers, then settles
    for f in range(DECODE + 2):
        out.append(draw([p for p in title if f >= p.settle - 3] + [p for p in sub if f >= p.settle - 4], f))
    base = title + sub
    # 2. « by coda » leaves the title: a curve down, flickering, then the letter
    fly = [P(s.x, s.y, ch, "bold italic", 10 ** 6) for s, (_, ch) in zip(srcs, slots)]

    def ease(a: float) -> float:
        return a * a * (3 - 2 * a)

    for f in range(1, FLY + 1):
        a = ease(f / FLY)
        for p, s, (tx, _) in zip(fly, srcs, slots):
            p.x = s.x + (tx - s.x) * a
            p.y = s.y + (by_y - s.y) * a - math.sin(a * math.pi) * 2   # a small jump
            p.settle = 0 if f == FLY else 10 ** 6
        out.append(draw(base + fly, DECODE + 2))
    # hold
    out += [draw(base + fly, DECODE + 2)] * HOLD
    # 3. back into the title
    for f in range(1, BACK + 1):
        a = ease(f / BACK)
        for p, s, (tx, _) in zip(fly, srcs, slots):
            p.x = tx + (s.x - tx) * a
            p.y = by_y + (s.y - by_y) * a
            p.settle = 0 if f < 3 else 10 ** 6
        out.append(draw(base + (fly if f < BACK else []), DECODE + 2))
    # 4. the explosion: from the title's centre, outwards, a little gravity
    cx, cy = x0 + w / 2, y0 + rows / 2
    for p in base:
        dx, dy = p.x - cx, (p.y - cy) * 2          # cells are twice as high as wide
        d = math.hypot(dx, dy) or 1
        speed = rnd.uniform(1.2, 3.2)
        p.vx = dx / d * speed + rnd.uniform(-0.6, 0.6)
        p.vy = dy / d * speed / 2 + rnd.uniform(-0.8, 0.3)
    for f in range(BOOM):
        for p in base:
            p.x += p.vx
            p.y += p.vy
            p.vy += 0.12
            p.vx *= 0.97
            if f > BOOM // 2:
                p.color = MUTED   # fading as they go
            p.settle = 0 if rnd.random() < 0.6 else 10 ** 6   # they keep changing as they fly
        live = [p for p in base if 0 <= p.x < width and 0 <= p.y < height]
        out.append(draw(live, DECODE + 2))
        if not live:
            break
    return out
