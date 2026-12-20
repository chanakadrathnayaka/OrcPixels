"""Weather screen for a 64x64 display: Environment Canada current conditions drawn as one of
four looping animations (sunny, cloudy, rain, snow) with the temperature, feels like and
place name.

Data comes from api.weather.gc.ca (collection citypageweather-realtime), the nearest city
page to the home location. Canada only: outside it the API returns no city and the screen
says so. The current-conditions block often lacks the condition text and a wind chill or
humidex; two fallbacks cover that, see parse().
"""
from __future__ import annotations

import asyncio
import io
import logging
import math
from typing import Optional

from PIL import Image, ImageDraw

from . import place as PLACE
from .live64 import U
from .livedata_screens import big_w
from .render import encode_gif
from .sources import livefeeds as LF
from .tinyfont import draw_text, text_width

log = logging.getLogger("orcpixels.weather")

SIZE = (64, 64)
CONDITIONS = ("sunny", "cloudy", "rain", "snow")
FRAMES = 16
FRAME_MS = 160          # 16 frames: a 2.6 s loop, short enough to send over Bluetooth in seconds
API = "https://api.weather.gc.ca/collections/citypageweather-realtime/items"
SEARCH_DEG = 0.3        # half-width of the box searched around home; the nearest city in it wins

# Environment Canada icon codes, used only when the condition text is blank. Codes not listed
# fall back to cloudy.
_ICON_SNOW = {7, 8, 15, 16, 17, 18, 25, 26, 27, 37, 38, 39, 40}
_ICON_RAIN = {6, 9, 11, 12, 13, 14, 19, 28, 36}
_ICON_SUN = {0, 1, 2, 30, 31, 32}

SKY = (24, 40, 72)
GREY = (170, 178, 190)
GREY_DK = (110, 118, 132)
SUN = (255, 196, 40)
SUN_RAY = (255, 150, 30)
RAIN = (90, 170, 255)
SNOW = (235, 245, 255)
TEMP = (255, 255, 255)
FEELS = (255, 176, 32)
LABEL = (150, 160, 175)


def classify(text: str, icon: Optional[int] = None) -> str:
    """One of CONDITIONS from Environment Canada's condition text, else from its icon code."""
    t = (text or "").lower()
    if t:
        if any(w in t for w in ("snow", "flurr", "blizzard", "sleet", "ice pellet", "ice crystal")):
            return "snow"
        if any(w in t for w in ("rain", "shower", "drizzle", "thunder", "storm")):
            return "rain"
        if any(w in t for w in ("cloud", "overcast", "fog", "mist", "haze", "smoke")):
            return "cloudy"
        if any(w in t for w in ("sun", "clear", "fair")):
            return "sunny"
    if icon is not None:
        if icon in _ICON_SNOW:
            return "snow"
        if icon in _ICON_RAIN:
            return "rain"
        if icon in _ICON_SUN:
            return "sunny"
    return "cloudy"


def _en(node):
    """Environment Canada wraps values as {"en": x, "fr": x}."""
    return node.get("en") if isinstance(node, dict) else node


def _val(node) -> Optional[float]:
    v = _en(node.get("value")) if isinstance(node, dict) else None
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def parse(feature: dict) -> dict:
    """The reading the screen needs from one city-page feature.

    Fallbacks: feels like is the wind chill, else the humidex, else the temperature itself;
    a blank condition (and a missing temperature) is taken from the first hourly forecast."""
    p = feature["properties"]
    cc = p.get("currentConditions") or {}
    hourly = ((p.get("hourlyForecastGroup") or {}).get("hourlyForecasts") or [{}])[0]
    temp = _val(cc.get("temperature"))
    if temp is None:
        temp = _val(hourly.get("temperature"))
    if temp is None:
        raise ValueError("Environment Canada has no temperature for this city right now")
    feels = _val(cc.get("windChill"))
    if feels is None:
        feels = _val(cc.get("humidex"))
    if feels is None:
        feels = temp
    text = _en(cc.get("condition")) or _en(hourly.get("condition")) or ""
    icon = _val(cc.get("iconCode"))
    if not text and icon is None:
        icon = _val(hourly.get("iconCode"))
    return {"temp_c": round(temp), "feels_c": round(feels), "condition": classify(text, icon),
            "text": text, "name": _en(p.get("name")) or "", "at": _en(cc.get("timestamp"))}


def nearest(features: list[dict], lat: float, lon: float) -> dict:
    def dist(f):
        x, y = f["geometry"]["coordinates"][:2]
        return (y - lat) ** 2 + ((x - lon) * math.cos(math.radians(lat))) ** 2
    return min(features, key=dist)


class EcNow(LF.Feed):
    key, title = "ec_now", "Weather (Environment Canada)"
    source = "Environment Canada api.weather.gc.ca (Canada only)"
    url = API
    poll_s = 600.0           # city pages update about hourly

    def fetch(self) -> dict:
        lat, lon = PLACE.require_home()
        d = SEARCH_DEG
        q = f"?f=json&lang=en&limit=20&bbox={lon - d:.4f},{lat - d:.4f},{lon + d:.4f},{lat + d:.4f}"
        feats = self.get_json(API + q).get("features") or []
        if not feats:
            raise ValueError("Environment Canada has no city near your home location (Canada only)")
        return parse(nearest(feats, lat, lon))


# ------------------------------------------------------------------ drawing
def _cloud(d: ImageDraw.ImageDraw, x: float, y: float, col, s: float = 1.0) -> None:
    """A puffy cloud whose bottom edge is at y; about 26*s wide."""
    def e(x0, y0, x1, y1):
        d.ellipse((x + x0 * s, y + y0 * s, x + x1 * s, y + y1 * s), fill=col)
    e(0, -7, 12, 0)
    e(7, -13, 19, 0)
    e(14, -9, 26, 0)
    d.rectangle((x + 5 * s, y - 5 * s, x + 21 * s, y), fill=col)


def _cloud_wrapped(d, x: float, y: float, col, s: float = 1.0) -> None:
    for off in (-64, 0, 64):
        _cloud(d, x + off, y, col, s)


def _scene_sunny(d, f: int) -> None:
    cx, cy = 32, 23
    r = 6 + (1 if f % 16 in (4, 5, 6, 7, 8, 9, 10, 11) else 0)
    # eight rays: turning 45 degrees over the loop returns the picture to where it began
    for k in range(8):
        a = math.radians(k * 45 + f * 45 / FRAMES)
        long_ = 13 if k % 2 == 0 else 11
        d.line((cx + math.cos(a) * (r + 3), cy + math.sin(a) * (r + 3),
                cx + math.cos(a) * long_, cy + math.sin(a) * long_), fill=SUN_RAY, width=1)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=SUN)


def _scene_cloudy(d, f: int) -> None:
    _cloud_wrapped(d, 4 + f * 64 / FRAMES, 30, GREY_DK, 0.8)
    _cloud_wrapped(d, 34 + f * 64 / FRAMES, 22, GREY, 1.0)


def _scene_rain(d, f: int) -> None:
    for i, x in enumerate(range(8, 58, 4)):
        y = (i * 7 + f * 2) % 32 + 24 - 8
        if 25 <= y <= 38:
            d.line((x, y, x - 1, y + 2), fill=RAIN)
    _cloud(d, 19, 24 + (1 if f % 16 >= 8 else 0), GREY, 1.0)


def _scene_snow(d, f: int) -> None:
    _cloud(d, 19, 22, GREY, 1.0)
    for i, x in enumerate(range(8, 58, 6)):
        y = 24 + (i * 5 + f) % 16
        sway = round(math.sin(2 * math.pi * (f / FRAMES + i / 5)))
        d.point((x + sway, y), fill=SNOW)
        if i % 2 == 0:
            d.point((x + sway + 1, y), fill=SNOW)


SCENES = {"sunny": _scene_sunny, "cloudy": _scene_cloudy, "rain": _scene_rain, "snow": _scene_snow}


def _deg(n: int) -> str:
    return f"{n}\u00b0"


def render(reading: dict, frame: int = 0) -> Image.Image:
    """One 64x64 frame: place name, the animated scene, temperature, feels like."""
    img = Image.new("RGB", SIZE, SKY)
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, 63, 63), fill=(0, 0, 0))
    d.rectangle((0, 9, 63, 41), fill=SKY)
    SCENES[reading["condition"]](d, frame % FRAMES)
    d.rectangle((0, 0, 63, 8), fill=(0, 0, 0))            # clip the scene at the label
    d.rectangle((0, 42, 63, 63), fill=(0, 0, 0))          # ... and at the readout
    name = reading.get("name") or "WEATHER"
    while text_width(name) > 62:
        name = name[:-1]
    draw_text(img, (64 - text_width(name)) // 2, 2, name.rstrip(), LABEL)
    t = _deg(reading["temp_c"]) + "C"
    U(img, (64 - big_w(t)) // 2, 41, t, TEMP)
    f = f"FEELS {_deg(reading['feels_c'])}"
    draw_text(img, (64 - text_width(f)) // 2, 58, f, FEELS)
    return img


def render_gif(reading: dict) -> bytes:
    return encode_gif([render(reading, i) for i in range(FRAMES)], FRAME_MS)


def preview_png(reading: dict, scale: int = 4, frame: int = 0) -> bytes:
    img = render(reading, frame).resize((64 * scale, 64 * scale), Image.Resampling.NEAREST)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def preview_gif(reading: dict, scale: int = 4) -> bytes:
    frames = [render(reading, i).resize((64 * scale, 64 * scale), Image.Resampling.NEAREST) for i in range(FRAMES)]
    return encode_gif(frames, FRAME_MS)


# ------------------------------------------------------------------ on the sign
class WeatherEngine:
    """Keeps the weather animation on the sign and swaps it when the reading changes. It stands
    down when anything else takes the sign (the weather's resume_hint is replaced by every
    other send)."""

    def __init__(self, sign, auto, live_engines, feed=None):
        self.sign, self.auto, self.live_engines = sign, auto, live_engines
        self.feed = feed or EcNow()
        self.task: Optional[asyncio.Task] = None
        self.hint: Optional[dict] = None
        self.resend = False
        self.error: Optional[str] = None
        self.shown: Optional[tuple] = None

    @property
    def running(self) -> bool:
        return self.task is not None and not self.task.done() and not self.taken_over()

    def reading(self) -> Optional[dict]:
        return self.feed.value if self.feed.usable else None

    async def start(self) -> None:
        await self.stop()
        if PLACE.home() is None:           # NotConfigured is what the route answers with 409
            raise PLACE.NotConfigured("Set your home location in Settings > Location to see the weather.")
        await self.feed.refresh(force=True)
        if self.reading() is None:
            raise ValueError(self.feed.error or "no weather reading yet")
        for live in self.live_engines():
            if live.enabled:
                await live.stop()
                live.stopped_reason = "weather started"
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
        r = self.reading()
        if r is None:
            raise ValueError("no weather reading")
        await self.sign.send_gif(render_gif(r), render(r))
        self.hint = {"kind": "weather", "name": r["condition"]}
        self.sign.resume_hint = self.hint
        self.sign.set_showing("weather", f"{r['name']} {r['temp_c']}C {r['condition']}")
        self.shown = (r["condition"], r["temp_c"], r["feels_c"], r["name"])
        self.resend = False

    def taken_over(self) -> bool:
        return (self.sign.resume_hint is not self.hint or self.auto.enabled
                or any(x.enabled for x in self.live_engines()))

    async def _loop(self) -> None:
        while True:
            await asyncio.sleep(1.0 if self.resend else 30.0)
            if self.taken_over():
                log.info("weather: sign taken over, stopping")
                return
            await self.feed.refresh()
            r = self.reading()
            if r is None:
                continue
            changed = (r["condition"], r["temp_c"], r["feels_c"], r["name"]) != self.shown
            if not (changed or self.resend):
                continue
            if not self.sign.connected:
                self.resend = True          # redraw as soon as the link is back
                continue
            try:
                await self._show()
                self.error = None
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001
                self.error = f"{type(e).__name__}: {e}"[:200]
                log.warning("weather send failed: %s", e)
                self.resend = True


def install(app, sign, auto, live_engines) -> WeatherEngine:
    from fastapi import HTTPException, Query
    from fastapi.responses import Response

    eng = WeatherEngine(sign, auto, live_engines)
    app.state.weather = eng

    def state() -> dict:
        return {"reading": eng.reading(), "running": eng.running, "error": eng.error or eng.feed.error,
                "location_set": PLACE.home() is not None, "source": eng.feed.source,
                "conditions": list(CONDITIONS)}

    @app.get("/api/weather")
    async def get_weather():
        await eng.feed.refresh()           # due-based, so polling the page never hammers the API
        return state()

    @app.post("/api/weather/show")
    async def show_weather():
        if tuple(int(v) for v in (sign.state.width, sign.state.height)) != SIZE:
            raise HTTPException(409, "the weather screen is drawn for 64x64 displays only")
        from .activity import labelled
        with labelled("weather"):
            try:
                await eng.start()
            except PLACE.NotConfigured as e:
                raise HTTPException(409, f"{e}")
            except ValueError as e:
                raise HTTPException(502, str(e))
            except Exception as e:  # noqa: BLE001
                raise HTTPException(502, f"could not send the weather: {type(e).__name__}: {e}")
        return state()

    @app.post("/api/weather/stop")
    async def stop_weather():
        await eng.stop()
        return state()

    @app.get("/api/weather/preview.gif")
    async def preview(condition: Optional[str] = None, scale: int = Query(4, ge=1, le=8)):
        """The looping picture for the live reading. `condition` swaps in a sample look
        (sunny, cloudy, rain, snow) with the live numbers, so each animation can be seen
        whatever the sky is doing."""
        if condition is not None and condition not in CONDITIONS:
            raise HTTPException(422, f"condition must be one of {', '.join(CONDITIONS)}")
        await eng.feed.refresh()
        r = eng.reading()
        if r is None:
            raise HTTPException(409, eng.feed.error or "no weather reading yet")
        if condition:
            r = {**r, "condition": condition}
        return Response(preview_gif(r, scale), media_type="image/gif", headers={"Cache-Control": "no-store"})

    return eng
