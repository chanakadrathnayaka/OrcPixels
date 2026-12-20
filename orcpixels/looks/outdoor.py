"""The five outdoor weather scenes of the outdoor design card (tests/fixtures/looks/outdoor_card.js):
Meadow hills, Pine hollow, Lamplight lane, Still lake and Shoreline.

Ported shape for shape, colour for colour and rounding for rounding, because frame 0 is checked
against pictures the card's own JavaScript renders. Every colour goes through `shading.shade`
(blue at night, peach at dusk, grey when overcast) except lamps, windows, flames and the like,
which glow. The readout is the temperature and the condition at the top left, with no time line.

Motion is trimmed to fit one Bluetooth send (the studio's 15 KB). The card's loops never repeat
and cost 23-50 KB; here a look is 6 frames (the lake 5) of 200 ms, each motion a function of the
frame taken modulo the frame count, so the frame after the last is frame 0. What changed against the
card:
  * fog is a static veil plus a few bands at fixed strengths that sway to and fro (the card's
    per-pixel noise cost most of the budget);
  * the storm's whole-screen flash is dropped and the bolt is drawn on frame 0 only;
  * rain falls 70 px over the loop (12 px a frame), snow 1 px a frame, the lake shimmer is one wave a
    loop, and its rain rings keep their places from one loop to the next.
"""
from __future__ import annotations

import math

from .canvas import Canvas, dz, jsround, mix, rnd
from .scene import Scene, deg
from .shading import Env, OVERCAST, env, shade
from .sky import KEYS, cloud, is_night, moon, stars, sun

LOOP = 6
LOOPS = {"lake": 5}      # the lake's mirror is the heaviest picture: one frame fewer keeps it clear of the budget
FRAME_MS = 200
FRAMES = {i: LOOPS.get(i, LOOP) for i in ("hills", "forest", "town", "lake", "beach")}

# The weather screen's conditions -> the card's sky keys.
WX = {"sunny": "sun", "clear night": "sun", "partly cloudy": "partly", "cloudy": "cloud", "fog": "fog",
      "rain": "rain", "snow": "snow", "thunderstorm": "storm"}

SNOW_SPAN = 66
FOG_BANDS = (           # (row from the horizon, left edge, length, strength, sway direction)
    (-8, 6, 26, 0.25, 1), (-2, 30, 34, 0.25, -1), (4, -4, 40, 0.4, 1), (10, 34, 30, 0.25, -1),
    (16, 8, 38, 0.4, 1))
FOG_SWAY = 4            # px a band moves out and back over the loop


def _sky_stops(h: float, wx: str) -> list[str]:
    a, b = KEYS[0], KEYS[1]
    for k in range(len(KEYS) - 1):
        if KEYS[k][0] <= h <= KEYS[k + 1][0]:
            a, b = KEYS[k], KEYS[k + 1]
            break
    t = (h - a[0]) / max(0.001, b[0] - a[0])
    st = [mix(c, b[1][i], t) for i, c in enumerate(a[1])]
    gc = {"snow": "#c4ccdc", "fog": "#c9cdd2", "storm": "#2e3044"}.get(wx, "#78809a")
    far = mix(gc, "#10142a", 0.62) if is_night(h) else gc
    return [mix(c, far, OVERCAST.get(wx, 0)) for c in st]


def _body(h: float, hor: int) -> tuple[int, int, bool]:
    """The sun or moon on an arc kept to the right half so the readout on the left stays clear."""
    n = is_night(h)
    p = ((h - 19.2 + 24) % 24) / 11.4 if n else (h - 6.6) / 12.6
    p = max(0.0, min(1.0, p))
    return jsround(32 + p * 26), jsround(hor - 3 - math.sin(math.pi * p) * (hor - 11)), n


class _Ctx:
    """What a scene needs: the canvas, the shading, the weather key, the frame and the horizon."""

    def __init__(self, look_id: str, c: Canvas, s: Scene, f: int) -> None:
        self.c, self.s = c, s
        self.wx = WX[s.condition]
        self.e: Env = env(s.h, self.wx)
        self.n = LOOPS.get(look_id, LOOP)
        self.g = f % self.n
        self.rain_step = round(70 / self.n)
        self.P, self.G, self.rect, self.disc = c.p, c.g, c.rect, c.disc

    def S(self, col: str) -> str:
        return shade(col, self.e)

    def sway(self, amp: float) -> int:
        """0 at frame 0, out to `amp` at mid-loop and back: a seamless drift."""
        return jsround(amp * (1 - abs(2 * self.g / self.n - 1)))

    def turn(self) -> float:
        """The angle that goes once round in a loop."""
        return 2 * math.pi * self.g / self.n

    def step(self, n: int) -> int:
        """0..n-1 advancing evenly through the loop, for things that cycle through n states."""
        return self.g * n // self.n


def _sky_layer(k: _Ctx, hor: int) -> None:
    c, e, wx, g, s = k.c, k.e, k.wx, k.g, k.s
    c.vgrad(0, hor + 2, _sky_stops(s.h, wx))
    bx, by, night = _body(s.h, hor)
    if e.night and wx in ("sun", "partly"):
        stars(c, 0, 0, 63, hor - 4, g, 26, ("#8a93c8", "#ffffff"), k.n)
    if wx in ("sun", "partly", "fog"):
        if night:
            if wx != "fog":
                moon(c, bx, by, 3, "#fff3cf", "#3a3f6e", s.phase)
        elif wx == "fog":
            c.disc(bx, by, 3.5, mix(c.g(bx, by), "#fff6e0", 0.55))
            c.disc(bx, by, 2.5, mix(c.g(bx, by), "#fffaf0", 0.8))
        else:
            sun(c, bx, by, 4, g, "#fff6c8", "#ffcf5c", "#ffb07a" if e.warm > 0.4 else "#ffd98a", k.n)
    drift = k.sway(4)
    nt = e.dk

    def C(base, hi, sd):
        return (mix(base, "#3c4470", nt * 0.7), mix(hi, "#5a6390", nt * 0.7), mix(sd, "#262c50", nt * 0.7))
    if wx == "partly":
        c1 = C("#ffffff", "#ffffff", "#d3dcea")
        cloud(c, bx - 8 + drift * 0.5, by + 5, 15, c1[0], c1[1], c1[2])
        cloud(c, 14 + drift * 0.3, hor - 9, 11, c1[0], c1[1], c1[2])
    if wx == "cloud":
        c2, c3 = C("#eef1f6", "#ffffff", "#b9c2d4"), C("#c9d0dc", "#e6eaf0", "#9aa3b8")
        cloud(c, 46 + drift * 0.4, 9, 24, c3[0], c3[1], c3[2])
        cloud(c, 22 + drift * 0.6, hor - 12, 20, c2[0], c2[1], c2[2])
        cloud(c, 54 - drift * 0.3, hor - 6, 14, c2[0], c2[1], c2[2])
    if wx in ("rain", "storm", "snow"):
        bb = "#5a5d78" if wx == "storm" else "#e8ecf6" if wx == "snow" else "#a9b2c8"
        hi = "#7a7d98" if wx == "storm" else "#f0f3fa"
        sd = "#3c3e58" if wx == "storm" else "#c1c9dc" if wx == "snow" else "#7e879f"
        c4 = C(bb, hi, sd)
        cloud(c, 14 + drift * 0.3, 6, 26, c4[2], c4[0], mix(c4[2], "#000000", 0.15))
        cloud(c, 48 - drift * 0.3, 5, 30, c4[0], c4[1], c4[2])
        cloud(c, 30 + drift * 0.5, 12, 22, c4[0], c4[1], c4[2])


_BOLT = ((0, 0), (1, 1), (1, 2), (0, 3), (-1, 4), (0, 5), (1, 6), (2, 7), (1, 8), (0, 9), (1, 10), (2, 11))


def _front(k: _Ctx, hor: int) -> None:
    """Weather in front of the scene."""
    c, e, wx, g = k.c, k.e, k.wx, k.g
    if wx in ("rain", "storm"):
        n = 70 if wx == "storm" else 44
        rc, rc2 = ("#7fa8d8", "#3e5a8a") if e.dk > 0.5 else ("#b4dcff", "#6e9ad8")
        for i in range(n):
            x = math.floor(rnd(i + 11) * 70) - 3
            y = ((math.floor(rnd(i + 41) * 70) + g * k.rain_step) % 70) - 4
            xx = x - y // (3 if wx == "storm" else 6)
            c.p(xx, y, rc2)
            c.p(xx, y + 1, rc)
            if wx == "storm":
                c.p(xx - 1, y + 2, rc)
    if wx == "storm" and g == 0:
        for dx, dy in _BOLT:
            c.p(31 + dx, 13 + dy, "#fff3a0")
            c.p(32 + dx, 13 + dy, "#ffe066")
    if wx == "snow":
        for i in range(46):
            r = i % k.n
            drop = g if g <= r else g - k.n            # one flake at a time steps back, so the loop closes
            sy = (math.floor(rnd(i + 5) * SNOW_SPAN) + drop) % SNOW_SPAN - 1
            sx = math.floor(rnd(i + 23) * 64) + jsround(math.sin(i * 7 / 6 + k.turn()))
            c.p(sx, sy, "#ffffff" if i % 5 == 0 else "#c8d0e8" if e.dk > 0.5 else "#ffffff")
            if i % 9 == 0:
                c.p(sx + 1, sy, "#dfe6f4")
    if wx == "fog":
        _fog(k, hor)


def _fog(k: _Ctx, hor: int) -> None:
    """A veil that thickens around the horizon and a few bands over it, at fixed strengths."""
    c, e, g = k.c, k.e, k.g
    fc = mix("#cfd3d8", "#3e445e", e.dk * 0.85)
    for y in range(64):
        a = 0.5 if 0.22 + 0.5 * math.exp(-(((y - hor - 4) / 9) ** 2)) >= 0.4 else 0.25
        for x in range(64):
            c.buf[y * 64 + x] = mix(c.buf[y * 64 + x] or "#000000", fc, a)
    for dy, x0, length, a, d in FOG_BANDS:
        sway = d * k.sway(FOG_SWAY)
        for row in range(3):
            inset = 0 if row == 1 else 2
            y = hor + dy + row
            for x in range(x0 + sway + inset, x0 + sway + length - inset):
                if 0 <= x < 64 and 0 <= y < 64:
                    c.p(x, y, mix(c.g(x, y), fc, a if row == 1 else a / 2))


def _readout(k: _Ctx) -> None:
    """Temperature and condition at the top left."""
    c, e, s = k.c, k.e, k.s
    shd = mix("#1a1630", "#000000", 0.2)
    c.text(deg(s.t), 3, 3, "#fff7e6", 2, shd)
    c.text(s.word, 3, 15, "#c9c2ff" if e.dk > 0.5 else "#ffe9b8", 1, shd)


def _pine(k: _Ctx, cx: int, base: int, hgt: int, col: str, hi, snowc) -> None:
    P = k.P
    for n in range(hgt):
        r, tier = hgt - n, n % 4
        hw = max(0, math.floor(r * 0.36) - (1 if tier == 3 else 0))
        if n == hgt - 1:
            hw = 0
        for i in range(-hw, hw + 1):
            P(cx + i, base - n, hi if i == -hw and hi else col)
        if snowc and (tier == 3 or n == hgt - 1):
            for j in range(-hw, math.ceil(hw / 3) + 1):
                P(cx + j, base - n, snowc)
    P(cx, base + 1, col)


# ================================================================ the scenes
def hills(k: _Ctx) -> None:
    c, e, wx, g, P, G, S, rect = k.c, k.e, k.wx, k.g, k.P, k.G, k.S, k.rect
    hor = 33
    _sky_layer(k, hor)
    SN = e.snow
    for x in range(64):
        top = 31 + jsround(math.sin(x * 0.09 + 1) * 2.5 + math.sin(x * 0.23) * 1)
        for y in range(top, 64):
            P(x, y, S("#dfe6ee" if SN else "#88b4a4"))
        P(x, top, S("#ffffff" if SN else "#a8cbb8"))
    fx, fy = 9, 28                                              # farmhouse
    rect(fx, fy, 7, 4, S("#fff7e6"))
    rect(fx + 5, fy, 2, 4, S("#e8d6b8"))
    for n in range(3):
        rect(fx - 1 + n, fy - 1 - n, 9 - 2 * n, 1, S("#ffffff" if SN else "#e98a6a"))
    P(fx + 2, fy + 1, "#ffd27a" if e.lamps else S("#5a3f3a"))
    P(fx + 4, fy + 2, S("#5a3f3a"))
    P(fx + 4, fy + 3, S("#5a3f3a"))
    rect(fx + 5, fy - 4, 1, 2, S("#5a3f3a"))
    if not e.wet:
        for n in range(4):
            if (n + g) % 7 != 6:
                P(fx + 5 + jsround(math.sin(n / 1.5 + k.turn())), fy - 5 - n, S("#c9c0c0"))
    mid = []
    for x in range(64):
        top = 38 + jsround(math.sin(x * 0.07 + 3) * 3)
        mid.append(top)
        for y in range(top, 64):
            near_ = dz(x, y, (y - top) / 14)
            P(x, y, S(("#d8e0ea" if near_ else "#f0f4f8") if SN else ("#5f9450" if near_ else "#7fae5a")))
        P(x, top, S("#ffffff" if SN else "#c4dc7a"))
    tx = 48                                                     # lone tree
    ty = mid[tx]
    rect(tx, ty - 4, 1, 4, S("#5a3f3a"))
    k.disc(tx, ty - 8, 4.5, S("#4f7a4a"))
    k.disc(tx - 1, ty - 9, 3, S("#6a9a52"))
    P(tx - 2, ty - 11, S("#a3c47c"))
    P(tx - 3, ty - 10, S("#a3c47c"))
    if SN:
        for x in range(tx - 4, tx + 5):
            for y in range(ty - 13, ty - 6):
                if G(x, y) != G(x, y - 1) and y < ty - 8:
                    P(x, y, "#f4f8fc")
                    break
    if e.wet:
        P(tx - 3, ty - 6, S("#9fd0ff"))
    near = []
    for x in range(64):
        top = 49 + jsround(math.sin(x * 0.11 + 0.5) * 2.5)
        near.append(top)
        for y in range(top, 64):
            d = dz(x, y, (y - top) / 16)
            P(x, y, S(("#c8d2e0" if d else "#e6ecf4") if SN else ("#3d6640" if d else "#4f7a4a")))
        P(x, top, S("#ffffff" if SN else "#7fae5a"))
    if not SN:
        for n in range(18):
            x = math.floor(rnd(n + 300) * 64)
            y = near[x] + 2 + math.floor(rnd(n + 400) * 11)
            if wx in ("sun", "partly") or n % 2:
                P(x, y, S("#f6c2c8" if n % 3 else "#f2e6a8"))
    for y in range(mid[38] + 1, 64):                            # winding path
        u = (y - mid[38]) / (63 - mid[38])
        cx = 38 - u * 8 + math.sin(u * 5) * 3
        hw = 0.5 + u * 4
        left, right = jsround(cx - hw), jsround(cx + hw)
        for x in range(left, right + 1):
            edge = x == left or x == right
            P(x, y, S(("#c8d2e0" if x == left else "#eef2f8") if SN else ("#d9c88a" if edge else "#f2e6a8")))
        # the card tests the loop variable after its loop, which JavaScript leaves one past the path
        if e.wet and y > 54 and (y + right + 1) % 5 == 0:
            P(jsround(cx), y, S("#9fc0d8"))
    fc = S("#e8e0d8" if SN else "#c8a27a")
    for x in range(46, 64):                                     # fence
        fy2 = near[x] - 3
        P(x, fy2, fc)
        if x % 5 == 1:
            P(x, fy2 - 1, fc)
            P(x, fy2 + 1, fc)
            P(x, fy2 + 2, fc)
    if e.dk > 0.6 and wx in ("sun", "partly"):                  # fireflies on clear nights
        for n in range(6):
            if (g // 4 + n) % 3 != 0:
                P(8 + math.floor(rnd(n + 500) * 50) + jsround(math.sin(n * 9 / 7 + k.turn())),
                  44 + math.floor(rnd(n + 600) * 14), "#fff3a0")
    _front(k, hor)


def forest(k: _Ctx) -> None:
    c, e, wx, g, P, G, S, rect = k.c, k.e, k.wx, k.g, k.P, k.G, k.S, k.rect
    hor, SN = 36, e.snow
    _sky_layer(k, hor)
    for x in range(64):
        for y in range(37, 64):
            P(x, y, S("#4a7a78"))
    for n in range(14):
        _pine(k, 2 + n * 5 + (n % 2), 38, 6 + math.floor(rnd(n + 9) * 5), S("#4a7a78"), None,
              S("#e8eef6") if SN else None)
    for x in range(64):
        for y in range(44, 64):
            P(x, y, S("#2f5a3c"))
    for n in range(10):
        _pine(k, 1 + n * 7, 44, 10 + math.floor(rnd(n + 31) * 6), S("#2f5a3c"), S("#3f7048"),
              S("#f0f4fa") if SN else None)
    for y in range(46, 64):                                     # clearing
        for x in range(64):
            d = dz(x, y, (y - 46) / 18)
            P(x, y, S(("#dde4ee" if d else "#f0f4f8") if SN else ("#4a7a3e" if d else "#5a8a4a")))
    for x in range(64):
        P(x, 46 + (0 if math.sin(x * 0.4) > 0.6 else 1), S("#ffffff" if SN else "#9cc46a"))
    fire_on = not e.wet
    if fire_on and e.dk > 0.15:                                 # fire glow
        for y in range(44, 64):
            for x in range(26, 58):
                d = math.hypot(x - 42, (y - 56) * 1.6) / 15
                if y > 46 and d < 1 and dz(x, y, (1 - d) * e.dk):
                    P(x, y, mix(G(x, y), "#ff9a4a", 0.3))
    tx, tb, th2 = 22, 56, 12                                    # tent
    for n in range(th2 + 1):
        hw = jsround((th2 - n) * 0.75)
        for x in range(tx - hw, tx + hw + 1):
            P(x, tb - n, S("#e07a4a" if x < tx else "#b85a3a"))
    for n in range(7):
        hw2 = jsround((6 - n) * 0.45)
        for x in range(tx - hw2, tx + hw2 + 1):
            P(x, tb - n, ("#ffd27a" if n < 2 else "#ffb35a") if (e.lamps or e.wet) else S("#4a2f28"))
    if SN:
        for n in range(th2 + 1):
            P(tx - jsround((th2 - n) * 0.75), tb - n, "#f4f8fc")
    P(tx, tb - th2 - 1, S("#4a2f28"))
    P(tx, tb - th2 - 2, S("#4a2f28"))
    rect(tx - 11, tb + 1, 22, 1, S("#c8d2e0" if SN else "#3f6a36"))
    cx, cy = 42, 57                                             # campfire
    rect(cx - 3, cy, 7, 1, S("#4a2f28"))
    P(cx - 3, cy - 1, S("#6e4a3a"))
    P(cx + 3, cy - 1, S("#6e4a3a"))
    for o in (-4, -2, 0, 2, 4):
        P(cx + o, cy + 1, S("#8a8a90"))
    if fire_on:
        for n in range(-2, 3):
            hh = 5 - abs(n) * 1.6 + math.sin(k.turn() + n * 2) * 1.2
            j = 0
            while j < hh:
                P(cx + n, cy - 1 - j, "#ffd27a" if j < hh * 0.4 else "#ff9a4a" if j < hh * 0.75 else "#e0573a")
                j += 1
        if g % 6 < 3:
            P(cx + (g % 3) - 1, cy - 8 - (g % 4), "#ffd27a")
    else:
        for n in range(6):
            if (n + g) % 7 != 6:
                P(cx + jsround(math.sin(n / 1.7 + k.turn())), cy - 2 - n, S("#6a6a78" if n > 3 else "#a0a0aa"))
    rect(50, 54, 4, 3, S("#8a5e44"))                            # stump seat
    rect(50, 54, 4, 1, S("#ffffff" if SN else "#c8946a"))
    _pine(k, 3, 60, 44, S("#14241e"), S("#1f3a2c"), S("#dfe8f2") if SN else None)
    _pine(k, 61, 62, 40, S("#14241e"), S("#1f3a2c"), S("#dfe8f2") if SN else None)
    if e.dk > 0.6 and wx in ("sun", "partly"):
        for n in range(5):
            if (g // 4 + n) % 3:
                P(10 + math.floor(rnd(n + 70) * 44) + jsround(math.sin(n * 5 / 6 + k.turn())),
                  40 + math.floor(rnd(n + 90) * 12), "#fff3a0")
    _front(k, hor)


_BUILDINGS = ((0, 15, 30, "#b85a4a", "flat"), (15, 12, 30, "#e8c890", "gable"), (27, 13, 13, "#6a8aa8", "gable"),
              (40, 11, 21, "#c87a5a", "flat"), (51, 13, 16, "#8aa86a", "gable"))
_AWNINGS = ((2, 10, "#e05a4a"), (29, 9, "#e8a46a"), (53, 9, "#5a8aa8"))


def town(k: _Ctx) -> None:
    c, e, wx, g, P, G, S, rect = k.c, k.e, k.wx, k.g, k.P, k.G, k.S, k.rect
    hor, SN = 30, e.snow
    _sky_layer(k, hor)
    lights: list[int] = []
    for bi, (bx, bw, top, col, kind) in enumerate(_BUILDINGS):
        wall = S(col)
        dark = S(mix(col, "#3a2f4a", 0.35))
        rect(bx, top, bw, 52 - top, wall)
        rect(bx + bw - 1, top, 1, 52 - top, dark)
        if kind == "gable":
            half = math.ceil(bw / 2)
            for n in range(half + 1):
                rect(bx - 1 + n, top - 1 - n, bw + 2 - 2 * n, 1,
                     S(("#ffffff" if n == half else "#eef2f8") if SN else "#3a2f4a"))
            if SN:
                rect(bx - 1, top - 1, bw + 2, 1, "#ffffff")
        else:
            rect(bx, top, bw, 1, S("#ffffff" if SN else mix(col, "#1e1a2e", 0.5)))
        for r in range(4):
            for q in range(3):
                wx_, wy = bx + 2 + q * 4, top + 3 + r * 5
                if wx_ + 2 > bx + bw - 1 or wy + 3 > 40:
                    continue
                lit = e.lamps and rnd(bi * 31 + r * 7 + q) > 0.35
                rect(wx_, wy, 2, 3, "#ffd27a" if lit else S("#3a2f4a"))
                if lit:
                    P(wx_, wy, "#ffe9b8")
                    lights.append(wx_)
                rect(wx_, wy + 3, 2, 1, S("#ffffff" if SN else "#e8dcc8"))
    for ax, aw, acol in _AWNINGS:                               # shopfronts with awnings
        rect(ax, 44, aw, 7, "#ffc870" if e.lamps else S("#3a4a6a"))
        rect(ax + (aw >> 1), 44, 1, 7, S("#3a2f4a"))
        rect(ax, 50, aw, 1, S("#3a2f4a"))
        rect(ax, 44, aw, 1, "#ffe3a0" if e.lamps else S("#6a8aa8"))
        if not e.lamps:
            P(ax + 1, 46, S("#c8d8e0"))
        else:
            lights.append(ax + 2)
            lights.append(ax + aw - 3)
        for x in range(ax - 1, ax + aw + 1):
            st = math.fmod(x - ax, 4) < 2                       # JavaScript's %, negative at the left edge
            P(x, 41, S("#ffffff" if SN else acol if st else "#fff7e6"))
            P(x, 42, S(acol if st else "#fff7e6"))
            if st:
                P(x, 43, S(acol))
    rect(19, 44, 3, 8, S("#4a2f28"))
    P(21, 48, S("#e8c890"))
    rect(43, 44, 3, 8, S("#3a2f4a"))
    kx, ky, cc = 44, 20, S("#2a2030")                           # cat on the flat roof
    rect(kx, ky - 3, 3, 3, cc)
    P(kx, ky - 4, cc)
    P(kx + 2, ky - 4, cc)
    rect(kx + 3, ky - 2, 3, 2, cc)
    P(kx + 6, ky - 2 - (g // 4) % 2, cc)
    P(kx + 6, ky - 3, cc)
    if e.dk > 0.5:
        P(kx, ky - 2, "#c8e870")
        P(kx + 2, ky - 2, "#c8e870")
    for x in range(15, 52):                                     # string lights across
        ly = 33 + jsround(math.sin((x - 15) / 37 * math.pi) * 3)
        P(x, ly, S("#1e1a2e"))
        if (x - 15) % 5 == 2:
            on = ("#ffd27a", "#ff9a6a", "#fff1c9")[(k.step(3) + x) % 3] if e.lamps else S("#d8c8a8")
            P(x, ly + 1, on)
    rect(0, 51, 64, 2, S("#eef2f8" if SN else "#b8a898"))       # pavement and street
    rect(0, 53, 64, 1, S("#6a5a5a"))
    for y in range(54, 64):
        for x in range(64):
            cob = (x + (y % 2) * 2) % 4 == 0 or y % 3 == 0
            P(x, y, S(("#d8e0ea" if cob else "#eef2f8") if SN else ("#4a4258" if cob else "#5a5068")))
    lx = 59                                                     # lamp
    rect(lx, 34, 1, 18, S("#1e1a2e"))
    rect(lx - 1, 51, 3, 1, S("#1e1a2e"))
    rect(lx - 2, 30, 5, 1, S("#1e1a2e"))
    rect(lx - 1, 31, 3, 3, "#ffe3a0" if e.lamps else S("#c8c0b0"))
    P(lx, 29, S("#1e1a2e"))
    if e.lamps:
        for y in range(34, 54):
            for x in range(lx - 10, lx + 5):
                d = abs(x - lx) / (1 + (y - 31) * 0.5)
                if d < 1 and dz(x, y, (1 - d) * 0.6):
                    P(x, y, mix(G(x, y), "#ffe3a0", 0.28))
        lights.append(lx)
    if e.wet:                                                   # the wet street reflects every light
        for x in range(64):
            for y in range(54, 64):
                if (x * 7 + y * 3) % 11 == 0:
                    P(x, y, mix(G(x, y), "#9fb8d8", 0.35))
        for i, lxx in enumerate(lights):
            for y in range(54, 64):
                if (y + k.step(3) + i) % 3 != 0:
                    P(lxx + (1 if (y + k.step(4)) % 4 == 0 else 0), y, mix(G(lxx, y), "#ffd27a", 0.55))
    _front(k, hor)


def _peak(k: _Ctx, ax, ay, x0, x1, base, col, dcol, cap) -> None:
    for x in range(x0, x1 + 1):
        t = (x - x0) / (ax - x0) if x < ax else (x1 - x) / (x1 - ax)
        jag = jsround(math.sin(x * 1.7) * 0.8)
        top = jsround(base - t * (base - ay)) + (jag if t < 0.95 else 0)
        for y in range(top, base + 1):
            col_ = col if x < ax else dcol
            if y - top < (cap + jsround(math.sin(x * 0.9) * 1.5)) * t and t > 0.35:
                col_ = "#f4f8f8" if x < ax else "#c8d8e8"
            k.P(x, y, k.S(col_))


def lake(k: _Ctx) -> None:
    c, e, wx, g, P, G, S, rect = k.c, k.e, k.wx, k.g, k.P, k.G, k.S, k.rect
    hor, SN = 37, e.snow
    _sky_layer(k, hor)
    _peak(k, 13, 23, -6, 34, 37, "#7a88aa", "#5a6a90", 4)
    _peak(k, 44, 11, 20, 70, 37, "#8a98b8", "#5a6a90", 9)
    if SN:
        for x in range(64):
            for y in range(28, 37):
                if G(x, y) != G(x, y - 1) and dz(x, y, 0.5):
                    P(x, y, S("#e8eef6"))
    for n in range(22):
        _pine(k, 1 + n * 3, 37, 3 + math.floor(rnd(n + 41) * 4), S("#2f4a3a"), None, S("#e8eef6") if SN else None)
    rect(0, 37, 64, 1, S("#e8eef6" if SN else "#3a5a42"))
    wc = S("#2a4258" if e.wet or wx == "storm" else "#1f3a52")  # the mirror
    for y in range(38, 64):
        src, amp = 75 - y, (y - 38) / 12
        for x in range(64):
            off = jsround(math.sin(y * 1.3 + k.turn() + x * 0.05) * amp * 0.6)
            P(x, y, mix(G(x + off, src), wc, 0.32 + (y - 38) * 0.012))
    bx_, _, bnight = _body(k.s.h, hor)
    if wx in ("sun", "partly"):                                 # sun or moon glitter
        for n in range(9):
            gy = 40 + n * 2 + n % 2
            gx = bx_ - 2 + math.floor(rnd(n + (g >> 2) * 13) * 5)
            rect(gx, gy, 2 + n % 2, 1, "#d8dcff" if bnight else "#fff6c8")
    for n in range(6):
        sx = math.floor(rnd(n + 200) * 56) + (g + n * 5) % 8
        sy = 42 + math.floor(rnd(n + 210) * 20)
        rect(sx, sy, 3, 1, mix(G(sx, sy), "#b8dce8", 0.35))
    if e.wet:                                                   # rain rings; each keeps its spot loop to loop
        for n in range(7):
            ph = math.floor(n * 5 + g * 10 / k.n) % 10
            idx = n * 5 // 10
            rx = math.floor(rnd(n * 3 + idx * 17) * 60) + 2
            ry = 42 + math.floor(rnd(n * 7 + idx * 23) * 20)
            rr = ph // 2 + 1 if ph < 4 else 0
            if rr:
                P(rx - rr, ry, "#9fc0d8")
                P(rx + rr, ry, "#9fc0d8")
                if rr > 1:
                    P(rx, ry - 1, "#7fa0c0")
                    P(rx, ry + 1, "#7fa0c0")
            else:
                P(rx, ry, "#9fc0d8")
    bx, by = 38, 52                                             # rowboat
    rect(bx, by, 11, 1, S("#fff7e6"))
    rect(bx + 1, by + 1, 9, 1, S("#c87a5a"))
    rect(bx + 2, by + 2, 7, 1, S("#8a4a3a"))
    rect(bx + 2, by + 3, 7, 1, mix(G(bx + 2, by + 3), "#0f1e2e", 0.4))
    rect(bx + 1, by + 4, 9, 1, mix(G(bx + 1, by + 4), "#0f1e2e", 0.3))
    if SN:
        rect(bx + 2, by - 1, 7, 1, "#ffffff")
    P(bx + 4, by - 1, S("#8a5a3a"))
    P(bx + 3, by - 2, S("#8a5a3a"))
    for y in range(47, 64):                                     # dock
        xl, xr = jsround(9 - (y - 47) * 0.45), jsround(15 + (y - 47) * 0.2)
        for x in range(xl, xr + 1):
            P(x, y, S(("#c8d2e0" if y % 3 == 0 else "#eef2f8") if SN else ("#8a4a3a" if y % 3 == 0 else "#c87a5a")))
        if y % 4 == 1:
            P(xl - 1, y + 1, S("#4a2f28"))
            P(xr + 1, y + 1, S("#4a2f28"))
    rect(9, 42, 1, 6, S("#4a2f28"))                             # lantern post
    rect(8, 40, 3, 2, "#ffd27a" if e.lamps else S("#d8c8a8"))
    P(9, 39, S("#4a2f28"))
    if e.lamps:
        for y in range(49, 63, 2):
            if (y + k.step(4)) % 4:
                P(16 + y % 3, y, mix(G(16, y), "#ffd27a", 0.5))
    _front(k, hor)


def beach(k: _Ctx) -> None:
    c, e, wx, g, P, G, S, rect = k.c, k.e, k.wx, k.g, k.P, k.G, k.S, k.rect
    hor, SN = 34, e.snow
    rough = e.wet or wx == "storm"
    _sky_layer(k, hor)
    for x in range(46, 64):                                     # headland and lighthouse
        top = jsround(29 + max(0, 52 - x) * 0.9 + math.sin(x * 0.8) * 0.6)
        for y in range(top, 42):
            P(x, y, S(("#ffffff" if SN else "#3a7a4a") if y - top < 2 else
                      ("#2a3442" if dz(x, y, (y - top) / 12) else "#3a4a5a")))
    lx, ly = 56, 14
    for y in range(ly + 3, 30):
        hw = 1 + (y - ly) // 9
        for x in range(lx - hw, lx + hw + 1):
            P(x, y, S("#e05a4a" if ((y - ly) // 4) % 2 else "#fff4dc"))
    rect(lx - 2, ly, 5, 1, S("#3a4a5a"))
    rect(lx - 1, ly - 1, 3, 1, S("#3a4a5a"))
    rect(lx - 1, ly + 1, 3, 2, "#ffe3a0" if e.lamps else S("#a8d8e8"))
    rect(lx - 2, ly + 3, 5, 1, S("#3a4a5a"))
    stops = ("#1e3a4a", "#2a5466", "#4a7a88") if rough else ("#2a6a8a", "#3a90a8", "#4ab0c0", "#a8e4e0")
    c.vgrad(hor, 47, [S(col) for col in stops], 0, 45)          # sea
    for x in range(46, 64):
        for y in range(42, 48):
            P(x, y, G(10, y))
    for n in range(10):
        wx_ = math.floor(rnd(n + 50) * 60) + ((g >> 2) + n) % 4
        wy = 36 + math.floor(rnd(n + 60) * 10)
        rect(wx_, wy, 2 + n % 2, 1, S("#6a8a98" if rough else "#c8eef0"))
    bx_, _, bnight = _body(k.s.h, hor)
    if wx in ("sun", "partly"):
        for n in range(6):
            rect(bx_ - 2 + math.floor(rnd(n + (g >> 2) * 7) * 4), 36 + n * 2, 3, 1,
                 "#d8dcff" if bnight else "#fff6c8")
    if not rough:                                               # sailboat
        sx = 12
        rect(sx - 2, 33, 6, 1, S("#3a4a5a"))
        for n in range(5):
            rect(sx, 32 - n, max(1, 3 - n // 2), 1, S("#fff4dc"))
        P(sx - 1, 31, S("#e88a6a"))
    if e.lamps:                                                 # lighthouse beam after dark
        ang = math.pi * 0.9 + g / k.n * math.pi * 2
        ca, sa = math.cos(ang), math.sin(ang) * 0.25
        if ca < -0.15:
            for n in range(3, 31):
                for w2 in range(-1 - n // 14, 2 + n // 14):
                    px, py = jsround(lx + ca * n), jsround(ly + 2 + sa * n + w2)
                    if dz(px, py, 0.7 - n / 100):
                        P(px, py, mix(G(px, py), "#ffe3a0", 0.45))
        else:
            P(lx - 2, ly + 1, "#fff6c8")
            P(lx + 2, ly + 1, "#fff6c8")
    for y in range(48, 64):                                     # sand
        for x in range(64):
            P(x, y, S(("#d8e0ea" if dz(x, y, 0.15) else "#f0f4f8") if SN else
                      ("#e0b880" if (x * 13 + y * 7) % 17 == 0 else "#f4d4a0")))
    for x in range(64):                                         # foam
        fy = 47 + jsround(math.sin(x / 6 + k.turn()) * 0.9 + (math.sin(x / 3 - k.turn()) if rough else 0))
        P(x, fy, S("#fff4dc"))
        P(x, fy + 1, S("#b8c8d8" if SN else "#d8b880"))
        if (x + (g >> 1)) % 9 < 3:
            P(x, fy - 1, S("#e0f4f4"))
    ux, uy = 24, 45                                             # umbrella, towel, bucket
    closed = e.wet or SN or e.dk > 0.5 or wx == "fog"
    rect(ux, uy, 1, 13, S("#fff4dc"))
    if not closed:
        for y in range(-6, 1):
            for x in range(-9, 10):
                if x * x / 81 + y * y / 36 > 1:
                    continue
                P(ux + x, uy + y, S("#fff4dc" if ((x + 9) // 3) % 2 else "#ff6a5a"))
        for x in range(-9, 10, 3):
            P(ux + x, uy + 1, S("#ff6a5a"))
        for x in range(ux - 7, ux + 9):
            P(x, 58, mix(G(x, 58), "#c09070", 0.4))
        rect(ux + 3, 54, 10, 4, S("#4ab0c0"))
        rect(ux + 3, 55, 10, 1, S("#fff4dc"))
    else:
        for n in range(9):
            cw = 1 if n < 2 else 2 if n < 6 else 1
            rect(ux - (cw >> 1), uy - 7 + n, cw, 1, S("#ff6a5a" if n % 3 else "#c84a3a"))
    kx, ky = 40, 56
    rect(kx, ky, 4, 3, S("#ff6a5a"))
    rect(kx - 1, ky - 1, 6, 1, S("#e05a4a"))
    P(kx + 4, ky - 2, S("#ffcf5c"))
    for n in range(3):
        rect(kx + 6 + n * 3, ky + 2 - n, 3, 3 + n, S("#ffffff" if SN else "#e8c088"))
    for px, py in ((10, 60), (9, 59), (11, 59), (10, 61)):
        P(px, py, S("#e88a6a"))
    _front(k, hor)


def _look(look_id: str, scene) -> "callable":
    def draw(c: Canvas, s: Scene, f: int = 0) -> None:
        k = _Ctx(look_id, c, s, f)
        scene(k)
        _readout(k)
    return draw


DRAW = {i: _look(i, fn) for i, fn in (("hills", hills), ("forest", forest), ("town", town), ("lake", lake),
                                     ("beach", beach))}
NAMES = {"hills": "Meadow hills", "forest": "Pine hollow", "town": "Lamplight lane", "lake": "Still lake",
         "beach": "Shoreline"}
# The card's own palettes (its `colors`), shown on the look's thumbnail row.
PALETTES = {
    "hills": ("#3d6640", "#4f7a4a", "#7fae5a", "#c4dc7a", "#88b4a4", "#f2e6a8", "#f6c2c8", "#e98a6a", "#fff7e6", "#5a3f3a"),
    "forest": ("#14241e", "#1f3a2c", "#2f5a3c", "#4a7a78", "#5a8a4a", "#9cc46a", "#e07a4a", "#ff9a4a", "#ffd27a", "#4a2f28"),
    "town": ("#1e1a2e", "#3a2f4a", "#7a3f3f", "#b85a4a", "#e8c890", "#6a8aa8", "#8aa86a", "#e8a46a", "#ffe3a0", "#5a5068"),
    "lake": ("#0f1e2e", "#1f3a52", "#3a6a8a", "#6aa0c0", "#b8dce8", "#f4f8f8", "#5a6a90", "#2f4a3a", "#c87a5a", "#ffd27a"),
    "beach": ("#1a2a4a", "#2a6a8a", "#4ab0c0", "#a8e4e0", "#fff4dc", "#f4d4a0", "#e88a6a", "#ff6a5a", "#3a7a4a", "#3a4a5a"),
}
