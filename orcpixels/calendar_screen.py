"""Calendar screen for a 64x64 display: the current month as a grid with today boxed, and the
next two events below it. The events come from one calendar link (ICS / iCalendar, the "secret
address" Google, Outlook and Apple calendars each offer) that the person pastes in the Menu.

The link is a bearer secret, so it is stored in config/settings.json only and never returned
by the API or put in an error message. The feed refreshes every 15 minutes.

The ICS reader covers what those three services actually emit: folded lines, UTC / TZID /
floating / all-day times, RRULE (DAILY, WEEKLY, MONTHLY, YEARLY with INTERVAL, COUNT, UNTIL and
BYDAY / BYMONTHDAY), EXDATE, moved instances (RECURRENCE-ID) and cancelled events. Anything
else in the file is ignored.
"""
from __future__ import annotations

import asyncio
import calendar as _cal
import datetime as dt
import io
import logging
import re
import time
import unicodedata
import urllib.parse
from typing import Iterator, Optional

from PIL import Image, ImageDraw
from pydantic import BaseModel

from . import place as PLACE
from . import settings as S
from .sources import livefeeds as LF
from .tinyfont import draw_text, text_width
from .widget_sizes import FULL, normalise

log = logging.getLogger("orcpixels.calendar")

SETTING = "calendar_ics_url"
SIZE = (64, 64)
POLL_S = 900.0           # 15 minutes
LOOKAHEAD_DAYS = 400     # the next two events may be months away
MAX_EVENTS = 3000
MAX_LOOPS = 20000        # guard against a rule that never reaches the window

UTC = dt.timezone.utc

# Windows zone names, which Exchange / Outlook calendars put in TZID. Only the common ones;
# an unknown zone is read as the home time zone.
WINDOWS_ZONES = {
    "Pacific Standard Time": "America/Los_Angeles", "Mountain Standard Time": "America/Denver",
    "Central Standard Time": "America/Chicago", "Eastern Standard Time": "America/New_York",
    "Atlantic Standard Time": "America/Halifax", "Newfoundland Standard Time": "America/St_Johns",
    "Alaskan Standard Time": "America/Anchorage", "Hawaiian Standard Time": "Pacific/Honolulu",
    "US Mountain Standard Time": "America/Phoenix", "Canada Central Standard Time": "America/Regina",
    "GMT Standard Time": "Europe/London", "W. Europe Standard Time": "Europe/Berlin",
    "Romance Standard Time": "Europe/Paris", "Central Europe Standard Time": "Europe/Budapest",
    "Central European Standard Time": "Europe/Warsaw", "E. Europe Standard Time": "Europe/Bucharest",
    "FLE Standard Time": "Europe/Kiev", "Russian Standard Time": "Europe/Moscow",
    "India Standard Time": "Asia/Kolkata", "China Standard Time": "Asia/Shanghai",
    "Tokyo Standard Time": "Asia/Tokyo", "Korea Standard Time": "Asia/Seoul",
    "AUS Eastern Standard Time": "Australia/Sydney", "E. Australia Standard Time": "Australia/Brisbane",
    "New Zealand Standard Time": "Pacific/Auckland", "UTC": "UTC",
}
_WD = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}


# ------------------------------------------------------------------ reading ICS
def unfold(text: str) -> list[str]:
    """Content lines with RFC 5545 folds (a line break plus one space or tab) joined."""
    out: list[str] = []
    for raw in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if raw[:1] in (" ", "\t") and out:
            out[-1] += raw[1:]
        elif raw:
            out.append(raw)
    return out


def _split_unquoted(s: str, sep: str) -> list[str]:
    parts, cur, q = [], "", False
    for ch in s:
        if ch == '"':
            q = not q
        if ch == sep and not q:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
    parts.append(cur)
    return parts


def parse_line(line: str) -> tuple[str, dict[str, str], str]:
    """'DTSTART;TZID="X Y":2026...' -> ('DTSTART', {'TZID': 'X Y'}, '2026...')."""
    head, sep, value = "", "", ""
    q = False
    for i, ch in enumerate(line):
        if ch == '"':
            q = not q
        if ch == ":" and not q:
            head, value = line[:i], line[i + 1:]
            break
    else:
        return line.upper(), {}, ""
    bits = _split_unquoted(head, ";")
    params = {}
    for b in bits[1:]:
        k, _, v = b.partition("=")
        params[k.upper()] = v.strip('"')
    return bits[0].upper(), params, value


def unescape(v: str) -> str:
    return re.sub(r"\\([nN,;\\])", lambda m: "\n" if m.group(1) in "nN" else m.group(1), v)


_zone_cache: dict[str, Optional[dt.tzinfo]] = {}


def resolve_zone(tzid: str) -> Optional[dt.tzinfo]:
    """A tzinfo for a TZID, or None when it is unknown (the event is then read in the home zone)."""
    if tzid in _zone_cache:
        return _zone_cache[tzid]
    z: Optional[dt.tzinfo] = None
    for name in (tzid, WINDOWS_ZONES.get(tzid), tzid.lstrip("/")):
        if not name:
            continue
        if name == "UTC":
            z = UTC
            break
        try:
            from zoneinfo import ZoneInfo
            z = ZoneInfo(name)
            break
        except Exception:  # noqa: BLE001  (no tzdata on this machine, or no such zone)
            continue
    _zone_cache[tzid] = z
    return z


def parse_dt(value: str, params: dict[str, str]) -> tuple[dt.datetime, Optional[dt.tzinfo], bool]:
    """(wall-clock datetime, zone or None when floating, all_day)."""
    v = value.strip()
    if params.get("VALUE", "").upper() == "DATE" or re.fullmatch(r"\d{8}", v):
        d = dt.datetime.strptime(v[:8], "%Y%m%d")
        return d, None, True
    if v.endswith("Z"):
        return dt.datetime.strptime(v[:-1], "%Y%m%dT%H%M%S"), UTC, False
    naive = dt.datetime.strptime(v, "%Y%m%dT%H%M%S")
    tzid = params.get("TZID")
    return naive, (resolve_zone(tzid) if tzid else None), False


def parse_duration(v: str) -> dt.timedelta:
    m = re.fullmatch(r"([+-])?P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?", v.strip())
    if not m:
        return dt.timedelta(0)
    sign = -1 if m.group(1) == "-" else 1
    w, d, h, mi, s = (int(x or 0) for x in m.groups()[1:])
    return sign * dt.timedelta(weeks=w, days=d, hours=h, minutes=mi, seconds=s)


def home_ts(naive: dt.datetime) -> float:
    """A wall-clock time in the configured home zone as a timestamp."""
    t0 = naive.replace(tzinfo=UTC).timestamp()
    ts = t0 - PLACE.utc_offset_h(t0) * 3600
    return t0 - PLACE.utc_offset_h(ts) * 3600


def to_ts(naive: dt.datetime, zone: Optional[dt.tzinfo]) -> float:
    return home_ts(naive) if zone is None else naive.replace(tzinfo=zone).timestamp()


def parse_ics(text: str) -> list[dict]:
    """The VEVENTs of an ICS file as plain dicts. Raises ValueError when it is not a calendar."""
    if "BEGIN:VCALENDAR" not in text.upper():
        raise ValueError("the link did not return a calendar (ICS)")
    events: list[dict] = []
    cur: Optional[dict] = None
    depth = 0                       # inside a VALARM etc. inside the VEVENT
    for line in unfold(text):
        name, params, value = parse_line(line)
        if name == "BEGIN" and value.upper() == "VEVENT":
            cur, depth = {"exdates": [], "title": "", "status": ""}, 0
        elif cur is None:
            continue
        elif name == "BEGIN":
            depth += 1
        elif name == "END" and value.upper() == "VEVENT":
            if "start" in cur:
                events.append(cur)
            cur = None
        elif name == "END":
            depth -= 1
        elif depth:
            continue
        elif name == "SUMMARY":
            cur["title"] = unescape(value).strip()
        elif name == "UID":
            cur["uid"] = value.strip()
        elif name == "STATUS":
            cur["status"] = value.strip().upper()
        elif name == "DTSTART":
            try:
                cur["start"], cur["zone"], cur["allday"] = parse_dt(value, params)
            except ValueError:
                log.info("calendar: skipped an event with an unreadable start")
        elif name == "DTEND":
            try:
                cur["end"] = parse_dt(value, params)
            except ValueError:
                pass
        elif name == "DURATION":
            cur["duration"] = parse_duration(value)
        elif name == "RRULE":
            cur["rrule"] = dict(p.partition("=")[::2] for p in value.upper().split(";") if "=" in p)
        elif name == "EXDATE":
            for part in value.split(","):
                try:
                    n, z, ad = parse_dt(part, params)
                    cur["exdates"].append((n, z, ad))
                except ValueError:
                    pass
        elif name == "RECURRENCE-ID":
            try:
                cur["recurrence_id"] = parse_dt(value, params)
            except ValueError:
                pass
    return events


# ------------------------------------------------------------------ recurrence
def _byday(rule: dict) -> list[tuple[int, int]]:
    out = []
    for tok in (rule.get("BYDAY") or "").split(","):
        m = re.fullmatch(r"([+-]?\d{1,2})?(MO|TU|WE|TH|FR|SA|SU)", tok.strip())
        if m:
            out.append((int(m.group(1) or 0), _WD[m.group(2)]))
    return out


def _month_days(y: int, m: int, rule: dict, default_day: int) -> list[int]:
    """Days of one month an RRULE selects (BYMONTHDAY, BYDAY with or without a count, else the start's day)."""
    n = _cal.monthrange(y, m)[1]
    days: set[int] = set()
    bmd = [int(x) for x in (rule.get("BYMONTHDAY") or "").split(",") if x.strip().lstrip("-").isdigit()]
    for d in bmd:
        d = d if d > 0 else n + 1 + d
        if 1 <= d <= n:
            days.add(d)
    bd = _byday(rule)
    if bd:
        for k, wd in bd:
            same = [d for d in range(1, n + 1) if dt.date(y, m, d).weekday() == wd]
            if k == 0:
                days.update(same)
            elif 0 < k <= len(same):
                days.add(same[k - 1])
            elif k < 0 and -k <= len(same):
                days.add(same[k])
    if not bmd and not bd and default_day <= n:
        days.add(default_day)
    return sorted(days)


def occurrences(start: dt.datetime, rule: dict, limit: dt.datetime, until_ts: Optional[float],
                zone: Optional[dt.tzinfo]) -> Iterator[dt.datetime]:
    """Wall-clock starts of a repeating event, in order, from its first one up to `limit`.
    COUNT counts from the first (even before the window), as the standard says."""
    freq = rule.get("FREQ", "")
    interval = max(1, int(rule.get("INTERVAL") or 1))
    count = int(rule["COUNT"]) if (rule.get("COUNT") or "").isdigit() else None
    bd = _byday(rule)
    n = 0

    def gen() -> Iterator[dt.datetime]:
        if freq == "DAILY":
            d = start
            while d <= limit:        # also ends a rule whose BYDAY never matches (INTERVAL a multiple of 7)
                if not bd or d.weekday() in {wd for _, wd in bd}:
                    yield d
                d += dt.timedelta(days=interval)
        elif freq == "WEEKLY":
            wkst = _WD.get(rule.get("WKST", "MO"), 0)
            wds = sorted({wd for _, wd in bd} or {start.weekday()}, key=lambda w: (w - wkst) % 7)
            base = start.date() - dt.timedelta(days=(start.weekday() - wkst) % 7)
            while True:
                for wd in wds:
                    c = dt.datetime.combine(base + dt.timedelta(days=(wd - wkst) % 7), start.time())
                    if c >= start:
                        yield c
                base += dt.timedelta(weeks=interval)
        elif freq == "MONTHLY":
            idx = start.year * 12 + start.month - 1
            while True:
                y, m = divmod(idx, 12)
                if (y, m + 1) > (limit.year, limit.month):      # a rule such as the 6th Monday never matches
                    return
                for d in _month_days(y, m + 1, rule, start.day):
                    c = dt.datetime.combine(dt.date(y, m + 1, d), start.time())
                    if c >= start:
                        yield c
                idx += interval
        elif freq == "YEARLY":
            y = start.year
            months = [int(x) for x in (rule.get("BYMONTH") or "").split(",") if x.strip().isdigit()] or [start.month]
            while y <= limit.year:
                for m in sorted(months):
                    for d in _month_days(y, m, rule, start.day):
                        c = dt.datetime.combine(dt.date(y, m, d), start.time())
                        if c >= start:
                            yield c
                y += interval
        else:
            yield start

    for loops, c in enumerate(gen()):
        if c > limit or loops > MAX_LOOPS:
            return
        if until_ts is not None and to_ts(c, zone) > until_ts:
            return
        yield c
        n += 1
        if count is not None and n >= count:
            return


def _until_ts(rule: dict, zone: Optional[dt.tzinfo]) -> Optional[float]:
    u = rule.get("UNTIL")
    if not u:
        return None
    try:
        n, z, ad = parse_dt(u, {})
    except ValueError:
        return None
    if ad:
        return home_ts(n + dt.timedelta(days=1)) if zone is None else to_ts(n + dt.timedelta(days=1), zone)
    return to_ts(n, z if z is not None else zone)


def expand(raw: list[dict], lo: float, hi: float) -> list[dict]:
    """Every occurrence overlapping [lo, hi) as {title, start, end, allday, d0, d1}, by start.
    d0 / d1 are the first and last home-zone days (ISO) the event touches."""
    moved: set[tuple[str, float]] = set()
    for e in raw:
        if "recurrence_id" in e and e.get("uid"):
            n, z, _ = e["recurrence_id"]
            moved.add((e["uid"], to_ts(n, z if z is not None else e.get("zone"))))
    out: list[dict] = []

    def add(e: dict, s_wall: dt.datetime) -> None:
        zone, allday = e.get("zone"), e["allday"]
        if "end" in e:
            en, ez, _ = e["end"]
            dur = (en - e["start"]) if ez == zone or ez is None or zone is None else dt.timedelta(
                seconds=to_ts(en, ez) - to_ts(e["start"], zone))
        else:
            dur = e.get("duration") or (dt.timedelta(days=1) if allday else dt.timedelta(0))
        dur = max(dur, dt.timedelta(0))
        s_ts = to_ts(s_wall, zone)
        e_ts = to_ts(s_wall + dur, zone)
        if allday:
            d0, d1 = s_wall.date(), (s_wall + dur).date() - dt.timedelta(days=1)
            d1 = max(d0, d1)
        else:
            d0 = PLACE.local(s_ts).date()
            last = PLACE.local(e_ts - 1 if e_ts > s_ts else e_ts)
            d1 = max(d0, last.date())
        if s_ts >= hi or not (e_ts > lo or s_ts >= lo):      # overlaps [lo, hi); a zero-length event counts at its start
            return
        out.append({"title": e["title"], "start": s_ts, "end": max(e_ts, s_ts), "allday": allday,
                    "d0": d0.isoformat(), "d1": d1.isoformat()})

    limit_wall = dt.datetime.fromtimestamp(hi, UTC).replace(tzinfo=None) + dt.timedelta(days=2)
    for e in raw:
        if e.get("status") == "CANCELLED":
            continue
        e = {**e, "allday": e.get("allday", False)}
        if "recurrence_id" in e:
            add(e, e["start"])
            continue
        rule = e.get("rrule")
        if not rule:
            add(e, e["start"])
            continue
        ex = {to_ts(n, z if z is not None else e.get("zone")) for n, z, _ in e["exdates"]}
        ex_days = {n.date() for n, _, ad in e["exdates"] if ad}
        for s_wall in occurrences(e["start"], rule, limit_wall, _until_ts(rule, e.get("zone")), e.get("zone")):
            ts = to_ts(s_wall, e.get("zone"))
            if ts in ex or (e["allday"] and s_wall.date() in ex_days) or (e.get("uid"), ts) in moved:
                continue
            add(e, s_wall)
    out.sort(key=lambda x: (x["start"], x["title"]))
    return out[:MAX_EVENTS]


def window(now: float) -> tuple[float, float]:
    """From the first day of this month (so the grid can mark past days) to a year and a bit ahead."""
    d = PLACE.local(now)
    first = dt.datetime(d.year, d.month, 1)
    return home_ts(first), now + LOOKAHEAD_DAYS * 86400


def upcoming(events: list[dict], now: float, n: int = 2) -> list[dict]:
    """The next n events: not yet over, soonest first."""
    return [e for e in events if e["end"] > now or (e["end"] == e["start"] and e["start"] >= now)][:n]


# ------------------------------------------------------------------ the feed
def _ics_url() -> str:
    return str(S.load().get(SETTING) or "").strip()


def normalise_url(url: str) -> str:
    """http(s) link; webcal:// (what Apple and Outlook hand out) is the same address over https."""
    u = (url or "").strip()
    if u.lower().startswith("webcal://"):
        u = "https://" + u[9:]
    p = urllib.parse.urlsplit(u)
    if p.scheme not in ("http", "https") or not p.netloc:
        raise ValueError("paste the calendar's ICS link (it starts with https:// or webcal://)")
    return u


def redact(msg: str, *links: str) -> str:
    """Error text with every form of the secret link (as pasted, and as requested) hidden."""
    for u in sorted({x for x in links if x}, key=len, reverse=True):
        msg = msg.replace(u, "(link)")
    return msg


def host_of(url: str) -> str:
    return urllib.parse.urlsplit(url).hostname or ""


class IcsFeed(LF.Feed):
    key, title = "calendar", "Calendar (ICS link)"
    source = "Your calendar's ICS link"
    poll_s = POLL_S

    @property
    def url(self) -> str:  # type: ignore[override]
        return host_of(_ics_url())

    def fetch(self) -> dict:
        link = _ics_url()
        if not link:
            raise LF.SetupNeeded("no calendar link", ("CALENDAR", "PASTE YOUR LINK"))
        try:
            data = self.get(normalise_url(link), {"Accept": "text/calendar, */*;q=0.5"})
            return build_reading(data.decode("utf-8-sig", "replace"), time.time())
        except Exception as e:  # noqa: BLE001
            raise RuntimeError(f"{type(e).__name__}: {redact(str(e), link, normalise_url(link))}") from None


def build_reading(text: str, now: float) -> dict:
    lo, hi = window(now)
    events = expand(parse_ics(text), lo, hi)
    return {"events": events, "at": now}


# ------------------------------------------------------------------ drawing
BLACK = (0, 0, 0)
HEAD = (255, 255, 255)
WDAY = (120, 130, 150)
DAY = (190, 196, 208)
DAY_OFF = (120, 126, 140)
MARK = (80, 220, 255)       # a day with an event
TODAY = (255, 176, 32)      # box round today
EVT1 = (255, 255, 255)
EVT2 = (170, 178, 190)
RULE = (45, 50, 62)

COL_W, ROW_H = 9, 6
GRID_X, GRID_Y = 0, 15


def clean(title: str) -> str:
    """Upper-case ASCII the 3x5 font can draw: accents dropped, anything else a space."""
    t = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", re.sub(r"[^A-Za-z0-9 .:/+%!,'()*#=&_<>-]", " ", t)).strip().upper()


def fit(text: str, width: int) -> str:
    while text and text_width(text) > width:
        text = text[:-1]
    return text.rstrip()


def _clock(ts: float) -> str:
    d = PLACE.local(ts)
    h = d.hour % 12 or 12
    m = "" if d.minute == 0 else f":{d.minute:02d}"
    return f"{h}{m}{'A' if d.hour < 12 else 'P'}"


def event_parts(e: dict, today: dt.date) -> tuple[str, str]:
    """('19 3P', 'TITLE'): day of the month and start time, then the title; other months say '1/5'
    and all-day events have no time."""
    first = max(dt.date.fromisoformat(e["d0"]), today)       # an event already running counts from today
    day = f"{first.day}" if (first.year, first.month) == (today.year, today.month) else f"{first.month}/{first.day}"
    when = "" if e["allday"] or dt.date.fromisoformat(e["d0"]) < today else " " + _clock(e["start"])
    return day + when, clean(e["title"]) or "EVENT"


def event_line(e: dict, today: dt.date) -> str:
    """'19 3P TITLE' (day of the month, start time, title); other months say '1/5'; all-day has no time."""
    head, title = event_parts(e, today)
    return f"{head} {title}"


def event_days(events: list[dict], year: int, month: int) -> set[int]:
    days: set[int] = set()
    first, last = dt.date(year, month, 1), dt.date(year, month, _cal.monthrange(year, month)[1])
    for e in events:
        d0, d1 = dt.date.fromisoformat(e["d0"]), dt.date.fromisoformat(e["d1"])
        d = max(d0, first)
        while d <= min(d1, last):
            days.add(d.day)
            d += dt.timedelta(days=1)
    return days


PITCH_X = 4                  # the 32-px month grid: a 3-px block per day, one pixel between


def _mini_grid(img: Image.Image, today: dt.date, marked: set[int], x0: int, y0: int, pitch_y: int) -> None:
    """The month as small blocks (no digits fit 32 px): today orange, days with events blue."""
    px = img.load()
    first_col = (dt.date(today.year, today.month, 1).weekday() + 1) % 7
    for day in range(1, _cal.monthrange(today.year, today.month)[1] + 1):
        row, col = divmod(first_col + day - 1, 7)
        colour = TODAY if day == today.day else MARK if day in marked else DAY_OFF if col in (0, 6) else DAY
        for dx in range(3):
            for dy in range(pitch_y - 1):
                px[x0 + col * PITCH_X + dx, y0 + row * pitch_y + dy] = colour


def _weekday_row(img: Image.Image, x0: int, y: int) -> None:
    for c, ch in enumerate("SMTWTFS"):
        draw_text(img, x0 + c * PITCH_X, y, ch, WDAY)


def _event_pair(img: Image.Image, e: dict, today: dt.date, x: int, y: int, width: int, colour) -> None:
    head, title = event_parts(e, today)
    draw_text(img, x, y, fit(head, width), colour)
    draw_text(img, x, y + 6, fit(title, width), colour)


def _render_sized(events: list[dict], now: float, w: int, h: int) -> Image.Image:
    img = Image.new("RGB", (w, h), BLACK)
    today = PLACE.local(now).date()
    head = today.strftime("%b %Y").upper()
    marked = event_days(events, today.year, today.month)
    nxt = upcoming(events, now)
    if (w, h) == (32, 32):                            # month, blocks, then the next event on one line
        draw_text(img, (w - text_width(head)) // 2, 1, head, HEAD)
        _mini_grid(img, today, marked, 2, 8, 3)
        line = event_line(nxt[0], today) if nxt else "NONE"
        draw_text(img, 1, 26, fit(line, 30), EVT1 if nxt else EVT2)
    elif (w, h) == (64, 32):                          # grid left, the next two events right
        draw_text(img, (32 - text_width(head)) // 2, 1, head, HEAD)
        _weekday_row(img, 2, 7)
        _mini_grid(img, today, marked, 2, 13, 3)
        ImageDraw.Draw(img).line((32, 1, 32, 30), fill=RULE)
        if not nxt:
            draw_text(img, 35, 12, "NO", EVT2)
            draw_text(img, 35, 18, "EVENTS", EVT2)
        for i, e in enumerate(nxt):
            _event_pair(img, e, today, 35, 2 + i * 15, 28, EVT1 if i == 0 else EVT2)
    else:                                             # 32x64: grid on top, events under it
        draw_text(img, (w - text_width(head)) // 2, 1, head, HEAD)
        _weekday_row(img, 2, 7)
        _mini_grid(img, today, marked, 2, 13, 4)
        ImageDraw.Draw(img).line((0, 38, w - 1, 38), fill=RULE)
        if not nxt:
            draw_text(img, 1, 40, "NO", EVT2)
            draw_text(img, 1, 46, "EVENTS", EVT2)
        for i, e in enumerate(nxt):
            _event_pair(img, e, today, 1, 40 + i * 12, 30, EVT1 if i == 0 else EVT2)
    return img


def render(events: list[dict], now: float, size=FULL) -> Image.Image:
    """The 64x64 frame: month and year, weekday letters, the grid (Sunday first, today boxed,
    days with events in blue), and the next two events."""
    w, h = normalise(size)
    if (w, h) != FULL:
        return _render_sized(events, now, w, h)
    img = Image.new("RGB", SIZE, BLACK)
    d = ImageDraw.Draw(img)
    today = PLACE.local(now).date()
    head = f"{_cal.month_name[today.month]} {today.year}".upper()
    draw_text(img, (64 - text_width(head)) // 2, 1, head, HEAD)
    for c, ch in enumerate("SMTWTFS"):
        draw_text(img, GRID_X + c * COL_W + 3, 8, ch, WDAY)
    marked = event_days(events, today.year, today.month)
    first_col = (dt.date(today.year, today.month, 1).weekday() + 1) % 7      # Sunday = 0
    for day in range(1, _cal.monthrange(today.year, today.month)[1] + 1):
        row, col = divmod(first_col + day - 1, 7)
        x0, y = GRID_X + col * COL_W, GRID_Y + row * ROW_H
        s = str(day)
        colour = MARK if day in marked else (DAY_OFF if col in (0, 6) else DAY)
        draw_text(img, x0 + (1 if len(s) == 2 else 3), y, s, EVT1 if day == today.day else colour)
        if day == today.day:
            d.rectangle((x0, y - 1, x0 + 8, y + 5), outline=TODAY)
    d.line((0, 51, 63, 51), fill=RULE)
    nxt = upcoming(events, now)
    if not nxt:
        draw_text(img, 1, 54, "NO EVENTS", EVT2)
    for i, e in enumerate(nxt):
        draw_text(img, 1, 53 + i * 6, fit(event_line(e, today), 62), EVT1 if i == 0 else EVT2)
    return img


def preview_png(events: list[dict], now: float, scale: int = 4) -> bytes:
    img = render(events, now).resize((64 * scale, 64 * scale), Image.Resampling.NEAREST)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _shown_key(events: list[dict], now: float) -> tuple:
    """What the frame depends on: when this changes the sign needs a new picture."""
    today = PLACE.local(now).date()
    return (today, tuple(event_line(e, today) for e in upcoming(events, now)),
            tuple(sorted(event_days(events, today.year, today.month))))


# ------------------------------------------------------------------ on the sign
class CalendarEngine:
    """Keeps the calendar picture on the sign, redrawn when the date or the events change.
    It stands down when anything else takes the sign."""

    def __init__(self, sign, auto, live_engines, feed=None):
        self.sign, self.auto, self.live_engines = sign, auto, live_engines
        self.feed = feed or IcsFeed()
        self.task: Optional[asyncio.Task] = None
        self.hint: Optional[dict] = None
        self.resend = False
        self.error: Optional[str] = None
        self.shown: Optional[tuple] = None

    @property
    def running(self) -> bool:
        return self.task is not None and not self.task.done() and not self.taken_over()

    def events(self) -> Optional[list[dict]]:
        return self.feed.value["events"] if self.feed.usable else None

    async def start(self) -> None:
        await self.stop()
        await self.feed.refresh(force=True)
        if self.events() is None:
            raise ValueError(self.feed.error or "no calendar yet")
        for live in self.live_engines():
            if live.enabled:
                await live.stop()
                live.stopped_reason = "calendar started"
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
        ev, now = self.events(), time.time()
        if ev is None:
            raise ValueError("no calendar yet")
        await self.sign.send_image(render(ev, now))
        self.hint = {"kind": "calendar", "name": "calendar"}
        self.sign.resume_hint = self.hint
        self.sign.set_showing("calendar", "calendar")
        self.shown = _shown_key(ev, now)
        self.resend = False

    def taken_over(self) -> bool:
        return (self.sign.resume_hint is not self.hint or self.auto.enabled
                or any(x.enabled for x in self.live_engines()))

    async def _loop(self) -> None:
        while True:
            await asyncio.sleep(1.0 if self.resend else 30.0)
            if self.taken_over():
                log.info("calendar: sign taken over, stopping")
                return
            await self.feed.refresh()            # due-based: at most one fetch per 15 minutes
            ev = self.events()
            if ev is None:
                continue
            if not (self.resend or _shown_key(ev, time.time()) != self.shown):
                continue
            if not self.sign.connected:
                self.resend = True               # redraw as soon as the link is back
                continue
            try:
                await self._show()
                self.error = None
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001
                self.error = f"{type(e).__name__}: {e}"[:200]
                log.warning("calendar send failed: %s", e)
                self.resend = True


class SourceReq(BaseModel):      # module level: FastAPI cannot resolve a model defined inside install()
    url: str = ""


def install(app, sign, auto, live_engines) -> CalendarEngine:
    from fastapi import HTTPException, Query
    from fastapi.responses import Response
    eng = CalendarEngine(sign, auto, live_engines)
    app.state.calendar = eng

    def state() -> dict:
        ev, now = eng.events(), time.time()
        today = PLACE.local(now).date()
        nxt = [{"line": event_line(e, today), "title": e["title"], "start": e["start"], "allday": e["allday"]}
               for e in upcoming(ev or [], now)]
        link = _ics_url()
        return {"configured": bool(link), "host": host_of(link), "ready": ev is not None, "next": nxt,
                "running": eng.running, "error": eng.error or eng.feed.error, "refresh_minutes": int(POLL_S // 60),
                "updated": eng.feed.ok_at}

    @app.get("/api/calendar")
    async def get_calendar():
        await eng.feed.refresh()
        return state()

    @app.post("/api/calendar/source")
    async def set_source(r: SourceReq):
        """Save the ICS link after reading it once; an unreadable link is not saved."""
        raw = url = r.url.strip()
        if not url:
            await eng.stop()
            S.save({SETTING: ""})
            eng.feed.value = eng.feed.ok_at = None
            return state()
        try:
            url = normalise_url(url)
            data = await asyncio.to_thread(LF.HTTP, url, {"Accept": "text/calendar, */*;q=0.5"}, LF.HTTP_TIMEOUT_S)
            reading = build_reading(data.decode("utf-8-sig", "replace"), time.time())
        except Exception as e:  # noqa: BLE001
            raise HTTPException(422, f"could not read that link: {redact(str(e), raw, url)[:160]}")
        S.save({SETTING: url})
        eng.feed.value, eng.feed.ok_at, eng.feed.attempt_at = reading, time.time(), time.time()
        eng.feed.error, eng.feed.fails = None, 0
        eng.resend = True
        return state()

    @app.post("/api/calendar/show")
    async def show_calendar():
        if tuple(int(v) for v in (sign.state.width, sign.state.height)) != SIZE:
            raise HTTPException(409, "the calendar screen is drawn for 64x64 displays only")
        from .activity import labelled
        with labelled("calendar"):
            try:
                await eng.start()
            except ValueError as e:
                raise HTTPException(502, str(e))
            except Exception as e:  # noqa: BLE001
                raise HTTPException(502, f"could not send the calendar: {type(e).__name__}: {e}")
        return state()

    @app.post("/api/calendar/stop")
    async def stop_calendar():
        await eng.stop()
        return state()

    @app.get("/api/calendar/preview.png")
    async def preview(scale: int = Query(4, ge=1, le=8)):
        await eng.feed.refresh()
        ev = eng.events()
        if ev is None:
            raise HTTPException(409, eng.feed.error or "no calendar yet")
        return Response(preview_png(ev, time.time(), scale), media_type="image/png",
                        headers={"Cache-Control": "no-store"})

    return eng
