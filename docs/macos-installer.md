# macOS app (Apple silicon)

The macOS build targets Apple silicon (M1 or later), macOS 14 or later. It
packages the same Python/Tk desktop application and scientific defaults as
Windows. Intel Macs are not supported by this build: the pinned PyTorch 2.7.1
release does not provide Intel macOS wheels. Version 0.7.1 defaults to Core ML setup, with CPU fallback.

SAM 2.1 Tiny can run automatic masks on Apple MPS with PyTorch 2.7.1 and
`PYTORCH_ENABLE_MPS_FALLBACK=1`. See the [CPU/MPS benchmark](macos-performance.md)
for timings and limits. On the supplied ND2 images the tested MPS engine
produced substantially different masks from CPU, so the package and automatic
mode in v0.7.0 used CPU. Version 0.7.1 defaults to separately converted Core ML
graphs with CPU fallback; see the [Core ML guide](coreml-backend.md). MPS is not validated for quantitative analysis on this stack.

## Install and use

The latest published v0.7.0 DMG (CPU setup) is available from the
[GitHub Release](https://github.com/whyeo/pnc-counter/releases/tag/v0.7.0).
For a v0.7.1 candidate, download the `PNC-Counter-macOS-arm64-0.7.1` artifact from a
successful **macOS app** GitHub Actions run and unzip it.
Open the versioned DMG and drag **PNC Counter**
to **Applications**. Eject the disk image and launch the app from Applications.
Python, Tk, the image tools and the SAM package payload are bundled. Users do
not need Homebrew, Git, Xcode or a separate Python installation.

This initial package is ad-hoc signed, without Developer ID signing or Apple
notarization. Gatekeeper may block a downloaded copy. After verifying its
source, use **System Settings → Privacy & Security → Open Anyway**, if offered
by your Mac. Organizational security policies may require IT approval.

The first-run wizard preselects **Core ML** on supported Apple silicon Macs,
with **CPU** also available. If Core ML setup or verification fails, the wizard
automatically installs and checks CPU processing. Both install PyTorch and
download a Tiny/Small SAM model over the internet. Core ML also installs pinned
conversion tools, converts that checkpoint locally in FP32, and checks an actual
Core ML prediction against CPU before activating it. Allow at least 4 GB of free
space for Core ML setup (2 GB for CPU). Conversion/compilation can take several
minutes. The previous working engine stays active until a replacement verifies; cancellation
stops setup without starting a fallback.
Later analysis works offline. **Set up later** opens the desktop; use
**Advanced settings → Set up / repair SAM** to finish setup later.

Settings, models, logs and private analysis environments are stored under
`~/Library/Application Support/PNC Counter`. Image/results paths are chosen by
the user. To upgrade, close the app and replace the application in Applications.
The next launch can reuse a compatible setup or request setup for the new
runtime. Removing the application preserves settings, models and results.

## Build and verify

On an Apple silicon Mac with Python 3.12+ (including Tk for the test suite),
Apple Command Line Tools, and this source checkout:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]' -c installer/windows/constraints.txt
.venv/bin/python tools/build_macos.py
```

The builder downloads SHA-256-pinned portable CPython and the same pinned SAM
source as Windows, builds a fresh app, signs it ad-hoc, checks relocated Tk and
drag/drop startup, then creates
`dist/macos/0.7.1/PNC-Counter-0.7.1-macOS-arm64.dmg`. Platform-specific
`macOS-arm64-SHA256SUMS.txt`, `macOS-arm64-build-info.json` and
`macOS-arm64-release-notes.md` accompany it. Scientific/payload constraints are shared
with Windows. Package inventories and upstream licenses stay inside the runtime.
`--prepare-only` creates/checks the app without making the disk image.
If the checkout is in iCloud Drive or another file provider, add
`--stage-dir /private/tmp/pnc-macos-stage` with a new/empty directory. File
providers can reattach Finder metadata that macOS code signing rejects.

For a release candidate, commit the source and add `--require-clean --tag v0.7.1`.
The **macOS app** workflow runs on stable version tags or manual dispatch. It
also installs CPU and Core ML engines and runs a real SAM parity check in a relocated
copy of the app, recording `macOS-arm64-verification.json`. Builds are uploaded
as workflow artifacts. A manual run can additionally append the verified macOS
assets to an existing release with **release_tag** and **publish_assets**;
see [release preparation](releases.md). Existing Windows assets are preserved.

For the same full setup check locally (downloads PyTorch and model weights):

```sh
.venv/bin/python tools/verify_macos_app.py 'build/macos/stage/PNC Counter.app' --setup-sam --setup-coreml --output validation/local/macOS-arm64-verification.json
```

Before distributing a public macOS release, validate the downloaded DMG on a
separate Mac, including Finder launch, Gatekeeper behavior, ND2 analysis, manual
review and exports. Developer ID signing and notarization remain release work.
