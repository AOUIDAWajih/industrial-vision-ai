"""Optional conversion from pixels to millimetres. Every converted value is an estimate.

The scale comes from a photo of a *defect-free reference part* of known outer diameter, taken
with the same camera set-up - never from the inspected part itself: a bent tab enlarges the
enclosing circle by up to 10 %. MVTec AD gives no physical dimension, so the accuracy in
millimetres cannot be validated on it.
"""

from __future__ import annotations

from dataclasses import dataclass

from anomaly.part import Part


@dataclass(frozen=True)
class Calibration:
    mm_per_px: float
    image_width: int  # a scale is only valid for images of the size it was measured on
    image_height: int

    def __post_init__(self) -> None:
        if not 0 < self.mm_per_px < float("inf"):
            raise ValueError("mm_per_px must be a positive number")

    @classmethod
    def from_reference(
        cls, reference: Part, outer_diameter_mm: float, image_width: int, image_height: int
    ) -> Calibration:
        return cls(outer_diameter_mm / reference.enclosing_diameter_px, image_width, image_height)

    def _check(self, width: int, height: int) -> None:
        if (width, height) != (self.image_width, self.image_height):
            raise ValueError(
                f"calibrated on {self.image_width}x{self.image_height} images, got {width}x{height}"
            )

    def length_mm(self, length_px: float, width: int, height: int) -> float:
        self._check(width, height)
        return length_px * self.mm_per_px

    def area_mm2(self, area_px: float, width: int, height: int) -> float:
        self._check(width, height)
        return area_px * self.mm_per_px**2
