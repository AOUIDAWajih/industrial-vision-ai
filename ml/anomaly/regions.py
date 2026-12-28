"""Anomalous regions: connected components of the thresholded anomaly map (NumPy + OpenCV).

Regions are found at the resolution of the anomaly map, where they are evaluated, then
expressed in pixels of the original image. They outline where the model reacts, not the exact
defect: the area can be several times larger or smaller than the annotated one (measured
ratios in docs/model.md).
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True)
class Region:
    bbox: list[float]  # [x, y, width, height]
    contours: list[list[list[float]]]  # outer outline and holes: fill with the even-odd rule
    area_px: float  # holes excluded
    length_px: float  # longer side of the smallest rotated rectangle around the region
    width_px: float  # its shorter side
    peak: list[float]  # [x, y] of the highest anomaly value
    peak_score: float


def _scale(anomaly_map: np.ndarray, width: int, height: int) -> np.ndarray:
    rows, cols = anomaly_map.shape
    return np.array([width / cols, height / rows])


def peak_location(anomaly_map: np.ndarray, width: int, height: int) -> list[float]:
    """Centre of the map's highest pixel, in original-image pixels."""
    y, x = np.unravel_index(int(np.argmax(anomaly_map)), anomaly_map.shape)
    return ((np.array([x, y]) + 0.5) * _scale(anomaly_map, width, height) - 0.5).round(1).tolist()


def extract_regions(
    anomaly_map: np.ndarray, threshold: float, width: int, height: int
) -> list[Region]:
    """Regions where the map exceeds the threshold, highest peak first.

    No minimum area: on validation images, filters up to 256 map pixels removed no false
    region, and one real region from 64 pixels.
    """
    scale = _scale(anomaly_map, width, height)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(
        (anomaly_map > threshold).astype(np.uint8), connectivity=8
    )
    regions = []
    for label in range(1, count):
        component = labels == label
        x, y, w, h, pixels = (int(v) for v in stats[label])
        contours, _ = cv2.findContours(
            component.astype(np.uint8), cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE
        )
        # Corners of the region's pixels, so that a one-pixel region has a size of one pixel.
        ys, xs = np.nonzero(component)
        corners = np.concatenate(
            [np.stack([xs + dx, ys + dy], 1) for dx in (0, 1) for dy in (0, 1)]
        )
        _, sides, _ = cv2.minAreaRect((corners * scale).astype(np.float32))
        inside = np.where(component, anomaly_map, -np.inf)
        regions.append(
            Region(
                bbox=(np.array([x, y, w, h]) * np.tile(scale, 2)).round(1).tolist(),
                contours=[((c[:, 0] + 0.5) * scale - 0.5).round(1).tolist() for c in contours],
                area_px=float(pixels * scale.prod()),
                length_px=float(max(sides)),
                width_px=float(min(sides)),
                peak=peak_location(inside, width, height),
                peak_score=float(inside.max()),
            )
        )
    return sorted(regions, key=lambda r: r.peak_score, reverse=True)
