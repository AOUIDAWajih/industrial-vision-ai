"""Inspect an extracted MVTec AD category from the real files.

Reports counts per split and category, image and mask formats, mask statistics per defect
type (area, connected components, bounding boxes), image/mask correspondence, exact
duplicates between train and test, and renders a figure of representative samples.

Usage (from ml/):
    python scripts/inspect_dataset.py --root datasets/mvtec_ad/metal_nut \
        --report experiments/dataset_report_metal_nut.json \
        --figure ../docs/images/metal_nut_samples.jpg
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

import cv2
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image

ATTRIBUTION = "Images: MVTec AD (metal_nut), © MVTec Software GmbH, CC BY-NC-SA 4.0"


def list_images(root: Path) -> dict[str, list[Path]]:
    """Map 'split/category' to its sorted image paths."""
    groups: dict[str, list[Path]] = {}
    for split in ("train", "test"):
        for category_dir in sorted(p for p in (root / split).iterdir() if p.is_dir()):
            groups[f"{split}/{category_dir.name}"] = sorted(category_dir.glob("*.png"))
    return groups


def mask_path_for(root: Path, image_path: Path) -> Path:
    return root / "ground_truth" / image_path.parent.name / f"{image_path.stem}_mask.png"


def describe(values: list[float], digits: int = 4) -> dict[str, float]:
    array = np.asarray(values, dtype=float)
    return {
        "mean": round(float(array.mean()), digits),
        "median": round(float(np.median(array)), digits),
        "min": round(float(array.min()), digits),
        "max": round(float(array.max()), digits),
    }


def mask_statistics(mask: np.ndarray) -> dict[str, float]:
    binary = (mask > 0).astype(np.uint8)
    n_labels, _, stats, _ = cv2.connectedComponentsWithStats(binary, connectivity=8)
    components = stats[1:]  # label 0 is the background
    has_components = len(components) > 0
    widths = components[:, cv2.CC_STAT_WIDTH]
    heights = components[:, cv2.CC_STAT_HEIGHT]
    return {
        "area_fraction": float(binary.mean()),
        "components": float(n_labels - 1),
        "largest_bbox_width": float(widths.max()) if has_components else 0.0,
        "largest_bbox_height": float(heights.max()) if has_components else 0.0,
    }


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inspect(root: Path) -> dict:
    groups = list_images(root)
    image_formats: Counter[str] = Counter()
    mask_formats: Counter[str] = Counter()
    missing_masks: list[str] = []
    per_defect: dict[str, list[dict[str, float]]] = {}

    for group, paths in groups.items():
        for path in paths:
            with Image.open(path) as image:
                image_formats[f"{image.width}x{image.height} {image.mode}"] += 1
                image_size = image.size
            if group.startswith("test/") and not group.endswith("/good"):
                mask_file = mask_path_for(root, path)
                if not mask_file.exists():
                    missing_masks.append(str(path.relative_to(root)))
                    continue
                with Image.open(mask_file) as mask_image:
                    mask = np.asarray(mask_image)
                    values = sorted(int(v) for v in np.unique(mask))
                    size_ok = "same size" if mask_image.size == image_size else "SIZE MISMATCH"
                    mask_formats[f"{mask_image.mode} values={values} {size_ok}"] += 1
                per_defect.setdefault(path.parent.name, []).append(mask_statistics(mask))

    expected_masks = {
        mask_path_for(root, p).resolve()
        for g, ps in groups.items()
        if g.startswith("test/") and not g.endswith("/good")
        for p in ps
    }
    orphan_masks = sorted(
        str(p.relative_to(root))
        for p in (root / "ground_truth").rglob("*.png")
        if p.resolve() not in expected_masks
    )

    train_hashes = {sha256(p) for g, ps in groups.items() if g.startswith("train/") for p in ps}
    test_hashes = {sha256(p) for g, ps in groups.items() if g.startswith("test/") for p in ps}

    return {
        "dataset": "MVTec AD",
        "category": root.name,
        "counts": {group: len(paths) for group, paths in groups.items()},
        "image_formats": dict(image_formats),
        "mask_formats": dict(mask_formats),
        "mask_statistics": {
            defect: {
                "images": len(rows),
                "area_fraction": describe([r["area_fraction"] for r in rows]),
                "connected_components": describe([r["components"] for r in rows], digits=2),
                "largest_bbox_width_px": describe([r["largest_bbox_width"] for r in rows], 1),
                "largest_bbox_height_px": describe([r["largest_bbox_height"] for r in rows], 1),
            }
            for defect, rows in sorted(per_defect.items())
        },
        "missing_masks": missing_masks,
        "orphan_masks": orphan_masks,
        "exact_duplicates_between_train_and_test": len(train_hashes & test_hashes),
    }


def render_figure(root: Path, output: Path, seed: int = 0) -> None:
    rng = random.Random(seed)
    groups = list_images(root)
    train_samples = rng.sample(groups["train/good"], 5)
    test_categories = ["good"] + sorted(
        g.split("/")[1] for g in groups if g.startswith("test/") and not g.endswith("/good")
    )
    test_samples = [rng.choice(groups[f"test/{c}"]) for c in test_categories]

    fig, axes = plt.subplots(3, 5, figsize=(12.5, 8.4))
    for ax, path in zip(axes[0], train_samples, strict=True):
        ax.imshow(Image.open(path).convert("RGB"))
        ax.set_title(f"train/good/{path.name}", fontsize=8)
    for col, (category, path) in enumerate(zip(test_categories, test_samples, strict=True)):
        image = np.asarray(Image.open(path).convert("RGB"))
        axes[1][col].imshow(image)
        axes[1][col].set_title(f"test/{category}/{path.name}", fontsize=8)
        overlay = image.copy()
        if category == "good":
            axes[2][col].set_title("no ground-truth mask", fontsize=8)
        else:
            mask = np.asarray(Image.open(mask_path_for(root, path))) > 0
            overlay[mask] = (0.45 * overlay[mask] + 0.55 * np.array([230, 40, 40])).astype(np.uint8)
            contours, _ = cv2.findContours(
                mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
            )
            cv2.drawContours(overlay, contours, -1, (255, 60, 60), 3)
            axes[2][col].set_title(f"mask: {category} ({mask.mean():.1%} of image)", fontsize=8)
        axes[2][col].imshow(overlay)
    for ax in axes.flat:
        ax.axis("off")
    fig.text(
        0.01,
        0.985,
        "Row 1: defect-free training images  ·  Row 2: test images  ·  "
        "Row 3: ground-truth anomaly masks",
        fontsize=9,
        va="top",
    )
    fig.text(0.01, 0.005, ATTRIBUTION, fontsize=7, color="#555555")
    fig.tight_layout(rect=(0, 0.02, 1, 0.97))
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=100, pil_kwargs={"quality": 85})
    plt.close(fig)


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect an MVTec AD category.")
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--figure", type=Path)
    args = parser.parse_args()

    report = inspect(args.root)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    if args.figure:
        render_figure(args.root, args.figure)
        print(f"Figure written to {args.figure}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
