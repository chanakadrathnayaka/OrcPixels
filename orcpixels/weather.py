"""Weather screen for a 64x64 display: Environment Canada current conditions drawn as one of
eight looping animations (sunny, clear night, partly cloudy, cloudy, fog, rain, thunderstorm, snow) with the temperature, feels like and
place name.

Data comes from api.weather.gc.ca (collection citypageweather-realtime), the nearest city
page to the home location. Canada only: outside it the API returns no city and the screen
says so. The current-conditions block often lacks the condition text and a wind chill or
humidex; two fallbacks cover that, see parse().
"""
from __future__ import annotations

import asyncio
import datetime as dt
import io
import logging
import math
import time
from typing import Optional

from PIL import Image, ImageDraw
from pydantic import BaseModel

from . import looks as LOOKS
from . import place as PLACE
from . import settings as S
from .live64 import U
from .livedata_screens import big_w
from .render import encode_gif
from .looks import scene as LOOK_SCENE
from .sources import livefeeds as LF
from .tinyfont import draw_text, draw_text_scaled, fit_text, text_width
from .widget_sizes import FULL, normalise

log = logging.getLogger("orcpixels.weather")

SIZE = (64, 64)
# The names are shown as-is on the page's look buttons (which has no label for the newer ones),
# so they are written the way they should read.
CONDITIONS = ("sunny", "cloudy", "rain", "snow", "clear night", "partly cloudy", "thunderstorm", "fog")
FRAMES = 16
FRAME_MS = 160          # 16 frames: a 2.6 s loop, short enough to send over Bluetooth in seconds
API = "https://api.weather.gc.ca/collections/citypageweather-realtime/items"
SEARCH_DEG = 0.3        # half-width of the box searched around home; the nearest city in it wins

# Environment Canada icon codes, used only when the condition text is blank. Codes not listed
# fall back to cloudy. Night icons are 30 and up; 30 and 31 are the clear ones.
_ICON_THUNDER = {19, 39, 46, 47}
_ICON_SNOW = {7, 8, 15, 16, 17, 18, 25, 26, 27, 37, 38, 40}
_ICON_RAIN = {6, 9, 11, 12, 13, 14, 28, 36}
_ICON_FOG = {23, 24, 44}
_ICON_PARTLY = {2, 3, 22, 33, 34, 35}
_ICON_NIGHT = {30, 31}
_ICON_SUN = {0, 1}

SKY = (24, 40, 72)
SKY_NIGHT = (8, 12, 36)
SKY_STORM = (26, 30, 48)
SKY_FLASH = (70, 76, 110)
SKY_FOG = (52, 62, 80)
MOON = (240, 236, 200)
STAR = (255, 255, 255)
STAR_DIM = (110, 120, 160)
STORM_CLOUD = (78, 84, 100)
BOLT = (255, 230, 60)
FOG = (150, 160, 172)
FOG_DK = (96, 106, 120)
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
    """One of CONDITIONS from Environment Canada's condition text, else from its icon code.

    Order matters: a thunderstorm beats the rain in it, snow beats rain in "rain or snow", and
    "a mix of sun and cloud" is partly cloudy, not sunny. Environment Canada says "Clear" only
    at night (by day it says "Sunny"), so clear means the night look."""
    t = (text or "").lower()
    if t:
        if any(w in t for w in ("thunder", "lightning")):
            return "thunderstorm"
        if any(w in t for w in ("snow", "flurr", "blizzard", "sleet", "ice pellet", "ice crystal")):
            return "snow"
        if any(w in t for w in ("rain", "shower", "drizzle", "storm")):
            return "rain"
        if any(w in t for w in ("fog", "mist", "haze", "smoke")):
            return "fog"
        if any(w in t for w in ("partly", "mix of", "periods", "few clouds", "scattered")):
            return "partly cloudy"
        if any(w in t for w in ("cloud", "overcast")):
            return "cloudy"
        if "clear" in t:
            return "clear night"
        if any(w in t for w in ("sun", "fair")):
            return "sunny"
    if icon is not None:
        for codes, look in ((_ICON_THUNDER, "thunderstorm"), (_ICON_SNOW, "snow"), (_ICON_RAIN, "rain"),
                            (_ICON_FOG, "fog"), (_ICON_PARTLY, "partly cloudy"),
                            (_ICON_NIGHT, "clear night"), (_ICON_SUN, "sunny")):
            if icon in codes:
                return look
    return "cloudy"


def _en(node):
    """Environment Canada wraps values as {"en": x, "fr": x}."""
    return node.get("en") if isinstance(node, dict) else node


def _val(node) -> Optional[float]:
    v = _en(node.get("value")) if isinstance(node, dict) else None
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _stamp(node) -> Optional[dt.datetime]:
    v = _en(node)
    try:
        return dt.datetime.fromisoformat(v.replace("Z", "+00:00")) if isinstance(v, str) else None
    except ValueError:
        return None


def _high_low(p: dict) -> tuple[Optional[int], Optional[int]]:
    """Today's high and tonight's low: the first high and the first low among the forecast's first
    three periods (an evening page has no "Today", so its high is tomorrow's)."""
    high = low = None
    for fc in ((p.get("forecastGroup") or {}).get("forecasts") or [])[:3]:
        for t in (fc.get("temperatures") or {}).get("temperature") or []:
            v, cls = _val(t), _en(t.get("class")) if isinstance(t, dict) else None
            if v is None:
                continue
            if cls == "high" and high is None:
                high = round(v)
            elif cls == "low" and low is None:
                low = round(v)
    return high, low


def _next_hours(p: dict, at: Optional[dt.datetime], n: int = 4) -> Optional[list[dict]]:
    """The next `n` hourly forecasts as {temp_c, condition} (a missing temperature or condition is
    None), or None when the page has fewer than `n` hours after the current reading."""
    rows = (p.get("hourlyForecastGroup") or {}).get("hourlyForecasts") or []
    if at is not None:
        rows = [h for h in rows if (_stamp(h.get("timestamp")) or at) > at]
    out = []
    for h in rows[:n]:
        temp = _val(h.get("temperature"))
        text = _en(h.get("condition")) or ""
        icon = _val(h.get("iconCode"))
        out.append({"temp_c": None if temp is None else round(temp),
                    "condition": classify(text, icon) if text or icon is not None else None})
    return out if len(out) == n else None


def parse(feature: dict) -> dict:
    """The reading the screen needs from one city-page feature.

    Fallbacks: feels like is the wind chill, else the humidex, else the temperature itself;
    a blank condition (and a missing temperature) is taken from the first hourly forecast.
    The looks also read high_c and low_c (today's high, tonight's low) and hourly (the next four
    hours); each is None when the page does not have it."""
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
    high, low = _high_low(p)
    return {"temp_c": round(temp), "feels_c": round(feels), "condition": classify(text, icon),
            "text": text, "name": _en(p.get("name")) or "", "at": _en(cc.get("timestamp")),
            "high_c": high, "low_c": low, "hourly": _next_hours(p, _stamp(cc.get("timestamp")))}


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


def _scene_sunny(d, f: int, cx: int = 32, cy: int = 23) -> None:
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


def _scene_rain(d, f: int, cloud=GREY) -> None:
    for i, x in enumerate(range(8, 58, 4)):
        y = (i * 7 + f * 2) % 32 + 24 - 8
        if 25 <= y <= 38:
            d.line((x, y, x - 1, y + 2), fill=RAIN)
    _cloud(d, 19, 24 + (1 if f % 16 >= 8 else 0), cloud, 1.0)


def _scene_snow(d, f: int) -> None:
    _cloud(d, 19, 22, GREY, 1.0)
    for i, x in enumerate(range(8, 58, 6)):
        y = 24 + (i * 5 + f) % 16
        sway = round(math.sin(2 * math.pi * (f / FRAMES + i / 5)))
        d.point((x + sway, y), fill=SNOW)
        if i % 2 == 0:
            d.point((x + sway + 1, y), fill=SNOW)


_STARS = ((6, 13), (15, 30), (22, 12), (47, 15), (55, 28), (40, 36), (9, 38), (58, 11))


def _scene_clear_night(d, f: int) -> None:
    for i, (x, y) in enumerate(_STARS):
        d.point((x, y), fill=STAR if (f + i * 3) % 16 < 5 else STAR_DIM)
    cx, cy = 34, 24
    d.ellipse((cx - 8, cy - 8, cx + 8, cy + 8), fill=MOON)
    d.ellipse((cx - 3, cy - 10, cx + 12, cy + 5), fill=SKY_NIGHT)       # the bite that makes the crescent


def _scene_partly_cloudy(d, f: int) -> None:
    _scene_sunny(d, f, 22, 23)
    _cloud_wrapped(d, f * 64 / FRAMES, 37, GREY, 0.9)


def _scene_fog(d, f: int) -> None:
    for i in range(6):
        y = 12 + i * 5
        shift = f * 4 * (1 if i % 2 else -1) + i * 19
        col = FOG if i % 2 else FOG_DK
        for off in (-64, 0, 64):
            x = shift % 64 + off
            d.rectangle((x, y, x + 33, y + 1), fill=col)


def _scene_thunderstorm(d, f: int) -> None:
    _scene_rain(d, f, STORM_CLOUD)
    if f % 8 in (3, 4):
        d.polygon([(34, 26), (28, 34), (32, 34), (29, 41), (38, 31), (34, 31)], fill=BOLT)


SCENES = {"sunny": _scene_sunny, "cloudy": _scene_cloudy, "rain": _scene_rain, "snow": _scene_snow,
          "clear night": _scene_clear_night, "partly cloudy": _scene_partly_cloudy,
          "fog": _scene_fog, "thunderstorm": _scene_thunderstorm}


def _sky(condition: str, f: int):
    if condition == "clear night":
        return SKY_NIGHT
    if condition == "thunderstorm":
        return SKY_FLASH if f % 8 == 3 else SKY_STORM
    if condition == "fog":
        return SKY_FOG
    return SKY


def _deg(n: int) -> str:
    return f"{n}\u00b0"


# Smaller widgets show one still picture: this frame of each condition's loop (a thunderstorm's
# bolt is only lit on frames 3 and 4 of every 8).
STILL_FRAME = {"thunderstorm": 4}
SMALL_SLICE_TOP = {"thunderstorm": 19}      # the 32x32 widget's 20 px slice; the bolt hangs below the sun's band


def _scene_canvas(condition: str) -> Image.Image:
    """The full-size scene (sky and weather, no text) from the still frame, for cropping."""
    f = STILL_FRAME.get(condition, 0)
    img = Image.new("RGB", SIZE, (0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 9, 63, 41), fill=_sky(condition, f))
    SCENES[condition](d, f)
    d.rectangle((0, 0, 63, 8), fill=(0, 0, 0))
    d.rectangle((0, 42, 63, 63), fill=(0, 0, 0))
    return img


def _centered(img: Image.Image, x: int, y: int, w: int, text: str, col, scale: int = 1) -> None:
    text = fit_text(text, w, scale)
    draw_text_scaled(img, x + (w - text_width(text) * scale) // 2, y, text, col, scale)


def _temp_text(reading: dict) -> str:
    return _deg(reading["temp_c"]) + "C"


def _render_sized(reading: dict, w: int, h: int) -> Image.Image:
    """32x32, 64x32 or 32x64: a still crop of the scene with the temperature in the 3x5 font,
    doubled where it fits."""
    img = Image.new("RGB", (w, h), (0, 0, 0))
    canvas = _scene_canvas(reading["condition"])
    t, feels = _temp_text(reading), f"FEELS {_deg(reading['feels_c'])}"
    name = (reading.get("name") or "WEATHER")
    if (w, h) == (32, 32):                            # temperature over a 20 px slice of the scene
        sc = 2 if text_width(t) * 2 <= 30 else 1
        _centered(img, 1, 1, 30, t, TEMP, sc)
        top = SMALL_SLICE_TOP.get(reading["condition"], 13)
        img.paste(canvas.crop((16, top, 48, top + 20)), (0, 12))
    elif (w, h) == (64, 32):                          # scene left, readout right
        img.paste(canvas.crop((16, 9, 48, 41)), (0, 0))
        _centered(img, 33, 2, 30, name, LABEL)
        _centered(img, 33, 11, 30, t, TEMP, 2 if text_width(t) * 2 <= 30 else 1)
        _centered(img, 33, 25, 30, feels, FEELS)
    else:                                             # 32x64: name, scene, readout
        _centered(img, 1, 2, 30, name, LABEL)
        img.paste(canvas.crop((16, 9, 48, 41)), (0, 9))
        _centered(img, 1, 44, 30, t, TEMP, 2 if text_width(t) * 2 <= 30 else 1)
        _centered(img, 1, 57, 30, feels, FEELS)
    return img


SETTING = "weather"      # saved as {"weather": {"look": <id>}}; no setting means classic


class LookBody(BaseModel):
    look: str


def load_look() -> str:
    """The saved look for the weather screen; "classic" when none is saved or it is no longer one."""
    saved = S.load().get(SETTING)
    look = saved.get("look") if isinstance(saved, dict) else None
    return look if look in LOOKS.ids("weather") else LOOKS.CLASSIC


def save_look(look: str) -> None:
    saved = S.load().get(SETTING)
    S.save({SETTING: {**(saved if isinstance(saved, dict) else {}), "look": look}})


def _look_frames(reading: dict, look: Optional[str], now) -> Optional[tuple]:
    """(look, scene) when `look` names a weather look, else None (classic)."""
    lk = LOOKS.get(look, "weather") if look else None
    if lk is None:
        return None
    return lk, LOOK_SCENE.for_reading(reading, now or LF.pt(time.time()))


def render(reading: dict, frame: int = 0, size=FULL, look: Optional[str] = None, now=None) -> Image.Image:
    """One frame, 64x64 unless `size` names another widget size (those are still pictures, so
    `frame` only moves the full-size one). `look` (a weather look id from looks.ids) draws that look
    at 64x64 in place of the classic drawing, its sky for local time `now` (default: now); None,
    "classic" and every other size draw as they always did."""
    w, h = normalise(size)
    if (w, h) != FULL:
        return _render_sized(reading, w, h)
    lf = _look_frames(reading, look, now)
    if lf is not None:
        return LOOKS.render_scene(lf[0], lf[1], frame % lf[0].frames)
    img = Image.new("RGB", SIZE, (0, 0, 0))
    d = ImageDraw.Draw(img)
    f = frame % FRAMES
    d.rectangle((0, 9, 63, 41), fill=_sky(reading["condition"], f))
    SCENES[reading["condition"]](d, f)
    d.rectangle((0, 0, 63, 8), fill=(0, 0, 0))            # clip the scene at the label
    d.rectangle((0, 42, 63, 63), fill=(0, 0, 0))          # ... and at the readout
    name = reading.get("name") or "WEATHER"
    while text_width(name) > 62:
        name = name[:-1]
    draw_text(img, (64 - text_width(name)) // 2, 2, name.rstrip(), LABEL)
    t = _deg(reading["temp_c"]) + "C"
    U(img, (64 - big_w(t)) // 2, 41, t, TEMP)
    feels = f"FEELS {_deg(reading['feels_c'])}"
    draw_text(img, (64 - text_width(feels)) // 2, 58, feels, FEELS)
    return img


def loop_of(reading: dict, look: Optional[str] = None, now=None) -> tuple[list[Image.Image], int]:
    """Every frame of the loop and its frame time (ms): the look's, else the classic loop."""
    lf = _look_frames(reading, look, now)
    if lf is None:
        return [render(reading, i) for i in range(FRAMES)], FRAME_MS
    lk, scene = lf
    return [LOOKS.render_scene(lk, scene, i) for i in range(lk.frames)], lk.frame_ms


def render_gif(reading: dict, look: Optional[str] = None, now=None) -> bytes:
    frames, ms = loop_of(reading, look, now)
    return encode_gif(frames, ms)


def _scaled(img: Image.Image, scale: int) -> Image.Image:
    return img.resize((64 * scale, 64 * scale), Image.Resampling.NEAREST)


def preview_png(reading: dict, scale: int = 4, frame: int = 0, look: Optional[str] = None, now=None) -> bytes:
    buf = io.BytesIO()
    _scaled(render(reading, frame, look=look, now=now), scale).save(buf, format="PNG")
    return buf.getvalue()


def preview_gif(reading: dict, scale: int = 4, look: Optional[str] = None, now=None) -> bytes:
    frames, ms = loop_of(reading, look, now)
    return encode_gif([_scaled(f, scale) for f in frames], ms)


# ------------------------------------------------------------------ on the sign
def shown_key(reading: dict, look: str, now) -> tuple:
    """What the picture on the sign depends on. Classic redraws when the reading's four shown
    values change; a look also depends on the high, low and hours ahead and on the sky, which it
    takes at the quarter hour, so it redraws when that slot changes (never every minute: each send
    is a Bluetooth transfer)."""
    base = (reading["condition"], reading["temp_c"], reading["feels_c"], reading["name"])
    if look == LOOKS.CLASSIC:
        return base
    slot = LOOK_SCENE.slot_start(now)
    return base + (look, reading.get("high_c"), reading.get("low_c"), repr(reading.get("hourly")), slot)


class WeatherEngine:
    """Keeps the weather animation on the sign and swaps it when the reading changes (or, for a
    look, when its quarter-hour sky or the saved look changes). It stands down when anything else
    takes the sign (the weather's resume_hint is replaced by every other send)."""

    def __init__(self, sign, auto, live_engines, feed=None, clock=time.time):
        self.clock = clock
        self.sign, self.auto, self.live_engines = sign, auto, live_engines
        self.feed = feed or EcNow()
        self.task: Optional[asyncio.Task] = None
        self.hint: Optional[dict] = None
        self.resend = False
        self.error: Optional[str] = None
        self.shown: Optional[tuple] = None
        self.send_lock = asyncio.Lock()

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
        look, now = load_look(), LF.pt(self.clock())
        await self.sign.send_gif(render_gif(r, look, now), render(r, look=look, now=now))
        self.hint = {"kind": "weather", "name": r["condition"]}
        self.sign.resume_hint = self.hint
        self.sign.set_showing("weather", f"{r['name']} {r['temp_c']}C {r['condition']}")
        self.shown = shown_key(r, look, now)
        self.resend = False

    def taken_over(self) -> bool:
        return (self.sign.resume_hint is not self.hint or self.auto.enabled
                or any(x.enabled for x in self.live_engines()))

    def stale(self, reading: dict) -> bool:
        """True when what the sign shows is not what this reading and the saved look would draw now."""
        return shown_key(reading, load_look(), LF.pt(self.clock())) != self.shown

    async def set_look(self, look: str) -> None:
        """Save the look and, if the weather is on the sign, draw it there now. A failed send keeps
        the saved look and is retried by the loop."""
        save_look(look)
        if not self.running:
            return
        if not self.sign.connected:
            self.resend = True
            return
        from .activity import labelled
        async with self.send_lock:
            try:
                with labelled("weather"):
                    await self._show()
                self.error = None
            except Exception as e:  # noqa: BLE001
                self.error = f"{type(e).__name__}: {e}"[:200]
                self.resend = True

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
            # One send at a time, and the check is made inside the lock: a send that set_look had
            # in flight must be seen as done, or the same GIF would be queued again behind it.
            async with self.send_lock:
                if not (self.stale(r) or self.resend):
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
                "conditions": list(CONDITIONS), "looks": LOOKS.listing("weather"), "look": load_look()}

    def check_look(look: Optional[str]) -> None:
        if look is not None and look not in LOOKS.ids("weather"):
            raise HTTPException(422, f"look must be one of {', '.join(LOOKS.ids('weather'))}")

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
            except ValueError as e:                  # the weather feed gave no reading
                raise HTTPException(502, f"Could not get the weather from Environment Canada: {e}")
            except ConnectionError as e:             # LinkDown: the sign is not connected
                raise HTTPException(503, f"Sign not connected: {e}")
            except Exception as e:  # noqa: BLE001
                raise HTTPException(502, f"could not send the weather: {type(e).__name__}: {e}")
        return state()

    @app.post("/api/weather/look")
    async def set_look(body: LookBody):
        """Save the look the weather screen draws, and redraw the sign now if it is showing."""
        check_look(body.look)
        await eng.set_look(body.look)
        return state()

    @app.post("/api/weather/stop")
    async def stop_weather():
        await eng.stop()
        return state()

    async def preview_reading(condition: Optional[str]) -> dict:
        if condition is not None and condition not in CONDITIONS:
            raise HTTPException(422, f"condition must be one of {', '.join(CONDITIONS)}")
        await eng.feed.refresh()
        r = eng.reading()
        if r is None:
            raise HTTPException(409, eng.feed.error or "no weather reading yet")
        return {**r, "condition": condition} if condition else r

    @app.get("/api/weather/preview.gif")
    async def preview(condition: Optional[str] = None, look: Optional[str] = None,
                      scale: int = Query(4, ge=1, le=8)):
        """The looping picture for the live reading. `condition` swaps in a sample sky (any of
        CONDITIONS) with the live numbers, so each animation can be seen whatever the sky is
        doing; `look` picks a look (default: the saved one; "classic" is the original drawing)."""
        check_look(look)
        r = await preview_reading(condition)
        return Response(preview_gif(r, scale, load_look() if look is None else look), media_type="image/gif",
                        headers={"Cache-Control": "no-store"})

    @app.get("/api/weather/preview.png")
    async def preview_still(condition: Optional[str] = None, look: Optional[str] = None,
                            scale: int = Query(4, ge=1, le=8), frame: int = Query(0, ge=0)):
        """One frame of the same picture, for the look pickers' thumbnails."""
        check_look(look)
        r = await preview_reading(condition)
        return Response(preview_png(r, scale, frame, load_look() if look is None else look),
                        media_type="image/png", headers={"Cache-Control": "no-store"})

    return eng
