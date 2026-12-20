"""Every /api route the web UI source calls must exist on the served app.
Intent: the Weather screen showed 404 for GET /api/weather; a UI call to a route the backend
does not define must fail the build rather than surface in the browser."""
import json
import re
from pathlib import Path

import pytest

from orcpixels import displays as D
from orcpixels import playlist as PL
from orcpixels import settings as S

from test_ui_bundle import TWO, call


UI_SRC = Path(__file__).resolve().parents[1] / "ui" / "src"


def ui_api_paths():
    found = set()
    for f in UI_SRC.rglob("*.ts*"):
        for m in re.finditer(r"[`\"'](/api/[^`\"'?]*)", f.read_text(encoding="utf-8")):
            found.add(re.sub(r"\$\{[^}]*\}", "x", m.group(1)))
    return sorted(found)


@pytest.fixture
def multi(tmp_path, monkeypatch):
    monkeypatch.setattr(D, "PATH", tmp_path / "displays.json")
    monkeypatch.setattr(S, "PATH", tmp_path / "settings.json")
    monkeypatch.setattr(PL, "PLAYLISTS", tmp_path / "playlists.json")
    monkeypatch.setattr(PL, "SLOTS", tmp_path / "device_slots.json")
    (tmp_path / "displays.json").write_text(json.dumps({"displays": TWO}), encoding="utf-8")
    from orcpixels.web import create_multi_app
    return create_multi_app()


def test_the_ui_calls_some_routes():
    assert "/api/weather" in ui_api_paths()


@pytest.mark.parametrize("path", ui_api_paths())
def test_every_route_the_ui_calls_exists(multi, path):
    status, body, _ = call(multi, path)
    # An unrouted path answers {"detail":"Not Found"}; a wrong method answers 405 and a
    # handler's own "no such item" answers with a different detail.
    assert not (status == 404 and json.loads(body) == {"detail": "Not Found"}), f"{path} is not routed"
