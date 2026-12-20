"""Looks: 64x64 designs the weather screen and the clock face can draw instead of their classic
drawing. They are ported from the design card scripts in tests/fixtures/looks/ (cozy_card.js, outdoor_card.js); no stored
pictures or animations.

A look is registered once (registry.py) with its id, name, screen, palette, frame count, frame
time and draw function. "classic" is not a look here: it is the screens' own original drawing and
stays the default.
"""
from .registry import CLASSIC, LOOKS, Look, get, ids, listing, render_scene  # noqa: F401
