import logging
from datetime import date, datetime, time, timedelta
from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, BackgroundTasks, File, Path, Query, Request, Response, UploadFile

from app.api.deps import (
    InspectorDep,
    SessionDep,
    SettingsDep,
    StorageDep,
    TimezoneDep,
    WorkspaceKeyDep,
)
from app.core.errors import not_found
from app.models.tables import Inspection
from app.reports.pdf import build_report
from app.repositories import inspections as queries
from app.repositories.workspaces import find_workspace_id
from app.schemas.errors import ErrorResponse
from app.schemas.inspections import (
    ImageView,
    InspectionDetail,
    InspectionPage,
    InspectionSummary,
    ModelDecision,
    reference_of,
)
from app.services.inspections import create_inspection, purge_expired
from app.services.storage import StoredImageMissingError

logger = logging.getLogger(__name__)
router = APIRouter(
    prefix="/api/v1/inspections", tags=["inspections"], responses={401: {"model": ErrorResponse}}
)
NOT_FOUND = {404: {"model": ErrorResponse}}
MEDIA_TYPES = {"png": "image/png", "jpg": "image/jpeg"}
InspectionId = Annotated[UUID, Path(description="Identifier returned at creation")]


def _load(session: SessionDep, key: str, inspection_id: UUID) -> Inspection:
    inspection = queries.get_inspection(session, find_workspace_id(session, key), inspection_id)
    if inspection is None:  # same answer for another workspace's inspection
        raise not_found("Inspection")
    return inspection


# Plain `def` endpoints: FastAPI runs them in threads, so an analysis does not block the others.
@router.post(
    "",
    status_code=201,
    summary="Analyse a photo",
    responses={code: {"model": ErrorResponse} for code in (413, 415, 422, 429, 503)},
)
def create(
    request: Request,
    response: Response,
    background: BackgroundTasks,
    file: Annotated[UploadFile, File(description="JPEG or PNG photo of one nut")],
    key: WorkspaceKeyDep,
    session: SessionDep,
    storage: StorageDep,
    inspector: InspectorDep,
    settings: SettingsDep,
) -> InspectionDetail:
    """Runs the analysis and returns its result: expect several seconds on a small server.

    A photo that does not match the supported conditions is a normal result, with the status
    `UNSUPPORTED_IMAGE` and its reasons; the photo itself is not stored.
    """
    inspection = create_inspection(
        file.file, file.filename, key, session, storage, inspector, settings
    )

    def purge() -> None:
        with request.app.state.sessions() as own_session:
            purge_expired(own_session, storage, settings.retention_days)

    background.add_task(purge)
    response.headers["Location"] = f"{router.prefix}/{inspection.id}"
    return InspectionDetail.from_inspection(inspection, settings.retention_days)


@router.get("", summary="Search the history")
def list_all(
    key: WorkspaceKeyDep,
    session: SessionDep,
    status: Annotated[list[ModelDecision] | None, Query(description="Repeatable")] = None,
    search: Annotated[
        str | None, Query(max_length=100, description="Part of a file name, or INS-0001")
    ] = None,
    date_from: Annotated[date | None, Query(description="First day included")] = None,
    date_to: Annotated[date | None, Query(description="Last day included")] = None,
    timezone: TimezoneDep = ZoneInfo("UTC"),  # noqa: B008
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> InspectionPage:
    filters = queries.InspectionFilters(
        statuses=tuple(status or ()),
        search=(search or "").strip() or None,
        created_from=datetime.combine(date_from, time.min, timezone) if date_from else None,
        created_before=(
            datetime.combine(date_to + timedelta(days=1), time.min, timezone)
            if date_to and date_to < date.max
            else None
        ),
    )
    workspace_id = find_workspace_id(session, key)
    rows, total = (
        queries.list_inspections(session, workspace_id, filters, page, page_size)
        if workspace_id
        else ([], 0)
    )
    return InspectionPage(
        items=[InspectionSummary.from_row(inspection, count) for inspection, count in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/{inspection_id}", summary="Get one inspection", responses=NOT_FOUND)
def get_one(
    inspection_id: InspectionId, key: WorkspaceKeyDep, session: SessionDep, settings: SettingsDep
) -> InspectionDetail:
    return InspectionDetail.from_inspection(
        _load(session, key, inspection_id), settings.retention_days
    )


@router.delete("/{inspection_id}", status_code=204, summary="Delete it", responses=NOT_FOUND)
def delete(
    inspection_id: InspectionId, key: WorkspaceKeyDep, session: SessionDep, storage: StorageDep
) -> None:
    """Deletes the result and its images permanently."""
    session.delete(_load(session, key, inspection_id))
    session.commit()
    storage.delete([inspection_id])


@router.get(
    "/{inspection_id}/images/{view}",
    summary="Get a view of the photo",
    response_class=Response,
    responses={200: {"content": {"image/png": {}, "image/jpeg": {}}}, **NOT_FOUND},
)
def get_image(
    inspection_id: InspectionId,
    view: ImageView,
    key: WorkspaceKeyDep,
    session: SessionDep,
    storage: StorageDep,
) -> Response:
    """`heatmap` (transparent layer) and `mask` have the resolution of the anomaly map: stretch
    them over the photo. `annotated` is reduced to 1200 pixels at most."""
    name = _load(session, key, inspection_id).images.get(view)
    if name is None:
        raise not_found("Image")
    try:
        content = storage.load(inspection_id, name)
    except StoredImageMissingError as error:
        logger.error("Missing file: %s", error)
        raise not_found("Image") from error
    return Response(
        content,
        media_type=MEDIA_TYPES[name.rpartition(".")[2]],
        headers={
            "Cache-Control": "private, max-age=3600",
            "Vary": "X-Workspace-Key",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get(
    "/{inspection_id}/report",
    summary="Download the PDF report",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}, **NOT_FOUND},
)
def get_report(
    inspection_id: InspectionId,
    key: WorkspaceKeyDep,
    session: SessionDep,
    storage: StorageDep,
    settings: SettingsDep,
) -> Response:
    inspection = _load(session, key, inspection_id)
    pictures = {}
    for view in ("original", "annotated"):
        if name := inspection.images.get(view):
            try:
                pictures[view] = storage.load(inspection_id, name)
            except StoredImageMissingError as error:
                logger.error("Missing file: %s", error)  # the report says so
    detail = InspectionDetail.from_inspection(inspection, settings.retention_days)
    session.close()  # do not hold a database connection while the PDF is built
    return Response(
        build_report(detail, pictures, settings.app_name),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{reference_of(inspection.number)}.pdf"',
            "Cache-Control": "private, no-store",
        },
    )
