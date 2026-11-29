# Core ML sample benchmark — v0.7.1

The tested **Apple M1** produced exactly the same FP32 Core ML and CPU candidate masks.
Both supplied images passed at both prompt densities.
**On this Apple M1 test device**, warm-run speed ratios were approximately **1.6–1.8×** at the default 32×32 density.
On the same device, the ratios were approximately **2×** at 8×8 density.
Each ratio is CPU time divided by Core ML time.
These small local tests do not guarantee performance on other images or Macs.

## Conditions

Measurements were made on 28 November 2026 with this stack:

- Apple M1 with 8 CPU cores, macOS 26.3.
- Python 3.12.16, PyTorch 2.7.1, torchvision 0.22.1.
- NumPy 2.2.6 and coremltools 9.0.
- Four CPU Torch threads.
- Core ML `all` compute policy, FP32 encoder/decoder graphs, and explicit stable attention.

GPU and Neural Engine scheduling was not measured per operation.
These results do not establish Neural Engine speedup.

Both engines used the same SAM 2.1 Tiny checkpoint:
`7402e0d864fa82708a20fbd15bc84245c2f26dff0eb43a4b5b93452deb34be69` (SHA-256).
SAM source revision was `2b90b9f5ceec907a1c18123530e92e794ad901a4`.
Conversion kept the original bicubic positional embedding at the fixed 1024×1024 input.

The ND2 images have DAPI/TxRED channels and 1392×1040 frames.
IMG1 has 18 Z planes; IMG2 has 11.
The tests used the exact application-normalized DAPI maximum projections as uint8 TIFFs.
Score and stability thresholds were 0.7 and 0.95.
Area limits were 1…image-size to keep raw candidates.
Batch size was 16.
**These candidate counts are not final nucleus counts or PNC-positive counts.**

CPU and Core ML ran sequentially in separate new processes.
The timer excludes imports, ND2 decoding/projection, PNC scoring, review, and exports.
Cold runs include model/session loading.
Core ML compilation can reuse system caches.
Initial conversion and compilation add setup time.
Warm runs reuse the model but calculate image features and masks again.
The tests bypass application candidate caches.
These tables exclude an earlier diagnostic run that overlapped other work.
Ordinary background system activity was not controlled.

## Default 32×32 prompt density

Each engine/image combination had one cold run and **one warm run**.
More repeats and devices are necessary for a robust performance estimate.

| Image | CPU cold | Core ML cold | CPU warm | Core ML warm | CPU/Core ML warm ratio | Candidates, both engines |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| IMG1 | 42.83 s | 24.55 s | 43.05 s | 23.56 s | 1.83× | 100 |
| IMG2 | 44.69 s | 24.49 s | 44.33 s | 27.43 s | 1.62× | 55 |

## Diagnostic 8×8 prompt density

Each engine/image combination had one cold run and **three warm runs**.
The warm values below are medians.

| Image | CPU cold | Core ML cold | CPU warm median | Core ML warm median | Warm ratio | Candidates, both engines |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| IMG1 | 4.39 s | 4.20 s | 3.76 s | 1.86 s | 2.03× | 37 |
| IMG2 | 4.03 s | 4.11 s | 3.73 s | 1.84 s | 2.03× | 23 |

All four comparisons had identical sorted per-mask pixel-index hashes across engines and repeats.
Union-mask IoU was **1.0**.
This establishes exact agreement for these test cases.
It does not establish biological accuracy or agreement for every image, precision, policy, chip, or OS.
FP16 was not benchmarked.

## Installation check and native-runtime fixes

The Tiny synthetic installation test passed.
All three predicted mask IoUs were 1.0.
Maximum score error was approximately 0.00000113.
The installation gate requires IoU ≥0.99 and score tolerance `atol=rtol=0.001`.

The initial encoder caused a native fused-SDPA stack-space abort on this M1.
Export now uses stable exponentiation, normalization, and matrix multiplication for attention.
Core ML inputs use independent NumPy-owned buffers.
Separate CPU-only Core ML tests caused native GIL/segmentation faults and an abnormal process exit.
Version 0.7.1 therefore exposes only the verified `all` policy.
Normal PyTorch CPU processing remains available.
The revised accelerated benchmark completed successfully.
See the separate [historical MPS results](macos-performance.md).

The Small synthetic installation test also passed.
All three mask IoUs were 1.0; maximum score error was approximately 0.000000894.
Small has not had the full sample-image speed benchmark above.

## Hosted runner evidence

The initial GitHub `macos-15` run ended with signal 11 during Core ML inference.
The local M1 tests do not establish compatibility on that runner.
The cause of the native crash has not been isolated.

The package verifier now requests Core ML through the desktop setup path.
If Core ML fails, the verifier must complete actual CPU fallback setup and inference.
The report records Core ML as unavailable and keeps the failure reason.
It records verified CPU fallback separately.
That outcome does not establish hosted Core ML speed or parity.

## Reproduce and local evidence

See the [Core ML guide](coreml-backend.md#benchmark).
Git ignores raw reports, union arrays, converted packages, and private projections under `validation/local/coreml-v071/`.
The measured report folders are `img1-grid8-sequential`, `img2-grid8-sequential`, `img1-grid32-sequential`, and `img2-grid32-sequential`.
Keep raw images and downloaded models out of Git.
