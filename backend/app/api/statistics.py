"""Figures for the overview page."""

from datetime import datetime, time, timedelta
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query

from app.api.deps import SessionDep, TimezoneDep, WorkspaceKeyDep
from app.repositories import statistics as queries
from app.repositories.workspaces import find_workspace_id
from app.schemas.errors import ErrorResponse
from app.schemas.inspections import ScoreScale, reference_of
from app.schemas.statistics import DayCounts, ScorePoint, StatisticsOut, StatusCounts

MAX_SCORES = 300
router = APIRouter(prefix="/api/v1", responses={401: {"model": ErrorResponse}})


@router.get("/statistics", tags=["inspections"], summary="Summarise the recent inspections")
def get_statistics(
    key: WorkspaceKeyDep,
    session: SessionDep,
    timezone: TimezoneDep = ZoneInfo("UTC"),  # noqa: B008
    days: Annotated[int, Query(ge=1, le=90, description="Length of the period, with today")] = 30,
) -> StatisticsOut:
    first_day = datetime.now(timezone).date() - timedelta(days=days - 1)
    since = datetime.combine(first_day, time.min, timezone)
    by_day = {
        day: DayCounts(day=day) for day in (first_day + timedelta(days=n) for n in range(days))
    }
    totals = StatusCounts()
    scores: list[ScorePoint] = []
    scale = None

    if workspace_id := find_workspace_id(session, key):
        for day, status, count in queries.count_by_day(session, workspace_id, since, timezone):
            if day in by_day:  # an inspection made at midnight, after `first_day` was computed
                setattr(by_day[day], status, count)
                setattr(totals, status, getattr(totals, status) + count)
        if model := queries.latest_model_version(session, workspace_id, since):
            scale = ScoreScale.from_manifest(model.manifest)
            scores = [
                ScorePoint(id=id_, reference=reference_of(number), status=status, score=score)
                for id_, number, status, score in queries.recent_scores(
                    session, workspace_id, model.id, since, MAX_SCORES
                )
            ]
    return StatisticsOut(
        total=sum(totals.model_dump().values()),
        by_status=totals,
        days=list(by_day.values()),
        scores=scores,
        score_scale=scale,
    )
