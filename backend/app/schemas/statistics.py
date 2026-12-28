from datetime import date
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.inspections import ModelDecision, ScoreScale


class StatusCounts(BaseModel):
    CONFORMING: int = 0
    REVIEW_REQUIRED: int = 0
    NON_CONFORMING: int = 0
    UNSUPPORTED_IMAGE: int = 0


class DayCounts(StatusCounts):
    day: date


class ScorePoint(BaseModel):
    id: UUID
    reference: str
    status: ModelDecision
    score: float


class StatisticsOut(BaseModel):
    """Computed from the recorded inspections of the workspace, nothing else."""

    total: int
    by_status: StatusCounts
    days: list[DayCounts] = Field(description="Every day of the period, including empty ones")
    scores: list[ScorePoint] = Field(
        description="Latest scores (300 at most), all from the most recent model used"
    )
    score_scale: ScoreScale | None = Field(description="Thresholds of that model")
