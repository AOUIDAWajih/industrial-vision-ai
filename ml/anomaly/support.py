"""Refuse images taken outside the conditions the model was fitted on, before running it.

The anomaly score says nothing useful about such images: an all-black picture scores 1.93,
inside the review band. The gate only looks at framing and background, never at the part's
surface, so a heavily damaged or upside-down part is still inspected.

Limits are wide margins around the values measured on `fit`, `normal_holdout` and
`validation` (ranges in the post-processing validation report). It is a sanity check on
capture conditions, not a general novelty detector: a blurred or badly exposed picture of a
correctly framed nut passes and is scored.
"""

from __future__ import annotations

from dataclasses import dataclass

from anomaly.part import Background, Part

IMAGE_TOO_SMALL = "IMAGE_TOO_SMALL"
UNEXPECTED_ASPECT_RATIO = "UNEXPECTED_ASPECT_RATIO"
BACKGROUND_TOO_BRIGHT = "BACKGROUND_TOO_BRIGHT"
BACKGROUND_NOT_UNIFORM = "BACKGROUND_NOT_UNIFORM"
PART_NOT_FOUND = "PART_NOT_FOUND"
UNEXPECTED_PART_SIZE = "UNEXPECTED_PART_SIZE"
UNEXPECTED_PART_SHAPE = "UNEXPECTED_PART_SHAPE"
PART_NOT_CENTRED = "PART_NOT_CENTRED"


@dataclass(frozen=True)
class SupportLimits:
    min_side_px: int = 256  # the model input: anything smaller would be upscaled
    max_aspect_ratio: float = 1.1  # the model squashes images to a square; it was fitted on 1:1
    max_background_level: float = 60.0
    max_background_spread: float = 8.0
    min_area_fraction: float = 0.40
    max_area_fraction: float = 0.65
    min_solidity: float = 0.70
    max_solidity: float = 0.96
    max_centre_offset: float = 0.08


def unsupported_reasons(
    width: int, height: int, background: Background, part: Part | None, limits: SupportLimits
) -> list[str]:
    """Every reason why the image cannot be inspected; empty when it is supported."""
    reasons = []
    if min(width, height) < limits.min_side_px:
        reasons.append(IMAGE_TOO_SMALL)
    if max(width, height) > limits.max_aspect_ratio * min(width, height):
        reasons.append(UNEXPECTED_ASPECT_RATIO)
    if background.level > limits.max_background_level:
        reasons.append(BACKGROUND_TOO_BRIGHT)
    if background.spread > limits.max_background_spread:
        reasons.append(BACKGROUND_NOT_UNIFORM)
    if part is None:
        return [*reasons, PART_NOT_FOUND]
    if not limits.min_area_fraction <= part.area_fraction <= limits.max_area_fraction:
        reasons.append(UNEXPECTED_PART_SIZE)
    if not limits.min_solidity <= part.solidity <= limits.max_solidity:
        reasons.append(UNEXPECTED_PART_SHAPE)
    if part.centre_offset > limits.max_centre_offset:
        reasons.append(PART_NOT_CENTRED)
    return reasons
