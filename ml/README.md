# ml/ - offline research and training

Everything needed to study the dataset, fit and evaluate the anomaly detection model, and
export the artifact used by the API. Nothing in this folder is shipped in the backend image.

| Folder | Purpose |
|---|---|
| `datasets/` | Local copy of MVTec AD (git-ignored, see `datasets/README.md`) |
| `scripts/` | Reproducible command-line steps (dataset preparation, inspection, split; fitting and evaluation in phase 3) |
| `splits/` | Versioned data splits, committed so every run uses the same images |
| `experiments/` | Reports produced by the scripts (dataset report now, metric reports in phase 3) |
| `models/` | Exported artifacts (git-ignored, see `models/README.md`) |
| `tests/` | Unit tests of the scripts |

Exploration is done with tested scripts rather than notebooks: their output is
reproducible, reviewable in diffs, and checked in CI.

## Environment

Python 3.12 in Docker, CPU only (compose profile `ml`, not started by `docker compose up`).
Phase 2 needs only NumPy, Pillow, OpenCV and Matplotlib; PyTorch and Anomalib are added
in phase 3.

```bash
docker compose --profile ml build ml

# 1. Validate and extract the archive placed in ml/datasets/
docker compose run --rm ml python scripts/prepare_dataset.py \
    --archive datasets/metal_nut.tar.xz --output datasets/mvtec_ad

# 2. Inspect the real files (report + figure)
docker compose run --rm ml python scripts/inspect_dataset.py \
    --root datasets/mvtec_ad/metal_nut \
    --report experiments/dataset_report_metal_nut.json \
    --figure ../docs/images/metal_nut_samples.jpg

# 3. Create the versioned split (deterministic, seed 42)
docker compose run --rm ml python scripts/make_splits.py \
    --root datasets/mvtec_ad/metal_nut --output splits/metal_nut_v1.json

# Lint and tests
docker compose run --rm ml ruff check .
docker compose run --rm ml pytest
```

Methodology: [`../docs/model.md`](../docs/model.md). No metric is reported before it has
actually been measured.
