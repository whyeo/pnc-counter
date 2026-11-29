# Versioned desktop releases

## v0.7.1

Version 0.7.1 selects Core ML setup by default on Apple silicon, with CPU fallback.
Build both platforms from the same source commit and matching tag.
Do not reuse or move the published v0.7.0 tag.
The current ad-hoc signed package does not need Apple signing secrets.
The user's Mac converts the verified checkpoint into Core ML models.
Do not commit downloaded models or substitute an unvalidated third-party conversion.

The macOS workflow tests relocated startup, CPU setup, Core ML conversion, and CPU parity.
If Core ML setup fails, it must complete actual CPU fallback setup and inference.
The report then identifies Core ML as unavailable and CPU fallback as passed.
It keeps the failure reason.
CPU fallback does not count as successful Core ML inference.
If neither engine path passes, the candidate fails.

Windows uses CPU/NVIDIA setup and ND2/export/maintenance tests.
Examine both platform reports before publication.
See the [Core ML guide](coreml-backend.md) for hardware requirements and test limits.
A version edit alone does not publish a release.
A matching tag push starts both builders.

## Historical v0.7.0 packaging

The published v0.7.0 Windows tag predates macOS packaging code.
Keep that tag and its published Windows assets unchanged.
The initial macOS package used a newer packaging commit.
Its own build information records that source.
Do not commit installers, downloaded models, or private images.

## Add the macOS package to the existing v0.7.0 release

This procedure describes the original v0.7.0 publication.
It requires source whose application version is 0.7.0.
A later-version checkout must use its matching release version instead.

1. Commit and push the macOS source and workflow to `main`.
2. Open **Actions → macOS app → Run workflow**.
3. Select the v0.7.0 packaging source branch.
4. Set **release_tag** to `v0.7.0`.
5. Leave **publish_assets** off for a candidate.
6. Examine the artifact, source information, and verification report.
7. Test Finder launch, ND2 analysis, and exports on a separate Mac.
8. Run the same source again with **publish_assets** selected.

The manual workflow must exist on GitHub's default branch before dispatch.
Make sure that the selected branch has not changed between candidate and publication runs.
The publication run appends five platform-specific assets.

The build uses the selected branch's source.
The `release_tag` input selects the release/version; it does not check out that tag.
The old v0.7.0 tag has no macOS builder.
Mac build information therefore records its actual commit/tree separately from Windows.
Do not describe both v0.7.0 packages as builds from the old Windows tag.

The workflow uses the Apple silicon `macos-15` runner.
The optional publication job uses `GITHUB_TOKEN` with `contents: write`.
It does not need a personal access token or Apple signing secret for an ad-hoc signed package.
Actions policies must permit the referenced actions and publication permission.

Publication rejects an immutable release or an existing macOS asset name.
It compares build and verification source identities and verifies the DMG hash.
It keeps Windows assets, the release body, and the tag unchanged.
If an upload stops partway through, examine the partial assets before another attempt.
The workflow does not overwrite them automatically.

After upload, add a macOS note to the release body.
Include Apple silicon, macOS 14+, engine setup, signing/notarization status, and actual packaging source.
The website can then find the DMG in the published asset list.
Before upload, it must show only downloads that exist.

Hugo creates the release list during the website build.
Build and deploy the website again after a DMG upload.
An asset upload to this repository does not push the separate website repository.

## Future releases built from one source commit

1. Update both application version definitions.
2. Commit both platform workflows with the source.
3. Create a new matching tag.
4. Push the branch and tag.

Example:

```powershell
git push origin main v0.7.1
```

The tag starts both platform builders.
Windows publishes after installation, ND2, and maintenance tests pass.
macOS produces a verified candidate artifact.
Append the macOS assets after the Windows release exists.
For matching source, dispatch the macOS workflow from the same tag or unchanged source commit.
This prevents two builders from trying to create one release at the same time.
Pushing `main` alone does not start the tag-only builders.
Do not move a published tag to different source.

## Release contract

| Item | Requirement |
| --- | --- |
| Stable tag | `vX.Y.Z`, matching `pyproject.toml` and package `__version__`. |
| Windows installer | `PNC-Counter-X.Y.Z-Setup-x64.exe`. |
| macOS disk image | `PNC-Counter-X.Y.Z-macOS-arm64.dmg`. |
| `SHA256SUMS.txt` | SHA-256 of the exact Windows installer. |
| `build-info.json` | Commit/tree, dirty state, compiler-independent runtime inputs, and installer hash. Record MATLAB `version: null` and build usage false. |
| `verification.json` | Actual installation, MATLAB inventory, ND2/export, and uninstall results. Do not predeclare success. |
| `maintenance-verification.json` | Isolated upgrade, repair, cancel, and user-data preservation results. |
| Release body | The three short release bullets from `release-notes.md`. |

macOS uses separate `macOS-arm64-SHA256SUMS.txt`, `macOS-arm64-build-info.json`,
`macOS-arm64-verification.json`, and `macOS-arm64-release-notes.md`.
Its report covers relocated startup and real CPU setup/inference.
For v0.7.1, it also records successful Core ML setup/parity or verified CPU fallback.
Windows ND2/export/maintenance evidence is separate.
The macOS package test does not establish full ND2 or biological accuracy.
See the [Core ML guide](coreml-backend.md) and [historical MPS benchmark](macos-performance.md).

The installers include Python/Tk, scientific image tools, and pinned official SAM code/dependencies.
First-time setup downloads PyTorch and verified model weights.
This is not a fully offline engine/model package.

## Local build and release preparation

Commit all source changes first.
The following historical v0.7.0 example uses a Windows developer checkout:

```powershell
python tools/build_windows.py --bootstrap-compiler --require-clean --tag v0.7.0
python tools/verify_windows_installer.py dist/PNC-Counter-0.7.0-Setup-x64.exe --setup-sam --expected-commit (git rev-parse HEAD)
```

Use the matching version for another release.
For a MATLAB-free test, run the verifier on a separate Windows machine with `--require-no-matlab`.
The verifier fails if it finds a full MATLAB installation.
It installs into a private test folder and starts the application with an isolated Python path.
It opens a public two-channel ND2 fixture, runs analysis, examines exports, and uninstalls the test copy.
It rejects an existing PNC Counter installation at a different path.
Private biological images are not uploaded or committed.

The public fixture comes from the ND2 reader's test-data release.
[smoke-sample.json](../installer/windows/smoke-sample.json) pins its source and SHA-256.
The fixture tests application operation, not biological segmentation accuracy.

Keep a manually prepared release as a draft until the clean-Windows test passes.
Public website lists exclude drafts.
Tag workflows publish only after their tests pass.
Keep older preview installers separate from stable installers.
Do not rename a preview to imply a stable-source build.

If a hosted build is temporarily unavailable, build an unpublished version locally.
Upload the results to a draft that targets the exact source commit.
Example after a version change to 0.7.1:

```powershell
gh release create v0.7.1 --target SOURCE_COMMIT --draft --title "PNC Counter v0.7.1" --notes-file dist/release-notes.md dist/PNC-Counter-0.7.1-Setup-x64.exe dist/SHA256SUMS.txt dist/build-info.json
```

## GitHub Actions and the website

The [Windows installer workflow](../.github/workflows/windows-installer.yml) accepts version-tag pushes and manual dispatch.
A mismatched tag fails before packaging.
The workflow uses the same Inno Setup settings and pinned runtime/SAM inputs.
It verifies CPU SAM setup and a real ND2 export without full MATLAB.
Only successful verification permits release creation.
Manual runs prepare drafts; tag pushes publish stable releases.
Reruns do not silently replace published stable assets.

For a new version, push the source first.
Run **Windows installer** manually for a draft, or push a matching tag after candidate verification.

To rebuild an existing tag with a newer workflow, dispatch from `main` and set **release_tag** to that tag.
For example, `v0.7.0` selects the tagged source.
The workflow records the actual commit and adds verified outputs to a draft.
It keeps the tag unchanged and leaves the draft unpublished.
A published stable release is protected against asset replacement.
Leave **release_tag** blank to build the selected branch for an unpublished version.

The website must read GitHub Releases for `whyeo/pnc-counter`.
Exclude `draft` and `prerelease` entries.
Order recent releases by publication date.
Select the newest Windows and macOS downloads separately.
Thus, a newer Windows-only release does not hide the latest macOS download.
Use each asset's `browser_download_url` instead of reconstructing its filename.

Published v0.7.0 Windows links:

- Release: `https://github.com/whyeo/pnc-counter/releases/tag/v0.7.0`
- Installer: `https://github.com/whyeo/pnc-counter/releases/download/v0.7.0/PNC-Counter-0.7.0-Setup-x64.exe`

The published macOS asset name is `PNC-Counter-0.7.0-macOS-arm64.dmg`.
Show separate **Windows (x64)** and **macOS (Apple silicon)** downloads only when their published assets exist.
Use each asset's `browser_download_url`.

The Windows installer is unsigned.
Code signing is a separate task from tagging, checksums, and GitHub Actions builds.
