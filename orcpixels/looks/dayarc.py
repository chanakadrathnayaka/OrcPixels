"""Day arc (cozy_card.js): the sun or moon rides a dotted arc over layered hills, so the day's progress
reads at a glance, with the time in the valley. The RISE or SET line is the home's real next sunrise or
sunset and is left out without a home location."""
from __future__ import annotations

import math

from .canvas import Canvas, mix, text_w
from .scene import Scene, clock_text, sun_line
from .sky import cloud, is_night, moon, sky_stops, stars

PALETTE = ("#1a1630", "#2e2752", "#534a8a", "#8a73c2", "#d79ad1", "#ffb7a8", "#ffe3b8", "#5cc8c2")


def draw(c: Canvas, s: Scene, f: int = 0) -> None:
    h = s.h
    night = is_night(h)
    c.vgrad(0, 50, sky_stops(h, "sun" if s.sky["wx"] == "sun" else "cloud"))
    if night:
        stars(c, 0, 0, 63, 34, f, 22, ("#8a73c2", "#ffe3b8"))
    cx, cy, R = 32, 46, 27
    for a in range(0, 181, 6):
        c.p(cx - math.cos(math.radians(a)) * R, cy - math.sin(math.radians(a)) * R, "#534a8a" if night else "#ffe3b8")
    p = ((h + 24 - 19.2) % 24) / (24 - 12.6) if night else (h - 6.6) / 12.6
    ang = math.pi * max(0.0, min(1.0, p))
    bx, by = cx - math.cos(ang) * R, cy - math.sin(ang) * R
    if night:
        moon(c, bx, by, 4, "#ffe3b8", "#2e2752", s.phase)
    else:
        c.disc(bx, by, 5.5, mix("#ffb7a8", sky_stops(h, "sun")[1], 0.5))
        c.disc(bx, by, 4, "#ffb7a8")
        c.disc(bx, by, 3, "#ffe3b8")
    if s.sky["wx"] != "sun":
        cloud(c, 18 + (f % 60) / 10, 16, 16, "#534a8a" if night else "#f2e6f2", "#8a73c2" if night else "#ffffff",
              "#2e2752" if night else "#d79ad1")
    hills = ((42, 0.18, 3, "#2e2752" if night else "#8a73c2", "#534a8a" if night else "#d79ad1"),
             (48, 0.11, 2.5, "#221d42" if night else "#534a8a", None), (54, 0.07, 2, "#1a1630", None))
    for li, (base, freq, amp, col, edge) in enumerate(hills):
        for x in range(64):
            top = math.floor(base + math.sin(x * freq + li * 2) * amp + 0.5)
            for y in range(top, 64):
                c.p(x, y, col)
            if edge:
                c.p(x, top, edge)
    c.rect(47, 45, 6, 4, "#1a1630")                        # a cabin on the middle hill
    c.p(46, 45, "#1a1630")
    c.p(53, 45, "#1a1630")
    c.rect(48, 44, 4, 1, "#1a1630")
    c.rect(49, 43, 2, 1, "#1a1630")
    c.p(49, 46, "#ffb7a8" if night or h > 16.5 else "#534a8a")
    t = clock_text(s)
    c.text(t, 32 - text_w(t, 2) // 2, 53, "#ffe3b8", 2, "#2e2752")
    line = sun_line(s)
    ink = "#8a73c2" if night else "#2e2752"
    if line:
        c.text(line, 2, 2, ink)
    if s.date:                                             # the card has no date: it goes right of the cloud, under the sun line
        c.text(s.date, 63 - text_w(s.date), 8 if line else 2, ink)
