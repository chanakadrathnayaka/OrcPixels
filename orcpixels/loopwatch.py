"""Event-loop stall watchdog (diagnostics only).

2026-11-08 01:53:04 the OrcPixels log simply stopped for 36 h (no keeper retries, no HTTP
lines) right after a BLE link was abandoned, i.e. the asyncio loop thread was blocked,
most likely inside a synchronous WinRT/bleak call. Nothing recorded where. This thread
notices a loop that hasn't ticked for `stall_s` and logs every thread's stack once per
stall, so the next hang names its culprit. It never touches the loop or the sign.
"""
from __future__ import annotations

import asyncio
import logging
import sys
import threading
import time
import traceback

log = logging.getLogger("orcpixels.loopwatch")


class LoopWatch:
    def __init__(self, stall_s: float = 60.0, tick_s: float = 2.0):
        self.stall_s, self.tick_s = stall_s, tick_s
        self.last_tick = time.monotonic()
        self.stalls = 0
        self._stop = threading.Event()
        self._task: asyncio.Task | None = None
        self._thread: threading.Thread | None = None

    async def _ticker(self):
        while True:
            self.last_tick = time.monotonic()
            await asyncio.sleep(self.tick_s)

    def _watch(self, loop_thread_id: int):
        reported = False
        while not self._stop.wait(self.tick_s):
            age = time.monotonic() - self.last_tick
            if age < self.stall_s:
                if reported:
                    log.warning("event loop running again after a %.0f s stall", age)
                reported = False
                continue
            if reported:
                continue
            reported = True
            self.stalls += 1
            frames = sys._current_frames()
            parts = []
            for tid, fr in frames.items():
                tag = " (event loop)" if tid == loop_thread_id else ""
                parts.append(f"--- thread {tid}{tag}\n" + "".join(traceback.format_stack(fr)))
            log.error("event loop blocked for %.0f s; thread stacks:\n%s", age, "\n".join(parts))

    def start(self):
        loop = asyncio.get_running_loop()
        self.last_tick = time.monotonic()
        self._task = loop.create_task(self._ticker())
        self._thread = threading.Thread(target=self._watch, args=(threading.get_ident(),),
                                        name="orcpixels-loopwatch", daemon=True)
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        if self._task:
            self._task.cancel()
