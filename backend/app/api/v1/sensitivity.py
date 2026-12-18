from fastapi import APIRouter

from app.api.deps import DbSession
from app.schemas.sensitivity import SensitivityRequest, SensitivityResponse
from app.services import sensitivity_service

router = APIRouter(prefix="/sensitivity-analyses", tags=["sensitivity"])


@router.post("", response_model=SensitivityResponse)
def analyse(data: SensitivityRequest, session: DbSession) -> SensitivityResponse:
    """Read-only, so it returns 200 and records nothing."""
    return sensitivity_service.analyse(session, data)
