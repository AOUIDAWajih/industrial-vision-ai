"""Model-agnostic prediction: embedder (PyTorch or ONNX) + NumPy scorer -> score and map."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

from anomaly.maps import to_anomaly_map

EmbedFn = Callable[[np.ndarray], np.ndarray]  # (B, 3, H, W) -> (B, D, h, w)


class Scorer:  # structural type shared by PatchCoreScorer and PadimScorer
    def patch_scores(self, embedding: np.ndarray) -> np.ndarray: ...


@dataclass(frozen=True)
class Prediction:
    score: float  # image anomaly score: highest patch score
    anomaly_map: np.ndarray  # (H, W) float32, same resolution as the model input


def predict(embed_fn: EmbedFn, scorer: Scorer, image: np.ndarray) -> Prediction:
    """image: preprocessed (3, H, W) float32 array."""
    embedding = embed_fn(image[None])[0]
    patch_scores = scorer.patch_scores(embedding)
    return Prediction(
        score=float(patch_scores.max()),
        anomaly_map=to_anomaly_map(patch_scores, image.shape[-1]),
    )
