# Windows installer and analysis setup

1. Double-click `PNC-Counter-0.7.1-Setup-x64.exe` for v0.7.1.
2. Follow the installation pages.
3. Keep **Open PNC Counter and complete first-time analysis setup** selected.

For a newer release, use its matching versioned installer.
The installer includes private Python 3.12, Tk, and the base image tools.
It runs on 64-bit Windows 10/11.
You do not need system Python, Git, a compiler, or an administrator account.
The installer keeps PATH and other Python installations unchanged.

The stable application name is **PNC Counter**.
Version 0.7.0 introduced the 1.8x local enrichment default and native side-panel review.
Preview builds keep separate **PNC Counter Preview** names, shortcuts, and preferences.

## Upgrade or repair an existing installation

Run the downloaded installer.
It finds the registered installation of the same edition and shows its version and folder.

| Installed version | Installer action |
| --- | --- |
| Older | Ask to upgrade to the downloaded version. |
| The same | Ask to repair or reinstall the application files. |
| Newer | Stop. Use a matching or newer installer for repair. |
| No installation | Start normal first-time installation. |

Select **Yes** to continue or **No** to keep the existing installation.
Upgrade and repair reuse the existing folder, including a custom folder.
They keep preferences, downloaded models, and results.
Repair replaces application files.
Use **Set up / repair SAM** inside the application to repair PyTorch/SAM separately.

Preview installers maintain preview installations.
Stable installers maintain stable installations.
If the other edition is present, setup explains that it stays separate.
A machine-wide installation needs its matching installer and administrator.
A per-user installer does not replace it.

Silent deployment selects upgrade or repair automatically.
It still blocks a downgrade or an installation whose version cannot be identified.

## Set up the analysis engine

The wizard recommends CPU or a compatible NVIDIA GPU.
It explains the downloads and installs PyTorch and the pinned official Meta SAM 2.1 package.
It downloads the selected Tiny/Small model.
It then tests actual model execution before it saves a successful setup.

NVIDIA setup uses PyTorch 2.7.1, torchvision 0.22.1, and CUDA 12.8.
The wizard examines CUDA driver capability.
If the driver is unavailable or too old, the wizard gives a driver link, hardware recheck, and CPU option.
It does not install a driver.
A device change does not change the selected model or scientific thresholds.

If PyTorch reports a missing Windows DLL, use the wizard's Microsoft Visual C++ x64 runtime link.
Runtime repair can need administrator or IT assistance.
The application itself installs for the current user.

Initial PyTorch and model downloads need internet access.
GPU packages can use several gigabytes.
Setup can take several minutes.
The base application and bundled SAM package install offline.
Analysis works offline after engine setup.

If a download fails, open the details and saved log.
**Retry** continues with the pending private environment.
A failed setup keeps the previous working environment.

To defer installation, select **Set up later**.
To continue later, use **PNC Counter setup and repair** from the Start menu.
You can also select **Advanced settings → Set up / repair SAM**.
The application reuses saved setup on later launches.
After a driver change, use **Redetect hardware**.
Use setup and repair to install a different engine when necessary.
The wizard does not install experimental SAM 3.

## Files and installation limits

The default application folder is `%LOCALAPPDATA%/Programs/PNC Counter`.
Preferences, models, setup logs, and private environments use `%LOCALAPPDATA%/PNC Counter`.
Images and results stay at your selected paths.
Preview builds use the corresponding `PNC Counter Preview` folders.

Uninstall removes application files and shortcuts.
It keeps user files.
Old analysis environments remain because another window can still use them.
Close the application before you remove an old environment manually.

This build is unsigned.
Windows can show a publisher or SmartScreen prompt.
Code signing and a separate clean-Windows test remain release tasks.

The installer includes the README, changelog, manual-review guide, and this guide.
Saved review exports contain the threshold, manual decisions, and display-number-to-mask-ID mapping.

## Building the installer

Install the development dependencies in a Windows checkout.
Then run:

```powershell
python tools/build_windows.py --bootstrap-compiler
```

For a development preview, use a checkout with a `.dev` version.
Commit the source first, then run:

```powershell
python tools/build_windows.py --preview --require-clean --bootstrap-compiler
```

The v0.7.0.dev7 example creates `dist/preview/0.7.0.dev7/PNC-Counter-0.7.0.dev7-Preview-Setup-x64.exe`.
It also creates `SHA256SUMS.txt`, `build-info.json`, and `release-notes.md`.
Older preview files stay available.
A `.dev` preview cannot create a stable version tag.

You can install Inno Setup separately and supply `--inno "C:/Program Files (x86)/Inno Setup 6/ISCC.exe"`.
Use `--prepare-only` to prepare and test the private runtime without an installer compilation.
Only developers run the compiler bootstrap.

For the v0.7.0 release example, commit the source and add `--require-clean --tag v0.7.0`.
Use the matching tag for other versions.
The build records the source commit/tree and creates checksums, build information, and release notes.
GitHub Actions builds matching version tags and tests setup and ND2 exports before publication.
See [release preparation](releases.md).

The builder verifies pinned SHA-256 hashes for portable CPython, official SAM source, and the compiler.
Scientific packages use the validated version constraints.
The builder creates a pure Python SAM wheel with its optional CUDA extension disabled.
It includes small dependencies and original licenses.
It records runtime and wheel information and the installed-package inventory.

See [build-lock.json](../installer/windows/build-lock.json),
[constraints.txt](../installer/windows/constraints.txt), and
[pnc-counter.iss](../installer/windows/pnc-counter.iss).

Primary upstream documentation:
[portable CPython](https://github.com/astral-sh/python-build-standalone),
[PyTorch version commands](https://pytorch.org/get-started/previous-versions/),
[SAM installation](https://github.com/facebookresearch/sam2/blob/main/INSTALL.md), and
[Inno Setup](https://jrsoftware.org/inno-setup).
