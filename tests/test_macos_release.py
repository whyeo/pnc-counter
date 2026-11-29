"""Publishing rejects collisions and unverified or mismatched macOS artifacts."""

import json

import pytest

from tools.publish_macos_release import validated_assets
from tools.release_metadata import write_release_assets


@pytest.fixture
def candidate(tmp_path):
    installer = tmp_path / "PNC-Counter-0.7.0-macOS-arm64.dmg"
    installer.write_bytes(b"disk image fixture")
    source = {"commit": "a" * 40, "tree": "b" * 40, "dirty": False}
    write_release_assets(installer, {"application_version": "0.7.0", "source": source,
                                   "matlab": {}, "python": {}, "sam2_source": {}})
    for name in ("build-info.json", "SHA256SUMS.txt", "release-notes.md"):
        (tmp_path / name).rename(tmp_path / f"macOS-arm64-{name}")
    (tmp_path / "macOS-arm64-verification.json").write_text(json.dumps({
        "source": source, "platform": "macos-arm64", "relocated_desktop": "passed", "sam_cpu": "passed"}))
    # Existing Windows files must not be selected or treated as collisions.
    (tmp_path / "build-info.json").write_text("Windows build")
    release = {"tag_name": "v0.7.0", "immutable": False,
               "assets": [{"name": "build-info.json"}, {"name": "PNC-Counter-0.7.0-Setup-x64.exe"}]}
    return tmp_path, release


def test_append_selects_only_platform_specific_files(candidate):
    directory, release = candidate
    files = validated_assets(directory, "0.7.0", release, expected_commit="a" * 40)
    assert len(files) == 5
    assert all("macOS-arm64" in path.name for path in files)
    assert (directory / "build-info.json").read_text() == "Windows build"


@pytest.mark.parametrize("reason", ["collision", "immutable", "wrong_tag", "wrong_commit", "tampered_dmg",
                                  "failed_setup", "dirty", "unrelated_verification", "missing_file"])
def test_rejects_invalid_publication_before_upload(candidate, reason):
    directory, release = candidate
    expected = "a" * 40
    verification = directory / "macOS-arm64-verification.json"
    if reason == "collision":
        release["assets"].append({"name": "macOS-arm64-build-info.json"})
    elif reason == "immutable":
        release["immutable"] = True
    elif reason == "wrong_tag":
        release["tag_name"] = "v0.6.0"
    elif reason == "wrong_commit":
        expected = "c" * 40
    elif reason == "tampered_dmg":
        (directory / "PNC-Counter-0.7.0-macOS-arm64.dmg").write_bytes(b"corrupted")
    elif reason == "failed_setup":
        value = json.loads(verification.read_text())
        value["sam_cpu"] = "not_run"
        verification.write_text(json.dumps(value))
    elif reason == "dirty":
        metadata = directory / "macOS-arm64-build-info.json"
        value = json.loads(metadata.read_text())
        value["source"]["dirty"] = True
        metadata.write_text(json.dumps(value))
    elif reason == "unrelated_verification":
        value = json.loads(verification.read_text())
        value["source"]["commit"] = "c" * 40
        verification.write_text(json.dumps(value))
    elif reason == "missing_file":
        verification.unlink()
    with pytest.raises(ValueError):
        validated_assets(directory, "0.7.0", release, expected_commit=expected)


def test_v071_publication_requires_coreml_verification(tmp_path):
    installer = tmp_path / "PNC-Counter-0.7.1-macOS-arm64.dmg"
    installer.write_bytes(b"v071 disk image")
    source = {"commit": "a" * 40, "tree": "b" * 40, "dirty": False}
    write_release_assets(installer, {"application_version": "0.7.1", "source": source,
                                   "matlab": {}, "python": {}, "sam2_source": {}})
    for name in ("build-info.json", "SHA256SUMS.txt", "release-notes.md"):
        (tmp_path / name).rename(tmp_path / f"macOS-arm64-{name}")
    report = {"source": source, "platform": "macos-arm64", "relocated_desktop": "passed", "sam_cpu": "passed"}
    verification = tmp_path / "macOS-arm64-verification.json"
    release = {"tag_name": "v0.7.1", "assets": []}
    for status in (None, "not_run", "failed"):
        report["sam_coreml"] = status
        verification.write_text(json.dumps(report))
        with pytest.raises(ValueError, match="Core ML"):
            validated_assets(tmp_path, "0.7.1", release, expected_commit="a" * 40)
    report["sam_coreml"] = "passed"
    verification.write_text(json.dumps(report))
    assert len(validated_assets(tmp_path, "0.7.1", release, expected_commit="a" * 40)) == 5
    report.update(sam_coreml="unavailable", sam_coreml_cpu_fallback="passed")
    verification.write_text(json.dumps(report))
    with pytest.raises(ValueError, match="Core ML"):
        validated_assets(tmp_path, "0.7.1", release, expected_commit="a" * 40)
    report["checks"] = {"coreml": {"ok": True, "device": "cpu", "fallback_reason": "Core ML child exited -11"}}
    verification.write_text(json.dumps(report))
    assert len(validated_assets(tmp_path, "0.7.1", release, expected_commit="a" * 40)) == 5
