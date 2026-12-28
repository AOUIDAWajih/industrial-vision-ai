"""Fit one candidate configuration on the `fit` split (defect-free training images only).

Usage (from ml/):
    python scripts/fit.py --config patchcore-resnet18
"""

from __future__ import annotations

import argparse
import json
import platform
import resource
import time
from datetime import UTC, datetime
from pathlib import Path

import torch

from anomaly.candidates import FIT_CONFIGS, SEED, FittedModel
from anomaly.data import iter_batches, load_split
from anomaly.models import PadimEmbedder, PatchCoreEmbedder, fit_padim, fit_patchcore


def peak_rss_mb() -> float:
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024  # Linux: kilobytes


def main() -> int:
    parser = argparse.ArgumentParser(description="Fit an anomaly detection candidate.")
    parser.add_argument("--config", choices=sorted(FIT_CONFIGS), required=True)
    parser.add_argument("--root", type=Path, default=Path("datasets/mvtec_ad/metal_nut"))
    parser.add_argument("--split-file", type=Path, default=Path("splits/metal_nut_v1.json"))
    parser.add_argument("--runs", type=Path, default=Path("experiments/runs"))
    parser.add_argument("--batch-size", type=int, default=8)
    args = parser.parse_args()

    config = FIT_CONFIGS[args.config]
    torch.manual_seed(SEED)
    samples = load_split(args.split_file)["fit"]
    if any(s.is_anomalous for s in samples):
        raise ValueError("the fit split must contain defect-free images only")

    def make_batches():
        return (batch for batch, _ in iter_batches(args.root, samples, args.batch_size))

    start = time.perf_counter()
    if config["method"] == "patchcore":
        embedder = PatchCoreEmbedder(config["backbone"])
        bank, total_patches = fit_patchcore(
            embedder, make_batches, config["coreset_ratio"], seed=SEED
        )
        model = FittedModel(config, {"memory_bank": bank})
        details = {"total_patches": total_patches, "memory_bank_shape": list(bank.shape)}
    else:
        embedder = PadimEmbedder(config["backbone"], config["channels"], seed=SEED)
        mean, inverse = fit_padim(embedder, make_batches())
        model = FittedModel(
            config,
            {
                "mean": mean,
                "inv_covariance": inverse,
                "channel_index": embedder.channel_index.numpy(),
            },
        )
        details = {"positions": mean.shape[0], "channels": mean.shape[1]}
    elapsed = time.perf_counter() - start

    run_dir = args.runs / args.config
    # Backbone weights are the public torchvision ImageNet weights: only fitted arrays are saved.
    model.save(run_dir / "model.npz")
    report = {
        "config_name": args.config,
        "config": config,
        "fit_images": len(samples),
        **details,
        "fit_seconds": round(elapsed, 1),
        "peak_rss_mb": round(peak_rss_mb(), 1),
        "artifact_mb": round((run_dir / "model.npz").stat().st_size / 1024**2, 1),
        "torch": torch.__version__,
        "threads": torch.get_num_threads(),
        "machine": platform.processor() or platform.machine(),
        "fitted_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }
    (run_dir / "fit.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
