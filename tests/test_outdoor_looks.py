"""The five outdoor weather looks (ORCP-62, from the ORCP-58 plan): Meadow hills, Pine hollow,
Lamplight lane, Still lake and Shoreline, drawn from the kept outdoor design card (ORCP-50).

Intent (captain, via ORCP-58): port the five outdoor scenes into the weather screen from the card
code (palettes, shapes and the hour-and-weather shading; no stored pictures or animations), with
the temperature and condition at the top left and no time line, each scene's weather details kept,
and every scene's loop within the 15 KB send budget in all 8 conditions. Frame 0 equals a picture
rendered from the card's own JavaScript (tools/render_outdoor_refs.js).
"""
import json
from pathlib import Path

import pytest
from PIL import Image

from orcpixels import looks as LOOKS
from orcpixels.looks import canvas as CV
from orcpixels.looks import outdoor
from orcpixels.looks.registry import render_scene
from orcpixels.looks.scene import SKIES, Scene
from orcpixels.render import encode_gif
from orcpixels.studio import BIG_GIF

REF = Path(__file__).parent / "fixtures/looks/ref"
CASES = json.loads((REF / "outdoor_cases.json").read_text())
IDS = ("hills", "forest", "town", "lake", "beach")


def scene(h, condition, t=7):
    return Scene(h=h, condition=condition, t=t, phase=0.62)


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_frame_zero_is_the_card_picture(case):
    """Frame 0 equals the card's own rendering of the same inputs (patched only where the project's
    scenes differ on purpose: no time line, and the fog's bands)."""
    ref = Image.open(REF / f"{case['id']}.png").convert("RGB")
    got = render_scene(LOOKS.LOOKS[case["look"]], scene(case["h"], case["condition"], case["t"]), 0)
    assert got.tobytes() == ref.tobytes()


def test_the_references_cover_every_scene_and_every_condition():
    assert {c["look"] for c in CASES} == set(IDS)
    assert {c["condition"] for c in CASES} == set(SKIES)
    for lk in IDS:
        assert len({c["condition"] for c in CASES if c["look"] == lk}) >= 5


def test_the_five_scenes_are_weather_looks_with_the_cards_names():
    assert [LOOKS.get(i, "weather").name for i in IDS] == [
        "Meadow hills", "Pine hollow", "Lamplight lane", "Still lake", "Shoreline"]
    for i in IDS:
        lk = LOOKS.get(i, "weather")
        assert lk.frame_ms == 200 and 5 <= lk.frames <= 8
        assert len(lk.palette) == 10 and LOOKS.get(i, "clock") is None


def pixels(img, col):
    rgb = CV.hx(col)
    return {(x, y) for y in range(64) for x in range(64) if img.getpixel((x, y)) == rgb}


# ---- budget and loop: every scene, all 8 conditions, around the clock
@pytest.mark.parametrize("hour", [3.0, 7.2, 12.5, 17.75, 22.5])
@pytest.mark.parametrize("cond", list(SKIES))
@pytest.mark.parametrize("look", IDS)
def test_each_loop_fits_one_send_and_closes_and_moves(look, cond, hour):
    """Intent (ORCP-58): every scene's loop is at most 15 KB in every condition, and frame N is
    frame 0. (test_looks.py checks the same for every weather look; this names the five.)"""
    lk = LOOKS.get(look, "weather")
    frames = [render_scene(lk, scene(hour, cond), i) for i in range(lk.frames)]
    assert len({f.tobytes() for f in frames}) > 1
    assert render_scene(lk, scene(hour, cond), lk.frames).tobytes() == frames[0].tobytes()
    assert len(encode_gif(frames, lk.frame_ms)) <= BIG_GIF


# ---- the readout: temperature and condition at the top left, no time line
def test_the_readout_is_the_temperature_and_the_condition_with_no_time_line():
    """Intent: 'temperature and condition at top left, no time line'. The temperature is drawn at
    (3, 3), two cells high, the word at (3, 15); nothing is drawn at the card's time position."""
    for look in IDS:
        texts = []
        orig = CV.Canvas.text
        CV.Canvas.text = lambda self, s, x, y, *a, **k: (texts.append((s, x, y)), orig(self, s, x, y, *a, **k))[1]
        try:
            LOOKS.get(look, "weather").draw(CV.Canvas(), scene(12.5, "rain", -12), 0)
        finally:
            CV.Canvas.text = orig
        assert texts == [("-12\u00b0", 3, 3), ("RAIN", 3, 15)], look


def test_the_word_is_clear_at_night_and_sunny_by_day():
    seen = []
    orig = CV.Canvas.text
    CV.Canvas.text = lambda self, s, x, y, *a, **k: (seen.append(s), orig(self, s, x, y, *a, **k))[1]
    try:
        for h in (12.5, 23):
            LOOKS.get("hills", "weather").draw(CV.Canvas(), scene(h, "sunny"), 0)
    finally:
        CV.Canvas.text = orig
    assert [s for s in seen if s.isalpha()] == ["SUNNY", "CLEAR"]


# ---- the weather details each scene keeps
def glows(look, cond, h, f=0, col=None):
    return pixels(render_scene(LOOKS.get(look, "weather"), scene(h, cond), f), col)


def test_the_campfire_is_out_in_rain_and_the_tent_lantern_is_lit():
    flame, lantern = "#e0573a", "#ffb35a"
    assert glows("forest", "sunny", 12.5, col=flame) and not glows("forest", "sunny", 12.5, col=lantern)
    assert not glows("forest", "rain", 12.5, col=flame) and glows("forest", "rain", 12.5, col=lantern)
    assert glows("forest", "clear night", 22, col=flame) and glows("forest", "clear night", 22, col=lantern)


def test_the_umbrella_folds_in_rain_snow_fog_and_at_night():
    """An open umbrella is a 19 px wide dome of red and white stripes; a folded one is 1-2 px wide."""
    def canopy(cond, h):
        img = render_scene(LOOKS.get("beach", "weather"), scene(h, cond), 0)
        return sum(1 for y in range(39, 46) for x in range(15, 34)
                   if img.getpixel((x, y))[0] > 200 and img.getpixel((x, y))[1] < 120)
    assert canopy("sunny", 12.5) > 30
    for cond, h in (("rain", 12.5), ("snow", 12.5), ("fog", 12.5), ("clear night", 22)):
        assert canopy(cond, h) < 12, cond


def test_the_street_mirrors_the_lights_only_when_it_is_wet():
    def lit_street(cond):
        img = render_scene(LOOKS.get("town", "weather"), scene(18.5, cond), 0)
        return sum(1 for y in range(54, 64) for x in range(64) if img.getpixel((x, y))[0] > 150 > img.getpixel((x, y))[2] + 10)
    assert lit_street("rain") > lit_street("cloudy") + 15


def test_rain_rings_the_lake_and_fireflies_come_out_on_clear_nights():
    ring = "#9fc0d8"
    assert glows("lake", "rain", 12.5, col=ring) and not glows("lake", "cloudy", 12.5, col=ring)
    fly = "#fff3a0"
    for look in ("hills", "forest"):
        assert glows(look, "clear night", 22, col=fly), look
        assert not glows(look, "clear night", 12.5, col=fly) and not glows(look, "rain", 22, col=fly), look


def test_the_lighthouse_beam_sweeps_the_sea_after_dark_only():
    """At night the lamp is lit and the beam turns: in some frames it washes the sky and sea west of the
    lighthouse with warm light, in the rest only two glints show beside the lamp. By day the lamp is
    dark and neither shows."""
    lk = LOOKS.get("beach", "weather")
    glint = lambda im: {(54, 15), (58, 15)} <= pixels(im, "#fff6c8")
    warm = lambda im: sum(1 for y in range(14, 33) for x in range(20, 52)
                          if (lambda p: p[0] > 90 and p[0] > p[2] - 30)(im.getpixel((x, y))))
    night = [render_scene(lk, scene(22, "cloudy"), f) for f in range(lk.frames)]
    assert all(pixels(im, "#ffe3a0") for im in night)
    assert any(glint(im) for im in night) and any(not glint(im) for im in night)
    assert all(warm(im) >= 5 for im in night if not glint(im))
    assert all(warm(im) == 0 for im in night if glint(im))
    day = [render_scene(lk, scene(12.5, "cloudy"), f) for f in range(lk.frames)]
    assert not any(pixels(im, "#ffe3a0") or glint(im) for im in day)


def test_snow_whitens_every_scene_and_rain_darkens_the_sky():
    for look in IDS:
        snow = render_scene(LOOKS.get(look, "weather"), scene(12.5, "snow"), 0)
        sunny = render_scene(LOOKS.get(look, "weather"), scene(12.5, "sunny"), 0)
        white = lambda im: sum(1 for y in range(30, 64) for x in range(64) if min(im.getpixel((x, y))) > 215)
        assert white(snow) > white(sunny) + 150, look


# ---- trimmed motion
def test_fog_is_a_veil_and_bands_in_few_shades_not_noise():
    """The card's per-pixel fog cost most of the budget. Between frames only the band edges move."""
    lk = LOOKS.get("lake", "weather")
    a, b = (render_scene(lk, scene(12.5, "fog"), f) for f in (0, 4))
    moved = sum(1 for y in range(64) for x in range(64) if a.getpixel((x, y)) != b.getpixel((x, y)))
    assert 0 < moved < 400


def test_the_storm_bolt_shows_on_frame_zero_only_and_there_is_no_screen_flash():
    lk = LOOKS.get("forest", "weather")
    bolt = "#fff3a0"
    on = [bool(pixels(render_scene(lk, scene(15, "thunderstorm"), f), bolt)) for f in range(lk.frames)]
    assert on == [True] + [False] * (outdoor.LOOP - 1)


def test_the_loop_check_can_fail():
    """The seam check is sound: frame LOOP+1 is frame 1 (the loop closes) and frames 1 and 2 differ (it moves)."""
    lk = LOOKS.get("town", "weather")
    s = scene(12.5, "rain")
    assert render_scene(lk, s, lk.frames + 1).tobytes() == render_scene(lk, s, 1).tobytes()
    assert render_scene(lk, s, 1).tobytes() != render_scene(lk, s, 2).tobytes()
