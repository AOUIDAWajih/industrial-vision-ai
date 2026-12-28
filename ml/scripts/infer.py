"""Standalone inference on one image with an exported model - no PyTorch.

Loads the ONNX feature extractor with ONNX Runtime and scores in NumPy, exactly as the
API will. Reports the score, the decision, latency over repeated runs and peak memory.

Usage (from ml/):
    python scripts/infer.py --artifact models/<name> --image datasets/.../test/bent/000.png \
        [--repeat 20] [--threads 1]
"""

from __future__ import annotations

import argparse
import json
import resource
import time
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image

from anomaly.data import preprocess
from anomaly.decision import Thresholds, decide
from anomaly.inference import predict
from anomaly.scoring import PadimScorer, PatchCoreScorer


def peak_rss_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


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
    args = parser.parse_args()

    start = time.perf_counter()
    manifest, embed, scorer = load_artifact(args.artifact, args.threads)
    load_seconds = time.perf_counter() - start
    thresholds = Thresholds(**manifest["thresholds"])

    with Image.open(args.image) as image:
        tensor = preprocess(image, manifest["image_size"])

    latencies = []
    for _ in range(max(args.repeat, 1)):
        start = time.perf_counter()
        prediction = predict(embed, scorer, tensor)
        latencies.append((time.perf_counter() - start) * 1000)

    print(
        json.dumps(
            {
                "model": manifest["name"],
                "image": args.image.name,
                "score": round(prediction.score, 5),
                "decision": decide(prediction.score, thresholds),
                "thresholds": manifest["thresholds"],
                "model_load_seconds": round(load_seconds, 2),
                "latency_ms": {
                    "first": round(latencies[0], 1),
                    "p50": round(float(np.percentile(latencies, 50)), 1),
                    "p95": round(float(np.percentile(latencies, 95)), 1),
                    "runs": len(latencies),
                },
                "peak_rss_mb": round(peak_rss_mb(), 1),
                "onnxruntime": ort.__version__,
                "threads": args.threads,
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
