"""The committed web UI bundle (ui/ -> orcpixels/static) is served by the app.
Intent: "Replace the old page directly" with a built bundle committed to static/."""
import asyncio
import json
import re
from pathlib import Path

import pytest

from orcpixels import displays as D
from orcpixels import playlist as PL
from orcpixels import settings as S

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "orcpixels" / "static"
TWO = [{"id": "sign16", "label": "64x16 sign", "name": "LED_BLE_00001664", "address": "AA:BB:CC:00:16:64",
        "width": 64, "height": 16, "rotate_180": None, "autoconnect": True},
       {"id": "matrix64", "label": "64x64 matrix", "name": "LED_BLE_00006464", "address": "AA:BB:CC:00:64:64",
        "width": 64, "height": 64, "rotate_180": None, "autoconnect": False}]


def call(app, path, headers=()):
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET",
             "scheme": "http", "path": path, "raw_path": path.encode(), "root_path": "",
             "query_string": b"", "server": ("test", 80), "client": ("test", 1), "headers": list(headers)}
    out = {"body": b"", "status": None, "headers": {}}
    msgs = [{"type": "http.request", "body": b"", "more_body": False}]

    async def receive():
        if msgs:
            return msgs.pop(0)
        await asyncio.Event().wait()     # a file response aborts if the client "disconnects" early

    async def send(m):
        if m["type"] == "http.response.start":
            out["status"] = m["status"]
            out["headers"] = {k.decode(): v.decode() for k, v in m.get("headers", [])}
        elif m["type"] == "http.response.body":
            out["body"] += m.get("body", b"")

    asyncio.run(app(scope, receive, send))
    return out["status"], out["body"].decode("utf-8", "replace"), out["headers"]


@pytest.fixture
def multi(tmp_path, monkeypatch):
    monkeypatch.setattr(D, "PATH", tmp_path / "displays.json")
    monkeypatch.setattr(S, "PATH", tmp_path / "settings.json")
    monkeypatch.setattr(PL, "PLAYLISTS", tmp_path / "playlists.json")
    monkeypatch.setattr(PL, "SLOTS", tmp_path / "device_slots.json")
    (tmp_path / "displays.json").write_text(json.dumps({"displays": TWO}), encoding="utf-8")
    from orcpixels.web import create_multi_app
    return create_multi_app()


def bundle_files(html):
    return re.findall(r'(?:src|href)="(/assets/[^"]+)"', html)


def test_index_serves_the_bundle_with_the_display_injected(multi):
    st, html, _ = call(multi, "/", headers=[(b"cookie", b"opdisplay=matrix64")])
    assert st == 200 and '<div id="app"></div>' in html
    assert 'window.OP_DISPLAY={"id": "matrix64"' in html and '"height": 64' in html
    assert "<!--DISPLAY-->" not in html
    files = bundle_files(html)
    assert any(f.endswith(".js") for f in files) and any(f.endswith(".css") for f in files)


def test_every_asset_the_page_links_is_served_also_under_a_display_prefix(multi):
    _, html, _ = call(multi, "/")
    for f in bundle_files(html):
        st, body, hdr = call(multi, f)
        assert st == 200 and body, f
        assert "immutable" in hdr["cache-control"]
        assert call(multi, "/d/matrix64" + f)[0] == 200
    assert call(multi, bundle_files(html)[0])[2]["content-type"].split(";")[0] in ("text/javascript", "application/javascript", "text/css")


def test_assets_cannot_escape_the_assets_folder(multi):
    assert call(multi, "/assets/nope.js")[0] == 404
    assert call(multi, "/assets/../index.html")[0] == 404
    assert call(multi, "/assets/%2e%2e/index.html")[0] == 404


def test_installer_ships_the_static_folder_with_the_bundle():
    spec = (ROOT / "packaging" / "orcpixels.spec").read_text(encoding="utf-8")
    assert '("orcpixels/static", "orcpixels/static")' in spec
    assert (STATIC / "assets").is_dir() and list((STATIC / "assets").glob("*.js"))


def _decls(css, selector):
    out = {}
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        if sel.strip() == selector:
            out.update({k.strip(): v.strip() for k, v in (d.split(":", 1) for d in body.split(";") if ":" in d)})
    return out


def test_controls_are_a_full_width_bottom_bar_not_a_floating_pill(multi):
    """Captain: the controls must be a bar across the bottom, not a floating dock."""
    _, html, _ = call(multi, "/")
    css_url = next(f for f in bundle_files(html) if f.endswith(".css"))
    css = call(multi, css_url)[1]
    dock = _decls(css[:css.index("@media (max-width: 760px)")], ".dock")
    assert dock["position"] == "fixed" and dock["left"] == "0" and dock["right"] == "0" and dock["bottom"] == "0"
    row = _decls(css, ".dockrow")
    assert "border-radius" not in row and "box-shadow" not in row
    assert _decls(css[css.index("@media (max-width: 760px)"):], ".dock")["bottom"] == "66px"
