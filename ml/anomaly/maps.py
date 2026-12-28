"""Turn low-resolution patch scores into image-resolution anomaly maps (NumPy + OpenCV)."""

from __future__ import annotations

import cv2
import numpy as np

GAUSSIAN_SIGMA = 4.0


def to_anomaly_map(
    patch_scores: np.ndarray, size: int, sigma: float = GAUSSIAN_SIGMA
) -> np.ndarray:
    """Bilinear upsampling of a (h, w) score grid to (size, size), then Gaussian smoothing."""
    upsampled = cv2.resize(
        patch_scores.astype(np.float32), (size, size), interpolation=cv2.INTER_LINEAR
    )
    kernel = 2 * int(round(4 * sigma)) + 1
    return cv2.GaussianBlur(upsampled, (kernel, kernel), sigmaX=sigma, sigmaY=sigma)
