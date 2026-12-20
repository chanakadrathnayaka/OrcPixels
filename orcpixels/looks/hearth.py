"""Hearth (cozy_card.js): a fireplace at night with the time in a framed picture over the mantel. It is
one still picture a minute, drawn with the fire at its first flicker."""
from __future__ import annotations

import math

from .canvas import Canvas, dz, text_w
from .scene import Scene, clock_text

PALETTE = ("#120e1a", "#241a2e", "#3d2a3a", "#6e4a4a", "#b07a5a", "#e8b07a", "#ffe9c2", "#d8573a")


def draw(c: Canvas, s: Scene, f: int = 0) -> None:
    c.rect(0, 0, 64, 64, "#241a2e")
    for y in range(27):                                    # the wall, lit from the fire below
        for x in range(64):
            d = math.hypot(x - 32, (y - 40) * 1.2) / 44
            if dz(x, y, 1 - d):
                c.p(x, y, "#2f2236")
            if (x + y * 3) % 11 == 0 and y % 4 == 1:
                c.p(x, y, "#2d2038")
    t = clock_text(s)
    if s.date:                                             # the card has no date: the frame grows to hold one
        c.rect(11, 1, 42, 23, "#b07a5a")
        c.rect(11, 1, 42, 1, "#e8b07a")
        c.rect(13, 3, 38, 19, "#120e1a")
        c.rect(13, 3, 38, 1, "#241a2e")
        c.text(t, 32 - text_w(t, 2) // 2, 4, "#ffe9c2", 2, "#6e4a4a")
        c.text(s.date, 32 - text_w(s.date) // 2, 16, "#e8b07a")
    else:
        c.rect(11, 3, 42, 18, "#b07a5a")
        c.rect(11, 3, 42, 1, "#e8b07a")
        c.rect(13, 5, 38, 14, "#120e1a")
        c.rect(13, 5, 38, 1, "#241a2e")
        c.text(t, 32 - text_w(t, 2) // 2, 7, "#ffe9c2", 2, "#6e4a4a")
        c.rect(30, 1, 4, 1, "#6e4a4a")
        c.p(31, 2, "#6e4a4a")
        c.p(32, 2, "#6e4a4a")
    c.rect(5, 24, 54, 3, "#b07a5a")                        # mantel
    c.rect(5, 24, 54, 1, "#e8b07a")
    c.rect(6, 27, 52, 1, "#120e1a")
    c.rect(6, 19, 2, 5, "#ffe9c2")                         # candle
    c.p(7, 20, "#e8b07a")
    fl = 0 if f % 6 < 3 else 1
    c.p(6 + fl, 17, "#ffe9c2")
    c.p(6, 18, "#e8b07a")
    c.p(7, 18, "#e8b07a")
    c.p(6 + fl, 16, "#d8573a")
    c.rect(54, 21, 5, 1, "#d8573a")                        # books
    c.rect(55, 22, 4, 1, "#6ec0a8")
    c.rect(54, 23, 5, 1, "#e8b07a")
    for by in range(28, 64):                               # bricks, lighter nearer the fire
        for bx in range(8, 56):
            row = (by - 28) // 3
            off = 3 if row % 2 else 0
            mortar = (by - 28) % 3 == 2 or (bx + off) % 6 == 0
            lit = dz(bx, by, 1 - math.hypot(bx - 32, by - 55) / 30)
            c.p(bx, by, "#241a2e" if mortar else "#8a5a4e" if lit else "#6e4a4a")
    for oy in range(38, 64):                               # the arched opening
        for ox in range(19, 45):
            if oy < 41 and min(ox - 19, 44 - ox) < 41 - oy:
                continue
            c.p(ox, oy, "#120e1a")
    for fx in range(21, 43):                               # the fire
        hgt = (8 + 6 * math.sin((fx - 21) / 21 * math.pi) + 2.5 * math.sin(fx * 1.7 + f * 0.9)
               + 1.5 * math.sin(fx * 0.6 - f * 1.3))
        k = 0
        while k < hgt:
            fy, u = 58 - k, k / hgt
            col = ("#ffe9c2" if u < 0.35 else "#e8b07a" if u < 0.65 else "#d8573a" if u < 0.88
                   else "#d8573a" if dz(fx, fy, 0.5) else None)
            if abs(fx - 31.5) > 7 and u < 0.35:
                col = "#e8b07a"
            if col:
                c.p(fx, fy, col)
            k += 1
    if f % 5 < 2:
        c.p(28 + f % 9, 42 - f % 4, "#ffe9c2")             # a spark
    c.rect(21, 59, 22, 2, "#6e4a4a")                       # logs and hearth
    c.rect(23, 58, 8, 1, "#b07a5a")
    c.rect(33, 58, 8, 1, "#b07a5a")
    c.p(22, 59, "#e8b07a")
    c.p(42, 59, "#e8b07a")
    c.rect(17, 61, 30, 3, "#3d2a3a")
