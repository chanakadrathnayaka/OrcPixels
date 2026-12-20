"""Weather in front of a scene: rain, snow, fog, ported from the design cards.

Falling rain and snow repeat after one loop when their fall per frame times the loop equals the
height they wrap at, so loops pass `loop` and the wrap height is split into whole steps.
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
    """Flakes that fall half a pixel a frame (card), or, in a loop, a whole number of pixels per
    frame covering the wrap height `y1 - y0 + 2` in `loop` frames, swaying once round."""
    span = y1 - y0 + 2
    if loop is not None and span % loop:
        raise ValueError(f"snow over {span} px cannot loop in {loop} frames")
    for i in range(n):
        drop = math.floor(f / 2) if loop is None else f * (span // loop)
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
