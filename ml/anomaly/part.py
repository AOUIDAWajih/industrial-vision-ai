"""Locate the part on its uniform background (NumPy + OpenCV, no model involved).

The background colour is the median of a thin frame along the image border; a pixel belongs
to the part when any RGB channel differs from it by more than BACKGROUND_DISTANCE. A global
Otsu threshold was tried first and rejected: dark blue stains on the part's edge fell below
it, so the outline was wrong precisely on defective parts.
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

WORK_SIZE = 700  # longer side used for segmentation (native MVTec size): the blur is in pixels
BLUR_SIGMA = 2.0
BACKGROUND_DISTANCE = 12.0  # grey levels; outline stable between 8 and 20 on calibration images
BORDER_FRACTION = 0.02
OUTLINE_TOLERANCE = 1.0  # simplification of the returned polygon, in working pixels


@dataclass(frozen=True)
class Background:
    level: float  # brightest channel of the background colour, 0-255
    spread: float  # mean deviation of the border from that colour, 0-255


@dataclass(frozen=True)
class Part:
    """Silhouette of the part, in pixels of the original image. The central hole is included."""

    outline: list[list[float]]  # polygon [[x, y], ...]
    area_px: float
    enclosing_diameter_px: float  # sensitive to bent tabs: never use it to calibrate a scale
    area_fraction: float  # of the image
    solidity: float  # area / convex hull area
    centre_offset: float  # distance from the image centre, in fractions of width and height


def segment_part(rgb: np.ndarray) -> tuple[Background, Part | None]:
    """rgb: (H, W, 3) uint8. The part is None when nothing stands out from the background."""
    height, width = rgb.shape[:2]
    scale = WORK_SIZE / max(height, width)
    if scale != 1:
        size = (max(1, round(width * scale)), max(1, round(height * scale)))
        rgb = cv2.resize(rgb, size, interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
    rows, cols = rgb.shape[:2]
    smooth = cv2.GaussianBlur(rgb, (0, 0), BLUR_SIGMA).astype(np.float32)

    b = max(2, round(BORDER_FRACTION * min(rows, cols)))
    frame = np.concatenate(
        [side.reshape(-1, 3) for side in (smooth[:b], smooth[-b:], smooth[:, :b], smooth[:, -b:])]
    )
    colour = np.median(frame, axis=0)
    background = Background(
        level=float(colour.max()),
        spread=float(np.abs(frame - colour).max(axis=1).mean()),
    )

    # inRange tests "every channel within the distance", 20 times faster than NumPy's max(axis=2).
    reference = colour.astype(float)
    mask = 255 - cv2.inRange(
        smooth, reference - BACKGROUND_DISTANCE, reference + BACKGROUND_DISTANCE
    )
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    contour = max(contours, key=cv2.contourArea, default=None)
    area = 0.0 if contour is None else cv2.contourArea(contour)
    if area == 0:
        return background, None

    moments = cv2.moments(contour)
    centre_x = moments["m10"] / moments["m00"] / cols
    centre_y = moments["m01"] / moments["m00"] / rows
    _, radius = cv2.minEnclosingCircle(contour)
    to_original = np.array([width / cols, height / rows])
    polygon = cv2.approxPolyDP(contour, OUTLINE_TOLERANCE, closed=True)[:, 0]
    return background, Part(
        outline=((polygon + 0.5) * to_original - 0.5).round(1).tolist(),
        area_px=float(area * to_original.prod()),
        enclosing_diameter_px=float(2 * radius * max(height, width) / max(rows, cols)),
        area_fraction=float(area / (rows * cols)),
        solidity=float(area / cv2.contourArea(cv2.convexHull(contour))),
        centre_offset=float(np.hypot(centre_x - 0.5, centre_y - 0.5)),
    )
