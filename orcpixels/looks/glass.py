"""Glass forecast (cozy_card.js): a full-bleed sky behind a frosted panel with the temperature, the
condition, today's high and low and the next four hours."""
from __future__ import annotations

from .canvas import Canvas, mix, text_w
from .layers import fog
from .scene import ICONS, Scene, deg
from .shading import env
from .sky import is_night, sky

LOOP = 8
FRAME_MS = 240

PALETTE = ("#0f2230", "#1f4256", "#2f6f7f", "#58a9a5", "#a6dcc4", "#f3f0d7", "#ff9f80", "#ffd27a")

_ICON = {
    "sun": ("...Y...", ".Y...Y.", "..YYY..", "Y.YYY.Y", "..YYY..", ".Y...Y.", "...Y..."),
    "moon": ("..YY...", ".YY....", "YY.....", "YY.....", "YY....Y", ".YYYYY.", "..YYY.."),
    "cloud": (".......", "..WW...", ".WWWWY.", "WWWWWW.", "SSSSSS.", ".......", "......."),
    "rain": ("..WW...", ".WWWW..", "WWWWWW.", "SSSSSS.", ".......", ".B.B.B.", "B.B.B.."),
    "snow": ("..WW...", ".WWWW..", "WWWWWW.", "SSSSSS.", ".......", ".W..W..", "...W..W"),
    "storm": ("..DD...", ".DDDD..", "DDDDDD.", "..Y....", ".YY....", "..Y....", ".Y....."),
}
_INK = {"Y": "#ffcf5c", "W": "#f4f7fb", "S": "#b9c4d6", "B": "#6ab0f0", "D": "#6d7488"}


def icon(c: Canvas, x: int, y: int, kind: str, night: bool) -> None:
    pat = _ICON["moon" if kind == "sun" and night else kind]
    for j, row in enumerate(pat):
        for i, ch in enumerate(row):
            if ch in _INK:
                c.p(x + i, y + j, _INK[ch])


def _hilo(s: Scene, room: int) -> str:
    """'H12 L5' (just one half when the other is missing), squeezed to '12/5' when wide."""
    parts = [p for p in (f"H{s.high}" if s.high is not None else "", f"L{s.low}" if s.low is not None else "") if p]
    full = " ".join(parts)
    if text_w(full) <= room or len(parts) < 2:
        return full
    return f"{s.high}/{s.low}"


def draw(c: Canvas, s: Scene, f: int = 0) -> None:
    sk = s.sky
    sky(c, (0, 0, 63, 63), s.h, sk["wx"], f, cx=44, cy=11, cs=30, phase=s.phase, with_sun=sk["sun"], loop=LOOP)
    if sk["fog"]:
        fog(c, (0, 0, 63, 63), f, LOOP, env(s.h, "fog").dk)
    night = is_night(s.h)
    ink, sub = ("#f3f0d7", "#a6dcc4") if night else ("#0f2230", "#1f4256")
    if s.feels is not None:
        c.text(f"FEELS {deg(s.feels)}", 3, 3, "#f3f0d7", 1, None if night else "#2f6f7f")
    for y in range(25, 62):
        for x in range(2, 62):
            if x in (2, 61) and y in (25, 61):
                continue
            t = 0.22 if night else 0.5
            col = mix(c.g(x, y), "#a6dcc4" if night else "#f3f0d7", t + 0.3 if y == 25 else t)
            if y == 61:
                col = mix(c.g(x, y), "#0f2230", 0.25)
            c.p(x, y, col)
    c.text(deg(s.t), 6, 29, ink, 2)
    c.text(s.word, 36, 29, ink)
    hilo = _hilo(s, 26)
    if hilo:
        c.text(hilo, min(36, 62 - text_w(hilo)), 36, sub)   # the panel ends at column 61
    if s.hourly is None:
        return
    for x in range(6, 58, 2):
        c.p(x, 42, mix(c.g(x, 42), ink, 0.35))
    for k, (temp, cond) in enumerate(s.hourly[:4]):
        hx = 6 + k * 14
        if cond in ICONS:
            icon(c, hx + 1, 45, ICONS[cond], is_night((s.h + k + 1) % 24))
        if temp is not None:
            tt = str(temp)
            c.text(tt, hx + 4 - text_w(tt) // 2, 54, ink)
