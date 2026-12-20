"""Weather screen. Intent (captain): a Weather screen fed by Environment Canada
(api.weather.gc.ca) with animated conditions (sunny, cloudy, rain, snow, then clear night, partly cloudy,
thunderstorm and fog) and the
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
    ("Sunny", None, "sunny"), ("Mainly sunny", None, "sunny"),
    ("Clear", None, "clear night"), ("Mainly clear", None, "clear night"),
    ("Partly cloudy", None, "partly cloudy"), ("A mix of sun and cloud", None, "partly cloudy"),
    ("Cloudy periods", None, "partly cloudy"), ("Mostly cloudy", None, "cloudy"), ("Cloudy", None, "cloudy"),
    ("Fog", None, "fog"), ("Mist", None, "fog"), ("Haze", None, "fog"),
    ("Light rain", None, "rain"), ("Showers", None, "rain"),
    ("Thunderstorm", None, "thunderstorm"), ("Thunderstorm with light rain showers", None, "thunderstorm"),
    ("Periods of snow", None, "snow"), ("Flurries", None, "snow"), ("Rain or snow", None, "snow"),
    ("", 1, "sunny"), ("", 30, "clear night"), ("", 33, "partly cloudy"), ("", 10, "cloudy"),
    ("", 24, "fog"), ("", 12, "rain"), ("", 19, "thunderstorm"), ("", 39, "thunderstorm"),
    ("", 17, "snow"), ("", None, "cloudy"),
])
def test_every_report_lands_on_one_of_the_eight_looks(text, icon, want):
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


def test_the_eight_conditions_look_different_and_use_their_own_colours():
    scenes = {c: W.render({**READING, "condition": c}, 3) for c in W.CONDITIONS}
    assert len(W.CONDITIONS) == 8 and len({i.tobytes() for i in scenes.values()}) == 8
    assert lit(scenes["sunny"], W.SUN) and not lit(scenes["rain"], W.SUN)
    assert lit(scenes["rain"], W.RAIN) and not lit(scenes["snow"], W.RAIN)
    assert lit(scenes["snow"], W.SNOW) and not lit(scenes["cloudy"], W.SNOW)
    assert lit(scenes["cloudy"], W.GREY_DK) and not lit(scenes["sunny"], W.GREY_DK)
    assert lit(scenes["clear night"], W.MOON) and lit(scenes["clear night"], W.STAR) and not lit(scenes["clear night"], W.SUN)
    assert lit(scenes["partly cloudy"], W.SUN) and lit(scenes["partly cloudy"], W.GREY)
    assert lit(scenes["thunderstorm"], W.STORM_CLOUD) and lit(scenes["thunderstorm"], W.RAIN)
    assert lit(scenes["fog"], W.FOG) and lit(scenes["fog"], W.FOG_DK) and not lit(scenes["fog"], W.SUN)


def test_lightning_flashes_twice_per_loop_and_only_in_a_thunderstorm():
    r = {**READING, "condition": "thunderstorm"}
    flashes = [i for i in range(W.FRAMES) if lit(W.render(r, i), W.BOLT)]
    assert flashes == [3, 4, 11, 12]
    assert not any(lit(W.render({**READING, "condition": "rain"}, i), W.BOLT) for i in range(W.FRAMES))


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
    assert r["conditions"] == list(W.CONDITIONS)
    assert W.CONDITIONS[:4] == ("sunny", "cloudy", "rain", "snow")
    st, gif = asgi(app, "GET", "/api/weather/preview.gif", query="condition=snow&scale=2")
    assert st == 200 and Image.open(io.BytesIO(gif)).size == (128, 128)
    st, _ = asgi(app, "GET", "/api/weather/preview.gif", query="condition=hail")
    assert st == 422
    st, gif = asgi(app, "GET", "/api/weather/preview.gif", query="condition=partly%20cloudy&scale=1")
    assert st == 200 and Image.open(io.BytesIO(gif)).size == (64, 64)


# ---- Live Weather now / Forecast / Alerts for Canadian homes (ORCP-28: NWS 404s outside the US)
import urllib.error

from orcpixels.sources import livefeeds as LF

EC_CITY = {"name": {"en": "West Vancouver"},
           "currentConditions": {"temperature": {"value": {"en": 3.8}}, "condition": {"en": "Light rain"},
                                 "relativeHumidity": {"value": {"en": 100}},
                                 "wind": {"speed": {"value": {"en": 16}}, "bearing": {"value": {"en": 90}}},
                                 "pressure": {"value": {"en": 101.3}}},
           "forecastGroup": {"forecasts": [
               {"period": {"textForecastName": {"en": "Tonight"}},
                "abbreviatedForecast": {"textSummary": {"en": "Chance of showers"}},
                "temperatures": {"temperature": [{"value": {"en": 2}}]},
                "winds": {"textSummary": {"en": "Wind east 20 km/h."}}},
               {"period": {"textForecastName": {"en": "Sunday"}},
                "abbreviatedForecast": {"textSummary": {"en": "Cloudy"}},
                "temperatures": {"temperature": [{"value": {"en": 6}}]}, "winds": {}}]},
           "warnings": [{"type": {"en": "warning"}, "description": {"en": "Rainfall Warning"}},
                        {"type": {"en": "ended"}, "description": {"en": "Wind Warning"}}]}


@pytest.fixture
def canadian_home(monkeypatch):
    monkeypatch.setitem(PLACE.OVERRIDE, "home_lat", 49.327)
    monkeypatch.setitem(PLACE.OVERRIDE, "home_lon", -123.16)
    monkeypatch.setitem(PLACE.OVERRIDE, "livedata_nws_station", "")   # the suite's sample US station
    monkeypatch.setitem(PLACE.OVERRIDE, "livedata_alerts_area", "")
    urls = []

    def http(url, headers, timeout):
        urls.append(url)
        if "api.weather.gov" in url:
            raise urllib.error.HTTPError(url, 404, "InvalidPoint", {}, None)
        feat = {"geometry": {"coordinates": [-123.16, 49.33]}, "properties": EC_CITY}
        return json.dumps({"features": [feat]}).encode()
    monkeypatch.setattr(LF, "HTTP", http)
    return urls


def test_live_weather_now_uses_environment_canada_for_a_canadian_home(canadian_home):
    """Ask: screens use metric units, temperature in Celsius (EC already reports 3.8 C, 16 km/h)."""
    v = LF.NwsNow().fetch()
    assert v["temp_c"] == 4 and v["desc"] == "Light rain" and v["rh"] == 100
    assert v["wind_kmh"] == 16 and v["wind_dir"] == "E" and v["pressure_mb"] == 1013


def test_live_forecast_uses_environment_canada_for_a_canadian_home(canadian_home):
    v = LF.NwsForecast().fetch()
    assert [(p["name"], p["temp"], p["unit"], p["day"]) for p in v["periods"]] == [
        ("Tonight", 2, "C", False), ("Sunday", 6, "C", True)]
    assert v["periods"][0]["short"] == "Chance of showers"


def test_live_alerts_use_environment_canada_and_skip_ended_warnings(canadian_home):
    v = LF.NwsAlerts().fetch()
    assert v["count"] == 1 and v["alerts"][0]["event"] == "Rainfall Warning"
    assert v["alerts"][0]["severity"] == "Severe"


def test_nws_is_asked_once_per_canadian_home(canadian_home):
    LF.NwsNow().fetch()
    LF.NwsForecast().fetch()
    assert sum("api.weather.gov" in u for u in canadian_home) == 1


def test_nws_errors_other_than_not_found_still_fail(monkeypatch):
    monkeypatch.setitem(PLACE.OVERRIDE, "home_lat", 45.5)
    monkeypatch.setitem(PLACE.OVERRIDE, "home_lon", -122.6)

    def http(url, headers, timeout):
        raise urllib.error.HTTPError(url, 503, "down", {}, None)
    monkeypatch.setattr(LF, "HTTP", http)
    with pytest.raises(urllib.error.HTTPError):
        LF.NwsForecast().fetch()


def test_show_weather_without_a_home_is_409_with_plain_words(monkeypatch):
    from orcpixels.web import create_app
    monkeypatch.setitem(PLACE.OVERRIDE, "home_lat", None)
    monkeypatch.setitem(PLACE.OVERRIDE, "home_lon", None)
    app = create_app(address=None)
    app.state.weather.sign.state.width = app.state.weather.sign.state.height = 64
    st, r = asgi(app, "POST", "/api/weather/show")
    assert st == 409 and "home location" in r["detail"]


def test_a_fresh_install_defaults_home_to_kamloops_and_a_saved_home_wins(monkeypatch, tmp_path):
    from orcpixels import settings as S
    monkeypatch.setattr(S, "PATH", tmp_path / "settings.json")
    monkeypatch.setattr(PLACE, "OVERRIDE", {})
    assert PLACE.home() == (50.67, -120.33) and PLACE.home_tag() == "KAMLOO"
    (tmp_path / "settings.json").write_text('{"home_lat": 49.327, "home_lon": -123.16}')
    assert PLACE.home() == (49.327, -123.16)


def test_kamloops_default_finds_its_environment_canada_city_page(monkeypatch):
    kamloops = {"geometry": {"coordinates": [-120.35, 50.68]}, "properties": {**EC_CITY, "name": {"en": "Kamloops"}}}
    urls = []

    def http(url, headers, timeout):
        urls.append(url)
        return json.dumps({"features": [kamloops]}).encode()
    monkeypatch.setattr(W.LF, "HTTP", http)
    monkeypatch.setattr(PLACE, "OVERRIDE", {})
    monkeypatch.setattr(PLACE, "get", lambda k: PLACE.DEFAULTS.get(k))
    assert W.EcNow().fetch()["name"] == "Kamloops"
    assert "bbox=-120.6300,50.3700,-120.0300,50.9700" in urls[0]


def _show_app(monkeypatch, feed_error=None, link_down=None):
    from orcpixels.web import create_app
    monkeypatch.setitem(PLACE.OVERRIDE, "home_lat", 49.327)
    monkeypatch.setitem(PLACE.OVERRIDE, "home_lon", -123.16)
    app = create_app(address=None)
    eng = app.state.weather
    eng.sign.state.width = eng.sign.state.height = 64
    if feed_error:
        async def refresh(force=False):
            eng.feed.error = feed_error
        monkeypatch.setattr(eng.feed, "refresh", refresh)
    else:
        eng.feed.value, eng.feed.ok_at, eng.feed.attempt_at = W.parse(FEATURE), time.time(), time.time()
    if link_down:
        from orcpixels.ble_sign import LinkDown

        async def send_gif(*a, **k):
            raise LinkDown(link_down)
        monkeypatch.setattr(eng.sign, "send_gif", send_gif)
    return app


def test_show_weather_with_the_sign_not_connected_is_503_saying_so(monkeypatch):
    # Reported: the live weather option answered a bare 502 when macOS denied Bluetooth.
    app = _show_app(monkeypatch, link_down="sign disconnected (Settings -> Connect)")
    st, r = asgi(app, "POST", "/api/weather/show")
    assert st == 503 and r["detail"].startswith("Sign not connected") and "Connect" in r["detail"]


def test_show_weather_when_environment_canada_fails_is_502_naming_the_feed(monkeypatch):
    app = _show_app(monkeypatch, feed_error="timed out")
    app.state.weather.feed.value = None
    st, r = asgi(app, "POST", "/api/weather/show")
    assert st == 502 and "Environment Canada" in r["detail"] and "timed out" in r["detail"]


# ---- looks (ORCP-61): forecast data, the saved look, the engine and the routes
import hashlib
import datetime as dt

from orcpixels import looks as LOOKS
from orcpixels import settings as S
from tests import widget_samples as WS

FORECAST = json.loads((Path(__file__).parent / "fixtures/weather/ec_vancouver_forecast.json").read_text())["features"][0]
CLASSIC_GIFS = json.loads((Path(__file__).parent / "golden/classic_weather_gifs.json").read_text())


@pytest.fixture
def settings_file(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "PATH", tmp_path / "settings.json")
    return tmp_path / "settings.json"


def test_parse_reads_todays_high_tonights_low_and_the_next_four_hours():
    """A real city page (West Vancouver, 21:00Z): the high is Today's, the low Tonight's, and the
    hours are the four after the current reading, their conditions through classify."""
    r = W.parse(FORECAST)
    assert (r["high_c"], r["low_c"]) == (4, 0)
    assert r["hourly"] == [{"temp_c": 4, "condition": "cloudy"}] * 3 + [{"temp_c": 3, "condition": "snow"}]
    assert r["temp_c"] == 3 and r["at"] == "2026-12-20T21:00:00Z"        # 2.7 read at the station


def test_an_evening_page_has_tomorrows_high_and_a_missing_forecast_is_none():
    f = copy.deepcopy(FORECAST)
    fc = f["properties"]["forecastGroup"]["forecasts"]
    del fc[0]                                                           # no "Today" after the afternoon
    assert (W.parse(f)["high_c"], W.parse(f)["low_c"]) == (3, 0)       # Monday's high, Tonight's low
    f["properties"]["forecastGroup"]["forecasts"] = []
    r = W.parse(f)
    assert r["high_c"] is None and r["low_c"] is None
    f["properties"]["hourlyForecastGroup"]["hourlyForecasts"][2].pop("temperature")
    assert W.parse(f)["hourly"][2]["temp_c"] is None                     # one missing value stays None


def test_the_trimmed_fixture_and_a_short_hourly_list_give_none():
    r = W.parse(FEATURE)                                                 # the older, trimmed city page
    assert r["high_c"] is None and r["low_c"] is None and r["hourly"] is None
    f = copy.deepcopy(FORECAST)
    f["properties"]["hourlyForecastGroup"]["hourlyForecasts"] = f["properties"]["hourlyForecastGroup"]["hourlyForecasts"][:3]
    assert W.parse(f)["hourly"] is None


def test_classic_loops_are_byte_identical_to_before_looks_existed():
    """Digests taken from the code before this change (tests/golden/classic_weather_gifs.json)."""
    readings = WS.weather_readings()
    for cond in W.CONDITIONS:
        assert hashlib.sha256(W.render_gif(readings[cond])).hexdigest()[:16] == CLASSIC_GIFS[cond], cond
        assert W.render_gif(readings[cond], "classic") == W.render_gif(readings[cond], None)
        assert W.render_gif(readings[cond], "no-such-look") == W.render_gif(readings[cond])


def test_a_look_draws_at_64x64_only_and_the_smaller_sizes_do_not_change():
    r = W.parse(FORECAST)
    assert W.render(r, 0, look="glass").tobytes() != W.render(r, 0).tobytes()
    for size in ("small", "wide", "tall"):
        assert W.render(r, 0, size=size, look="glass").tobytes() == W.render(r, 0, size=size).tobytes()


def test_a_looks_gif_uses_the_looks_frames_and_time_and_stays_in_the_budget():
    r = W.parse(FORECAST)
    gif = W.render_gif(r, "glass")
    im = Image.open(io.BytesIO(gif))
    glass = LOOKS.LOOKS["glass"]
    assert im.n_frames == glass.frames and im.info["duration"] == glass.frame_ms and len(gif) <= 15 * 1024


def test_no_look_is_saved_until_one_is_chosen_and_an_unknown_saved_one_is_classic(settings_file):
    assert W.load_look() == "classic"
    settings_file.write_text(json.dumps({"home_lat": 50.0}))              # a settings file from before looks
    assert W.load_look() == "classic"
    W.save_look("glass")
    saved = json.loads(settings_file.read_text())
    assert saved["weather"] == {"look": "glass"} and saved["home_lat"] == 50.0 and W.load_look() == "glass"
    settings_file.write_text(json.dumps({"weather": {"look": "deleted-look"}}))
    assert W.load_look() == "classic"
    settings_file.write_text(json.dumps({"weather": "garbage"}))
    assert W.load_look() == "classic"


def test_engine_redraws_a_look_each_quarter_hour_and_when_the_look_changes(settings_file, monkeypatch):
    """Intent (ORCP-58): redraw on a reading change or the 15-minute sky slot; classic redraws as
    before (reading changes only); choosing a look redraws at once."""
    monkeypatch.setitem(PLACE.OVERRIDE, "home_lat", 49.327)
    monkeypatch.setitem(PLACE.OVERRIDE, "home_lon", -123.16)
    t0 = dt.datetime(2026, 12, 20, 17, 31, tzinfo=dt.timezone.utc).timestamp()
    clock = [t0]

    async def go():
        sign = FakeSign()
        eng = W.WeatherEngine(sign, FakeAuto(), lambda: [], feed=StubFeed(), clock=lambda: clock[0])
        await eng.start()
        r = eng.reading()
        assert not eng.stale(r) and len(sign.sent) == 1                  # classic: nothing to do
        clock[0] += 3600
        assert not eng.stale(r)                                          # an hour later, same classic picture
        await eng.set_look("glass")                                      # choosing a look draws it now
        assert len(sign.sent) == 2 and Image.open(io.BytesIO(sign.sent[1])).n_frames == LOOKS.LOOKS["glass"].frames
        assert not eng.stale(eng.reading())
        clock[0] = (clock[0] // 900) * 900 + 60                          # just inside a quarter hour
        sign.sent.clear()
        await eng._show()
        clock[0] += 5 * 60                                               # still the same quarter hour
        assert not eng.stale(eng.reading())
        clock[0] = (clock[0] // 900 + 1) * 900                           # the next quarter hour
        assert eng.stale(r)
        await eng._show()
        assert not eng.stale(r)
        eng.feed.value = {**eng.feed.value, "high_c": 9}                 # the forecast changed
        assert eng.stale(eng.feed.value)
        await eng.stop()
    asyncio.run(go())


def test_choosing_a_look_with_the_screen_off_only_saves_it(settings_file):
    async def go():
        sign = FakeSign()
        eng = W.WeatherEngine(sign, FakeAuto(), lambda: [], feed=StubFeed())
        await eng.set_look("glass")
        assert sign.sent == [] and W.load_look() == "glass"
    asyncio.run(go())


def test_a_look_chosen_while_the_link_is_down_is_resent_when_it_returns(settings_file, monkeypatch):
    real_sleep = asyncio.sleep

    async def quick(d, *a):
        await real_sleep(0.02 if d in (1.0, 30.0) else d)
    monkeypatch.setattr(W.asyncio, "sleep", quick)

    async def go():
        sign = FakeSign()
        eng = W.WeatherEngine(sign, FakeAuto(), lambda: [], feed=StubFeed())
        await eng.start()
        sign.resume_hint = eng.hint
        sign.connected = False
        await eng.set_look("glass")
        assert len(sign.sent) == 1 and eng.resend and W.load_look() == "glass"
        sign.connected = True
        for _ in range(100):
            if len(sign.sent) == 2:
                break
            await real_sleep(0.02)
        assert len(sign.sent) == 2 and Image.open(io.BytesIO(sign.sent[1])).n_frames == LOOKS.LOOKS["glass"].frames
        await eng.stop()
    asyncio.run(go())


def test_a_look_change_is_sent_once_even_when_the_loop_wakes_during_the_send(settings_file, monkeypatch):
    """The send takes about 12 s on a real sign; the 30 s loop must not queue the same GIF behind it."""
    real_sleep = asyncio.sleep

    async def quick(d, *a):
        await real_sleep(0.02 if d == 30.0 else d)
    monkeypatch.setattr(W.asyncio, "sleep", quick)

    class SlowSign(FakeSign):
        async def send_gif(self, gif, first):
            await real_sleep(0.3)
            await super().send_gif(gif, first)

    async def go():
        sign = SlowSign()
        noon = dt.datetime(2026, 12, 20, 20, 0, tzinfo=dt.timezone.utc).timestamp()
        eng = W.WeatherEngine(sign, FakeAuto(), lambda: [], feed=StubFeed(), clock=lambda: noon)
        await eng.start()
        sign.resume_hint = eng.hint
        await eng.set_look("glass")
        await real_sleep(0.8)                              # the loop wakes many times meanwhile
        assert len(sign.sent) == 2
        await eng.stop()
    asyncio.run(go())


def test_routes_list_the_looks_save_one_and_preview_it(settings_file):
    from orcpixels.web import create_app
    app = create_app(address=None)
    feed = app.state.weather.feed
    feed.value, feed.ok_at, feed.attempt_at = W.parse(FORECAST), time.time(), time.time()
    st, r = asgi(app, "GET", "/api/weather")
    assert st == 200 and r["look"] == "classic"
    assert [x["id"] for x in r["looks"]] == ["classic", "glass", "nook", "jar", "hills", "forest", "town", "lake", "beach"]
    st, r = asgi(app, "POST", "/api/weather/look", {"look": "glass"})
    assert st == 200 and r["look"] == "glass" and json.loads(settings_file.read_text())["weather"]["look"] == "glass"
    st, r = asgi(app, "POST", "/api/weather/look", {"look": "hearth"})
    assert st == 422 and json.loads(settings_file.read_text())["weather"]["look"] == "glass"
    st, glass = asgi(app, "GET", "/api/weather/preview.png", query="scale=1&condition=rain")        # the saved look
    st2, classic = asgi(app, "GET", "/api/weather/preview.png", query="scale=1&condition=rain&look=classic")
    assert st == st2 == 200 and Image.open(io.BytesIO(glass)).size == (64, 64) and glass != classic
    assert Image.open(io.BytesIO(classic)).tobytes() == W.render({**feed.value, "condition": "rain"}).tobytes()
    st, big = asgi(app, "GET", "/api/weather/preview.png", query="scale=3&look=glass&frame=2")
    assert st == 200 and Image.open(io.BytesIO(big)).size == (192, 192)
    n = LOOKS.LOOKS["glass"].frames
    again = asgi(app, "GET", "/api/weather/preview.png", query="scale=3&look=glass&frame=%d" % (n + 2))[1]
    assert again == big                                  # a frame past the loop wraps, as classic does
    st, gif = asgi(app, "GET", "/api/weather/preview.gif", query="scale=1&look=glass")
    assert st == 200 and Image.open(io.BytesIO(gif)).n_frames == LOOKS.LOOKS["glass"].frames
    for q in ("look=nope", "condition=hail"):
        assert asgi(app, "GET", "/api/weather/preview.png", query=q)[0] == 422
        assert asgi(app, "GET", "/api/weather/preview.gif", query=q)[0] == 422


def test_hours_already_past_are_skipped_so_the_next_four_follow_the_reading():
    """The 22:00 and 23:00 rows are not "next" once the reading is 23:30."""
    f = copy.deepcopy(FORECAST)
    f["properties"]["currentConditions"]["timestamp"]["en"] = "2026-12-20T23:30:00Z"
    assert W.parse(f)["hourly"] == [{"temp_c": 4, "condition": "cloudy"}, {"temp_c": 3, "condition": "snow"},
                                    {"temp_c": 3, "condition": "snow"}, {"temp_c": 2, "condition": "snow"}]
