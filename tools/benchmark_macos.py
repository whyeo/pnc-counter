"""Compare uncached SAM automatic masks on CPU and Apple MPS/Core ML in fresh processes.

This measures segmentation, not ND2 loading, PNC
classification, GUI work, or biological accuracy. No projection/candidate cache
is used. Model loading is included in the cold run; warm runs reuse the model.
"""

import argparse
import hashlib
import json
import os
import platform
import statistics
import subprocess
import sys
import time
from contextlib import nullcontext
from pathlib import Path


def synthetic_image(size):
    import numpy as np

    y, x = np.mgrid[:size, :size]
    image = np.full((size, size), 8.0)
    for row in range(3):
        for column in range(3):
            cx, cy = size * (column + 1) / 4, size * (row + 1) / 4
            radius = size * (0.033 + .003 * ((row + column) % 3))
            image += (170 + 10 * row) * np.exp(-((x-cx)**2 + (y-cy)**2) / (2 * radius**2))
    return np.clip(image, 0, 255).astype(np.uint8)


def worker(args):
    started = time.perf_counter()
    import numpy as np
    import torch
    import torchvision

    from nucleus_analysis.config import AnalysisConfig
    from nucleus_analysis.segmentation import Segmenter

    import_seconds = time.perf_counter() - started
    if args.worker == "mps" and not torch.backends.mps.is_available():
        raise RuntimeError("Apple MPS is unavailable")
    if args.cpu_threads:
        torch.set_num_threads(args.cpu_threads)
    if args.image:
        import tifffile

        image = tifffile.imread(args.image)
        if image.ndim != 2 or image.dtype != np.uint8:
            raise ValueError("--image must be a 2D uint8 TIFF (no implicit normalization/resizing)")
    else:
        image = synthetic_image(args.size)
    cfg = AnalysisConfig(device=args.worker, checkpoint=str(args.checkpoint.resolve()),
                         points_per_side=args.points_per_side, points_per_batch=args.points_per_batch,
                         min_nucleus_area=1, max_nucleus_area=image.size,
                         coreml_model_dir=str(args.coreml_model_dir or ""),
                         coreml_compute_units=args.coreml_compute_units)
    segmenter = Segmenter(cfg)
    report = {"device": args.worker, "import_seconds": import_seconds,
              "math_attention": args.math_attention,
              "mps_environment": {name: os.environ.get(name) for name in (
                  "PYTORCH_ENABLE_MPS_FALLBACK", "PYTORCH_MPS_FAST_MATH", "PYTORCH_MPS_PREFER_METAL")},
              "torch": torch.__version__, "torchvision": torchvision.__version__,
              "cpu_threads": torch.get_num_threads(), "config": cfg.to_dict(),
              "image_sha256": hashlib.sha256(image.tobytes()).hexdigest(),
              "image_shape": list(image.shape), "runs": []}
    for index in range(args.repeats + 1):
        if args.worker == "mps":
            torch.mps.synchronize()
        started = time.perf_counter()
        attention = (torch.nn.attention.sdpa_kernel(torch.nn.attention.SDPBackend.MATH)
                     if args.math_attention else nullcontext())
        with attention:
            masks = segmenter.generate(image)
        if args.worker == "mps":
            torch.mps.synchronize()
        seconds = time.perf_counter() - started
        if args.worker == "coreml":
            report["coreml"] = segmenter._coreml_session.manifest
        hashes = sorted(hashlib.sha256(np.asarray(mask, dtype="<u4").tobytes()).hexdigest()
                        for mask in masks)
        row = {"phase": "cold" if index == 0 else "warm", "seconds": seconds,
               "mask_count": len(masks), "mask_sha256": hashlib.sha256("".join(hashes).encode()).hexdigest()}
        report["runs"].append(row)
        report["parameter_device"] = str(next(segmenter._generator.predictor.model.parameters()).device)
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(f"{args.worker} {row['phase']} {index}: {seconds:.3f}s, {len(masks)} masks", flush=True)
    union = np.zeros(image.size, dtype=bool)
    for mask in masks:
        union[mask] = True
    np.save(args.output.with_suffix(".union.npy"), union)


def benchmark(args):
    import numpy as np

    args.output.mkdir(parents=True, exist_ok=True)
    records = {}
    for device in ("cpu", args.compare):
        output = args.output / f"{device}.json"
        command = [sys.executable, str(Path(__file__).resolve()), "--worker", device,
                   "--checkpoint", str(args.checkpoint.resolve()), "--output", str(output.resolve()),
                   "--size", str(args.size), "--points-per-side", str(args.points_per_side),
                   "--points-per-batch", str(args.points_per_batch), "--repeats", str(args.repeats)]
        if args.coreml_model_dir:
            command += ["--coreml-model-dir", str(args.coreml_model_dir.resolve())]
        command += ["--coreml-compute-units", args.coreml_compute_units]
        if args.cpu_threads:
            command += ["--cpu-threads", str(args.cpu_threads)]
        if args.image:
            command += ["--image", str(args.image.resolve())]
        if args.math_attention:
            command.append("--math-attention")
        subprocess.run(command, check=True, timeout=args.timeout,
                       env=dict(os.environ, PYTORCH_ENABLE_MPS_FALLBACK="1"))
        records[device] = json.loads(output.read_text())
    if records["cpu"]["image_sha256"] != records[args.compare]["image_sha256"]:
        raise ValueError("The engines did not benchmark the same image")
    medians = {device: statistics.median(row["seconds"] for row in record["runs"]
                                       if row["phase"] == "warm") for device, record in records.items()}
    a, b = (np.load(args.output / f"{device}.union.npy") for device in ("cpu", args.compare))
    union = np.count_nonzero(a | b)
    try:
        chip = subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip()
    except (OSError, subprocess.CalledProcessError):
        chip = platform.machine()
    report = {"schema": 1, "hardware": {"chip": chip, "macos": platform.mac_ver()[0],
              "cpu_count": os.cpu_count()}, "workload": str(args.image) if args.image else "synthetic nine-nucleus uint8 image",
              "image_shape": records["cpu"]["image_shape"],
              "checkpoint_sha256": hashlib.sha256(args.checkpoint.read_bytes()).hexdigest(),
              "points_per_side": args.points_per_side, "points_per_batch": args.points_per_batch,
              "warm_repeats": args.repeats, "warm_median_seconds": medians,
              f"warm_timing_ratio_cpu_over_{args.compare}": medians["cpu"] / medians[args.compare],
              "last_union_pixel_iou": np.count_nonzero(a & b) / union if union else None,
              "last_masks_exactly_equal": records["cpu"]["runs"][-1]["mask_sha256"] == records[args.compare]["runs"][-1]["mask_sha256"],
              "repeat_masks_consistent": {device: len({row["mask_sha256"] for row in record["runs"]}) == 1
                                          for device, record in records.items()},
              "mps_cpu_fallback_enabled": args.compare == "mps", "records": records,
              "math_attention": args.math_attention,
              "speedup_established_with_identical_masks": (
                  records["cpu"]["runs"][-1]["mask_count"] > 0
                  and records["cpu"]["runs"][-1]["mask_sha256"] == records[args.compare]["runs"][-1]["mask_sha256"]
                  and len({row["mask_sha256"] for record in records.values() for row in record["runs"]}) == 1
                  and medians["cpu"] > medians[args.compare]),
              "limitations": ["Single image; no biological ground-truth accuracy validation",
                              "Times segmentation only; excludes imports, image loading, PNC analysis and GUI",
                              "Warm runs reuse the model but recompute image embeddings and masks",
                              "Backend scheduling may execute some operations on CPU; no biological accuracy claim"]}
    (args.output / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "records"}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--size", type=int, default=512)
    parser.add_argument("--image", type=Path, help="2D uint8 TIFF; otherwise use a synthetic image")
    parser.add_argument("--points-per-side", type=int, default=8)
    parser.add_argument("--points-per-batch", type=int, default=16)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--cpu-threads", type=int)
    parser.add_argument("--math-attention", action="store_true", help="Diagnostic: force PyTorch math SDPA on both devices")
    parser.add_argument("--timeout", type=int, default=1200, help="Maximum seconds per device process")
    parser.add_argument("--compare", choices=("mps", "coreml"), default="mps")
    parser.add_argument("--coreml-model-dir", type=Path)
    parser.add_argument("--coreml-compute-units", default="all")
    parser.add_argument("--worker", choices=("cpu", "mps", "coreml"), help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.repeats < 1 or args.size < 32 or args.timeout < 1:
        parser.error("Use at least one warm repeat, image size >=32 and a positive timeout")
    if not args.checkpoint.is_file():
        parser.error("Checkpoint does not exist; use the verified SAM 2.1 Tiny weights")
    if args.worker:
        worker(args)
    else:
        benchmark(args)


if __name__ == "__main__":
    main()
