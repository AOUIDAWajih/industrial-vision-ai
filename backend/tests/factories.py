"""Synthetic photos and a fake model: CI has neither the dataset nor the model weights."""

import io
from uuid import uuid4

import cv2
import numpy as np
from anomaly.artifact import Artifact
from anomaly.decision import Thresholds
from anomaly.pipeline import InspectionConfig
from PIL import Image

from app.services.inspector import Inspector

LOWER, UPPER = 1.5, 2.0


def nut(size: int = 700, shift: float = 0.0) -> Image.Image:
    """A metal-coloured cross on a dark background: accepted by the support gate."""
    image = np.full((size, size, 3), (22, 24, 30), np.uint8)
    cx, cy, reach, arm = (round(v * size) for v in (0.5 + shift, 0.5, 0.42, 0.27))
    metal = (120, 130, 125)
    cv2.rectangle(image, (cx - reach, cy - arm), (cx + reach, cy + arm), metal, -1)
    cv2.rectangle(image, (cx - arm, cy - reach), (cx + arm, cy + reach), metal, -1)
    return Image.fromarray(image)


def file_bytes(image: Image.Image, file_format: str = "PNG", **options: object) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, file_format, **options)
    return buffer.getvalue()


def grid(value: float = 1.0, rows: slice = slice(10, 16), cols: slice = slice(4, 10)) -> np.ndarray:
    """Patch scores: 1.0 everywhere but in one area."""
    scores = np.ones((32, 32), np.float32)
    scores[rows, cols] = value
    return scores


class FakeScorer:
    def __init__(self) -> None:
        self.grid = grid()

    def patch_scores(self, embedding: np.ndarray) -> np.ndarray:
        return self.grid


class FakeInspector(Inspector):
    """The real pipeline with scripted patch scores: `inspector.scores = grid(3.0)`."""

    def __init__(self) -> None:
        self._scorer = FakeScorer()
        thresholds = Thresholds(LOWER, UPPER)
        manifest = {
            "name": "fake-model",
            "method": "patchcore",
            "backbone": "none",
            "image_size": 256,
            "thresholds": thresholds.to_dict(),
            "postprocessing": InspectionConfig(thresholds).postprocessing_manifest(),
            "normal_holdout_scores": {"median": 1.2, "max": 1.4},
            "validation_metrics": {"images": 0},
            "files": {"model.npz": {"sha256": "0" * 64}},
            "licence": "test",
        }
        super().__init__(Artifact(manifest, lambda batch: batch, self._scorer))

    @property
    def scores(self) -> np.ndarray:
        return self._scorer.grid

    @scores.setter
    def scores(self, value: np.ndarray) -> None:
        self._scorer.grid = value


def new_key() -> dict[str, str]:
    return {"X-Workspace-Key": str(uuid4())}
