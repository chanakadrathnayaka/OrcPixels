"""To-do list kept on the PC and drawn on the 64x64 sign.

Items live in config/todos.json (per display, like playlists). The sign shows the split
layout: a small HH:MM clock on top and the first few open tasks below. The PC redraws the
frame whenever the list changes and at each minute boundary while the list is showing.

Routes: GET/POST /api/todos, PATCH/DELETE /api/todos/{id}, GET /api/todos/preview.png,
POST /api/todos/show.
"""
from __future__ import annotations

import asyncio
import datetime as _dt
import json
import logging
import uuid
from typing import Optional

from fastapi import HTTPException
from fastapi.responses import Response
from PIL import Image
from pydantic import BaseModel, Field

from . import displays as D
from .paths import CONFIG as _CFG
from . import tinyfont as TF
from .widget_sizes import FULL, normalise

log = logging.getLogger("orcpixels.todo")

TODOS = _CFG / "todos.json"
MAX_ITEMS = 50
MAX_TEXT = 40
SIZE = 64
VISIBLE = 5                 # tasks that fit under the clock
ROW_H = 10
LIST_TOP = 15
TEXT_X = 10
TEXT_CHARS = (SIZE - TEXT_X - 1) // TF.ADVANCE      # 13 glyphs of the 3x5 font

BG = (0, 0, 0)
CLOCK = (255, 255, 255)
RULE = (60, 60, 60)
OPEN = (255, 214, 64)
DONE = (80, 150, 90)
DONE_TEXT = (90, 90, 90)
MORE = (140, 140, 140)


def path():
    return D.scoped(TODOS)


def load() -> list[dict]:
    try:
        data = json.loads(path().read_text(encoding="utf-8"))
        items = data.get("items", []) if isinstance(data, dict) else []
    except (OSError, ValueError):
        return []
    return [i for i in items if isinstance(i, dict) and i.get("id") and isinstance(i.get("text"), str)]


def save(items: list[dict]) -> None:
    p = path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"items": items}, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)          # a crash mid-write must not lose the saved list


def clean(text: str) -> str:
    return " ".join(text.split())


def shown(items: list[dict]) -> list[dict]:
    """Open tasks in the order added, then done ones; what the sign draws first."""
    return [i for i in items if not i.get("done")] + [i for i in items if i.get("done")]


def _clock_strip(now: _dt.datetime) -> Image.Image:
    """HH:MM in the 3x5 font at double size (6x10 glyphs), centred."""
    txt = now.strftime("%H:%M")
    small = Image.new("RGB", (TF.text_width(txt), TF.GLYPH_H), BG)
    TF.draw_text(small, 0, 0, txt, CLOCK)
    return small.resize((small.width * 2, small.height * 2), Image.Resampling.NEAREST)


def _geometry(w: int, h: int) -> dict:
    """Where the header, rows and text sit at a size other than 64x64. A last row needs only its 5
    pixels, not a whole pitch, hence the remainder test."""
    if w == 64:
        top, row_h = LIST_TOP, 8
        return {"scale": 2, "rule_y": 12, "top": top, "row_h": row_h, "box_x": 2, "text_x": TEXT_X,
                "visible": (h - top) // row_h + (1 if (h - top) % row_h >= 5 else 0)}
    # 32 wide: the clock is unscaled and sits left so "+N" can take the right corner
    top, row_h = (10, 7) if h == 32 else (11, 8)
    return {"scale": 1, "rule_y": top - 3, "top": top, "row_h": row_h, "box_x": 1, "text_x": 8,
            "visible": (h - top) // row_h + (1 if (h - top) % row_h >= 5 else 0)}


def visible_rows(size=FULL) -> int:
    w, h = normalise(size)
    return VISIBLE if (w, h) == FULL else _geometry(w, h)["visible"]


def render(items: list[dict], now: Optional[_dt.datetime] = None, size=FULL) -> Image.Image:
    w, h = normalise(size)
    now = now or _dt.datetime.now()
    if (w, h) != FULL:
        return _render_sized(items, now, w, h)
    img = Image.new("RGB", (SIZE, SIZE), BG)
    strip = _clock_strip(now)
    img.paste(strip, ((SIZE - strip.width) // 2, 1))
    for x in range(2, SIZE - 2):
        img.putpixel((x, 12), RULE)
    px = img.load()
    rows = shown(items)
    for n, it in enumerate(rows[:VISIBLE]):
        y = LIST_TOP + n * ROW_H
        done = bool(it.get("done"))
        col = DONE if done else OPEN
        for k in range(5):                                  # 5x5 box
            for xy in ((2 + k, y), (2 + k, y + 4), (2, y + k), (6, y + k)):
                px[xy] = col
        if done:
            for xx in range(3, 6):                          # a filled box reads as ticked
                for yy in range(1, 4):
                    px[(xx, y + yy)] = col
        label = clean(it["text"])[:TEXT_CHARS]
        TF.draw_text(img, TEXT_X, y, label, DONE_TEXT if done else (235, 235, 235))
        if done:
            for x in range(TEXT_X, min(SIZE - 1, TEXT_X + TF.text_width(label))):
                px[(x, y + 2)] = DONE_TEXT
    hidden = len(rows) - VISIBLE
    if hidden > 0:
        TF.draw_text(img, SIZE - 1 - TF.text_width(f"+{hidden}"), 1, f"+{hidden}", MORE)
    return img


def _render_sized(items: list[dict], now: _dt.datetime, w: int, h: int) -> Image.Image:
    g = _geometry(w, h)
    img = Image.new("RGB", (w, h), BG)
    px = img.load()
    if g["scale"] == 2:
        strip = _clock_strip(now)
        img.paste(strip, ((w - strip.width) // 2, 1))
    else:
        TF.draw_text(img, 1, 1, now.strftime("%H:%M"), CLOCK)
    for x in range(2, w - 2):
        px[x, g["rule_y"]] = RULE
    rows = shown(items)
    n_vis = g["visible"]
    chars = (w - g["text_x"] - 1) // TF.ADVANCE
    for n, it in enumerate(rows[:n_vis]):
        y, bx = g["top"] + n * g["row_h"], g["box_x"]
        done = bool(it.get("done"))
        col = DONE if done else OPEN
        for k in range(5):
            for xy in ((bx + k, y), (bx + k, y + 4), (bx, y + k), (bx + 4, y + k)):
                px[xy] = col
        if done:
            for xx in range(bx + 1, bx + 4):
                for yy in range(1, 4):
                    px[(xx, y + yy)] = col
        label = clean(it["text"])[:chars]
        TF.draw_text(img, g["text_x"], y, label, DONE_TEXT if done else (235, 235, 235))
        if done:
            for x in range(g["text_x"], min(w - 1, g["text_x"] + TF.text_width(label))):
                px[(x, y + 2)] = DONE_TEXT
    hidden = len(rows) - n_vis
    if hidden > 0:
        TF.draw_text(img, w - 1 - TF.text_width(f"+{hidden}"), 1, f"+{hidden}", MORE)
    return img


class AddReq(BaseModel):
    text: str = Field(min_length=1, max_length=MAX_TEXT)


class EditReq(BaseModel):
    done: Optional[bool] = None
    text: Optional[str] = Field(None, min_length=1, max_length=MAX_TEXT)


def install(app, sign, auto=None):
    from .activity import labelled

    state = {"task": None}

    def view() -> dict:
        showing = bool(sign.showing and sign.showing.get("kind") == "todo")
        return {"items": load(), "showing": showing, "visible": VISIBLE, "max_chars": TEXT_CHARS,
                "max_items": MAX_ITEMS}

    async def draw():
        with labelled("to-do list"):
            await sign.send_image(render(load()))
        sign.set_showing("todo", "to-do list")
        sign.resume_hint = {"kind": "todo", "name": "to-do list"}

    async def redraw_if_showing():
        if sign.showing and sign.showing.get("kind") == "todo" and sign.connected:
            try:
                await draw()
            except Exception as e:  # noqa: BLE001  (the list is saved; the sign catches up on the next draw)
                log.warning("to-do redraw failed: %s", e)

    async def minute_loop():
        while sign.showing and sign.showing.get("kind") == "todo":
            now = _dt.datetime.now()
            nxt = (now + _dt.timedelta(minutes=1)).replace(second=0, microsecond=0)
            await asyncio.sleep(max(1.0, (nxt - now).total_seconds()))
            await redraw_if_showing()

    def keep_clock_fresh():
        t = state["task"]
        if t is None or t.done():
            state["task"] = asyncio.create_task(minute_loop())

    app.state.todo_redraw = draw        # used by web.resume_after_reconnect

    @app.get("/api/todos")
    async def todos_list():
        return view()

    @app.post("/api/todos")
    async def todos_add(r: AddReq):
        text = clean(r.text)
        if not text:
            raise HTTPException(422, "type something to add")
        items = load()
        if len(items) >= MAX_ITEMS:
            raise HTTPException(409, f"the list is full ({MAX_ITEMS} items); delete some first")
        items.append({"id": uuid.uuid4().hex[:8], "text": text, "done": False,
                      "created": _dt.datetime.now().isoformat(timespec="seconds")})
        save(items)
        await redraw_if_showing()
        return view()

    @app.patch("/api/todos/{item_id}")
    async def todos_edit(item_id: str, r: EditReq):
        items = load()
        it = next((i for i in items if i["id"] == item_id), None)
        if it is None:
            raise HTTPException(404, "no such item")
        if r.done is not None:
            it["done"] = r.done
        if r.text is not None:
            it["text"] = clean(r.text) or it["text"]
        save(items)
        await redraw_if_showing()
        return view()

    @app.delete("/api/todos/{item_id}")
    async def todos_delete(item_id: str):
        items = load()
        kept = [i for i in items if i["id"] != item_id]
        if len(kept) == len(items):
            raise HTTPException(404, "no such item")
        save(kept)
        await redraw_if_showing()
        return view()

    @app.get("/api/todos/preview.png")
    async def todos_preview(scale: int = 4):
        import io
        s = max(1, min(int(scale), 16))
        img = render(load()).resize((SIZE * s, SIZE * s), Image.Resampling.NEAREST)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return Response(buf.getvalue(), media_type="image/png", headers={"Cache-Control": "no-store"})

    @app.post("/api/todos/show")
    async def todos_show():
        if (sign.state.width, sign.state.height) != (SIZE, SIZE):
            raise HTTPException(409, "the to-do list is drawn for 64x64 displays only")
        for attr in ("orcsdr_live", "livedata_live", "push_live"):
            live = getattr(app.state, attr, None)
            if live is not None and live.enabled:
                await live.stop()
                live.stopped_reason = "to-do list started"
        if auto is not None and auto.enabled:
            await auto.stop()
        try:
            await draw()
        except HTTPException:
            raise
        except Exception as e:  # noqa: BLE001
            raise HTTPException(502, f"{type(e).__name__}: {e}")
        keep_clock_fresh()
        return view()
