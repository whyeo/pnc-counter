"""Keep Tk garbage collection on the thread that owns its interpreter."""

import gc
import json
import tkinter as tk
from pathlib import Path
from types import SimpleNamespace

import pytest

from nucleus_analysis import managed_setup
from nucleus_analysis.preferences import save_preferences


@pytest.fixture(autouse=True)
def collect_tk_cycles():
    # Widget callbacks form cycles with their windows. Collect them before a
    # later test's worker can trigger GC and run Tk destructors off the main thread.
    gc.collect()
    yield
    gc.collect()


@pytest.fixture(scope="session")
def tk_session():
    # Tk windows share one interpreter, as they do in the real application.
    # Repeatedly unloading/reloading Tk and its native drag/drop extension is
    # unreliable on Windows, even when garbage collection runs on the owner thread.
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("Tk display unavailable")
    root.withdraw()
    yield root
    root.destroy()


@pytest.fixture
def tk_window(tk_session):
    window = tk.Toplevel(tk_session)
    window.withdraw()
    yield window
    if window.winfo_exists():
        window.destroy()


@pytest.fixture
def setup_files(tmp_path, monkeypatch):
    base = tmp_path / "private Python"
    payload = base / "setup_payload"
    payload.mkdir(parents=True)
    (base / "pnc-runtime.json").write_text(json.dumps({"wheels": {}}))
    (payload / "constraints.txt").write_text("numpy==2.2.6")
    preferences = tmp_path / "user data/preferences.json"
    save_preferences(preferences, {"analysis": {"positive_threshold": 33}, "managed_runtime": {"old": True}})
    monkeypatch.setattr(managed_setup.shutil, "disk_usage", lambda p: SimpleNamespace(free=20 * 1024 ** 3))
    monkeypatch.setattr(managed_setup, "download_checkpoint", lambda model, target, progress:
                        (target.parent.mkdir(parents=True, exist_ok=True), target.write_bytes(b"checkpoint")))
    commands = []

    def runner(command, emit, cancel, log, **kwargs):
        commands.append(command)
        if "venv" in command:
            python = managed_setup.environment_python(command[-1])
            python.parent.mkdir(parents=True, exist_ok=True)
            python.touch()
        if "nucleus_analysis.setup_probe" in command:
            output = Path(command[-1])
            mode = command[command.index("--device") + 1]
            output.write_text(json.dumps({"ok": True, "device": mode, "hardware": {"device": mode, "name": "Test"}}))
    return base, preferences, commands, runner
