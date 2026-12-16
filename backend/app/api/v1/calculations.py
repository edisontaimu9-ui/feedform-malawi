from fastapi import APIRouter

from app.api.deps import DbSession
from app.schemas.calculation import (
    AnalyseRequest,
    AnalyseResponse,
    PearsonRequest,
    PearsonResponse,
)
from app.services import calculation_service, pearson_service

router = APIRouter(prefix="/calculations", tags=["calculations"])


@router.post("/analyse", response_model=AnalyseResponse)
def analyse(request: AnalyseRequest, session: DbSession) -> AnalyseResponse:
    """Nutrient composition and cost of a batch of stored ingredients. Read-only: saves nothing."""
    return calculation_service.analyse(session, request)


@router.post("/pearson-square", response_model=PearsonResponse)
def pearson(request: PearsonRequest, session: DbSession) -> PearsonResponse:
    """Blend two ingredients to one target concentration. Read-only: saves nothing."""
    return pearson_service.analyse(session, request)
