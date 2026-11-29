# CPU and Apple MPS segmentation benchmark

This records the v0.7.0 MPS investigation. Version 0.7.1 adds a separately
converted [Core ML backend](coreml-backend.md); see its
[performance report](coreml-performance.md) for the new results.

**No usable MPS speedup was established on the tested stack.** SAM 2.1 Tiny
runs on Apple MPS and its wall-clock times were lower in the warm sample runs,
but it produced substantially different masks from CPU on both supplied ND2
images. These timing ratios are not valid equivalent-output speedups.
The macOS package keeps CPU setup and automatic CPU processing. Explicit MPS
selection remains experimental and should not be used for quantitative counts
with this tested PyTorch 2.7.1 configuration.

## Method

Measured on 28 November 2026 on an Apple M1 with 8 CPU cores, macOS 26.3,
Python 3.12.16, PyTorch 2.7.1 and torchvision 0.22.1. PyTorch selected four CPU
threads. Both devices use the same application Segmenter, Tiny checkpoint,
image bytes, thresholds and prompt settings, in separate fresh processes.

The first/cold run includes model loading and first-use runtime work. Three
warm runs reuse the model but recompute image embeddings and automatic masks;
application projection/candidate caches are bypassed. Device work is synchronized
before stopping the MPS timer. `PYTORCH_ENABLE_MPS_FALLBACK=1` allows unsupported
operations to run on CPU; this is a mixed pipeline, not a pure GPU benchmark.

The timed region is SAM candidate generation only. It excludes Python imports,
ND2 decoding/projection, PNC scoring, review and exports. Minimum/maximum area
filters are broadened to retain raw SAM candidates for comparison. The model's
0.7 score and 0.95 stability thresholds remain the same. Output counts, repeat
hashes and last-run union-pixel IoU are recorded; none is an accuracy reference.

## Supplied ND2 results

Both files have DAPI and TxRED channels and 1392×1040 pixel frames. IMG1 has
18 Z planes and IMG2 has 11. The app's `read_image` produced the exact DAPI C0
maximum projections and uint8 scaling used for segmentation; no resizing was
applied. ND2 reading/projection took 1.17 s and 0.90 s respectively, outside the
SAM timers. The source images, projections and mask arrays remain Git-ignored.

This screening benchmark uses **8×8 prompts, batch 16**, not the production
32×32 prompt density. Counts below are raw SAM candidates with broad area
limits, not final nucleus counts or PNC-positive counts.

| Image | CPU warm median | MPS warm median | CPU/MPS timing ratio | CPU/MPS candidates | Union-mask IoU |
| --- | ---: | ---: | ---: | ---: | ---: |
| IMG1 | 15.53 s | 5.57 s | 2.79 | 37 / 5 | 0.139 |
| IMG2 | 9.13 s | 4.76 s | 1.92 | 23 / 1 | 0.034 |

| Image/device | Cold | Warm 1 | Warm 2 | Warm 3 |
| --- | ---: | ---: | ---: | ---: |
| IMG1 CPU | 57.23 s | 55.97 s | 15.53 s | 12.28 s |
| IMG1 MPS | 18.82 s | 5.57 s | 5.17 s | 5.61 s |
| IMG2 CPU | 4.41 s | 7.67 s | 9.13 s | 9.25 s |
| IMG2 MPS | 11.43 s | 4.74 s | 4.76 s | 5.39 s |

Each device reproduced its own masks exactly across its four runs, but CPU and
MPS did not match each other. Lower MPS time accompanies missing candidates,
so it cannot be advertised as an acceleration of the same analysis. Large CPU
timing variation also calls for more repetitions and an otherwise idle machine
before drawing precise throughput conclusions.

A diagnostic forcing PyTorch's math-attention backend still returned the same
five MPS candidates on IMG1. Preferring Metal matmul with fast math explicitly
disabled also returned five; neither resolved the discrepancy. The exact
operator responsible has not been isolated. Do not alter scientific thresholds
to make CPU and MPS counts agree.

Automatic mode now remains on CPU after hardware redetection, and the saved
CPU setup remains the initial packaged option. Validating a newer engine or
isolating the differing operator is follow-up work before enabling guided MPS.

## Preliminary synthetic result

512×512 uint8 image with nine smooth simulated nuclei; 8×8 prompts, batch 16.
This is less dense than the app's default 32×32 grid.

| Measurement | CPU | MPS |
| --- | ---: | ---: |
| Cold run | 26.94 s | 51.22 s |
| Warm run 1 | 20.15 s | 21.72 s |
| Warm run 2 | 17.94 s | 11.04 s |
| Warm run 3 | 37.01 s | 7.22 s |
| Warm median | 20.15 s | 11.04 s |
| Accepted SAM candidates | 0 | 0 |

CPU warm median / MPS warm median = **1.83×**. MPS was slower on the cold run.
The wide timing spread and absence of accepted masks limit this result: it is
an initial throughput signal, not a claim of 1.83× faster real-image analysis.
The supplied-image test above shows why this initial ratio should not be used
as a product performance claim.

## Reproduce

Install the same pinned PyTorch/torchvision and bundled SAM wheel into a test
environment, then run:

```sh
python tools/benchmark_macos.py \
  --checkpoint models/sam2.1_hiera_tiny.pt \
  --output validation/local/macos-benchmark \
  --points-per-side 8 --repeats 3
```

For an actual normalized 2D uint8 TIFF:

```sh
python tools/benchmark_macos.py \
  --checkpoint models/sam2.1_hiera_tiny.pt \
  --image pnc_counting/testfiles/representative.tif \
  --points-per-side 32 --points-per-batch 16 --repeats 3 \
  --output validation/local/macos-benchmark-representative
```

The script does not silently resize/normalize TIFF input. For ND2 or multichannel
TIFF, first export the exact DAPI projection/uint8 normalization used by the app,
then benchmark that image on both devices. Keep acquisition/channel/projection
choices identical. The checkpoint SHA-256 and image-pixel SHA-256 are recorded.

Results include `cpu.json`, `mps.json`, union masks and a combined `report.json`.
Each device has a 20-minute timeout by default, configurable with `--timeout`.
Synthetic runs are a fallback when no `--image` is supplied. Models, input
images and raw runs belong in ignored local folders; do not commit private data.

## Public microscopy fixture

The additional public-image workload is scikit-image's
[`human_mitosis`](https://scikit-image.org/docs/0.25.x/api/skimage.data.html#skimage.data.human_mitosis),
a 512×512 uint8 image credited to David Root under CC0. Its upstream pinned
[TIFF](https://gitlab.com/scikit-image/data/-/raw/2cdc5ce89b334d28f06a58c9f0ca21aa6992a5ba/AS_09125_050116030001_D03f00d0.tif)
has SHA-256 `2751ba667c4067c5d30817cff004aa06f6f6287f1cdbb5b8c9c6a500308cb456`.
It is a performance/functional sample, not a PNC accuracy reference.
One default-grid CPU cold run took 378.37 s and produced 150 raw candidates.
Remaining public-image runs were stopped when the user's ND2 files became
available, so there is no completed CPU/MPS comparison at default 32×32 density.
