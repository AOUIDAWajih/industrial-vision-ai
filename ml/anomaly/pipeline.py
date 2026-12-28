"""Complete inspection of one image, as the API runs it: gate -> model -> decision -> regions."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np
from PIL import Image

from anomaly import part as part_module
from anomaly.data import IMAGE_SIZE, preprocess
from anomaly.decision import CONFORMING, SCORE_RTOL, Thresholds, decide
from anomaly.inference import EmbedFn, Scorer, predict
from anomaly.part import Background, Part, segment_part
from anomaly.regions import Region, extract_regions, peak_location
from anomaly.support import SupportLimits, unsupported_reasons

UNSUPPORTED_IMAGE = "UNSUPPORTED_IMAGE"


@dataclass(frozen=True)
class InspectionConfig:
    thresholds: Thresholds
    support: SupportLimits = field(default_factory=SupportLimits)
    image_size: int = IMAGE_SIZE

    @property
    def pixel_threshold(self) -> float:
        """The lower decision threshold, reused as is.

        The map is a weighted average of patch scores, so it never exceeds the image score:
        an image accepted as CONFORMING cannot contain a region above this value.
        """
        return self.thresholds.lower

    def postprocessing_manifest(self) -> dict:
        """What the exported artifact records about the steps around the model."""
        return {
            "score_tolerance": SCORE_RTOL,
            "pixel_threshold": self.pixel_threshold,
            "pixel_threshold_rule": "equal to thresholds.lower",
            "support_limits": asdict(self.support),
            "part_segmentation": {
                "work_size": part_module.WORK_SIZE,
                "blur_sigma": part_module.BLUR_SIGMA,
                "background_distance": part_module.BACKGROUND_DISTANCE,
                "border_fraction": part_module.BORDER_FRACTION,
            },
        }

    @classmethod
    def from_manifest(cls, manifest: dict) -> InspectionConfig:
        """Refuses an artifact whose recorded post-processing differs from what this code does."""
        config = cls(
            thresholds=Thresholds(**manifest["thresholds"]),
            support=SupportLimits(**manifest["postprocessing"]["support_limits"]),
            image_size=manifest["image_size"],
        )
        if config.postprocessing_manifest() != manifest["postprocessing"]:
            raise ValueError("the artifact's post-processing parameters do not match this code")
        return config


@dataclass(frozen=True)
class Inspection:
    status: str  # CONFORMING, REVIEW_REQUIRED, NON_CONFORMING or UNSUPPORTED_IMAGE
    unsupported_reasons: list[str]
    background: Background
    part: Part | None
    # None / empty when the image is unsupported: the model is not run.
    score: float | None = None
    anomaly_map: np.ndarray | None = None  # (image_size, image_size) float32
    regions: list[Region] = field(default_factory=list)
    # Highest point of the map when the image is suspicious but no region passes the pixel
    # threshold: a place to look at, not a measured defect.
    unlocalised_peak: list[float] | None = None


def inspect_image(
    image: Image.Image, embed_fn: EmbedFn, scorer: Scorer, config: InspectionConfig
) -> Inspection:
    image = image.convert("RGB")
    width, height = image.size
    background, part = segment_part(np.asarray(image))
    reasons = unsupported_reasons(width, height, background, part, config.support)
    if reasons:
        return Inspection(UNSUPPORTED_IMAGE, reasons, background, part)

    prediction = predict(embed_fn, scorer, preprocess(image, config.image_size))
    status = decide(prediction.score, config.thresholds)
    regions: list[Region] = []
    peak = None
    if status != CONFORMING:
        regions = extract_regions(prediction.anomaly_map, config.pixel_threshold, width, height)
        if not regions:
            peak = peak_location(prediction.anomaly_map, width, height)
    return Inspection(
        status=status,
        unsupported_reasons=[],
        background=background,
        part=part,
        score=prediction.score,
        anomaly_map=prediction.anomaly_map,
        regions=regions,
        unlocalised_peak=peak,
    )
