"""The stage. Intent (ORCP-34 stage-engine): "scenes of one of 8 layouts with a widget per slot,
composed to 64x64, rotated every 10-600 s (default 30), redrawn on clock minute or data change,
standing down when another send takes the sign"."""
import asyncio
import datetime as dt

import pytest

from orcpixels import clockface as CF
from orcpixels import stage as ST
from orcpixels.widget_sizes import SIZES
from tests import widget_samples as S
from tests.test_routes_http import asgi

WIDGET_CYCLE = ["clock", "todo", "weather", "calendar"]


def data(now=S.NOW, todos=None):
    return {"now": now, "epoch": S.CAL_NOW, "face": CF.FaceConfig(), "face_weather": None,
            "reading": S.weather_readings()["rain"],
            "todos": S.todo_lists()["three"] if todos is None else todos}


def scene_for(layout):
    n = len(ST.LAYOUTS[layout])
    return ST.Scene(layout=layout, widgets=[WIDGET_CYCLE[i % 4] for i in range(n)])


@pytest.fixture(autouse=True)
def stage_file(tmp_path, monkeypatch):
    monkeypatch.setattr(ST, "STAGE", tmp_path / "stage.json")
    return tmp_path / "stage.json"


def test_there_are_eight_layouts_and_each_tiles_the_64x64_canvas_exactly():
    assert len(ST.LAYOUTS) == 8
    for name, slots in ST.LAYOUTS.items():
        covered = [[0] * 64 for _ in range(64)]
        for size, x, y in slots:
            w, h = SIZES[size]
            for j in range(y, y + h):
                for i in range(x, x + w):
                    covered[j][i] += 1
        assert all(c == 1 for row in covered for c in row), name


@pytest.mark.parametrize("layout", list(ST.LAYOUTS))
def test_each_slot_of_a_composed_scene_is_its_widget_drawn_at_that_slots_size(layout):
    scene, d = scene_for(layout), data()
    img = ST.compose(scene, d)
    assert img.size == (64, 64)
    for (size, x, y), widget in zip(ST.LAYOUTS[layout], scene.widgets):
        w, h = SIZES[size]
        assert img.crop((x, y, x + w, y + h)).tobytes() == ST.draw_widget(widget, size, d).tobytes()


def test_a_widget_with_no_data_yet_shows_no_data_and_the_others_still_draw():
    d = {**data(), "reading": None}
    scene = ST.Scene(layout="four-small", widgets=["clock", "todo", "weather", "calendar"])
    img = ST.compose(scene, d)
    assert img.crop((0, 32, 32, 64)).tobytes() == ST._no_data((32, 32), "weather").tobytes()
    assert img.crop((32, 32, 64, 64)).getbbox() is not None       # the calendar needs no feed
    assert img.crop((0, 0, 32, 32)).getbbox() is not None


# ------------------------------------------------------------------ saved scenes and routes
@pytest.fixture
def app(monkeypatch):
    from orcpixels.web import create_app
    a = create_app(address=None)
    a.state.sign.state.width = a.state.sign.state.height = 64
    return a


def test_a_new_stage_has_no_scenes_and_a_30_second_dwell(app):
    st, r = asgi(app, "GET", "/api/stage")
    assert st == 200 and r["scenes"] == [] and r["dwell_s"] == 30 and r["running"] is False
    assert sorted(r["layouts"]) == sorted(ST.LAYOUTS)


def test_scenes_and_dwell_are_saved_and_survive_a_restart(app, stage_file):
    body = {"scenes": [{"layout": "two-tall", "widgets": ["clock", "todo"]}], "dwell_s": 45}
    st, r = asgi(app, "POST", "/api/stage", body)
    assert st == 200 and r["scenes"] == body["scenes"] and r["dwell_s"] == 45
    assert stage_file.exists()
    assert ST.load().dwell_s == 45 and ST.load().scenes[0].widgets == ["clock", "todo"]


@pytest.mark.parametrize("dwell,ok", [(10, True), (600, True), (9, False), (601, False)])
def test_dwell_must_be_10_to_600_seconds(app, dwell, ok):
    st, _ = asgi(app, "POST", "/api/stage", {"scenes": [], "dwell_s": dwell})
    assert (st == 200) is ok and (ok or st == 422)


@pytest.mark.parametrize("scene", [
    {"layout": "three-up", "widgets": ["clock"]},
    {"layout": "two-wide", "widgets": ["clock"]},
    {"layout": "full", "widgets": ["clock", "todo"]},
    {"layout": "full", "widgets": ["radio"]},
])
def test_a_scene_must_name_a_known_layout_and_one_known_widget_per_slot(app, scene):
    st, _ = asgi(app, "POST", "/api/stage", {"scenes": [scene], "dwell_s": 30})
    assert st == 422


def test_preview_of_a_draft_scene_is_a_64x64_picture_at_the_requested_scale(app):
    import io
    from PIL import Image
    st, png = asgi(app, "POST", "/api/stage/preview", {"layout": "wide-over-two-small",
                                                       "widgets": ["clock", "weather", "todo"]}, "scale=2")
    assert st == 200 and Image.open(io.BytesIO(png)).size == (128, 128)


def test_start_needs_a_scene_and_a_64x64_display(app):
    st, r = asgi(app, "POST", "/api/stage/start")
    assert st == 409 and "scene" in r["detail"]
    app.state.sign.state.width = 96
    st, r = asgi(app, "POST", "/api/stage/start")
    assert st == 409 and "64x64" in r["detail"]


# ------------------------------------------------------------------ the engine
class FakeSign:
    connected = True

    def __init__(self):
        self.resume_hint = None
        self.sent = []
        self.state = type("S", (), {"width": 64, "height": 64})()

    async def send_image(self, img):
        self.sent.append(("image", img.tobytes()))
        self.resume_hint = None            # every send clears the hint, as SignClient does

    async def send_gif(self, gif, first):
        self.sent.append(("gif", first.tobytes()))
        self.resume_hint = None

    def set_showing(self, kind, name=None, **extra):
        self.showing = {"kind": kind, "name": name}


class FakeAuto:
    enabled = False


class Rig:
    def __init__(self, scenes, dwell=30):
        ST.save(ST.StageConfig(scenes=scenes, dwell_s=dwell))
        self.sign, self.t, self.d = FakeSign(), 1000.0, data()

        async def gather():
            return self.d
        self.eng = ST.StageEngine(self.sign, FakeAuto(), lambda: [], gather, clock=lambda: self.t)

    def run(self, coro):
        return asyncio.run(coro)

    def start(self):
        async def go():
            self.eng.index, self.eng.shown_key = 0, None
            await self.eng._show(ST.load(), self.d, 0)
        asyncio.run(go())


def scenes(*layouts):
    return [scene_for(layout) for layout in layouts]


def test_rotation_moves_to_the_next_scene_only_after_the_dwell_and_wraps_around():
    rig = Rig(scenes("full", "two-wide", "four-small"), dwell=30)
    rig.start()
    shown = [rig.sign.sent[0][1]]
    for dt_s, expect_sends in [(29, 1), (1, 2), (29, 2), (1, 3), (30, 4)]:
        rig.t += dt_s
        rig.run(rig.eng.step())
        assert len(rig.sign.sent) == expect_sends, (dt_s, expect_sends)
    sent = [b for _k, b in rig.sign.sent]
    want = [ST.compose(s, rig.d).tobytes() for s in ST.load().scenes]
    assert sent == [want[0], want[1], want[2], want[0]]
    assert rig.eng.index == 0


def test_one_scene_never_rotates_and_is_not_resent_while_nothing_changes():
    rig = Rig(scenes("two-wide"), dwell=10)
    rig.start()
    for _ in range(5):
        rig.t += 600
        rig.run(rig.eng.step())
    assert len(rig.sign.sent) == 1


def test_the_scene_is_redrawn_when_the_clock_minute_changes_and_not_before():
    rig = Rig([ST.Scene(layout="full", widgets=["clock"]), ST.Scene(layout="full", widgets=["todo"])], dwell=600)
    rig.start()
    rig.t += 5
    rig.run(rig.eng.step())
    assert len(rig.sign.sent) == 1                                  # same minute, same picture
    rig.d = data(now=S.NOW + dt.timedelta(minutes=1))
    rig.t += 5
    rig.run(rig.eng.step())
    assert len(rig.sign.sent) == 2 and rig.eng.index == 0           # redraw, no rotation
    assert rig.sign.sent[1][1] == ST.compose(ST.load().scenes[0], rig.d).tobytes()
    assert rig.sign.sent[1][1] != rig.sign.sent[0][1]


def test_the_scene_is_redrawn_when_a_widgets_data_changes():
    rig = Rig([ST.Scene(layout="two-tall", widgets=["clock", "todo"])], dwell=600)
    rig.start()
    rig.d = data(todos=S.todo_lists()["seven"])
    rig.run(rig.eng.step())
    assert len(rig.sign.sent) == 2 and rig.sign.sent[1][1] != rig.sign.sent[0][1]
    rig.run(rig.eng.step())
    assert len(rig.sign.sent) == 2


def test_a_redraw_does_not_restart_the_dwell():
    rig = Rig([ST.Scene(layout="full", widgets=["todo"]), scene_for("two-wide")], dwell=30)
    rig.start()
    rig.t += 20
    rig.d = data(todos=S.todo_lists()["seven"])
    rig.run(rig.eng.step())                                          # data change at t+20
    assert len(rig.sign.sent) == 2 and rig.eng.index == 0
    rig.t += 10                                                      # dwell counted from the first show
    rig.run(rig.eng.step())
    assert rig.eng.index == 1


def test_the_stage_stands_down_when_another_send_takes_the_sign():
    rig = Rig(scenes("full", "two-wide"), dwell=10)
    rig.start()
    assert not rig.eng.taken_over()
    rig.run(rig.sign.send_image(__import__("PIL.Image", fromlist=["Image"]).new("RGB", (64, 64))))
    assert rig.eng.taken_over()
    sent = len(rig.sign.sent)

    async def go():
        real = asyncio.sleep
        async def quick(_s):
            await real(0)
        asyncio.sleep, orig = quick, asyncio.sleep
        try:
            rig.t += 100
            await asyncio.wait_for(rig.eng._loop(), 2)           # returns by itself: nothing more sent
        finally:
            asyncio.sleep = orig
    rig.run(go())
    assert len(rig.sign.sent) == sent


def test_only_a_single_full_weather_scene_is_sent_as_an_animation():
    assert ST.animated_weather(ST.Scene(layout="full", widgets=["weather"]))
    assert not ST.animated_weather(ST.Scene(layout="full", widgets=["clock"]))
    assert not ST.animated_weather(ST.Scene(layout="two-wide", widgets=["weather", "clock"]))
    rig = Rig([ST.Scene(layout="full", widgets=["weather"])])
    rig.start()
    assert rig.sign.sent[0][0] == "gif"
    rig2 = Rig([ST.Scene(layout="two-wide", widgets=["weather", "clock"])])
    rig2.start()
    assert rig2.sign.sent[0][0] == "image"


def test_a_dropped_link_is_retried_and_nothing_is_sent_meanwhile():
    rig = Rig(scenes("full", "two-wide"), dwell=10)
    rig.start()
    rig.sign.connected = False
    rig.t += 10
    rig.run(rig.eng.step())
    assert len(rig.sign.sent) == 1 and rig.eng.resend
    rig.sign.connected = True
    rig.run(rig.eng.step())
    assert len(rig.sign.sent) == 2


def test_a_send_that_takes_the_sign_while_the_stage_gathers_data_is_not_overwritten():
    rig = Rig(scenes("full", "two-wide"), dwell=10)
    rig.start()
    rig.t += 10                                                     # rotation is due
    base = rig.eng.gather

    async def slow_gather():
        d = await base()
        rig.sign.resume_hint = {"kind": "image"}                    # another send lands during the refresh
        return d
    rig.eng.gather = slow_gather
    rig.run(rig.eng.step())
    assert len(rig.sign.sent) == 1 and rig.sign.resume_hint == {"kind": "image"}


def test_start_can_begin_at_a_chosen_scene_and_rejects_one_that_is_not_saved():
    """Studio page 'Show now' on a scene starts the rotation there."""
    class Auto(FakeAuto):
        async def stop(self):
            pass

    rig = Rig(scenes("full", "four-small", "two-wide"))
    rig.eng.auto = Auto()

    async def go():
        await rig.eng.start(2)
        shown = rig.eng.index, rig.sign.sent[-1][1]
        with pytest.raises(ValueError, match="no such scene"):
            await rig.eng.start(3)
        await rig.eng.stop()
        return shown
    index, sent = asyncio.run(go())
    assert index == 2
    assert sent == ST.compose(ST.load().scenes[2], rig.d).tobytes()


# ---- looks (ORCP-61): a 64x64 weather slot draws the saved look, smaller slots do not

def test_a_full_weather_slot_draws_the_saved_look_and_smaller_slots_do_not():
    from orcpixels import weather as W
    d = data()
    plain = ST.draw_widget("weather", "full", d)
    looked = ST.draw_widget("weather", "full", {**d, "weather_look": "glass"})
    assert looked.tobytes() == W.render(d["reading"], 0, look="glass", now=d["now"]).tobytes()
    assert looked.tobytes() != plain.tobytes()
    for size in ("small", "wide", "tall"):
        assert ST.draw_widget("weather", size, {**d, "weather_look": "glass"}).tobytes() \
            == ST.draw_widget("weather", size, d).tobytes()


def test_the_stage_gathers_the_saved_weather_look(app, tmp_path, monkeypatch):
    from orcpixels import settings as SET
    from orcpixels import weather as W
    monkeypatch.setattr(SET, "PATH", tmp_path / "settings.json")
    for eng in (app.state.weather, app.state.clockface):
        monkeypatch.setattr(type(eng.feed), "refresh", lambda self: asyncio.sleep(0))
    assert asyncio.run(ST.make_gather(app))["weather_look"] == "classic"
    W.save_look("glass")
    assert asyncio.run(ST.make_gather(app))["weather_look"] == "glass"


def test_a_full_weather_scene_sends_the_looks_loop_and_redraws_when_the_look_changes():
    from orcpixels import weather as W
    rig = Rig([ST.Scene(layout="full", widgets=["weather"])], dwell=600)
    gifs = []
    orig = rig.sign.send_gif

    async def keep(gif, first):
        gifs.append(gif)
        await orig(gif, first)
    rig.sign.send_gif = keep
    rig.d = {**data(), "weather_look": "glass"}
    rig.start()
    assert gifs[0] == W.render_gif(rig.d["reading"], "glass", rig.d["now"])
    rig.d = {**rig.d, "weather_look": "classic"}
    rig.run(rig.eng.step())
    assert len(gifs) == 2 and gifs[1] == W.render_gif(rig.d["reading"])


@pytest.mark.parametrize("look", ["cat", "hearth", "arc"])
def test_a_full_clock_slot_with_a_moving_look_stays_the_still_first_frame(look):
    """Intent (requested with each look's motion): the looks move on the Clock screen only; a Studio
    clock slot keeps sending one still picture, the loop's first frame."""
    rig = Rig([ST.Scene(layout="full", widgets=["clock"])], dwell=600)
    rig.d = {**data(), "face": CF.FaceConfig(look=look)}
    rig.start()
    assert rig.sign.sent == [("image", CF.loop_of(rig.d["face"], rig.d["now"])[0][0].tobytes())]


# ---- the calendar's Moon page (ORCP-62): a 64x64 calendar slot draws the saved calendar look

def test_a_full_calendar_slot_draws_the_saved_look_and_smaller_slots_keep_the_grid():
    from orcpixels import calendar_screen as C
    d = data()
    looked = ST.draw_widget("calendar", "full", {**d, "calendar_look": "moon"})
    assert looked.tobytes() == C.render(d["epoch"], look="moon").tobytes()
    assert looked.tobytes() != ST.draw_widget("calendar", "full", d).tobytes()
    for size in ("small", "wide", "tall"):
        assert ST.draw_widget("calendar", size, {**d, "calendar_look": "moon"}).tobytes() \
            == ST.draw_widget("calendar", size, d).tobytes()


def test_the_stage_gathers_the_saved_calendar_look(app, tmp_path, monkeypatch):
    from orcpixels import calendar_screen as C
    from orcpixels import settings as SET
    monkeypatch.setattr(SET, "PATH", tmp_path / "settings.json")
    for eng in (app.state.weather, app.state.clockface):
        monkeypatch.setattr(type(eng.feed), "refresh", lambda self: asyncio.sleep(0))
    assert asyncio.run(ST.make_gather(app))["calendar_look"] == "classic"
    C.save_look("moon")
    assert asyncio.run(ST.make_gather(app))["calendar_look"] == "moon"
