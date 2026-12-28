from datetime import date, datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.tables import Inspection, ModelVersion


def count_by_day(
    session: Session, workspace_id: UUID, since: datetime, timezone: ZoneInfo
) -> list[tuple[date, str, int]]:
    """(day in the given time zone, status, number of inspections)."""
    day = func.date(func.timezone(timezone.key, Inspection.created_at))
    rows = session.execute(
        select(day, Inspection.status, func.count())
        .where(Inspection.workspace_id == workspace_id, Inspection.created_at >= since)
        .group_by(day, Inspection.status)
    )
    return [(row[0], row[1], row[2]) for row in rows]


def latest_model_version(
    session: Session, workspace_id: UUID, since: datetime
) -> ModelVersion | None:
    return session.scalar(
        select(ModelVersion)
        .join(Inspection, Inspection.model_version_id == ModelVersion.id)
        .where(
            Inspection.workspace_id == workspace_id,
            Inspection.created_at >= since,
            Inspection.score.is_not(None),
        )
        .order_by(Inspection.created_at.desc())
        .limit(1)
    )


def recent_scores(
    session: Session, workspace_id: UUID, model_version_id: UUID, since: datetime, limit: int
) -> list[tuple[UUID, int, str, float]]:
    """(id, number, status, score), newest first. One model only: scores of two models are not
    on the same scale."""
    rows = session.execute(
        select(Inspection.id, Inspection.number, Inspection.status, Inspection.score)
        .where(
            Inspection.workspace_id == workspace_id,
            Inspection.model_version_id == model_version_id,
            Inspection.created_at >= since,
            Inspection.score.is_not(None),
        )
        .order_by(Inspection.created_at.desc())
        .limit(limit)
    )
    return [(row[0], row[1], row[2], row[3]) for row in rows]
