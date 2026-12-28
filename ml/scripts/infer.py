"""Standalone inference on one image with an exported model - no PyTorch.

Loads the ONNX feature extractor with ONNX Runtime and runs the complete pipeline (support
gate, NumPy scoring, decision, regions), exactly as the API will. Reports the decision, the
regions, latency over repeated runs and peak memory.

Usage (from ml/):
    python scripts/infer.py --artifact models/<name> --image datasets/.../test/bent/000.png \
        [--repeat 20] [--threads 1] [--output report.json]

Set OPENBLAS_NUM_THREADS to the same value as --threads: it limits NumPy's BLAS threads.
"""

from __future__ import annotations

import argparse
import json
import resource
import time
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort
from PIL import Image

from anomaly.pipeline import InspectionConfig, inspect_image
from anomaly.scoring import PadimScorer, PatchCoreScorer


def peak_rss_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


def container_limits() -> dict:
    """CPU / memory limits and peak memory of this cgroup (Linux cgroup v2), when available.

    The cgroup peak is what a host's out-of-memory killer enforces; it includes page cache.
    """
    root = Path("/sys/fs/cgroup")
    try:
        quota, period = (root / "cpu.max").read_text().split()
        memory_max = (root / "memory.max").read_text().strip()
        memory_peak = int((root / "memory.peak").read_text())
    except (OSError, ValueError):
        return {}
    return {
        "cpu_limit": None if quota == "max" else round(int(quota) / int(period), 3),
        "memory_limit_mb": None if memory_max == "max" else int(memory_max) // 2**20,
        "memory_peak_mb": memory_peak // 2**20,
    }


def load_artifact(directory: Path, threads: int):
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    options = ort.SessionOptions()
    options.intra_op_num_threads = threads
    options.inter_op_num_threads = 1
    session = ort.InferenceSession(
        str(directory / "embedder.onnx"), options, providers=["CPUExecutionProvider"]
    )
    input_name = session.get_inputs()[0].name

    def embed(batch: np.ndarray) -> np.ndarray:
        return session.run(None, {input_name: batch})[0]

    with np.load(directory / "model.npz") as arrays:
        if manifest["method"] == "patchcore":
            scorer = PatchCoreScorer(arrays["memory_bank"])
        else:
            scorer = PadimScorer(arrays["mean"], arrays["inv_covariance"])
    return manifest, embed, scorer


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the exported model on one image.")
    parser.add_argument("--artifact", type=Path, required=True)
    parser.add_argument("--image", type=Path, required=True)
    parser.add_argument("--repeat", type=int, default=10)
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--output", type=Path, help="also write the JSON result to this file")
    args = parser.parse_args()
    cv2.setNumThreads(args.threads)  # NumPy/BLAS threads: set OPENBLAS_NUM_THREADS

    start = time.perf_counter()
    manifest, embed, scorer = load_artifact(args.artifact, args.threads)
    load_seconds = time.perf_counter() - start
    config = InspectionConfig.from_manifest(manifest)

    with Image.open(args.image) as opened:
        image = opened.convert("RGB")

    latencies = []
    for _ in range(max(args.repeat, 1)):
        start = time.perf_counter()
        inspection = inspect_image(image, embed, scorer, config)
        latencies.append((time.perf_counter() - start) * 1000)

    result = {
        "model": manifest["name"],
        "image": f"{args.image.parent.name}/{args.image.name}",
        "decision": inspection.status,
        "unsupported_reasons": inspection.unsupported_reasons,
        "score": None if inspection.score is None else round(inspection.score, 5),
        "regions": [
            {"bbox": r.bbox, "area_px": round(r.area_px), "peak_score": round(r.peak_score, 4)}
            for r in inspection.regions
        ],
        "thresholds": manifest["thresholds"],
        "model_load_seconds": round(load_seconds, 2),
        "latency_ms": {
            "first": round(latencies[0], 1),
            "p50": round(float(np.percentile(latencies, 50)), 1),
            "p95": round(float(np.percentile(latencies, 95)), 1),
            "runs": len(latencies),
        },
        "peak_rss_mb": round(peak_rss_mb(), 1),
        "container": container_limits(),
        "onnxruntime": ort.__version__,
        "threads": args.threads,
    }
    text = json.dumps(result, indent=2)
    print(text)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
