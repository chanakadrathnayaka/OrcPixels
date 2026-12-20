"""Weather in front of a scene: rain, snow, fog, ported from the design cards.

Falling rain repeats after one loop when its fall per frame times the loop equals the height it
wraps at, so loops pass `loop` and the wrap height is split into whole steps. Snow closes its loop
another way (see `snow`).
"""
from __future__ import annotations

import math
from typing import Optional

from .canvas import Canvas, jsround, mix, rnd


def rain(c: Canvas, x0: int, y0: int, x1: int, y1: int, f: int, n: int, col: str, col2: str,
         loop: Optional[int] = None) -> None:
    """Drops that fall 2 px a frame (card), or, in a loop, a whole number of pixels so the wrap
    height `y1 - y0 + 4` is covered exactly in `loop` frames."""
    span = y1 - y0 + 4
    step = 2 if loop is None else span // loop
    if loop is not None and step * loop != span:
        raise ValueError(f"rain over {span} px cannot loop in {loop} frames")
    for i in range(n):
        x = x0 + math.floor(rnd(i + 11) * (x1 - x0 + 1))
        y = y0 + ((math.floor(rnd(i + 41) * span) + f * step) % span) - 2
        c.p(x, y, col2)
        c.p(x, y + 1, col)


def snow(c: Canvas, x0: int, y0: int, x1: int, y1: int, f: int, n: int, col: str,
         loop: Optional[int] = None) -> None:
    """Flakes that fall half a pixel a frame (card). In a loop each falls one pixel a frame and,
    once per loop at a frame of its own, reappears `loop` pixels higher, so every flake is back
    where it started at frame `loop` (a seamless loop, with snow that drifts rather than streaks
    like the rain), swaying once round."""
    span = y1 - y0 + 2
    for i in range(n):
        if loop is None:
            drop = math.floor(f / 2)
        else:
            g = f % loop
            drop = g if g <= i % loop else g - loop
        y = y0 + ((math.floor(rnd(i + 5) * span) + drop) % span)
        phase = (f + i * 7) / 6 if loop is None else i * 7 / 6 + 2 * math.pi * f / loop
        x = x0 + math.floor(rnd(i + 23) * (x1 - x0 + 1)) + jsround(math.sin(phase))
        if x0 <= x <= x1:
            c.p(x, y, col)


def fog(c: Canvas, box: tuple[int, int, int, int], f: int, loop: int, dark: float = 0.0) -> None:
    """Mist over the box: soft bands that thin towards the top and drift once round per loop.

    The card's fog is per-pixel noise that never repeats and costs several times the Bluetooth
    budget, so this is a few overlapping sine bands quantised to four strengths.
    """
    x0, y0, x1, y1 = box
    fc = mix("#cfd3d8", "#3e445e", dark * 0.85)
    turn = 2 * math.pi * f / loop
    height = max(1, y1 - y0)
    for y in range(y0, y1 + 1):
        base = 0.2 + 0.4 * ((y - y0) / height)
        for x in range(x0, x1 + 1):
            a = base + 0.16 * math.sin(x / 8 + turn + y * 0.55) + 0.08 * math.sin(x / 3.3 - turn + y)
            a = round(max(0.0, min(0.85, a)) * 4) / 4
            if a:
                c.p(x, y, mix(c.g(x, y), fc, a))
