"""Terrarium (cozy_card.js): today's weather kept in a glass jar on a shelf, a tiny world with its own
sky, the temperature on a paper tag and the condition under the jar."""
from __future__ import annotations

import math

from .canvas import Canvas, clipped, jsround, mix, text_w
from .layers import fog
from .scene import Scene, deg
from .shading import env
from .sky import is_night, sky

LOOP = 10
FRAME_MS = 200

PALETTE = ("#1f2a24", "#35503f", "#5f8a5c", "#a3c47c", "#e9e3b4", "#f4c38a", "#e57b5a", "#fffaf0", "#b07a5a")

JX0, JX1, JY0, JY1 = 15, 48, 14, 53
SKY_BOX = (JX0 + 1, JY0 + 1, JX1 - 1, JY1 - 1)


def _inside(c: Canvas, snow: bool) -> None:
    for x in range(JX0, JX1 + 1):                          # grass and soil
        gy = 44 + jsround(math.sin((x - JX0) / 6) * 1.5)
        c.p(x, gy, "#ffffff" if snow else "#a3c47c")
        for y in range(gy + 1, JY1 + 1):
            if y < gy + 3:
                col = "#dfe6ee" if snow else "#5f8a5c"
            else:
                col = "#8a5e44" if y % 3 == 0 and x % 4 == 1 else "#6e4a3a"
            c.p(x, y, col)
    c.rect(22, 39, 5, 2, "#e57b5a")                        # mushroom
    c.p(23, 39, "#fffaf0")
    c.p(25, 40, "#fffaf0")
    c.rect(23, 38, 3, 1, "#e57b5a")
    c.rect(24, 41, 1, 3, "#fffaf0")
    c.rect(40, 36, 1, 8, "#6e4a3a")                        # tree
    c.disc(40, 34, 3, "#eef3f8" if snow else "#5f8a5c")
    c.p(39, 32, "#ffffff" if snow else "#a3c47c")
    c.p(41, 33, "#ffffff" if snow else "#a3c47c")


def draw(c: Canvas, s: Scene, f: int = 0) -> None:
    sk = s.sky
    night = is_night(s.h)
    c.vgrad(0, 53, ["#2a3530", "#35503f", "#3d5a46"] if night else ["#f2ecc4", "#e9e3b4", "#d9d39e"])
    c.rect(0, 54, 64, 3, "#b07a5a")                        # shelf
    c.rect(0, 54, 64, 1, "#d39b6a")
    c.rect(0, 57, 64, 7, "#1f2a24" if night else "#35503f")
    for x in range(0, 64, 2):
        c.p(x, 57, "#6e4a3a")
    sky(c, SKY_BOX, s.h, sk["wx"], f, cx=34, cy=22, cs=16, phase=s.phase, with_sun=sk["sun"], loop=LOOP)
    if sk["fog"]:
        fog(c, SKY_BOX, f, LOOP, env(s.h, "fog").dk)
    clipped(c, SKY_BOX, lambda: _inside(c, sk["wx"] == "snow"))
    gl = "#8fb3a0" if night else "#fffaf0"                 # glass outline and shine
    for y in range(JY0 + 2, JY1 - 1):
        c.p(JX0, y, gl)
        c.p(JX1, y, mix(gl, "#5f8a5c", 0.4))
    c.rect(JX0 + 2, JY1, JX1 - JX0 - 3, 1, mix(gl, "#5f8a5c", 0.3))
    for x, y in ((JX0 + 1, JY1 - 1), (JX1 - 1, JY1 - 1), (JX0 + 1, JY0 + 1), (JX1 - 1, JY0 + 1)):
        c.p(x, y, gl)
    c.rect(JX0 + 2, JY0, JX1 - JX0 - 3, 1, gl)
    for y in range(18, 32):
        c.p(18, y, "#ffffff")
    for y in range(20, 26):
        c.p(20, y, mix("#ffffff", c.g(20, y), 0.4))
    c.rect(20, 9, 24, 5, "#b07a5a")                        # cork
    c.rect(20, 9, 24, 1, "#e0a878")
    for x in range(21, 44, 3):
        c.p(x, 11, "#8a5e44")
    c.rect(19, 13, 26, 1, "#6e4a3a")
    for x, y in ((44, 11), (46, 12), (48, 13), (50, 14)):  # the string to the tag
        c.p(x, y, "#6e4a3a")
    c.rect(48, 15, 15, 9, "#fffaf0")
    c.rect(48, 23, 15, 1, "#e9d9a8")
    c.p(50, 16, "#b07a5a")
    tt = deg(s.t)
    c.text(tt, 56 - text_w(tt) // 2, 17, "#35503f")
    c.text(s.word, 32 - text_w(s.word) // 2, 59, "#a3c47c" if night else "#e9e3b4")
