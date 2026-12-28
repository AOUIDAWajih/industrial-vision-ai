"""Create the leakage-free, versioned data split for an MVTec AD category.

MVTec AD only ships train (defect-free) and test (defect-free + defective) images. To pick
decision thresholds without touching the images used for final metrics, the split is:

* fit            - defect-free train images used to fit the model;
* normal_holdout - defect-free train images never seen during fitting, used to calibrate
                   score normalisation and the "unsupported image" gate;
* validation     - half of the test images, stratified by category: threshold selection;
* test           - the other half: final metrics only, never used for any decision.

The split is deterministic (fixed seed, sorted file names) and written to JSON so every
experiment and the documentation refer to exactly the same images.

Usage (from ml/):
    python scripts/make_splits.py --root datasets/mvtec_ad/metal_nut \
        --output splits/metal_nut_v1.json
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

SPLIT_NAMES = ("fit", "normal_holdout", "validation", "test")


def build_split(
    files: dict[str, list[str]], normal_holdout: int, seed: int
) -> dict[str, list[str]]:
    """Split relative image paths grouped by 'split/category' (e.g. 'test/scratch').

    Within each test category, the validation half receives floor(n / 2) images.
    """
    rng = random.Random(seed)
    result: dict[str, list[str]] = {name: [] for name in SPLIT_NAMES}

    train_good = sorted(files["train/good"])
    if not 0 < normal_holdout < len(train_good):
        raise ValueError("normal_holdout must leave at least one image on each side")
    rng.shuffle(train_good)
    result["normal_holdout"] = sorted(train_good[:normal_holdout])
    result["fit"] = sorted(train_good[normal_holdout:])

    for group in sorted(g for g in files if g.startswith("test/")):
        images = sorted(files[group])
        rng.shuffle(images)
        half = len(images) // 2
        result["validation"].extend(images[:half])
        result["test"].extend(images[half:])

    return {name: sorted(paths) for name, paths in result.items()}


def collect_files(root: Path) -> dict[str, list[str]]:
    files: dict[str, list[str]] = {}
    for split in ("train", "test"):
        for category_dir in sorted(p for p in (root / split).iterdir() if p.is_dir()):
            files[f"{split}/{category_dir.name}"] = [
                p.relative_to(root).as_posix() for p in sorted(category_dir.glob("*.png"))
            ]
    return files


def count_by_category(paths: list[str]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for path in paths:
        category = path.split("/")[1]
        counts[category] = counts.get(category, 0) + 1
    return dict(sorted(counts.items()))


def main() -> int:
    parser = argparse.ArgumentParser(description="Create the data split of an MVTec AD category.")
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--normal-holdout", type=int, default=20)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    split = build_split(collect_files(args.root), args.normal_holdout, args.seed)
    document = {
        "dataset": "MVTec AD",
        "category": args.root.name,
        "version": args.output.stem,
        "seed": args.seed,
        "paths_relative_to": f"ml/datasets/mvtec_ad/{args.root.name}",
        "counts": {name: count_by_category(paths) for name, paths in split.items()},
        "splits": split,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(document["counts"], indent=2))
    print(f"Split written to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
