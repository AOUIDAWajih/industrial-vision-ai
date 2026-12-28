"""Candidate model configurations and fitted-artifact storage.

The candidate list is fixed before any evaluation. PatchCore memory banks are stored in
greedy-selection order, so a smaller coreset is simply a prefix of the fitted bank: both
coreset ratios are evaluated from a single fit.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from anomaly.scoring import PadimScorer, PatchCoreScorer

FIT_CONFIGS: dict[str, dict] = {
    "patchcore-resnet18": {"method": "patchcore", "backbone": "resnet18", "coreset_ratio": 0.10},
    "patchcore-wide_resnet50_2": {
        "method": "patchcore",
        "backbone": "wide_resnet50_2",
        "coreset_ratio": 0.10,
    },
    # PaDiM stores one covariance per position: with Wide-ResNet-50 (550 channels at 64x64
    # positions) that is ~5 GB, beyond this machine's Docker memory, so only ResNet-18.
    "padim-resnet18": {"method": "padim", "backbone": "resnet18", "channels": 100},
}

# Evaluated candidates: (fit config, coreset ratio or None for PaDiM)
CANDIDATES: dict[str, tuple[str, float | None]] = {
    "patchcore-resnet18-10pct": ("patchcore-resnet18", 0.10),
    "patchcore-resnet18-1pct": ("patchcore-resnet18", 0.01),
    "patchcore-wide_resnet50_2-10pct": ("patchcore-wide_resnet50_2", 0.10),
    "patchcore-wide_resnet50_2-1pct": ("patchcore-wide_resnet50_2", 0.01),
    "padim-resnet18": ("padim-resnet18", None),
}

SEED = 0


@dataclass
class FittedModel:
    config: dict
    arrays: dict[str, np.ndarray]

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        np.savez(path, **self.arrays)

    @classmethod
    def load(cls, config: dict, path: Path) -> FittedModel:
        with np.load(path) as data:
            return cls(config, {key: data[key] for key in data.files})

    def scorer(self, coreset_ratio: float | None, total_patches: int | None = None):
        if self.config["method"] == "patchcore":
            bank = self.arrays["memory_bank"]
            if coreset_ratio is not None and total_patches is not None:
                size = int(np.ceil(coreset_ratio * total_patches))
                bank = bank[: min(size, len(bank))]
            return PatchCoreScorer(bank)
        return PadimScorer(self.arrays["mean"], self.arrays["inv_covariance"])
