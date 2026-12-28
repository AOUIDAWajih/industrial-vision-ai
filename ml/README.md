# ml/ - offline research and training

Everything needed to study the dataset, fit and evaluate the anomaly detection model, and
export the artifact used by the API. Nothing in this folder is shipped in the backend image.

| Folder | Purpose |
|---|---|
| `datasets/` | Local copy of MVTec AD (git-ignored, see `datasets/README.md`) |
| `notebooks/` | Exploration and visualisation (phase 2) |
| `scripts/` | Reproducible fitting, evaluation and export scripts (phase 3) |
| `experiments/` | Configs and metric reports of each run (phase 3) |
| `models/` | Exported artifacts (git-ignored, see `models/README.md`) |

The training environment (PyTorch, Anomalib) is pinned to Python 3.12 and runs in Docker,
on CPU. Its requirements are added in phase 2, after the dataset has been inspected.

Methodology and results will be documented in [`../docs/model.md`](../docs/model.md).
No metric is reported before it has actually been measured.
