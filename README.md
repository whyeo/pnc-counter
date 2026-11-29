# PNC Counter

PNC Counter finds nuclei and counts cells with perinucleolar compartments (PNCs).
It reads Nikon ND2 files and multichannel TIFF files.
SAM finds the nucleus boundaries.
The local enrichment method compares PNC-marker intensity with the surrounding nucleoplasm.

**Version 0.7.1.** The default local enrichment threshold is **1.8x**.
Review the automatic results before you use the counts.

This guide describes the current application.
See the [changelog](CHANGELOG.md) for version history.
See the [technical methods guide](docs/methods-v0.7.0.md) for the v0.7.0 enrichment algorithm and manuscript examples.

## Terms

| Term | Meaning in this application |
| --- | --- |
| Nucleus | The counted object. Nucleus counts are a proxy for cell counts. |
| Mask | The image pixels assigned to one nucleus. |
| Candidate PNC | A proposed image region that needs measurement and review. |
| Local enrichment | The central raw-intensity median divided by the local reference median. |
| Checkpoint | The file that contains trained model weights. |
| CPU fallback | CPU setup or selection when a verified Core ML engine is unavailable. |
| Revision | A separately saved analysis with review changes. |

## Install on Windows

Download **PNC-Counter-0.7.1-Setup-x64.exe** from
[GitHub Releases](https://github.com/whyeo/pnc-counter/releases) when the verified build is available.
Each platform publishes after its required checks pass.

1. Double-click the installer.
2. Follow the installation pages.
3. Open **PNC Counter** from the Start menu.
4. Complete the first-time analysis setup.
5. Select CPU or a compatible NVIDIA GPU.
6. Add your images and start the analysis.
7. Adjust the 1.80x threshold if necessary, then review the results.

The installer includes Python.
You do not need a separate Python installation or terminal commands.
The first-time setup installs PyTorch/SAM and downloads the selected nucleus model.
This step needs internet access and can take several minutes.
The application saves the setup for later use.

To review saved results before engine setup, select **Set up later**.
To install the engine later, select **Advanced settings → Set up / repair SAM**.
See the [Windows installation guide](docs/windows-installer.md) for more information.

The default installation folder is `%LOCALAPPDATA%\Programs\PNC Counter`.
Run the installer again to upgrade or repair the same edition:

- An older installed version gives an **Upgrade** prompt.
- The same installed version gives a **Repair** prompt.
- A newer installed version stops the installation.
- Select **No** to cancel.

Upgrade and repair keep the installation folder, preferences, models, and results.
Repair replaces application files.
Use **Set up / repair SAM** to repair the analysis engine.
Stable and preview editions have separate installations.
The stable application does not copy preview preferences automatically.

## Install on macOS

Download **PNC-Counter-0.7.1-macOS-arm64.dmg** from
[GitHub Releases](https://github.com/whyeo/pnc-counter/releases) when the macOS asset is available.
The **macOS app** workflow builds this disk image for Apple silicon and macOS 14 or later.

1. Open the DMG.
2. Drag **PNC Counter** to Applications.
3. Eject the disk image.
4. Open the application from Applications.
5. Complete the SAM setup wizard.

**Core ML is the default setup choice. CPU is the fallback.**
Setup converts the selected SAM 2.1 Tiny/Small checkpoint to FP32 Core ML models.
It compares a real Core ML prediction with CPU before it saves the engine.
If installation, conversion, or verification fails, setup automatically installs and tests the CPU engine.
You can also select CPU directly.

An existing CPU installation keeps its working engine.
To change to Core ML, select **Advanced settings → Set up / repair SAM**.
Python and Tk are included.
The package uses ad-hoc signing and does not have Apple notarization.
See the [macOS guide](docs/macos-installer.md) for installation and build instructions.

Auto mode uses a verified Core ML model when the matching model and runtime are available.
Otherwise, Auto mode selects CPU before analysis.
Core ML does not use PyTorch MPS.
The tested MPS engine produced different masks from CPU on the supplied ND2 images.

On the tested Apple M1, Core ML produced exactly the same candidate masks as CPU.
**On the Apple M1 test device**, warm Core ML segmentation was approximately **1.6–1.8× faster than CPU on the same device**.
This used the normal 32×32 prompt density.
These small tests do not establish performance on every Mac or image.
See the [sample benchmark](docs/coreml-performance.md), [Core ML guide](docs/coreml-backend.md), and
[historical MPS benchmark](docs/macos-performance.md).
The [release guide](docs/releases.md) describes builds for both platforms from one source commit.
The published v0.7.0 assets and tag stay unchanged.

## Analyze and review images

1. Open **PNC Counter**.
2. Complete engine setup if the application requests it.
3. Drag images or a folder into the window, or select **Add images** / **Add folder**.
4. Examine the DAPI and PNC channel previews.
5. Make sure that the channel, time, and position selections are correct.
6. Select the output folder.
7. Select **Analyze images**.
8. Open a completed result.
9. Examine the nuclei, candidate PNCs, and automatic results.
10. Adjust the enrichment threshold and correct individual results as necessary.
11. Select **Save review** to create a new revision.

Filenames appear before processing starts.
Counts appear when processing finishes.
Generic channel names can require a one-time confirmation.
The input preview and analysis use the same selected maximum projection.
Display contrast changes the view only.
It does not change the measured intensities.

Model, acquisition, calibration, and protocol controls are under **Advanced settings**.

## Adjust the local enrichment threshold

The review window has a **Local enrichment threshold** slider and a numeric value.
The default is **1.80x**.

| Adjustment | Expected effect |
| --- | --- |
| Lower the threshold | More candidates and cells can become PNC-positive. |
| Raise the threshold | Fewer candidates and cells become PNC-positive. |
| Reset to 1.8x | Restore the default threshold. |

The method measures median raw intensity in a candidate's central **3x3 pixel neighborhood**.
It divides that value by the median intensity in a reference ring inside the nucleus.
A nucleus is PNC-positive if at least one eligible candidate meets the threshold.
The method uses physical calibration when available.
Saved results identify pixel-scale fallback and reference-support warnings.

Threshold changes use the prepared measurements and nucleus geometry.
They do not run SAM again.
Counts and overlays update after a short pause.
Examine flagged references and other bright structures before you accept the counts.

Select **Advanced → Use for next analysis** to reuse the protocol for later images.
Saved results contain the method and threshold.
An older analysis keeps its saved protocol until you change it.
Existing preferences also keep their selected protocol.
To change an existing setup, select **Local enrichment**, then **Use for next analysis**.

## Correct individual results

Select **Review results** or **Open saved analysis**.
A saved analysis contains the images and masks needed for review.
You do not need SAM or the original ND2 file to review it.

The image automatically fits the review canvas when the window opens.
Use **Fit image** to restore that view after zoom or pan changes.

- Select a nucleus to examine its automatic result and flags.
- Use **PNC+**, **PNC−**, or **Auto** to set its PNC status.
- Use **Exclude nucleus** to remove an unsuitable segmentation from the counts.
- Use **Checked & next** after you examine a result.
- Add a missed nucleus or correct an incorrect boundary.
- Split touching nuclei, merge fragments, or reject an unsuitable detection.
- Use Undo or Redo as necessary.
- Save a **new revision** when the review is complete.

A PNC-negative nucleus stays in the denominator.
An excluded nucleus does not.
Manual PNC decisions take priority over automatic threshold results.
A new revision keeps the original analysis and records geometry, threshold, decisions, and correction history.

**Add nucleus**, **Edit outline**, and **Undo** stay above the image.
**Finish/Cancel** appear while you draw.
**More actions** contains split, merge, delete, notes, and flags.
**Advanced** contains method settings and technical measurements.

Nucleus numbers run from left to right within approximate rows, then from top to bottom.
Every export maps display numbers to internal mask IDs.
Threshold, PNC-status, and exclusion changes keep the same numbers.
Geometry changes can change the spatial order.
Each revision saves its own number-to-ID mapping.
See the [manual review guide](docs/manual-review.md) for more information.

## Install and launch from source

The base application needs **Python 3.10 or later**.
SAM analysis of new images also needs a compatible PyTorch/SAM engine and downloaded model weights.

In Windows PowerShell, run these commands from the repository folder:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install --upgrade pip setuptools wheel
.venv\Scripts\python.exe -m pip install -e .
.venv\Scripts\pnc-counter.exe
```

On macOS or Linux, use `.venv/bin/python` and `.venv/bin/pnc-counter`.
A Linux desktop can also need the system Tk package.
The macOS GitHub Actions package includes Python and Tk.
See the [macOS installation and build guide](docs/macos-installer.md).
It includes guided CPU and Core ML setup for macOS 14 or later.

The base package uses NumPy, SciPy, scikit-image, nd2, tifffile, Pillow, and Tkinter.
Deep-learning packages and model weights are separate.
CPU processing is available.
A compatible accelerator can reduce segmentation time.

### Set up SAM for a source installation

SAM 2.1 Tiny is the default nucleus model.
This CPU setup example uses a compatible Python environment:

```powershell
.venv\Scripts\python.exe -m pip install torch==2.5.1 torchvision==0.20.1 --index-url https://download.pytorch.org/whl/cpu
.venv\Scripts\python.exe tools/setup_sam2.py --install --model tiny
```

The script installs official SAM 2 source and downloads the selected checkpoint.
This source-install procedure needs Git.
For NVIDIA processing, install a compatible PyTorch version with CUDA.
Models stay on the local computer.
Analysis can run offline after setup.
Keep the same nucleus model when you compare PNC thresholds.

The application saves hardware detection results and preferences between launches.
After a driver or hardware change, use **Advanced settings** to detect hardware again or change the model.
Development builds use separate **PNC Counter Preview** preferences.

### Windows setup builds

The installer includes the base Python application.
The first-run wizard installs the engine and tests the selected model.
Installer users can use this wizard instead of the source commands above.

Version-tag builds produce the installer, SHA-256 checksum, source record, and installation test results.
See the [Windows build guide](docs/windows-installer.md).

## Batch command line

The command-line interface uses the same analysis settings as the desktop application.
Run `nucleus-analysis --help` for all options.
This example uses an installed SAM checkpoint:

```powershell
nucleus-analysis path/to/images --recursive --output results --backend sam2 --sam2-model tiny --checkpoint models/sam2.1_hiera_tiny.pt --device cpu --pnc-mode enrichment --pnc-enrichment-threshold 1.8
```

Use a protocol JSON file to transfer the same method, threshold, and acquisition settings between batches.

## Results

Each image has a separate results folder.

| Output | Purpose |
| --- | --- |
| `nuclei.csv` | Measurements, automatic results, and review information for each nucleus. |
| `nucleus_numbering.csv` | Display number, persistent mask ID, row, and centroid. |
| `spots.csv` | Candidate PNC measurements for methods that produce them. |
| `visualization.png` | Image overlays for examination. |
| `analysis.json` | Saved settings and source information for the analysis. |
| Saved images and nucleus masks | Data for review and new measurements without another segmentation run. |

Batch results also contain a summary and a separate record of failed inputs.
Saved reviews use new folders and keep the original results.

## Interpretation

The 1.8x threshold is an adjustable starting point for human-reviewed counts.
It is not a calibrated probability or a measured 95% accuracy result.
Artifacts, structured staining, weak signal, saturation, and insufficient local references can change the results.
Examine positive and negative examples with their raw images.
Sample-folder names do not establish the identity of each cell.

A PNC-threshold change does not correct an incorrect nucleus boundary.
Examine segmentation and PNC status as separate decisions.

## Development

```powershell
python -m pip install -e ".[dev]"
python -m pytest
python -m ruff check .
```

Keep private images under `pnc_counting/testfiles/`.
An additional nested `testfiles/` folder is permitted.
Git ignores these files and benchmark outputs under `validation/local/`.
See [.gitignore](.gitignore).

The [progress tracker](docs/v070-progress.md) records implementation and local acceptance results.
See [CHANGELOG.md](CHANGELOG.md) for historical changes and experiments.

## License

[MIT](LICENSE).
