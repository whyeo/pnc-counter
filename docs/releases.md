# Versioned desktop releases

## v0.7.1

Version 0.7.1 defaults to macOS Core ML setup with CPU fallback. Build both platforms from the
same new source commit and tag; do not reuse or move v0.7.0. No Apple signing
secrets are needed for the existing ad-hoc signed package. Core ML models are
converted on the user’s Mac from the verified checkpoint, rather than committed
or shipped as an unvalidated third-party model.

The macOS workflow now checks relocated desktop startup, CPU setup, Core ML
conversion, and actual Core ML/CPU prediction parity. If Core ML setup fails,
the verifier must complete CPU fallback setup and actual CPU inference. The
report then marks Core ML as unavailable and CPU fallback as passed. A failure
of both paths blocks the candidate. The publisher requires one verified path;
it does not report CPU fallback as successful Core ML inference. Windows keeps its CPU/NVIDIA setup and existing
ND2/export/maintenance checks. Inspect both platform reports before publication.
See [Core ML backend](coreml-backend.md) for supported hardware and benchmark
limitations. Merely changing the version does not publish a release; pushing
a matching new tag triggers both workflows.

## Historical v0.7.0 packaging

Version **0.7.0** is already published with its Windows installer. The existing
tag predates the macOS packaging code. Keep that tag and the published Windows
assets unchanged. The initial macOS package can be added to the same release,
with its actual, newer source commit recorded in its own build metadata.
Do not commit installers, downloaded models or private images.

## Add the macOS package to the existing v0.7.0 release

1. Commit and push the macOS source/workflow changes to `main`. The manual
   workflow must exist on GitHub's default branch before it can be dispatched.
2. In **Actions → macOS app → Run workflow**, select `main`, set
   **release_tag** to `v0.7.0`, and leave **publish_assets** off for a candidate.
3. Inspect its artifact, build provenance and verification report. Test the DMG
   on a separate Mac, including Finder launch, ND2 analysis and exports.
4. Run the workflow again from that same source commit, with **release_tag**
   `v0.7.0` and **publish_assets** selected to build, verify and append the five
   platform-specific assets. Check that the selected branch has not changed
   since the candidate run; use an unchanged branch if necessary.

The build uses the selected branch's code. `release_tag` selects the existing
release/version and does **not** check out the old v0.7.0 tag, which has no macOS
builder. The macOS build metadata records the actual commit/tree, independently
of the Windows build. This is an additional package of application version
0.7.0, not a claim that both platforms were built from the old tag's source.

The macOS workflow uses the standard Apple silicon `macos-15` runner, validates
relocated Python/Tk startup and real CPU SAM inference, and uploads artifacts.
Its optional publication job uses `GITHUB_TOKEN` with `contents: write`; no
personal access token or Apple signing secret is needed for the initial ad-hoc
signed build. Existing Actions policies must allow the referenced GitHub actions
and the publication job's token permission.

Publication refuses an immutable release or existing macOS asset names, checks
that build and verification source identities agree, and verifies the DMG hash.
It appends assets without changing the Windows EXE, its generic sidecars, the
release body, or the tag. If an upload is interrupted, inspect any partial assets
before retrying; the workflow will not overwrite them automatically.

After upload, add a short macOS note to the release body: Apple silicon, macOS
14+, guided CPU setup, ad-hoc signed/not notarized, and separate packaging source
provenance. The website should discover the new DMG from the published release's
asset list. Before upload it should show only the available Windows download.
The Hugo listing is generated at build time, so rebuild/redeploy the website
after the DMG upload. Appending an asset to this repository does not itself
push a change to the separate website repository.

## Future releases built from one source commit

Update the version consistently, commit both platform workflows and push a new
matching tag, for example:

```powershell
git push origin main v0.7.1
```

The tag triggers both platform builders. Windows publishes the release after its
installation/ND2/maintenance checks. macOS produces a verified candidate artifact;
append it using the manual publication option after the Windows release exists.
This avoids races between two jobs trying to create/edit one release. Both
builds can then use the same tagged commit. Pushing `main` alone does not trigger
the tag workflows. Do not move an existing published tag to new source.

## Release contract

- Stable tag: `vX.Y.Z`, exactly matching `pyproject.toml` and package `__version__`.
- Installer: `PNC-Counter-X.Y.Z-Setup-x64.exe`.
- macOS disk image: `PNC-Counter-X.Y.Z-macOS-arm64.dmg`.
- `SHA256SUMS.txt`: SHA-256 of that exact installer.
- `build-info.json`: source commit/tree, dirty state, compiler-independent runtime
  inputs, installer hash, and explicit MATLAB `version: null` / build usage false.
- `verification.json`: installation, MATLAB inventory, real ND2 analysis/exports
  and uninstall result. It is produced by the test, not a predeclared success flag.
- `maintenance-verification.json`: isolated upgrade/repair/cancel and data-preservation results.
- Changelog: three short bullets from `release-notes.md` in the release body.

macOS uses `macOS-arm64-SHA256SUMS.txt`, `macOS-arm64-build-info.json`,
`macOS-arm64-verification.json` and `macOS-arm64-release-notes.md`. Its verification
checks relocated desktop startup and real CPU SAM setup/inference; Windows'
ND2/export/maintenance report is separate. Do not present the macOS smoke check
as full ND2 or biological-accuracy validation. Version 0.7.1 also requires
Core ML setup/parity verification. Automatic macOS processing prefers a verified Core ML model, with CPU
fallback when it is unavailable. See the [Core ML guide](coreml-backend.md) and
[historical MPS benchmark](macos-performance.md).

The installer includes Python/Tk, the scientific image tools, and pinned official
SAM code/dependencies. As in the existing installer, first-run setup downloads
CPU/NVIDIA PyTorch and the selected verified model weights. It is not a fully
offline PyTorch/model pack.

## Local build and release preparation

Commit all source changes first. From a Windows developer checkout:

```powershell
python tools/build_windows.py --bootstrap-compiler --require-clean --tag v0.7.0
python tools/verify_windows_installer.py dist/PNC-Counter-0.7.0-Setup-x64.exe --setup-sam --expected-commit (git rev-parse HEAD)
```

For a MATLAB-free verification, run the second command on a separate Windows
machine with `--require-no-matlab`. The verifier checks for MATLAB and fails if
it finds a full installation. It installs into its own test folder, starts the
installed app with an isolated Python path, opens a public two-channel ND2 fixture,
analyzes it, checks CSV/JSON/image exports, and uninstalls the test copy.
It refuses to overwrite an existing PNC Counter installation at a different path.
Private biological images are not uploaded or committed.

The public fixture comes from the ND2 reader's test-data release; its upstream
SHA-256 and source are pinned in [smoke-sample.json](../installer/windows/smoke-sample.json).
It tests application functionality, not biological segmentation accuracy.

Keep a manually prepared release as a draft until the clean Windows check passes.
A draft is excluded from public website release lists. The tag workflow publishes
only after its checks succeed. Prior preview installers remain separate and are
not renamed to pretend they were built from the stable source.

For a future unpublished version, if a hosted build is temporarily unavailable,
run the same build locally and upload its outputs to a draft release targeting
the exact source commit. After updating the source version to 0.7.1, for example:

```powershell
gh release create v0.7.1 --target SOURCE_COMMIT --draft --title "PNC Counter v0.7.1" --notes-file dist/release-notes.md dist/PNC-Counter-0.7.1-Setup-x64.exe dist/SHA256SUMS.txt dist/build-info.json
```

## GitHub Actions and the website

The existing [Windows installer workflow](../.github/workflows/windows-installer.yml)
now builds on version-tag pushes and manual dispatch. A mismatched tag fails
before packaging. It reuses the same Inno Setup settings and pinned runtime/SAM
inputs. It verifies the installed app on a Windows runner without full MATLAB,
including CPU SAM setup and a real ND2 export. Only a successful verification
allows a release to be created. Manual runs prepare drafts; tag pushes publish
stable releases. Existing stable assets are never silently replaced on reruns.

For a future version, commit and push the source. Run **Windows installer**
manually to prepare its initial draft, or push a matching version tag for a
stable release once its candidate is verified.

To rebuild an existing tag using the latest workflow fixes, run the workflow
from `main` and set **release_tag** to that tag (for example, `v0.7.0`). The
workflow checks out the tagged source, records its actual commit, and attaches
verified outputs to a draft. It leaves the tag unchanged and does not publish
the draft. A published stable release such as v0.7.0 is protected: the Windows
workflow refuses to overwrite its assets. Leave this input blank to build the
selected branch instead, for an unpublished version.

The website should read GitHub Releases for `whyeo/pnc-counter`, exclude entries
with `draft` or `prerelease`, and show recent releases by publication date.
Select the newest available Windows and macOS download independently, so a
newer Windows-only release does not hide the latest compatible macOS release.
Use each asset's `browser_download_url` rather than reconstructing its versioned name.
The published v0.7.0 Windows links are:

- Release: `https://github.com/whyeo/pnc-counter/releases/tag/v0.7.0`
- Installer: `https://github.com/whyeo/pnc-counter/releases/download/v0.7.0/PNC-Counter-0.7.0-Setup-x64.exe`

After macOS publication, its DMG asset is
`PNC-Counter-0.7.0-macOS-arm64.dmg`. The website should show separate
**Windows (x64)** and **macOS (Apple silicon)** downloads only for assets that
actually exist in a published release, using each `browser_download_url`.

The installer is unsigned; code signing remains optional and independent of
tagging, checksums, and building on GitHub Actions.
