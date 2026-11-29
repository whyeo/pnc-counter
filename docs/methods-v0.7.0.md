# PNC Counter v0.7.0: technical methods and manuscript text

This guide describes the v0.7.0 local-enrichment protocol.
Its algorithm identifier is `raw-3x3-median-local-ring-v1`.
Read it with the [user README](../README.md).
The reference implementation is the [v0.7.0 source](https://github.com/whyeo/pnc-counter/tree/v0.7.0),
commit `13234c713e04aad0c76c72538d16bff8954f65f3`.
Version 0.7.1 keeps this PNC method and adds a macOS engine option.
See the [Core ML guide](coreml-backend.md) for that engine and its verification limits.

The program counts PNC-positive and PNC-negative **nuclei** as a proxy for cells.
It does not segment whole cells.
Pretrained SAM finds nucleus boundaries.
Deterministic candidate extraction and a local raw-intensity ratio identify candidate PNCs.
The program does not train a PNC classifier or use SAM to identify PNCs.

## Text to adapt for a manuscript

Use the example below only if it describes your actual analysis.
Change the version, threshold, model, and processing description when your settings differ.
Saved preferences and imported protocols can replace defaults.
The manuscript examples keep conventional scientific wording.

> Images were analyzed using PNC Counter v0.7.0
> (https://github.com/whyeo/pnc-counter), using its local-enrichment protocol.
> For each selected acquisition, maximum-intensity projections were formed along
> the Z axis for the nuclear and PNC-marker channels. The nuclear projection was
> linearly rescaled to 8-bit intensity and segmented using pretrained SAM 2.1
> Tiny weights, without additional model training. PNC candidates were proposed
> within retained nuclear masks using Gaussian filtering, local-maximum detection
> and marker-controlled watershed partitioning. Candidate geometry was fixed
> before applying the enrichment threshold. For eligible candidates, local
> enrichment was calculated as the median raw PNC-marker intensity in a 3 × 3
> pixel window centered on the candidate seed, divided by the median raw
> intensity in a surrounding annulus restricted to the eroded nuclear mask.
> Annulus dimensions followed image calibration when available, with a documented
> pixel-scale fallback. Candidates required at least 64 reference pixels and a
> positive finite reference median. A retained nucleus was automatically called
> PNC-positive if at least one eligible candidate had local enrichment ≥1.8;
> otherwise it was called negative. PNC-positive percentage was calculated as
> 100 times the number of positive nuclei divided by the total number of included
> positive and negative nuclei.

Describe the review that you actually performed.
For example:

> Nuclear boundaries and PNC assignments were inspected by [reviewer(s)] using
> [review procedure]. [Corrections and exclusion criteria] were applied, and
> reviewed results were saved as separate revisions. The final enrichment
> threshold was [value or prespecified rule] and was [held constant across the
> comparison / varied as described].

Also report the specimen/cell line, PNC marker, staining, microscope, objective, and acquisition settings.
Include pixel size, Z sampling, sampling strategy, biological replicates, and statistical analysis.
The software version cannot supply these experiment-specific details.
Cite SAM 2 with PNC Counter; see [citations](#citations).

## Algorithm

### 1. Select channels and form projections

The program reads ND2 files with `nd2` and TIFF files with `tifffile`.
It processes the selected time and position separately.
The user assigns nuclear and PNC channels explicitly.
For raw nuclear intensity D and marker intensity I:

```text
Dmax(y,x) = max_z D(z,y,x)
Imax(y,x) = max_z I(z,y,x)
```

A single plane is a special case of this projection.
The nuclear maximum projection uses its minimum and maximum to scale intensities to 0–255.
Rounding uses the nearest integer, with halves upward.
A constant nuclear projection becomes zero.
The marker projection keeps the input intensity scale.
Display contrast does not change these measurements.

Local enrichment is a **2D projection method**.
It does not require persistence across Z planes or a fitted 3D object.
It does not subtract camera offset, normalize exposure, or calibrate against external negative controls.
Projection can combine signals from different depths.
Consider this effect during review.

### 2. Segment nuclei

The program repeats the nuclear projection across three RGB channels.
It sends that image to the SAM 2 automatic mask generator with SAM 2.1 weights.
Tiny is the default model.
Report any other selected backend or model.
The loader uses `apply_postprocessing=False`.
The generator uses `min_mask_region_area=0` and uncompressed run-length output.
Other generator options use the pinned SAM source defaults.

The program filters generated masks by the configured nucleus-area range.
Initial analysis considers masks in ascending area order.
It suppresses a mask if its overlap with already accepted pixels exceeds the configured fraction.
Quality rejection and border exclusion use the selected protocol.
The default has no quality classifier and includes border-touching nuclei.
Users can correct masks during review.

Nucleus settings are separate from PNC enrichment.
A PNC-slider change does not run SAM again or correct a nucleus boundary.

### 3. Propose candidate regions

The program extracts candidates separately inside each included nucleus.
At an overlap, the smaller mask owns the pixels.
Mask ID resolves equal-area ties.
The background and residual-width estimates below belong to candidate **proposal**.
They are separate from the final annular enrichment measurement.

Let p_x and p_y be pixel sizes in micrometers per pixel.
The per-axis Gaussian standard deviations are:

```text
small sigma_i = clip(0.10 / p_i, 0.5, 4)
broad sigma_i = clip(1.50 / p_i, 4, 40)        i ∈ {x,y}
```

Without calibration, small sigma is 0.9 pixels and broad sigma is 10 pixels on both axes.
Explicit X/Y pixel sizes take priority over metadata.

A one-pixel erosion defines the interior reference region.
If fewer than eight pixels remain, the proposal uses the full mask as its reference.
The trimmed reference mask W includes raw intensities from the 20th through 80th percentiles.
Its median is the nuclear reference b.
Normalized Gaussian filters exclude intensity and weight from pixels outside their weight mask:

```text
S = G_small(Imax × M) / G_small(M)
B = G_broad(Imax × W) / G_broad(W)
R = S − B                                  within the owned nuclear mask M
```

For either filter, weight ≤1e−9 uses b as a fallback.
Gaussian boundaries use zero extension.
Epsilon is the larger of 1e−6 times nuclear maximum intensity and 1e−12.
The proposal normalizer is max(b, epsilon).

Residual width w is 1.4826 times the median absolute deviation of Imax − S in the interior reference.
Epsilon is its lower bound.
This estimates reference variation; it does not measure calibrated instrument noise.

The program finds local maxima of positive R with the configured minimum separation.
The default is 3 pixels.
It uses scikit-image's `peak_local_max` without border exclusion.
Seeds must meet this condition:

```text
R(seed) ≥ max(w, 0.005 × normalizer)
```

Marker-controlled watershed of −R partitions the nucleus where R ≥ max(0.25w, 0.001 × normalizer).
Each partition keeps the seed-connected, 8-connected region above its growth limit.
That limit is the larger of the growth floor and 15% of the seed response.
This fixed region is the candidate support.
Only regions with **at least 3 pixels** enter the raw-ratio measurement.
Other peaks can remain in the export as discarded proposals.

A lower enrichment threshold cannot recover a location absent from the prepared proposals.
Other protocols use configurable `spot_min_area`, `spot_max_area`, `min_spot_count`, and sensitivity settings.
Those settings do not replace this protocol's fixed area eligibility and one-candidate rule.

### 4. Measure raw local enrichment

For seed c, central window C_c contains the nine raw pixels in its 3 × 3 neighborhood.
Reference A_c contains integer pixel offsets that meet:

```text
12 ≤ sqrt((delta_y / small_sigma_y)^2 + (delta_x / small_sigma_x)^2) ≤ 20
```

Offsets must be inside the image and the **one-pixel-eroded selected nuclear mask**.
Erosion uses SciPy's default cross-shaped neighborhood.
The reference is an annulus, not a percentile-trimmed or whole-nucleus median.
It does not remove other bright candidates.
Pixels owned by another overlapping mask can remain if they meet the selected mask's annulus/interior rule.
Those pixels produce an overlap warning.

If neither small sigma is clipped, inner and outer radii are approximately 1.2 and 2.0 micrometers.
Pixel-scale fallback uses radii of 10.8 and 18 pixels.
Discrete rings can have different sample counts at different calibrations and boundaries.

```text
E_c = median(Imax[C_c]) / median(Imax[A_c])
```

A candidate is eligible only when all these conditions are true:

- All nine central pixels are inside, and owned by, the selected nucleus.
- The seed has the same owner.
- The annulus has at least 64 pixels.
- The reference median is finite and greater than zero.

An ineligible candidate has no measured enrichment ratio and cannot pass the threshold.
The export also records the raw 3 × 3 peak.
The **median**, rather than that peak, determines E_c.
Reference variation is 1.4826 × MAD of ring samples.
It is not the ratio divisor.
`ProposalScore` records the integrated proposal score, not final enrichment.

The reference samples form eight angular sectors.
Fewer than four samples in any sector produces a one-sided-reference warning.
Other warnings identify missing calibration, another mask owner, and fewer than three diagnostic raw-support pixels.
These warnings **do not reject an otherwise eligible candidate**.
The flags are not a complete artifact or saturation screen.

### 5. Classify and review nuclei

An eligible candidate passes when E_c ≥ T.
The default T is **1.8**, with an inclusive comparison.
Each selected candidate receives one nucleus assignment.
Its anchor is the support pixel nearest the support centroid.
If several included nuclei contain that anchor, the smallest nucleus receives the candidate.
A nucleus is automatically positive if it has at least one assigned passing candidate.
`PNCEnrichment` records its largest eligible candidate ratio.

An included nucleus without a passing candidate is automatically negative.
This includes nuclei with no candidate or unsupported references.
Examine `no_candidate` and `unsupported` status before you interpret a negative result as biological absence.
Nucleus-level flags describe the highest-scoring eligible candidate.
Examine the full candidate table for flags on other candidates.

The slider reuses fixed candidate geometry and raw measurements.
A nucleus-geometry edit requires new measurements.
Manual positive or negative decisions take priority over automatic results.
Exclusion removes a nucleus from the denominator.
A PNC-negative decision keeps it in the denominator.

```text
PNC-positive percentage = 100 × N_positive / (N_positive + N_negative)
```

If no nuclei are included, percentage is undefined and the export uses null.
A saved review creates a new revision.
It keeps the original analysis, masks, settings, manual decisions, and correction history.

## Parameters to report

The table gives fresh `AnalysisConfig` defaults.
It does not describe every saved analysis.
Use the actual configuration from the final reviewed export.

| Parameter | v0.7.0 default / behavior |
| --- | --- |
| PNC protocol / threshold | `enrichment` / 1.8, inclusive |
| Nuclear backend / model | `sam2` / SAM 2.1 Tiny |
| SAM point density / batch size | 32 per side / 16 per batch |
| SAM predicted-IoU / stability cutoffs | 0.7 / 0.95 |
| Nuclear area range | 5,000–50,000 pixels, inclusive; optional physical-area limits replace these for generated masks |
| Application overlap suppression | Suppress when overlap fraction >0.1 |
| Quality filter / border policy | `none` / `include`, margin 0 pixels |
| Nuclear / PNC channel indices | 0 / 1, zero-based; confirm marker assignment |
| Time / position indices | 0 / 0, zero-based |
| Candidate minimum separation | `spot_min_distance=3` pixels |
| Candidate area eligibility | At least 3 pixels; fixed for local enrichment |
| Raw central measurement | 3 × 3 median at the proposal seed |
| Local reference | Eroded in-nucleus annulus, 12–20 small-sigma units |
| Reference eligibility | At least 64 samples and positive finite median |
| Per-nucleus rule | At least one eligible assigned candidate with ratio ≥ threshold |

## Reproducibility and data for a paper

Keep the raw images and **final reviewed analysis folder**.
Also keep the versioned installer/source and its checksum.
Use these exports:

| File | Relevant information |
| --- | --- |
| `analysis.json` | App/dependency versions, protocol configuration, selected acquisition metadata, algorithm identifier and segmentation provenance |
| `nuclei.csv` | Per-nucleus automatic/final calls, manual override, exclusion, maximum enrichment and measurement status |
| `pnc_candidates.csv` | All exported proposals, raw-window/ring measurements, eligibility, flags and proposal diagnostics |
| `spots.csv` | Passing candidates and their assigned nucleus IDs |
| `nuclei_masks.npz`, `images.npz` | Saved masks and measured projections for review/replay |
| `nucleus_numbering.csv` | Spatial display numbers mapped to persistent mask IDs |
| `visualization.png` and review records | Inspection overlay and, for reviewed revisions, correction history |

Ordinary CSV centroids use one-based X/Y pixels.
Candidate `SeedY`/`SeedX` use zero-based array coordinates.
`AnchorPixel` is a zero-based, row-major flat index.
Use `MaskID` to join nucleus records within a revision.
Geometry changes can alter display order and spatial numbers.

Record the checkpoint name, SHA-256, SAM source revision, processing device, and runtime versions.
The project pins SAM revision `2b90b9f5ceec907a1c18123530e92e794ad901a4`.
Tiny checkpoint `sam2.1_hiera_tiny.pt` has expected SHA-256
`7402e0d864fa82708a20fbd15bc84245c2f26dff0eb43a4b5b93452deb34be69`.
Verify the actual installation, especially for custom source setups.
Installer, setup, and cache records add information to the analysis export.
One export file does not necessarily contain all environment details.

This batch command uses the default local-enrichment decision:

```powershell
nucleus-analysis path/to/images --recursive --output results --backend sam2 --sam2-model tiny --checkpoint models/sam2.1_hiera_tiny.pt --device cpu --pnc-mode enrichment --pnc-enrichment-threshold 1.8 --save-config protocol.json
```

A protocol export contains settings.
It does not contain the model or replace original images.
Report the common threshold or actual threshold-selection rule for each comparison.
For biological groups, report image-level counts and biological replicates.
Pooled nuclei alone do not establish independent biological replication.
The application calculates counts and percentages, not statistical significance.

## Interpretation and validation scope

The 1.8 threshold is a starting point for human-reviewed counts.
It is not a calibrated biological probability or an established 95% accuracy result.
Local ratios reduce dependence on overall brightness.
They do not guarantee independence from staining, exposure, camera offset, saturation, or reference composition.
Multiplicative rescaling preserves a fixed ratio only without clipping or quantization effects.
Candidate extraction can still change with image changes.

A bright non-PNC structure can pass.
A weak PNC or a PNC outside the proposals can be missed.
A reference ring can contain other structures or have poor angular coverage.
Candidate supports are algorithmic proposal regions, not validated PNC boundaries.
Do not present their pixel areas as validated PNC sizes.

Pretrained SAM weights and software tests do not establish classification accuracy for a new experiment.
Report study-specific comparisons with reviewed annotations separately from this algorithm description.

## Citations

Cite the actual software version and repository.
Example for v0.7.0:

> PNC Counter, version 0.7.0. https://github.com/whyeo/pnc-counter/tree/v0.7.0.
> Source commit 13234c713e04aad0c76c72538d16bff8954f65f3. Accessed [date].

For the default nucleus model, cite Ravi et al., *SAM 2: Segment Anything in Images and Videos* (2024),
[arXiv:2408.00714](https://arxiv.org/abs/2408.00714).
Identify the [official SAM 2.1 checkpoint/source](https://github.com/facebookresearch/sam2/tree/2b90b9f5ceec907a1c18123530e92e794ad901a4).
That citation identifies the segmentation model.
It does not establish publication or validation of the PNC enrichment method.
If you use another backend, change the model description and citation.

## Implementation map

These files implement the stages above.
Use the v0.7.0 tag at the start of this guide for immutable source.

- [Image reading and projection](../src/nucleus_analysis/imaging.py)
- [SAM segmentation](../src/nucleus_analysis/segmentation.py)
- [Candidate proposal](../src/nucleus_analysis/enrichment_pnc.py)
- [Raw local-enrichment measurement and selection](../src/nucleus_analysis/local_enrichment.py)
- [Calibration and candidate assignment](../src/nucleus_analysis/phenotype.py)
- [Nucleus aggregation and counts](../src/nucleus_analysis/pipeline.py)
- [Configuration defaults](../src/nucleus_analysis/config.py)
- [Exports and provenance](../src/nucleus_analysis/output.py)
- [Review and revision persistence](../src/nucleus_analysis/review.py)
