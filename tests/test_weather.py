"""Weather screen. Intent (captain): a Weather screen fed by Environment Canada
(api.weather.gc.ca) with four animated conditions (sunny, cloudy, rain, snow) and the
temperature, feels like and location shown on the sign. The fixture is a real
citypageweather-realtime answer for West Vancouver at an hour when it had no condition text
and no wind chill."""
import asyncio
import copy
import io
import json
import time
from pathlib import Path

import pytest
from PIL import Image

from orcpixels import place as PLACE
from orcpixels import weather as W
from tests.test_routes_http import asgi

FIX = json.loads((Path(__file__).parent / "fixtures/weather/ec_west_vancouver.json").read_text())
FEATURE = FIX["features"][0]
READING = {"temp_c": 4, "feels_c": 1, "condition": "rain", "name": "West Vancouver"}


def test_blank_condition_and_missing_wind_chill_use_the_fallbacks():
    r = W.parse(FEATURE)
    assert r["temp_c"] == 4                      # station read 3.8
    assert r["feels_c"] == 4                     # no wind chill or humidex: feels like the temperature
    assert r["text"] == "Chance of showers" and r["condition"] == "rain"   # first hourly forecast
    assert r["name"] == "West Vancouver"


def test_feels_like_prefers_wind_chill_then_humidex():
    f = copy.deepcopy(FEATURE)
    cc = f["properties"]["currentConditions"]
    cc["humidex"] = {"value": {"en": 27}}
    assert W.parse(f)["feels_c"] == 27
    cc["windChill"] = {"value": {"en": -6}}
    assert W.parse(f)["feels_c"] == -6


def test_own_condition_text_beats_the_forecast():
    f = copy.deepcopy(FEATURE)
    f["properties"]["currentConditions"]["condition"] = {"en": "Light snow", "fr": "Faible neige"}
    assert W.parse(f)["condition"] == "snow"


@pytest.mark.parametrize("text,icon,want", [
    ("Sunny", None, "sunny"), ("Mainly sunny", None, "sunny"), ("Clear", None, "sunny"),
    ("Partly cloudy", None, "cloudy"), ("A mix of sun and cloud", None, "cloudy"), ("Fog", None, "cloudy"),
    ("Light rain", None, "rain"), ("Showers", None, "rain"), ("Thunderstorm", None, "rain"),
    ("Periods of snow", None, "snow"), ("Flurries", None, "snow"), ("Rain or snow", None, "snow"),
    ("", 1, "sunny"), ("", 10, "cloudy"), ("", 12, "rain"), ("", 17, "snow"), ("", None, "cloudy"),
])
def test_every_report_lands_on_one_of_the_four_looks(text, icon, want):
    assert W.classify(text, icon) == want


def test_no_temperature_anywhere_is_an_error_not_a_zero():
    f = copy.deepcopy(FEATURE)
    f["properties"]["currentConditions"].pop("temperature")
    f["properties"]["hourlyForecastGroup"]["hourlyForecasts"] = [{}]
    with pytest.raises(ValueError, match="temperature"):
        W.parse(f)


def test_feed_searches_around_home_and_picks_the_nearest_city(monkeypatch):
    far = copy.deepcopy(FEATURE)
    far["geometry"]["coordinates"] = [-122.80, 49.20]
    far["properties"]["name"] = {"en": "Surrey"}
    urls = []
    monkeypatch.setitem(PLACE.OVERRIDE, "home_lat", 49.33)
    monkeypatch.setitem(PLACE.OVERRIDE, "home_lon", -123.16)

    def http(url, headers, timeout):
        urls.append(url)
        return json.dumps({"features": [far, FEATURE]}).encode()
    monkeypatch.setattr(W.LF, "HTTP", http)
    v = W.EcNow().fetch()
    assert v["name"] == "West Vancouver"
    assert urls[0].startswith("https://api.weather.gc.ca/collections/citypageweather-realtime/items?")
    assert "bbox=-123.4600,49.0300,-122.8600,49.6300" in urls[0]


def test_outside_canada_says_so(monkeypatch):
    monkeypatch.setattr(W.LF, "HTTP", lambda *a: b'{"features": []}')
    with pytest.raises(ValueError, match="Canada only"):
        W.EcNow().fetch()          # the suite's sample home is Portland, Oregon


def lit(img, color):
    return {(x, y) for x in range(64) for y in range(64) if img.getpixel((x, y)) == color}


def test_sign_shows_place_temperature_and_feels_like():
    img = W.render(READING)
    assert img.size == (64, 64)
    assert lit(img, W.LABEL) and all(y < 9 for _, y in lit(img, W.LABEL))      # place name on top
    assert lit(img, W.TEMP) and all(41 <= y <= 57 for _, y in lit(img, W.TEMP))
    assert lit(img, W.FEELS) and all(y >= 58 for _, y in lit(img, W.FEELS))
    hot = W.render({**READING, "temp_c": -12, "feels_c": -18})
    assert lit(hot, W.TEMP) != lit(img, W.TEMP) and lit(hot, W.FEELS) != lit(img, W.FEELS)


@pytest.mark.parametrize("cond", W.CONDITIONS)
def test_each_condition_animates_and_loops_cleanly(cond):
    r = {**READING, "condition": cond}
    frames = [W.render(r, i) for i in range(W.FRAMES)]
    assert len({f.tobytes() for f in frames}) > 4          # it moves
    assert W.render(r, W.FRAMES).tobytes() == frames[0].tobytes()      # and the loop closes


def test_the_four_conditions_look_different_and_use_their_own_colours():
    scenes = {c: W.render({**READING, "condition": c}, 3) for c in W.CONDITIONS}
    assert len({i.tobytes() for i in scenes.values()}) == 4
    assert lit(scenes["sunny"], W.SUN) and not lit(scenes["rain"], W.SUN)
    assert lit(scenes["rain"], W.RAIN) and not lit(scenes["snow"], W.RAIN)
    assert lit(scenes["snow"], W.SNOW) and not lit(scenes["cloudy"], W.SNOW)
    assert lit(scenes["cloudy"], W.GREY_DK) and not lit(scenes["sunny"], W.GREY_DK)


def test_gif_has_every_frame():
    im = Image.open(io.BytesIO(W.render_gif(READING)))
    assert im.n_frames == W.FRAMES and im.size == (64, 64)


class FakeSign:
    def __init__(self):
        self.state = type("S", (), {"width": 64, "height": 64})()
        self.resume_hint = None
        self.connected = True
        self.sent, self.showing = [], None

    async def send_gif(self, gif, first):
        self.sent.append(gif)
        self.resume_hint = None

    def set_showing(self, kind, name=None, **kw):
        self.showing = (kind, name)


class FakeAuto:
    enabled = False

    async def stop(self):
        pass


class StubFeed(W.EcNow):
    def fetch(self):
        return W.parse(FEATURE)


def test_engine_puts_the_animation_on_the_sign_and_resends_only_on_change():
    async def go():
        sign = FakeSign()
        eng = W.WeatherEngine(sign, FakeAuto(), lambda: [], feed=StubFeed())
        await eng.start()
        assert len(sign.sent) == 1 and sign.showing[0] == "weather" and eng.running
        assert Image.open(io.BytesIO(sign.sent[0])).n_frames == W.FRAMES
        eng.feed.value = {**eng.feed.value, "temp_c": 5}            # the next reading differs
        eng.feed.ok_at = time.time()
        await eng._show()
        assert len(sign.sent) == 2 and sign.sent[0] != sign.sent[1]
        sign.resume_hint = {"kind": "text"}                          # something else takes the sign
        assert eng.taken_over() and not eng.running
        await eng.stop()
    asyncio.run(go())


def test_routes_report_the_reading_and_preview_each_look(monkeypatch):
    from orcpixels.web import create_app
    app = create_app(address=None)
    feed = app.state.weather.feed
    feed.value, feed.ok_at, feed.attempt_at = W.parse(FEATURE), time.time(), time.time()   # not due: no network
    st, r = asgi(app, "GET", "/api/weather")
    assert st == 200 and r["reading"]["temp_c"] == 4 and r["reading"]["feels_c"] == 4
    assert r["conditions"] == ["sunny", "cloudy", "rain", "snow"]
    st, gif = asgi(app, "GET", "/api/weather/preview.gif", query="condition=snow&scale=2")
    assert st == 200 and Image.open(io.BytesIO(gif)).size == (128, 128)
    st, _ = asgi(app, "GET", "/api/weather/preview.gif", query="condition=hail")
    assert st == 422
