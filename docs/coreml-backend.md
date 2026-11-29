# Core ML backend (v0.7.1)

Core ML is the default desktop engine for SAM 2.1 Tiny and Small on Apple silicon.
It needs an M1 or later chip and macOS 14 or later.
Intel Macs, Windows, and Linux cannot run this backend.
Windows uses CPU or NVIDIA processing.
Tests on the development Mac do not establish performance or mask agreement on every supported chip and OS.

## Desktop setup

1. Open **Advanced settings → Set up / repair SAM**.
2. Keep **Core ML** selected on a supported Mac.
3. Select Tiny or Small.
4. Select **Install and check**.

Setup downloads the pinned PyTorch/SAM packages and verified checkpoint.
It installs `coremltools==9.0` and converts that checkpoint locally.
It needs internet access and at least 4 GB of free space.
The first conversion and compilation can take several minutes.
Later analysis works offline.
Users do not need Xcode or a separate Python installation.

Setup compares a real Core ML image/point prediction with CPU in a child process.
All three mask IoUs must reach 0.99.
Quality scores must agree within `atol=0.001, rtol=0.001`.
If Core ML crashes or fails verification, setup starts CPU installation automatically.
The previous working runtime stays active until one engine passes verification.
Cancellation stops setup without a fallback attempt.
You can also select CPU directly.
This small test establishes basic engine compatibility, not accuracy for all images.

Successful Core ML setup saves the **Auto** device choice and verified bundle folder.
Auto prefers that verified FP32 bundle.
It selects CPU if the matching bundle, checkpoint, or Core ML runtime is unavailable.
Explicit CPU selections take priority.
A different model or checkpoint needs its own conversion and setup.
Existing CPU installations keep their engine until Core ML setup succeeds.

The command-line interface uses `--device coreml`, as shown below.
The application rejects missing or damaged graphs and mismatched checkpoints or model sizes.
Settings and private environments use `~/Library/Application Support/PNC Counter`.

## What runs where

Core ML runs the image encoder and mask decoder.
CPU PyTorch runs the original SAM preprocessing, prompt encoder, mask resizing, stability filter, and nonmaximum suppression.
PNC detection and review use the existing methods.
SAM inference through this backend does not use PyTorch MPS.

Conversion defaults to **FP32**.
It keeps SAM's original bicubic positional embedding at the fixed 1024×1024 model input.
Attention uses explicit stable exponentiation and normalization.
The initial fused Metal SDPA kernel caused an abort on M1/macOS 26.3.
The decoder has fixed batches of 16.
It pads smaller prompt batches and divides larger batches internally.
This profile accepts automatic single-point prompts without mask refinement.

The `all` policy lets Core ML select CPU, GPU, and Neural Engine operations.
It does not guarantee Neural Engine use.
Execution depends on graph precision, operations, hardware, and OS.
Version 0.7.1 exposes only the verified `all` policy.
CPU-only Core ML diagnostics caused native crashes.
Use the normal **CPU** backend for CPU processing.

Setup fallback and automatic device selection occur before image analysis.
The application does not retry native inference failures in the middle of an image.
The parity test keeps the same `all` policy and numerical tolerances.
A hosted package test can report verified CPU fallback when Core ML is unavailable.
It must record that outcome separately from successful Core ML inference.

Exact masks on the supplied samples are useful regression evidence.
They do not guarantee identical floating-point results on every engine or computer.
Compare representative images and reviewed counts before you change an established protocol.
Cache fingerprints and exports record graph hashes, checkpoint identity, precision, Core ML tool version, and compute policy.

## Source checkout

Install the normal pinned SAM environment first.
See the README.
Then run:

```sh
python -m pip install -e '.[coreml]' -c installer/windows/constraints.txt
python -m nucleus_analysis.coreml_backend \
  --checkpoint models/sam2.1_hiera_tiny.pt \
  --model tiny --output models/sam2.1_hiera_tiny.coreml
python -m nucleus_analysis.setup_probe \
  --checkpoint models/sam2.1_hiera_tiny.pt --model tiny --device coreml \
  --coreml-model-dir models/sam2.1_hiera_tiny.coreml \
  --output coreml-verification.json
nucleus-analysis images --device coreml \
  --checkpoint models/sam2.1_hiera_tiny.pt \
  --coreml-model-dir models/sam2.1_hiera_tiny.coreml --output results
```

Without `--coreml-model-dir`, the default bundle replaces the checkpoint suffix with `.coreml`.
Export does not overwrite a different or invalid profile.
Use a new output folder in that case.

Use `--precision float16` only for FP16 experiments.
Desktop setup uses FP32.
An FP16 profile needs separate mask-agreement and accuracy tests.

The tested stack uses Python 3.12, PyTorch 2.7.1, torchvision 0.22.1, and coremltools 9.0.
Coremltools warns that its latest tested Torch version is 2.7.0.
This project keeps its shared pinned SAM runtime.
It tests actual conversion and inference and keeps the warning visible.

## Benchmark

See the [sample performance report](coreml-performance.md).
Use the exact normalized DAPI maximum projection as a 2D uint8 TIFF.
The benchmark starts a new process for each engine.
It uses the same checkpoint, image, and thresholds without a candidate cache.
Each warm run calculates image features and masks again.

```sh
python tools/benchmark_macos.py --compare coreml \
  --checkpoint models/sam2.1_hiera_tiny.pt \
  --coreml-model-dir models/sam2.1_hiera_tiny.coreml \
  --image validation/local/dapi-max.tif \
  --points-per-side 32 --points-per-batch 16 --cpu-threads 4 \
  --repeats 3 --output validation/local/coreml-benchmark
```

Examine counts, exact-mask hashes, repeat consistency, and union IoU with the timings.
A faster run with different masks does not establish speedup for the same output.
The timer excludes imports, ND2 loading, PNC classification, review, and exports.
Initial conversion and compilation add setup time.
Keep private images, models, and raw benchmark files out of Git.

References: [Core ML typed execution](https://apple.github.io/coremltools/docs-guides/source/typed-execution.html) and
[Apple's separate FP16 SAM 2.1 model](https://huggingface.co/apple/coreml-sam2.1-tiny).
This backend converts the project's verified checkpoint.
It does not substitute Apple's preconverted model.
