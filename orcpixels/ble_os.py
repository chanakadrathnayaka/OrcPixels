"""OS-level Bluetooth helpers (Windows WinRT), best effort.

Why this exists (2026-11-10 investigation, fix/ble-stability): after the 64x64 sign stopped
acknowledging frames, OrcPixels "disconnected" and reconnected ~1,600 times, yet Windows
still reported the sign as Connected (BluetoothLEDevice.ConnectionStatus) while it no longer
advertised, so every rescan said "sign not found". A BleakClient.disconnect() on WinRT only
closes our GATT session; if any other reference (a leaked/abandoned client, a pending GATT
call, another app) keeps the device open, Windows keeps the radio link up and the sign never
sees a disconnect. Only a PC reboot or a sign power cycle broke that link.

Everything here is read-only except toggle_radio(), which turns the PC's Bluetooth radio
off and on again (drops every Bluetooth device for a few seconds). OrcPixels only calls it
when the user presses "Reset Bluetooth" or opted in with settings ble_radio_reset = "auto".
All functions return None / {"ok": False, ...} instead of raising when WinRT is missing
(Linux/macOS, tests).
"""
from __future__ import annotations

import asyncio
import logging
import sys
import time

log = logging.getLogger("orcpixels.ble")


def _addr_int(address: str) -> int:
    return int((address or "").replace(":", "").replace("-", ""), 16)


async def os_link_status(address: str | None) -> str | None:
    """'connected' | 'disconnected' as Windows sees the radio link to `address`, or None
    when it can't be told (not Windows, no WinRT, no address, lookup failed). Read-only:
    opening a BluetoothLEDevice by address does not connect."""
    if not address or sys.platform != "win32":
        return None
    try:
        from winrt.windows.devices.bluetooth import (BluetoothConnectionStatus,
                                                     BluetoothLEDevice)
    except Exception:  # noqa: BLE001
        return None
    dev = None
    try:
        dev = await asyncio.wait_for(
            BluetoothLEDevice.from_bluetooth_address_async(_addr_int(address)), 5.0)
        if dev is None:
            return "disconnected"
        return "connected" if dev.connection_status == BluetoothConnectionStatus.CONNECTED \
            else "disconnected"
    except Exception as e:  # noqa: BLE001
        log.debug("os link status for %s failed: %s", address, e)
        return None
    finally:
        if dev is not None:
            try:
                dev.close()
            except Exception:  # noqa: BLE001
                pass


async def wait_os_disconnected(address: str | None, timeout: float = 10.0,
                               poll_s: float = 0.5) -> bool | None:
    """Wait until Windows has really dropped the link. True = dropped, False = still
    connected after `timeout` (an orphaned link), None = unknown (no WinRT)."""
    end = time.monotonic() + timeout
    st = await os_link_status(address)
    if st is None:
        return None
    while st == "connected" and time.monotonic() < end:
        await asyncio.sleep(poll_s)
        st = await os_link_status(address)
        if st is None:
            return None
    return st != "connected"


async def toggle_radio(off_s: float = 4.0) -> dict:
    """Turn the PC's Bluetooth radio off, wait off_s, turn it back on (WinRT Radio API).
    This forcibly drops every Bluetooth link of the PC, including one Windows keeps open
    for a process that leaked it. Returns {"ok": bool, "detail": str}."""
    if sys.platform != "win32":
        return {"ok": False, "detail": "not Windows"}
    try:
        from winrt.windows.devices.radios import (Radio, RadioAccessStatus, RadioKind,
                                                  RadioState)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "detail": f"WinRT Radio API unavailable: {e}"}
    try:
        access = await Radio.request_access_async()
        if access != RadioAccessStatus.ALLOWED:
            return {"ok": False, "detail": f"radio access denied ({access})"}
        radios = await Radio.get_radios_async()
        bt = next((r for r in radios if r.kind == RadioKind.BLUETOOTH), None)
        if bt is None:
            return {"ok": False, "detail": "no Bluetooth radio found"}
        log.warning("resetting the PC's Bluetooth radio (off %.0f s, then on)", off_s)
        st = await bt.set_state_async(RadioState.OFF)
        await asyncio.sleep(off_s)
        st2 = await bt.set_state_async(RadioState.ON)
        await asyncio.sleep(1.0)
        ok = bt.state == RadioState.ON
        detail = f"off -> {st}, on -> {st2}, now {'on' if ok else bt.state}"
        (log.info if ok else log.warning)("Bluetooth radio reset: %s", detail)
        return {"ok": ok, "detail": detail}
    except Exception as e:  # noqa: BLE001
        log.warning("Bluetooth radio reset failed: %s: %s", type(e).__name__, e)
        return {"ok": False, "detail": f"{type(e).__name__}: {e}"}
