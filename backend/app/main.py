import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from app import __version__
from app.api.health import router as health_router
from app.api.inspections import router as inspections_router
from app.api.settings import router as settings_router
from app.api.statistics import router as statistics_router
from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.rate_limit import RateLimitMiddleware
from app.core.upload_limit import UploadLimitMiddleware
from app.db.session import make_engine
from app.services.inspections import purge_expired
from app.services.inspector import load_inspector
from app.services.storage import make_storage

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Open the database pool and load the model once, before the first request."""
    settings = get_settings()
    engine = make_engine(settings.database_url)
    app.state.sessions = sessionmaker(engine, expire_on_commit=False)
    app.state.storage = make_storage(settings)
    app.state.inspector = load_inspector(settings.model_dir)
    try:
        with app.state.sessions() as session:
            purge_expired(session, app.state.storage, settings.retention_days)
    except SQLAlchemyError:
        logger.exception("Expired inspections were not deleted")
    yield
    engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        lifespan=lifespan,
        description=(
            "Visual quality inspection API for metal nuts (MVTec AD). "
            "Anomaly detection prototype - not a certified metrology system."
        ),
    )
    register_error_handlers(app)
    # The last middleware added is the outermost: refusals also carry CORS headers.
    app.add_middleware(UploadLimitMiddleware, max_upload_mb=settings.max_upload_mb)
    app.add_middleware(
        RateLimitMiddleware,
        per_client_hourly=settings.analyses_per_client_hourly,
        total_daily=settings.analyses_total_daily,
        client_ip_header=settings.client_ip_header,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type", "X-Workspace-Key"],
        expose_headers=["Content-Disposition", "Location", "Retry-After"],
    )
    app.include_router(health_router)
    app.include_router(inspections_router)
    app.include_router(settings_router)
    app.include_router(statistics_router)

    logger.info("API configured (env=%s, cors_origins=%s)", settings.app_env, settings.cors_origins)
    return app


app = create_app()
