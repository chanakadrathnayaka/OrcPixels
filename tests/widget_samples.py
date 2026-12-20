"""Fixed inputs for the widget renderers, shared by the golden test and the generator
(`python -m tests.widget_samples --update`). Time is Sat 2026-12-19 19:42 and the calendar
"now" is that day at 12:00 Pacific, matching tests/test_clockface.py and tests/test_calendar.py."""
from __future__ import annotations

import datetime as dt
import hashlib
import itertools
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests/golden/widgets.json"
FIX = ROOT / "tests/fixtures"

NOW = dt.datetime(2026, 12, 19, 19, 42)
WX = {"temp_f": 52, "desc": "Mostly Cloudy", "night": True}
CAL_NOW = dt.datetime(2026, 12, 19, 20, 0, tzinfo=dt.timezone.utc).timestamp()
SIZES = {"small": (32, 32), "wide": (64, 32), "tall": (32, 64), "full": (64, 64)}


def _digest(img) -> str:
    return hashlib.sha256(img.tobytes()).hexdigest()[:16]


def _items(*texts, done=()):
    return [{"id": str(i), "text": t, "done": i in done} for i, t in enumerate(texts)]


def clock_cfgs():
    from orcpixels import clockface as CF
    out = {}
    for kind, layouts in CF.LAYOUTS.items():
        for layout, shape in itertools.product(layouts, ("plain", "square", "rounded", "circle")):
            if kind == "digital" and shape == "circle":
                continue
            out[f"{kind}-{layout}-{shape}"] = CF.FaceConfig(kind=kind, layout=layout, shape=shape)
    out["digital-12h-weather-dusk"] = CF.FaceConfig(format_24=False, weather=True, background="dusk")
    out["analog-quarters-night"] = CF.FaceConfig(kind="analog", marks="quarters", background="night",
                                                 weather=True)
    out["digital-nodate-grid"] = CF.FaceConfig(show_date=False, background="grid")
    out["digital-rain-gradient"] = CF.FaceConfig(background="rain", color="#102030", accent="#A0B0C0")
    return out


def todo_lists():
    return {
        "empty": [],
        "three": _items("buy milk", "call mum", "post letter", done=(1,)),
        "seven": _items("a", "b", "c", "d", "e", "f", "g", done=(2,)),
        "long": _items("write the quarterly report", "x" * 40, "fix the 3x5 font bug", "tidy", "plan trip",
                       "ring bank", done=(0,)),
    }


def weather_readings():
    from orcpixels import weather as W
    return {c: {"temp_c": -12 if i % 2 else 4, "feels_c": -17 if i % 2 else 1, "condition": c,
                "name": "West Vancouver" if i % 3 else "Calgary"} for i, c in enumerate(W.CONDITIONS)}


def calendar_inputs():
    from orcpixels import calendar_screen as C
    ev = lambda n: C.build_reading((FIX / "calendar" / n).read_text(encoding="utf-8"), CAL_NOW)["events"]
    six_row = dt.datetime(2026, 8, 20, 20, 0, tzinfo=dt.timezone.utc).timestamp()   # Aug 2026 spans six rows
    return {"private": (ev("google_private.ics"), CAL_NOW), "holidays": (ev("google_holidays_canada.ics"), CAL_NOW),
            "empty": ([], CAL_NOW), "empty-six-rows": ([], six_row)}


def renders(size_name: str | None) -> dict:
    """Every sample picture; size_name None calls each renderer exactly as before sizes existed."""
    from orcpixels import calendar_screen as C, clockface as CF, todo as T, weather as W
    kw = {} if size_name is None else {"size": SIZES[size_name]}
    out = {}
    for n, cfg in clock_cfgs().items():
        out[f"clock/{n}"] = CF.render(cfg, NOW, WX if cfg.weather else None, **kw)
    for n, items in todo_lists().items():
        out[f"todo/{n}"] = T.render(items, NOW, **kw)
    for n, r in weather_readings().items():
        for f in ((0, 5, 11) if size_name in (None, "full") else (0,)):
            out[f"weather/{n}/{f}"] = W.render(r, f, **kw)
    for n, (evs, now) in calendar_inputs().items():
        out[f"calendar/{n}"] = C.render(evs, now, **kw)
    return out


def digests(size_name: str | None) -> dict:
    return {k: _digest(v) for k, v in renders(size_name).items()}


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    import os
    os.environ["ORCPIXELS_TZ"] = "us-pacific"
    from orcpixels import place as PLACE
    from tests.conftest import SAMPLE
    PLACE.OVERRIDE = dict(SAMPLE)
    if "--update" in sys.argv:
        which = [a for a in sys.argv[1:] if a in SIZES or a == "full64"]
        ref = json.loads(GOLDEN.read_text()) if GOLDEN.exists() else {}
        for name in which:
            ref[name] = digests(None if name == "full64" else name)
        GOLDEN.write_text(json.dumps(ref, indent=1, sort_keys=True) + "\n")
        print({k: len(v) for k, v in ref.items()})
