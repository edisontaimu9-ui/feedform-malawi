from fastapi import APIRouter

from app.api.deps import DbSession
from app.schemas.calculation import AnalyseRequest, AnalyseResponse
from app.services import calculation_service

router = APIRouter(prefix="/calculations", tags=["calculations"])


@router.post("/analyse", response_model=AnalyseResponse)
def analyse(request: AnalyseRequest, session: DbSession) -> AnalyseResponse:
    """Nutrient composition and cost of a batch of stored ingredients. Read-only: saves nothing."""
    return calculation_service.analyse(session, request)
