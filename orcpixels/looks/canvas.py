"""A 64x64 drawing surface ported from the design card scripts in tests/fixtures/looks/.

The cards draw with a handful of primitives (clipped pixel writes, colour mixes, 4x4 Bayer
dithered gradients, rectangles and discs) and a 3x5 font. They are ported one for one, down
to the rounding, because the looks are checked against pictures rendered by the cards' own
JavaScript: a half-pixel difference in a disc would show up as a failing comparison.
"""
from __future__ import annotations

import math
from functools import lru_cache
from typing import Callable, Optional

from PIL import Image

W = H = 64
RGB = tuple[int, int, int]

BAYER = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))


def jsround(v: float) -> int:
    """JavaScript's Math.round: halves go up (Python's round() sends them to even)."""
    return math.floor(v + 0.5)


@lru_cache(maxsize=None)
def hx(c: str) -> RGB:
    return int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)


def th(r) -> str:
    return "#" + "".join(f"{max(0, min(255, jsround(v))):02x}" for v in r)


def mix(a: str, b: str, t: float) -> str:
    x, y = hx(a), hx(b)
    return th([x[i] + (y[i] - x[i]) * t for i in range(3)])


def dz(x: int, y: int, t: float) -> bool:
    """Ordered dither: true where the 4x4 Bayer threshold at (x, y) lies below t."""
    return t > (BAYER[y & 3][x & 3] + 0.5) / 16


def rnd(n: int) -> float:
    """The cards' deterministic scatter: the same stars and drops on every redraw."""
    s = n * 9301 + 49297
    s = (s * 233280 + 12345) % 2147483647
    return (s % 10000) / 10000


# 3x5 glyphs, row by row. Letters and digits are 3 wide, ":" and "." 1 wide, " " and the degree sign 2.
GLYPHS = {
    "0": "111101101101111", "1": "010110010010111", "2": "111001111100111", "3": "111001011001111",
    "4": "101101111001001", "5": "111100111001111", "6": "111100111101111", "7": "111001010010010",
    "8": "111101111101111", "9": "111101111001111",
    "A": "010101111101101", "B": "110101110101110", "C": "011100100100011", "D": "110101101101110",
    "E": "111100110100111", "F": "111100110100100", "G": "011100101101011", "H": "101101111101101",
    "I": "111010010010111", "J": "001001001101010", "K": "101101110101101", "L": "100100100100111",
    "M": "101111111101101", "N": "110101101101101", "O": "010101101101010", "P": "110101110100100",
    "Q": "010101101110011", "R": "110101110101101", "S": "011100010001110", "T": "111010010010010",
    "U": "101101101101111", "V": "101101101101010", "W": "101101111111101", "X": "101101010101101",
    "Y": "101101010010010", "Z": "111001010100111", "-": "000000111000000", "%": "101001010100101",
    "/": "001001010100100",
}
DARK_COLON = "\u2008"        # an unlit colon: as wide as ":", where " " would push the digits apart
NARROW = {":": "01010", ".": "00001", " ": "00000", DARK_COLON: "00000"}
TWO = {"\u00b0": "1111000000"}     # the degree sign is a 2x2 ring-less block, two pixels wide


def text_w(s: str, sc: int = 1) -> int:
    """Width in pixels: each glyph plus a one-cell gap, less the last gap."""
    total = 0
    for ch in s:
        gw = (2 if ch == " " else 1) if ch in NARROW else 2 if ch in TWO else 3
        total += gw * sc + sc
    return total - sc


def glyph_cells(s: str, x: int, y: int, sc: int):
    """Yield (x, y, size) for every lit cell of `s`; unknown characters advance 4 cells."""
    for ch in s:
        g, gw = GLYPHS.get(ch), 3
        if ch in NARROW:
            g, gw = NARROW[ch], 1
            if ch == " ":
                x += 3 * sc
                continue
        if ch in TWO:
            g, gw = TWO[ch], 2
        if not g:
            x += 4 * sc
            continue
        for r in range(5):
            for c in range(gw):
                if g[r * gw + c] == "1":
                    yield x + c * sc, y + r * sc, sc
        x += gw * sc + sc


class Canvas:
    """Colours are '#rrggbb' strings, as in the cards, so mixes round exactly as theirs do."""

    def __init__(self) -> None:
        self.buf: list[Optional[str]] = [None] * (W * H)
        self.clip: Optional[tuple[int, int, int, int]] = None
        self.text_off_canvas = 0          # glyph pixels a text() call tried to place outside 64x64

    # ---- pixels
    def p(self, x: float, y: float, c: str) -> None:
        x, y = jsround(x), jsround(y)
        if x < 0 or y < 0 or x >= W or y >= H:
            return
        k = self.clip
        if k and (x < k[0] or y < k[1] or x > k[2] or y > k[3]):
            return
        self.buf[y * W + x] = c

    def g(self, x: float, y: float) -> str:
        xi = max(0, min(63, jsround(x)))
        yi = max(0, min(63, jsround(y)))
        return self.buf[yi * W + xi] or "#000000"

    def rect(self, x: int, y: int, w: int, h: int, c: str) -> None:
        for j in range(y, y + h):
            for i in range(x, x + w):
                self.p(i, j, c)

    def disc(self, cx: float, cy: float, r: float, c: str) -> None:
        j = math.floor(cy - r)
        while j <= cy + r:
            i = math.floor(cx - r)
            while i <= cx + r:
                if (i - cx) ** 2 + (j - cy) ** 2 <= r * r + r * 0.6:
                    self.p(i, j, c)
                i += 1
            j += 1

    def vgrad(self, y0: int, y1: int, stops: list[str], x0: int = 0, x1: int = 63) -> None:
        """Top-to-bottom gradient through `stops`, dithered between neighbours."""
        for y in range(y0, y1 + 1):
            u = (y - y0) / max(1, y1 - y0) * (len(stops) - 1)
            i = min(len(stops) - 2, math.floor(u))
            f = u - i
            for x in range(x0, x1 + 1):
                self.p(x, y, stops[i + 1] if dz(x, y, f) else stops[i])

    # ---- text
    def text(self, s: str, x: int, y: int, c: str, sc: int = 1, shadow: Optional[str] = None) -> None:
        self._count_off(s, x, y, sc, shadow)
        if shadow:
            for a, b, s2 in glyph_cells(s, x + 1, y + 1, sc):
                self.rect(a, b, s2, s2, shadow)
        for a, b, s2 in glyph_cells(s, x, y, sc):
            self.rect(a, b, s2, s2, c)

    def soft(self, s: str, x: int, y: int, sc: int, c: str, shadow: Optional[str] = None) -> None:
        """Chunky digits with their outer corners cut off one pixel."""
        m: dict[tuple[int, int], bool] = {}
        for a, b, s2 in glyph_cells(s, x, y, sc):
            for j in range(s2):
                for i in range(s2):
                    m[(a + i, b + j)] = True
        self._count_off(s, x, y, sc, shadow)

        def on(i: int, j: int) -> bool:
            return (i, j) in m

        pts = []
        for (i, j) in m:
            cut = ((not on(i - 1, j) and not on(i, j - 1) and not on(i - 1, j - 1))
                   or (not on(i + 1, j) and not on(i, j - 1) and not on(i + 1, j - 1))
                   or (not on(i - 1, j) and not on(i, j + 1) and not on(i - 1, j + 1))
                   or (not on(i + 1, j) and not on(i, j + 1) and not on(i + 1, j + 1)))
            if not cut:
                pts.append((i, j))
        if shadow:
            for i, j in pts:
                self.p(i + 1, j + 1, shadow)
        for i, j in pts:
            self.p(i, j, c)

    def _count_off(self, s: str, x: int, y: int, sc: int, shadow: Optional[str]) -> None:
        d = 1 if shadow else 0
        for a, b, s2 in glyph_cells(s, x, y, sc):
            if a < 0 or b < 0 or a + s2 - 1 + d >= W or b + s2 - 1 + d >= H:
                self.text_off_canvas += 1

    # ---- output
    def image(self) -> Image.Image:
        img = Image.new("RGB", (W, H))
        img.putdata([hx(c) if c else (0, 0, 0) for c in self.buf])
        return img


def clipped(canvas: Canvas, box: tuple[int, int, int, int], fn: Callable[[], None]) -> None:
    """Run `fn` with drawing limited to box (x0, y0, x1, y1), restoring the old limit after."""
    old, canvas.clip = canvas.clip, box
    try:
        fn()
    finally:
        canvas.clip = old
