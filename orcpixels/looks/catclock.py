"""Nap cat clock (cozy_card.js): big soft-cornered digits over a rooftop skyline with a cat asleep
on the last digit. The sky follows the real hour; the weather only tints it."""
from __future__ import annotations

import math

from .canvas import Canvas, jsround, rnd, text_w
from .scene import Scene, clock_text
from .sky import is_night, sky

PALETTE = ("#2a1b33", "#5c2a4f", "#a33f5c", "#ef6f6c", "#ffaf7a", "#ffe0a3", "#fff8e8", "#6ec7d6")

ROOFS = ((0, 50, 9), (9, 46, 8), (17, 52, 7), (24, 47, 10), (34, 51, 6), (40, 45, 9), (49, 49, 8), (57, 47, 7))


def draw(c: Canvas, s: Scene, f: int = 0) -> None:
    night = is_night(s.h)
    wx = "sun" if s.sky["wx"] == "sun" else "cloud"
    sky(c, (0, 0, 63, 63), s.h, wx, f, cx=10, cy=9, cs=16, phase=s.phase, with_sun=s.sky["sun"] or wx == "sun")
    for i, (rx, ry, rw) in enumerate(ROOFS):
        c.rect(rx, ry, rw, 64 - ry, "#2a1b33")
        c.rect(rx, ry, rw, 1, "#5c2a4f")
        for w in range(4):
            wx_, wy = rx + 2 + (w % 2) * 3, ry + 3 + (w // 2) * 5
            if wx_ + 1 < rx + rw and rnd(i * 7 + w) > (0.3 if night else 0.75):
                c.rect(wx_, wy, 2, 2, "#ffaf7a" if night else "#5c2a4f")
    c.rect(26, 43, 2, 4, "#2a1b33")
    t = clock_text(s)
    x0 = 32 - text_w(t, 3) // 2
    c.soft(t, x0, 20, 3, "#fff8e8", "#a33f5c")
    cx, cy = x0 + text_w(t, 3) - 14, 14
    c.rect(cx + 1, cy + 2, 11, 4, "#ffaf7a")
    c.rect(cx + 2, cy + 1, 9, 1, "#ffaf7a")
    c.rect(cx + 1, cy + 5, 11, 1, "#ef6f6c")
    for dx in (4, 6, 8):
        c.p(cx + dx, cy + (1 if dx != 6 else 2), "#ef6f6c")
    c.rect(cx - 2, cy + 2, 4, 4, "#ffaf7a")
    c.p(cx - 2, cy + 1, "#ffaf7a")
    c.p(cx + 1, cy + 1, "#ffaf7a")
    c.p(cx - 1, cy + 4, "#5c2a4f")
    c.p(cx, cy + 4, "#5c2a4f")
    c.p(cx - 2, cy + 5, "#ffe0a3")
    sw = jsround(math.sin(f / 4) * 1.5)
    c.p(cx + 12, cy + 4, "#ffaf7a")
    c.p(cx + 13, cy + 5, "#ffaf7a")
    c.p(cx + 13, cy + 6, "#ffaf7a")
    c.p(cx + 13 + (1 if sw > 0 else 0), cy + 7, "#ef6f6c")
    c.p(cx + 13 + sw, cy + 8, "#ef6f6c")
    zf = f % 24
    if zf < 18:
        c.text("Z", cx - 5 - zf // 6, cy - 3 - zf // 4, "#ffe0a3" if zf < 12 else "#ef6f6c")
    if s.date:
        c.text(s.date, 32 - text_w(s.date) // 2, 39, "#ffe0a3", 1, "#2a1b33")
