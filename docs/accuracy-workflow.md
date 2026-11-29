# Accuracy, calibration, review queues, and PNC spots

This guide describes reference sets, border rules, review queues, and the separate spot-count method introduced in v0.4.
These tools help with an accuracy study.
MATLAB and SAM outputs are not independent human reference annotations.
The current default PNC method is local enrichment.
The pixel and spot methods below are separate protocols.

## 1. Build a verified reference set

1. Open an analysis in the correction window.
2. Examine the DAPI and PNC signals.
3. Correct boundaries, reject false detections, and add missed nuclei.
4. Use **More actions → Reviewer / note** to record your name and reasons.
5. Select **PNC+** or **PNC−** for a manual decision if necessary.
6. Select **Checked & next** after you examine the geometry and PNC result.
7. Resolve all flags before reference export.

The automatic PNC result remains available.
You can confirm several selected nuclei after you examine them.
Geometry edits, manual PNC changes, and recorded setting changes require verification again.
To confirm an empty field, select no nuclei and use the same confirmation control.

To register the field:

1. Select **Add verified reference**.
2. Select a reference-set folder.
3. Assign a **validation** or **test** split.
4. Enter a specimen/acquisition group.

Keep fields from one specimen/group in one split.
Tune settings on validation fields.
Evaluate the test set only after you select the settings.
Use group names that identify the experiment's actual independent samples.
The application cannot infer specimen relationships.

Export requires a reviewer name, confirmation of every detection, and no unresolved flags.
It creates a complete review revision and registers it in `manifest.json`.
Image hashes prevent duplicate registrations.
If you change a registered annotation, create a new reference-set version.

Generate predictions with the same border protocol.
Then run:

```powershell
nucleus-benchmark references/manifest.json results/model-run --split test --output benchmark.json
# Equivalent from a checkout:
python tools/benchmark.py references/manifest.json results/model-run --split test --output benchmark.json
```

The evaluator matches saved projection content without raw files.
It excludes manually reviewed outputs from prediction discovery.
It requires exactly one prediction per image.
It rejects damaged references, group overlap between splits, missing or ambiguous predictions, and different border rules.

Reports contain:

- One-to-one instance precision, recall, and F1.
- Weighted matched IoU, with `--iou` default 0.5.
- Nucleus-count MAE and PNC-positive-count MAE.
- Percentage MAE in **percentage points**.
- Signed image errors, matched IDs, settings, and source hashes.

End-to-end PNC metrics count unmatched positive predictions as false positives.
They count unmatched positive references as false negatives.
Incorrect PNC decisions on matched nuclei also reduce the metrics, even if total counts agree.

Undefined metrics use JSON `null`.
Two empty fields add zero count error.
They do not create an artificial percentage or perfect F1.
Biological accuracy needs human references.
Synthetic reports test software behavior only.

Headless registration is also available:

```python
from nucleus_analysis import ReviewSession
from nucleus_analysis.benchmark import add_reference

review = ReviewSession.open("results/review-revision")
# Explicit review/confirmation must already be complete; no automatic labelling.
add_reference(review, "references", split="test", group="specimen-01")
```

## 2. Border rules and physical nucleus area

Open **Advanced settings → Nuclei / PNC / Acquisition**.
The border policy is `include` or `exclude`.
The legacy default is `include`.
A nucleus touches the border if any pixel is inside the configured inclusive margin.
A zero margin identifies the outermost row or column.

An excluded nucleus keeps its ID, geometry, and measurements.
It does not enter the denominator or positive count.
Exports record `TouchesBorder`, `ExcludedByBorder`, and quality/manual rejection separately.
Manual acceptance does not change the border protocol.

Set both minimum and maximum nucleus areas in **µm²** to replace automatic pixel-area limits.
Pixel size comes from calibrated ND2 or OME-TIFF metadata.
Explicit X/Y micrometer sizes take priority, including for non-square pixels.
Plain TIFFs without calibration need explicit sizes.
Missing calibration gives an error instead of an assumed scale.
Exports include `Area_um2` when calibration is known.

```powershell
python -m nucleus_analysis data --checkpoint models/sam2.1_hiera_tiny.pt --border-policy exclude --min-nucleus-area-um2 50 --max-nucleus-area-um2 600
# If metadata has no calibration, also provide both:
# --pixel-size-x-um 0.1 --pixel-size-y-um 0.1
```

The numerical limits above are examples.
They are not validated limits for every cell line.
Manual polygons bypass automatic area limits.
The review queue identifies objects outside those limits.
Border rules still apply to manual geometry.

Border and PNC-mode changes can reuse segmentation caches.
Physical-area changes invalidate caches through the effective pixel limits.

## 3. Prioritized review queue

Use the side-panel filters **all**, **unreviewed**, **uncertain**, **flagged**, or **rejected**.
Use the review navigation controls to select and center the next object.
Priority order is flags, border objects, near-threshold PNC measurements, unusual area/shape, and exclusions.
Confirmed objects leave the unreviewed and uncertain queues.
The panel shows the reason beside the selected nucleus.

Queue priorities are heuristics, not calibrated confidence probabilities.
Current caches do not retain SAM confidence scores.
The pixel-method threshold margin defaults to three pixels and is adjustable.
Spot mode gives priority to measurements exactly at the spot-count threshold.
Notes, reviewer identity, manual PNC decisions, and confirmation remain in the CSV and checksummed review document.

## 4. Separate candidate PNC spot mode

Select `pnc_mode=spots` in the options dialog or CLI.
The legacy pixel protocol uses `positive_threshold` as a pixel count.
Spot mode instead uses its own `min_spot_count`.
The current default local-enrichment protocol is separate from both methods.

```powershell
python -m nucleus_analysis data --checkpoint models/sam2.1_hiera_tiny.pt --pnc-mode spots --min-spot-count 1 --spot-min-area 3 --spot-max-area 500 --spot-min-distance 3
```

The detector thresholds the PNC projection.
It separates touching foreground components with distance watershed, then filters candidates by pixel area.
Optional Gaussian background subtraction uses `spot_background_sigma`.
Its default is zero/off.
It occurs before thresholding and affects spot mode only.
Spot area and spacing currently use pixels.

Each spot receives one assignment through a foreground point nearest its centroid.
That point must be inside an accepted nucleus.
At an overlap, the smallest accepted nucleus receives the spot.
Outside spots remain in exports with `NucleusID=0`.
They do not contribute to positive status.
Manual PNC decisions remain explicit overrides.

Outputs keep positive-pixel measurements and add `NumberPNCSpots`, `spots.csv`, and `pnc_spots` labels in NPZ.
The canvas and exported PNG show spot centers.
The CSV records area, one-based centroid, assignment anchor, and nucleus ID.

This method finds **candidate puncta**.
It is not a biologically validated PNC detector.
Noise, diffuse signal, other structures, merged puncta, and projection can affect counts.
Examine representative fields and independent test data before you adopt a new positive-status rule.
Synthetic tests cover isolated/touching spots, size/noise filters, unique assignment, optional background subtraction, manual decisions, and saved-review consistency.
