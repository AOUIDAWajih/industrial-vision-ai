"""Part segmentation, support gate and calibration on synthetic images (CI has no dataset)."""

import cv2
import numpy as np
import pytest

from anomaly.calibration import Calibration
from anomaly.part import segment_part
from anomaly.support import (
    BACKGROUND_NOT_UNIFORM,
    BACKGROUND_TOO_BRIGHT,
    IMAGE_TOO_SMALL,
    PART_NOT_CENTRED,
    PART_NOT_FOUND,
    UNEXPECTED_ASPECT_RATIO,
    UNEXPECTED_PART_SHAPE,
    UNEXPECTED_PART_SIZE,
    SupportLimits,
    unsupported_reasons,
)

BACKGROUND = (22, 24, 30)
METAL = (120, 130, 125)


def cross(size=700, width=None, reach=0.42, arm=0.27, shift=0.0, background=BACKGROUND):
    """A cross-shaped part: concave like the nut, about half of the image."""
    width = width or size
    image = np.full((size, width, 3), background, np.uint8)
    cx, cy = round(width / 2 + shift * size), size // 2
    r, a = round(reach * size), round(arm * size)
    cv2.rectangle(image, (cx - r, cy - a), (cx + r, cy + a), METAL, -1)
    cv2.rectangle(image, (cx - a, cy - r), (cx + a, cy + r), METAL, -1)
    return image


def reasons(image):
    background, part = segment_part(image)
    height, width = image.shape[:2]
    return unsupported_reasons(width, height, background, part, SupportLimits())


def test_well_framed_part_is_supported_and_measured():
    image = cross()
    background, part = segment_part(image)
    painted = (image != BACKGROUND).any(axis=2).sum()

    assert reasons(image) == []
    assert background.level == pytest.approx(30, abs=1)
    assert part.area_px == pytest.approx(painted, rel=0.02)
    assert part.area_fraction == pytest.approx(painted / 700**2, rel=0.02)
    assert part.solidity < 0.95
    assert part.centre_offset < 0.005


def test_dark_stain_on_the_edge_stays_inside_the_outline():
    clean, stained = cross(), cross()
    cv2.circle(stained, (90, 350), 45, (32, 34, 62), -1)  # dark blue, luminance near background

    _, expected = segment_part(clean)
    _, part = segment_part(stained)

    assert part.area_px == pytest.approx(expected.area_px, rel=0.02)


def test_damaged_part_touching_the_border_is_still_supported():
    image = cross()
    cv2.rectangle(image, (330, 0), (370, 80), METAL, -1)  # bent tab reaching the frame

    assert reasons(image) == []


def test_measurements_are_expressed_in_original_pixels():
    _, small = segment_part(cross(700))
    _, large = segment_part(cross(1400))

    assert large.area_px == pytest.approx(4 * small.area_px, rel=0.02)
    assert large.enclosing_diameter_px == pytest.approx(2 * small.enclosing_diameter_px, rel=0.02)
    assert large.area_fraction == pytest.approx(small.area_fraction, rel=0.02)
    assert np.max(large.outline) == pytest.approx(2 * np.max(small.outline), rel=0.02)


@pytest.mark.parametrize(
    ("image", "expected"),
    [
        (cross(200), IMAGE_TOO_SMALL),
        (cross(700, width=1000), UNEXPECTED_ASPECT_RATIO),
        (cross(background=(235, 235, 235)), BACKGROUND_TOO_BRIGHT),
        (
            np.random.default_rng(0).integers(0, 256, (700, 700, 3), dtype=np.uint8),
            BACKGROUND_NOT_UNIFORM,
        ),
        (np.zeros((700, 700, 3), np.uint8), PART_NOT_FOUND),
        (cross(reach=0.2, arm=0.12), UNEXPECTED_PART_SIZE),
        (
            cv2.circle(np.full((700, 700, 3), BACKGROUND, np.uint8), (350, 350), 290, METAL, -1),
            UNEXPECTED_PART_SHAPE,
        ),
        (cross(reach=0.36, arm=0.27, shift=0.12), PART_NOT_CENTRED),
    ],
)
def test_each_reason_to_refuse_an_image(image, expected):
    assert expected in reasons(image)


def test_calibration_uses_the_reference_part_and_only_its_image_size():
    _, reference = segment_part(cross())
    calibration = Calibration.from_reference(reference, 30.0, 700, 700)

    diameter = calibration.length_mm(reference.enclosing_diameter_px, 700, 700)
    assert diameter == pytest.approx(30.0)
    assert calibration.area_mm2(100.0, 700, 700) == pytest.approx(100 * calibration.mm_per_px**2)
    with pytest.raises(ValueError, match="700x700"):
        calibration.length_mm(10.0, 1400, 1400)


@pytest.mark.parametrize("value", [0.0, -1.0, float("nan"), float("inf")])
def test_calibration_rejects_a_meaningless_scale(value):
    with pytest.raises(ValueError, match="positive"):
        Calibration(value, 700, 700)
