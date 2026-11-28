# PNC Counter v0.7.0: technical methods and manuscript text

This guide describes the **local-enrichment protocol** in PNC Counter v0.7.0,
algorithm identifier `raw-3x3-median-local-ring-v1`. It complements the
[user README](../README.md). The reference implementation is the
[v0.7.0 source](https://github.com/whyeo/pnc-counter/tree/v0.7.0), commit
`13234c713e04aad0c76c72538d16bff8954f65f3`.

The output is a count of PNC-positive and PNC-negative **nuclei**, used as a proxy
for cells. The program does not segment whole cells. It combines pretrained SAM
nucleus segmentation with deterministic PNC candidate extraction and a local raw
intensity ratio; it does not train a PNC classifier or use SAM to identify PNCs.

## Text to adapt for a manuscript

Use the following paragraph only if it matches the analysis actually performed.
Replace the threshold, model or processing description if different settings were
used; saved preferences and imported protocols can override the defaults.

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

Add a sentence describing the review you actually performed, for example:

> Nuclear boundaries and PNC assignments were inspected by [reviewer(s)] using
> [review procedure]. [Corrections and exclusion criteria] were applied, and
> reviewed results were saved as separate revisions. The final enrichment
> threshold was [value or prespecified rule] and was [held constant across the
> comparison / varied as described].

Also report the cell line/specimen, PNC marker and staining protocol, microscope,
objective, acquisition settings, pixel size, Z sampling, sampling strategy,
biological replicates and statistical analysis. These are experiment-specific
details and cannot be inferred from the software version. Cite the SAM 2 paper
alongside PNC Counter; see [citations](#citations).

## Algorithm

### 1. Select channels and form projections

ND2 files are read with `nd2`; TIFF files are read with `tifffile`. The selected
time index and position index are processed separately, with explicit nuclear
and PNC channel assignments. For a stack with raw nuclear intensity D and marker
intensity I:

```text
Dmax(y,x) = max_z D(z,y,x)
Imax(y,x) = max_z I(z,y,x)
```

A single-plane input is the corresponding special case. The nuclear maximum
projection is rescaled using its minimum and maximum to the range 0–255, with
rounding to the nearest integer (halves upward). A constant nuclear projection
maps to zero. The marker projection retains the input intensity scale; display
contrast adjustments do not change these measurements.

The enrichment protocol is a **2D projection method**. It does not require a spot
to persist across Z planes, fit a 3D object, subtract camera offset, normalize by
exposure, or calibrate against external negative controls. Projection can combine
signal from different depths, which should be considered during review.

### 2. Segment nuclei

The nuclear projection is repeated across three RGB channels and passed to the
SAM 2 automatic mask generator using SAM 2.1 weights. The default is Tiny;
other selected backends/models must be reported explicitly. The SAM 2 model is
loaded with `apply_postprocessing=False`; the generator uses
`min_mask_region_area=0` and uncompressed run-length mask output. Other upstream
generator options use the defaults of the pinned SAM source.

Generated masks are filtered by the configured nuclear area range. During
initial analysis, masks are considered in ascending area order. A mask is
suppressed when more than the configured fraction of its pixels overlaps
already accepted mask pixels. Quality rejection and border exclusion follow the
selected protocol. The default has no quality classifier and includes
border-touching nuclei. Users can correct masks during review.

These nucleus settings are separate from PNC enrichment: adjusting the PNC
slider does not rerun SAM or repair a nuclear boundary.

### 3. Propose candidate regions

Candidate extraction is performed independently within each included nucleus.
Overlapping mask pixels are assigned preferentially to the smaller mask, with
mask ID breaking ties. The following operations describe candidate **proposal**;
its background and residual-width estimates are distinct from the final
annular enrichment measurement.

Let p_x and p_y be pixel sizes in micrometers per pixel. Per-axis Gaussian
standard deviations, in pixels, are:

```text
small sigma_i = clip(0.10 / p_i, 0.5, 4)
broad sigma_i = clip(1.50 / p_i, 4, 40)        i ∈ {x,y}
```

Without calibration, small sigma is 0.9 pixels and broad sigma is 10 pixels on
both axes. Explicit X/Y pixel-size settings take precedence over metadata.

A one-pixel erosion defines the interior reference region; if fewer than eight
pixels remain, the full mask is used for the proposal reference. Pixels between
its 20th and 80th raw-intensity percentiles, inclusive, define a trimmed reference
mask W. Its median is the nuclear reference b. Normalized Gaussian filtering is
used so pixels outside a weight mask contribute neither intensity nor weight:

```text
S = G_small(Imax × M) / G_small(M)
B = G_broad(Imax × W) / G_broad(W)
R = S − B                                  within the owned nuclear mask M
```

For either normalized filter, weight ≤1e−9 falls back to b; Gaussian boundaries
use zero extension. Define epsilon as the larger of 1e−6 times the nuclear
maximum intensity and 1e−12. The proposal normalizer is max(b, epsilon). A robust
residual width w is 1.4826 times the median absolute deviation of Imax − S in the
interior reference region, bounded below by epsilon. It is a reference-variation
estimate, not a calibrated instrument-noise measurement.

Local maxima of positive R are extracted with the configured minimum separation
(default 3 pixels; scikit-image's `peak_local_max`, without border exclusion).
Seeds are retained when:

```text
R(seed) ≥ max(w, 0.005 × normalizer)
```

Marker-controlled watershed of −R partitions the part of the nucleus where
R ≥ max(0.25w, 0.001 × normalizer). Within each partition, the seed-connected
8-connected region above the larger of this growth floor and 15% of the seed
response is retained as fixed candidate support. Only measured candidate regions
with area **at least 3 pixels** enter the raw-ratio measurement. Other extracted
peaks can remain in the candidate export as discarded proposals.

This extraction step means that lowering the enrichment slider cannot recover a
location absent from the prepared proposals. The configurable `spot_min_area`,
`spot_max_area`, `min_spot_count` and sensitivity settings used by other protocols
do not replace the fixed area eligibility or one-candidate rule of this protocol.

### 4. Measure raw local enrichment

For candidate seed c, the central window C_c is the nine raw pixels in its
3 × 3 neighborhood. The surrounding reference A_c uses integer pixel offsets
satisfying:

```text
12 ≤ sqrt((delta_y / small_sigma_y)^2 + (delta_x / small_sigma_x)^2) ≤ 20
```

Only offsets inside the image and inside the **one-pixel-eroded selected nuclear
mask** are included. Erosion uses SciPy's default cross-shaped neighborhood. The
annulus is not percentile-trimmed, is not the whole-nucleus median, and does not
remove other bright candidate regions. Pixels owned by another overlapping mask
are flagged but remain in the reference if they satisfy the selected mask's
annulus/interior rule.

When neither small sigma is clipped, this corresponds approximately to inner
and outer radii of 1.2 and 2.0 micrometers. With the pixel-scale fallback, the
radii are 10.8 and 18 pixels. A discrete ring need not have the same sample count
at every calibration or boundary.

```text
E_c = median(Imax[C_c]) / median(Imax[A_c])
```

A candidate is eligible only if all nine central pixels are inside the selected
nucleus and owned by it, its seed has that owner, the annulus has at least
64 pixels, and its reference median is finite and greater than zero. Ineligible
candidates have no measured enrichment ratio and cannot pass the threshold.

The raw 3 × 3 peak is also exported, but the **median**, not the peak, determines
E_c. Reference variation is exported as 1.4826 × MAD of the ring samples; it is
not the divisor in this ratio. The integrated proposal score is retained as
`ProposalScore` and is not the final enrichment score.

Reference samples are divided into eight angular sectors. Fewer than four
samples in any sector generates a one-sided-reference warning. Other warnings
include missing calibration, overlap with another mask owner and fewer than
three raw-support pixels in the proposal diagnostic. These warnings **do not
veto an otherwise eligible candidate**. Current local-enrichment flags do not
constitute a complete artifact or saturation screen.

### 5. Classify and review nuclei

An eligible candidate passes if E_c ≥ T, inclusively, with default T = **1.8**.
Selected candidates are assigned once to an included nucleus by a support anchor
pixel nearest their support centroid, preferring the smallest containing nucleus.
A nucleus is automatically positive when it has at least one assigned passing
candidate. The largest eligible candidate ratio is exported as `PNCEnrichment`.

Included nuclei without a passing candidate are automatically negative, including
nuclei with no candidate or unsupported references. Their measurement status
(`no_candidate` or `unsupported`) should therefore be inspected before treating
an automatic negative as biological evidence of absence. Review flags on the
nucleus describe its best-scoring eligible candidate; inspect the full candidate
table for the other candidates' flags.

The slider reuses cached candidate geometry and raw measurements. Editing nuclear
geometry requires remeasurement. A manual PNC-positive or PNC-negative override
takes precedence over the automatic call. Excluding a nucleus removes it from
the denominator; marking it PNC-negative keeps it in the denominator.

```text
PNC-positive percentage = 100 × N_positive / (N_positive + N_negative)
```

If no nuclei are included, percentage is undefined and exported as null. Manual
reviews are saved as new revisions preserving the original analysis, masks,
configuration, overrides and correction history.

## Parameters to report

These are fresh `AnalysisConfig` defaults, not a claim about any particular
saved analysis. Use the actual configuration in the final reviewed export.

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

Archive the raw images and the **final reviewed analysis directory**, together
with the versioned installer/source and its checksum. Relevant exports are:

| File | Relevant information |
| --- | --- |
| `analysis.json` | App/dependency versions, protocol configuration, selected acquisition metadata, algorithm identifier and segmentation provenance |
| `nuclei.csv` | Per-nucleus automatic/final calls, manual override, exclusion, maximum enrichment and measurement status |
| `pnc_candidates.csv` | All exported proposals, raw-window/ring measurements, eligibility, flags and proposal diagnostics |
| `spots.csv` | Passing candidates and their assigned nucleus IDs |
| `nuclei_masks.npz`, `images.npz` | Saved masks and measured projections for review/replay |
| `nucleus_numbering.csv` | Spatial display numbers mapped to persistent mask IDs |
| `visualization.png` and review records | Inspection overlay and, for reviewed revisions, correction history |

The ordinary CSV centroid coordinates are one-based X/Y pixels. Candidate
`SeedY`/`SeedX` are zero-based array coordinates and `AnchorPixel` is a zero-based
row-major flat index. Use `MaskID`, not display order, to join per-nucleus records
within a revision; geometry changes can alter spatial numbering.

Record the checkpoint name and SHA-256, SAM source revision, CPU/GPU device and
runtime versions. The project's SAM setup pins source revision
`2b90b9f5ceec907a1c18123530e92e794ad901a4`; the Tiny checkpoint
`sam2.1_hiera_tiny.pt` has expected SHA-256
`7402e0d864fa82708a20fbd15bc84245c2f26dff0eb43a4b5b93452deb34be69`.
Verify the actual installation, especially for custom source setups. Installer
build provenance and setup/cache records supplement the analysis export; not
every run records all environment details in one file.

A batch command using the default local-enrichment decision is:

```powershell
nucleus-analysis path/to/images --recursive --output results --backend sam2 --sam2-model tiny --checkpoint models/sam2.1_hiera_tiny.pt --device cpu --pnc-mode enrichment --pnc-enrichment-threshold 1.8 --save-config protocol.json
```

The exported protocol contains configuration, not the model or a replacement for
the original images. Report a common threshold or the actual threshold-selection
rule across compared conditions. If comparing biological groups, report
per-image counts and biological replicates; pooled nuclei alone do not establish
independent biological replication. The app calculates counts/percentages, not a
statistical significance test.

## Interpretation and validation scope

The 1.8 threshold is an operational starting point approved for human-vetted
counts. It is not a calibrated biological probability or an established 95%
accuracy result. Local ratios reduce dependence on overall brightness, but do
not guarantee invariance to staining, exposure, additive camera offset,
saturation or changes in reference composition. Even multiplicative rescaling
preserves a ratio only for fixed measurements without clipping or quantization
effects; candidate extraction need not be invariant to every image change.

A bright structure can pass without being a PNC, and a weak or unproposed PNC can
be missed. A reference ring may contain other structures or have poor angular
coverage. Region supports are algorithmic proposal regions, not validated PNC
boundaries; their pixel areas should not be presented as validated PNC sizes.
SAM's pretrained weights and software tests do not establish biological
classification accuracy for a new experiment. Report study-specific assessment
against reviewed annotations separately from this algorithm description.

## Citations

For the software, cite the actual version and repository, for example:

> PNC Counter, version 0.7.0. https://github.com/whyeo/pnc-counter/tree/v0.7.0.
> Source commit 13234c713e04aad0c76c72538d16bff8954f65f3. Accessed [date].

For the default nucleus model, cite Ravi et al., *SAM 2: Segment Anything in
Images and Videos* (2024),
[arXiv:2408.00714](https://arxiv.org/abs/2408.00714), and identify the
[official SAM 2.1 checkpoint/source](https://github.com/facebookresearch/sam2/tree/2b90b9f5ceec907a1c18123530e92e794ad901a4).
This attribution concerns the segmentation model; it is not a publication or
validation claim for the PNC enrichment method. If a different backend is used,
replace the model description and citation accordingly.

## Implementation map

The following files implement the stages described above. For immutable source,
use the v0.7.0 tag linked at the top of this guide.

- [Image reading and projection](../src/nucleus_analysis/imaging.py)
- [SAM segmentation](../src/nucleus_analysis/segmentation.py)
- [Candidate proposal](../src/nucleus_analysis/enrichment_pnc.py)
- [Raw local-enrichment measurement and selection](../src/nucleus_analysis/local_enrichment.py)
- [Calibration and candidate assignment](../src/nucleus_analysis/phenotype.py)
- [Nucleus aggregation and counts](../src/nucleus_analysis/pipeline.py)
- [Configuration defaults](../src/nucleus_analysis/config.py)
- [Exports and provenance](../src/nucleus_analysis/output.py)
- [Review and revision persistence](../src/nucleus_analysis/review.py)
