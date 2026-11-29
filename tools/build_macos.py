"""Build an unsigned Apple silicon app/DMG with private Python, Tk and SAM payload.

Run with Python 3.12 on Apple silicon macOS 14 or later. No system Python is
needed by users. Core ML is the default setup choice, with CPU fallback.
"""

import argparse
import json
import os
import platform
import plistlib
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

if __package__:
    from .release_metadata import (
        digest,
        project_version,
        source_identity,
        validate_tag,
        write_release_assets,
    )
else:
    from release_metadata import (
        digest,
        project_version,
        source_identity,
        validate_tag,
        write_release_assets,
    )

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build/macos"


def run(command, **kwargs):
    print(" ".join(map(str, command)), flush=True)
    subprocess.run(list(map(str, command)), cwd=ROOT, check=True, **kwargs)


def fetch(spec, path):
    if path.is_file() and digest(path) == spec["sha256"]:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".partial")
    request = urllib.request.Request(spec["url"], headers={"User-Agent": "PNC-Counter-builder"})
    with urllib.request.urlopen(request, timeout=120) as response, temporary.open("wb") as stream:
        shutil.copyfileobj(response, stream)
    if digest(temporary) != spec["sha256"]:
        raise ValueError("Download checksum failed")
    temporary.replace(path)
    return path


def unpack_python(archive, destination):
    destination.mkdir(parents=True, exist_ok=True)
    # Unlike Windows, the POSIX runtime contains symlinks. Python's data filter
    # permits internal links but rejects links and paths escaping the extraction.
    with tarfile.open(archive, "r:gz") as bundle:
        bundle.extractall(destination, filter="data")


def write_bundle(app, version):
    contents = app / "Contents"
    executable = contents / "MacOS/PNC-Counter"
    executable.parent.mkdir(parents=True, exist_ok=True)
    executable.write_text(
        '#!/bin/sh\n'
        'CONTENTS="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"\n'
        'exec "$CONTENTS/Resources/python/bin/python3" -I -m '
        'nucleus_analysis.desktop_launcher "$@"\n', encoding="utf-8")
    executable.chmod(0o755)
    with (contents / "Info.plist").open("wb") as stream:
        plistlib.dump({
            "CFBundleName": "PNC Counter", "CFBundleDisplayName": "PNC Counter",
            "CFBundleIdentifier": "org.pnc-counter.desktop", "CFBundleExecutable": "PNC-Counter",
            "CFBundlePackageType": "APPL", "CFBundleShortVersionString": version,
            "CFBundleVersion": version, "LSMinimumSystemVersion": "14.0",
            "NSHighResolutionCapable": True,
        }, stream)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-clean", action="store_true")
    parser.add_argument("--tag")
    parser.add_argument("--stage-dir", type=Path,
                        help="Use a new, empty staging folder (use local storage outside iCloud)")
    parser.add_argument("--prepare-only", action="store_true", help="Build/check .app without creating DMG")
    args = parser.parse_args()
    if sys.platform != "darwin" or platform.machine() != "arm64":
        parser.error("Build on an Apple silicon Mac (arm64); Intel is not supported yet")
    if sys.version_info < (3, 12):
        parser.error("The build driver requires Python 3.12 or later")
    version = project_version(ROOT)
    if args.tag:
        validate_tag(args.tag, version)
    identity = source_identity(ROOT, require_clean=args.require_clean)
    lock = json.loads((ROOT / "installer/macos/build-lock.json").read_text())
    sam = json.loads((ROOT / "installer/windows/build-lock.json").read_text())["sam2"]
    # A fresh staging directory prevents stale packages from entering a rebuild.
    stage = args.stage_dir.resolve() if args.stage_dir else BUILD / "stage"
    if args.stage_dir and stage.exists() and any(stage.iterdir()):
        parser.error("--stage-dir must be a new or empty directory")
    if stage.exists():
        shutil.rmtree(stage)
    app = stage / "PNC Counter.app"
    resources = app / "Contents/Resources"
    resources.mkdir(parents=True)
    archive = fetch(lock["python"], BUILD / "downloads/python.tar.gz")
    unpack_python(archive, resources)
    runtime = resources / "python"
    python = runtime / "bin/python3"
    constraints = ROOT / "installer/windows/constraints.txt"
    wheelhouse = BUILD / "wheels"
    run([sys.executable, "-m", "build", "--wheel", "--outdir", wheelhouse])
    wheel = wheelhouse / f"nucleus_analysis-{version}-py3-none-any.whl"
    run([python, "-I", "-m", "pip", "install", "--only-binary=:all:", "--constraint", constraints,
         wheel, "setuptools>=77,<85", "wheel>=0.45,<1"])
    source = fetch(sam, BUILD / "downloads/sam2.zip")
    payload = runtime / "setup_payload"
    payload.mkdir()
    run([python, "-I", "-m", "pip", "wheel", "--no-deps", "--no-build-isolation",
         "--wheel-dir", payload, source],
        env=dict(os.environ, SAM2_BUILD_CUDA="0", SAM2_BUILD_ALLOW_ERRORS="1"))
    run([python, "-I", "-m", "pip", "wheel", "--constraint", constraints,
         "--wheel-dir", payload, "hydra-core", "iopath", "tqdm"])
    shutil.copyfile(constraints, payload / "constraints.txt")
    manifest = {
        "schema": 1, "application_version": version, "channel": "stable", "source": identity,
        "platform": "macos-arm64", "python": lock["python"], "sam2_source": sam,
        "matlab": {"used_for_build": False, "version": None, "compiler_license_required": False},
        "wheels": {p.name: digest(p) for p in payload.glob("*.whl")},
    }
    (runtime / "pnc-runtime.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    with (runtime / "installed-packages.json").open("w") as stream:
        run([python, "-I", "-m", "pip", "list", "--format=json"], stdout=stream)
    documentation = resources / "Documentation"
    documentation.mkdir()
    for name in ("README.md", "CHANGELOG.md", "LICENSE", "docs/macos-installer.md",
                 "docs/coreml-backend.md", "docs/coreml-performance.md", "docs/manual-review.md"):
        target = documentation / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
    write_bundle(app, version)
    # Source files copied from Finder/cloud-backed folders can carry resource
    # forks or Finder metadata that codesign refuses to seal.
    run(["xattr", "-cr", app])
    # Ad-hoc signing makes the locally assembled nested Mach-O code consistent.
    # This is not Developer ID signing or Apple notarization.
    run(["codesign", "--force", "--deep", "--sign", "-", app])
    run(["codesign", "--verify", "--deep", "--strict", app])
    run([sys.executable, ROOT / "tools/verify_macos_app.py", app])
    if args.prepare_only:
        print(f"App: {app}")
        return
    (stage / "Applications").symlink_to("/Applications", target_is_directory=True)
    output = ROOT / "dist/macos" / version
    output.mkdir(parents=True, exist_ok=True)
    dmg = output / f"PNC-Counter-{version}-macOS-arm64.dmg"
    run(["hdiutil", "create", "-ov", "-volname", "PNC Counter", "-srcfolder", stage,
         "-format", "UDZO", dmg])
    write_release_assets(dmg, manifest, "- Apple silicon macOS app with bundled Python and Tk.\n"
                         "- Core ML setup by default on Apple silicon, with verified CPU fallback.\n"
                         "- Initial macOS package; ad-hoc signed, not notarized by Apple.\n")
    # Windows already publishes these generic filenames. Keep each platform's
    # checksums and provenance distinct when both assets share a GitHub Release.
    for name in ("SHA256SUMS.txt", "build-info.json", "release-notes.md"):
        (output / name).replace(output / f"macOS-arm64-{name}")
    print(f"DMG: {dmg}")


if __name__ == "__main__":
    main()
