"""To-do list on the sign. Intent: "create, tick and delete to-do items saved on the PC and
drawn on the sign in the split layout (small clock on top, about 5 tasks below)"."""
import datetime as dt
import json

import pytest

from orcpixels import todo as T
from tests.test_routes_http import asgi

NOW = dt.datetime(2026, 12, 19, 19, 20)


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(T, "TODOS", tmp_path / "todos.json")
    from orcpixels.web import create_app
    a = create_app(address=None)
    sent = []
    sign = a.state.sign
    sign.state.width = sign.state.height = 64

    async def fake_send(img):
        sent.append(img.copy())
        sign.showing = None
    monkeypatch.setattr(sign, "send_image", fake_send)
    monkeypatch.setattr(type(sign), "connected", property(lambda s: True))
    a.state.sent = sent
    return a


def test_add_tick_delete_roundtrip_and_survives_a_restart(app, tmp_path):
    st, r = asgi(app, "POST", "/api/todos", {"text": "  buy   milk "})
    assert st == 200 and [i["text"] for i in r["items"]] == ["buy milk"]
    asgi(app, "POST", "/api/todos", {"text": "call mum"})
    first = r["items"][0]["id"]
    st, r = asgi(app, "PATCH", f"/api/todos/{first}", {"done": True})
    assert st == 200 and [i["done"] for i in r["items"]] == [True, False]
    saved = json.loads((tmp_path / "todos.json").read_text())
    assert [i["text"] for i in saved["items"]] == ["buy milk", "call mum"]   # on disk, not in memory
    st, r = asgi(app, "DELETE", f"/api/todos/{first}")
    assert st == 200 and [i["text"] for i in r["items"]] == ["call mum"]
    assert asgi(app, "DELETE", f"/api/todos/{first}")[0] == 404
    assert asgi(app, "PATCH", "/api/todos/nope", {"done": True})[0] == 404


def test_rejects_blank_overlong_and_beyond_the_cap(app):
    assert asgi(app, "POST", "/api/todos", {"text": "   "})[0] == 422
    assert asgi(app, "POST", "/api/todos", {"text": "x" * (T.MAX_TEXT + 1)})[0] == 422
    for n in range(T.MAX_ITEMS):
        assert asgi(app, "POST", "/api/todos", {"text": f"t{n}"})[0] == 200
    assert asgi(app, "POST", "/api/todos", {"text": "one more"})[0] == 409


def lit(img, box):
    x0, y0, x1, y1 = box
    return sum(1 for x in range(x0, x1) for y in range(y0, y1) if img.getpixel((x, y)) != (0, 0, 0))


def items(*texts, done=()):
    return [{"id": str(i), "text": t, "done": i in done} for i, t in enumerate(texts)]


def test_frame_is_64x64_with_clock_on_top_and_five_task_rows_below():
    img = T.render(items("a", "b", "c", "d", "e", "f", "g"), NOW)
    assert img.size == (64, 64)
    assert lit(img, (0, 0, 64, 12)) > 20                       # the clock digits
    for n in range(5):
        top = T.LIST_TOP + n * T.ROW_H
        assert lit(img, (0, top, 64, top + 5)) > 0, n         # five visible rows
    assert lit(img, (50, 0, 64, 7)) > 0                        # "+2" in the corner marks the hidden ones
    assert lit(T.render(items("a", "b", "c", "d", "e"), NOW), (50, 0, 64, 7)) == 0


def test_clock_tracks_the_minute():
    a = T.render([], NOW)
    b = T.render([], NOW + dt.timedelta(minutes=1))
    assert a.tobytes() != b.tobytes()


def test_done_tasks_sort_after_open_ones_and_are_dimmed():
    its = items("done one", "open one", done={0})
    assert [i["text"] for i in T.shown(its)] == ["open one", "done one"]
    img = T.render(its, NOW)
    assert img.getpixel((2, T.LIST_TOP + 2)) == T.OPEN         # first row: the open task's box
    assert img.getpixel((4, T.LIST_TOP + T.ROW_H + 2)) == T.DONE   # second row: ticked box


def test_show_draws_the_list_and_later_changes_redraw_it(app):
    asgi(app, "POST", "/api/todos", {"text": "water plants"})
    assert app.state.sent == []                                # nothing drawn until Show
    st, r = asgi(app, "POST", "/api/todos/show")
    assert st == 200 and len(app.state.sent) == 1
    assert app.state.sign.showing["kind"] == "todo" and app.state.sign.resume_hint["kind"] == "todo"
    asgi(app, "POST", "/api/todos", {"text": "post letter"})
    assert len(app.state.sent) == 2                            # the sign follows the edit


def test_show_refuses_a_display_that_is_not_64x64(app):
    app.state.sign.state.height = 16
    assert asgi(app, "POST", "/api/todos/show")[0] == 409
    assert app.state.sent == []


def test_preview_png_is_served(app):
    st, body = asgi(app, "GET", "/api/todos/preview.png", query="scale=2")
    assert st == 200 and body[:8] == b"\x89PNG\r\n\x1a\n"


# Intent (task ask): "rotate the task descriptions if the text doesn't fit for the display size";
# short tasks stay still.
LONG = "renew the car insurance before friday"      # 148 px of 3x5 glyphs; a row is 53 px


def row_pixels(img, n, x0=T.TEXT_X):
    y = T.LIST_TOP + n * T.ROW_H
    return {(x, yy): img.getpixel((x, yy)) for x in range(x0, 64) for yy in range(y, y + 5)}


def test_short_tasks_stay_still():
    its = items("buy milk", "call mum")
    imgs, durs = T.frames(its, NOW)
    assert len(imgs) == 1 and T.gif(its, NOW) is None
    assert imgs[0].tobytes() == T.render(its, NOW).tobytes()


def test_a_long_task_slides_to_its_last_letter_and_back_to_the_start():
    its = items(LONG, "short")
    imgs, durs = T.frames(its, NOW)
    assert len(imgs) > 3 and len(durs) == len(imgs)
    assert durs[0] == durs[-1] == T.REST_MS and set(durs[1:-1]) == {T.SCROLL_MS}
    assert imgs[0].tobytes() == T.render(its, NOW, offset=0).tobytes()
    assert row_pixels(imgs[0], 0) != row_pixels(imgs[-1], 0)          # the long row moved
    assert row_pixels(imgs[0], 1) == row_pixels(imgs[-1], 1)          # the short one did not
    # last frame ends exactly on the final glyph: the text's right edge sits at the row's edge
    last = row_pixels(imgs[-1], 0)
    assert any(c != (0, 0, 0) for (x, _), c in last.items() if x == 62)


def test_sliding_text_never_spills_onto_the_checkbox_or_the_clock():
    imgs, _ = T.frames(items(LONG), NOW)
    top = T.render(items(LONG), NOW)
    for f in imgs:
        assert lit(f, (0, T.LIST_TOP, T.TEXT_X, T.LIST_TOP + 5)) == lit(top, (0, T.LIST_TOP, T.TEXT_X, T.LIST_TOP + 5))
        assert lit(f, (63, T.LIST_TOP, 64, T.LIST_TOP + 5)) == 0      # clipped at the row's right edge
        assert f.crop((0, 0, 64, 13)).tobytes() == top.crop((0, 0, 64, 13)).tobytes()


def test_done_strike_through_follows_the_slide():
    imgs, _ = T.frames(items(LONG, done={0}), NOW)
    y = T.LIST_TOP + 2
    assert all(f.getpixel((T.TEXT_X + 10, y)) == T.DONE_TEXT for f in imgs)


def test_without_an_offset_a_long_task_is_cut_at_the_row_edge_for_the_studio_widget():
    img = T.render(items(LONG), NOW)
    assert lit(img, (63, T.LIST_TOP, 64, T.LIST_TOP + 5)) == 0        # nothing touches the right edge
    assert lit(img, (T.TEXT_X + 40, T.LIST_TOP, 62, T.LIST_TOP + 5)) > 0
    assert T.render(items(LONG), NOW, size="small").size == (32, 32)


def test_a_smaller_display_scrolls_for_its_own_width():
    assert T.overflow(items("water the garden"), "full") > 0
    assert T.overflow(items("water the garden"), "small") > T.overflow(items("water the garden"), "full")
    assert T.overflow(items("hi"), "small") == 0


def test_show_sends_a_gif_for_a_long_task_and_a_still_for_short_ones(app, monkeypatch):
    gifs = []

    async def fake_gif(data, first):
        gifs.append((data, first.size))
        app.state.sign.showing = None
    monkeypatch.setattr(app.state.sign, "send_gif", fake_gif)
    asgi(app, "POST", "/api/todos", {"text": "short"})
    asgi(app, "POST", "/api/todos/show")
    assert len(app.state.sent) == 1 and gifs == []
    asgi(app, "POST", "/api/todos", {"text": LONG})
    assert len(gifs) == 1 and gifs[0][0][:6] == b"GIF89a" and gifs[0][1] == (64, 64)
    assert len(app.state.sent) == 1


def test_preview_gif_animates_only_when_something_overflows(app):
    from io import BytesIO
    from PIL import Image
    asgi(app, "POST", "/api/todos", {"text": "short"})
    st, body = asgi(app, "GET", "/api/todos/preview.gif", query="scale=2")
    assert st == 200 and Image.open(BytesIO(body)).n_frames == 1
    asgi(app, "POST", "/api/todos", {"text": LONG})
    st, body = asgi(app, "GET", "/api/todos/preview.gif", query="scale=2")
    im = Image.open(BytesIO(body))
    assert st == 200 and im.n_frames > 3 and im.size == (128, 128)
