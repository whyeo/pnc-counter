"""Append verified, distinct macOS assets to an existing GitHub Release."""

import argparse
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path


def validated_assets(directory, version, release, *, expected_commit):
    """Validate before uploading anything; never replace an existing asset."""
    if release.get("tag_name") != f"v{version}" or not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Release tag must match the stable application version")
    if release.get("immutable"):
        raise ValueError("Release is immutable; use a new version instead")
    names = [f"PNC-Counter-{version}-macOS-arm64.dmg", "macOS-arm64-SHA256SUMS.txt",
             "macOS-arm64-build-info.json", "macOS-arm64-verification.json",
             "macOS-arm64-release-notes.md"]
    if {a["name"] for a in release["assets"]}.intersection(names):
        raise ValueError("macOS assets already exist; no files will be overwritten")
    files = []
    for name in names:
        matches = [path for path in Path(directory).rglob(name) if path.is_file()]
        if len(matches) != 1:
            raise ValueError(f"Expected exactly one artifact named {name}")
        files.append(matches[0])
    metadata, verification = (json.loads(files[index].read_text(encoding="utf-8")) for index in (2, 3))
    source = metadata["source"]
    if (metadata["version"] != version or source != verification["source"]
            or source.get("dirty") is not False or source.get("commit") != expected_commit
            or not re.fullmatch(r"[0-9a-f]{40}", expected_commit)
            or verification.get("platform") != "macos-arm64"
            or verification.get("relocated_desktop") != "passed" or verification.get("sam_cpu") != "passed"):
        raise ValueError("Build and successful verification must agree with the clean workflow source commit")
    coreml_check = verification.get("checks", {}).get("coreml", {})
    verified_fallback = (verification.get("sam_coreml_cpu_fallback") == "passed"
                         and verification.get("sam_coreml") == "unavailable"
                         and coreml_check.get("ok") is True and coreml_check.get("device") == "cpu"
                         and bool(coreml_check.get("fallback_reason")))
    if (tuple(map(int, version.split("."))) >= (0, 7, 1)
            and verification.get("sam_coreml") != "passed" and not verified_fallback):
        raise ValueError("Version 0.7.1 or later requires verified Core ML setup or verified CPU fallback")
    digest = hashlib.sha256(files[0].read_bytes()).hexdigest()
    if (metadata["installer"]["name"] != names[0] or metadata["installer"]["sha256"] != digest
            or metadata["installer"]["bytes"] != files[0].stat().st_size
            or files[1].read_text(encoding="ascii").strip() != f"{digest}  {names[0]}"):
        raise ValueError("DMG checksum/size does not agree with the build metadata")
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--expected-commit", required=True)
    parser.add_argument("--repo", default=os.environ.get("GH_REPO"))
    args = parser.parse_args()
    if not args.repo or not re.fullmatch(r"[\w.-]+/[\w.-]+", args.repo):
        parser.error("Supply --repo owner/name or GH_REPO")
    tag = f"v{args.version}"
    release = json.loads(subprocess.check_output(
        ["gh", "api", f"repos/{args.repo}/releases/tags/{tag}"], text=True))
    files = validated_assets(args.directory, args.version, release, expected_commit=args.expected_commit)
    subprocess.run(["gh", "release", "upload", tag, *map(str, files), "--repo", args.repo], check=True)


if __name__ == "__main__":
    main()
