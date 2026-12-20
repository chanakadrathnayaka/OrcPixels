"""Intent: "the to-do list is not adding new tasks" - the web UI's add step must keep the typed
text when the server rejects the task. Runs the UI's own unit tests with Node's built-in runner."""
import shutil
import subprocess
from pathlib import Path

import pytest

UI = Path(__file__).resolve().parents[1] / "ui"


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_ui_todo_add_unit_tests():
    r = subprocess.run(["node", "--test", "test/todoAdd.test.mjs"], cwd=UI, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout + r.stderr
