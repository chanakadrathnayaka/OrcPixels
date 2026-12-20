"""The hour-and-weather shading of the outdoor design card (outdoor_card.js).

One rule tints every scene colour: towards blue at night, peach at dusk and dawn, grey when
overcast. Lamps and windows skip it so they glow. The outdoor scenes call `shade` for each
colour they draw.
"""
from __future__ import annotations

from dataclasses import dataclass

from .canvas import mix
from .sky import is_night

OVERCAST = {"sun": 0, "partly": 0.12, "cloud": 0.4, "rain": 0.55, "snow": 0.45, "fog": 0.62, "storm": 0.7}


@dataclass(frozen=True)
class Env:
    dk: float        # 0 in full daylight, 1 in the dark
    warm: float      # 0..1 around sunrise and sunset in fair weather
    over: float      # how overcast the weather is
    snow: bool
    wet: bool
    fog: bool
    night: bool
    lamps: bool      # lamps and windows are lit


def env(h: float, wx: str) -> Env:
    dk = 1.0 if h < 5.5 or h > 20.2 else 1 - (h - 5.5) / 2.5 if h < 8 else (h - 17) / 3.2 if h > 17 else 0.0
    warm = max(0.0, 1 - abs(h - 7.4) / 1.4) + max(0.0, 1 - abs(h - 17.9) / 1.4)
    if wx not in ("sun", "partly"):
        warm *= 0.3
    return Env(dk, warm, OVERCAST.get(wx, 0), wx == "snow", wx in ("rain", "storm"), wx == "fog",
               is_night(h), dk > 0.35 or wx in ("storm", "fog"))


def shade(c: str, e: Env) -> str:
    c = mix(c, "#1c2346", e.dk * 0.68)
    if e.warm:
        c = mix(c, "#ff9a6a", e.warm * 0.17 * (1 - e.dk))
    if e.over:
        c = mix(c, "#7c8494", e.over * 0.3 * (1 - e.dk * 0.6))
    return c
