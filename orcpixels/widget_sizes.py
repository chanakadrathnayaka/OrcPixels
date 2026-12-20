"""The four widget sizes a scene is built from. Widgets draw at 32x32, 64x32, 32x64 and 64x64;
64x64 is the original full-size picture and its pixels never change with these sizes."""
from __future__ import annotations

SIZES = {"small": (32, 32), "wide": (64, 32), "tall": (32, 64), "full": (64, 64)}
FULL = SIZES["full"]


def normalise(size) -> tuple[int, int]:
    """(w, h) for a size name or pair; anything but one of the four sizes is refused."""
    if isinstance(size, str):
        if size not in SIZES:
            raise ValueError(f"unknown widget size {size!r}; use one of {', '.join(SIZES)}")
        return SIZES[size]
    t = (int(size[0]), int(size[1]))
    if t not in SIZES.values():
        raise ValueError(f"widgets are drawn at 32x32, 64x32, 32x64 or 64x64, not {t[0]}x{t[1]}")
    return t
