"""Dataset access and preprocessing (NumPy + Pillow only, shared with production inference)."""

from __future__ import annotations

import json
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

IMAGE_SIZE = 256
IMAGENET_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
IMAGENET_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


@dataclass(frozen=True)
class Sample:
    """One image of the split file, e.g. path='test/bent/003.png'."""

    path: str

    @property
    def category(self) -> str:
        return self.path.split("/")[1]

    @property
    def is_anomalous(self) -> bool:
        return self.category != "good"

    @property
    def mask_path(self) -> str:
        stem = Path(self.path).stem
        return f"ground_truth/{self.category}/{stem}_mask.png"


def load_split(split_file: Path) -> dict[str, list[Sample]]:
    document = json.loads(split_file.read_text(encoding="utf-8"))
    return {name: [Sample(p) for p in paths] for name, paths in document["splits"].items()}


def preprocess(image: Image.Image, size: int = IMAGE_SIZE) -> np.ndarray:
    """Full-image resize (no crop: the part fills ~90 % of the frame) + ImageNet normalisation.

    Returns a float32 array of shape (3, size, size).
    """
    resized = image.convert("RGB").resize((size, size), Image.Resampling.BILINEAR)
    array = np.asarray(resized, dtype=np.float32) / 255.0
    return ((array - IMAGENET_MEAN) / IMAGENET_STD).transpose(2, 0, 1).copy()


def load_image(root: Path, sample: Sample, size: int = IMAGE_SIZE) -> np.ndarray:
    with Image.open(root / sample.path) as image:
        return preprocess(image, size)


def load_mask(root: Path, sample: Sample, size: int = IMAGE_SIZE) -> np.ndarray:
    """Boolean ground-truth mask at the model resolution (all False for good images)."""
    if not sample.is_anomalous:
        return np.zeros((size, size), dtype=bool)
    with Image.open(root / sample.mask_path) as mask:
        resized = mask.convert("L").resize((size, size), Image.Resampling.NEAREST)
    return np.asarray(resized) > 0


def iter_batches(
    root: Path, samples: Sequence[Sample], batch_size: int, size: int = IMAGE_SIZE
) -> Iterator[tuple[np.ndarray, list[Sample]]]:
    for start in range(0, len(samples), batch_size):
        chunk = list(samples[start : start + batch_size])
        yield np.stack([load_image(root, s, size) for s in chunk]), chunk
