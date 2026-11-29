"""Exact-checkpoint Core ML SAM 2.1 image inference with CPU prompt/postprocessing.

The Core ML graphs implement the image encoder and mask decoder. Preprocessing,
prompt embeddings, resizing, stability filtering and NMS stay in the pinned SAM
CPU implementation. No PyTorch MPS operation is used. FP32 is the export default.
"""

import argparse
import json
import platform
import sys
import tempfile
from importlib.metadata import version
from pathlib import Path
from types import MethodType

SCHEMA = 1
COREML_VERSION = "9.0"
DECODER_BATCH = 16
COMPUTE_UNITS = ("all",)


def require_macos():
    if sys.platform != "darwin" or platform.machine() != "arm64":
        raise RuntimeError("Core ML inference requires an Apple silicon Mac")
    if int(platform.mac_ver()[0].split(".")[0]) < 14:
        raise RuntimeError("The Core ML backend requires macOS 14 or later")


def bundle_directory(checkpoint, configured=""):
    return Path(configured) if configured else Path(checkpoint).with_suffix(".coreml")


def read_manifest(directory, *, checkpoint=None, model=None):
    from .segmentation import file_sha256

    root = Path(directory).resolve()
    try:
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        if (not isinstance(manifest, dict) or manifest["schema"] != SCHEMA or manifest["decoder_batch"] != DECODER_BATCH
                or manifest["precision"] not in ("float32", "float16")
                or manifest["sam_revision"] != "2b90b9f5ceec907a1c18123530e92e794ad901a4"
                or not isinstance(manifest["files"], dict) or not manifest["files"]
                or manifest["model"] not in ("tiny", "small")):
            raise ValueError("Unsupported Core ML model manifest")
        for name, expected in manifest["files"].items():
            if not isinstance(name, str) or not isinstance(expected, str):
                raise ValueError("Invalid Core ML model file record")
            target = (root / name).resolve()
            if (not target.is_relative_to(root) or not target.is_file()
                    or file_sha256(target) != expected):
                raise ValueError("Core ML model files are missing or damaged")
        for name in ("image_encoder.mlpackage", "mask_decoder.mlpackage"):
            if not any(value.startswith(name + "/") for value in manifest["files"]):
                raise ValueError("Core ML manifest is missing an inference graph")
        if checkpoint and manifest["checkpoint_sha256"] != file_sha256(checkpoint):
            raise ValueError("Core ML models do not match the selected SAM checkpoint")
        if model and manifest["model"] != model:
            raise ValueError("Core ML models do not match the selected SAM size")
        return manifest
    except (OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
        raise ValueError("Core ML models are unavailable. Complete Core ML setup or choose CPU.") from exc


def export_bundle(checkpoint, output, model="tiny", precision="float32", emit=print):
    """Convert the exact SAM checkpoint, preserving fixed-resolution bicubic PE."""
    require_macos()
    from unittest.mock import patch

    import coremltools as ct
    import numpy as np
    import torch
    from sam2.build_sam import build_sam2

    from .managed_setup import SAM_REVISION
    from .segmentation import file_sha256

    checkpoint, output = Path(checkpoint).resolve(), Path(output).resolve()
    if model not in ("tiny", "small") or precision not in ("float32", "float16"):
        raise ValueError("Core ML export supports SAM 2.1 Tiny/Small in float32/float16")
    if output.exists():
        manifest = read_manifest(output, checkpoint=checkpoint, model=model)
        if manifest["precision"] != precision:
            raise ValueError("Use a different export directory for a different precision")
        return manifest
    torch.set_num_threads(min(4, torch.get_num_threads()))
    suffix = "t" if model == "tiny" else "s"
    sam = build_sam2(f"configs/sam2.1/sam2.1_hiera_{suffix}.yaml", str(checkpoint),
                     device="cpu", apply_postprocessing=False)

    class ImageEncoder(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.encoder = sam.image_encoder
            self.conv0, self.conv1 = sam.sam_mask_decoder.conv_s0, sam.sam_mask_decoder.conv_s1
            self.register_buffer("no_memory", sam.no_mem_embed.detach().reshape(1, -1, 1, 1))

        def forward(self, image):
            features = self.encoder(image)["backbone_fpn"]
            return features[2] + self.no_memory, self.conv0(features[0]), self.conv1(features[1])

    class MaskDecoder(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.decoder = sam.sam_mask_decoder
            self.register_buffer("position", sam.sam_prompt_encoder.get_dense_pe().detach())
            self.register_buffer("dense", sam.sam_prompt_encoder.no_mask_embed.weight.detach().reshape(1, -1, 1, 1).expand(1, -1, 64, 64))

        def forward(self, image_embedding, features0, features1, sparse):
            masks, scores, _, _ = self.decoder.predict_masks(
                image_embeddings=image_embedding, image_pe=self.position,
                sparse_prompt_embeddings=sparse, dense_prompt_embeddings=self.dense,
                repeat_image=True, high_res_features=[features0, features1])
            return masks, scores

    def attention(query, key, value, attn_mask=None, dropout_p=0.0, is_causal=False, **kwargs):
        # An explicit stable softmax avoids a native fused Metal SDPA kernel
        # that aborts on M1/macOS 26.3. Keep the same attention mathematics.
        if attn_mask is not None or dropout_p or is_causal or kwargs:
            raise ValueError("Unsupported SAM attention configuration")
        logits = (query * (query.shape[-1] ** -0.5)) @ key.transpose(-2, -1)
        weights = torch.exp(logits - logits.amax(dim=-1, keepdim=True))
        return (weights / weights.sum(dim=-1, keepdim=True)) @ value

    # The input size is fixed at SAM's native 1024x1024. Compute its learned
    # bicubic positional embedding in Torch once; export that exact constant.
    # Replacing bicubic by bilinear changes the model and is deliberately avoided.
    trunk = sam.image_encoder.trunk
    with torch.inference_mode():
        position = trunk._get_pos_embed((256, 256)).detach()
    trunk.register_buffer("_coreml_position", position)
    original_position = trunk._get_pos_embed
    trunk._get_pos_embed = MethodType(lambda self, hw: self._coreml_position, trunk)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="coreml-export-", dir=output.parent) as temporary:
        stage = Path(temporary) / "bundle"
        stage.mkdir()
        with torch.inference_mode(), patch("torch.nn.functional.scaled_dot_product_attention", attention):
            encoder = ImageEncoder().eval()
            sample = torch.zeros(1, 3, 1024, 1024)
            emit("Tracing the SAM image encoder", flush=True)
            try:
                traced_encoder = torch.jit.trace(encoder, sample, check_trace=False)
                features = encoder(sample)
            finally:
                trunk._get_pos_embed = original_position
            decoder = MaskDecoder().eval()
            sparse = torch.zeros(DECODER_BATCH, 2, 256)
            emit("Tracing the SAM mask decoder", flush=True)
            traced_decoder = torch.jit.trace(decoder, (*features, sparse), check_trace=False)
        options = {"convert_to": "mlprogram", "minimum_deployment_target": ct.target.macOS14,
                   "compute_precision": ct.precision.FLOAT32 if precision == "float32" else ct.precision.FLOAT16,
                   "compute_units": ct.ComputeUnit.CPU_ONLY, "skip_model_load": True}
        emit("Converting the image encoder to Core ML", flush=True)
        encoder_model = ct.convert(traced_encoder, inputs=[ct.TensorType(name="image", shape=(1, 3, 1024, 1024), dtype=np.float32)],
                                   outputs=[ct.TensorType(name=n) for n in ("image_embedding", "features0", "features1")], **options)
        encoder_model.save(str(stage / "image_encoder.mlpackage"))
        emit("Converting the mask decoder to Core ML", flush=True)
        decoder_model = ct.convert(traced_decoder,
                                   inputs=[ct.TensorType(name=n, shape=tuple(t.shape), dtype=np.float32)
                                           for n, t in zip(("image_embedding", "features0", "features1", "sparse"), (*features, sparse))],
                                   outputs=[ct.TensorType(name="masks"), ct.TensorType(name="scores")], **options)
        decoder_model.save(str(stage / "mask_decoder.mlpackage"))
        manifest = {"schema": SCHEMA, "model": model, "precision": precision, "decoder_batch": DECODER_BATCH,
                    "checkpoint_sha256": file_sha256(checkpoint), "sam_revision": SAM_REVISION,
                    "coremltools": version("coremltools"), "torch": torch.__version__, "minimum_macos": "14.0",
                    "pipeline": "Core ML image encoder + mask decoder; CPU prompt encoder and postprocessing",
                    "files": {p.relative_to(stage).as_posix(): file_sha256(p) for p in sorted(stage.rglob("*")) if p.is_file()}}
        (stage / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        stage.rename(output)
    emit(f"Core ML models saved: {output}", flush=True)
    return manifest


class CoreMLSession:
    def __init__(self, config):
        require_macos()
        try:
            import coremltools as ct
        except ImportError as exc:
            raise RuntimeError("Core ML tools are not installed. Complete Core ML setup or choose CPU.") from exc

        self.directory = bundle_directory(config.checkpoint, config.coreml_model_dir)
        self.manifest = read_manifest(self.directory, checkpoint=config.checkpoint, model=config.sam2_model)
        if config.coreml_compute_units not in COMPUTE_UNITS:
            raise ValueError("This Core ML release supports the verified all compute-unit policy only")
        units = ct.ComputeUnit.ALL
        self.encoder = ct.models.MLModel(str(self.directory / "image_encoder.mlpackage"), compute_units=units)
        self.decoder = ct.models.MLModel(str(self.directory / "mask_decoder.mlpackage"), compute_units=units)

    def install(self, predictor):
        """Install graphs into a private SAM predictor, retaining its CPU pipeline."""
        import numpy as np
        import torch

        session = self

        def set_image(owner, image):
            owner.reset_predictor()
            owner._orig_hw = [image.shape[:2]]
            tensor = owner._transforms(image).unsqueeze(0).contiguous().numpy().copy()
            features = session.encoder.predict({"image": tensor})
            owner._features = {"image_embed": torch.from_numpy(features["image_embedding"].copy()),
                               "high_res_feats": [torch.from_numpy(features[name].copy()) for name in ("features0", "features1")]}
            owner._is_image_set = True

        def decode(owner, *, image_embeddings, image_pe, sparse_prompt_embeddings,
                   dense_prompt_embeddings, multimask_output, repeat_image, high_res_features):
            sparse = sparse_prompt_embeddings.detach().numpy()
            if sparse.shape[1:] != (2, 256):
                raise ValueError("This Core ML profile supports automatic single-point prompts; use CPU for other prompts")
            # This graph embeds SAM's no-mask prompt. Refuse mask-refinement
            # inputs rather than silently treating them as automatic prompts.
            expected = predictor.model.sam_prompt_encoder.no_mask_embed.weight.reshape(1, -1, 1, 1)
            if not torch.equal(dense_prompt_embeddings, expected.expand_as(dense_prompt_embeddings)):
                raise ValueError("Core ML automatic masks do not support a mask-refinement input")
            masks, scores = [], []
            for start in range(0, len(sparse), DECODER_BATCH):
                batch = sparse[start:start + DECODER_BATCH]
                count = len(batch)
                padded = np.pad(batch, ((0, DECODER_BATCH-count), (0, 0), (0, 0)))
                # Own these arrays independently of Torch's inference tensors.
                # Native Core ML may release the GIL while retaining inputs.
                inputs = {"image_embedding": np.array(image_embeddings.detach().numpy(), copy=True, order="C"),
                          "features0": np.array(high_res_features[0].detach().numpy(), copy=True, order="C"),
                          "features1": np.array(high_res_features[1].detach().numpy(), copy=True, order="C"),
                          "sparse": np.array(padded, copy=True, order="C")}
                result = session.decoder.predict(inputs)
                masks.append(result["masks"][:count].copy())
                scores.append(result["scores"][:count].copy())
            selection = slice(1, None) if multimask_output else slice(0, 1)
            return (torch.from_numpy(np.concatenate(masks)[:, selection]),
                    torch.from_numpy(np.concatenate(scores)[:, selection]), None, None)

        predictor.set_image = MethodType(set_image, predictor)
        predictor.model.sam_mask_decoder.forward = MethodType(decode, predictor.model.sam_mask_decoder)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model", choices=("tiny", "small"), default="tiny")
    parser.add_argument("--precision", choices=("float32", "float16"), default="float32")
    args = parser.parse_args(argv)
    export_bundle(args.checkpoint, args.output, args.model, args.precision)


if __name__ == "__main__":
    main()
