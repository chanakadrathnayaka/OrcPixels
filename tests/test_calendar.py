"""Calendar screen. Intent (captain): the Calendar is a simple calendar of days, a month grid with
today marked, that does not read or show appointments or events. "Now" is Sat 2026-12-19 12:00
Pacific (20:00 UTC) and the home zone is the suite's us-pacific."""
import asyncio
import datetime as dt
import io

import pytest
from PIL import Image

from orcpixels import calendar_screen as C
from orcpixels import settings as S
from tests.test_routes_http import asgi

NOW = dt.datetime(2026, 12, 19, 20, 0, tzinfo=dt.timezone.utc).timestamp()


def px(img, color):
    return {(x, y) for x in range(64) for y in range(64) if img.getpixel((x, y)) == color}


def test_month_grid_has_today_boxed_in_the_right_cell():
    img = C.render(NOW)
    assert img.size == (64, 64)
    # December 2026 starts on a Tuesday (column 2); the 19th is a Saturday on grid row 2
    x0, y = 6 * C.COL_W, C.GRID_Y + 2 * C.ROW_H
    assert px(img, C.TODAY) == {(x, yy) for x in range(x0, x0 + 9) for yy in range(y - 1, y + 6)
                                if x in (x0, x0 + 8) or yy in (y - 1, y + 5)}
    assert any(yy < 8 for _, yy in px(img, C.HEAD))          # DECEMBER 2026 on top


def test_picture_is_only_the_calendar_without_event_marks_or_a_list():
    img = C.render(NOW)
    assert {c for _, c in img.getcolors(4096)} <= {C.BLACK, C.HEAD, C.WDAY, C.DAY, C.DAY_OFF, C.TODAY}
    assert not px(img, (80, 220, 255))                       # the old blue "has an event" colour
    assert not any(hasattr(C, n) for n in ("IcsFeed", "parse_ics", "event_line", "upcoming"))


def test_six_row_month_fits_the_frame():
    now = dt.datetime(2026, 8, 31, 20, 0, tzinfo=dt.timezone.utc).timestamp()      # Aug 2026 starts on a Saturday
    box = px(C.render(now), C.TODAY)
    assert max(y for _, y in box) == C.GRID_Y + 5 * C.ROW_H + 5 < 64


def test_picture_changes_with_the_date_only():
    k = C._shown_key(NOW)
    assert C._shown_key(NOW + 60) == k
    assert C._shown_key(NOW + 12 * 3600) != k                # Sunday: today's box moves
    assert C.render(NOW).tobytes() != C.render(NOW + 12 * 3600).tobytes()


class FakeSign:
    def __init__(self):
        self.state = type("S", (), {"width": 64, "height": 64})()
        self.resume_hint = None
        self.connected = True
        self.sent, self.showing = [], None

    async def send_image(self, img):
        self.sent.append(img)
        self.resume_hint = None

    def set_showing(self, kind, name=None, **kw):
        self.showing = (kind, name)


class FakeAuto:
    enabled = False

    async def stop(self):
        pass


def test_engine_shows_the_calendar_and_stands_down_when_something_else_takes_the_sign():
    async def go():
        sign = FakeSign()
        eng = C.CalendarEngine(sign, FakeAuto(), lambda: [])
        await eng.start()
        assert len(sign.sent) == 1 and sign.sent[0].size == (64, 64) and sign.showing == ("calendar", "calendar") and eng.running
        sign.resume_hint = {"kind": "text"}
        assert eng.taken_over() and not eng.running
        await eng.stop()
    asyncio.run(go())


@pytest.fixture
def app():
    from orcpixels.web import create_app
    return create_app(address=None)


def test_api_has_no_link_setting_and_no_events(app):
    st, r = asgi(app, "GET", "/api/calendar")
    assert st == 200 and set(r) == {"running", "error", "looks", "look"}
    st, _ = asgi(app, "POST", "/api/calendar/source", {"url": "https://calendar.example.com/x.ics"})
    assert st in (404, 405) and not S.load().get("calendar_ics_url")


def test_preview_is_a_64x64_picture_scaled(app):
    st, png = asgi(app, "GET", "/api/calendar/preview.png", query="scale=2")
    assert st == 200 and Image.open(io.BytesIO(png)).size == (128, 128)


# ---- the Moon page look (ORCP-62, from the ORCP-58 plan). Intent (captain, via ORCP-58): the kept
# ORCP-49 Moon page is a second look on the calendar screen beside the month grid (the default,
# unchanged): a saved calendar.look setting, drawn once a day as a still from livefeeds.moon_phase
# and the home time zone's date, 64x64 only, picked on the Calendar page.
from orcpixels import looks as LOOKS
from orcpixels import place as PLACE
from orcpixels.looks import moonpage
from orcpixels.looks.scene import for_calendar
from orcpixels.sources import livefeeds as LF


@pytest.fixture(autouse=True)
def settings_file(tmp_path, monkeypatch):
    """Looks are saved to settings.json; keep it in the test's own folder."""
    monkeypatch.setattr(S, "PATH", tmp_path / "settings.json")


def pacific_noon(date):
    return dt.datetime.combine(date, dt.time(12), tzinfo=PLACE.local(NOW).tzinfo).timestamp()


def test_the_month_grid_is_the_default_and_the_moon_page_is_a_different_picture():
    assert C.load_look() == "classic"
    assert C.render(NOW).tobytes() == C.render(NOW, look="classic").tobytes()
    moon = C.render(NOW, look="moon")
    assert moon.size == (64, 64) and moon.tobytes() != C.render(NOW).tobytes()
    assert moon.tobytes() == LOOKS.render_scene(LOOKS.LOOKS["moon"], for_calendar(PLACE.local(NOW))).tobytes()


def test_the_moon_page_is_64x64_only():
    for size in ("small", "wide", "tall"):
        assert C.render(NOW, size=size, look="moon").tobytes() == C.render(NOW, size=size).tobytes()


def test_the_page_date_is_the_home_zones_not_utc():
    """19:00 Pacific on 19 Dec is already 20 Dec in UTC; the page says SAT DEC 19."""
    evening = dt.datetime(2026, 12, 20, 3, 0, tzinfo=dt.timezone.utc).timestamp()
    sc = for_calendar(PLACE.local(evening))
    assert (sc.page_top, sc.page_day) == ("SAT DEC", "19")
    assert C.render(evening, look="moon").tobytes() == C.render(NOW, look="moon").tobytes()
    assert C.render(NOW + 12 * 3600, look="moon").tobytes() != C.render(NOW, look="moon").tobytes()


def test_the_moon_is_where_livefeeds_puts_it_at_noon_of_the_home_date():
    sc = for_calendar(PLACE.local(NOW))
    assert sc.phase == LF.moon_phase(pacific_noon(dt.date(2026, 12, 19)))["age"] / LF.SYNODIC
    assert moonpage.percent_lit(0.5) == 100 and moonpage.percent_lit(0) == 0 and moonpage.percent_lit(0.25) == 50


def test_the_shown_key_follows_the_date_and_the_look():
    k = C._shown_key(NOW, "moon")
    assert C._shown_key(NOW + 60, "moon") == k
    assert C._shown_key(NOW + 12 * 3600, "moon") != k and C._shown_key(NOW, "classic") != k


def test_saved_look_falls_back_to_the_grid_when_it_is_no_longer_a_look():
    S.save({"calendar": {"look": "moon"}})
    assert C.load_look() == "moon"
    S.save({"calendar": {"look": "retired"}})
    assert C.load_look() == "classic"
    S.save({"calendar": "garbage"})
    assert C.load_look() == "classic"


def test_engine_sends_the_saved_look_and_redraws_when_it_changes_and_when_the_date_does(monkeypatch):
    async def go():
        sign = FakeSign()
        eng = C.CalendarEngine(sign, FakeAuto(), lambda: [])
        clock = {"t": NOW}
        monkeypatch.setattr(C.time, "time", lambda: clock["t"])
        S.save({"calendar": {"look": "moon"}})
        await eng.start()
        assert sign.sent[0].tobytes() == C.render(NOW, look="moon").tobytes()
        sign.resume_hint = eng.hint
        await eng.set_look("classic")
        assert len(sign.sent) == 2 and sign.sent[1].tobytes() == C.render(NOW).tobytes()
        assert C.load_look() == "classic"
        await eng.stop()
    asyncio.run(go())


def test_a_look_chosen_while_the_calendar_is_off_the_sign_is_saved_and_sends_nothing():
    async def go():
        sign = FakeSign()
        eng = C.CalendarEngine(sign, FakeAuto(), lambda: [])
        await eng.set_look("moon")
        assert sign.sent == [] and C.load_look() == "moon"
    asyncio.run(go())


def test_api_lists_the_looks_saves_one_and_refuses_another(app):
    st, r = asgi(app, "GET", "/api/calendar")
    assert r["looks"] == [{"id": "classic", "name": "Classic"}, {"id": "moon", "name": "Moon page"}] and r["look"] == "classic"
    st, r = asgi(app, "POST", "/api/calendar/look", {"look": "glass"})
    assert st == 422 and C.load_look() == "classic"
    st, r = asgi(app, "POST", "/api/calendar/look", {"look": "moon"})
    assert st == 200 and r["look"] == "moon" and C.load_look() == "moon"


def test_preview_png_takes_look_and_defaults_to_the_saved_one(app):
    grid = asgi(app, "GET", "/api/calendar/preview.png", query="scale=1&look=classic")[1]
    moon = asgi(app, "GET", "/api/calendar/preview.png", query="scale=1&look=moon")[1]
    assert grid != moon and Image.open(io.BytesIO(moon)).size == (64, 64)
    S.save({"calendar": {"look": "moon"}})
    assert asgi(app, "GET", "/api/calendar/preview.png", query="scale=1")[1] == moon
    assert asgi(app, "GET", "/api/calendar/preview.png", query="look=nope")[0] == 422
