from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class QualityRulesIn(BaseModel):
    """Tolerances for detected anomalies. Null = limit not used. Without any limit, every
    anomaly makes the part NON_CONFORMING; within all limits, it becomes REVIEW_REQUIRED."""

    model_config = ConfigDict(extra="forbid", from_attributes=True)

    max_region_count: int | None = Field(default=None, ge=1, le=100)
    max_total_area_percent: float | None = Field(
        default=None, gt=0, le=100, description="Total region area, in % of the part's silhouette"
    )
    max_region_length_mm: float | None = Field(
        default=None, gt=0, le=1000, description="Checked only with an applied calibration"
    )


class CalibrationOut(BaseModel):
    """Pixel size, valid only for photos of the same size taken with the same set-up."""

    model_config = ConfigDict(from_attributes=True)

    mm_per_px: float
    outer_diameter_mm: float
    reference_diameter_px: float
    upload_width: int = Field(description="Only uploads of this size can use the calibration")
    upload_height: int
    image_width: int = Field(description="Analysed image: `mm_per_px` refers to its pixels")
    image_height: int
    created_at: datetime


class ModelOut(BaseModel):
    name: str
    version: str
    backbone: str
    method: str
    lower_threshold: float
    upper_threshold: float
    normal_median: float
    heatmap_min: float = Field(description="Anomaly value shown as fully transparent")
    heatmap_max: float = Field(description="Anomaly value shown with the last colour")
    validation_metrics: dict = Field(description="On the images used to choose the thresholds")
    test_metrics: dict | None = Field(description="On images kept aside, evaluated once")
    support_limits: dict
    licence: str
