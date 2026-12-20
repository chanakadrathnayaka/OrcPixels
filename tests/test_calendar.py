"""Calendar screen. Intent (captain): a Calendar Menu screen showing a 64x64 month grid with
today boxed and the next two events, from a calendar link the person picks (ICS), refreshed
every 15 minutes, tested on real-format fixtures.

Fixtures (tests/fixtures/calendar): google_holidays_canada.ics is a trimmed copy of Google's
public Canadian holidays calendar as served; google_private, outlook and apple follow what
those services write (Google RECURRENCE-ID moves and EXDATE, Exchange Windows zone names and
VALARMs, Apple monthly BYDAY and UNTIL), with invented events. "Now" is Sat 2026-12-19 12:00
Pacific (20:00 UTC) and the home zone is the suite's us-pacific."""
import asyncio
import datetime as dt
import io
import time
from pathlib import Path

import pytest
from PIL import Image

from orcpixels import calendar_screen as C
from orcpixels import settings as S
from tests.test_routes_http import asgi

FIX = Path(__file__).parent / "fixtures/calendar"
NOW = dt.datetime(2026, 12, 19, 20, 0, tzinfo=dt.timezone.utc).timestamp()
SECRET = "https://calendar.example.com/ical/abc123SECRETtoken/basic.ics"


def utc(*a) -> float:
    return dt.datetime(*a, tzinfo=dt.timezone.utc).timestamp()


def events(name: str, now: float = NOW) -> list[dict]:
    return C.build_reading((FIX / name).read_text(encoding="utf-8"), now)["events"]


def lines(evs, n=2, now=NOW):
    today = C.PLACE.local(now).date()
    return [C.event_line(e, today) for e in C.upcoming(evs, now, n)]


# ------------------------------------------------------------------ reading the formats
def test_google_private_calendar_next_events_by_hand():
    evs = events("google_private.ics")
    nxt = C.upcoming(evs, NOW, 6)
    # Mon 21 standup is an EXDATE; Wed 23's moved to 14:00 by a RECURRENCE-ID; cancelled lunch and
    # yesterday's call are gone.
    assert [e["start"] for e in nxt] == [utc(2026, 12, 21, 18), utc(2026, 12, 23, 22), utc(2026, 12, 24, 8),
                                         utc(2026, 12, 25, 17, 30), utc(2026, 12, 28, 17, 30),
                                         utc(2026, 12, 30, 17, 30)]
    assert [e["title"] for e in nxt][:3] == [
        "Dentist, Dr. Lee with a rather long appointment name that the sign will have to cut",
        "Team standup", "Christmas Eve dinner"]
    assert nxt[2]["allday"] and (nxt[2]["d0"], nxt[2]["d1"]) == ("2026-12-24", "2026-12-24")
    assert not any(e["title"] in ("Cancelled lunch", "Yesterday's call") for e in nxt)


def test_weekly_event_keeps_its_wall_clock_time_across_the_spring_clock_change():
    evs = events("google_private.ics")
    mon = [e for e in evs if e["title"] == "Team standup" and e["d0"] == "2027-03-15"]
    assert [e["start"] for e in mon] == [utc(2027, 3, 15, 16, 30)]      # 9:30 PDT, not 9:30 PST (17:30Z)


def test_outlook_windows_zone_names_alarms_and_counted_weekly_rule():
    evs = events("outlook.ics")
    review = [e for e in evs if e["title"] == "Quarterly review"]
    assert [(e["start"], e["end"]) for e in review] == [(utc(2026, 12, 22, 21), utc(2026, 12, 22, 22))]
    demos = [e["start"] for e in evs if e["title"] == "Sprint demo"]
    assert demos == [utc(2026, 12, 11), utc(2026, 12, 18), utc(2026, 12, 25)]      # COUNT=3: Dec 10, 17, 24 at 16:00 PST
    closed = [e for e in evs if e["title"] == "Office closed"][0]
    assert (closed["d0"], closed["d1"]) == ("2026-12-28", "2026-12-30")     # DTEND 31st is exclusive


def test_apple_monthly_second_tuesday_until_and_yearly_birthday():
    evs = events("apple.ics")
    club = [e["start"] for e in evs if e["title"] == "Book club"]
    # 2nd Tuesdays 19:00 PST: Dec 8 (Dec 9 03:00Z), Jan 12, Feb 9; UNTIL 15 Feb stops Mar 9
    assert club == [utc(2026, 12, 9, 3), utc(2027, 1, 13, 3), utc(2027, 2, 10, 3)]
    bday = [e for e in evs if e["title"] == "Mum's birthday"]
    assert [e["d0"] for e in bday][:2] == ["2027-01-05", "2028-01-05"]
    assert lines(evs, 1) == ["19 5P DINNER AT THE CAFE"]       # accents dropped for the 3x5 font


def test_google_public_holidays_as_served():
    evs = events("google_holidays_canada.ics")
    assert [e["title"] for e in C.upcoming(evs, NOW, 3)] == [
        "Christmas Eve", "Christmas Day (regional holiday)", "Boxing Day / Christmas Holiday (regional holiday)"]
    assert lines(evs) == ["24 CHRISTMAS EVE", "25 CHRISTMAS DAY (REGIONAL HOLIDAY)"]


RULES = """BEGIN:VCALENDAR
BEGIN:VEVENT
UID:{uid}
DTSTART;TZID=America/Los_Angeles:{start}
DTEND;TZID=America/Los_Angeles:{end}
RRULE:{rule}
SUMMARY:{uid}
END:VEVENT
END:VCALENDAR
"""


def days_of(rule, start="20261201T100000", end="20261201T110000", n=4):
    text = RULES.format(uid="r", start=start, end=end, rule=rule)
    evs = C.expand(C.parse_ics(text), utc(2026, 12, 1), utc(2027, 12, 1))
    return [e["d0"] for e in evs][:n]


def test_recurrence_rules_beyond_the_fixtures():
    assert days_of("FREQ=WEEKLY;INTERVAL=2;WKST=MO;BYDAY=TU") == ["2026-12-01", "2026-12-15", "2026-12-29", "2027-01-12"]
    assert days_of("FREQ=MONTHLY;BYDAY=-1FR", "20261225T100000", "20261225T110000", 3) == [
        "2026-12-25", "2027-01-29", "2027-02-26"]
    assert days_of("FREQ=MONTHLY", "20261231T100000", "20261231T110000", 3) == [   # no 31st in February or April
        "2026-12-31", "2027-01-31", "2027-03-31"]
    assert days_of("FREQ=DAILY;COUNT=3") == ["2026-12-01", "2026-12-02", "2026-12-03"]


def test_a_rule_that_never_matches_ends_instead_of_hanging():
    assert days_of("FREQ=MONTHLY;BYDAY=6MO") == []


def test_unknown_zone_is_read_in_the_home_zone_and_a_truncated_file_still_reads():
    text = ("BEGIN:VCALENDAR\nBEGIN:VEVENT\nUID:u\nDTSTART;TZID=Mars/Olympus:20261220T120000\n"
            "SUMMARY:Floating\nEND:VEVENT\nBEGIN:VEVENT\nUID:v\nDTSTART:20261221T")      # cut off mid-event
    evs = C.build_reading(text, NOW)["events"]
    assert [(e["title"], e["start"]) for e in evs] == [("Floating", utc(2026, 12, 20, 20))]    # noon Pacific


def test_something_that_is_not_a_calendar_is_refused():
    with pytest.raises(ValueError, match="did not return a calendar"):
        C.parse_ics("<html><body>Sign in to continue</body></html>")


# ------------------------------------------------------------------ the picture
def px(img, color):
    return {(x, y) for x in range(64) for y in range(64) if img.getpixel((x, y)) == color}


def test_month_grid_has_today_boxed_in_the_right_cell_and_event_days_marked():
    img = C.render(events("google_private.ics"), NOW)
    assert img.size == (64, 64)
    # December 2026 starts on a Tuesday (column 2); the 19th is a Saturday on grid row 2
    x0, y = 6 * C.COL_W, C.GRID_Y + 2 * C.ROW_H
    box = px(img, C.TODAY)
    assert box == {(x, yy) for x in range(x0, x0 + 9) for yy in range(y - 1, y + 6)
                   if x in (x0, x0 + 8) or yy in (y - 1, y + 5)}
    marked_cols = {x // C.COL_W for x, yy in px(img, C.MARK)}
    assert marked_cols == {1, 3, 4, 5}              # Mon, Wed, Thu (24th), Fri; no event falls on a weekend


def test_next_two_events_sit_below_the_grid_and_the_header_names_the_month():
    img = C.render(events("google_private.ics"), NOW)
    first, second = px(img, C.EVT1), px(img, C.EVT2)
    assert {y for _, y in first if y > 51} <= set(range(53, 58))
    assert {y for _, y in second} <= set(range(59, 64))
    assert any(y < 7 for _, y in px(img, C.HEAD))           # DECEMBER 2026
    assert max(x for x, _ in first | second) <= 62          # long title cut to the width
    assert all(img.getpixel((x, 51)) == C.RULE for x in range(64))


def test_six_row_month_keeps_today_box_off_the_event_area():
    now = dt.datetime(2026, 8, 31, 20, 0, tzinfo=dt.timezone.utc).timestamp()      # Aug 2026 starts on a Saturday
    img = C.render([], now)
    box = px(img, C.TODAY)
    assert max(y for _, y in box) == C.GRID_Y + 5 * C.ROW_H + 5 and max(y for _, y in box) < 51
    assert {y for _, y in px(img, C.EVT2)} <= set(range(53, 64)) and px(img, C.EVT2)      # "NO EVENTS"


def test_title_the_font_cannot_draw_still_shows_as_an_event():
    ev = {"title": "\u4f1a\u8b70", "start": NOW + 3600, "end": NOW + 7200, "allday": False,
          "d0": "2026-12-19", "d1": "2026-12-19"}
    assert lines([ev], 1) == ["19 1P EVENT"]


# ------------------------------------------------------------------ the 15-minute feed
@pytest.fixture
def link(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "PATH", tmp_path / "settings.json")
    S.save({C.SETTING: SECRET})
    calls = []

    def http(url, headers, timeout):
        calls.append(url)
        return (FIX / "google_private.ics").read_bytes()
    monkeypatch.setattr(C.LF, "HTTP", http)
    return calls


def test_feed_fetches_at_most_once_in_fifteen_minutes(link):
    f = C.IcsFeed()

    async def go():
        assert await f.refresh() and not await f.refresh() and not await f.refresh()
        f.attempt_at -= C.POLL_S - 5
        assert not await f.refresh()                     # 14 min 55 s since the last fetch
        f.attempt_at -= 10
        assert await f.refresh()
    asyncio.run(go())
    assert link == [SECRET, SECRET] and C.POLL_S == 15 * 60 and f.value["events"]


def test_webcal_link_is_fetched_over_https(link):
    S.save({C.SETTING: "webcal://p01-caldav.example.com/published/abc"})
    asyncio.run(C.IcsFeed().refresh())
    assert link == ["https://p01-caldav.example.com/published/abc"]


def test_failed_fetch_keeps_last_events_and_never_shows_the_link(link, monkeypatch):
    f = C.IcsFeed()
    asyncio.run(f.refresh())
    good = f.value

    def boom(url, headers, timeout):
        raise OSError(f"timed out reaching {url}")
    monkeypatch.setattr(C.LF, "HTTP", boom)
    asyncio.run(f.refresh(force=True))
    assert f.value is good and f.usable and f.error and "abc123SECRETtoken" not in f.error
    assert "(link)" in f.error


def test_webcal_link_is_hidden_in_errors_that_quote_the_https_address(link, monkeypatch):
    S.save({C.SETTING: "webcal://p01-caldav.example.com/published/SECRETwebcalTOKEN"})

    def boom(url, headers, timeout):
        raise OSError(f"timed out reaching {url}")
    monkeypatch.setattr(C.LF, "HTTP", boom)
    f = C.IcsFeed()
    asyncio.run(f.refresh())
    assert f.error and "SECRETwebcalTOKEN" not in f.error and "(link)" in f.error


def test_daily_rule_whose_weekday_never_matches_ends_instead_of_spinning():
    # every 7th day from a Tuesday is always a Tuesday, so BYDAY=MO matches nothing
    assert days_of("FREQ=DAILY;INTERVAL=7;BYDAY=MO") == []


# ------------------------------------------------------------------ on the sign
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


class StubFeed(C.IcsFeed):
    def fetch(self):
        return C.build_reading((FIX / "google_private.ics").read_text(), time.time())


def test_engine_shows_the_calendar_and_knows_when_the_picture_is_out_of_date():
    async def go():
        sign = FakeSign()
        eng = C.CalendarEngine(sign, FakeAuto(), lambda: [], feed=StubFeed())
        await eng.start()
        assert len(sign.sent) == 1 and sign.sent[0].size == (64, 64) and sign.showing == ("calendar", "calendar") and eng.running
        sign.resume_hint = {"kind": "text"}                    # something else takes the sign
        assert eng.taken_over() and not eng.running
        await eng.stop()
    asyncio.run(go())


def test_picture_changes_with_the_date_and_with_the_events_but_not_otherwise():
    evs = events("google_private.ics")
    k = C._shown_key(evs, NOW)
    assert C._shown_key(evs, NOW + 60) == k                              # same day, same events
    assert C._shown_key(evs, NOW + 12 * 3600) != k                       # Sunday: today's box moves
    assert C._shown_key(evs[:1], NOW) != k                               # events changed
    after_dentist = utc(2026, 12, 21, 19, 30)
    assert C._shown_key(evs, after_dentist) != C._shown_key(evs, utc(2026, 12, 21, 17))   # next-two list moved on


# ------------------------------------------------------------------ routes
@pytest.fixture
def app(link, tmp_path, monkeypatch):
    from orcpixels.web import create_app
    S.save({C.SETTING: ""})
    return create_app(address=None)


def test_saving_a_link_reads_it_first_and_the_api_never_returns_it(app, link, monkeypatch):
    st, r = asgi(app, "POST", "/api/calendar/source", {"url": "  not a link "})
    assert st == 422 and "ics link" in r["detail"].lower()
    monkeypatch.setattr(C.LF, "HTTP", lambda *a: b"<html>login</html>")
    st, r = asgi(app, "POST", "/api/calendar/source", {"url": SECRET})
    assert st == 422 and "abc123SECRETtoken" not in str(r) and not S.load().get(C.SETTING)
    monkeypatch.setattr(C.LF, "HTTP", lambda *a: (FIX / "google_private.ics").read_bytes())
    st, r = asgi(app, "POST", "/api/calendar/source", {"url": SECRET})
    assert st == 200 and r["configured"] and r["host"] == "calendar.example.com"
    assert S.load()[C.SETTING] == SECRET
    st, r = asgi(app, "GET", "/api/calendar")
    assert st == 200 and r["ready"] and len(r["next"]) <= 2 and "abc123SECRETtoken" not in str(r)


def test_preview_is_a_64x64_picture_scaled_and_needs_a_calendar(app, monkeypatch):
    st, _ = asgi(app, "GET", "/api/calendar/preview.png")
    assert st == 409
    monkeypatch.setattr(C.LF, "HTTP", lambda *a: (FIX / "google_private.ics").read_bytes())
    asgi(app, "POST", "/api/calendar/source", {"url": SECRET})
    st, png = asgi(app, "GET", "/api/calendar/preview.png", query="scale=2")
    assert st == 200 and Image.open(io.BytesIO(png)).size == (128, 128)
