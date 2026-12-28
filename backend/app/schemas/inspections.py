from datetime import datetime, timedelta
from typing import Literal, Self
from uuid import UUID

from anomaly.calibration import Calibration as PixelScale
from pydantic import BaseModel, Field

from app.models.tables import AnomalyRegion, Inspection
from app.services.quality_rules import EXPLANATIONS, Reason

ModelDecision = Literal["CONFORMING", "REVIEW_REQUIRED", "NON_CONFORMING", "UNSUPPORTED_IMAGE"]
ImageView = Literal["original", "annotated", "heatmap", "mask"]
CalibrationStatus = Literal["APPLIED", "NOT_CALIBRATED", "IMAGE_SIZE_MISMATCH"]


def reference_of(number: int) -> str:
    return f"INS-{number:04d}"


class Point(BaseModel):
    x: float
    y: float


class BoundingBox(Point):
    width: float
    height: float


class RegionOut(BaseModel):
    """Where the model reacts. Its size is a rough indication, not the size of the defect."""

    position: int = Field(description="Number drawn on the annotated image, 1 = highest peak")
    bbox: BoundingBox
    contours: list[list[tuple[float, float]]] = Field(
        description="Outer outline and holes: fill with the even-odd rule"
    )
    area_px: float
    area_percent_of_part: float
    length_px: float
    width_px: float
    peak: Point
    peak_score: float
    area_mm2: float | None = Field(description="Estimate, only with an applied calibration")
    length_mm: float | None = Field(description="Estimate, only with an applied calibration")
    width_mm: float | None = Field(description="Estimate, only with an applied calibration")


class RuleCheckOut(BaseModel):
    rule: Literal["max_region_count", "max_total_area_percent", "max_region_length_mm"]
    limit: float
    observed: float | None = Field(description="Null when it could not be measured")
    passed: bool


class ScoreScale(BaseModel):
    """How to read a score: a distance with no natural unit, not a probability."""

    normal_median: float = Field(description="Median score of defect-free parts")
    lower_threshold: float
    upper_threshold: float

    @classmethod
    def from_manifest(cls, manifest: dict) -> Self:
        return cls(
            normal_median=manifest["normal_holdout_scores"]["median"],
            lower_threshold=manifest["thresholds"]["lower"],
            upper_threshold=manifest["thresholds"]["upper"],
        )


class AppliedCalibration(BaseModel):
    status: CalibrationStatus
    mm_per_px: float | None = None
    outer_diameter_mm: float | None = None


class ModelReference(BaseModel):
    name: str
    version: str = Field(description="Fingerprint of the model files, thresholds and parameters")


class InspectionSummary(BaseModel):
    id: UUID
    reference: str
    created_at: datetime
    filename: str
    status: ModelDecision
    score: float | None
    score_scale: ScoreScale = Field(description="Scale of the model that gave this score")
    region_count: int

    @classmethod
    def from_row(cls, inspection: Inspection, region_count: int) -> Self:
        return cls(
            id=inspection.id,
            reference=reference_of(inspection.number),
            created_at=inspection.created_at,
            filename=inspection.filename,
            status=inspection.status,
            score=inspection.score,
            score_scale=ScoreScale.from_manifest(inspection.model_version.manifest),
            region_count=region_count,
        )


class InspectionPage(BaseModel):
    items: list[InspectionSummary]
    total: int
    page: int
    page_size: int


class InspectionDetail(InspectionSummary):
    expires_at: datetime | None
    upload_width: int
    upload_height: int
    image_width: int = Field(description="Analysed image: all pixel values refer to it")
    image_height: int
    model: ModelReference
    model_decision: ModelDecision = Field(description="Conclusion of the model alone")
    reason: Reason = Field(description="Stable code, for translation")
    explanation: str = Field(description="The same reason, in English")
    unsupported_reasons: list[str]
    regions: list[RegionOut]
    unlocalised_peak: Point | None = Field(
        description="Place to look at when the image is suspicious but no region stands out"
    )
    part_area_px: float | None
    tolerances: dict[str, float | None]
    rule_checks: list[RuleCheckOut]
    calibration: AppliedCalibration
    images: dict[ImageView, str] = Field(description="Paths of the available views")
    analysis_ms: int

    @classmethod
    def from_inspection(cls, inspection: Inspection, retention_days: int) -> Self:
        summary = InspectionSummary.from_row(inspection, len(inspection.regions))
        peak = inspection.unlocalised_peak
        return cls(
            **summary.model_dump(),
            expires_at=(
                inspection.created_at + timedelta(days=retention_days) if retention_days else None
            ),
            upload_width=inspection.upload_width,
            upload_height=inspection.upload_height,
            image_width=inspection.image_width,
            image_height=inspection.image_height,
            model=ModelReference(
                name=inspection.model_version.name,
                version=inspection.model_version.fingerprint[:12],
            ),
            model_decision=inspection.model_decision,
            reason=inspection.reason,
            explanation=EXPLANATIONS[Reason(inspection.reason)],
            unsupported_reasons=inspection.unsupported_reasons,
            regions=[_region_out(region, inspection) for region in inspection.regions],
            unlocalised_peak=Point(x=peak[0], y=peak[1]) if peak else None,
            part_area_px=inspection.part["area_px"] if inspection.part else None,
            tolerances=inspection.tolerances,
            rule_checks=[RuleCheckOut(**check) for check in inspection.rule_checks],
            calibration=AppliedCalibration(**inspection.calibration),
            images={
                view: f"/api/v1/inspections/{inspection.id}/images/{view}"
                for view in inspection.images
            },
            analysis_ms=inspection.analysis_ms,
        )


def _region_out(region: AnomalyRegion, inspection: Inspection) -> RegionOut:
    area_mm2 = length_mm = width_mm = None
    if inspection.calibration["status"] == "APPLIED":
        size = inspection.image_width, inspection.image_height
        scale = PixelScale(inspection.calibration["mm_per_px"], *size)
        area_mm2 = scale.area_mm2(region.area_px, *size)
        length_mm = scale.length_mm(region.length_px, *size)
        width_mm = scale.length_mm(region.width_px, *size)
    x, y, width, height = region.bbox
    return RegionOut(
        position=region.position,
        bbox=BoundingBox(x=x, y=y, width=width, height=height),
        contours=region.contours,
        area_px=region.area_px,
        area_percent_of_part=100 * region.area_px / inspection.part["area_px"],
        length_px=region.length_px,
        width_px=region.width_px,
        peak=Point(x=region.peak[0], y=region.peak[1]),
        peak_score=region.peak_score,
        area_mm2=area_mm2,
        length_mm=length_mm,
        width_mm=width_mm,
    )
