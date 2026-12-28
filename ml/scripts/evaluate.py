"""Evaluate a candidate on the validation split, or - once, after selection - on the test split.

Validation stage: scores `normal_holdout` + `validation`, computes metrics, selects the two
decision thresholds (see anomaly/decision.py) and writes the validation report.
Test stage: reuses the validation thresholds unchanged and refuses to overwrite an existing
test report, so the test split is used for reporting only.

Usage (from ml/):
    python scripts/evaluate.py --candidate patchcore-resnet18-10pct --stage validation
    python scripts/evaluate.py --candidate <selected> --stage test
"""

from __future__ import annotations

import argparse
import itertools
import json
import time
from pathlib import Path

import numpy as np
import torch

from anomaly.candidates import CANDIDATES, FIT_CONFIGS, FittedModel
from anomaly.data import load_image, load_mask, load_split
from anomaly.decision import Thresholds, decision_summary, select_thresholds
from anomaly.embedders import build_embedder, torch_embed_fn
from anomaly.inference import predict
from anomaly.metrics import aupro, bootstrap_interval, image_auroc, pixel_auroc
from select_model import require_selected


def deployed_size_mb(embedder: torch.nn.Module, scorer) -> float:
    """What production loads: float32 embedder weights and buffers + scoring arrays."""
    tensors = itertools.chain(embedder.parameters(), embedder.buffers())
    weights = sum(t.numel() * 4 for t in tensors if t.is_floating_point())
    if hasattr(scorer, "memory_bank"):
        arrays = scorer.memory_bank.nbytes
    else:
        arrays = scorer.mean.nbytes + scorer.inv_covariance.nbytes
    return (weights + arrays) / 2**20


def score_samples(embed_fn, scorer, root: Path, samples, with_maps: bool):
    scores, maps, masks, latencies = [], [], [], []
    for sample in samples:
        image = load_image(root, sample)
        start = time.perf_counter()
        prediction = predict(embed_fn, scorer, image)
        latencies.append((time.perf_counter() - start) * 1000)
        scores.append(prediction.score)
        if with_maps:
            maps.append(prediction.anomaly_map)
            masks.append(load_mask(root, sample))
    return np.asarray(scores), maps, masks, latencies


def metrics_block(samples, scores, maps, masks) -> dict:
    labels = np.asarray([s.is_anomalous for s in samples])
    low, high = bootstrap_interval(labels, scores)
    per_category: dict[str, list[float]] = {}
    for sample, score in zip(samples, scores, strict=True):
        per_category.setdefault(sample.category, []).append(float(score))
    return {
        "images": len(samples),
        "image_auroc": round(image_auroc(labels, scores), 4),
        "image_auroc_95ci": [round(low, 4), round(high, 4)],
        "pixel_auroc": round(pixel_auroc(np.stack(masks), np.stack(maps)), 4),
        "aupro_0.3": round(aupro(np.stack(masks), np.stack(maps)), 4),
        "score_by_category": {
            c: {
                "mean": round(float(np.mean(v)), 4),
                "min": round(float(np.min(v)), 4),
                "max": round(float(np.max(v)), 4),
            }
            for c, v in sorted(per_category.items())
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate an anomaly detection candidate.")
    parser.add_argument("--candidate", choices=sorted(CANDIDATES), required=True)
    parser.add_argument("--stage", choices=["validation", "test"], required=True)
    parser.add_argument("--root", type=Path, default=Path("datasets/mvtec_ad/metal_nut"))
    parser.add_argument("--split-file", type=Path, default=Path("splits/metal_nut_v1.json"))
    parser.add_argument("--runs", type=Path, default=Path("experiments/runs"))
    parser.add_argument("--reports", type=Path, default=Path("experiments/reports"))
    args = parser.parse_args()

    fit_name, coreset_ratio = CANDIDATES[args.candidate]
    run_dir = args.runs / fit_name
    fit_report = json.loads((run_dir / "fit.json").read_text(encoding="utf-8"))
    model = FittedModel.load(FIT_CONFIGS[fit_name], run_dir / "model.npz")
    scorer = model.scorer(coreset_ratio, fit_report.get("total_patches"))
    embedder = build_embedder(model)
    embed_fn = torch_embed_fn(embedder)
    splits = load_split(args.split_file)

    report_dir = args.reports / args.candidate
    report_path = report_dir / f"{args.stage}.json"
    report: dict = {
        "candidate": args.candidate,
        "fit": fit_name,
        "coreset_ratio": coreset_ratio,
        "memory_bank_size": len(scorer.memory_bank) if hasattr(scorer, "memory_bank") else None,
        "model_size_mb": round(deployed_size_mb(embedder, scorer), 1),
        "split_file": args.split_file.name,
        "stage": args.stage,
        "threads": torch.get_num_threads(),
    }

    if args.stage == "validation":
        holdout = splits["normal_holdout"]
        holdout_scores, _, _, _ = score_samples(embed_fn, scorer, args.root, holdout, False)
        samples = splits["validation"]
        scores, maps, masks, latencies = score_samples(embed_fn, scorer, args.root, samples, True)
        normal = list(holdout_scores) + [
            s for x, s in zip(samples, scores, strict=True) if not x.is_anomalous
        ]
        anomalous = [s for x, s in zip(samples, scores, strict=True) if x.is_anomalous]
        thresholds = select_thresholds(normal, anomalous)
        report["normal_holdout_scores"] = {
            "median": round(float(np.median(holdout_scores)), 4),
            "max": round(float(np.max(holdout_scores)), 4),
        }
        report["decision_note"] = "In-sample: thresholds were chosen on these images (optimistic)."
    else:
        require_selected(args.reports, args.candidate)
        if report_path.exists():
            raise SystemExit(f"{report_path} exists: the test split is evaluated only once.")
        validation_report = report_dir / "validation.json"
        thresholds = Thresholds(**json.loads(validation_report.read_text())["thresholds"])
        samples = splits["test"]
        scores, maps, masks, latencies = score_samples(embed_fn, scorer, args.root, samples, True)

    report["metrics"] = metrics_block(samples, scores, maps, masks)
    report["thresholds"] = thresholds.to_dict()
    report["decisions"] = decision_summary([s.category for s in samples], list(scores), thresholds)
    report["latency_ms_pytorch_local"] = {
        "p50": round(float(np.percentile(latencies, 50)), 1),
        "p95": round(float(np.percentile(latencies, 95)), 1),
    }
    report["per_image"] = [
        {"path": s.path, "score": round(float(v), 5)} for s, v in zip(samples, scores, strict=True)
    ]
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    summary = {k: v for k, v in report.items() if k != "per_image"}
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
