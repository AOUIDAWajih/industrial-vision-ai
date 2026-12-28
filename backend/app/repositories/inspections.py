import re
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import Select, delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, lazyload

from app.models.tables import AnomalyRegion, Inspection, ModelVersion


@dataclass(frozen=True)
class InspectionFilters:
    statuses: tuple[str, ...] = ()
    search: str | None = None
    created_from: datetime | None = None
    created_before: datetime | None = None


def ensure_model_version(session: Session, fingerprint: str, manifest: dict) -> UUID:
    values = {"fingerprint": fingerprint, "name": manifest["name"], "manifest": manifest}
    session.execute(insert(ModelVersion).values(**values).on_conflict_do_nothing())
    return session.scalars(
        select(ModelVersion.id).where(ModelVersion.fingerprint == fingerprint)
    ).one()


def get_inspection(
    session: Session, workspace_id: UUID | None, inspection_id: UUID
) -> Inspection | None:
    """Always scoped to a workspace: knowing an identifier gives no access."""
    return session.scalar(
        select(Inspection).where(
            Inspection.id == inspection_id, Inspection.workspace_id == workspace_id
        )
    )


def _filtered(query: Select, workspace_id: UUID, filters: InspectionFilters) -> Select:
    query = query.where(Inspection.workspace_id == workspace_id)
    if filters.statuses:
        query = query.where(Inspection.status.in_(filters.statuses))
    if filters.created_from:
        query = query.where(Inspection.created_at >= filters.created_from)
    if filters.created_before:
        query = query.where(Inspection.created_at < filters.created_before)
    if filters.search:
        reference = re.fullmatch(r"(?:INS-)?0*(\d{1,9})", filters.search, re.IGNORECASE)
        condition = Inspection.filename.icontains(filters.search, autoescape=True)
        if reference:
            condition |= Inspection.number == int(reference[1])
        query = query.where(condition)
    return query


def list_inspections(
    session: Session, workspace_id: UUID, filters: InspectionFilters, page: int, page_size: int
) -> tuple[list[tuple[Inspection, int]], int]:
    """One page of (inspection, number of regions), newest first, and the total count."""
    total = session.scalar(_filtered(select(func.count(Inspection.id)), workspace_id, filters))
    region_count = (
        select(func.count())
        .where(AnomalyRegion.inspection_id == Inspection.id)
        .correlate(Inspection)
        .scalar_subquery()
    )
    query = (
        _filtered(select(Inspection, region_count), workspace_id, filters)
        .options(lazyload(Inspection.regions), lazyload(Inspection.model_version))
        .order_by(Inspection.created_at.desc(), Inspection.number.desc())
        .limit(page_size)
        .offset((page - 1) * page_size)
    )
    return [(row[0], row[1]) for row in session.execute(query)], total or 0


def delete_older_than(session: Session, limit: datetime) -> list[UUID]:
    return list(
        session.scalars(
            delete(Inspection).where(Inspection.created_at < limit).returning(Inspection.id)
        )
    )
