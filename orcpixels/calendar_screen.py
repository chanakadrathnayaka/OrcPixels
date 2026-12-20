"""Calendar screen: a plain calendar of days. The current month as a grid with today boxed.

It reads no calendar account, link or file and shows no appointments or events; it only needs the
date, in the home time zone, so the picture changes once a day.
"""
from __future__ import annotations

import asyncio
import calendar as _cal
import datetime as dt
import io
import logging
import time
from typing import Optional

from PIL import Image, ImageDraw

from . import place as PLACE
from .tinyfont import draw_text, text_width
from .widget_sizes import FULL, normalise

log = logging.getLogger("orcpixels.calendar")

SIZE = (64, 64)

BLACK = (0, 0, 0)
HEAD = (255, 255, 255)
WDAY = (120, 130, 150)
DAY = (190, 196, 208)
DAY_OFF = (120, 126, 140)
TODAY = (255, 176, 32)      # box round today

COL_W, ROW_H = 9, 8
GRID_X, GRID_Y = 0, 16
PITCH_X = 4                  # the 32-px month grid: a 3-px block per day, one pixel between


def _first_col(today: dt.date) -> int:
    return (dt.date(today.year, today.month, 1).weekday() + 1) % 7      # Sunday = 0


def _mini_grid(img: Image.Image, today: dt.date, x0: int, y0: int, pitch_y: int) -> None:
    """The month as small blocks (no digits fit 32 px): today orange."""
    px = img.load()
    first_col = _first_col(today)
    for day in range(1, _cal.monthrange(today.year, today.month)[1] + 1):
        row, col = divmod(first_col + day - 1, 7)
        colour = TODAY if day == today.day else DAY_OFF if col in (0, 6) else DAY
        for dx in range(3):
            for dy in range(pitch_y - 1):
                px[x0 + col * PITCH_X + dx, y0 + row * pitch_y + dy] = colour


def _weekday_row(img: Image.Image, x0: int, y: int) -> None:
    for c, ch in enumerate("SMTWTFS"):
        draw_text(img, x0 + c * PITCH_X, y, ch, WDAY)


def _render_sized(now: float, w: int, h: int) -> Image.Image:
    img = Image.new("RGB", (w, h), BLACK)
    today = PLACE.local(now).date()
    head = today.strftime("%b %Y").upper()
    if (w, h) == (32, 32):
        draw_text(img, (w - text_width(head)) // 2, 2, head, HEAD)
        _mini_grid(img, today, 2, 9, 3)
    elif (w, h) == (64, 32):
        draw_text(img, (w - text_width(head)) // 2, 1, head, HEAD)
        _weekday_row(img, (w - 27) // 2, 8)
        _mini_grid(img, today, (w - 27) // 2, 14, 3)
    else:                                             # 32x64
        draw_text(img, (w - text_width(head)) // 2, 2, head, HEAD)
        _weekday_row(img, 2, 10)
        _mini_grid(img, today, 2, 17, 6)
    return img


def render(now: float, size=FULL) -> Image.Image:
    """The frame: month and year, weekday letters and the grid (Sunday first, today boxed)."""
    w, h = normalise(size)
    if (w, h) != FULL:
        return _render_sized(now, w, h)
    img = Image.new("RGB", SIZE, BLACK)
    d = ImageDraw.Draw(img)
    today = PLACE.local(now).date()
    head = f"{_cal.month_name[today.month]} {today.year}".upper()
    draw_text(img, (64 - text_width(head)) // 2, 2, head, HEAD)
    for c, ch in enumerate("SMTWTFS"):
        draw_text(img, GRID_X + c * COL_W + 3, 9, ch, WDAY)
    first_col = _first_col(today)
    for day in range(1, _cal.monthrange(today.year, today.month)[1] + 1):
        row, col = divmod(first_col + day - 1, 7)
        x0, y = GRID_X + col * COL_W, GRID_Y + row * ROW_H
        s = str(day)
        colour = DAY_OFF if col in (0, 6) else DAY
        draw_text(img, x0 + (1 if len(s) == 2 else 3), y, s, HEAD if day == today.day else colour)
        if day == today.day:
            d.rectangle((x0, y - 1, x0 + 8, y + 5), outline=TODAY)
    return img


def preview_png(now: float, scale: int = 4) -> bytes:
    img = render(now).resize((64 * scale, 64 * scale), Image.Resampling.NEAREST)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _shown_key(now: float) -> dt.date:
    """What the frame depends on: when the date changes the sign needs a new picture."""
    return PLACE.local(now).date()


# ------------------------------------------------------------------ on the sign
class CalendarEngine:
    """Keeps the calendar picture on the sign, redrawn when the date changes.
    It stands down when anything else takes the sign."""

    def __init__(self, sign, auto, live_engines):
        self.sign, self.auto, self.live_engines = sign, auto, live_engines
        self.task: Optional[asyncio.Task] = None
        self.hint: Optional[dict] = None
        self.resend = False
        self.error: Optional[str] = None
        self.shown: Optional[dt.date] = None

    @property
    def running(self) -> bool:
        return self.task is not None and not self.task.done() and not self.taken_over()

    async def start(self) -> None:
        await self.stop()
        for live in self.live_engines():
            if live.enabled:
                await live.stop()
                live.stopped_reason = "calendar started"
        await self.auto.stop()
        await self._show()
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
        now = time.time()
        await self.sign.send_image(render(now))
        self.hint = {"kind": "calendar", "name": "calendar"}
        self.sign.resume_hint = self.hint
        self.sign.set_showing("calendar", "calendar")
        self.shown = _shown_key(now)
        self.resend = False

    def taken_over(self) -> bool:
        return (self.sign.resume_hint is not self.hint or self.auto.enabled
                or any(x.enabled for x in self.live_engines()))

    async def _loop(self) -> None:
        while True:
            await asyncio.sleep(1.0 if self.resend else 30.0)
            if self.taken_over():
                log.info("calendar: sign taken over, stopping")
                return
            if not (self.resend or _shown_key(time.time()) != self.shown):
                continue
            if not self.sign.connected:
                self.resend = True               # redraw as soon as the link is back
                continue
            try:
                await self._show()
                self.error = None
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001
                self.error = f"{type(e).__name__}: {e}"[:200]
                log.warning("calendar send failed: %s", e)
                self.resend = True


def install(app, sign, auto, live_engines) -> CalendarEngine:
    from fastapi import HTTPException, Query
    from fastapi.responses import Response
    eng = CalendarEngine(sign, auto, live_engines)
    app.state.calendar = eng

    def state() -> dict:
        return {"running": eng.running, "error": eng.error}

    @app.get("/api/calendar")
    async def get_calendar():
        return state()

    @app.post("/api/calendar/show")
    async def show_calendar():
        if tuple(int(v) for v in (sign.state.width, sign.state.height)) != SIZE:
            raise HTTPException(409, "the calendar screen is drawn for 64x64 displays only")
        from .activity import labelled
        with labelled("calendar"):
            try:
                await eng.start()
            except Exception as e:  # noqa: BLE001
                raise HTTPException(502, f"could not send the calendar: {type(e).__name__}: {e}")
        return state()

    @app.post("/api/calendar/stop")
    async def stop_calendar():
        await eng.stop()
        return state()

    @app.get("/api/calendar/preview.png")
    async def preview(scale: int = Query(4, ge=1, le=8)):
        return Response(preview_png(time.time(), scale), media_type="image/png",
                        headers={"Cache-Control": "no-store"})

    return eng
