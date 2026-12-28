"""Export a selected, validated candidate as a self-contained, PyTorch-free artifact.

Writes models/<candidate>/:
    embedder.onnx  - frozen feature extractor (dynamic batch, 3 x IMAGE_SIZE x IMAGE_SIZE input)
    model.npz      - PatchCore memory bank (already cut to the coreset size) or PaDiM Gaussians
    manifest.json  - preprocessing, thresholds from the validation report, provenance, checks

Before writing the manifest, the ONNX graph is run with ONNX Runtime on real validation images
and compared with PyTorch: embeddings, image scores and decisions. Export fails if they differ.

Usage (from ml/):
    python scripts/export_onnx.py --candidate patchcore-resnet18-10pct
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import onnx
import onnxruntime as ort
import torch

from anomaly.candidates import CANDIDATES, FIT_CONFIGS, FittedModel
from anomaly.data import IMAGE_SIZE, IMAGENET_MEAN, IMAGENET_STD, load_image, load_split
from anomaly.decision import Thresholds, decide
from anomaly.embedders import build_embedder, torch_embed_fn
from anomaly.inference import predict
from anomaly.maps import GAUSSIAN_SIGMA

LICENCE_NOTE = (
    "Fitted on MVTec AD (metal_nut), licensed CC BY-NC-SA 4.0 by MVTec Software GmbH. "
    "This artifact is derived from that dataset: non-commercial use only, with attribution, "
    "under the same licence. The source code of this project is MIT-licensed."
)
SCORE_RTOL = 1e-4  # relative tolerance between PyTorch and ONNX Runtime image scores


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def export_embedder(embedder: torch.nn.Module, path: Path, opset: int) -> None:
    embedder.eval()
    example = (torch.zeros(2, 3, IMAGE_SIZE, IMAGE_SIZE),)
    batch = torch.export.Dim("batch", min=1, max=64)
    program = torch.onnx.export(
        embedder,
        example,
        dynamo=True,
        input_names=["images"],
        output_names=["embeddings"],
        dynamic_shapes=({0: batch},),
        opset_version=opset,
        external_data=False,
    )
    program.save(str(path), external_data=False)
    onnx.checker.check_model(str(path))


def verify(embedder, session, scorer, thresholds, images) -> dict:
    """Compare PyTorch and ONNX Runtime on the same preprocessed images."""
    torch_fn = torch_embed_fn(embedder)
    input_name = session.get_inputs()[0].name

    def onnx_fn(batch: np.ndarray) -> np.ndarray:
        return session.run(None, {input_name: batch})[0]

    stacked = np.stack(images)
    reference, exported = torch_fn(stacked), onnx_fn(stacked)  # batched path
    max_abs = float(np.max(np.abs(reference - exported)))
    scale = float(np.max(np.abs(reference)))

    score_diffs, same_decisions = [], True
    for image in images:  # single-image path, as the API runs it
        a, b = predict(torch_fn, scorer, image), predict(onnx_fn, scorer, image)
        score_diffs.append(abs(a.score - b.score) / max(abs(a.score), 1e-12))
        same_decisions &= decide(a.score, thresholds) == decide(b.score, thresholds)
    checks = {
        "images": len(images),
        "embedding_max_abs_diff": max_abs,
        "embedding_max_abs_value": scale,
        "score_max_rel_diff": float(max(score_diffs)),
        "decisions_identical": bool(same_decisions),
    }
    if checks["score_max_rel_diff"] > SCORE_RTOL or not same_decisions:
        raise SystemExit(f"ONNX export does not match PyTorch: {checks}")
    return checks


def main() -> int:
    parser = argparse.ArgumentParser(description="Export a validated candidate to ONNX.")
    parser.add_argument("--candidate", choices=sorted(CANDIDATES), required=True)
    parser.add_argument("--root", type=Path, default=Path("datasets/mvtec_ad/metal_nut"))
    parser.add_argument("--split-file", type=Path, default=Path("splits/metal_nut_v1.json"))
    parser.add_argument("--runs", type=Path, default=Path("experiments/runs"))
    parser.add_argument("--reports", type=Path, default=Path("experiments/reports"))
    parser.add_argument("--out", type=Path, default=Path("models"))
    parser.add_argument("--opset", type=int, default=18)
    parser.add_argument("--verify-images", type=int, default=10)
    args = parser.parse_args()

    fit_name, coreset_ratio = CANDIDATES[args.candidate]
    run_dir = args.runs / fit_name
    fit_report = json.loads((run_dir / "fit.json").read_text(encoding="utf-8"))
    validation = json.loads(
        (args.reports / args.candidate / "validation.json").read_text(encoding="utf-8")
    )
    config = FIT_CONFIGS[fit_name]
    model = FittedModel.load(config, run_dir / "model.npz")
    scorer = model.scorer(coreset_ratio, fit_report.get("total_patches"))
    thresholds = Thresholds(**validation["thresholds"])
    embedder = build_embedder(model)

    out_dir = args.out / args.candidate
    out_dir.mkdir(parents=True, exist_ok=True)
    onnx_path, arrays_path = out_dir / "embedder.onnx", out_dir / "model.npz"
    export_embedder(embedder, onnx_path, args.opset)
    if config["method"] == "patchcore":
        np.savez(arrays_path, memory_bank=scorer.memory_bank)
    else:
        np.savez(arrays_path, mean=scorer.mean, inv_covariance=scorer.inv_covariance)

    session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    samples = load_split(args.split_file)["validation"]
    picked = np.linspace(0, len(samples) - 1, min(args.verify_images, len(samples))).astype(int)
    images = [load_image(args.root, samples[i]) for i in picked]
    checks = verify(embedder, session, scorer, thresholds, images)

    manifest = {
        "name": args.candidate,
        "method": config["method"],
        "backbone": config["backbone"],
        "image_size": IMAGE_SIZE,
        "preprocessing": {
            "color": "RGB",
            "resize": f"whole image to {IMAGE_SIZE}x{IMAGE_SIZE}, bilinear, no crop",
            "normalize_mean": IMAGENET_MEAN.tolist(),
            "normalize_std": IMAGENET_STD.tolist(),
            "layout": "NCHW float32",
        },
        "score": "image score = highest patch score",
        "anomaly_map": {"upsampling": "bilinear to input size", "gaussian_sigma": GAUSSIAN_SIGMA},
        "thresholds": thresholds.to_dict(),
        "decision_rule": (
            "score < lower: CONFORMING; score > upper: NON_CONFORMING; otherwise REVIEW_REQUIRED"
        ),
        "normal_holdout_scores": validation["normal_holdout_scores"],
        "validation_metrics": {
            k: validation["metrics"][k]
            for k in ("images", "image_auroc", "image_auroc_95ci", "pixel_auroc", "aupro_0.3")
        },
        "fit": {
            "config": fit_name,
            "fit_images": fit_report["fit_images"],
            "coreset_ratio": coreset_ratio,
            "memory_bank_size": validation.get("memory_bank_size"),
            "split_file": validation["split_file"],
        },
        "onnx_check": checks,
        "files": {
            "embedder.onnx": {
                "sha256": sha256(onnx_path),
                "mb": round(onnx_path.stat().st_size / 2**20, 1),
            },
            "model.npz": {
                "sha256": sha256(arrays_path),
                "mb": round(arrays_path.stat().st_size / 2**20, 1),
            },
        },
        "exported_with": {
            "torch": torch.__version__,
            "onnx": onnx.__version__,
            "onnxruntime": ort.__version__,
            "opset": args.opset,
        },
        "exported_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "licence": LICENCE_NOTE,
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", "utf-8")
    print(json.dumps({k: manifest[k] for k in ("name", "onnx_check", "files")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
