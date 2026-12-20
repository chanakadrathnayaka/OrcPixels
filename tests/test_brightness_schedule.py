"""Day/night brightness schedule. Intent: "Day/night brightness schedule with a weekend
toggle on Settings, applied at local times while OrcPixels runs."
"""
import asyncio
import json
from datetime import datetime

import pytest

from orcpixels import settings as S
from orcpixels.schedule import Scheduler, due_level, normalise

CFG = {"enabled": True, "day_level": 80, "night_level": 20,
       "day_start": "07:00", "night_start": "21:00", "weekends": True}
MON = (2026, 12, 21)   # a Monday
SAT = (2026, 12, 19)   # a Saturday


def at(day, h, m=0):
    return datetime(*day, h, m)


@pytest.mark.parametrize("day,h,m,want", [
    (MON, 6, 59, ("night", 20)), (MON, 7, 0, ("day", 80)), (MON, 20, 59, ("day", 80)),
    (MON, 21, 0, ("night", 20)), (MON, 0, 0, ("night", 20)), (SAT, 12, 0, ("day", 80)),
])
def test_levels_at_local_times(day, h, m, want):
    assert due_level(CFG, at(day, h, m)) == want


def test_night_start_before_day_start_wraps_midnight():
    cfg = {**CFG, "day_start": "22:00", "night_start": "06:00"}
    assert due_level(cfg, at(MON, 23)) == ("day", 80)
    assert due_level(cfg, at(MON, 3)) == ("day", 80)
    assert due_level(cfg, at(MON, 12)) == ("night", 20)


def test_weekend_toggle_off_leaves_saturday_and_sunday_alone():
    cfg = {**CFG, "weekends": False}
    assert due_level(cfg, at(SAT, 23)) is None
    assert due_level(cfg, at((2026, 12, 20), 12)) is None
    assert due_level(cfg, at(MON, 23)) == ("night", 20)


def test_disabled_schedule_does_nothing():
    assert due_level({**CFG, "enabled": False}, at(MON, 23)) is None


class FakeSign:
    def __init__(self):
        self.connected, self.sent, self.fail = True, [], False

    async def brightness(self, level):
        if self.fail:
            raise OSError("link down")
        self.sent.append(level)


def run(c):
    return asyncio.run(c)


def test_applies_once_per_period_so_a_manual_change_holds_until_the_next_boundary():
    sign, clock = FakeSign(), {"t": at(MON, 8)}
    sch = Scheduler(sign, lambda: CFG, now=lambda: clock["t"])
    run(sch.tick()); run(sch.tick())
    clock["t"] = at(MON, 21, 0)
    run(sch.tick()); run(sch.tick())
    assert sign.sent == [80, 20]


def test_retries_while_disconnected_or_failing_then_applies():
    sign = FakeSign()
    sch = Scheduler(sign, lambda: CFG, now=lambda: at(MON, 8))
    sign.connected = False
    run(sch.tick())
    sign.connected, sign.fail = True, True
    run(sch.tick())
    assert sign.sent == [] and "link down" in sch.last_error
    sign.fail = False
    run(sch.tick())
    assert sign.sent == [80] and sch.last_error is None


def test_a_save_sends_the_level_again_even_when_it_is_unchanged():
    sign, cfg = FakeSign(), dict(CFG)
    sch = Scheduler(sign, lambda: cfg, now=lambda: at(MON, 8))
    run(sch.tick())
    cfg["day_level"] = 55                 # an edited level is picked up on the next tick
    run(sch.tick())
    run(sch.tick())
    assert sign.sent == [80, 55]
    sch.reapply(); run(sch.tick())        # saving the same values after a manual dim restores it
    assert sign.sent == [80, 55, 55]


def test_defaults_when_nothing_saved():
    assert normalise(None)["enabled"] is False and normalise({"day_level": 5})["day_level"] == 5


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "PATH", tmp_path / "settings.json")
    from fastapi import FastAPI
    from orcpixels.schedule import install
    a = FastAPI()
    install(a, FakeSign())
    return a


def call(app, method, path, body=None):
    raw = json.dumps(body).encode() if body is not None else b""
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method,
             "scheme": "http", "path": path, "raw_path": path.encode(), "root_path": "",
             "query_string": b"", "server": ("t", 80), "client": ("t", 1),
             "headers": [(b"content-type", b"application/json")]}
    out = {"body": b"", "status": None}
    msgs = [{"type": "http.request", "body": raw, "more_body": False}]

    async def receive():
        if msgs:
            return msgs.pop(0)
        await asyncio.Event().wait()

    async def send(m):
        if m["type"] == "http.response.start":
            out["status"] = m["status"]
        elif m["type"] == "http.response.body":
            out["body"] += m.get("body", b"")
    asyncio.run(app(scope, receive, send))
    return out["status"], json.loads(out["body"])


def test_route_saves_and_reads_back_and_rejects_bad_input(app):
    new = {**CFG, "enabled": False, "day_level": 90, "weekends": False}
    st, body = call(app, "POST", "/api/brightness-schedule", new)
    assert st == 200 and body["day_level"] == 90
    st, got = call(app, "GET", "/api/brightness-schedule")
    assert got == {k: new[k] for k in new}
    assert call(app, "POST", "/api/brightness-schedule", {**new, "day_level": 101})[0] == 422
    assert call(app, "POST", "/api/brightness-schedule", {**new, "day_start": "7am"})[0] == 422
    assert call(app, "POST", "/api/brightness-schedule", {**CFG, "night_start": "07:00"})[0] == 400
