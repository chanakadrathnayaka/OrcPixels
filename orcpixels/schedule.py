"""Day/night brightness schedule (config key "brightness_schedule", per display).

Two levels and two local times. While the app runs, the level for the current period is
sent once when the period starts (and once at startup / after a save / when the display
connects), so a manual brightness change holds until the next boundary. With
"weekends" off, Saturday and Sunday are left alone.
"""
from __future__ import annotations

import asyncio
import logging
import re
from datetime import datetime
from typing import Optional

from fastapi import HTTPException
from pydantic import BaseModel, Field

log = logging.getLogger("orcpixels.schedule")
KEY = "brightness_schedule"
TICK_S = 20
DEFAULT = {"enabled": False, "day_level": 80, "night_level": 20,
           "day_start": "07:00", "night_start": "21:00", "weekends": True}
_HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


class ScheduleReq(BaseModel):
    enabled: bool
    day_level: int = Field(ge=0, le=100)
    night_level: int = Field(ge=0, le=100)
    day_start: str = Field(pattern=_HHMM.pattern)
    night_start: str = Field(pattern=_HHMM.pattern)
    weekends: bool = True


def normalise(raw) -> dict:
    cfg = dict(DEFAULT)
    if isinstance(raw, dict):
        cfg.update({k: raw[k] for k in DEFAULT if k in raw})
    return cfg


def _minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def due_level(cfg: dict, now: datetime) -> Optional[tuple[str, int]]:
    """-> (period, level) the sign should be at `now`, or None when the schedule is off or
    skips this day. Night may wrap midnight. The weekend rule uses the clock's own weekday,
    so Friday 23:00 is scheduled and Saturday 00:30 is not when weekends are off."""
    if not cfg.get("enabled"):
        return None
    if not cfg.get("weekends", True) and now.weekday() >= 5:
        return None
    t = now.hour * 60 + now.minute
    d, n = _minutes(cfg["day_start"]), _minutes(cfg["night_start"])
    if d == n:
        return "day", int(cfg["day_level"])
    day = (d <= t < n) if d < n else (t >= d or t < n)
    return ("day", int(cfg["day_level"])) if day else ("night", int(cfg["night_level"]))


class Scheduler:
    def __init__(self, sign, load, now=datetime.now):
        self.sign, self.load, self.now = sign, load, now
        self._applied: Optional[tuple[str, int]] = None
        self._task: Optional[asyncio.Task] = None
        self.last_error: Optional[str] = None

    def reapply(self):
        self._applied = None

    async def tick(self):
        due = due_level(normalise(self.load()), self.now())
        if due is None:
            self._applied = None
            return
        if due == self._applied or not getattr(self.sign, "connected", False):
            return
        try:
            await self.sign.brightness(due[1])
            self._applied, self.last_error = due, None
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001  (retry next tick)
            self.last_error = f"{type(e).__name__}: {e}"
            log.warning("brightness schedule: %s", self.last_error)

    async def _loop(self):
        while True:
            await self.tick()
            await asyncio.sleep(TICK_S)

    def start(self):
        if not self._task or self._task.done():
            self._task = asyncio.create_task(self._loop())

    async def stop(self):
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._task = None


def install(app, sign):
    from . import settings as S
    sched = Scheduler(sign, lambda: S.load().get(KEY))
    app.state.brightness_schedule = sched

    @app.get("/api/brightness-schedule")
    async def get_schedule():
        return normalise(S.load().get(KEY))

    @app.post("/api/brightness-schedule")
    async def set_schedule(r: ScheduleReq):
        if r.day_start == r.night_start and r.enabled:
            raise HTTPException(400, "Day and night cannot start at the same time")
        S.save({KEY: r.model_dump()})
        sched.reapply()
        await sched.tick()
        return {**normalise(S.load().get(KEY)), "error": sched.last_error}
