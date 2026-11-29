# macOS app (Apple silicon)

The macOS package needs Apple silicon (M1 or later) and macOS 14 or later.
It contains the same Python/Tk application and scientific defaults as Windows.
This package does not run on Intel Macs.
The pinned PyTorch 2.7.1 release has no Intel macOS wheels.
Version 0.7.1 selects Core ML setup by default, with CPU fallback.

SAM 2.1 Tiny can generate automatic masks through PyTorch MPS with `PYTORCH_ENABLE_MPS_FALLBACK=1`.
However, the supplied-image tests produced substantially different masks from CPU.
The v0.7.0 package therefore used CPU in Auto mode.
Version 0.7.1 uses separate Core ML graphs and CPU fallback.
See the [Core ML guide](coreml-backend.md) and [historical CPU/MPS benchmark](macos-performance.md).
The tested MPS engine is not validated for quantitative analysis.

## Install and use

Download the v0.7.1 DMG from its [GitHub Release](https://github.com/whyeo/pnc-counter/releases/tag/v0.7.1) after macOS publication.
The earlier [v0.7.0 release](https://github.com/whyeo/pnc-counter/releases/tag/v0.7.0) remains available with CPU setup.
For a v0.7.1 candidate, download and unzip the `PNC-Counter-macOS-arm64-0.7.1` artifact from a successful **macOS app** run.
Use the release DMG after that platform asset is published.

1. Open the versioned DMG.
2. Drag **PNC Counter** to **Applications**.
3. Eject the disk image.
4. Open the application from Applications.
5. Complete the analysis setup.

The package includes Python, Tk, image tools, and the SAM package payload.
Users do not need Homebrew, Git, Xcode, or a separate Python installation.

The package uses ad-hoc signing.
It does not have Developer ID signing or Apple notarization.
Gatekeeper can block a downloaded copy.
After you verify its source, use **System Settings → Privacy & Security → Open Anyway** if available.
An organization can require IT approval under its security policy.

The first-run wizard preselects **Core ML** on supported Apple silicon Macs.
You can select **CPU** instead.
If Core ML setup or verification fails, the wizard installs and tests CPU processing automatically.
Both paths install PyTorch and download the selected Tiny/Small SAM model.
Core ML also installs pinned conversion tools and converts the checkpoint locally in FP32.
It compares a real Core ML prediction with CPU before activation.

Allow at least 4 GB of free space for Core ML setup or 2 GB for CPU setup.
Conversion and compilation can take several minutes.
The previous working engine stays active until a replacement passes verification.
Cancellation stops setup and does not start a fallback.
Analysis works offline after setup.

**Set up later** opens the desktop without engine installation.
Use **Advanced settings → Set up / repair SAM** to complete setup later.

Settings, models, logs, and private environments use `~/Library/Application Support/PNC Counter`.
You select the image and results paths.

To upgrade:

1. Close the application.
2. Replace the application in Applications.
3. Open the new application.
4. Complete setup if the new runtime requests it.

The launcher can reuse a compatible saved engine.
Removal of the application keeps settings, models, and results.

## Build and verify

Use an Apple silicon Mac with Python 3.12 or later, Tk, Apple Command Line Tools, and this source checkout.
Run:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]' -c installer/windows/constraints.txt
.venv/bin/python tools/build_macos.py
```

The builder downloads SHA-256-pinned portable CPython and the same pinned SAM source as Windows.
It builds a new application and signs it ad-hoc.
It tests relocated Tk and drag/drop startup.
It then creates `dist/macos/0.7.1/PNC-Counter-0.7.1-macOS-arm64.dmg`.

The output folder also contains `macOS-arm64-SHA256SUMS.txt`, `macOS-arm64-build-info.json`, and `macOS-arm64-release-notes.md`.
Windows and macOS use the same scientific and payload constraints.
Package inventories and upstream licenses stay inside the runtime.
Use `--prepare-only` to build and test the application without a DMG.

If the checkout uses iCloud Drive or another file provider, add `--stage-dir /private/tmp/pnc-macos-stage`.
Use a new or empty folder on local storage.
File providers can restore Finder metadata that code signing rejects.

For a release candidate, commit the source and add `--require-clean --tag v0.7.1`.
The **macOS app** workflow runs for stable version tags and manual dispatch.
It tests relocated startup and real CPU setup/inference.
It also requests Core ML setup, conversion, and CPU parity verification.
If Core ML fails, it must complete real CPU fallback setup and inference.
The report identifies Core ML as unavailable in that case.
It records the failure reason and verified CPU fallback separately.

The workflow saves `macOS-arm64-verification.json` and uploads the build artifacts.
A manual run can append new macOS assets to an existing release.
Use **release_tag** and **publish_assets** as described in [release preparation](releases.md).
The publication step keeps existing Windows assets.

To run the same complete setup verification locally:

```sh
.venv/bin/python tools/verify_macos_app.py 'build/macos/stage/PNC Counter.app' --setup-sam --setup-coreml --output validation/local/macOS-arm64-verification.json
```

Before public distribution, test the downloaded DMG on a separate Mac.
Include Finder launch, Gatekeeper behavior, ND2 analysis, manual review, and exports.
Developer ID signing and notarization remain release tasks.
