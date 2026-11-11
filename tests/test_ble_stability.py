"""fix/ble-stability: pacing, stall detection, single reconnect owner with escalating
backoff, deep reset (OS-level teardown check) and the optional Bluetooth radio reset.

The fake sign below behaves like the 64x64 on Nov 5-10 2026: it acks every PNG
(05 00 02 00 03) and answers device_info until `frozen` is set; from then on GATT
connects and writes still succeed but nothing is ever notified again.
"""
import asyncio
import logging
import time
import types

import pytest
from PIL import Image

from orcpixels import ble_os as OS
from orcpixels import ble_sign as BS
from orcpixels.loopwatch import LoopWatch

ADDR = "AA:BB:CC:DD:EE:FF"   # placeholder, not a real sign


class Sign:
    frozen = False
    advertising = True
    os_connected = False         # what Windows reports for the address


class FakeBleak:
    instances: list = []

    def __init__(self, dev, disconnected_callback=None, timeout=None, winrt=None):
        self.cb = disconnected_callback
        self.is_connected = False
        self.mtu_size = 512
        self.writes: list[tuple[float, bytes]] = []
        self._buf = b""
        self._need = 0
        FakeBleak.instances.append(self)

    async def connect(self):
        await asyncio.sleep(0.001)
        self.is_connected = True

    async def start_notify(self, uuid, cb):
        self.notify = cb

    async def write_gatt_char(self, uuid, data, response=True):
        data = bytes(data)
        self.writes.append((time.monotonic(), data))
        if not self._buf:
            self._need = int.from_bytes(data[:2], "little")
        self._buf += data
        if len(self._buf) < self._need:
            return
        frame, self._buf = self._buf, b""
        if Sign.frozen:
            return
        if frame[:4] == bytes([8, 0, 1, 0x80]):                    # device_info
            self.notify(None, bytearray.fromhex("0a000180802df4515801"))
        elif frame[2:4] == b"\x02\x00":                            # send_png
            self.notify(None, bytearray.fromhex("0500020003"))
        else:                                                      # orientation, brightness...
            self.notify(None, bytearray.fromhex("05000680") + b"\x01")

    async def disconnect(self):
        was, self.is_connected = self.is_connected, False
        if was and self.cb:
            self.cb(self)


class FakeScanner:
    scans = 0

    @staticmethod
    async def find_device_by_filter(match, timeout=10.0):
        FakeScanner.scans += 1
        await asyncio.sleep(0.001)
        if not Sign.advertising:
            return None
        dev = types.SimpleNamespace(address=ADDR, name="LED_BLE_ddeeff00")
        return dev if match(dev, types.SimpleNamespace(local_name=dev.name)) else None


@pytest.fixture
def sign(monkeypatch):
    Sign.frozen, Sign.advertising, Sign.os_connected = False, True, False
    FakeBleak.instances, FakeScanner.scans = [], 0
    monkeypatch.setattr(BS, "BleakClient", FakeBleak)
    monkeypatch.setattr(BS, "BleakScanner", FakeScanner)
    s = BS.SignClient(display={"id": "sign", "address": ADDR, "width": 64, "height": 64,
                               "name": "LED_BLE_ddeeff00"}, rotate_180=False)
    s.ack_timeout = 0.08
    s.retry_min_s, s.backoff_max_s = 0.02, 0.3
    s.retry_long_min_s = s.retry_long_max_s = 0.05
    s.stuck_timeout_s = 2.0
    s.min_frame_gap_s = 0.0
    s.calls = {"probe": 0, "wait": 0, "radio": 0}

    async def probe(addr):
        s.calls["probe"] += 1
        return "connected" if Sign.os_connected else "disconnected"

    async def wait_drop(addr, timeout=10.0):
        s.calls["wait"] += 1
        return not Sign.os_connected

    async def radio():
        s.calls["radio"] += 1
        Sign.os_connected = False                 # the reset really drops Windows' link
        Sign.advertising = True
        return {"ok": True, "detail": "fake"}
    s._os_probe, s._os_wait_drop, s._radio_toggle = probe, wait_drop, radio
    return s


async def until(pred, timeout=5.0):
    end = time.monotonic() + timeout
    while not pred():
        if time.monotonic() > end:
            raise AssertionError("condition not reached")
        await asyncio.sleep(0.005)


IMG = Image.new("RGB", (64, 64), (0, 40, 80))


def test_stall_is_detected_and_only_the_keeper_reconnects(sign):
    async def run():
        await sign.connect()
        sign.start_supervisor()
        await until(lambda: sign.link_state == "connected" and sign.link_ready)
        for _ in range(5):
            await sign.send_image(IMG)
        assert sign.frames_on_link >= 5 and sign.stalls == 0
        assert sign.link_info()["ack_ms_p50"] is not None
        n_clients = len(FakeBleak.instances)
        Sign.frozen = True                               # the sign stops answering
        with pytest.raises(Exception):
            await sign.send_image(IMG)
        assert sign.stalls == 1
        st = sign.link_info()["last_stall"]
        assert st["what"] == "send_image" and st["frames_on_link"] >= 5
        assert sign.link_problem == "no_reply"
        # the failed send did NOT reconnect by itself (single owner): no new client yet
        assert len(FakeBleak.instances) == n_clients
        # a caller while the link is down fails fast instead of connecting
        sign.link_wait_s = 0.05
        with pytest.raises(BS.LinkDown):
            await sign.send_image(IMG)
        await sign.stop_supervisor()
    asyncio.run(run())


def test_frozen_sign_backoff_escalates_and_deep_resets(sign):
    async def run():
        await sign.connect()
        sign.start_supervisor()
        await until(lambda: sign.link_ready)
        Sign.frozen = True
        sign.abort_link("test: sign froze")
        await until(lambda: sign.fail_streak >= 4, timeout=10)
        assert sign.deep_resets >= 1 and sign.calls["wait"] >= 1      # OS teardown verified
        assert sign.calls["radio"] == 0                                 # default: never auto
        assert "power-cycle" in (sign.hint() or "")
        delays = [sign.backoff_delay(n) for n in (1, 2, 3, 4)]
        assert delays[0] < delays[2] <= sign.backoff_max_s * 1.2
        # far fewer connects than the old fixed 2-10 s loop for the same streak
        assert len(FakeBleak.instances) <= sign.fail_streak + 3
        Sign.frozen = False                                             # power-cycled
        await until(lambda: sign.link_ready and sign.connected, timeout=10)
        await sign.send_image(IMG)
        assert sign.fail_streak == 0 and sign.hint() is None
        await sign.stop_supervisor()
    asyncio.run(run())


def test_orphaned_windows_link_is_named_and_auto_radio_reset_recovers(sign):
    async def run():
        await sign.connect()
        sign.start_supervisor()
        await until(lambda: sign.link_ready)
        sign.radio_reset_mode = "auto"
        sign.radio_reset_after = 2
        # Nov 10 16:26 on: the sign no longer advertises and Windows still says Connected
        Sign.advertising, Sign.os_connected = False, True
        sign.abort_link("test: link lost")
        await until(lambda: sign.calls["radio"] >= 1, timeout=10)
        assert sign.last_radio_reset["ok"] and "auto" in sign.last_radio_reset["reason"]
        await until(lambda: sign.link_ready and sign.connected, timeout=10)
        assert sign.radio_resets == 1 and not sign.os_held
        await sign.stop_supervisor()
    asyncio.run(run())


def test_orphaned_link_without_auto_reset_shows_the_windows_hint(sign):
    async def run():
        await sign.connect()
        sign.start_supervisor()
        await until(lambda: sign.link_ready)
        Sign.advertising, Sign.os_connected = False, True
        sign.abort_link("test: link lost")
        await until(lambda: sign.fail_streak >= 3, timeout=10)
        info = sign.link_info()
        assert info["problem"] == "os_held" and info["os_held"]
        assert "Windows is still holding" in info["hint"]
        assert sign.calls["radio"] == 0
        r = await sign.reset_radio("user pressed Reset Bluetooth")        # the UI button
        assert r["ok"] and sign.calls["radio"] == 1
        await until(lambda: sign.link_ready and sign.connected, timeout=10)
        await sign.stop_supervisor()
    asyncio.run(run())


def test_radio_reset_is_rate_limited(sign):
    async def run():
        sign.radio_reset_mode, sign.radio_reset_after = "auto", 1
        sign.fail_streak, sign.link_problem = 5, "os_held"
        Sign.os_connected = True
        await sign._deep_reset()
        Sign.os_connected = True                     # still held again later
        await sign._deep_reset()
        assert sign.calls["radio"] == 1              # second one within 30 min: skipped
    asyncio.run(run())


def test_pacing_leaves_a_gap_after_each_ack(sign):
    async def run():
        sign.min_frame_gap_s = 0.15
        await sign.connect()
        c = sign._client
        c.writes.clear()
        for _ in range(3):
            await sign.send_image(IMG)
        starts = [t for t, d in c.writes if d[2:4] == b"\x02\x00" and len(d) > 4]
        assert len(starts) == 3
        gaps = [b - a for a, b in zip(starts, starts[1:])]
        assert all(g >= 0.14 for g in gaps), gaps
    asyncio.run(run())


def test_slow_acks_widen_the_gap(sign):
    sign.min_frame_gap_s = 0.0
    sign.ack_ms.extend([200.0] * 20 + [1500.0])
    sign._last_ack_t = time.monotonic()

    async def run():
        t0 = time.monotonic()
        await sign._pace()
        return time.monotonic() - t0
    assert asyncio.run(run()) >= 1.4


def test_scheduled_refresh_is_off_by_default_and_works_when_set(sign):
    async def run():
        await sign.connect()
        sign.start_supervisor()
        await until(lambda: sign.link_ready)
        for _ in range(3):
            await sign.send_image(IMG)
        await asyncio.sleep(0.05)
        assert sign.link_refreshes == 0
        sign.refresh_after_frames = 3
        n = len(FakeBleak.instances)
        sign._wake()
        await until(lambda: sign.link_refreshes == 1 and len(FakeBleak.instances) > n)
        await until(lambda: sign.link_ready and sign.connected)
        assert sign.fail_streak == 0
        await sign.stop_supervisor()
    asyncio.run(run())


def test_settings_drive_the_new_knobs(sign, monkeypatch):
    sign.follow_settings = True
    monkeypatch.setattr(sign, "_settings", lambda: {
        "ble_radio_reset": "auto", "ble_min_frame_gap_s": 0.5, "ble_refresh_after_frames": 9000})
    sign._reload_cfg()
    assert (sign.radio_reset_mode, sign.min_frame_gap_s, sign.refresh_after_frames) == \
        ("auto", 0.5, 9000)
    monkeypatch.setattr(sign, "_settings", lambda: {"ble_radio_reset": "bogus"})
    sign._reload_cfg()
    assert sign.radio_reset_mode == "off" and sign.min_frame_gap_s == 0.25


def test_ble_os_helpers_are_safe_off_windows(monkeypatch):
    monkeypatch.setattr(OS.sys, "platform", "linux")
    assert asyncio.run(OS.os_link_status(ADDR)) is None
    assert asyncio.run(OS.wait_os_disconnected(ADDR, 0.1)) is None
    assert asyncio.run(OS.toggle_radio(0))["ok"] is False


def test_loopwatch_logs_thread_stacks_when_the_loop_blocks(caplog):
    async def run():
        w = LoopWatch(stall_s=0.3, tick_s=0.05).start()
        await asyncio.sleep(0.1)
        time.sleep(0.8)                          # block the loop like a hung WinRT call
        await asyncio.sleep(0.2)
        w.stop()
        return w.stalls
    with caplog.at_level(logging.ERROR, logger="orcpixels.loopwatch"):
        assert asyncio.run(run()) == 1
    assert "event loop blocked" in caplog.text and "test_loopwatch" in caplog.text
