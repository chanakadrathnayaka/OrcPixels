"""The registry of looks."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional

from PIL import Image

from . import catclock, dayarc, glass, hearth, moonpage, nook, outdoor, terrarium
from .canvas import Canvas
from .scene import Scene

CLASSIC = "classic"


@dataclass(frozen=True)
class Look:
    id: str
    name: str
    screen: str                      # "weather", "clock" or "calendar"
    palette: tuple[str, ...]
    frames: int                      # 1 for a still; a clock look with more is sent as a loop each minute
    frame_ms: int | tuple[int, ...]  # one time for every frame, or a time for each
    draw: Callable[[Canvas, Scene, int], None]


LOOKS: dict[str, Look] = {lk.id: lk for lk in (
    Look("glass", "Glass forecast", "weather", glass.PALETTE, glass.LOOP, glass.FRAME_MS, glass.draw),
    Look("nook", "Window nook", "weather", nook.PALETTE, nook.LOOP, nook.FRAME_MS, nook.draw),
    Look("jar", "Terrarium", "weather", terrarium.PALETTE, terrarium.LOOP, terrarium.FRAME_MS, terrarium.draw),
    Look("cat", "Nap cat clock", "clock", catclock.PALETTE, catclock.LOOP, catclock.FRAME_MS, catclock.draw),
    Look("hearth", "Hearth", "clock", hearth.PALETTE, hearth.LOOP, hearth.FRAME_MS, hearth.draw),
    Look("arc", "Day arc", "clock", dayarc.PALETTE, dayarc.LOOP, dayarc.FRAME_MS, dayarc.draw),
    Look("moon", "Moon page", "calendar", moonpage.PALETTE, 1, 1000, moonpage.draw),
    *(Look(i, outdoor.NAMES[i], "weather", outdoor.PALETTES[i], outdoor.FRAMES[i], outdoor.FRAME_MS, outdoor.DRAW[i])
      for i in outdoor.FRAMES),
)}


def get(look_id: str, screen: str) -> Optional[Look]:
    """The look with this id for this screen, None for classic and for an id that is not one."""
    lk = LOOKS.get(look_id)
    return lk if lk is not None and lk.screen == screen else None


def ids(screen: str) -> list[str]:
    return [CLASSIC] + [k for k, v in LOOKS.items() if v.screen == screen]


def listing(screen: str) -> list[dict]:
    """[{id, name}] for a picker, classic first."""
    return [{"id": CLASSIC, "name": "Classic"}] + [
        {"id": v.id, "name": v.name} for v in LOOKS.values() if v.screen == screen]


def render_scene(look: Look, scene: Scene, frame: int = 0) -> Image.Image:
    """One frame of a look. The frame is not wrapped here, so the loop test can draw frame
    `frames` and compare it with frame 0; callers that take a frame from outside wrap it
    (`frame % look.frames`)."""
    c = Canvas()
    look.draw(c, scene, frame)
    return c.image()
