"""Window nook (cozy_card.js): the view from a warm room, the weather outside the glass with a mug,
a plant and string lights on this side. The readout shows the temperature, the condition and, when
the forecast has them, today's high and low."""
from __future__ import annotations

import math

from .canvas import Canvas, jsround, mix, rnd, text_w
from .layers import fog
from .scene import Scene, deg, hilo
from .shading import env
from .sky import sky

LOOP = 10
FRAME_MS = 200

PALETTE = ("#1b1423", "#3a2434", "#6b3b3f", "#a8573e", "#e0884a", "#f7c66b", "#fff1c9", "#8fb3b5",
           "#6d9a5a", "#a3c47c")

WINDOW = (8, 8, 55, 39)
LEAVES = ((46, 34), (47, 33), (48, 32), (48, 31), (49, 33), (50, 34), (44, 32), (45, 33), (51, 31),
          (52, 32), (47, 30), (50, 30), (49, 29))


def draw(c: Canvas, s: Scene, f: int = 0) -> None:
    sk = s.sky
    c.rect(0, 0, 64, 64, "#3a2434")
    for x in range(0, 64, 6):
        for y in range(64):
            if (y + x) % 4 == 0:
                c.p(x, y, "#44293b")
    c.rect(6, 6, 52, 36, "#6b3b3f")
    c.rect(6, 6, 52, 1, "#a8573e")
    sky(c, WINDOW, s.h, sk["wx"], f, cx=42, cy=17, cs=22, phase=s.phase, with_sun=sk["sun"], loop=LOOP)
    if sk["fog"]:
        fog(c, WINDOW, f, LOOP, env(s.h, "fog").dk)
    c.rect(31, 8, 2, 32, "#6b3b3f")
    c.rect(8, 23, 48, 1, "#6b3b3f")
    c.p(31, 8, "#a8573e")
    if sk["wx"] in ("rain", "storm"):                      # drops running down the glass
        for i in range(5):
            gx = 10 + math.floor(rnd(i + 90) * 44)
            gy = 10 + ((math.floor(rnd(i + 60) * 28) + 28 * f // LOOP) % 28)
            c.p(gx, gy, "#cfe6f0")
            c.p(gx, gy + 1, "#8fb3b5")
    for y in range(6, 40):                                 # curtains
        cw = 5 if y < 26 else max(2, 5 - (y - 26) // 3)
        c.rect(5, y, cw, 1, "#a8573e")
        c.p(5 + cw - 1, y, "#e0884a")
        if y % 2:
            c.p(6, y, "#6b3b3f")
        c.rect(59 - cw, y, cw, 1, "#a8573e")
        c.p(59 - cw, y, "#e0884a")
        if y % 2:
            c.p(57, y, "#6b3b3f")
    c.rect(5, 26, 4, 1, "#f7c66b")
    c.rect(55, 26, 4, 1, "#f7c66b")
    for x in range(4, 60):                                 # string lights, one colour step per third of the loop
        yy = 3 + jsround(math.sin((x - 4) / 55 * math.pi) * 2)
        c.p(x, yy, "#1b1423")
        if (x - 4) % 7 == 3:
            cc = ("#f7c66b", "#e0884a", "#fff1c9")[(3 * f // LOOP + x) % 3]
            c.p(x, yy + 1, cc)
            c.p(x, yy + 2, mix(cc, "#3a2434", 0.55))
    c.rect(3, 40, 58, 3, "#a8573e")
    c.rect(3, 40, 58, 1, "#e0884a")
    c.rect(4, 43, 56, 1, "#1b1423")
    c.rect(12, 34, 6, 6, "#fff1c9")                        # mug
    c.rect(17, 34, 1, 6, "#e8c9a0")
    c.rect(12, 34, 6, 1, "#6b3b3f")
    for x, y in ((18, 35), (19, 36), (18, 37)):
        c.p(x, y, "#fff1c9")
    c.rect(13, 37, 4, 1, "#e0884a")
    for k in range(6):                                     # steam, one swirl per loop
        sx = 14 + jsround(math.sin(k / 1.6 + 2 * math.pi * f / LOOP))
        if (k + 6 * f // LOOP) % 6 != 5:
            c.p(sx, 32 - k, "#6b5560" if k > 3 else "#c9b7b0")
    c.rect(45, 35, 7, 5, "#e0884a")                        # plant
    c.rect(44, 35, 9, 1, "#a8573e")
    c.rect(51, 36, 1, 4, "#a8573e")
    for i, (x, y) in enumerate(LEAVES):
        c.p(x, y, "#6d9a5a" if i % 3 else "#a3c47c")
    c.text(deg(s.t), 5, 48, "#f7c66b", 2, "#1b1423")
    c.text(s.word, 37, 48, "#fff1c9")
    line = hilo(s, 27)
    if line:
        c.text(line, min(37, 64 - text_w(line)), 55, "#8fb3b5")
