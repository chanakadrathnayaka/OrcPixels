"""Skies for the looks: colour keys by hour, stars, clouds, sun and moon, ported from the
design card scripts in tests/fixtures/looks/.

`h` throughout is the design hour: the cards put dawn at 7:00 and dusk at 18:00. `design_hour` maps
the real local time onto it so the design's dawn lands on the home's sunrise and its dusk on
sunset.
"""
from __future__ import annotations

import datetime as dt
import math
from functools import lru_cache
from typing import Optional

from .canvas import Canvas, clipped, jsround, mix, rnd

DAWN, DUSK = 7.0, 18.0
SLOT_MIN = 15           # the sky is redrawn when the quarter hour changes

KEYS = (
    (0, ("#0b1026", "#17204a", "#2a3468")), (5.5, ("#0f1430", "#28285a", "#4a3a72")),
    (7, ("#3b2f6a", "#c0688a", "#ffb98a")), (9, ("#4a8fd6", "#82c3ec", "#d4f0f6")),
    (16.5, ("#4a8fd6", "#8cc6e6", "#e8eecc")), (18, ("#3a2c6a", "#b45a88", "#ffa36c")),
    (19.6, ("#121838", "#2c2a5c", "#5a3a6c")), (24, ("#0b1026", "#17204a", "#2a3468")),
)
GREY = {"sun": 0, "cloud": 0.35, "rain": 0.5, "snow": 0.4, "storm": 0.65}

CLOUD_DAY = ("#ffffff", "#ffffff", "#d3dcea")            # base, highlight, shadow
CLOUD_NIGHT = ("#7c82a8", "#a4a9cc", "#565c85")


def is_night(h: float) -> bool:
    return h < 6.6 or h > 19.2


def sky_stops(h: float, wx: str) -> list[str]:
    a, b = KEYS[0], KEYS[1]
    for k in range(len(KEYS) - 1):
        if KEYS[k][0] <= h <= KEYS[k + 1][0]:
            a, b = KEYS[k], KEYS[k + 1]
            break
    t = (h - a[0]) / max(0.001, b[0] - a[0])
    st = [mix(c, b[1][i], t) for i, c in enumerate(a[1])]
    grey = GREY.get(wx, 0)
    gc = "#b9c2d6" if wx == "snow" else "#2e3044" if wx == "storm" else "#6d7488"
    far = mix(gc, "#10142a", 0.6) if is_night(h) else gc
    return [mix(c, far, grey) for c in st]


# ---------------------------------------------------------------- the real hour -> design hour
@lru_cache(maxsize=64)
def _sun_hours(day: dt.date, lat: float, lon: float, tzkey) -> Optional[tuple[float, float]]:
    from .. import place as PLACE
    from ..sources import livefeeds as LF
    rise, sset = LF.sun_times(day, lat, lon)
    if rise is None or sset is None:
        return None

    def hour(ts: float) -> float:
        d = PLACE.local(ts)
        return d.hour + d.minute / 60 + d.second / 3600
    return hour(rise), hour(sset)


def design_hour(now: dt.datetime) -> float:
    """The design hour (0..24) for a local time. Sunrise maps to 7.0 and sunset to 18.0, daylight
    stretching or squeezing between them and the night likewise; without a home, or where the sun
    does not rise or set, the hour is used as it is."""
    from .. import place as PLACE
    t = now.hour + now.minute / 60 + now.second / 3600
    home = PLACE.home()
    if home is None:
        return t
    # the zone name keeps a cached answer from outliving a time zone setting
    sun = _sun_hours(now.date(), round(home[0], 4), round(home[1], 4), (str(PLACE.get("timezone")),))
    if sun is None:
        return t
    rise, sset = sun
    if sset <= rise:                      # sunset past local midnight: nothing sensible to map
        return t
    if rise <= t < sset:
        return DAWN + (t - rise) / (sset - rise) * (DUSK - DAWN)
    night = 24 - sset + rise
    u = (t - sset) % 24
    return (DUSK + u / night * (24 - DUSK + DAWN)) % 24


def next_sun_event(now: dt.datetime) -> Optional[tuple[str, int, int]]:
    """The home's next sunrise or sunset after `now` as ("RISE" or "SET", hour, minute) in local
    time; None without a home or where the sun does not rise and set."""
    from .. import place as PLACE
    from ..sources import livefeeds as LF
    home = PLACE.home()
    if home is None:
        return None
    t = now.timestamp()
    events = []
    for k in (0, 1):
        rise, sset = LF.sun_times(now.date() + dt.timedelta(days=k), *home)
        if rise is None or sset is None:
            return None
        events += [(rise, "RISE"), (sset, "SET")]
    upcoming = [e for e in events if e[0] > t]
    if not upcoming:
        return None
    ts, word = min(upcoming)
    d = PLACE.local(ts)
    return word, d.hour, d.minute


def slot_start(now: dt.datetime) -> dt.datetime:
    """`now` rounded down to the quarter hour, so the sky changes in whole steps."""
    return now.replace(minute=now.minute // SLOT_MIN * SLOT_MIN, second=0, microsecond=0)


# ---------------------------------------------------------------- things in the sky
def stars(c: Canvas, x0: int, y0: int, x1: int, y1: int, f: int, n: int, cols, loop: Optional[int] = None) -> None:
    """Fixed stars, one twinkling at a time. In a loop of `loop` frames the twinkle advances seven
    steps, so frame `loop` repeats frame 0 (the card steps every 3 frames and never repeats)."""
    for i in range(n):
        x = x0 + math.floor(rnd(i + 3) * (x1 - x0))
        y = y0 + math.floor(rnd(i + 77) * (y1 - y0))
        step = math.floor(f / 3) if loop is None else math.floor(7 * f / loop)
        c.p(x, y, cols[1] if (step + i) % 7 == 0 else cols[0])


def _cloud_shape(cx: float, cy: float, w: float):
    d = ((cx - w * 0.28, cy + w * 0.02, w * 0.2), (cx - w * 0.02, cy - w * 0.12, w * 0.27),
         (cx + w * 0.27, cy + w * 0.04, w * 0.19))

    def inside(x: float, y: float) -> bool:
        if y > cy + w * 0.2:
            return False
        if cx - w * 0.44 <= x <= cx + w * 0.44 and cy <= y <= cy + w * 0.2:
            return True
        return any((x - e[0]) ** 2 + (y - e[1]) ** 2 <= e[2] * e[2] for e in d)
    return inside


def cloud(c: Canvas, cx: float, cy: float, w: float, base: str, hi: str, sh: str) -> None:
    s = _cloud_shape(cx, cy, w)
    y = math.floor(cy - w * 0.45)
    while y <= cy + w * 0.25:
        x = math.floor(cx - w * 0.5)
        while x <= cx + w * 0.5:
            if s(x, y):
                col = sh if y >= cy + w * 0.1 else base
                if not s(x, y - 1) or (not s(x - 1, y) and y < cy):
                    col = hi
                c.p(x, y, col)
            x += 1
        y += 1


def passing_cloud(c: Canvas, cx: float, cy: float, w: float, f: int, loop: int, travel: int, cols: tuple) -> None:
    """A cloud that sails `travel` pixels to the left in a loop while the next one swells up behind it
    and arrives where it started, so the drift is one way and frame `loop` is frame 0, the one cloud at
    (cx, cy). The cloud is gone at the end of the loop, so `travel` has to carry it off the canvas. A
    swelling cloud keeps its flat base on one line and starts slowly, so its top stays low until it is
    nearly there (Day arc's date is right above its way in)."""
    gone = jsround(travel * f / loop)
    for left, size in ((gone, w), (gone - travel, w * (f / loop) ** 1.5)):
        if left < travel and size >= 4:
            cloud(c, cx - left, cy + (w - size) * 0.2, size, *cols)


def puff(c: Canvas, cx: float, base: float, w: float, f: int, first: int, last: int, travel: int, cols: tuple) -> None:
    """A small fair-weather cloud that swells, sails `travel` pixels to the left and melts between
    frames `first` and `last`, and is not there in those two frames or outside them."""
    u = (f - first) / (last - first)
    size = w * math.sin(math.pi * u) if 0 < u < 1 else 0
    if size >= 4:
        cloud(c, cx - jsround(travel * u), base - size * 0.2, size, *cols)


def sun(c: Canvas, cx: float, cy: float, r: float, f: int, core: str, ring: str, ray: Optional[str],
        loop: Optional[int] = None) -> None:
    """A disc with eight rays that turn 45 degrees (one ray's step) over the loop, their lengths
    alternating. The card's loop is 16 frames; `loop` retimes it, keeping the flip count odd so
    the ray that arrives where another started has that ray's length."""
    if ray:
        for k in range(8):
            if loop is None:
                a = k * math.pi / 4 + (f % 16) / 16 * (math.pi / 4)
                long_ = 2 if (k + math.floor(f / 4)) % 2 else 3
            else:
                a = k * math.pi / 4 + f / loop * (math.pi / 4)
                long_ = 2 if (k + math.floor(3 * f / loop)) % 2 else 3
            for d in range(math.ceil(r + 2), math.ceil(r + 2 + long_)):
                c.p(cx + math.cos(a) * d, cy + math.sin(a) * d, ray)
    c.disc(cx, cy, r, ring)
    c.disc(cx, cy, r - 1.2, core)


def moon(c: Canvas, cx: float, cy: float, r: float, lit: str, dark: str, phase: float) -> None:
    """The lit part of a moon `phase` of the way round its month (0 new, 0.5 full) by terminator."""
    j = -r
    while j <= r:
        i = -r
        while i <= r:
            if i * i + j * j <= r * r + r * 0.6:
                half = math.sqrt(max(0, r * r - j * j))
                k = math.cos(phase * 2 * math.pi) * half
                on = i > k if phase < 0.5 else i < -k
                c.p(cx + i, cy + j, lit if on else dark)
            i += 1
        j += 1


def moon_phase_now(now: dt.datetime) -> float:
    """Where the moon is in its month (0 new, 0.5 full), from livefeeds.moon_phase."""
    from ..sources import livefeeds as LF
    return LF.moon_phase(now.timestamp())["age"] / LF.SYNODIC


def sky(c: Canvas, box: tuple[int, int, int, int], h: float, wx: str, f: int, *, cx: float, cy: float,
        cs: float, phase: float, with_sun: bool = True, loop: Optional[int] = None, travel: int = 0) -> None:
    """The card's sky2: a gradient with the sun or moon, a cloud or a rain, snow or storm layer.
    wx is one of sun, cloud (sun and cloud; with_sun=False drops the sun for a plain cloudy
    sky), rain, snow, storm. `loop` makes every motion repeat after that many frames; with `travel` as
    well, the cloud sky's cloud sails that many pixels a loop (passing_cloud) where it otherwise sways."""
    from .layers import rain, snow
    x0, y0, x1, y1 = box
    w = x1 - x0

    def draw() -> None:
        c.vgrad(y0, y1, sky_stops(h, wx), x0, x1)
        night = is_night(h)
        if night and wx in ("sun", "cloud"):
            stars(c, x0, y0, x1, y1 - 4, f, max(6, jsround(w * (y1 - y0) / 90)), ("#8a93c8", "#ffffff"), loop)
        if wx == "sun":
            if night:
                moon(c, cx, cy, max(3, cs * 0.18), "#fff3cf", "#3a3f6e", phase)
            else:
                sun(c, cx, cy, max(3, jsround(cs * 0.2)), f, "#fff6c8", "#ffcf5c", "#ffd98a", loop)
        if wx == "cloud":
            if with_sun:
                if night:
                    moon(c, cx + cs * 0.2, cy - cs * 0.15, max(3, cs * 0.16), "#fff3cf", "#3a3f6e", phase)
                else:
                    sun(c, cx + cs * 0.22, cy - cs * 0.18, max(3, jsround(cs * 0.17)), f, "#fff6c8",
                        "#ffcf5c", "#ffd98a", loop)
            cols = CLOUD_NIGHT if night else CLOUD_DAY
            if loop is None:
                drift = (f % 40) / 20 - 1
            elif travel:
                drift = -1                           # where the card's cloud is at frame 0
            else:                                    # out and back, so the loop closes
                drift = 2 * (1 - abs(2 * f / loop - 1)) - 1
            at = (cx - cs * 0.05 + drift, cy + cs * 0.12, cs)
            if loop is not None and travel:
                passing_cloud(c, *at, f, loop, travel, cols)
            else:
                cloud(c, *at, *cols)
        if wx in ("rain", "storm", "snow"):
            b = "#5a5d78" if wx == "storm" else "#e8ecf6" if wx == "snow" else "#a9b2c8"
            hi = "#7a7d98" if wx == "storm" else "#f0f3fa"
            sh = "#3c3e58" if wx == "storm" else "#c1c9dc" if wx == "snow" else "#7e879f"
            if night:
                b, hi, sh = mix(b, "#2a2f55", 0.35), mix(hi, "#2a2f55", 0.3), mix(sh, "#1a1f40", 0.35)
            cloud(c, x0 + w * 0.3, cy - cs * 0.05, cs * 0.8, sh, b, mix(sh, "#000000", 0.15))
            cloud(c, cx, cy + cs * 0.05, cs, b, hi, sh)
            ry = jsround(cy + cs * 0.28)
            if wx == "snow":
                snow(c, x0, ry - 2, x1, y1, f, jsround(w * 0.55), "#ffffff", loop)
            else:
                rain(c, x0, ry, x1, y1, f, jsround(w * 0.45), "#9fd0ff", "#5e8fd0", loop)
            if wx == "storm" and ((f % 24 in (3, 5)) if loop is None else (f % loop in (3, 5))):
                lx, ly = cx - 2, ry
                for dx, dy in ((0, 0), (1, 1), (1, 2), (0, 3), (-1, 4), (0, 5), (1, 6), (1, 7), (0, 8)):
                    c.p(lx + dx, ly + dy, "#fff3a0")
    clipped(c, box, draw)
