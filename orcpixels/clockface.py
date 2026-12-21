"""Drawn clock faces for a 64x64 display: digital and analog, with a choice of colours and
frame shape and an optional weather line.

Unlike the device clock (/api/clock, drawn by the sign itself), these faces are drawn here
and sent once a minute: one picture, or a short loop as a GIF that shows the same time in every
frame, for a digital face whose colon blinks and for a look that moves (Hearth's fire). There is no
seconds hand because each send costs a BLE transfer. Weather comes from the Live Data "Weather now"
feed, so it needs the same home location setting and adds no new service.
"""
from __future__ import annotations

import asyncio
import logging
import math
import re
import time
from typing import Literal, Optional

from PIL import Image, ImageDraw
from pydantic import BaseModel, field_validator, model_validator

from . import livedata_screens as SC
from . import looks as LOOKS
from . import settings as S
from .looks import scene as LOOK_SCENE
from .render import encode_gif
from .live64 import U, U2, u2w
from .livedata_screens import big_w, dimc
from .sources import livefeeds as LF
from .tinyfont import GLYPH_H, draw_text, draw_text_scaled, fit_text, text_width
from .widget_sizes import FULL, normalise

log = logging.getLogger("orcpixels.clockface")

SETTING = "clockface"
SIZE = (64, 64)
_HEX = re.compile(r"^#?[0-9a-fA-F]{6}$")


BACKGROUNDS = ("black", "night", "gradient", "grid", "rain", "dusk")
# Layouts a face kind can draw; "classic" is the original look and the default for saved settings
# written before layouts existed.
LAYOUTS = {"digital": ("classic", "stacked", "bigdate", "split"),
           "analog": ("classic", "numerals", "bigdate")}
# The digital layouts that draw a colon; stacked and split part the hours and minutes without one.
COLON_LAYOUTS = ("classic", "bigdate")


class FaceConfig(BaseModel):
    kind: Literal["digital", "analog"] = "digital"
    color: str = "#FFECBE"          # digits, hands
    accent: str = "#FFA814"         # frame, marks, date, weather
    shape: Literal["plain", "square", "rounded", "circle"] = "plain"   # frame / dial outline
    marks: Literal["none", "quarters", "hours"] = "hours"              # analog only
    format_24: bool = True
    show_date: bool = True
    weather: bool = False
    background: Literal["black", "night", "gradient", "grid", "rain", "dusk"] = "black"
    layout: Literal["classic", "stacked", "bigdate", "numerals", "split"] = "classic"
    # A look (looks.ids("clock")) draws the whole 64x64 face in place of the layout, background,
    # frame shape and colours; the 24-hour, date and weather choices still apply. Faces saved
    # before looks existed have no look and load as classic.
    look: str = LOOKS.CLASSIC

    @field_validator("look")
    @classmethod
    def _look(cls, v: str) -> str:
        if v not in LOOKS.ids("clock"):
            raise ValueError(f"look must be one of {', '.join(LOOKS.ids('clock'))}")
        return v

    @field_validator("color", "accent")
    @classmethod
    def _color(cls, v: str) -> str:
        if not _HEX.match(v):
            raise ValueError("colour must be a hex value like #FFA814")
        return "#" + v.lstrip("#").upper()

    @model_validator(mode="after")
    def _circle_is_analog_only(self):
        if self.kind == "digital" and self.shape == "circle":
            raise ValueError("a circle frame is only available for the analog face")
        return self

    @model_validator(mode="after")
    def _layout_fits_the_face(self):
        if self.layout not in LAYOUTS[self.kind]:
            raise ValueError(f"the {self.layout} layout is not available for the {self.kind} face")
        return self


def rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def weather_text(v: Optional[dict], width: int = 60) -> Optional[str]:
    """'11°C CLOUDY' from a Weather now reading, cut to `width` px; None when there is no temperature."""
    if not v or v.get("temp_c") is None:
        return None
    cond = SC.SHORT[SC.cond_of(v.get("desc", ""), v.get("night"))]
    s = f"{v['temp_c']}\u00b0C {cond}"
    return fit_text(s, width)


# The Weather now feed's conditions (livedata_screens.cond_of) as the weather screen names them.
_FEED_CONDITIONS = {"clear": "sunny", "pcloudy": "partly cloudy", "cloudy": "cloudy", "fog": "fog", "smoke": "fog",
                    "rain": "rain", "snow": "snow", "storm": "thunderstorm"}


def _look_scene(cfg: FaceConfig, now, weather: Optional[dict]) -> LOOK_SCENE.Scene:
    """The minute a look draws. The weather, when asked for and known, only tints the sky."""
    condition = "sunny"
    if cfg.weather and weather:
        condition = _FEED_CONDITIONS.get(SC.cond_of(weather.get("desc", ""), weather.get("night")), "sunny")
    return LOOK_SCENE.for_clock(now, condition, cfg.format_24, cfg.show_date)


def _render_look(cfg: FaceConfig, now, weather: Optional[dict]) -> Image.Image:
    """The face drawn by a look: the first frame of the minute, which is the whole picture for a
    still look and what the stage's clock slot shows for one that moves."""
    return LOOKS.render_scene(LOOKS.get(cfg.look, "clock"), _look_scene(cfg, now, weather), 0)


STILL_MS = 1000             # the frame time a one-picture face is previewed with
BLINK_MS = 500              # the colon is lit for this long, then dark for as long: one blink a second


def animated_looks() -> list[str]:
    """The clock looks that move, so the page previews them as a loop."""
    return [lk.id for lk in LOOKS.LOOKS.values() if lk.screen == "clock" and lk.frames > 1]


def colon_blinks(cfg: FaceConfig) -> bool:
    return cfg.look == LOOKS.CLASSIC and cfg.kind == "digital" and cfg.layout in COLON_LAYOUTS


def loop_of(cfg: FaceConfig, now, weather: Optional[dict] = None) -> tuple[list[Image.Image], int]:
    """What the 64x64 sign gets for this minute and the frame time (ms): a digital face with its colon
    lit and then dark, every frame of a look that moves, else the one picture render() draws. All
    frames show this minute's time, and the first is always render()'s picture."""
    if colon_blinks(cfg):
        return [render(cfg, now, weather), render(cfg, now, weather, colon=False)], BLINK_MS
    lk = LOOKS.get(cfg.look, "clock")
    if lk is None or lk.frames == 1:
        return [render(cfg, now, weather)], STILL_MS
    scene = _look_scene(cfg, now, weather)
    return [LOOKS.render_scene(lk, scene, i) for i in range(lk.frames)], lk.frame_ms


def _frame(d: ImageDraw.ImageDraw, shape: str, col) -> None:
    if shape == "square":
        d.rectangle((0, 0, 63, 63), outline=col)
    elif shape == "rounded":
        d.rounded_rectangle((0, 0, 63, 63), radius=8, outline=col)


def _extras(img: Image.Image, cfg: FaceConfig, now, wx: Optional[str], accent) -> int:
    """Date and weather lines at the bottom; returns the height they take."""
    lines = []
    if cfg.show_date:
        lines.append(now.strftime("%a %b %d").upper())
    if cfg.weather and wx:
        lines.append(wx)
    y = 65 - 7 * len(lines)
    for s in lines:
        draw_text(img, (64 - text_width(s)) // 2, y, s, accent)
        y += 7
    return 7 * len(lines)


def _digital(img, cfg, now, wx, col, accent, colon):
    h = now.hour if cfg.format_24 else (now.hour % 12 or 12)
    extras = (7 if cfg.show_date else 0) + (7 if cfg.weather and wx else 0)
    top = max(2, (64 - extras - 32) // 2 - 2)
    framed = cfg.shape != "plain"          # one pixel in from the frame on both sides
    U2(img, 0 if framed else -1, top, f"{h:2d}" if not cfg.format_24 else f"{h:02d}", col)
    U2(img, 32 if framed else 33, top, f"{now.minute:02d}", col)
    d = ImageDraw.Draw(img)
    if colon:
        for y in (top + 8, top + 20):
            d.rectangle((31, y, 32, y + 1), fill=accent)
    if not cfg.format_24:
        draw_text(img, 3, top + 29, "PM" if now.hour >= 12 else "AM", accent)


def _hand(d, cx, cy, angle_deg, length, col, width=1):
    a = math.radians(angle_deg - 90)
    d.line((cx, cy, cx + math.cos(a) * length, cy + math.sin(a) * length), fill=col, width=width)


def _analog(img, cfg, now, wx, col, accent, extras, small=False):
    d = ImageDraw.Draw(img)
    avail = 64 - extras - (2 if extras else 0)      # gap above the text lines
    r = min(30, (avail - 1) // 2)
    cx, cy = 31.5, (avail - 1) / 2
    if small:                                       # dial on top, the date takes the rest
        r, cy = 14, 16
    _dial(img, d, cfg, now, cx, cy, r, col, accent)


def _dial(img, d, cfg, now, cx, cy, r, col, accent):
    box = (cx - r, cy - r, cx + r, cy + r)
    if cfg.shape == "circle":
        d.ellipse(box, outline=accent)
    elif cfg.shape == "square":
        d.rectangle(box, outline=accent)
    elif cfg.shape == "rounded":
        d.rounded_rectangle(box, radius=max(3, r // 3), outline=accent)
    if cfg.marks != "none":
        step = 3 if cfg.marks == "quarters" else 1
        for i in range(0, 12, step):
            if cfg.layout == "numerals" and i % 3 == 0:
                continue                      # the numerals stand in for these marks
            a = math.radians(i * 30 - 90)
            inner = r - (4 if i % 3 == 0 else 2) if cfg.shape != "plain" else r * 0.8
            outer = r - 1 if cfg.shape != "plain" else r
            # square-ish dials: marks follow the same angle, which is close enough at 64 px
            d.line((cx + math.cos(a) * inner, cy + math.sin(a) * inner,
                    cx + math.cos(a) * outer, cy + math.sin(a) * outer), fill=accent)
    if cfg.layout == "numerals":
        _numerals(img, d, cx, cy, r, accent)
    _hand(d, cx, cy, (now.hour % 12 + now.minute / 60) * 30, r * 0.5, col, 2)
    _hand(d, cx, cy, now.minute * 6, r * 0.78, col, 1)
    d.ellipse((cx - 1, cy - 1, cx + 1, cy + 1), fill=accent)


def _lcg(seed: int):
    """Small deterministic generator so a background looks the same on every redraw."""
    while True:
        seed = (seed * 1103515245 + 12345) & 0x7FFFFFFF
        yield seed >> 8


def _lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _vertical(img, top, bottom):
    d = ImageDraw.Draw(img)
    for y in range(64):
        d.line((0, y, 63, y), fill=_lerp(top, bottom, y / 63))


# Every background stays dim (no channel above ~110) so digits and the date stay readable.
def draw_background(img: Image.Image, name: str, accent) -> None:
    d = ImageDraw.Draw(img)
    if name == "night":
        _vertical(img, (0, 2, 14), (6, 8, 30))
        g = _lcg(7)
        for i in range(30):
            x, y = next(g) % 64, next(g) % 64
            v = 40 + next(g) % 50
            d.point((x, y), fill=(v, v, min(255, v + 25)))
    elif name == "gradient":
        _vertical(img, dimc(accent, 0.30), (0, 0, 0))
    elif name == "grid":
        for k in range(0, 64, 8):
            d.line((k, 0, k, 63), fill=(20, 24, 34))
            d.line((0, k, 63, k), fill=(20, 24, 34))
    elif name == "rain":
        g = _lcg(11)
        for i in range(16):
            x, y = next(g) % 72, next(g) % 64
            d.line((x, y, x - 2, y + 6), fill=(30, 56, 100))
    elif name == "dusk":
        _vertical(img, (14, 8, 44), (84, 38, 46))


def _extras_height(cfg: FaceConfig, wx) -> int:
    return (7 if cfg.show_date else 0) + (7 if wx else 0)


def _am_pm(img, cfg, now, x, y, accent):
    if not cfg.format_24:
        draw_text(img, x, y, "PM" if now.hour >= 12 else "AM", accent)


def _hour_text(cfg, now) -> str:
    h = now.hour if cfg.format_24 else (now.hour % 12 or 12)
    return f"{h:02d}" if cfg.format_24 else f"{h:2d}"


def _stacked(img, cfg, now, wx, col, accent):
    """Hours over minutes, the largest digits the display can take."""
    top = max(1, (64 - _extras_height(cfg, wx) - 42) // 2)
    U2(img, (64 - 32) // 2, top - 8, _hour_text(cfg, now), col)
    U2(img, (64 - 32) // 2, top + 22 - 8, f"{now.minute:02d}", col)
    _am_pm(img, cfg, now, 50, top + 1, accent)
    _extras(img, cfg, now, wx, accent)


def _split(img, cfg, now, wx, col, accent):
    """Hours and minutes each on their own panel."""
    top = max(1, (64 - _extras_height(cfg, wx) - 24 - (7 if not cfg.format_24 else 0)) // 2)
    d = ImageDraw.Draw(img)
    fill = dimc(accent, 0.22)
    d.rectangle((0, top, 30, top + 23), fill=fill)
    d.rectangle((33, top, 63, top + 23), fill=fill)
    U2(img, -1, top - 6, _hour_text(cfg, now), col)
    U2(img, 32, top - 6, f"{now.minute:02d}", col)
    _am_pm(img, cfg, now, 3, top + 26, accent)
    _extras(img, cfg, now, wx, accent)


def _date_block(img, cfg, now, wx, col, accent, y):
    """The day of the month in large digits, weekday and month beneath; returns nothing."""
    day = str(now.day)
    U2(img, (64 - u2w(day)) // 2, y - 8, day, col)
    s = now.strftime("%a %b").upper()
    draw_text(img, (64 - text_width(s)) // 2, y + 21, s, accent)
    if wx:
        draw_text(img, (64 - text_width(wx)) // 2, y + 28, wx, accent)


def _bigdate_digital(img, cfg, now, wx, col, accent, colon):
    # a space is as wide as the colon in this font, so the digits hold still while it is dark
    t = f"{now.hour if cfg.format_24 else (now.hour % 12 or 12)}{':' if colon else ' '}{now.minute:02d}"
    if not cfg.format_24:
        t += "P" if now.hour >= 12 else "A"
    U(img, (64 - big_w(t)) // 2, 0, t, col)
    _date_block(img, cfg, now, wx, col, accent, 24)


def _numerals(img, d, cx, cy, r, col):
    for n, a in ((12, 0), (3, 90), (6, 180), (9, 270)):
        t = str(n)
        rad = math.radians(a - 90)
        x = cx + math.cos(rad) * (r - 5)
        y = cy + math.sin(rad) * (r - 5)
        draw_text(img, int(round(x - text_width(t) / 2)), int(round(y - 2)), t, col)


def _frame_sized(d: ImageDraw.ImageDraw, shape: str, w: int, h: int, col) -> None:
    if shape == "square":
        d.rectangle((0, 0, w - 1, h - 1), outline=col)
    elif shape == "rounded":
        d.rounded_rectangle((0, 0, w - 1, h - 1), radius=8 if min(w, h) == 64 else 5, outline=col)


def _render_sized(cfg: FaceConfig, now, weather, w: int, h: int) -> Image.Image:
    """The face at 32x32, 64x32 or 32x64. The 3x5 font carries every size, so the layout choice
    (classic, stacked, ...) is a full-size idea and is ignored here; frame, colours and
    background still apply."""
    img = Image.new("RGB", (w, h))
    col, accent = rgb(cfg.color), rgb(cfg.accent)
    inner = w - 2
    wx = weather_text(weather, inner) if cfg.weather else None
    canvas = Image.new("RGB", SIZE)
    draw_background(canvas, cfg.background, accent)
    img.paste(canvas.crop((0, 0, w, h)))
    d = ImageDraw.Draw(img)
    _frame_sized(d, cfg.shape, w, h, accent)
    date = now.strftime("%b %d").upper() if w == 32 else now.strftime("%a %b %d").upper()
    ampm = "" if cfg.format_24 else ("PM" if now.hour >= 12 else "AM")
    if cfg.kind == "analog":
        cx, cy = 15.5, (17.5 if h == 64 else 15.5)
        _dial(img, d, cfg, now, cx, cy, 15, col, accent)
        if (w, h) == (32, 32):
            return img
        lines = []
        if cfg.show_date:
            lines += [now.strftime("%a").upper(), now.strftime("%b %d").upper()]
        if ampm:
            lines.append(ampm)
        if wx:
            lines.append(wx)
        # wide: a column right of the dial; tall: lines under it
        x0, tw, y = (34, 29, (h - 7 * len(lines)) // 2) if w == 64 else (1, inner, 38)
        for t in lines:
            t = fit_text(t, tw)
            draw_text(img, x0 + (tw - text_width(t)) // 2, y, t, accent)
            y += 7
        return img
    hh = now.hour if cfg.format_24 else (now.hour % 12 or 12)
    hs = f"{hh:02d}" if cfg.format_24 else str(hh)
    ms = f"{now.minute:02d}"
    if h == 64:                                     # hours over minutes, 3x scale
        extras = []
        if cfg.show_date:
            extras += [now.strftime("%a").upper(), now.strftime("%b %d").upper()]
        if wx:
            extras.append(wx)
        total = 15 + 3 + 15 + (4 + 7 * len(extras) - 2 if extras else 0)
        top = max(1, (h - total) // 2)
        draw_text_scaled(img, (w - text_width(hs) * 3) // 2 - (4 if ampm else 0), top, hs, col, 3)
        if ampm:
            draw_text(img, w - 1 - text_width(ampm) - 2, top, ampm, accent)
        draw_text_scaled(img, (w - text_width(ms) * 3) // 2, top + 18, ms, col, 3)
        y = top + 33 + 4
        for t in extras:
            t = fit_text(t, inner)
            draw_text(img, (w - text_width(t)) // 2, y, t, accent)
            y += 7
        return img
    extras = []
    if cfg.show_date:
        extras.append(date)
    if ampm:
        both = f"{ampm} {extras[0]}" if extras else ampm
        if extras and text_width(both) <= inner:
            extras = [both]
        else:
            extras.insert(0, ampm)
    if wx:
        extras.append(wx)
    glyph_rows = 22 if w == 32 else 15
    extras = extras[:max(0, (h - 2 - glyph_rows - 3 + 2) // 7)]     # weather goes first when short of room
    if w == 32:                                      # hours over minutes at 2x; no room for a colon
        total = 22 + (3 + 7 * len(extras) - 2 if extras else 0)
        top = max(1, (h - total) // 2)
        for i, t in enumerate((hs, ms)):
            draw_text_scaled(img, (w - text_width(t) * 2) // 2, top + i * 12, t, col, 2)
    else:                                            # 64x32: 3x time
        t = f"{hs}:{ms}"
        total = 15 + (3 + 7 * len(extras) - 2 if extras else 0)
        top = max(1, (h - total) // 2)
        draw_text_scaled(img, (w - text_width(t) * 3) // 2, top, t, col, 3)
    y = top + glyph_rows + 3
    for t in extras:
        t = fit_text(t, inner)
        draw_text(img, (w - text_width(t)) // 2, y, t, accent)
        y += 7
    return img


def render(cfg: FaceConfig, now, weather: Optional[dict] = None, size=FULL, colon: bool = True) -> Image.Image:
    """One frame, 64x64 unless `size` names another widget size. `now` is a datetime in the
    display's zone. `colon` False leaves out a 64x64 digital face's colon, the dark half of its blink."""
    w, h = normalise(size)
    if (w, h) != FULL:
        return _render_sized(cfg, now, weather, w, h)
    if cfg.look != LOOKS.CLASSIC:
        return _render_look(cfg, now, weather)
    img = Image.new("RGB", SIZE)
    col, accent = rgb(cfg.color), rgb(cfg.accent)
    wx = weather_text(weather) if cfg.weather else None
    draw_background(img, cfg.background, accent)
    if cfg.kind == "analog":
        if cfg.layout == "bigdate":
            _analog(img, cfg, now, wx, col, accent, 0, small=True)
            _date_block(img, cfg, now, wx, col, accent, 31)
            return img
        extras = (7 if cfg.show_date else 0) + (7 if wx else 0)
        _analog(img, cfg, now, wx, col, accent, extras)
        _extras(img, cfg, now, wx, accent)
        return img
    _frame(ImageDraw.Draw(img), cfg.shape, accent)
    if cfg.layout == "bigdate":
        _bigdate_digital(img, cfg, now, wx, col, accent, colon)
        return img
    if cfg.layout == "stacked":
        _stacked(img, cfg, now, wx, col, accent)
    elif cfg.layout == "split":
        _split(img, cfg, now, wx, col, accent)
    else:
        _digital(img, cfg, now, wx, col, accent, colon)
        _extras(img, cfg, now, wx, accent)
    return img


def load_config() -> FaceConfig:
    try:
        return FaceConfig(**(S.load().get(SETTING) or {}))
    except Exception:  # noqa: BLE001  (a hand-edited bad value falls back to the defaults)
        return FaceConfig()


class FaceEngine:
    """Keeps one face on the sign: redraws at the start of every minute. It stands down when
    anything else takes the sign (the face's resume_hint is replaced by every other send)."""

    def __init__(self, sign, auto, live_engines, weather_feed=None):
        self.sign, self.auto, self.live_engines = sign, auto, live_engines
        self.feed = weather_feed or LF.NwsNow()
        self.cfg = load_config()
        self.task: Optional[asyncio.Task] = None
        self.hint: Optional[dict] = None
        self.resend = False
        self.error: Optional[str] = None

    @property
    def running(self) -> bool:
        return self.task is not None and not self.task.done()

    def frame(self, cfg: Optional[FaceConfig] = None, now=None) -> Image.Image:
        now = now or LF.pt(time.time())
        return render(cfg or self.cfg, now, self.feed.value if self.feed.usable else None)

    def loop(self, cfg: Optional[FaceConfig] = None, now=None) -> tuple[list[Image.Image], int]:
        now = now or LF.pt(time.time())
        return loop_of(cfg or self.cfg, now, self.feed.value if self.feed.usable else None)

    async def start(self, cfg: FaceConfig) -> None:
        await self.stop()
        for live in self.live_engines():
            if live.enabled:
                await live.stop()
                live.stopped_reason = "clock face started"
        await self.auto.stop()
        self.cfg = cfg
        S.save({SETTING: cfg.model_dump()})
        await self._show()                 # raises to the caller if the sign is unreachable
        self.task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        t, self.task = self.task, None
        if t is not None and not t.done():
            t.cancel()
            try:
                await t
            except asyncio.CancelledError:
                pass

    async def _show(self) -> None:
        cfg = self.cfg
        if cfg.weather:
            await self.feed.refresh()
        frames, ms = self.loop(cfg)
        if len(frames) > 1:
            await self.sign.send_gif(encode_gif(frames, ms), frames[0])
        else:
            await self.sign.send_image(frames[0])
        self.hint = {"kind": "face", "name": f"{cfg.kind} face"}
        self.sign.resume_hint = self.hint
        self.sign.set_showing("face", f"{cfg.kind} clock face")
        self.resend = False

    def taken_over(self) -> bool:
        return (self.sign.resume_hint is not self.hint or self.auto.enabled
                or any(x.enabled for x in self.live_engines()))

    async def _loop(self) -> None:
        last_min = None
        while True:
            now = time.time()
            await asyncio.sleep(max(1.0, 60 - now % 60) if not self.resend else 1.0)
            if self.taken_over():
                log.info("clock face: sign taken over, stopping")
                return
            cur = LF.pt(time.time()).strftime("%H%M")
            if cur == last_min and not self.resend:
                continue
            if not self.sign.connected:
                self.resend = True          # redraw as soon as the link is back
                continue
            try:
                await self._show()
                last_min, self.error = cur, None
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001
                self.error = f"{type(e).__name__}: {e}"[:200]
                log.warning("clock face send failed: %s", e)
                self.resend = True


def install(app, sign, auto, live_engines) -> FaceEngine:
    from fastapi import Depends, HTTPException, Query
    from fastapi.responses import Response
    import io

    eng = FaceEngine(sign, auto, live_engines)
    app.state.clockface = eng

    def state() -> dict:
        from . import place as PLACE
        return {"config": eng.cfg.model_dump(), "running": eng.running and not eng.taken_over(),
                "error": eng.error, "weather_available": PLACE.home() is not None,
                "looks": LOOKS.listing("clock"), "animated_looks": animated_looks(),
                "blinking_layouts": list(COLON_LAYOUTS)}

    @app.get("/api/clockface")
    async def get_face():
        return state()

    @app.post("/api/clockface")
    async def show_face(cfg: FaceConfig):
        if tuple(int(v) for v in (sign.state.width, sign.state.height)) != SIZE:
            raise HTTPException(409, "clock faces need a 64x64 display")
        from .activity import labelled
        with labelled(f"clock face ({cfg.kind})"):
            try:
                await eng.start(cfg)
            except HTTPException:
                raise
            except Exception as e:  # noqa: BLE001
                raise HTTPException(502, f"could not send the clock face: {e}")
        return state()

    @app.post("/api/clockface/stop")
    async def stop_face():
        await eng.stop()
        return state()

    async def preview_config(kind: str = "digital", color: str = "#FFECBE", accent: str = "#FFA814",
                             shape: str = "plain", marks: str = "hours", format_24: bool = True,
                             show_date: bool = True, weather: bool = False,
                             background: str = "black", layout: str = "classic",
                             look: str = LOOKS.CLASSIC) -> FaceConfig:
        try:
            cfg = FaceConfig(kind=kind, color=color if color.startswith("#") else "#" + color,
                             accent=accent if accent.startswith("#") else "#" + accent, shape=shape,
                             marks=marks, format_24=format_24, show_date=show_date, weather=weather,
                             background=background, layout=layout, look=look)
        except ValueError as e:
            raise HTTPException(422, str(e))
        if cfg.weather:
            await eng.feed.refresh()      # due-based, so a preview never hammers the API
        return cfg

    def scaled(img: Image.Image, scale: int) -> Image.Image:
        return img.resize((64 * scale, 64 * scale), Image.Resampling.NEAREST)

    @app.get("/api/clockface/preview.png")
    async def preview(cfg: FaceConfig = Depends(preview_config), scale: int = Query(4, ge=1, le=8)):
        """The face's first frame: the whole face for a still one."""
        buf = io.BytesIO()
        scaled(eng.frame(cfg), scale).save(buf, format="PNG")
        return Response(buf.getvalue(), media_type="image/png", headers={"Cache-Control": "no-store"})

    @app.get("/api/clockface/preview.gif")
    async def preview_loop(cfg: FaceConfig = Depends(preview_config), scale: int = Query(4, ge=1, le=8)):
        """The face as the sign gets it this minute: the blinking colon's or a moving look's loop, else
        one frame."""
        frames, ms = eng.loop(cfg)
        return Response(encode_gif([scaled(f, scale) for f in frames], ms), media_type="image/gif",
                        headers={"Cache-Control": "no-store"})

    return eng
