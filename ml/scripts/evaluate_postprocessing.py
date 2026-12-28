"""Evaluate the steps around the model - support gate, regions, areas - on the exported artifact.

Runs the production pipeline (anomaly/pipeline.py, ONNX Runtime, no PyTorch).

Validation stage: checks the gate on every `fit`, `normal_holdout` and `validation` image,
compares pixel thresholds, measures regions, and runs a few out-of-domain sanity images.
Test stage: once, after the parameters are frozen. It refuses to run if the parameters differ
from the validation report, for a candidate that was not selected, or if a report exists.

Usage (from ml/):
    python scripts/evaluate_postprocessing.py --candidate <selected> --stage validation
    python scripts/evaluate_postprocessing.py --candidate <selected> --stage test
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from anomaly.artifact import load_artifact
from anomaly.data import load_mask, load_split
from anomaly.decision import CONFORMING, decide
from anomaly.part import segment_part
from anomaly.pipeline import UNSUPPORTED_IMAGE, InspectionConfig, inspect_image
from anomaly.support import unsupported_reasons
from select_model import require_selected

SWEEP = [round(1.60 + 0.05 * i, 2) for i in range(11)]
MIN_AREAS = [0, 16, 32, 64, 128, 256]  # map pixels, for the minimum-area comparison


def components(mask: np.ndarray) -> list[np.ndarray]:
    count, labels = cv2.connectedComponents(mask.astype(np.uint8), connectivity=8)
    return [labels == label for label in range(1, count)]


def ratio(numerator: float, denominator: float) -> float | None:
    return round(float(numerator / denominator), 4) if denominator else None


def pixel_f1(maps: np.ndarray, masks: np.ndarray, threshold: float) -> float | None:
    predicted = maps > threshold
    return ratio(2 * (predicted & masks).sum(), predicted.sum() + masks.sum())


def region_metrics(categories: np.ndarray, maps, masks, threshold: float) -> dict:
    """Agreement between thresholded maps and annotated masks, at map resolution."""
    predicted = maps > threshold
    per_category = {}
    for category in sorted(set(categories) - {"good"}):
        chosen = categories == category
        p, m = predicted[chosen], masks[chosen]
        inter, union = (p & m).sum((1, 2)), (p | m).sum((1, 2))
        area_ratio = p.sum((1, 2)) / m.sum((1, 2))
        per_category[category] = {
            "images": int(chosen.sum()),
            "mean_iou": round(float((inter / union).mean()), 4),
            "images_with_a_region_on_the_defect": int((inter > 0).sum()),
            "region_area_over_annotated_area": {
                "median": round(float(np.median(area_ratio)), 2),
                "min": round(float(area_ratio.min()), 2),
                "max": round(float(area_ratio.max()), 2),
            },
        }
    annotated = [(p, c) for p, m in zip(predicted, masks, strict=True) for c in components(m)]
    found = [
        (c, m)
        for p, m, category in zip(predicted, masks, categories, strict=True)
        if category != "good"
        for c in components(p)
    ]
    on_defect = [int(c.sum()) for c, m in found if (c & m).any()]
    off_defect = [int(c.sum()) for c, m in found if not (c & m).any()]
    good = predicted[categories == "good"]
    return {
        "pooled_pixel_f1": pixel_f1(maps, masks, threshold),
        "pooled_pixel_precision": ratio((predicted & masks).sum(), predicted.sum()),
        "pooled_pixel_recall": ratio((predicted & masks).sum(), masks.sum()),
        "annotated_regions": len(annotated),
        "annotated_regions_touched": sum(bool((p & c).any()) for p, c in annotated),
        "regions_on_defective_images": {
            "touching_the_annotation": len(on_defect),
            "elsewhere": len(off_defect),
        },
        "regions_kept_by_minimum_area_px": {
            str(a): {
                "touching": sum(v >= a for v in on_defect),
                "elsewhere": sum(v >= a for v in off_defect),
            }
            for a in MIN_AREAS
        },
        "good_images_with_a_region": f"{int(good.any((1, 2)).sum())} / {len(good)}",
        "per_category": per_category,
    }


def geometry_row(image: Image.Image, config: InspectionConfig) -> tuple[dict, list[str]]:
    rgb = image.convert("RGB")
    background, part = segment_part(np.asarray(rgb))
    row = {"background_level": background.level, "background_spread": background.spread}
    if part is not None:
        row |= {
            "area_fraction": part.area_fraction,
            "solidity": part.solidity,
            "centre_offset": part.centre_offset,
            "enclosing_diameter_fraction": part.enclosing_diameter_px / min(rgb.size),
        }
    return row, unsupported_reasons(*rgb.size, background, part, config.support)


def gate_report(root: Path, samples, config: InspectionConfig) -> dict:
    ranges: dict[str, dict[str, list[float]]] = {}
    rejected = []
    for sample in samples:
        with Image.open(root / sample.path) as image:
            row, reasons = geometry_row(image, config)
        if reasons:
            rejected.append({"path": sample.path, "reasons": reasons})
        for key, value in row.items():
            ranges.setdefault(sample.category, {}).setdefault(key, []).append(value)
    return {
        "images": len(samples),
        "rejected": len(rejected),
        "rejected_images": rejected,
        "observed_ranges": {
            c: {k: [round(min(v), 4), round(max(v), 4)] for k, v in rows.items()}
            for c, rows in sorted(ranges.items())
        },
    }


def out_of_domain_images(good: Image.Image) -> dict[str, Image.Image]:
    """Sanity cases, not a benchmark: some of them were looked at when choosing the limits."""
    from sklearn.datasets import load_sample_images

    base = np.asarray(good.convert("RGB"))
    n = base.shape[0]
    china, flower = load_sample_images().images
    square = min(china.shape[:2])
    small = np.full((2 * n, 2 * n, 3), 28, np.uint8)
    small[n // 2 : n // 2 + n, n // 2 : n // 2 + n] = base
    disc = cv2.circle(np.full_like(base, 28), (n // 2, n // 2), 300, (110, 120, 115), -1)
    foreground = np.abs(base.astype(int) - 28).max(axis=2, keepdims=True) > 20
    wide = np.full((n, n * 3 // 2, 3), 28, np.uint8)
    wide[:, n // 4 : n // 4 + n] = base
    arrays = {
        "photo_building": china[:square, :square],
        "photo_flower": flower[:square, :square],
        "black": np.zeros_like(base),
        "uniform_grey": np.full_like(base, 128),
        "noise": np.random.default_rng(0).integers(0, 256, base.shape, dtype=np.uint8),
        "good_part_inverted_colours": 255 - base,
        "good_part_white_background": np.where(foreground, base, 240).astype(np.uint8),
        "good_part_zoomed_in": base[n // 4 : 3 * n // 4, n // 4 : 3 * n // 4],
        "good_part_too_far": small,
        "good_part_off_centre": np.roll(base, 200, axis=1),
        "good_part_wide_frame": wide,
        "good_part_thumbnail": cv2.resize(base, (128, 128), interpolation=cv2.INTER_AREA),
        "plain_disc": disc,
        "good_part_overexposed": np.clip(base * 1.6, 0, 255).astype(np.uint8),
        "good_part_underexposed": (base * 0.4).astype(np.uint8),
        "good_part_blurred": cv2.GaussianBlur(base, (0, 0), 8),
    }
    return {name: Image.fromarray(np.ascontiguousarray(a)) for name, a in arrays.items()}


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate the gate, regions and areas.")
    parser.add_argument("--candidate", required=True)
    parser.add_argument("--stage", choices=["validation", "test"], required=True)
    parser.add_argument("--root", type=Path, default=Path("datasets/mvtec_ad/metal_nut"))
    parser.add_argument("--split-file", type=Path, default=Path("splits/metal_nut_v1.json"))
    parser.add_argument("--models", type=Path, default=Path("models"))
    parser.add_argument("--reports", type=Path, default=Path("experiments/reports"))
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()

    require_selected(args.reports, args.candidate)
    report_dir = args.reports / args.candidate
    report_path = report_dir / f"postprocessing_{args.stage}.json"
    artifact = load_artifact(args.models / args.candidate, args.threads)
    manifest, embed, scorer = artifact.manifest, artifact.embed, artifact.scorer
    config = InspectionConfig.from_manifest(manifest)
    if args.stage == "test":
        if report_path.exists():
            raise SystemExit(f"{report_path} exists: the test split is evaluated only once.")
        validation = json.loads((report_dir / "postprocessing_validation.json").read_text("utf-8"))
        if validation["parameters"] != config.postprocessing_manifest():
            raise SystemExit("parameters changed since validation: run the validation stage again")

    splits = load_split(args.split_file)
    names = ["fit", "normal_holdout", "validation"] if args.stage == "validation" else ["test"]
    scored_names = names[1:] or names
    samples = [s for name in scored_names for s in splits[name]]

    gate = {name: gate_report(args.root, splits[name], config) for name in names}
    per_image, maps, masks, categories = [], [], [], []
    for sample in samples:
        with Image.open(args.root / sample.path) as image:
            result = inspect_image(image, embed, scorer, config)
        per_image.append(
            {
                "path": sample.path,
                "status": result.status,
                "score": None if result.score is None else round(result.score, 5),
                "regions": len(result.regions),
                "region_area_px": round(sum(r.area_px for r in result.regions)),
                "unlocalised": result.unlocalised_peak is not None,
            }
        )
        if result.status != UNSUPPORTED_IMAGE:
            maps.append(result.anomaly_map)
            masks.append(load_mask(args.root, sample))
            categories.append(sample.category)
    maps, masks, categories = np.stack(maps), np.stack(masks), np.asarray(categories)

    # The decisions of the PyTorch evaluation must be reproduced by the deployed pipeline.
    reference = json.loads((report_dir / f"{args.stage}.json").read_text("utf-8"))
    expected = {r["path"]: r["score"] for r in reference["per_image"]}
    differences = [
        abs(r["score"] - expected[r["path"]])
        for r in per_image
        if r["score"] is not None and r["path"] in expected
    ]

    different = [
        r["path"]
        for r in per_image
        if r["score"] is not None
        and r["path"] in expected
        and r["status"] != decide(expected[r["path"]], config.thresholds)
    ]

    report = {
        "candidate": args.candidate,
        "stage": args.stage,
        "scored_splits": scored_names,
        "model_files": manifest["files"],
        "parameters": config.postprocessing_manifest(),
        "gate": gate,
        "score_max_abs_diff_with_pytorch_report": round(max(differences), 6),
        "decisions_different_from_pytorch": different,
        "status_by_category": {
            c: dict(Counter(r["status"] for r in per_image if r["path"].split("/")[1] == c))
            for c in sorted({s.category for s in samples})
        },
        "conforming_images_with_map_above_threshold": sum(
            bool((m > config.pixel_threshold).any())
            for m, r in zip(
                maps, [r for r in per_image if r["status"] != UNSUPPORTED_IMAGE], strict=True
            )
            if r["status"] == CONFORMING
        ),
        "suspicious_images_without_region": [r["path"] for r in per_image if r["unlocalised"]],
        "regions": region_metrics(categories, maps, masks, config.pixel_threshold),
    }
    if args.stage == "validation":
        report["pixel_f1_sweep"] = {str(t): pixel_f1(maps, masks, t) for t in SWEEP}
        with Image.open(args.root / splits["normal_holdout"][0].path) as good:
            cases = out_of_domain_images(good)
        report["out_of_domain_sanity"] = {}
        for name, image in cases.items():
            result = inspect_image(image, embed, scorer, config)
            report["out_of_domain_sanity"][name] = {
                "status": result.status,
                "reasons": result.unsupported_reasons,
                "score": None if result.score is None else round(result.score, 4),
            }
    report["per_image"] = per_image
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "per_image"}, indent=2))
    if args.stage == "validation" and any(g["rejected"] for g in gate.values()):
        raise SystemExit("the gate rejects calibration images: widen the limits")
    if args.stage == "validation" and different:
        raise SystemExit(f"the deployed artifact and PyTorch disagree on {different}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
