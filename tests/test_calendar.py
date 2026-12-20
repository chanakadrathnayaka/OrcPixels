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
    assert st == 200 and set(r) == {"running", "error"}
    st, _ = asgi(app, "POST", "/api/calendar/source", {"url": "https://calendar.example.com/x.ics"})
    assert st in (404, 405) and not S.load().get("calendar_ics_url")


def test_preview_is_a_64x64_picture_scaled(app):
    st, png = asgi(app, "GET", "/api/calendar/preview.png", query="scale=2")
    assert st == 200 and Image.open(io.BytesIO(png)).size == (128, 128)
