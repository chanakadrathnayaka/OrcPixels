"""Menu v1 (approved mockup D): text with font, size and colour.

Intent source: the captain's approval of mockup D with "Text with font and size added to colour".
"""
import io

import pytest
from PIL import Image

from orcpixels import playlist as PL
from orcpixels import styled_text as ST
from tests.test_routes_http import asgi


def lit(img, color):
    return [(x, y) for y in range(img.height) for x in range(img.width) if img.getpixel((x, y)) == color]


def test_a_frame_is_64x64_and_only_the_chosen_colour_is_lit():
    img = ST.render("HELLO", (255, 0, 128), font="classic", size=1)
    assert img.size == (64, 64)
    assert {img.getpixel((x, y)) for x in range(64) for y in range(64)} == {(0, 0, 0), (255, 0, 128)}


def test_size_scales_whole_pixels_so_bigger_text_is_taller():
    def rows(font, size):
        ys = [y for _, y in lit(ST.render("AB", (255, 255, 255), font=font, size=size), (255, 255, 255))]
        return max(ys) - min(ys) + 1
    assert rows("tiny", 1) == 5 and rows("tiny", 2) == 10 and rows("tiny", 3) == 15
    assert rows("classic", 2) > rows("classic", 1)


def test_fonts_differ_for_the_same_text():
    a = ST.render("Hi", font="classic", size=1)
    b = ST.render("Hi", font="tiny", size=1)
    assert a.tobytes() != b.tobytes()


def test_long_text_wraps_and_never_leaves_the_panel():
    img = ST.render("the quick brown fox jumps over the lazy dog again and again", font="classic", size=2)
    assert img.size == (64, 64)
    assert len(lit(img, (255, 255, 255))) > 0


def test_a_word_wider_than_the_panel_is_split_not_dropped():
    lines = ST._wrap("tiny", 3, "ABCDEFGHIJKLM")
    assert len(lines) > 1 and "".join(lines) == "ABCDEFGHIJKLM"
    assert all(ST._measure("tiny", ln, 3) <= 64 for ln in lines)


def test_unsupported_font_or_size_is_rejected():
    with pytest.raises(ValueError):
        ST.validate("comic", 1)
    with pytest.raises(ValueError):
        ST.validate("classic", 5)   # 16 px x 5 is taller than the panel
    with pytest.raises(ValueError):
        ST.validate("tiny", 10)


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(PL, "PLAYLISTS", tmp_path / "playlists.json")
    monkeypatch.setattr(PL, "SLOTS", tmp_path / "device_slots.json")
    from orcpixels.web import create_app
    return create_app(address=None)


def test_fonts_route_lists_what_the_text_screen_offers(app):
    st, r = asgi(app, "GET", "/api/text/fonts")
    assert st == 200
    assert [f["id"] for f in r["fonts"]] == ["classic", "tiny", "bold", "round", "retro", "thin"]
    assert max(len(f["sizes"]) for f in r["fonts"]) == 9 and all(1 in f["sizes"] for f in r["fonts"])
    assert len(r["colours"]) == 16
    assert [m["id"] for m in r["motions"]] == ["still", "scroll_left", "scroll_up", "blink", "fade"]


def test_styled_text_posts_an_image_to_the_sign_in_the_chosen_colour(app):
    sent = []

    async def fake_send_image(img):
        sent.append(img)
    app.state.sign.send_image = fake_send_image
    st, r = asgi(app, "POST", "/api/text", {"text": "Hi", "color": "#00ff80", "font": "tiny", "size": 2})
    assert st == 200, r
    assert len(sent) == 1 and sent[0].size == (64, 64)
    assert lit(sent[0].convert("RGB"), (0, 255, 128))


def test_styled_text_rejects_an_unknown_font_without_sending(app):
    sent = []

    async def fake_send_image(img):
        sent.append(img)
    app.state.sign.send_image = fake_send_image
    st, _ = asgi(app, "POST", "/api/text", {"text": "Hi", "font": "comic", "size": 1})
    assert st == 422 and not sent
    st, _ = asgi(app, "POST", "/api/preview/text", {"text": "Hi", "font": "classic", "size": 5})
    assert st == 422


def test_text_preview_matches_the_chosen_style(app):
    st, png = asgi(app, "POST", "/api/preview/text", {"text": "Hi", "color": "ff0000", "font": "classic", "size": 1}, "scale=1")
    assert st == 200
    img = Image.open(io.BytesIO(png)).convert("RGB")
    assert img.size == (64, 64) and lit(img, (255, 0, 0))


# ---- richer text screens (captain: "different fonts, different sizes of fonts and more color selection")
NEW_FONTS = ["bold", "round", "retro", "thin"]


@pytest.mark.parametrize("font", NEW_FONTS)
def test_each_new_font_draws_crisp_lit_pixels_inside_the_panel(font):
    img = ST.render("Hello 123", (255, 255, 255), (10, 20, 30), font, 1)
    assert img.size == (64, 64)
    assert {img.getpixel((x, y)) for x in range(64) for y in range(64)} == {(10, 20, 30), (255, 255, 255)}


@pytest.mark.parametrize("font", list(ST.FONTS))
def test_every_offered_size_fits_the_panel_height_and_two_wide_letters(font):
    for n in ST.FONTS[font]["sizes"]:
        assert ST._line_height(font, n) <= 64 and ST._measure(font, "WW", n) <= 64
    nxt = ST.FONTS[font]["sizes"][-1] + 1
    assert nxt > 9 or ST._line_height(font, nxt) > 64 or ST._measure(font, "WW", nxt) > 64


def test_tiny_reaches_size_nine_and_background_colour_fills_the_panel():
    assert 9 in ST.FONTS["tiny"]["sizes"]
    img = ST.render("A", (255, 255, 255), (0, 0, 90), "tiny", 9)
    assert img.getpixel((0, 0)) == (0, 0, 90)


def test_there_are_sixteen_distinct_valid_colours():
    assert len(set(ST.COLOURS)) == 16
    assert all(len(c) == 7 and c[0] == "#" and int(c[1:], 16) >= 0 for c in ST.COLOURS)


def test_blink_alternates_text_and_blank():
    frames, durs = ST.render_frames("Hi", (255, 0, 0), (0, 0, 0), "bold", 2, "blink", "fast")
    assert len(frames) == 2 and durs == [250, 250]
    assert lit(frames[0], (255, 0, 0)) and not lit(frames[1], (255, 0, 0))


def test_fade_climbs_to_full_colour_and_loops_back_to_dark():
    frames, _ = ST.render_frames("Hi", (200, 100, 0), (0, 0, 0), "classic", 1, "fade", "medium")
    peaks = [max((c for _, c in f.getcolors()), key=sum) for f in frames]
    assert sum(peaks[0]) == 0 and peaks[10] == (200, 100, 0)
    assert sum(peaks[-1]) < sum(peaks[10]) and sum(peaks[-1]) > 0   # next frame is the dark first one


@pytest.mark.parametrize("speed,step", [("slow", 1), ("medium", 2), ("fast", 3)])
def test_scroll_left_moves_the_text_one_step_per_frame_and_starts_and_ends_off_screen(speed, step):
    frames, durs = ST.render_frames("Hello", (255, 255, 255), (0, 0, 0), "bold", 1, "scroll_left", speed)
    assert len(durs) == len(frames) <= ST.MAX_FRAMES
    assert not lit(frames[0], (255, 255, 255))     # seamless loop: nothing shown at the seam
    first_cols = [min(x for x, _ in lit(f, (255, 255, 255))) for f in frames[1:4]]
    assert first_cols[0] - first_cols[1] == step
    assert lit(frames[-1], (255, 255, 255)) == [] or max(x for x, _ in lit(frames[-1], (255, 255, 255))) < step + 1


def test_scroll_up_brings_the_last_line_in_from_the_bottom_and_is_capped():
    text = "word " * 40
    frames, _ = ST.render_frames(text, (255, 255, 255), (0, 0, 0), "classic", 2, "scroll_up", "slow")
    assert len(frames) <= ST.MAX_FRAMES
    assert not lit(frames[0], (255, 255, 255))
    ys = [max(y for _, y in lit(f, (255, 255, 255))) for f in frames[1:3]]
    assert ys[0] == 63 and ys[1] == 63   # bottom edge filled while the block enters


def test_unknown_motion_or_speed_is_rejected():
    with pytest.raises(ValueError):
        ST.validate_motion("spin", "slow")
    with pytest.raises(ValueError):
        ST.validate_motion("blink", "warp")


def test_moving_text_posts_a_gif_to_the_sign(app):
    sent = []

    async def fake_send_gif(gif, first_frame=None):
        sent.append((gif, first_frame))
    app.state.sign.send_gif = fake_send_gif
    st, r = asgi(app, "POST", "/api/text", {"text": "Hello there", "color": "#00ff80", "bg_color": "#000040",
                                            "font": "round", "size": 1, "motion": "scroll_left", "motion_speed": "fast"})
    assert st == 200, r
    im = Image.open(io.BytesIO(sent[0][0]))
    assert im.size == (64, 64) and im.n_frames > 5


def test_bad_motion_is_rejected_without_sending(app):
    sent = []

    async def fake_send_gif(gif, first_frame=None):
        sent.append(gif)
    app.state.sign.send_gif = fake_send_gif
    st, _ = asgi(app, "POST", "/api/text", {"text": "Hi", "font": "bold", "size": 1, "motion": "spin"})
    assert st == 422 and not sent


def test_motion_preview_is_an_animated_gif(app):
    st, gif = asgi(app, "POST", "/api/preview/text", {"text": "Hi", "font": "bold", "size": 1, "motion": "blink"}, "scale=1")
    assert st == 200 and Image.open(io.BytesIO(gif)).n_frames == 2
