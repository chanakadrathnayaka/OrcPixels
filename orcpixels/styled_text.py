"""Text for a 64x64 panel in a chosen font, size, colour and motion.

The device's own text command only draws 16-px-high glyphs, so styled text is drawn here
and sent as an image (still) or a short GIF (moving). Six bitmap fonts, all drawn at the
pixel size they were designed for so glyphs stay crisp on an LED grid:
  classic  Unifont, 8x16 glyphs
  tiny     the 3x5 pixel font used by the live screens
  bold     Press Start 2P (8 px)       round  Pixelify Sans (16 px)
  retro    Silkscreen (8 px, capitals)  thin   Micro 5 (16 px)
Size n multiplies the font's own pixel grid by n, so glyphs stay whole pixels.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from . import tinyfont

PANEL = 64
MAX_SIZE = 9
MAX_FRAMES = 120
FONT_DIR = Path(__file__).parent / "fonts"

# font id -> label and, for TTF/OTF fonts, the file and the pixel size they are drawn at.
_FONT_DEFS: dict[str, dict] = {
    "classic": {"label": "Classic"},
    "tiny": {"label": "Tiny"},
    "bold": {"label": "Bold", "file": "PressStart2P-Regular.ttf", "px": 8},
    "round": {"label": "Round", "file": "PixelifySans.ttf", "px": 16},
    "retro": {"label": "Retro", "file": "Silkscreen-Regular.ttf", "px": 8},
    "thin": {"label": "Thin", "file": "Micro5-Regular.ttf", "px": 16},
}
DEFAULT_FONT = "classic"

# 16 swatches the UI offers; any #rrggbb is still accepted by the API.
COLOURS = ("#ffffff", "#ff3b30", "#ff9500", "#ffcc00", "#a6e22e", "#35d07f", "#00c7be", "#6ec8ff",
           "#0a84ff", "#5e5ce6", "#bf5af2", "#ff6b81", "#ff2d92", "#8e8e93", "#a2845e", "#000000")

MOTIONS: dict[str, str] = {"still": "Still", "scroll_left": "Scroll left", "scroll_up": "Scroll up",
                           "blink": "Blink", "fade": "Fade"}
# speed -> (pixels a scroll moves per frame, ms per scroll frame, ms per blink phase, ms per fade step)
SPEEDS: dict[str, tuple[int, int, int, int]] = {"slow": (1, 80, 800, 120),
                                                "medium": (2, 70, 500, 80),
                                                "fast": (3, 60, 250, 45)}
DEFAULT_SPEED = "medium"


def _classic_font():
    from .livedata_screens import _uni
    return _uni()


@lru_cache(maxsize=None)
def _ttf(font: str):
    d = _FONT_DEFS[font]
    f = ImageFont.truetype(str(FONT_DIR / d["file"]), d["px"])
    # Line box from the ink of tall and descending letters, so capitals-only faces are not
    # padded with the empty descender space of lowercase ones.
    top, _, _, bottom = f.getbbox("Hgjpqy", anchor="la")
    return f, top, bottom - top


def _measure(font: str, text: str, size: int) -> int:
    if font == "tiny":
        return tinyfont.text_width(text) * size
    if font == "classic":
        return int(_classic_font().getlength(text)) * size
    return int(_ttf(font)[0].getlength(text)) * size


def _line_height(font: str, size: int) -> int:
    if font == "tiny":
        return (tinyfont.GLYPH_H + 1) * size
    if font == "classic":
        return 16 * size
    return (_ttf(font)[2] + 1) * size


def _sizes(font: str) -> tuple[int, ...]:
    """Sizes where one line fits the panel's height and at least two wide letters fit across."""
    return tuple(n for n in range(1, MAX_SIZE + 1)
                 if _line_height(font, n) <= PANEL and _measure(font, "WW", n) <= PANEL)


FONTS: dict[str, dict] = {k: {"label": v["label"], "sizes": _sizes(k)} for k, v in _FONT_DEFS.items()}


def validate(font: str, size: int) -> None:
    if font not in FONTS:
        raise ValueError(f"font must be one of {', '.join(FONTS)}")
    if size not in FONTS[font]["sizes"]:
        raise ValueError(f"size for {font} must be one of {', '.join(map(str, FONTS[font]['sizes']))}")


def validate_motion(motion: str, speed: str) -> None:
    if motion not in MOTIONS:
        raise ValueError(f"motion must be one of {', '.join(MOTIONS)}")
    if speed not in SPEEDS:
        raise ValueError(f"speed must be one of {', '.join(SPEEDS)}")


def _wrap(font: str, size: int, text: str) -> list[str]:
    """Greedy word wrap to the panel width; a word wider than a line is split by character."""
    lines: list[str] = []
    cur = ""
    for word in text.split():
        cand = (cur + " " + word).strip()
        if _measure(font, cand, size) <= PANEL:
            cur = cand
            continue
        if cur:
            lines.append(cur)
            cur = ""
        while _measure(font, word, size) > PANEL:
            cut = len(word) - 1
            while cut > 1 and _measure(font, word[:cut], size) > PANEL:
                cut -= 1
            lines.append(word[:cut])
            word = word[cut:]
        cur = word
    if cur:
        lines.append(cur)
    return lines


def _mask(font: str, line: str, size: int) -> Image.Image:
    """The line as a hard-edged 0/255 mask, scaled by whole pixels."""
    if font == "tiny":
        mask = Image.new("L", (tinyfont.text_width(line) or 1, tinyfont.GLYPH_H), 0)
        tinyfont.draw_text(mask, 0, 0, line, 255)
    elif font == "classic":
        mask = Image.new("L", (int(_classic_font().getlength(line)) or 1, 16), 0)
        ImageDraw.Draw(mask).text((0, 0), line, fill=255, font=_classic_font())
    else:
        f, top, h = _ttf(font)
        mask = Image.new("L", (int(f.getlength(line)) or 1, h), 0)
        d = ImageDraw.Draw(mask)
        d.fontmode = "1"
        d.text((0, -top), line, fill=255, font=f, anchor="la")
    mask = mask.point(lambda v: 255 if v >= 128 else 0)
    if size > 1:
        mask = mask.resize((mask.width * size, mask.height * size), Image.NEAREST)
    return mask


def _block(lines: list[str], font: str, size: int, color, bg, width: int) -> Image.Image:
    """Lines centred in a canvas `width` wide and exactly tall enough for them."""
    lh = _line_height(font, size)
    img = Image.new("RGB", (width, lh * len(lines)), bg)
    y = 0
    for ln in lines:
        mask = _mask(font, ln, size)
        x = max(0, (width - mask.width) // 2)
        img.paste(Image.new("RGB", mask.size, color), (x, y), mask)
        y += lh
    return img


def render(text: str, color=(255, 255, 255), bg=(0, 0, 0), font: str = DEFAULT_FONT, size: int = 1) -> Image.Image:
    """A 64x64 frame with the text centred on the panel. Lines beyond what fits are cut."""
    validate(font, size)
    lh = _line_height(font, size)
    lines = _wrap(font, size, text)[: max(1, PANEL // lh)]
    img = Image.new("RGB", (PANEL, PANEL), bg)
    img.paste(_block(lines, font, size, color, bg, PANEL), (0, (PANEL - lh * len(lines)) // 2))
    return img


def _mix(a, b, t: float):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def render_frames(text: str, color=(255, 255, 255), bg=(0, 0, 0), font: str = DEFAULT_FONT, size: int = 1,
                  motion: str = "scroll_left", speed: str = DEFAULT_SPEED) -> tuple[list[Image.Image], list[int]]:
    """64x64 frames and per-frame durations (ms) for a looping motion. The last frame leads
    straight back into the first, so the GIF loops without a jump. Frames are capped at
    MAX_FRAMES by moving scrolls further per frame."""
    validate(font, size)
    validate_motion(motion, speed)
    step, scroll_ms, blink_ms, fade_ms = SPEEDS[speed]
    lh = _line_height(font, size)

    if motion == "still":
        return [render(text, color, bg, font, size)], [1000]

    if motion == "blink":
        on, off = render(text, color, bg, font, size), Image.new("RGB", (PANEL, PANEL), bg)
        return [on, off], [blink_ms, blink_ms]

    if motion == "fade":
        steps = 10
        levels = [i / steps for i in range(steps + 1)] + [i / steps for i in range(steps - 1, 0, -1)]
        frames = [render(text, _mix(bg, color, t), bg, font, size) for t in levels]
        durs = [fade_ms] * len(frames)
        durs[steps] = fade_ms * 6  # hold at full brightness
        return frames, durs

    if motion == "scroll_left":
        line = " ".join(text.split())
        mask_w = _mask(font, line, size).width
        strip = _block([line], font, size, color, bg, mask_w)
        total = PANEL + mask_w
        step = max(step, -(-total // MAX_FRAMES))
        y = (PANEL - lh) // 2
        frames = []
        for off in range(0, total, step):
            f = Image.new("RGB", (PANEL, PANEL), bg)
            f.paste(strip, (PANEL - off, y))
            frames.append(f)
        return frames, [scroll_ms] * len(frames)

    block = _block(_wrap(font, size, text), font, size, color, bg, PANEL)
    total = PANEL + block.height
    step = max(step, -(-total // MAX_FRAMES))
    frames = []
    for off in range(0, total, step):
        f = Image.new("RGB", (PANEL, PANEL), bg)
        f.paste(block, (0, PANEL - off))
        frames.append(f)
    return frames, [scroll_ms] * len(frames)
