"""macOS packaging boundaries and POSIX managed-environment identity."""

import io
import plistlib
import subprocess
import sys
import tarfile

import pytest

from nucleus_analysis import desktop_launcher, managed_setup, setup_wizard
from nucleus_analysis.preferences import load_preferences
from tools.build_macos import unpack_python, write_bundle


def test_mac_setup_uses_pypi_and_rejects_cuda(setup_files, monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    base, path, commands, runner = setup_files
    managed_setup.setup_environment(base, path, "cpu", "tiny", lambda *e: None, runner=runner)
    assert commands[1][-2:] == ["--index-url", "https://pypi.org/simple"]
    assert load_preferences(path)["analysis"]["device"] == "cpu"
    with pytest.raises(ValueError, match="CPU processing only"):
        managed_setup.setup_environment(base, path, "cuda", "tiny", lambda *e: None, runner=runner)


def test_mac_hardware_setup_does_not_probe_nvidia(monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(setup_wizard, "probe_nvidia", lambda: pytest.fail("NVIDIA probe on Mac"))
    assert setup_wizard.probe_setup_hardware()["cuda_ready"] is False


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX venv symlink behavior")
def test_saved_runtime_and_launcher_preserve_venv_symlink(setup_files, monkeypatch):
    base, path, commands, runner = setup_files

    def symlink_runner(command, *args, **kwargs):
        runner(command, *args, **kwargs)
        if "venv" in command:
            python = managed_setup.environment_python(command[-1])
            python.unlink()
            python.symlink_to(sys.executable)

    python = managed_setup.setup_environment(base, path, "cpu", "tiny", lambda *e: None,
                                           runner=symlink_runner)
    assert load_preferences(path)["managed_runtime"]["python"] == str(python.absolute())
    assert python.resolve() != python.absolute()
    monkeypatch.setattr(desktop_launcher, "runtime_base", lambda: base)
    launched = []
    monkeypatch.setattr(desktop_launcher, "launch", lambda *a, **k: launched.append(a))
    desktop_launcher.main(["--preferences", str(path)])
    assert launched == [(python,)]


def test_bundle_launcher_handles_spaces_and_arguments(tmp_path):
    if sys.platform == "win32":
        pytest.skip("POSIX shell launcher")
    app = tmp_path / "installed with spaces/PNC Counter.app"
    write_bundle(app, "0.7.0")
    info = plistlib.loads((app / "Contents/Info.plist").read_bytes())
    assert info["CFBundleShortVersionString"] == "0.7.0"
    assert info["LSMinimumSystemVersion"] == "14.0"
    python = app / "Contents/Resources/python/bin/python3"
    python.parent.mkdir(parents=True)
    python.write_text('#!/bin/sh\nprintf "%s\\n" "$@"\n')
    python.chmod(0o755)
    result = subprocess.check_output([str(app / "Contents/MacOS/PNC-Counter"),
                                      "--preferences", "path with spaces"], text=True)
    assert result.splitlines() == ["-I", "-m", "nucleus_analysis.desktop_launcher",
                                   "--preferences", "path with spaces"]


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX runtime symlinks")
def test_runtime_extraction_allows_internal_symlinks_and_rejects_escape(tmp_path):
    archive = tmp_path / "runtime.tar.gz"
    with tarfile.open(archive, "w:gz") as bundle:
        member = tarfile.TarInfo("python/bin/python3.12")
        member.size = 6
        bundle.addfile(member, io.BytesIO(b"python"))
        link = tarfile.TarInfo("python/bin/python3")
        link.type = tarfile.SYMTYPE
        link.linkname = "python3.12"
        bundle.addfile(link)
    unpack_python(archive, tmp_path / "good")
    assert (tmp_path / "good/python/bin/python3").read_bytes() == b"python"
    with tarfile.open(archive, "w:gz") as bundle:
        link = tarfile.TarInfo("python/escape")
        link.type = tarfile.SYMTYPE
        link.linkname = "../../outside"
        bundle.addfile(link)
    with pytest.raises(tarfile.FilterError):
        unpack_python(archive, tmp_path / "bad")
