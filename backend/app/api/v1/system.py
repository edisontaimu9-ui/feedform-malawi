from fastapi import APIRouter
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app import __version__
from app.api.deps import DbSession
from app.core.config import get_settings
from app.core.errors import ServiceUnavailableError
from app.schemas.system import HealthResponse, ReadinessResponse, VersionResponse

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Liveness: the process is up. Does not touch the database."""
    return HealthResponse(status="ok")


@router.get("/health/ready", response_model=ReadinessResponse)
def readiness(session: DbSession) -> ReadinessResponse:
    """Readiness: the database is reachable and migrated."""
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise ServiceUnavailableError("Database is not reachable") from exc
    try:
        revision = session.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    except SQLAlchemyError as exc:
        session.rollback()
        raise ServiceUnavailableError(
            "Database schema is not initialised; run 'alembic upgrade head'"
        ) from exc
    return ReadinessResponse(status="ready", database="ok", schema_revision=str(revision))


@router.get("/meta/version", response_model=VersionResponse)
def version() -> VersionResponse:
    settings = get_settings()
    return VersionResponse(
        app=settings.app_name,
        version=__version__,
        api_version="v1",
        environment=settings.app_env,
    )
