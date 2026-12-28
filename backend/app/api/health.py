import logging

from fastapi import APIRouter, Request, Response
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app import __version__
from app.api.deps import SettingsDep
from app.schemas.health import HealthResponse, ReadinessResponse

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])


@router.get("/health", summary="Liveness check")
def health(settings: SettingsDep) -> HealthResponse:
    """The API process is up. Does not query the database, so probes do not keep it awake."""
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=__version__,
        environment=settings.app_env,
    )


@router.get("/ready", summary="Readiness check")
def ready(request: Request, response: Response) -> ReadinessResponse:
    """The database answers and the model is loaded. Status 503 when one of them is missing."""
    try:
        with request.app.state.sessions() as session:
            session.execute(text("SELECT 1"))
        database = True
    except SQLAlchemyError as error:
        logger.error("Database check failed: %s", type(error).__name__)
        database = False
    model = request.app.state.inspector is not None
    if not (database and model):
        response.status_code = 503
    return ReadinessResponse(ready=database and model, database=database, model=model)
