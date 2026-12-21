"""What a look draws: the reading and the time, reduced to the few things the designs use."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Optional

from .canvas import DARK_COLON, text_w
from .sky import design_hour, is_night, moon_phase_now, next_sun_event, slot_start

# The eight conditions the weather screen knows (weather.CONDITIONS) -> what the cards draw.
# wx is the card's sky key; sun says whether a cloudy sky shows the sun, fog adds the mist layer.
SKIES = {
    "sunny": dict(wx="sun", sun=True, fog=False, word="SUNNY"),
    "clear night": dict(wx="sun", sun=True, fog=False, word="CLEAR"),
    "partly cloudy": dict(wx="cloud", sun=True, fog=False, word="PARTLY"),
    "cloudy": dict(wx="cloud", sun=False, fog=False, word="CLOUDY"),
    "fog": dict(wx="cloud", sun=False, fog=True, word="FOG"),
    "rain": dict(wx="rain", sun=False, fog=False, word="RAIN"),
    "snow": dict(wx="snow", sun=False, fog=False, word="SNOW"),
    "thunderstorm": dict(wx="storm", sun=False, fog=False, word="STORM"),
}
# hourly forecast condition -> the small icon of the card
ICONS = {"sunny": "sun", "clear night": "sun", "partly cloudy": "cloud", "cloudy": "cloud", "fog": "cloud",
         "rain": "rain", "snow": "snow", "thunderstorm": "storm"}


@dataclass
class Scene:
    h: float                                  # design hour, 0..24
    condition: str
    t: int
    feels: Optional[int] = None
    high: Optional[int] = None
    low: Optional[int] = None
    hourly: Optional[list] = None             # four (temp, condition) pairs, either may be None
    phase: float = 0.5                        # moon: 0 new .. 0.5 full
    hour: int = 12                            # the wall clock, for the clock looks
    minute: int = 0
    h24: bool = True
    date: Optional[str] = None                # "SUN 20 DEC", None hides it
    page_top: Optional[str] = None            # the calendar page's header, "SUN DEC"
    page_day: Optional[str] = None            # and its big day number, "20"
    next_sun: Optional[tuple] = None          # ("RISE" or "SET", hour, minute): the home's next sun event
    sky: dict = field(init=False)

    def __post_init__(self) -> None:
        self.sky = SKIES[self.condition]

    @property
    def night(self) -> bool:
        return is_night(self.h)

    @property
    def word(self) -> str:
        """SUNNY by day and CLEAR at night, whichever of the two clear conditions was reported."""
        if self.sky["wx"] == "sun":
            return "CLEAR" if self.night else "SUNNY"
        return self.sky["word"]


def for_reading(reading: dict, now: dt.datetime) -> Scene:
    """The scene for a weather reading at local time `now`, the sky taken at the quarter hour."""
    slot = slot_start(now)
    hourly = reading.get("hourly")
    return Scene(h=design_hour(slot), condition=reading["condition"], t=reading["temp_c"],
                 feels=reading.get("feels_c"), high=reading.get("high_c"), low=reading.get("low_c"),
                 hourly=[(x.get("temp_c"), x.get("condition")) for x in hourly] if hourly else None,
                 phase=moon_phase_now(slot), hour=now.hour, minute=now.minute)


def for_clock(now: dt.datetime, condition: str, h24: bool, show_date: bool) -> Scene:
    """The scene for a clock look: the sky and moon are taken at the start of the minute (the clock is
    sent once a minute, and the stage re-sends whenever its picture changes), `condition` only tints
    it."""
    now = now.replace(second=0, microsecond=0)
    return Scene(h=design_hour(now), condition=condition, t=0, phase=moon_phase_now(now), hour=now.hour,
                 minute=now.minute, h24=h24, next_sun=next_sun_event(now),
                 date=f"{now.strftime('%a').upper()} {now.day} {now.strftime('%b').upper()}" if show_date else None)


def hm(hour: int, minute: int, h24: bool) -> str:
    return f"{hour if h24 else (hour % 12 or 12)}:{minute:02d}"


def for_calendar(now: dt.datetime) -> Scene:
    """The scene for the Moon page: the date of `now` in the home zone and the moon at noon of that
    date, so the picture is the same all day and changes once, at midnight."""
    noon = now.replace(hour=12, minute=0, second=0, microsecond=0)
    return Scene(h=0.0, condition="sunny", t=0, phase=moon_phase_now(noon), hour=12,
                 page_top=f"{now.strftime('%a').upper()} {now.strftime('%b').upper()}", page_day=str(now.day))


BLINK_MS = 500              # a clock's colon is lit for this long, then dark for as long: one blink a second


def clock_text(s: Scene, f: int = 0, blink: int = 1) -> str:
    """The time as frame `f` of a loop shows it, `blink` being how many of its frames last BLINK_MS: the
    colon is lit for that many, then dark for as many. The loop has to last whole seconds, or the colon
    would stay lit or dark for longer where it repeats."""
    t = hm(s.hour, s.minute, s.h24)
    return t if f // blink % 2 == 0 else t.replace(":", DARK_COLON)


def sun_line(s: Scene) -> Optional[str]:
    """'SET 4:18' (12-hour) or 'RISE 7:58' for the home's next sunrise or sunset, None without one."""
    if s.next_sun is None:
        return None
    word, hour, minute = s.next_sun
    return f"{word} {hm(hour, minute, s.h24)}"


def hilo(s: Scene, room: int) -> str:
    """'H12 L5' (just one half when the other is missing), squeezed to '12/5' when wider than `room`."""
    parts = [p for p in (f"H{s.high}" if s.high is not None else "", f"L{s.low}" if s.low is not None else "") if p]
    full = " ".join(parts)
    if text_w(full) <= room or len(parts) < 2:
        return full
    return f"{s.high}/{s.low}"


def deg(t: int) -> str:
    return ("-" if t < 0 else "") + f"{abs(t)}\u00b0"


