"""Drawn clock faces. Intent (captain): digital and analog faces with changeable colours and
shape, plus an optional weather line, on a 64x64 display."""
import asyncio
import datetime as dt
import io
import json

import pytest
from PIL import Image, ImageChops

from orcpixels import clockface as CF
from orcpixels import settings as S
from tests.test_routes_http import asgi

NOW = dt.datetime(2026, 12, 19, 19, 42)
WX = {"temp_c": 11, "desc": "Mostly Cloudy", "night": True}


def ink(img, color):
    return {(x, y) for x in range(64) for y in range(64) if img.getpixel((x, y)) == color}


def test_weather_line_reads_temperature_in_celsius_and_condition():
    """Ask: screens use metric units, e.g. temperature in Celsius."""
    assert CF.weather_text(WX) == "11\u00b0C CLOUDY"
    assert CF.weather_text({"temp_c": -3, "desc": "Partly Cloudy"}) == "-3\u00b0C PT CLDY"
    assert CF.weather_text({"temp_c": None, "desc": "Rain"}) is None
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
        self.sent, self.gifs, self.resume_hint, self.connected = [], [], None, True
        self.state = type("St", (), {"width": 64, "height": 64})()
        self.showing = None

    async def send_image(self, img):
        self.sent.append(img)
        self.resume_hint = None

    async def send_gif(self, gif, first_frame=None):
        self.gifs.append(gif)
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
    assert body["looks"][0] == {"id": "classic", "name": "Classic"}      # the Look row's thumbnails
    assert {"id": "cat", "name": "Nap cat clock"} in body["looks"]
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


# --- backgrounds and layouts. Intent (captain): drawn backgrounds (black, night sky, gradient,
# grid, rain streaks, dusk) and four more layouts (stacked, big date, numerals, split); drawn only,
# no own-picture backgrounds, no word clock; old saved settings keep working.
GOLD = (0xFF, 0xEC, 0xBE)


def test_every_background_is_drawn_dim_and_black_is_the_old_look():
    plain = CF.render(CF.FaceConfig(), NOW)
    assert set(plain.get_flattened_data() if hasattr(plain, 'get_flattened_data') else plain.getdata()) <= {(0, 0, 0), GOLD, (0xFF, 0xA8, 0x14)}   # black stays black
    seen = {CF.render(CF.FaceConfig(background="black"), NOW).tobytes()}
    for b in CF.BACKGROUNDS[1:]:
        img = CF.render(CF.FaceConfig(background=b, show_date=False), NOW)
        assert img.tobytes() not in seen, b
        seen.add(img.tobytes())
        assert max(max(img.getpixel((x, y))) for x in range(64) for y in range(64)
                   if img.getpixel((x, y)) != GOLD and img.getpixel((x, y))[0] < 200) < 140, b
        assert ink(img, GOLD)                                     # digits still drawn on top
    assert CF.render(CF.FaceConfig(background="rain"), NOW).tobytes() == \
        CF.render(CF.FaceConfig(background="rain"), NOW).tobytes()   # same picture each redraw


def test_settings_saved_before_backgrounds_and_layouts_still_load(settings_file):
    settings_file.write_text(json.dumps({"clockface": {"kind": "analog", "color": "#112233",
                                                       "accent": "#445566", "shape": "circle"}}))
    cfg = CF.load_config()
    assert (cfg.kind, cfg.color, cfg.background, cfg.layout) == ("analog", "#112233", "black", "classic")


def test_layouts_put_the_time_where_they_say():
    stacked = CF.render(CF.FaceConfig(layout="stacked", show_date=False), NOW)
    ys = {y for _, y in ink(stacked, GOLD)}
    xs = {x for x, _ in ink(stacked, GOLD)}
    assert min(ys) < 14 and max(ys) > 48 and min(xs) > 8 and max(xs) < 56   # hours over minutes, centred
    assert any(not any(y == r for _, y in ink(stacked, GOLD)) for r in range(10, 50))  # gap between rows
    split = CF.render(CF.FaceConfig(layout="split", show_date=False, accent="#FF0000"), NOW)
    assert split.getpixel((1, 22)) != (0, 0, 0) and split.getpixel((31, 22)) == (0, 0, 0)   # two panels, gap
    big = CF.render(CF.FaceConfig(layout="bigdate", accent="#000001"), dt.datetime(2026, 12, 5, 7, 5))
    plain = CF.render(CF.FaceConfig(layout="bigdate", accent="#000001"), dt.datetime(2026, 12, 25, 7, 5))
    assert big.tobytes() != plain.tobytes()                    # the day number is what differs
    nums = CF.render(CF.FaceConfig(kind="analog", layout="numerals", shape="circle"), NOW)
    classic = CF.render(CF.FaceConfig(kind="analog", layout="classic", shape="circle"), NOW)
    assert nums.tobytes() != classic.tobytes()
    top = ink(nums, (0xFF, 0xA8, 0x14))
    assert any(3 <= y <= 12 and 28 <= x <= 36 for x, y in top)   # a "12" under the top of the dial


def test_twelve_hour_stacked_and_split_with_weather_stay_inside_the_display():
    for layout in ("stacked", "split", "bigdate"):
        img = CF.render(CF.FaceConfig(layout=layout, format_24=False, weather=True), NOW, WX)
        assert img.size == (64, 64) and ink(img, GOLD)
        assert not ink(img, GOLD) & {(x, 63) for x in range(64)}     # nothing runs off the bottom


def test_layout_must_exist_for_the_face_kind():
    for bad in ({"kind": "digital", "layout": "numerals"}, {"kind": "analog", "layout": "stacked"},
                {"kind": "analog", "layout": "split"}, {"background": "photo"}, {"layout": "words"}):
        with pytest.raises(ValueError):
            CF.FaceConfig(**bad)


def test_preview_route_takes_background_and_layout(app):
    st, png = asgi(app, "GET", "/api/clockface/preview.png",
                   query="kind=analog&layout=numerals&background=dusk&scale=2")
    assert st == 200 and png[:8] == b"\x89PNG\r\n\x1a\n"
    st, _ = asgi(app, "GET", "/api/clockface/preview.png", query="kind=digital&layout=numerals")
    assert st == 422


def test_thumbnail_previews_are_64x64_and_differ_per_style(app):
    """Captain: see each clock style as a small picture before selecting it."""
    def thumb(query):
        st, png = asgi(app, "GET", "/api/clockface/preview.png", query=query + "&scale=1")
        assert st == 200
        img = Image.open(io.BytesIO(png))
        assert img.size == (64, 64)
        return img.tobytes()

    layouts = {thumb(f"kind=digital&layout={l}") for l in ("classic", "stacked", "bigdate", "split")}
    backgrounds = {thumb(f"background={b}") for b in ("black", "night", "gradient", "grid", "rain", "dusk")}
    shapes = {thumb(f"kind=analog&shape={s}") for s in ("plain", "square", "rounded", "circle")}
    assert (len(layouts), len(backgrounds), len(shapes)) == (4, 6, 4)


# ---- looks (ORCP-61): a chosen look replaces the classic face at 64x64 only

def test_a_look_draws_its_own_face_and_keeps_24_hour_date_and_weather():
    base = CF.FaceConfig(look="cat", format_24=False)
    classic = CF.render(CF.FaceConfig(), NOW)
    img = CF.render(base, NOW)
    assert img.size == (64, 64) and img.tobytes() != classic.tobytes()
    # 24-hour, Date and Weather still apply
    assert CF.render(CF.FaceConfig(look="cat", format_24=True), NOW).tobytes() != img.tobytes()
    assert CF.render(CF.FaceConfig(look="cat", format_24=False, show_date=False), NOW).tobytes() != img.tobytes()
    tinted = CF.render(CF.FaceConfig(look="cat", format_24=False, weather=True), NOW, {"temp_f": 40, "desc": "Rain", "night": False})
    assert tinted.tobytes() != img.tobytes()
    # a look ignores the classic layout, colours and shape
    assert CF.render(CF.FaceConfig(look="cat", color="#ff0000", shape="square", background="dusk"), NOW).tobytes() \
        == CF.render(CF.FaceConfig(look="cat", color="#00ff00", shape="rounded", layout="stacked"), NOW).tobytes()
    assert CF.render(base, NOW).tobytes() == CF.render(base, NOW).tobytes()      # the same minute draws the same picture


def test_a_look_changes_with_the_minute_and_the_other_sizes_ignore_it():
    assert CF.render(CF.FaceConfig(look="cat"), NOW).tobytes() \
        != CF.render(CF.FaceConfig(look="cat"), NOW.replace(minute=43)).tobytes()
    for size in ("small", "wide", "tall"):
        assert CF.render(CF.FaceConfig(look="cat"), NOW, size=size).tobytes() \
            == CF.render(CF.FaceConfig(), NOW, size=size).tobytes()


def test_settings_saved_before_looks_load_as_classic_and_an_unknown_look_is_refused(settings_file):
    settings_file.write_text(json.dumps({"clockface": {"kind": "digital", "color": "#112233"}}))
    assert CF.load_config().look == "classic"
    settings_file.write_text(json.dumps({"clockface": {"kind": "digital", "look": "glass"}}))
    assert CF.load_config().look == "classic"        # a weather look is not a clock look; defaults load
    for bad in ("glass", "nope", ""):
        with pytest.raises(ValueError):
            CF.FaceConfig(look=bad)


def test_preview_route_takes_a_look(app):
    st, png = asgi(app, "GET", "/api/clockface/preview.png", query="look=cat&scale=2")
    assert st == 200 and png[:8] == b"\x89PNG\r\n\x1a\n"
    assert asgi(app, "GET", "/api/clockface/preview.png", query="look=glass")[0] == 422
    st, body = asgi(app, "GET", "/api/clockface")
    assert st == 200 and body["config"]["look"] == "classic"


@pytest.mark.parametrize("look", ["hearth", "arc"])
def test_cozy_clock_looks_follow_24_hour_and_date_and_ignore_the_classic_controls(look, app):
    """Intent (ORCP-62): Hearth and Day arc follow FaceConfig's 24-hour and Date."""
    NOON = NOW.replace(hour=15, minute=7)
    img = CF.render(CF.FaceConfig(look=look, format_24=False), NOON)
    assert img.size == (64, 64) and img.tobytes() != CF.render(CF.FaceConfig(), NOON).tobytes()
    assert CF.render(CF.FaceConfig(look=look, format_24=True), NOON).tobytes() != img.tobytes()
    assert CF.render(CF.FaceConfig(look=look, format_24=False, show_date=False), NOON).tobytes() != img.tobytes()
    assert CF.render(CF.FaceConfig(look=look, color="#ff0000", shape="square", background="dusk"), NOON).tobytes() \
        == CF.render(CF.FaceConfig(look=look, color="#00ff00", shape="rounded", layout="stacked"), NOON).tobytes()
    st, png = asgi(app, "GET", "/api/clockface/preview.png", query=f"look={look}")
    assert st == 200 and png[:8] == b"\x89PNG\r\n\x1a\n"


def test_day_arc_shows_a_sun_line_only_with_a_home_location(monkeypatch):
    from orcpixels import place as PLACE
    cfg = CF.FaceConfig(look="arc", show_date=False)
    with_home = CF.render(cfg, NOW)
    monkeypatch.setitem(PLACE.OVERRIDE, "home_lat", 999)
    assert CF.render(cfg, NOW).tobytes() != with_home.tobytes()


# ---- the looks move. Intent (requested features): Hearth's fire is animated, then Nap cat and Day arc
# with drifting clouds. A look goes to the sign as its loop, sent again each minute with that minute's
# time; a face with nothing that moves is one picture a minute.
from orcpixels import looks as LOOKS                   # noqa: E402
from orcpixels.render import encode_gif, gif_frames    # noqa: E402
from orcpixels.sources import livefeeds as LF          # noqa: E402

# What holds the time and stands still by day: Hearth's framed clock with the wall and the mantel around
# it, Nap cat's digits below the cat's tail with the date and the roofs, Day arc's valley.
CLOCK_AREA = {"hearth": (9, 0, 55, 28), "cat": (0, 23, 64, 64), "arc": (0, 46, 64, 64)}
# The box around the colon of "4:18" and "4:19", its shadow included, which is all that changes there.
COLON_OF = {"hearth": (27, 6, 30, 13), "cat": (25, 23, 29, 33), "arc": (27, 55, 30, 62)}


def same_picture(a, b):
    """Equal but for the GIF's shared palette, which at some hours rounds a look's colour that lies close
    to one of the sky's: by 5 of 255 at most over a whole day of Nap cat and Day arc."""
    return a.size == b.size and max(hi for _, hi in ImageChops.difference(a, b).getextrema()) <= 5


def colon_times(gif, still, box):
    """How the loop's colon blinks: [lit or not, for how many ms] for each spell while the loop plays twice
    over. A frame's colon is lit when it is the one in `still`, a picture of the same minute."""
    spells = []
    for frame, ms in list(zip(*gif_frames(gif))) * 2:
        lit = same_picture(frame.crop(box), still.crop(box))
        if spells and spells[-1][0] == lit:
            spells[-1][1] += ms
        else:
            spells.append([lit, ms])
    return spells


@pytest.fixture
def clock_at(monkeypatch):
    """The engine's clock held at 20 Dec 2026, 4:18 pm in the suite's zone; the test moves it."""
    t = [1797812280.0]
    monkeypatch.setattr(CF, "time", type("Clock", (), {"time": staticmethod(lambda: t[0])}))
    return t


@pytest.mark.parametrize("look", list(CLOCK_AREA))
def test_a_moving_look_is_sent_as_its_loop_and_again_each_minute_with_the_new_time(settings_file, clock_at, look):
    t, area, lk = clock_at, CLOCK_AREA[look], LOOKS.get(look, "clock")
    cfg = CF.FaceConfig(look=look, format_24=False)

    async def go():
        sign = FakeSign()
        eng = CF.FaceEngine(sign, FakeAuto(), lambda: [])
        await eng.start(cfg)
        t[0] += 60
        await eng._show()                                # what the engine's loop does at the next minute
        await eng.stop()
        return sign
    sign = asyncio.run(go())
    assert sign.sent == [] and len(sign.gifs) == 2 and sign.showing == ("face", "digital clock face")
    for gif, epoch in zip(sign.gifs, (1797812280.0, 1797812340.0)):
        frames, _ = gif_frames(gif)
        assert len(frames) == lk.frames > 1
        still = CF.render(cfg, LF.pt(epoch))             # the minute's own picture, as the stage draws it
        assert same_picture(frames[0], still)
        for f in frames + [still]:
            f.paste((0, 0, 0), COLON_OF[look])
        for f in frames:
            assert f.crop(area).tobytes() == still.crop(area).tobytes()
    first, second = (gif_frames(g)[0][0].crop(area).tobytes() for g in sign.gifs)
    assert first != second                               # 4:18 became 4:19


@pytest.mark.parametrize("look", list(CLOCK_AREA))
def test_a_moving_looks_colon_blinks_once_a_second_without_a_break_where_the_loop_repeats(clock_at, look):
    """Intent (a requested fix): the colon on Hearth, Nap cat and Day arc blinks as the digital face's
    does, half a second lit and half a second dark, also from one pass of the loop to the next."""
    cfg = CF.FaceConfig(look=look, format_24=False)
    now = LF.pt(clock_at[0])
    spells = colon_times(encode_gif(*CF.loop_of(cfg, now)), CF.render(cfg, now), COLON_OF[look])
    assert len(spells) >= 4 and spells == [[True, 500], [False, 500]] * (len(spells) // 2)


@pytest.mark.parametrize("face", [{"layout": "stacked"}, {"layout": "split"},
                                  {"kind": "analog"}, {"kind": "analog", "layout": "bigdate"}],
                         ids=lambda f: "-".join(f.values()))
def test_a_face_with_nothing_that_moves_is_one_picture_a_minute(settings_file, face):
    """Analog faces and the digital layouts without a colon."""
    async def go():
        sign = FakeSign()
        eng = CF.FaceEngine(sign, FakeAuto(), lambda: [])
        await eng.start(CF.FaceConfig(**face))
        await eng.stop()
        return sign
    sign = asyncio.run(go())
    assert len(sign.sent) == 1 and sign.gifs == []
    assert CF.loop_of(CF.FaceConfig(**face), NOW)[0][0].tobytes() == CF.render(CF.FaceConfig(**face), NOW).tobytes()


@pytest.mark.parametrize("look", list(CLOCK_AREA))
def test_the_page_previews_a_moving_look_as_its_loop(app, clock_at, look):
    lk = LOOKS.get(look, "clock")
    st, body = asgi(app, "GET", "/api/clockface")
    assert st == 200 and look in body["animated_looks"]
    st, gif = asgi(app, "GET", "/api/clockface/preview.gif", query=f"look={look}&format_24=false&scale=1")
    assert st == 200 and gif[:6] == b"GIF89a"
    frames, _ = gif_frames(gif)
    assert len(frames) == lk.frames > 1 and len({f.tobytes() for f in frames}) == lk.frames
    st, png = asgi(app, "GET", "/api/clockface/preview.png", query=f"look={look}&format_24=false&scale=1")
    still = Image.open(io.BytesIO(png)).convert("RGB")
    assert same_picture(still, frames[0])
    assert colon_times(gif, still, COLON_OF[look])[:2] == [[True, 500], [False, 500]]


def test_the_page_previews_a_still_face_as_one_frame_and_refuses_a_weather_look(app):
    st, gif = asgi(app, "GET", "/api/clockface/preview.gif", query="kind=analog&scale=2")
    assert st == 200 and len(gif_frames(gif)[0]) == 1 and gif_frames(gif)[0][0].size == (128, 128)
    assert asgi(app, "GET", "/api/clockface/preview.gif", query="look=glass")[0] == 422


# ---- the digital clock's colon blinks. Intent (a requested feature): the hour-minute separator on
# the digital clock blinks once a second, sent as a short loop each minute inside the send budget; the
# page's preview blinks the same way, and 24-hour, Date and Weather keep working.
from orcpixels.studio import BIG_GIF                   # noqa: E402

DIGITS, DOTS = (0xFF, 0xFC, 0x41), (0xFF, 0x86, 0x47)  # a face's colours, as picked on the Clock page
COLON_BOX = (31, 18, 33, 32)                           # the classic layout's two dots with the date line below


def test_the_digital_colon_is_sent_blinking_once_a_second_and_again_each_minute(settings_file, monkeypatch):
    t = [1797824520.0]                                 # 20 Dec 2026, 7:42 pm in the suite's zone
    monkeypatch.setattr(CF, "time", type("Clock", (), {"time": staticmethod(lambda: t[0])}))
    cfg = CF.FaceConfig(color="#FFFC41", accent="#FF8647")

    async def go():
        sign = FakeSign()
        eng = CF.FaceEngine(sign, FakeAuto(), lambda: [])
        await eng.start(cfg)
        t[0] += 60
        await eng._show()                              # what the engine's loop does at the next minute
        await eng.stop()
        return sign
    sign = asyncio.run(go())
    assert sign.sent == [] and len(sign.gifs) == 2 and sign.showing == ("face", "digital clock face")
    lit = []
    for gif in sign.gifs:
        frames, durations = gif_frames(gif)
        assert durations == [500, 500]                 # half a second lit, half a second dark
        lit.append(frames[0].tobytes())
        assert [f.getpixel((31, 18)) for f in frames] == [DOTS, (0, 0, 0)]
        assert ImageChops.difference(*frames).getbbox() == COLON_BOX
    assert lit[0] != lit[1]                            # 7:42 became 7:43


@pytest.mark.parametrize("opts", [{}, {"format_24": False}, {"show_date": False}, {"weather": True},
                                  {"shape": "rounded"}], ids=lambda o: next(iter(o), "plain"))
@pytest.mark.parametrize("background", CF.BACKGROUNDS)
@pytest.mark.parametrize("layout", ["classic", "bigdate"])
def test_only_the_colon_changes_while_it_blinks_and_the_loop_fits_one_send(layout, background, opts):
    """The digits, the AM/PM mark, the date, the weather and the background are the same in both frames,
    and the loop is at most the studio's 15 KB."""
    cfg = CF.FaceConfig(layout=layout, background=background, color="#FFFC41", accent="#FF8647", **opts)
    frames, ms = CF.loop_of(cfg, NOW, WX)
    assert len(frames) == 2 and frames[0].tobytes() == CF.render(cfg, NOW, WX).tobytes()
    left, top, right, bottom = ImageChops.difference(*frames).getbbox()
    assert (right - left, bottom - top) == {"classic": (2, 14), "bigdate": (2, 7)}[layout]       # two dots, one over the other
    colon = DOTS if layout == "classic" else DIGITS
    changed = {(x, y) for x in range(left, right) for y in range(top, bottom)
               if frames[0].getpixel((x, y)) != frames[1].getpixel((x, y))}
    assert {frames[0].getpixel(p) for p in changed} == {colon}
    bare = Image.new("RGB", (64, 64))
    CF.draw_background(bare, background, DOTS)
    assert all(frames[1].getpixel(p) == bare.getpixel(p) for p in changed)                       # the background shows through
    gif = encode_gif(frames, ms)
    assert ImageChops.difference(*gif_frames(gif)[0]).getbbox() == (left, top, right, bottom)
    assert len(gif) <= BIG_GIF


def test_the_page_previews_the_blinking_colon_as_the_display_shows_it(app):
    st, body = asgi(app, "GET", "/api/clockface")
    assert st == 200 and body["blinking_layouts"] == ["classic", "bigdate"]
    for layout in body["blinking_layouts"]:
        st, gif = asgi(app, "GET", "/api/clockface/preview.gif", query=f"layout={layout}&scale=1")
        assert st == 200
        frames, durations = gif_frames(gif)
        assert durations == [500, 500] and frames[0].tobytes() != frames[1].tobytes()
    st, gif = asgi(app, "GET", "/api/clockface/preview.gif", query="kind=analog&scale=1")
    assert st == 200 and len(gif_frames(gif)[0]) == 1
