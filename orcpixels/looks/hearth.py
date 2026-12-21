"""Hearth (cozy_card.js): a fireplace at night with the time in a framed picture over the mantel. The
fire, the candle and two sparks move in an 8-frame loop, sent again each minute with the new time,
and the clock's colon blinks once a loop; the rest of the framed clock and the wall above the mantel
are the same in every frame.

The card's motion runs at phase speeds that never repeat (0.9 and 1.3 radians a frame), so here every
moving part is retimed to whole turns of the loop: frame LOOP draws exactly what frame 0 does, and
frame 0 is still the card's own picture."""
from __future__ import annotations

import math

from .canvas import Canvas, dz, rnd, text_w
from .scene import Scene, clock_text

PALETTE = ("#120e1a", "#241a2e", "#3d2a3a", "#6e4a4a", "#b07a5a", "#e8b07a", "#ffe9c2", "#d8573a")
LOOP = 8
# A 1 s loop, one blink of the colon, quick enough to read as flicker. A GIF times its frames in whole
# hundredths of a second: an even 125 ms would be cut to 120 and the blink would run fast.
FRAME_MS = (120, 130) * 4
BLINK = 4                # frames in half a second: the colon is lit for that many, then dark
TURN = 2 * math.pi / LOOP


def flame_height(fx: int, f: int) -> float:
    """How tall the fire stands in column fx at frame f. The card's two travelling waves, at one and
    two turns a loop in opposite directions, plus a third at three turns with a fixed phase per column
    so neighbouring tongues do not rise together; the third is zero at frame 0, which keeps the card's
    picture."""
    ph = rnd(fx) * 2 * math.pi
    return (8 + 6 * math.sin((fx - 21) / 21 * math.pi) + 2.5 * math.sin(fx * 1.7 + TURN * f)
            + 1.5 * math.sin(fx * 0.6 - 2 * TURN * f) + 1.5 * (math.sin(3 * TURN * f + ph) - math.sin(ph)))


def draw(c: Canvas, s: Scene, f: int = 0) -> None:
    c.rect(0, 0, 64, 64, "#241a2e")
    for y in range(27):                                    # the wall, lit from the fire below
        for x in range(64):
            d = math.hypot(x - 32, (y - 40) * 1.2) / 44
            if dz(x, y, 1 - d):
                c.p(x, y, "#2f2236")
            if (x + y * 3) % 11 == 0 and y % 4 == 1:
                c.p(x, y, "#2d2038")
    t = clock_text(s, f, BLINK)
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
    c.rect(6, 19, 2, 5, "#ffe9c2")                         # candle, its flame leaning right for half the loop
    c.p(7, 20, "#e8b07a")
    fl = 0 if f % LOOP < LOOP // 2 else 1
    c.p(6 + fl, 17, "#ffe9c2")
    c.p(6, 18, "#e8b07a")
    c.p(7, 18, "#e8b07a")
    c.p(6 + fl, 16, "#d8573a")
    c.rect(54, 21, 5, 1, "#d8573a")                        # books
    c.rect(55, 22, 4, 1, "#6ec0a8")
    c.rect(54, 23, 5, 1, "#e8b07a")
    reach = 30 + 1.5 * math.sin(TURN * f)                  # the firelight on the bricks swells and ebbs once a loop
    for by in range(28, 64):                               # bricks, lighter nearer the fire
        for bx in range(8, 56):
            row = (by - 28) // 3
            off = 3 if row % 2 else 0
            mortar = (by - 28) % 3 == 2 or (bx + off) % 6 == 0
            lit = dz(bx, by, 1 - math.hypot(bx - 32, by - 55) / reach)
            c.p(bx, by, "#241a2e" if mortar else "#8a5a4e" if lit else "#6e4a4a")
    for oy in range(38, 64):                               # the arched opening
        for ox in range(19, 45):
            if oy < 41 and min(ox - 19, 44 - ox) < 41 - oy:
                continue
            c.p(ox, oy, "#120e1a")
    for fx in range(21, 43):                               # the fire
        hgt = flame_height(fx, f)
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
    g = f % LOOP                                           # two sparks, each rising three pixels and gone
    if g < 3:
        c.p(28 + (g + 1) // 2, 42 - g, "#ffe9c2")
    elif 4 <= g < 7:
        c.p(36 - (g - 3) // 2, 44 - (g - 4), "#ffe9c2")
    c.rect(21, 59, 22, 2, "#6e4a4a")                       # logs and hearth
    c.rect(23, 58, 8, 1, "#b07a5a")
    c.rect(33, 58, 8, 1, "#b07a5a")
    c.p(22, 59, "#e8b07a")
    c.p(42, 59, "#e8b07a")
    c.rect(17, 61, 30, 3, "#3d2a3a")
