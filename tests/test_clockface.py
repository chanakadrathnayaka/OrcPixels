"""Drawn clock faces. Intent (captain): digital and analog faces with changeable colours and
shape, plus an optional weather line, on a 64x64 display."""
import asyncio
import datetime as dt
import json

import pytest

from orcpixels import clockface as CF
from orcpixels import settings as S
from tests.test_routes_http import asgi

NOW = dt.datetime(2026, 12, 19, 19, 42)
WX = {"temp_f": 52, "desc": "Mostly Cloudy", "night": True}


def ink(img, color):
    return {(x, y) for x in range(64) for y in range(64) if img.getpixel((x, y)) == color}


def test_weather_line_reads_temperature_and_condition():
    assert CF.weather_text(WX) == "52\u00b0 CLOUDY"
    assert CF.weather_text({"temp_f": 70, "desc": "Partly Cloudy"}) == "70\u00b0 PT CLDY"
    assert CF.weather_text({"temp_f": None, "desc": "Rain"}) is None
    assert CF.weather_text(None) is None


def test_chosen_colours_are_the_ones_drawn():
    img = CF.render(CF.FaceConfig(color="#102030", accent="#A0B0C0", shape="square"), NOW)
    assert img.size == (64, 64)
    assert ink(img, (0x10, 0x20, 0x30))           # digits
    assert (0, 0) in ink(img, (0xA0, 0xB0, 0xC0))  # square frame corner in the accent
    assert (0, 0) not in ink(CF.render(CF.FaceConfig(shape="plain"), NOW), (0xFF, 0xA8, 0x14))


def test_rounded_frame_leaves_the_corner_empty_and_circle_dial_is_round():
    img = CF.render(CF.FaceConfig(shape="rounded"), NOW)
    assert img.getpixel((0, 0)) == (0, 0, 0) and img.getpixel((32, 0)) == (0xFF, 0xA8, 0x14)
    dial = ink(CF.render(CF.FaceConfig(kind="analog", shape="circle", show_date=False, marks="none"), NOW), (0xFF, 0xA8, 0x14))
    xs, ys = [p[0] for p in dial], [p[1] for p in dial]
    assert 1 <= min(xs) <= 2 and 61 <= max(xs) <= 62 and 1 <= min(ys) <= 2 and 61 <= max(ys) <= 62


def test_analog_hands_follow_the_time():
    def hand_tip(now):
        img = CF.render(CF.FaceConfig(kind="analog", shape="plain", marks="none", show_date=False,
                                      accent="#000001"), now)
        pts = ink(img, (0xFF, 0xEC, 0xBE))
        return max(pts, key=lambda p: (p[0] - 31.5) ** 2 + (p[1] - 31.5) ** 2)
    x, y = hand_tip(dt.datetime(2026, 1, 1, 12, 15))
    assert x > 50 and 28 <= y <= 35               # quarter past: minute hand points right
    x, y = hand_tip(dt.datetime(2026, 1, 1, 6, 30))
    assert x < 32 and y > 40                      # half past: minute hand points down


def test_digital_twelve_hour_marks_pm_and_drops_the_leading_zero():
    h24 = CF.render(CF.FaceConfig(format_24=True, show_date=False, accent="#000001"), NOW)
    h12 = CF.render(CF.FaceConfig(format_24=False, show_date=False, accent="#000001"), NOW)
    assert ink(h24, (0xFF, 0xEC, 0xBE)) != ink(h12, (0xFF, 0xEC, 0xBE))
    assert ink(h12, (0, 0, 1)) - ink(h24, (0, 0, 1))       # the PM label


def test_weather_line_only_when_asked_and_known():
    base = CF.FaceConfig(show_date=False)
    off = CF.render(base, NOW, WX)
    assert CF.render(base.model_copy(update={"weather": True}), NOW, None).tobytes() == off.tobytes()
    assert CF.render(base.model_copy(update={"weather": True}), NOW, WX).tobytes() != off.tobytes()


def test_invalid_choices_are_rejected():
    for bad in ({"color": "red"}, {"kind": "binary"}, {"kind": "digital", "shape": "circle"}):
        with pytest.raises(ValueError):
            CF.FaceConfig(**bad)
    assert CF.FaceConfig(color="ffa814").color == "#FFA814"


class FakeSign:
    def __init__(self):
        self.sent, self.resume_hint, self.connected = [], None, True
        self.state = type("St", (), {"width": 64, "height": 64})()
        self.showing = None

    async def send_image(self, img):
        self.sent.append(img)
        self.resume_hint = None

    def set_showing(self, kind, name=None, **kw):
        self.showing = (kind, name)


class FakeAuto:
    enabled = False

    async def stop(self):
        self.enabled = False


@pytest.fixture
def settings_file(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "PATH", tmp_path / "settings.json")
    return tmp_path / "settings.json"


def test_engine_shows_the_face_saves_it_and_stands_down_when_the_sign_is_taken(settings_file):
    async def go():
        sign = FakeSign()
        eng = CF.FaceEngine(sign, FakeAuto(), lambda: [])
        await eng.start(CF.FaceConfig(kind="analog", color="#112233"))
        assert len(sign.sent) == 1 and sign.showing == ("face", "analog clock face")
        assert eng.running and not eng.taken_over()
        sign.resume_hint = None                      # any other send (text, preset, ...) clears it
        assert eng.taken_over()
        await eng.stop()
    asyncio.run(go())
    assert json.loads(settings_file.read_text())["clockface"]["color"] == "#112233"
    assert CF.load_config().kind == "analog"


def test_engine_stops_other_sources_first(settings_file):
    async def go():
        class Live:
            enabled, stopped_reason = True, None

            async def stop(self):
                self.enabled = False
        live, auto = Live(), FakeAuto()
        eng = CF.FaceEngine(FakeSign(), auto, lambda: [live])
        await eng.start(CF.FaceConfig())
        assert not live.enabled and live.stopped_reason == "clock face started"
        await eng.stop()
    asyncio.run(go())


@pytest.fixture
def app(tmp_path, monkeypatch, settings_file):
    from orcpixels import playlist as PL
    monkeypatch.setattr(PL, "PLAYLISTS", tmp_path / "playlists.json")
    monkeypatch.setattr(PL, "SLOTS", tmp_path / "device_slots.json")
    from orcpixels.web import create_app
    a = create_app(address=None)
    return a


def test_routes_preview_and_validation(app):
    st, body = asgi(app, "GET", "/api/clockface")
    assert st == 200 and body["config"]["kind"] == "digital" and body["running"] is False
    assert body["weather_available"] is True       # conftest sets a sample home location
    st, png = asgi(app, "GET", "/api/clockface/preview.png", query="kind=analog&shape=circle&scale=2")
    assert st == 200 and png[:8] == b"\x89PNG\r\n\x1a\n"
    st, _ = asgi(app, "GET", "/api/clockface/preview.png", query="kind=digital&shape=circle")
    assert st == 422
    st, _ = asgi(app, "POST", "/api/clockface", {"kind": "analog", "color": "nope"})
    assert st == 422


def test_route_refuses_a_sign_that_is_not_64x64(app):
    app.state.sign.state.width, app.state.sign.state.height = 64, 16
    st, r = asgi(app, "POST", "/api/clockface", {"kind": "digital"})
    assert st == 409 and "64x64" in r["detail"]
