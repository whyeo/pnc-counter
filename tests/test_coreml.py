"""Core ML profiles are optional, checkpoint-bound and isolated during setup."""

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from nucleus_analysis import managed_setup
from nucleus_analysis.cli import build_parser
from nucleus_analysis.config import AnalysisConfig
from nucleus_analysis.coreml_backend import DECODER_BATCH, SCHEMA, read_manifest
from nucleus_analysis.managed_setup import SAM_REVISION
from nucleus_analysis.preferences import load_preferences
from nucleus_analysis.segmentation import cache_fingerprint, file_sha256


@pytest.fixture
def bundle(tmp_path):
    checkpoint = tmp_path / "checkpoint.pt"
    checkpoint.write_bytes(b"exact checkpoint")
    directory = tmp_path / "models.coreml"
    files = {}
    for name in ("image_encoder.mlpackage", "mask_decoder.mlpackage"):
        target = directory / name / "weights.bin"
        target.parent.mkdir(parents=True)
        target.write_bytes(b"converted graph")
        files[target.relative_to(directory).as_posix()] = file_sha256(target)
    manifest = {"schema": SCHEMA, "decoder_batch": DECODER_BATCH, "model": "tiny",
                "precision": "float32", "sam_revision": SAM_REVISION,
                "checkpoint_sha256": file_sha256(checkpoint), "files": files}
    (directory / "manifest.json").write_text(json.dumps(manifest))
    return checkpoint, directory, manifest


def test_manifest_rejects_wrong_checkpoint_size_damage_and_escape(bundle, tmp_path):
    checkpoint, directory, manifest = bundle
    assert read_manifest(directory, checkpoint=checkpoint, model="tiny") == manifest
    with pytest.raises(ValueError, match="SAM size"):
        read_manifest(directory, model="small")
    other = tmp_path / "other.pt"
    other.write_bytes(b"other checkpoint")
    with pytest.raises(ValueError, match="checkpoint"):
        read_manifest(directory, checkpoint=other)
    graph = directory / next(iter(manifest["files"]))
    graph.write_bytes(b"damaged")
    with pytest.raises(ValueError, match="damaged"):
        read_manifest(directory)
    manifest["files"] = {"../checkpoint.pt": file_sha256(checkpoint)}
    (directory / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="damaged"):
        read_manifest(directory)


@pytest.mark.parametrize("value", [[], None, {"schema": 999}])
def test_malformed_manifest_is_actionable(bundle, value):
    _, directory, _ = bundle
    (directory / "manifest.json").write_text(json.dumps(value))
    with pytest.raises(ValueError):
        read_manifest(directory)


def test_coreml_config_cli_and_cache_separate_backend_and_precision(bundle):
    checkpoint, directory, manifest = bundle
    config = AnalysisConfig(device="coreml", checkpoint=str(checkpoint), coreml_model_dir=str(directory))
    image = np.zeros((16, 16), dtype=np.uint8)
    original = cache_fingerprint(image, config)
    assert original != cache_fingerprint(image, replace(config, device="cpu"))
    manifest["precision"] = "float16"
    (directory / "manifest.json").write_text(json.dumps(manifest))
    assert original != cache_fingerprint(image, config)
    parsed = build_parser().parse_args(["--device", "coreml", "--coreml-model-dir", str(directory)])
    assert parsed.device == "coreml" and parsed.coreml_model_dir == str(directory)
    with pytest.raises(ValueError, match="Tiny/Small"):
        replace(config, sam2_model="large")
    with pytest.raises(ValueError, match="Tiny/Small"):
        replace(config, backend="sam3")
    with pytest.raises(ValueError, match="compute units"):
        replace(config, coreml_compute_units="automatic")


def test_coreml_setup_converts_before_probe_and_activates_automatic_selection(setup_files, monkeypatch):
    monkeypatch.setattr(managed_setup.sys, "platform", "darwin")
    monkeypatch.setattr("nucleus_analysis.coreml_backend.require_macos", lambda: None)
    base, path, commands, runner = setup_files
    managed_setup.setup_environment(base, path, "coreml", "tiny", lambda *e: None, runner=runner)
    export = next(i for i, command in enumerate(commands) if "nucleus_analysis.coreml_backend" in command)
    probe = next(i for i, command in enumerate(commands) if "nucleus_analysis.setup_probe" in command)
    assert export < probe
    assert any("coremltools==9.0" in command for command in commands)
    saved = load_preferences(path)
    assert saved["device_choice"] == "auto"
    assert Path(saved["analysis"]["coreml_model_dir"]).parts[-2:] == ("coreml-models", "tiny")
    assert saved["analysis"]["positive_threshold"] == 33


def test_failed_coreml_probe_preserves_previous_runtime(setup_files, monkeypatch):
    monkeypatch.setattr(managed_setup.sys, "platform", "darwin")
    monkeypatch.setattr("nucleus_analysis.coreml_backend.require_macos", lambda: None)
    base, path, _, runner = setup_files

    def fail(command, *args, **kwargs):
        if "nucleus_analysis.setup_probe" in command:
            raise RuntimeError("Native inference failed")
        runner(command, *args, **kwargs)

    with pytest.raises(RuntimeError, match="Native inference"):
        managed_setup.setup_environment(base, path, "coreml", "tiny", lambda *e: None, runner=fail)
    assert load_preferences(path)["managed_runtime"] == {"old": True}


def test_mac_auto_prefers_only_verified_matching_fp32_bundle(bundle, monkeypatch):
    from nucleus_analysis.preferences import automatic_device

    monkeypatch.setattr(managed_setup.sys, "platform", "darwin")
    monkeypatch.setattr("nucleus_analysis.coreml_backend.require_macos", lambda: None)
    checkpoint, directory, manifest = bundle
    config = AnalysisConfig(checkpoint=str(checkpoint), coreml_model_dir=str(directory))
    hardware = {"device": "mps", "coreml_installed": True}
    preferences = {"managed_runtime": {"verified": True, "mode": "coreml", "coreml_model_dir": str(directory.resolve())}}
    assert automatic_device(hardware, config, preferences) == "coreml"
    assert automatic_device(hardware, config, {}) == "cpu"
    assert automatic_device(hardware, config, {"managed_runtime": None}) == "cpu"
    assert automatic_device({"coreml_installed": False}, config, preferences) == "cpu"
    assert automatic_device(hardware, replace(config, backend="watershed"), preferences) == "cpu"
    assert automatic_device(hardware, replace(config, sam2_model="small"), preferences) == "cpu"
    manifest["precision"] = "float16"
    (directory / "manifest.json").write_text(json.dumps(manifest))
    assert automatic_device(hardware, config, preferences) == "cpu"
    (directory / "manifest.json").unlink()
    assert automatic_device(hardware, config, preferences) == "cpu"


def test_coreml_failure_retries_cpu_without_changing_model(tmp_path):
    calls, events = [], []

    def install(base, path, mode, model, emit, cancel):
        calls.append((mode, model))
        if mode == "coreml":
            raise RuntimeError("Parity check failed")
        return tmp_path / "cpu/python"

    result = managed_setup.setup_with_cpu_fallback(tmp_path, tmp_path / "prefs.json", "coreml", "small",
                                                  lambda *event: events.append(event), installer=install)
    assert result == tmp_path / "cpu/python"
    assert calls == [("coreml", "small"), ("cpu", "small")]
    assert any(event[0] == "fallback" and "Parity check failed" in event[1] for event in events)


def test_cancelled_coreml_setup_never_starts_cpu_fallback(tmp_path):
    calls = []

    def install(base, path, mode, model, emit, cancel):
        calls.append(mode)
        raise managed_setup.SetupCancelled()

    with pytest.raises(managed_setup.SetupCancelled):
        managed_setup.setup_with_cpu_fallback(tmp_path, tmp_path / "prefs.json", "coreml", "tiny",
                                              lambda *event: None, installer=install)
    assert calls == ["coreml"]
