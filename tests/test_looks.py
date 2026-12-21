"""Looks (ORCP-61, from the ORCP-58 plan): 64x64 designs drawn from the kept ORCP-49 and ORCP-50
design cards for the weather and clock screens.

Intent (captain, via ORCP-58): build the kept cozy and outdoor designs into the weather and clock
screens, drawn in code from the card code (no project images or animations), the first two being
Glass forecast and Nap cat clock. The pictures in tests/fixtures/looks/ref/ are rendered from the
cards' own JavaScript by tools/render_look_refs.js; frame 0 of each look must equal them.
"""
import datetime as dt
import json
import math
from pathlib import Path

import pytest
from PIL import Image

from orcpixels import looks as LOOKS
from orcpixels import place as PLACE
from orcpixels.looks import canvas as CV
from orcpixels.looks import shading, sky
from orcpixels.looks.registry import render_scene
from orcpixels.looks.scene import ICONS, SKIES, Scene, clock_text, deg
from orcpixels.render import encode_gif
from orcpixels.sources import livefeeds as LF
from orcpixels.studio import BIG_GIF
from orcpixels import weather as W

REF = Path(__file__).parent / "fixtures/looks/ref"
CASES = json.loads((REF / "cases.json").read_text())
CONDITION_OF_ICON = {v: k for k, v in reversed(list(ICONS.items()))}      # 'cloud' -> 'cloudy', ...
HOURLY = [(-2, "rain"), (-3, "cloudy"), (-4, "snow"), (-5, "sunny")]


def scene_for_case(c: dict) -> Scene:
    if c["look"] == "glass":
        return Scene(h=c["h"], condition=c["condition"], t=c["t"], feels=c["feels"], high=c["high"],
                     low=c["low"], hourly=[(t, CONDITION_OF_ICON[i]) for t, i in c["hourly"]], phase=c["phase"])
    if c["look"] == "moon":
        return Scene(h=0, condition="sunny", t=0, phase=c["phase"], page_top=c["top"], page_day=c["day"])
    if c["look"] in ("nook", "jar"):
        return Scene(h=c["h"], condition=c["condition"], t=c["t"], high=c["high"], low=c["low"], phase=c["phase"])
    hh = math.floor(c["h"])
    return Scene(h=c["h"], condition=c["condition"], t=0, phase=c["phase"], hour=hh % 24,
                 minute=math.floor((c["h"] - hh) * 60), h24=c["h24"], date=c.get("date"),
                 next_sun=tuple(c["sun"]) if c.get("sun") else None)


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_frame_zero_is_the_card_picture(case):
    """Frame 0 equals the card's own rendering of the same inputs (patched only where the project's
    looks differ on purpose, see tools/render_look_refs.js)."""
    ref = Image.open(REF / f"{case['id']}.png").convert("RGB")
    got = render_scene(LOOKS.LOOKS[case["look"]], scene_for_case(case), 0)
    assert got.tobytes() == ref.tobytes()


def test_the_references_cover_every_sky_the_two_looks_draw():
    seen = {(c["look"], c["condition"]) for c in CASES}
    for cond in ("sunny", "clear night", "partly cloudy", "cloudy", "rain", "snow", "thunderstorm"):
        assert ("glass", cond) in seen
    # the outdoor scenes keep their references in tests/test_outdoor_looks.py
    assert {c["look"] for c in CASES} == set(LOOKS.LOOKS) - {"hills", "forest", "town", "lake", "beach"}
    for look in ("nook", "jar"):
        for cond in ("sunny", "clear night", "partly cloudy", "cloudy", "rain", "snow", "thunderstorm"):
            assert (look, cond) in seen


# ---- the budget and the loop
def weather_looks():
    return [lk for lk in LOOKS.LOOKS.values() if lk.screen == "weather"]


@pytest.mark.parametrize("hour", [3.0, 7.2, 12.5, 17.75, 22.5])
@pytest.mark.parametrize("cond", list(SKIES))
@pytest.mark.parametrize("look", weather_looks(), ids=lambda lk: lk.id)
def test_every_weather_look_fits_one_send_and_loops_without_a_seam(look, cond, hour):
    """Intent (ORCP-58): every look x condition loop is at most the studio's 15 KB (about 14 s of
    Bluetooth) and frame N equals frame 0, so the loop closes."""
    s = Scene(h=hour, condition=cond, t=-3, feels=-6, high=2, low=-9, hourly=HOURLY, phase=0.62)
    frames = [render_scene(look, s, i) for i in range(look.frames)]
    assert len({f.tobytes() for f in frames}) > 1                                   # it moves
    assert render_scene(look, s, look.frames).tobytes() == frames[0].tobytes()
    assert len(encode_gif(frames, look.frame_ms)) <= BIG_GIF


def test_the_loop_check_can_fail():
    """The seam comparison catches a motion drawn with the wrong loop length: a cloud sky looped in 5
    frames does not close at frame 8, one looped in 8 does."""
    def sky_at(f, loop):
        c = CV.Canvas()
        sky.sky(c, (0, 0, 63, 63), 12, "cloud", f, cx=44, cy=11, cs=30, phase=0.5, loop=loop)
        return c.image().tobytes()
    assert sky_at(8, 8) == sky_at(0, 8)
    assert sky_at(8, 5) != sky_at(0, 5)


# ---- text stays on the screen
TEMPS = list(range(-30, 41))


@pytest.mark.parametrize("cond", ["sunny", "rain", "partly cloudy"])
def test_weather_look_text_stays_inside_64x64_from_minus_30_to_40(cond):
    """Intent (ORCP-58): text in bounds from -30 to 40 degrees. The temperatures, feels like, high,
    low and hours ahead all swing over the range at once, in the widest combinations."""
    for look in weather_looks():
        for t in TEMPS:
            for h in (3.0, 12.5):
                s = Scene(h=h, condition=cond, t=t, feels=40 - (t + 30) // 2 - 30, high=t + 3, low=t - 4,
                          hourly=[(t, "rain"), (-t, "snow"), (t - 1, "sunny"), (min(40, -t - 1), "cloudy")])
                c = CV.Canvas()
                look.draw(c, s, 0)
                assert c.text_off_canvas == 0, (look.id, t)


def test_the_widest_readouts_are_the_ones_tried():
    s = Scene(h=12, condition="partly cloudy", t=-30, feels=-30, high=40, low=-30, hourly=[(-30, "rain")] * 4)
    c = CV.Canvas()
    LOOKS.LOOKS["glass"].draw(c, s, 0)
    assert c.text_off_canvas == 0
    assert CV.text_w("H40 L-30") > 26 > CV.text_w("40/-30")        # why the glass panel squeezes it


def test_the_high_and_low_stay_inside_the_frosted_panel():
    """Two negative two-digit values squeeze to '-10/-15', 27 px wide: it must not reach the
    panel (last column x=61), which the canvas-bounds check cannot see."""
    sub = CV.hx("#1f4256")                              # the day colour of the high/low line
    for high in (-30, -10, -9, 9, 40):
        for low in (-30, -15, -10, 0, 9):
            s = Scene(h=12, condition="sunny", t=0, feels=0, high=high, low=low, hourly=None, phase=0.5)
            img = render_scene(LOOKS.LOOKS["glass"], s, 0)
            cols = [x for x in range(64) for y in range(36, 41) if img.getpixel((x, y)) == sub]
            assert cols and max(cols) <= 61, (high, low, max(cols, default=None))


@pytest.mark.parametrize("h24", [True, False])
@pytest.mark.parametrize("look", [lk for lk in LOOKS.LOOKS.values() if lk.screen == "clock"], ids=lambda lk: lk.id)
def test_clock_look_text_stays_inside_64x64(look, h24):
    """Digits, date and sun line for every hour and minute that changes their width, 12 and 24 hour."""
    for hour in range(24):
        for minute in (0, 9, 10, 19, 59):
            s = Scene(h=hour + minute / 60, condition="sunny", t=0, hour=hour, minute=minute, h24=h24,
                      date="WED 30 SEP", next_sun=("RISE", 10 + hour % 3, minute))
            c = CV.Canvas()
            look.draw(c, s, 0)
            assert c.text_off_canvas == 0, (hour, minute, h24)


def test_clock_text_follows_12_and_24_hour():
    s = Scene(h=0, condition="sunny", t=0, hour=0, minute=5, h24=False)
    assert clock_text(s) == "12:05"
    s.h24 = True
    assert clock_text(s) == "0:05"
    assert clock_text(Scene(h=0, condition="sunny", t=0, hour=13, minute=9, h24=False)) == "1:09"
    assert deg(-7) == "-7\u00b0" and deg(12) == "12\u00b0"


# ---- missing forecast pieces hide their lines
def test_missing_high_low_and_hours_hide_those_lines():
    glass = LOOKS.LOOKS["glass"]
    full = Scene(h=12.5, condition="sunny", t=9, feels=7, high=12, low=5, hourly=HOURLY, phase=0.5)
    bare = Scene(h=12.5, condition="sunny", t=9, feels=7, phase=0.5)
    ink, sub = (0x0F, 0x22, 0x30), (0x1F, 0x42, 0x56)         # the panel's day text colours
    a, b = render_scene(glass, full, 0), render_scene(glass, bare, 0)
    row = lambda im, c, x0, y0, y1: [(x, y) for y in range(y0, y1) for x in range(x0, 64) if im.getpixel((x, y)) == c]
    assert row(a, sub, 36, 36, 42) and not row(b, sub, 36, 36, 42)     # the high/low line, right of the temperature
    assert row(a, ink, 0, 43, 60) and not row(b, ink, 0, 43, 60)       # the four hours
    assert row(b, ink, 36, 29, 34) and row(b, ink, 0, 29, 38)          # the temperature and condition stay
    half = Scene(h=12.5, condition="sunny", t=9, feels=7, high=12, phase=0.5)
    assert row(render_scene(glass, half, 0), sub, 36, 36, 42)          # one half alone still shows


def test_the_word_is_sunny_by_day_and_clear_at_night_and_each_condition_has_its_own():
    day = {c: Scene(h=12, condition=c, t=0).word for c in SKIES}
    assert day == {"sunny": "SUNNY", "clear night": "SUNNY", "partly cloudy": "PARTLY", "cloudy": "CLOUDY",
                   "fog": "FOG", "rain": "RAIN", "snow": "SNOW", "thunderstorm": "STORM"}
    assert Scene(h=22, condition="sunny", t=0).word == "CLEAR" and Scene(h=22, condition="clear night", t=0).word == "CLEAR"


def test_all_eight_conditions_draw_differently():
    glass = LOOKS.LOOKS["glass"]
    pics = {c: render_scene(glass, Scene(h=12.5, condition=c, t=4, feels=3, phase=0.5), 3).tobytes() for c in SKIES}
    # sunny and clear night are the same sky by day; the word is what differs at night
    assert len({p for k, p in pics.items() if k != "clear night"}) == 7
    night = {c: render_scene(glass, Scene(h=23, condition=c, t=4, feels=3, phase=0.5), 3).tobytes() for c in SKIES}
    assert night["sunny"] == night["clear night"]


def test_fog_adds_mist_over_the_sky_only_and_cloudy_has_no_sun():
    glass = LOOKS.LOOKS["glass"]
    kw = dict(h=12.5, t=4, feels=3, phase=0.5)
    fog = render_scene(glass, Scene(condition="fog", **kw), 0)
    cloudy = render_scene(glass, Scene(condition="cloudy", **kw), 0)
    partly = render_scene(glass, Scene(condition="partly cloudy", **kw), 0)
    assert fog.crop((0, 0, 64, 24)).tobytes() != cloudy.crop((0, 0, 64, 24)).tobytes()
    # below the panel's top the words differ (FOG vs CLOUDY); the bottom hours row is the panel's own
    assert fog.crop((0, 44, 64, 64)).tobytes() != cloudy.crop((0, 44, 64, 64)).tobytes()
    sun_core = (0xFF, 0xF6, 0xC8)
    px = lambda im, c: any(im.getpixel((x, y)) == c for x in range(64) for y in range(25))
    assert px(partly, sun_core) and not px(cloudy, sun_core) and not px(fog, sun_core)


def test_a_moon_phase_changes_the_night_sky():
    glass = LOOKS.LOOKS["glass"]
    full = render_scene(glass, Scene(h=23, condition="sunny", t=0, feels=0, phase=0.5), 0)
    new = render_scene(glass, Scene(h=23, condition="sunny", t=0, feels=0, phase=0.02), 0)
    assert full.tobytes() != new.tobytes()


# ---- the sky clock
HOME = (45.5152, -122.6784)         # the suite's sample place


def local_hour(ts):
    d = PLACE.local(ts)
    return d.hour + d.minute / 60 + d.second / 3600


def test_dawn_lands_on_sunrise_and_dusk_on_sunset():
    day = dt.date(2026, 12, 20)
    rise, sset = LF.sun_times(day, *HOME)
    r, s = local_hour(rise), local_hour(sset)
    tz = PLACE.local(rise).tzinfo

    def at(h):
        return dt.datetime(2026, 12, 20, int(h), int(h % 1 * 60), int(h * 3600 % 60), tzinfo=tz)
    assert sky.design_hour(at(r)) == pytest.approx(7.0, abs=0.02)
    assert sky.design_hour(at(s)) == pytest.approx(18.0, abs=0.02)
    assert sky.design_hour(at((r + s) / 2)) == pytest.approx(12.5, abs=0.05)      # midday is midway
    assert 5 < r < 9 and 15 < s < 19                                           # a Portland December day
    late = sky.design_hour(dt.datetime(2026, 12, 20, 23, 59, tzinfo=tz))
    early = sky.design_hour(dt.datetime(2026, 12, 21, 0, 0, tzinfo=tz))
    assert 0 < (early - late) % 24 < 0.1                   # one steady night across midnight
    assert 6.9 < sky.design_hour(at(r - 1 / 60)) < 7.0 and 18.0 < sky.design_hour(at(s + 1 / 60)) < 18.1


def test_midsummer_and_midwinter_days_differ_but_stay_in_the_design_range():
    tz = PLACE.local(LF.sun_times(dt.date(2026, 6, 20), *HOME)[0]).tzinfo
    noon = lambda d: sky.design_hour(dt.datetime(d.year, d.month, d.day, 13, 0, tzinfo=tz))
    assert 11 < noon(dt.date(2026, 6, 20)) < 14 and 11 < noon(dt.date(2026, 12, 20)) < 14
    assert noon(dt.date(2026, 6, 20)) != noon(dt.date(2026, 12, 20))


def test_without_a_home_the_design_uses_its_fixed_hours(monkeypatch):
    monkeypatch.setitem(PLACE.OVERRIDE, "home_lat", 999)
    assert PLACE.home() is None
    now = dt.datetime(2026, 12, 20, 6, 45)
    assert sky.design_hour(now) == 6.75


def test_where_the_sun_does_not_set_the_design_uses_its_fixed_hours(monkeypatch):
    monkeypatch.setitem(PLACE.OVERRIDE, "home_lat", 80.0)
    monkeypatch.setitem(PLACE.OVERRIDE, "home_lon", 0.0)
    assert LF.sun_times(dt.date(2026, 6, 20), 80.0, 0.0) == (None, None)
    assert sky.design_hour(dt.datetime(2026, 6, 20, 15, 30)) == 15.5


def test_the_sky_is_taken_at_the_quarter_hour():
    assert sky.slot_start(dt.datetime(2026, 12, 20, 13, 59, 59)) == dt.datetime(2026, 12, 20, 13, 45)
    assert sky.slot_start(dt.datetime(2026, 12, 20, 14, 0)) == dt.datetime(2026, 12, 20, 14, 0)


# ---- the kit
def test_mix_rounds_halves_up_like_the_cards():
    assert CV.mix("#000000", "#ffffff", 0.5) == "#808080"          # 127.5 -> 128 (Python's round gives 127)
    assert CV.mix("#102030", "#ffffff", 0) == "#102030" and CV.mix("#102030", "#ffffff", 1) == "#ffffff"
    assert CV.jsround(-0.5) == 0 and CV.jsround(2.5) == 3


def test_text_widths_follow_the_card_glyphs():
    assert CV.text_w("12:59", 3) == 51 and CV.text_w("40\u00b0", 2) == 8 * 2 + 6 - 2
    assert CV.text_w("A B") == 10 and CV.text_w("\u00b0") == 2


def test_the_degree_sign_is_two_pixels_wide_and_soft_digits_cut_their_corners():
    c = CV.Canvas()
    c.text("\u00b0", 10, 10, "#ffffff")
    lit = {(i, j) for i in range(64) for j in range(64) if c.buf[j * 64 + i]}
    assert lit == {(10, 10), (11, 10), (10, 11), (11, 11)}
    plain, soft = CV.Canvas(), CV.Canvas()
    plain.text("0", 0, 0, "#ffffff", 3)
    soft.soft("0", 0, 0, 3, "#ffffff")
    count = lambda cv: sum(1 for p in cv.buf if p)
    assert count(plain) - count(soft) == 4              # one pixel off each outer corner


def test_dither_and_clip():
    c = CV.Canvas()
    c.vgrad(0, 3, ["#000000", "#ffffff"])
    assert sum(1 for x in range(4) if c.buf[0 * 64 + x] == "#ffffff") == 0       # t=0 at the top: none lit
    assert CV.dz(0, 0, 0.03) is False and CV.dz(0, 0, 0.032) is True          # the first Bayer cell is 0.5/16
    CV.clipped(c, (10, 10, 12, 12), lambda: c.rect(0, 0, 64, 64, "#ff0000"))
    assert sum(1 for p in c.buf if p == "#ff0000") == 9 and c.clip is None


def test_outdoor_shading_tints_by_the_hour_and_the_weather():
    day, night, dusk = shading.env(12, "sun"), shading.env(23, "sun"), shading.env(17.9, "sun")
    assert (day.dk, night.dk) == (0.0, 1.0) and day.warm == 0 and dusk.warm > 0.9
    assert shading.shade("#ffffff", day) == "#ffffff"
    assert shading.shade("#ffffff", night) == "#656981"
    assert shading.env(12, "storm").lamps and not day.lamps and shading.env(12, "rain").wet and shading.env(12, "snow").snow
    assert shading.shade("#ffffff", shading.env(12, "cloud")) != "#ffffff"


def test_rain_refuses_a_loop_that_does_not_divide_its_fall():
    from orcpixels.looks import layers
    with pytest.raises(ValueError):
        layers.rain(CV.Canvas(), 0, 19, 63, 63, 0, 10, "#fff", "#fff", loop=7)


def test_looped_snow_drifts_a_pixel_a_frame_and_jumps_back_once_a_loop():
    """Captain's choice for snow: gentle, flakes drifting slowly and reappearing higher once a loop,
    not the rain's 6 px a frame."""
    from orcpixels.looks import layers
    loop = LOOKS.LOOKS["glass"].frames

    def ys(i_flakes, f):
        c = CV.Canvas()
        layers.snow(c, 0, 17, 63, 63, f, i_flakes, "#ffffff", loop=loop)
        img = c.image()
        return sorted(y for x in range(64) for y in range(64) if img.getpixel((x, y)) == (255, 255, 255))
    for n in (1, 3):
        assert ys(n, loop) == ys(n, 0)                                    # the loop closes
    span = 63 - 17 + 2
    one = [ys(1, f)[0] for f in range(loop + 1)]
    steps = [(b - a) % span for a, b in zip(one, one[1:])]
    assert sorted(steps)[:-1] == [1] * (loop - 1) and sorted(steps)[-1] == span - (loop - 1)


# ---- the registry
def test_registry_lists_classic_first_and_each_look_on_its_screen():
    assert LOOKS.ids("weather") == ["classic", "glass", "nook", "jar", "hills", "forest", "town", "lake", "beach"]
    assert LOOKS.ids("clock") == ["classic", "cat", "hearth", "arc"]
    assert [x["name"] for x in LOOKS.listing("weather")] == ["Classic", "Glass forecast", "Window nook", "Terrarium", "Meadow hills", "Pine hollow", "Lamplight lane", "Still lake", "Shoreline"]
    assert [x["name"] for x in LOOKS.listing("clock")] == ["Classic", "Nap cat clock", "Hearth", "Day arc"]
    assert LOOKS.ids("calendar") == ["classic", "moon"]
    assert LOOKS.listing("calendar")[1] == {"id": "moon", "name": "Moon page"}
    assert LOOKS.get("glass", "weather") is not None and LOOKS.get("glass", "clock") is None
    assert LOOKS.get("classic", "weather") is None and LOOKS.get("nope", "clock") is None
    for lk in LOOKS.LOOKS.values():
        assert lk.screen in ("weather", "clock", "calendar") and lk.frames >= 1 and lk.palette
        assert len(lk.frame_ms) == lk.frames if isinstance(lk.frame_ms, tuple) else lk.frame_ms > 0
        assert all(len(c) == 7 and c[0] == "#" for c in lk.palette)


def test_a_look_is_drawn_from_its_own_palette_and_the_shared_sky():
    """No stored pictures: the glass look's panel and ink colours are its palette's."""
    glass = LOOKS.LOOKS["glass"]
    im = render_scene(glass, Scene(h=12.5, condition="sunny", t=4, feels=3, phase=0.5), 0)
    ink = CV.hx(glass.palette[0])
    assert any(im.getpixel((x, y)) == ink for x in range(64) for y in range(64))


def test_a_weather_look_takes_its_sky_at_the_quarter_hour(monkeypatch):
    """Weather looks redraw every 15 minutes, so the minute inside a slot changes nothing."""
    monkeypatch.setitem(PLACE.OVERRIDE, "home_lat", 999)         # no home: the design's fixed hours
    r = {"temp_c": 4, "feels_c": -2, "condition": "rain", "name": "X", "high_c": 6, "low_c": 0, "hourly": None}
    at = lambda h, m: W.render(r, 0, look="glass", now=dt.datetime(2026, 12, 20, h, m)).tobytes()
    assert at(17, 31) == at(17, 44) and at(17, 44) != at(17, 46)


def test_a_clock_look_takes_its_sky_at_the_start_of_the_minute():
    """A sky taken by the second would change the picture mid-minute, and the stage re-sends whenever
    its picture changes."""
    from orcpixels.looks.scene import for_clock, for_reading
    PLACE.OVERRIDE.update(home_lat=49.327, home_lon=-123.16)
    try:
        for start in (dt.datetime(2026, 12, 20, 7, 40), dt.datetime(2026, 12, 20, 16, 20)):
            a, b = for_clock(start.replace(second=1), "sunny", True, True), for_clock(start.replace(second=59), "sunny", True, True)
            assert (a.h, a.phase) == (b.h, b.phase)
            assert render_scene(LOOKS.LOOKS["cat"], a).tobytes() == render_scene(LOOKS.LOOKS["cat"], b).tobytes()
        r = {"condition": "sunny", "temp_c": 1, "feels_c": 0}
        x = for_reading(r, dt.datetime(2026, 12, 20, 17, 31, 5))
        y = for_reading(r, dt.datetime(2026, 12, 20, 17, 44, 55))
        assert (x.h, x.phase) == (y.h, y.phase)
    finally:
        for k in ("home_lat", "home_lon"):
            PLACE.OVERRIDE.pop(k, None)


# ---- the cozy looks (ORCP-62): Window nook, Terrarium, Hearth, Day arc
def _px(im, rgb, box):
    x0, y0, x1, y1 = box
    return any(im.getpixel((x, y)) == rgb for x in range(x0, x1) for y in range(y0, y1))


@pytest.mark.parametrize("look_id", ["nook", "jar"])
def test_cozy_weather_looks_show_no_clock_time_and_name_every_condition(look_id):
    """Intent (ORCP-62): weather looks show the temperature and condition, never the clock time. The
    same reading drawn at two wall-clock times differs only in the sky, never in the readout."""
    lk = LOOKS.LOOKS[look_id]
    morning = Scene(h=12.5, condition="rain", t=9, high=12, low=5, hour=9, minute=5, phase=0.5)
    evening = Scene(h=12.5, condition="rain", t=9, high=12, low=5, hour=21, minute=47, phase=0.5)
    assert render_scene(lk, morning, 2).tobytes() == render_scene(lk, evening, 2).tobytes()
    words = {c: Scene(h=12, condition=c, t=0).word for c in SKIES}
    assert len(set(words.values())) == 7                      # sunny and clear night share a sky by day


def test_window_nook_high_and_low_come_from_the_forecast_and_hide_when_missing():
    nook = LOOKS.LOOKS["nook"]
    ink = CV.hx("#8fb3b5")
    line = lambda s: _px(render_scene(nook, s, 0), ink, (36, 54, 64, 61))
    kw = dict(h=12.5, condition="sunny", t=9, phase=0.5)
    assert line(Scene(high=12, low=5, **kw)) and line(Scene(high=12, **kw)) and line(Scene(low=5, **kw))
    assert not line(Scene(**kw))
    assert render_scene(nook, Scene(**kw), 0).crop((0, 0, 64, 54)).tobytes() == \
        render_scene(nook, Scene(high=12, low=5, **kw), 0).crop((0, 0, 64, 54)).tobytes()


@pytest.mark.parametrize("look_id", ["nook", "jar"])
def test_cozy_fog_is_the_cloudy_sky_plus_mist_inside_the_sky_area_only(look_id):
    """Intent (ORCP-62): fog draws the cloudy sky plus the fog layer clipped to the sky area: the
    sun is gone, the mist changes the sky box and nothing outside it."""
    lk = LOOKS.LOOKS[look_id]
    box = {"nook": (8, 8, 56, 40), "jar": (16, 15, 48, 53)}[look_id]
    beside = {"nook": [(0, 0, 64, 8), (0, 8, 8, 40)], "jar": [(0, 0, 64, 15), (0, 15, 16, 54)]}[look_id]
    kw = dict(h=12.5, t=4, high=7, low=0, phase=0.5)
    fog = render_scene(lk, Scene(condition="fog", **kw), 0)
    cloudy = render_scene(lk, Scene(condition="cloudy", **kw), 0)
    assert fog.crop(box).tobytes() != cloudy.crop(box).tobytes()
    for area in beside:
        assert fog.crop(area).tobytes() == cloudy.crop(area).tobytes(), area
    sun_core = (0xFF, 0xF6, 0xC8)
    assert not _px(fog, sun_core, (0, 0, 64, 64)) and not _px(cloudy, sun_core, (0, 0, 64, 64))


def test_cozy_looks_use_their_own_palettes():
    for look_id in ("nook", "jar", "hearth", "arc"):
        lk = LOOKS.LOOKS[look_id]
        s = Scene(h=12.5, condition="sunny", t=4, high=6, low=0, phase=0.5, hour=12, minute=30,
                  next_sun=("SET", 16, 18))
        im = render_scene(lk, s, 0)
        assert any(_px(im, CV.hx(c), (0, 0, 64, 64)) for c in lk.palette)


def test_hearth_date_only_adds_a_line():
    """The card has no date, so a date changes the frame and the digits stay the same text."""
    lk = LOOKS.LOOKS["hearth"]
    s = Scene(h=12.5, condition="sunny", t=0, hour=12, minute=30, h24=False)
    dated = Scene(h=12.5, condition="sunny", t=0, hour=12, minute=30, h24=False, date="WED 30 SEP")
    a, b = render_scene(lk, s, 0), render_scene(lk, dated, 0)
    assert a.tobytes() != b.tobytes()
    assert a.crop((0, 28, 64, 64)).tobytes() == b.crop((0, 28, 64, 64)).tobytes()      # the date changes nothing below the mantel
    assert _px(b, CV.hx("#e8b07a"), (14, 16, 50, 21))


# ---- the clock looks move. Intent (requested features): Hearth's fire is animated, then Nap cat and Day
# arc with drifting clouds, each as a short loop inside the kit's budget and seam rules, and the clock
# they show stays as it was but for its colon, which blinks.
def colon_dots(x, y, scale):
    """The two dots of a colon drawn `scale` times the 3x5 font's size with its top left at (x, y). At
    three times, Nap cat's soft digits, each dot has its four corners cut off."""
    corners = {(0, 0), (0, 2), (2, 0), (2, 2)} if scale == 3 else set()
    return {(x + i, y + row * scale + j) for row in (1, 3) for i in range(scale) for j in range(scale) if (i, j) not in corners}


def and_shadow(dots):
    return dots | {(x + 1, y + 1) for x, y in dots}


def without(im, pixels):
    """The picture with these pixels painted over, to compare the rest of it."""
    im = im.copy()
    for p in pixels:
        im.putpixel(p, (0, 0, 0))
    return im


# The colon of "4:18", which loop_frames shows, and the colours of its dots and their shadow.
COLON = {"cat": (colon_dots(25, 20, 3), "#fff8e8", "#a33f5c"), "hearth": (colon_dots(27, 4, 2), "#ffe9c2", "#6e4a4a"),
         "arc": (colon_dots(27, 53, 2), "#ffe3b8", "#2e2752")}


def moving_clock_looks():
    return [lk for lk in LOOKS.LOOKS.values() if lk.screen == "clock" and lk.frames > 1]


def test_every_clock_look_moves():
    assert [lk.id for lk in moving_clock_looks()] == ["cat", "hearth", "arc"]


@pytest.mark.parametrize("date", [None, "WED 30 SEP"])
@pytest.mark.parametrize("h24", [True, False])
@pytest.mark.parametrize("hour,minute", [(0, 5), (9, 41), (12, 30), (19, 48), (23, 59)])
@pytest.mark.parametrize("cond", ["sunny", "partly cloudy", "cloudy"])      # every sky the clock looks draw
@pytest.mark.parametrize("look", moving_clock_looks(), ids=lambda lk: lk.id)
def test_a_moving_clock_look_fits_one_send_and_loops_without_a_seam(look, cond, hour, minute, h24, date):
    """Every frame differs from the last, frame N equals frame 0 so the loop closes, and the loop is at
    most the studio's 15 KB, as for the weather looks."""
    s = Scene(h=hour + minute / 60, condition=cond, t=0, hour=hour, minute=minute, h24=h24, date=date,
              next_sun=("RISE", 10, 58))
    frames = [render_scene(look, s, i) for i in range(look.frames)]
    assert all(frames[i].tobytes() != frames[i - 1].tobytes() for i in range(look.frames))
    assert render_scene(look, s, look.frames).tobytes() == frames[0].tobytes()
    assert len(encode_gif(frames, look.frame_ms)) <= BIG_GIF


CANDLE_FLAME = {(6, 16), (7, 16), (6, 17), (7, 17)}
FIREPLACE = (0, 28, 64, 64)          # the bricks, the opening, the fire and the hearth below the mantel


@pytest.mark.parametrize("date", [None, "WED 30 SEP"])
def test_hearth_moves_only_the_fire_the_candle_and_the_colon_of_the_framed_clock(date):
    """Only the fireplace, the candle's flame and the clock's colon change between frames; the framed
    digits, the date, the wall and the mantel are the same picture in every frame."""
    lk = LOOKS.LOOKS["hearth"]
    s = Scene(h=16.3, condition="sunny", t=0, hour=16, minute=18, h24=True, date=date)
    frames = [render_scene(lk, s, i) for i in range(lk.frames)]
    changed = {(x, y) for im in frames[1:] for x in range(64) for y in range(64)
               if im.getpixel((x, y)) != frames[0].getpixel((x, y))}
    fireplace = {(x, y) for (x, y) in changed if y >= FIREPLACE[1]}
    assert changed - fireplace - CANDLE_FLAME == and_shadow(colon_dots(31, 4 if date else 7, 2))      # of "16:18"
    assert changed & CANDLE_FLAME                                                  # the candle flickers
    assert {(x, y) for (x, y) in fireplace if 21 <= x <= 42 and 38 <= y <= 58}     # and so does the fire


def ink_in(im, colours, box):
    """The pixels of these colours inside box (x0, y0, x1, y1), its last column and row left out."""
    want = {CV.hx(c) for c in colours}
    x0, y0, x1, y1 = box
    return {(x, y) for x in range(x0, x1) for y in range(y0, y1) if im.getpixel((x, y)) in want}


def loop_frames(look_id, h, cond="sunny", **kw):
    """Every frame of a clock look at design hour h, showing 4:18 pm on a dated face with a sun line."""
    s = Scene(h=h, condition=cond, t=0, hour=16, minute=18, h24=False, date="SUN 20 DEC",
              next_sun=("SET", 16, 30), **kw)
    lk = LOOKS.LOOKS[look_id]
    return [render_scene(lk, s, i) for i in range(lk.frames)]


@pytest.mark.parametrize("h", [12.5, 22.5])
@pytest.mark.parametrize("cond", ["sunny", "cloudy"])
@pytest.mark.parametrize("look_id", list(COLON))
def test_a_clock_looks_colon_is_whole_or_gone(look_id, cond, h):
    """Intent (a requested fix): the colon blinks on Hearth, Nap cat and Day arc as on the digital face.
    Half the frames show both dots with their shadow, and the other half show neither."""
    dots, ink, shadow = COLON[look_id]
    under = and_shadow(dots) - dots
    frames = loop_frames(look_id, h, cond)
    lit = [im for im in frames if all(im.getpixel(p) == CV.hx(ink) for p in dots)]
    dark = [im for im in frames if not {im.getpixel(p) for p in dots | under} & {CV.hx(ink), CV.hx(shadow)}]
    assert all(im.getpixel(p) == CV.hx(shadow) for im in lit for p in under)
    assert len(lit) == len(dark) == len(frames) / 2


@pytest.mark.parametrize("h", [12.5, 22.5])
@pytest.mark.parametrize("cond", ["sunny", "cloudy"])
def test_nap_cats_time_and_date_hold_still_while_it_moves(cond, h):
    """The digits below the cat's tail and the date are the same pixels in every frame; by day, with no
    stars to twinkle, so is everything from there down. Only the colon comes and goes."""
    text = ("#fff8e8", "#ffe0a3")                                        # the digits' ink and the date's
    frames = loop_frames("cat", h, cond)
    colon = and_shadow(COLON["cat"][0])
    frames = [without(im, colon) for im in frames]
    still = ink_in(frames[0], text, (0, 23, 64, 45))
    assert len(still) > 200
    for im in frames[1:]:
        assert ink_in(im, text, (0, 23, 64, 45)) == still
        if h == 12.5:
            assert im.crop((0, 23, 64, 64)).tobytes() == frames[0].crop((0, 23, 64, 64)).tobytes()


def test_the_nap_cat_breathes_once_a_loop():
    """Its back, the fur's top row, is at y=15 at rest and one pixel higher while it holds a breath, up
    once and down once in the loop."""
    tops = [min(y for _, y in ink_in(im, ["#ffaf7a"], (30, 0, 64, 20))) for im in loop_frames("cat", 12.5)]
    assert tops[0] == 15 and set(tops) == {14, 15}
    assert sum(a != b for a, b in zip(tops, tops[1:] + tops[:1])) == 2


CLOUD_INK = {"cat": ("#ffffff", "#d3dcea"), "arc": ("#f2e6f2", "#ffffff", "#d79ad1")}      # by day
SKY = {"cat": (0, 0, 64, 15), "arc": (0, 8, 64, 34)}          # above the cat and the digits; above the hills


@pytest.mark.parametrize("look_id", ["cat", "arc"])
def test_the_cloud_of_a_cloudy_sky_drifts_one_way_across_the_loop(look_id):
    """The first half of the loop holds frame 0's cloud, further left in every frame as it sails off the
    edge."""
    clouds = [ink_in(im, CLOUD_INK[look_id], SKY[look_id]) for im in loop_frames(look_id, 12.5, "cloudy")]
    gone = [min(d for d in range(16) if {(x - d, y) for x, y in clouds[0] if x >= d} <= cloud) for cloud in clouds[:6]]
    assert gone[0] == 0 and all(1 <= b - a <= 3 for a, b in zip(gone, gone[1:])), gone


@pytest.mark.parametrize("look_id", ["cat", "arc"])
def test_a_clear_sky_has_small_clouds_that_form_drift_and_melt(look_id):
    """Without weather on the face the sky is the clear one, so it needs clouds of its own to move. The
    right-hand one: absent at frame 0, then moving left in every frame it is there."""
    x0, y0, x1, y1 = SKY[look_id]
    clouds = [ink_in(im, CLOUD_INK[look_id], (36, y0, x1, y1)) for im in loop_frames(look_id, 9.0)]
    there = [i for i, c in enumerate(clouds) if c]
    assert not clouds[0] and there == list(range(there[0], there[-1] + 1)) and len(there) >= 6
    centre = [sum(x for x, _ in clouds[i]) / len(clouds[i]) for i in there]
    assert all(b < a for a, b in zip(centre, centre[1:])), centre


@pytest.mark.parametrize("h", [12.9, 0.9], ids=["sun", "moon"])
def test_day_arcs_sun_and_moon_glide_two_pixels_either_side_of_the_hour(h):
    """At these hours the sun, and the full moon, stand at the top of the arc, where along the arc is
    sideways."""
    def centre(im):
        disc = ink_in(im, ["#ffe3b8"], (0, 8, 64, 34))
        core = [(x, y) for x, y in disc if {(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)} <= disc]     # no star, no dot
        return sum(x for x, _ in core) / len(core), sum(y for _, y in core) / len(core)
    at = [centre(im) for im in loop_frames("arc", h, phase=0.5)]
    assert [round(x - at[0][0], 3) for x, _ in at] == [0, 1, 2, 2, 2, 1, 0, -1, -2, -2, -2, -1]
    assert {y for _, y in at} == {at[0][1]}


@pytest.mark.parametrize("h", [12.5, 22.5])
@pytest.mark.parametrize("cond", ["sunny", "cloudy"])
def test_day_arcs_text_and_valley_hold_still_and_no_cloud_touches_the_date(cond, h):
    """The sun line, the date and everything from the cabin down but the clock's colon are the same in
    every frame. At night the date's ink is a cloud's highlight, so a cloud among its letters would swallow them: none comes within
    a pixel of the date's box."""
    frames = loop_frames("arc", h, cond)
    ink = CV.hx("#8a73c2" if h == 22.5 else "#2e2752")
    colon = and_shadow(COLON["arc"][0])
    letters = [(x, y) for t, x0, y0 in (("SET 4:30", 2, 2), ("SUN 20 DEC", 26, 8)) for x, y, _ in CV.glyph_cells(t, x0, y0, 1)]
    for im in frames:
        assert all(im.getpixel(p) == ink for p in letters)
        assert without(im, colon).crop((0, 46, 64, 64)).tobytes() == without(frames[0], colon).crop((0, 46, 64, 64)).tobytes()
        assert not ink_in(im, ["#534a8a"] if h == 22.5 else ["#ffffff", "#f2e6f2"], (25, 8, 64, 14))


def test_hearth_follows_12_and_24_hour():
    lk = LOOKS.LOOKS["hearth"]
    kw = dict(h=15.0, condition="sunny", t=0, hour=15, minute=5)
    assert render_scene(lk, Scene(h24=True, **kw), 0).tobytes() != render_scene(lk, Scene(h24=False, **kw), 0).tobytes()


def test_day_arc_sun_line_is_the_real_next_event_and_hides_without_a_home(monkeypatch):
    """Intent (ORCP-62): RISE/SET shows the real next sunrise or sunset from the home location and hides
    without one. The sample place is Portland; on 20 Dec 2026 sunset is about 4:30 pm local."""
    from orcpixels.looks.scene import for_clock, sun_line
    tz = PLACE.local(LF.sun_times(dt.date(2026, 12, 20), *HOME)[0]).tzinfo
    rise, sset = (PLACE.local(t) for t in LF.sun_times(dt.date(2026, 12, 20), *HOME))
    noon = for_clock(dt.datetime(2026, 12, 20, 12, 0, tzinfo=tz), "sunny", True, False)
    assert noon.next_sun == ("SET", sset.hour, sset.minute)
    assert sun_line(noon) == f"SET {sset.hour}:{sset.minute:02d}"
    night = for_clock(dt.datetime(2026, 12, 20, 22, 0, tzinfo=tz), "sunny", False, False)
    rise2 = PLACE.local(LF.sun_times(dt.date(2026, 12, 21), *HOME)[0])
    assert night.next_sun == ("RISE", rise2.hour, rise2.minute)
    assert sun_line(night) == f"RISE {rise2.hour % 12 or 12}:{rise2.minute:02d}"       # 12-hour follows the face
    dawn = for_clock(dt.datetime(2026, 12, 20, 5, 0, tzinfo=tz), "sunny", True, False)
    assert dawn.next_sun == ("RISE", rise.hour, rise.minute)
    arc = LOOKS.LOOKS["arc"]
    ink = CV.hx("#2e2752")
    shown = render_scene(arc, noon, 0)
    monkeypatch.setitem(PLACE.OVERRIDE, "home_lat", 999)
    hidden_scene = for_clock(dt.datetime(2026, 12, 20, 12, 0, tzinfo=tz), "sunny", True, False)
    assert hidden_scene.next_sun is None and sun_line(hidden_scene) is None
    hidden = render_scene(arc, hidden_scene, 0)
    line_box = (0, 0, 40, 8)
    assert _px(shown, ink, line_box) and not _px(hidden, ink, line_box)


def test_day_arc_sun_line_is_absent_where_the_sun_does_not_set(monkeypatch):
    from orcpixels.looks.scene import for_clock
    monkeypatch.setitem(PLACE.OVERRIDE, "home_lat", 80.0)
    monkeypatch.setitem(PLACE.OVERRIDE, "home_lon", 0.0)
    assert for_clock(dt.datetime(2026, 6, 20, 12, 0), "sunny", True, False).next_sun is None


def test_day_arc_with_both_a_date_and_a_sun_line_stays_on_the_canvas():
    arc = LOOKS.LOOKS["arc"]
    s = Scene(h=12.5, condition="sunny", t=0, hour=12, minute=30, h24=False, date="WED 30 SEP",
              next_sun=("RISE", 10, 58))
    c = CV.Canvas()
    arc.draw(c, s, 0)
    assert c.text_off_canvas == 0
