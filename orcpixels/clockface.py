"""Drawn clock faces for a 64x64 display: digital and analog, with a choice of colours and
frame shape and an optional weather line.

Unlike the device clock (/api/clock, drawn by the sign itself), these faces are drawn here
and sent as one picture per minute; there is no seconds hand because each send costs a BLE
transfer. Weather comes from the Live Data "Weather now" feed, so it needs the same home
location setting and adds no new service.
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
from . import settings as S
from .live64 import U2
from .sources import livefeeds as LF
from .tinyfont import draw_text, text_width

log = logging.getLogger("orcpixels.clockface")

SETTING = "clockface"
SIZE = (64, 64)
_HEX = re.compile(r"^#?[0-9a-fA-F]{6}$")


class FaceConfig(BaseModel):
    kind: Literal["digital", "analog"] = "digital"
    color: str = "#FFECBE"          # digits, hands
    accent: str = "#FFA814"         # frame, marks, date, weather
    shape: Literal["plain", "square", "rounded", "circle"] = "plain"   # frame / dial outline
    marks: Literal["none", "quarters", "hours"] = "hours"              # analog only
    format_24: bool = True
    show_date: bool = True
    weather: bool = False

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


def rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def weather_text(v: Optional[dict]) -> Optional[str]:
    """'52° CLOUDY' from a Weather now reading; None when there is no temperature."""
    if not v or v.get("temp_f") is None:
        return None
    cond = SC.SHORT[SC.cond_of(v.get("desc", ""), v.get("night"))]
    s = f"{v['temp_f']}\u00b0 {cond}"
    while text_width(s) > 60:
        s = s[:-1]
    return s.rstrip()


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


def _digital(img, cfg, now, wx, col, accent):
    h = now.hour if cfg.format_24 else (now.hour % 12 or 12)
    extras = (7 if cfg.show_date else 0) + (7 if cfg.weather and wx else 0)
    top = max(2, (64 - extras - 32) // 2 - 2)
    framed = cfg.shape != "plain"          # one pixel in from the frame on both sides
    U2(img, 0 if framed else -1, top, f"{h:2d}" if not cfg.format_24 else f"{h:02d}", col)
    U2(img, 32 if framed else 33, top, f"{now.minute:02d}", col)
    d = ImageDraw.Draw(img)
    for y in (top + 8, top + 20):
        d.rectangle((31, y, 32, y + 1), fill=accent)
    if not cfg.format_24:
        draw_text(img, 3, top + 29, "PM" if now.hour >= 12 else "AM", accent)


def _hand(d, cx, cy, angle_deg, length, col, width=1):
    a = math.radians(angle_deg - 90)
    d.line((cx, cy, cx + math.cos(a) * length, cy + math.sin(a) * length), fill=col, width=width)


def _analog(img, cfg, now, wx, col, accent, extras):
    d = ImageDraw.Draw(img)
    avail = 64 - extras - (2 if extras else 0)      # gap above the text lines
    r = min(30, (avail - 1) // 2)
    cx, cy = 31.5, (avail - 1) / 2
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
            a = math.radians(i * 30 - 90)
            inner = r - (4 if i % 3 == 0 else 2) if cfg.shape != "plain" else r * 0.8
            outer = r - 1 if cfg.shape != "plain" else r
            # square-ish dials: marks follow the same angle, which is close enough at 64 px
            d.line((cx + math.cos(a) * inner, cy + math.sin(a) * inner,
                    cx + math.cos(a) * outer, cy + math.sin(a) * outer), fill=accent)
    _hand(d, cx, cy, (now.hour % 12 + now.minute / 60) * 30, r * 0.5, col, 2)
    _hand(d, cx, cy, now.minute * 6, r * 0.78, col, 1)
    d.ellipse((cx - 1, cy - 1, cx + 1, cy + 1), fill=accent)


def render(cfg: FaceConfig, now, weather: Optional[dict] = None) -> Image.Image:
    """One 64x64 frame. `now` is a datetime in the display's zone."""
    img = Image.new("RGB", SIZE)
    col, accent = rgb(cfg.color), rgb(cfg.accent)
    wx = weather_text(weather) if cfg.weather else None
    if cfg.kind == "analog":
        extras = (7 if cfg.show_date else 0) + (7 if wx else 0)
        _analog(img, cfg, now, wx, col, accent, extras)
        _extras(img, cfg, now, wx, accent)
    else:
        _frame(ImageDraw.Draw(img), cfg.shape, accent)
        _digital(img, cfg, now, wx, col, accent)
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
        img = self.frame(cfg)
        await self.sign.send_image(img)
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
    from fastapi import HTTPException, Query
    from fastapi.responses import Response
    import io

    eng = FaceEngine(sign, auto, live_engines)
    app.state.clockface = eng

    def state() -> dict:
        from . import place as PLACE
        return {"config": eng.cfg.model_dump(), "running": eng.running and not eng.taken_over(),
                "error": eng.error, "weather_available": PLACE.home() is not None}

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

    @app.get("/api/clockface/preview.png")
    async def preview(kind: str = "digital", color: str = "#FFECBE", accent: str = "#FFA814",
                      shape: str = "plain", marks: str = "hours", format_24: bool = True,
                      show_date: bool = True, weather: bool = False, scale: int = Query(4, ge=1, le=8)):
        try:
            cfg = FaceConfig(kind=kind, color=color if color.startswith("#") else "#" + color,
                             accent=accent if accent.startswith("#") else "#" + accent, shape=shape,
                             marks=marks, format_24=format_24, show_date=show_date, weather=weather)
        except ValueError as e:
            raise HTTPException(422, str(e))
        if cfg.weather:
            await eng.feed.refresh()      # due-based, so a preview never hammers the API
        img = eng.frame(cfg).resize((64 * scale, 64 * scale), Image.Resampling.NEAREST)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return Response(buf.getvalue(), media_type="image/png", headers={"Cache-Control": "no-store"})

    return eng
