# Core ML sample benchmark — v0.7.1 candidate

On the tested **Apple M1**, the FP32 Core ML backend reproduced every CPU
candidate mask exactly on both supplied images, at both prompt densities.
Warm segmentation took approximately **1.6–1.8× less time at the default 32×32
prompt density**, and approximately **2× less time at 8×8**. These are small
local tests, not a throughput guarantee for other images or Mac devices.

## Conditions

Measured 28 November 2026: Apple M1, 8 CPU cores, macOS 26.3, Python 3.12.16,
PyTorch 2.7.1, torchvision 0.22.1, NumPy 2.2.6, coremltools 9.0. CPU Torch used
four threads; Core ML used the `all` compute-unit policy. Actual per-operation
GPU/Neural Engine scheduling was not profiled, so no Neural Engine speedup is
claimed. Encoder/decoder graphs use FP32 and explicit stable attention.

Both engines used the pinned SAM 2.1 Tiny checkpoint, SHA-256
`7402e0d864fa82708a20fbd15bc84245c2f26dff0eb43a4b5b93452deb34be69`, and SAM source
`2b90b9f5ceec907a1c18123530e92e794ad901a4`. Core ML conversion preserves the
original bicubic positional embedding at the fixed native 1024×1024 input.

The supplied ND2s contain DAPI/TxRED channels, 1392×1040 frames, and 18/11 Z
planes respectively. Tests used their exact application-normalized DAPI max
projections as uint8 TIFFs. SAM score/stability thresholds stayed at 0.7/0.95;
area limits were broadened to 1…image-size to compare raw candidates. Batch
size was 16. **Candidate counts are not final nucleus or PNC-positive counts.**

CPU and Core ML ran sequentially in separate fresh processes. Timers exclude
imports, ND2 decoding/projection, PNC scoring, review and export. The cold run
includes model/session loading; Core ML compilation can reuse system caches.
First-ever conversion/compilation is an additional setup cost. Warm runs reuse
the model but recompute image features and masks; no application candidate
cache is used. An earlier overlapping diagnostic run was excluded from these
timings. Ordinary background-system activity was not controlled.

## Default 32×32 prompt density

One cold and **one warm run per engine/image**; more repeats and devices are
needed for a robust performance estimate.

| Image | CPU cold | Core ML cold | CPU warm | Core ML warm | CPU/Core ML warm ratio | Candidates, both engines |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| IMG1 | 42.83 s | 24.55 s | 43.05 s | 23.56 s | 1.83× | 100 |
| IMG2 | 44.69 s | 24.49 s | 44.33 s | 27.43 s | 1.62× | 55 |

## Diagnostic 8×8 prompt density

One cold and **three warm runs per engine/image**. Warm values below are medians.

| Image | CPU cold | Core ML cold | CPU warm median | Core ML warm median | Warm ratio | Candidates, both engines |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| IMG1 | 4.39 s | 4.20 s | 3.76 s | 1.86 s | 2.03× | 37 |
| IMG2 | 4.03 s | 4.11 s | 3.73 s | 1.84 s | 2.03× | 23 |

For all four comparisons, sorted per-mask pixel-index hashes were identical
across engines and repetitions, and union-mask IoU was **1.0**. This is stronger
than matching counts alone, but establishes parity only for these test cases.
It does not prove biological accuracy or equality on every image, precision,
compute policy, chip or OS version. FP16 was not benchmarked.

## Installation check and native-runtime fixes

The Tiny synthetic installation check also passed: all three predicted mask
IoUs were 1.0 and maximum quality-score error was about 0.00000113. The
installation gate allows IoU ≥0.99 and score tolerance `atol=rtol=0.001`.

The initial converted encoder hit a native Metal fused-SDPA stack-space abort
on this M1. Export now spells attention as stable exponentiation, normalization
and matrix multiplication. Core ML inputs also use independent NumPy-owned
buffers. Separate CPU-only Core ML diagnostics encountered native GIL/segmentation
faults and an abnormal process exit; this release exposes only the verified
`all` policy. The normal PyTorch CPU backend remains available. The revised
accelerated end-to-end benchmark runs completed successfully.
These fixes and parity checks are prerequisites for the optional backend;
the prior [MPS result](macos-performance.md) does not establish Core ML behavior.

The Small synthetic installation check also passed, with all three mask IoUs
at 1.0 and maximum score error about 0.000000894. Small has not received the
full sample-image speed benchmark above.

## Hosted runner evidence

The initial GitHub `macos-15` run ended with signal 11 during Core ML inference.
The local M1 results above do not establish Core ML compatibility on that runner.
The package verifier now requests Core ML through the desktop setup path. If
Core ML fails, it must verify actual CPU fallback setup and inference. Its report
records Core ML as unavailable, retains the failure reason, and records the
verified CPU fallback separately. This does not establish hosted Core ML speed
or parity. The cause of the native runner crash has not been isolated.

## Reproduce and local evidence

See the [Core ML guide](coreml-backend.md#benchmark). Raw JSON reports, union
arrays, converted packages and private projections remain ignored under
`validation/local/coreml-v071/`. The four measured report directories are
`img1-grid8-sequential`, `img2-grid8-sequential`, `img1-grid32-sequential` and
`img2-grid32-sequential`. Keep raw images and downloaded models out of Git.
