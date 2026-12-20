"""Size-aware widgets. Intent (ORCP-34 widget-sizes): clock, to-do, weather and calendar draw at
32x32, 64x32 and 32x64 as well as 64x64, in the 3x5 font; the 64x64 pictures stay pixel-identical.

Golden digests live in tests/golden/widgets.json: "full64" was taken from the renderers before
sizes existed. After a deliberate look change, retake a size with
`python -m tests.widget_samples --update small` (or wide, tall)."""
import datetime as dt
import json

import pytest

from orcpixels import calendar_screen as C, clockface as CF, tinyfont as TF, todo as T, weather as W
from orcpixels import widget_sizes as WS
from tests import widget_samples as S

GOLD = json.loads(S.GOLDEN.read_text())
SIZED = ("small", "wide", "tall")


def test_full_size_is_pixel_identical_to_before_sizes_existed():
    assert S.digests(None) == GOLD["full64"]


def test_naming_the_full_size_changes_nothing():
    assert S.digests("full") == GOLD["full64"]


@pytest.mark.parametrize("name", SIZED)
def test_sized_pictures_match_their_golden_digests(name):
    assert S.digests(name) == GOLD[name]


@pytest.mark.parametrize("name", SIZED)
def test_every_picture_is_the_size_asked_for_and_not_blank(name):
    for key, img in S.renders(name).items():
        assert img.size == S.SIZES[name], key
        assert img.getbbox() is not None, key


@pytest.mark.parametrize("bad", [(48, 48), (64, 16), "huge", (0, 0)])
def test_other_sizes_are_refused(bad):
    with pytest.raises(ValueError):
        CF.render(CF.FaceConfig(), S.NOW, size=bad)
    with pytest.raises(ValueError):
        T.render([], S.NOW, size=bad)


@pytest.fixture
def extents(monkeypatch):
    """Records every text drawn by the four widgets as (name, text, box) so a test can check it
    sits inside the picture it was drawn on. PIL clips silently, so the pixels alone cannot show
    text that ran off an edge."""
    seen = []

    def wrap(orig, scaled):
        def f(img, x, y, text, color, *rest):
            scale = rest[0] if (scaled and rest) else 1
            seen.append((text, x, y, x + TF.text_width(text) * scale, y + TF.GLYPH_H * scale, img.size))
            return orig(img, x, y, text, color, *rest)
        return f
    plain, scaled = wrap(TF.draw_text, False), wrap(TF.draw_text_scaled, True)
    for mod in (CF, W, C):
        monkeypatch.setattr(mod, "draw_text", plain, raising=False)
        monkeypatch.setattr(mod, "draw_text_scaled", scaled, raising=False)
    monkeypatch.setattr(TF, "draw_text", plain)
    return seen


def stress():
    """The inputs most likely to overflow: longest strings, every line switched on."""
    cfgs = [CF.FaceConfig(kind=k, format_24=f, weather=True, shape=sh)
            for k in ("digital", "analog") for f in (True, False) for sh in ("plain", "square", "rounded")]
    long_wx = {"temp_f": -100, "desc": "Thunderstorm", "night": False}
    evs = [{"title": "Quarterly planning review with everyone", "start": S.CAL_NOW + 3600, "d0": "2026-12-19",
            "d1": "2026-12-19", "end": S.CAL_NOW + 7200, "allday": False},
           {"title": "A", "start": S.CAL_NOW + 86400 * 40, "d0": "2027-01-28", "d1": "2027-01-28", "end": S.CAL_NOW + 86400 * 41, "allday": True}]
    return cfgs, long_wx, evs


@pytest.mark.parametrize("name", SIZED)
def test_no_text_runs_past_the_edge_of_its_widget(name, extents):
    S.renders(name)
    cfgs, long_wx, evs = stress()
    size = S.SIZES[name]
    for cfg in cfgs:
        for hour in (0, 9, 12, 23):
            CF.render(cfg, dt.datetime(2026, 12, 28, hour, 59), long_wx, size=size)
    T.render([{"id": str(i), "text": "x" * 40, "done": i % 2 == 0} for i in range(50)], S.NOW, size=size)
    for cond in W.CONDITIONS:
        W.render({"temp_c": -40, "feels_c": -52, "condition": cond, "name": "A very long place name"}, size=size)
    C.render(evs, S.CAL_NOW, size=size)
    C.render([], S.CAL_NOW, size=size)
    assert extents
    for text, x0, y0, x1, y1, (w, h) in extents:
        assert 0 <= x0 and x1 <= w and 0 <= y0 and y1 <= h, (text, (x0, y0, x1, y1), (w, h))


@pytest.mark.parametrize("name,rows", [("small", 3), ("wide", 2), ("tall", 7), ("full", 5)])
def test_todo_shows_as_many_rows_as_fit_and_counts_the_rest(name, rows):
    size = S.SIZES[name]
    items = [{"id": str(i), "text": f"t{i}", "done": False} for i in range(12)]
    assert T.visible_rows(size) == rows
    img = T.render(items, S.NOW, size=size)
    hidden = 12 - rows
    expect = T.render(items[:0], S.NOW, size=size)         # same header with no rows or count
    assert img.tobytes() != expect.tobytes()
    top = {"small": 10, "wide": 15, "tall": 11, "full": T.LIST_TOP}[name]
    pitch = {"small": 7, "wide": 8, "tall": 8, "full": T.ROW_H}[name]
    for n in range(rows):
        band = img.crop((0, top + n * pitch, size[0], top + n * pitch + 5))
        assert band.getbbox() is not None, (name, n)
    below = img.crop((0, top + (rows - 1) * pitch + 5, size[0], size[1]))
    assert below.getbbox() is None, (name, "an extra row was drawn", hidden)


def test_smaller_weather_widgets_are_still_pictures():
    r = S.weather_readings()["rain"]
    for name in SIZED:
        assert W.render(r, 0, size=S.SIZES[name]).tobytes() == W.render(r, 9, size=S.SIZES[name]).tobytes()
    assert W.render(r, 0).tobytes() != W.render(r, 9).tobytes()      # full size still animates


def test_clock_hands_move_at_the_smaller_sizes():
    cfg = CF.FaceConfig(kind="analog", show_date=False)
    for name in SIZED:
        a = CF.render(cfg, dt.datetime(2026, 12, 19, 3, 0), size=S.SIZES[name])
        b = CF.render(cfg, dt.datetime(2026, 12, 19, 3, 20), size=S.SIZES[name])
        assert a.tobytes() != b.tobytes(), name


def test_calendar_marks_today_and_event_days_at_the_smaller_sizes():
    evs, now = S.calendar_inputs()["private"]
    for name in SIZED:
        img = C.render(evs, now, size=S.SIZES[name])
        colours = {c for _, c in img.getcolors(4096)}
        assert C.TODAY in colours and C.MARK in colours, name
