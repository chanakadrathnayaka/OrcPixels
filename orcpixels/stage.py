"""The stage: scenes of widgets composed into one 64x64 picture and rotated on the sign.

A scene is one of eight layouts with a widget (clock, to-do, weather or calendar) in each slot.
The PC draws the scene as a single picture and sends it; the sign shows that one picture until
the PC sends the next, so if the PC or the app stops the sign keeps the last scene.

Scenes live in config/stage.json (per display). While the stage is running the PC swaps to the
next scene every `dwell_s` seconds (10 to 600, default 30), redraws the current scene when the
clock minute or any widget's data changes, and stops by itself when anything else takes the sign.

Routes: GET/POST /api/stage, POST /api/stage/start?scene=N (first scene shown, default 0), POST /api/stage/stop,
GET /api/stage/preview.png?scene=N, POST /api/stage/preview.
(orcpixels/studio.py and /api/studio/* are the unrelated image converter and creator.)
"""
from __future__ import annotations

import asyncio
import io
import json
import logging
import time
from typing import Callable, Optional

from fastapi import HTTPException, Query
from fastapi.responses import Response
from PIL import Image
from pydantic import BaseModel, Field, field_validator, model_validator

from . import displays as D
from . import tinyfont as TF
from .paths import CONFIG as _CFG
from .widget_sizes import SIZES

log = logging.getLogger("orcpixels.stage")

STAGE = _CFG / "stage.json"
CANVAS = (64, 64)
MIN_DWELL_S, MAX_DWELL_S, DEFAULT_DWELL_S = 10, 600, 30
MAX_SCENES = 12
WIDGETS = ("clock", "todo", "weather", "calendar")

# layout -> the widget size and top-left corner of each slot, in the order widgets are given
LAYOUTS: dict[str, tuple[tuple[str, int, int], ...]] = {
    "full": (("full", 0, 0),),
    "two-wide": (("wide", 0, 0), ("wide", 0, 32)),
    "two-tall": (("tall", 0, 0), ("tall", 32, 0)),
    "wide-over-two-small": (("wide", 0, 0), ("small", 0, 32), ("small", 32, 32)),
    "two-small-over-wide": (("small", 0, 0), ("small", 32, 0), ("wide", 0, 32)),
    "tall-beside-two-small": (("tall", 0, 0), ("small", 32, 0), ("small", 32, 32)),
    "two-small-beside-tall": (("small", 0, 0), ("small", 0, 32), ("tall", 32, 0)),
    "four-small": (("small", 0, 0), ("small", 32, 0), ("small", 0, 32), ("small", 32, 32)),
}


class Scene(BaseModel):
    layout: str
    widgets: list[str]

    @field_validator("layout")
    @classmethod
    def _layout(cls, v: str) -> str:
        if v not in LAYOUTS:
            raise ValueError(f"layout must be one of {', '.join(LAYOUTS)}")
        return v

    @field_validator("widgets")
    @classmethod
    def _widgets(cls, v: list[str]) -> list[str]:
        for w in v:
            if w not in WIDGETS:
                raise ValueError(f"widget must be one of {', '.join(WIDGETS)}, not {w!r}")
        return v

    @model_validator(mode="after")
    def _one_widget_per_slot(self):
        want = len(LAYOUTS[self.layout])
        if len(self.widgets) != want:
            raise ValueError(f"layout {self.layout} has {want} slot{'s' if want != 1 else ''}, "
                             f"got {len(self.widgets)} widget{'s' if len(self.widgets) != 1 else ''}")
        return self


class StageConfig(BaseModel):
    scenes: list[Scene] = Field(default_factory=list, max_length=MAX_SCENES)
    dwell_s: int = Field(DEFAULT_DWELL_S, ge=MIN_DWELL_S, le=MAX_DWELL_S)


def path():
    return D.scoped(STAGE)


def load() -> StageConfig:
    try:
        return StageConfig(**json.loads(path().read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return StageConfig()


def save(cfg: StageConfig) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(cfg.model_dump(), indent=1), encoding="utf-8")
    tmp.replace(p)          # a crash mid-write must not lose the saved scenes


# ------------------------------------------------------------------ composing
def _no_data(size: tuple[int, int], label: str) -> Image.Image:
    """What a slot shows when its source has nothing yet (no weather reading yet)."""
    img = Image.new("RGB", size, (0, 0, 0))
    w, h = size
    line1 = TF.fit_text(label.upper(), w - 2)
    TF.draw_text(img, (w - TF.text_width(line1)) // 2, h // 2 - 6, line1, (150, 150, 150))
    line2 = "NO DATA"
    TF.draw_text(img, (w - TF.text_width(line2)) // 2, h // 2 + 1, line2, (90, 90, 90))
    return img


def draw_widget(name: str, size: str, data: dict) -> Image.Image:
    """One widget at one size. `data` carries what the widgets read: now (a datetime in the
    display's zone), epoch (seconds, what the calendar draws), face (clockface.FaceConfig),
    face_weather, reading (weather), weather_look and calendar_look (the saved looks; none draws classic) and todos."""
    wh = SIZES[size]
    if name == "clock":
        from . import clockface as CF
        return CF.render(data["face"], data["now"], data.get("face_weather"), size=wh)
    if name == "todo":
        from . import todo as T
        return T.render(data["todos"], data["now"], size=wh)
    if name == "weather":
        from . import weather as W
        r = data.get("reading")
        if not r:
            return _no_data(wh, "weather")
        return W.render(r, 0, size=wh, look=data.get("weather_look"), now=data["now"])
    if name == "calendar":
        from . import calendar_screen as C
        return C.render(data["epoch"], size=wh, look=data.get("calendar_look"))
    raise ValueError(f"unknown widget {name!r}")


def compose(scene: Scene, data: dict) -> Image.Image:
    """The scene as one 64x64 picture: each widget drawn at its slot's size and pasted there."""
    img = Image.new("RGB", CANVAS, (0, 0, 0))
    for (size, x, y), name in zip(LAYOUTS[scene.layout], scene.widgets):
        img.paste(draw_widget(name, size, data), (x, y))
    return img


def animated_weather(scene: Scene) -> bool:
    """Weather moves only at full size, so only a one-slot weather scene is sent as an animation."""
    return scene.layout == "full" and scene.widgets == ["weather"]


# ------------------------------------------------------------------ on the sign
class StageEngine:
    """Rotates the saved scenes on the sign. It stands down when anything else takes the sign
    (the stage's resume_hint is replaced by every other send)."""

    def __init__(self, sign, auto, live_engines, gather: Callable, clock: Callable[[], float] = time.monotonic):
        self.sign, self.auto, self.live_engines = sign, auto, live_engines
        self.gather = gather            # async () -> data dict for draw_widget
        self.clock = clock              # monotonic seconds; replaced in tests
        self.task: Optional[asyncio.Task] = None
        self.hint: Optional[dict] = None
        self.resend = False
        self.error: Optional[str] = None
        self.index = 0
        self.shown_at = 0.0
        self.shown_key: Optional[bytes] = None

    @property
    def running(self) -> bool:
        return self.task is not None and not self.task.done() and not self.taken_over()

    def taken_over(self) -> bool:
        return (self.sign.resume_hint is not self.hint or self.auto.enabled
                or any(x.enabled for x in self.live_engines()))

    async def start(self, first: int = 0) -> None:
        """Start rotating at scene `first` (0-based)."""
        cfg = load()
        if not cfg.scenes:
            raise ValueError("add a scene first")
        if not 0 <= first < len(cfg.scenes):
            raise ValueError("no such scene")
        await self.stop()
        for live in self.live_engines():
            if live.enabled:
                await live.stop()
                live.stopped_reason = "stage started"
        await self.auto.stop()
        self.index, self.shown_key = first, None
        await self._show(cfg, await self.gather(), first)      # raises to the caller if the sign is unreachable
        self.task = asyncio.create_task(self._loop())

    async def stop(self) -> None:
        t, self.task = self.task, None
        if t is not None and not t.done():
            t.cancel()
            try:
                await t
            except asyncio.CancelledError:
                pass

    async def _show(self, cfg: StageConfig, data: dict, index: int | None = None) -> None:
        """Draw and send scene `index` (default: the current one). The dwell restarts only when the
        scene changes, so a redraw of the same scene never postpones the next rotation."""
        n = len(cfg.scenes)
        idx = (self.index if index is None else index) % n
        scene = cfg.scenes[idx]
        img = compose(scene, data)
        if animated_weather(scene) and data.get("reading"):
            from . import weather as W
            await self.sign.send_gif(W.render_gif(data["reading"], data.get("weather_look"), data["now"]), img)
        else:
            await self.sign.send_image(img)
        if idx != self.index or self.shown_key is None:
            self.shown_at = self.clock()
        self.index = idx
        self.hint = {"kind": "stage", "name": "stage"}
        self.sign.resume_hint = self.hint
        self.sign.set_showing("stage", f"scene {idx + 1}: {scene.layout}")
        self.shown_key = img.tobytes()
        self.resend = False

    async def step(self) -> None:
        """One look at the world: rotate when the dwell is over, else redraw if the picture the
        current scene would now draw differs from what the sign shows."""
        cfg = load()
        n = len(cfg.scenes)
        if not n:
            return
        data = await self.gather()
        if self.taken_over():           # gather() can wait on the network; another send may have won the sign meanwhile
            return
        target = self.index % n
        if n > 1 and self.clock() - self.shown_at >= cfg.dwell_s:
            target = (target + 1) % n
        elif not self.resend and compose(cfg.scenes[target], data).tobytes() == self.shown_key:
            return
        if not self.sign.connected:
            self.resend = True              # try again as soon as the link is back
            return
        await self._show(cfg, data, target)
        self.error = None

    def wait_s(self, cfg: StageConfig, now_epoch: float) -> float:
        """Sleep until the next thing that can change the picture: the minute, the dwell, or a data poll."""
        left = cfg.dwell_s - (self.clock() - self.shown_at)
        return max(0.5, min(5.0, 60 - now_epoch % 60, left if len(cfg.scenes) > 1 else 5.0))

    async def _loop(self) -> None:
        while True:
            await asyncio.sleep(1.0 if self.resend else self.wait_s(load(), time.time()))
            if self.taken_over():
                log.info("stage: sign taken over, stopping")
                return
            try:
                await self.step()
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001
                self.error = f"{type(e).__name__}: {e}"[:200]
                log.warning("stage send failed: %s", e)
                self.resend = True


async def make_gather(app) -> dict:
    """What the widgets read right now, from the engines the other screens already keep fresh
    (their feeds fetch only when due, so calling this every few seconds costs nothing)."""
    from . import calendar_screen as C
    from . import todo as T
    from . import weather as W
    from .sources import livefeeds as LF
    face_eng, wx_eng = app.state.clockface, app.state.weather
    epoch = time.time()
    for feed in (wx_eng.feed,) + ((face_eng.feed,) if face_eng.cfg.weather else ()):
        try:
            await feed.refresh()
        except Exception as e:  # noqa: BLE001  (a widget with no data draws "no data"; the rest still draw)
            log.warning("stage: %s refresh failed: %s", type(feed).__name__, e)
    return {"now": LF.pt(epoch), "epoch": epoch, "face": face_eng.cfg,
            "face_weather": face_eng.feed.value if face_eng.cfg.weather and face_eng.feed.usable else None,
            "reading": wx_eng.reading(), "weather_look": W.load_look(),
            "calendar_look": C.load_look(), "todos": T.load()}


def install(app, sign, auto, live_engines) -> StageEngine:
    async def gather():
        return await make_gather(app)

    eng = StageEngine(sign, auto, live_engines, gather)
    app.state.stage = eng

    def state() -> dict:
        cfg = load()
        return {"scenes": [s.model_dump() for s in cfg.scenes], "dwell_s": cfg.dwell_s,
                "min_dwell_s": MIN_DWELL_S, "max_dwell_s": MAX_DWELL_S, "max_scenes": MAX_SCENES,
                "layouts": {k: [s for s, _x, _y in v] for k, v in LAYOUTS.items()},
                "widgets": list(WIDGETS), "running": eng.running, "current": eng.index if eng.running else None,
                "error": eng.error}

    def png(scene: Scene, data: dict, scale: int) -> Response:
        s = max(1, min(int(scale), 16))
        buf = io.BytesIO()
        compose(scene, data).resize((CANVAS[0] * s, CANVAS[1] * s), Image.Resampling.NEAREST).save(buf, format="PNG")
        return Response(buf.getvalue(), media_type="image/png", headers={"Cache-Control": "no-store"})

    @app.get("/api/stage")
    async def stage_get():
        return state()

    @app.post("/api/stage")
    async def stage_save(cfg: StageConfig):
        save(cfg)
        eng.resend = True               # a running stage picks the edit up within a second
        return state()

    @app.post("/api/stage/start")
    async def stage_start(scene: int = Query(0, ge=0)):
        if tuple(int(v) for v in (sign.state.width, sign.state.height)) != CANVAS:
            raise HTTPException(409, "the stage is drawn for 64x64 displays only")
        from .activity import labelled
        with labelled("stage"):
            try:
                await eng.start(scene)
            except ValueError as e:
                raise HTTPException(409, str(e))
            except HTTPException:
                raise
            except Exception as e:  # noqa: BLE001
                raise HTTPException(502, f"could not send the stage: {type(e).__name__}: {e}")
        return state()

    @app.post("/api/stage/stop")
    async def stage_stop():
        await eng.stop()
        return state()

    @app.get("/api/stage/preview.png")
    async def stage_preview(scene: int = Query(0, ge=0), scale: int = Query(4, ge=1, le=16)):
        scenes = load().scenes
        if scene >= len(scenes):
            raise HTTPException(404, "no such scene")
        return png(scenes[scene], await gather(), scale)

    @app.post("/api/stage/preview")
    async def stage_preview_draft(scene: Scene, scale: int = Query(4, ge=1, le=16)):
        return png(scene, await gather(), scale)

    return eng
