"""Moon page (moon card in cozy_card.js): a tear-off calendar page under the real moon, its dark side
faintly lit by earthshine. A still picture, drawn once a day for the calendar screen."""
from __future__ import annotations

import math

from .canvas import Canvas, jsround, text_w
from .scene import Scene
from .sky import moon, stars

PALETTE = ("#141a33", "#23284a", "#3a4170", "#c9bfa2", "#f4ecd0", "#fff8e8", "#e57b5a", "#2a1b33")

# Craters sit on the lit disc only: each is drawn where the lit colour is.
CRATERS = ((28, 12), (29, 12), (35, 19), (31, 21), (36, 11), (26, 18))


def percent_lit(phase: float) -> int:
    return jsround((1 - math.cos(phase * 2 * math.pi)) / 2 * 100)


def draw(c: Canvas, s: Scene, f: int = 0) -> None:
    c.vgrad(0, 63, ["#0e1328", "#141a33", "#23284a"])
    stars(c, 0, 0, 63, 34, f, 26, ("#5a6296", "#f4ecd0"))
    c.disc(32, 16, 13, "#1b2142")
    moon(c, 32, 16, 11, "#f4ecd0", "#2c3358", s.phase)
    for x, y in CRATERS:
        if c.g(x, y) == "#f4ecd0":
            c.p(x, y, "#c9bfa2")
    px, py = 15, 33
    c.rect(px + 1, py + 1, 34, 29, "#0a0e20")
    c.rect(px, py, 34, 29, "#fff8e8")
    c.rect(px, py, 34, 7, "#e57b5a")
    c.rect(px, py + 7, 34, 1, "#c9604a")
    for x in (px + 7, px + 26):
        c.p(x, py - 1, "#c9bfa2")
        c.p(x, py, "#c9bfa2")
    top = s.page_top or ""
    c.text(top, px + 17 - text_w(top) // 2, py + 1, "#fff8e8")
    day = s.page_day or ""
    c.soft(day, px + 17 - text_w(day, 3) // 2, py + 10, 3, "#2a1b33")
    c.p(px + 33, py + 28, "#141a33")
    c.p(px + 32, py + 28, "#d9d0b4")
    c.p(px + 33, py + 27, "#d9d0b4")
    pct = f"{percent_lit(s.phase)}%"
    c.text(pct, 61 - text_w(pct), 58, "#5a6296")
