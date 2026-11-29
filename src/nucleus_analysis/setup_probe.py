"""Verify actual Torch kernels and a real SAM prompt in a fresh process."""

import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", required=True, type=Path)
    parser.add_argument("--model", choices=("tiny", "small"), required=True)
    parser.add_argument("--device", choices=("cpu", "cuda", "coreml"), required=True)
    parser.add_argument("--coreml-model-dir", default="")
    parser.add_argument("--coreml-compute-units", default="all",
                        choices=("all",))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print("Checking PyTorch and image-processing kernels", flush=True)
    import numpy as np
    import torch
    import torchvision
    from sam2.build_sam import build_sam2
    from sam2.sam2_image_predictor import SAM2ImagePredictor

    from .preferences import detect_hardware

    device = "cpu" if args.device == "coreml" else args.device
    if device == "cpu":
        # Keep the small installation check from oversubscribing large CPUs.
        # This applies only to this disposable verification process.
        torch.set_num_threads(min(4, torch.get_num_threads()))
    if args.device == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("PyTorch cannot use this NVIDIA driver. Update the driver and recheck, or choose CPU setup.")
    value = torch.ones(8, device=device)
    assert (value * value).sum().item() == 8
    boxes = torch.tensor([[0., 0., 10., 10.]], device=device)
    assert torchvision.ops.nms(boxes, torch.ones(1, device=device), .5).numel() == 1
    suffix = "t" if args.model == "tiny" else "s"
    print("Loading the selected SAM checkpoint", flush=True)
    model = build_sam2(f"configs/sam2.1/sam2.1_hiera_{suffix}.yaml", str(args.checkpoint),
                       device=device, apply_postprocessing=False)
    predictor = SAM2ImagePredictor(model)
    image = np.zeros((64, 64, 3), dtype=np.uint8)
    image[20:44, 20:44] = 180
    with torch.inference_mode():
        print("Running a SAM image and point prompt", flush=True)
        predictor.set_image(image)
        masks, scores, _ = predictor.predict(point_coords=np.array([[32, 32]]), point_labels=np.array([1]))
    parity = None
    if args.device == "coreml":
        from .config import AnalysisConfig
        from .coreml_backend import CoreMLSession

        session = CoreMLSession(AnalysisConfig(device="coreml", sam2_model=args.model,
                                checkpoint=str(args.checkpoint), coreml_model_dir=args.coreml_model_dir,
                                coreml_compute_units=args.coreml_compute_units))
        session.install(predictor)
        print("Checking Core ML masks against the CPU reference", flush=True)
        with torch.inference_mode():
            predictor.set_image(image)
            candidate, candidate_scores, _ = predictor.predict(
                point_coords=np.array([[32, 32]]), point_labels=np.array([1]))
        union = np.logical_or(masks, candidate).sum(axis=(-2, -1))
        iou = np.divide(np.logical_and(masks, candidate).sum(axis=(-2, -1)), union,
                        out=np.ones(union.shape, dtype=float), where=union != 0)
        parity = {"minimum_mask_iou": float(iou.min()),
                  "maximum_score_error": float(np.max(np.abs(scores - candidate_scores)))}
        if iou.min() < .99 or not np.allclose(scores, candidate_scores, atol=.001, rtol=.001):
            raise RuntimeError(f"Core ML verification differs from CPU: {parity}. Choose CPU setup.")
    if not masks.size or not np.isfinite(scores).all():
        raise RuntimeError("SAM did not produce valid masks during the installation check")
    hardware = detect_hardware()
    hardware["device"] = args.device
    if args.device == "cpu":
        hardware["name"] = "CPU"
    if args.device == "coreml":
        hardware["name"] = "Apple Core ML (FP32)"
    args.output.write_text(json.dumps({"ok": True, "device": args.device, "hardware": hardware,
                                       "coreml_parity": parity,
                                       "torch": torch.__version__, "torchvision": torchvision.__version__}), encoding="utf-8")
    print("PyTorch kernels and SAM image inference verified", flush=True)


if __name__ == "__main__":
    main()
