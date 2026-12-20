"""Text for a 64x64 panel in a chosen font, size and colour.

The device's own text command only draws 16-px-high glyphs, so styled text is drawn here
and sent as an image. Two bitmap fonts, both crisp on an LED grid:
  classic  Unifont, 8x16 glyphs (CJK/emoji-free Latin), scale 1 or 2
  tiny     the 3x5 pixel font used by the live screens, scale 1 to 3
Size n multiplies the font's own pixel grid by n, so glyphs stay whole pixels.
"""
from __future__ import annotations

from PIL import Image, ImageDraw

from . import tinyfont

PANEL = 64

# font -> {size: (glyph height, line gap)}. Largest sizes keep at least 4 characters a line.
FONTS: dict[str, dict] = {
    "classic": {"label": "Classic", "sizes": (1, 2)},
    "tiny": {"label": "Tiny", "sizes": (1, 2, 3)},
}
DEFAULT_FONT = "classic"


def validate(font: str, size: int) -> None:
    if font not in FONTS:
        raise ValueError(f"font must be one of {', '.join(FONTS)}")
    if size not in FONTS[font]["sizes"]:
        raise ValueError(f"size for {font} must be one of {', '.join(map(str, FONTS[font]['sizes']))}")


def _classic_font():
    from .livedata_screens import _uni
    return _uni()


def _measure(font: str, text: str, size: int) -> int:
    if font == "tiny":
        return tinyfont.text_width(text) * size
    return int(_classic_font().getlength(text)) * size


def _line_height(font: str, size: int) -> int:
    return (tinyfont.GLYPH_H + 1) * size if font == "tiny" else 16 * size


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


def render(text: str, color=(255, 255, 255), bg=(0, 0, 0), font: str = DEFAULT_FONT, size: int = 1) -> Image.Image:
    """A 64x64 frame with the text centred on the panel. Lines beyond what fits are cut."""
    validate(font, size)
    img = Image.new("RGB", (PANEL, PANEL), bg)
    lh = _line_height(font, size)
    lines = _wrap(font, size, text)[: max(1, PANEL // lh)]
    y = (PANEL - lh * len(lines)) // 2
    for ln in lines:
        x = max(0, (PANEL - _measure(font, ln, size)) // 2)
        if font == "tiny":
            mask = Image.new("L", (tinyfont.text_width(ln) or 1, tinyfont.GLYPH_H), 0)
            tinyfont.draw_text(mask, 0, 0, ln, 255)
        else:
            w = int(_classic_font().getlength(ln)) or 1
            mask = Image.new("L", (w, 16), 0)
            ImageDraw.Draw(mask).text((0, 0), ln, fill=255, font=_classic_font())
        mask = mask.point(lambda v: 255 if v >= 128 else 0)
        if size > 1:
            mask = mask.resize((mask.width * size, mask.height * size), Image.NEAREST)
        img.paste(Image.new("RGB", mask.size, color), (x, y), mask)
        y += lh
    return img
