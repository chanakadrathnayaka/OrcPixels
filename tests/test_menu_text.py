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
        ST.validate("classic", 3)


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(PL, "PLAYLISTS", tmp_path / "playlists.json")
    monkeypatch.setattr(PL, "SLOTS", tmp_path / "device_slots.json")
    from orcpixels.web import create_app
    return create_app(address=None)


def test_fonts_route_lists_what_the_text_screen_offers(app):
    st, r = asgi(app, "GET", "/api/text/fonts")
    assert st == 200
    assert {f["id"]: f["sizes"] for f in r} == {"classic": [1, 2], "tiny": [1, 2, 3]}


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
    st, _ = asgi(app, "POST", "/api/preview/text", {"text": "Hi", "font": "classic", "size": 3})
    assert st == 422


def test_text_preview_matches_the_chosen_style(app):
    st, png = asgi(app, "POST", "/api/preview/text", {"text": "Hi", "color": "ff0000", "font": "classic", "size": 1}, "scale=1")
    assert st == 200
    img = Image.open(io.BytesIO(png)).convert("RGB")
    assert img.size == (64, 64) and lit(img, (255, 0, 0))
