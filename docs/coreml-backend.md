# Core ML backend (v0.7.1)

Core ML is the default macOS desktop inference engine for **SAM 2.1 Tiny and Small**.
The app supports Apple silicon Macs (M1 or later) running **macOS 14 or later**.
Intel Macs, Windows and Linux cannot run this backend. Windows retains the
CPU/NVIDIA engine. Validation on this repository's development Mac does not
establish performance or parity on every supported Mac chip/OS combination.

## Desktop setup

In the v0.7.1 app, open **Advanced settings → Set up / repair SAM**, choose
**Core ML** (preselected on supported Macs), select Tiny/Small, then **Install and check**. Setup downloads the
pinned PyTorch/SAM packages and verified checkpoint, installs `coremltools==9.0`,
and converts that exact checkpoint locally. It needs internet, at least 4 GB
of free space, and several minutes for first conversion/compilation. Later
analysis works offline. Neither Xcode nor a separate Python is required.

Setup checks a real Core ML image/point prediction against CPU in a child
process. It requires all three predicted mask IoUs to reach 0.99 and quality
scores to agree within `atol=0.001, rtol=0.001`. A crash or failed check starts CPU setup automatically. The previous working
runtime is preserved until one engine verifies successfully. Cancellation stops
setup without starting a fallback. CPU can also be selected explicitly. This
small installation check establishes basic engine compatibility; it does not
validate every image or establish biological accuracy.

Successful Core ML setup saves an **Auto** device choice and the verified
converted bundle directory. Auto prefers that verified FP32 bundle; it uses CPU
if the matching bundle, checkpoint or Core ML runtime is unavailable. Explicit
CPU selections are respected. Changing a model or checkpoint requires
conversion/setup for that selection. Existing CPU installations retain their
working engine until Core ML setup is completed. The command-line interface
uses the explicit `--device coreml` option shown below. The app rejects
missing/damaged graphs and checkpoint/model mismatches. Settings and private
environments live in `~/Library/Application Support/PNC Counter`.

## What runs where

The image encoder and mask decoder run through Core ML. CPU PyTorch runs the
original SAM preprocessing, prompt encoder, mask resizing, stability filtering,
and nonmaximum suppression. PNC detection and review are unchanged. This
backend does not execute PyTorch MPS operations for SAM inference.

Conversion defaults to **FP32** and preserves SAM's original bicubic positional
embedding at its fixed 1024×1024 model input. Attention uses an explicit stable
exponential/normalization graph: the native fused Metal SDPA kernel aborted on
the M1/macOS 26.3 development machine. The decoder uses fixed batches of 16;
smaller or larger configured prompt batches are padded/chunked internally.
Only automatic single-point prompts without mask refinement are supported.

The default `all` compute-unit policy lets Core ML schedule CPU/GPU/Neural
Engine work. It does **not** guarantee Neural Engine use; execution depends on
graph precision, operations, hardware and OS. Version 0.7.1 exposes only the verified `all` policy. A CPU-only Core ML
diagnostic encountered native crashes; choose the normal **CPU** backend for
CPU processing. The setup parity check covers the `all` policy. Setup fallback and automatic
device selection happen before image analysis; native inference failures after
activation are not retried mid-image.

Exact mask equality on the supplied samples is useful regression evidence,
but floating-point inference across different engines/hardware is not promised
to be bitwise identical. Compare representative images and reviewed counts
before changing an established analysis protocol. Cache fingerprints and
exports include converted graph hashes, checkpoint identity, precision,
Core ML tool version and compute-unit policy.

## Source checkout

Install the normal pinned SAM environment first (see the README), then:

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

Without `--coreml-model-dir`, the default bundle is the checkpoint path with
its suffix replaced by `.coreml`. Export refuses to overwrite a different or
invalid profile; use a fresh output directory. FP16 export is available for
experiments with `--precision float16`; desktop setup uses FP32. FP16 is a
separate profile and requires its own parity/accuracy checks.

The validated development stack uses Python 3.12, PyTorch 2.7.1, torchvision
0.22.1 and coremltools 9.0. Coremltools warns that its latest tested Torch
version is 2.7.0; this project retains the shared pinned SAM runtime and tests
actual conversion/inference rather than suppressing that warning.

## Benchmark

Measured sample results are recorded in [Core ML performance](coreml-performance.md).

Use an exact normalized DAPI max projection as a 2D uint8 TIFF. The benchmark
uses fresh processes per engine, no candidate cache, the same checkpoint and
thresholds, and recomputes encoder/masks on each warm run:

```sh
python tools/benchmark_macos.py --compare coreml \
  --checkpoint models/sam2.1_hiera_tiny.pt \
  --coreml-model-dir models/sam2.1_hiera_tiny.coreml \
  --image validation/local/dapi-max.tif \
  --points-per-side 32 --points-per-batch 16 --cpu-threads 4 \
  --repeats 3 --output validation/local/coreml-benchmark
```

Read the report's counts, exact-mask hashes, repeat consistency and union IoU
alongside timing. A faster run with different masks is not an established
speedup for equivalent output. Timing excludes imports, ND2 loading, PNC
classification, review and exports. First-time conversion/compilation adds
setup cost. Keep images, models and raw local benchmark artifacts out of Git.

References: [Core ML typed execution](https://apple.github.io/coremltools/docs-guides/source/typed-execution.html),
[Apple's separate FP16 SAM 2.1 model](https://huggingface.co/apple/coreml-sam2.1-tiny).
This implementation converts the project's verified checkpoint instead of
substituting that preconverted model.
