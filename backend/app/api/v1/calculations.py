from fastapi import APIRouter

from app.api.access import AS_VIEWER
from app.api.deps import DbSession
from app.schemas.calculation import (
    AnalyseRequest,
    AnalyseResponse,
    EvaluateRequest,
    EvaluateResponse,
    PearsonRequest,
    PearsonResponse,
)
from app.services import calculation_service, evaluation_service, pearson_service

router = APIRouter(prefix="/calculations", tags=["calculations"])


@router.post("/analyse", response_model=AnalyseResponse, dependencies=[AS_VIEWER])
def analyse(request: AnalyseRequest, session: DbSession) -> AnalyseResponse:
    """Nutrient composition and cost of a batch of stored ingredients. Read-only: saves nothing."""
    return calculation_service.analyse(session, request)


@router.post("/evaluate", response_model=EvaluateResponse, dependencies=[AS_VIEWER])
def evaluate(request: EvaluateRequest, session: DbSession) -> EvaluateResponse:
    """Analyse a batch and check it against the batch size and targets. Read-only."""
    return evaluation_service.evaluate(session, request)


@router.post("/pearson-square", response_model=PearsonResponse, dependencies=[AS_VIEWER])
def pearson(request: PearsonRequest, session: DbSession) -> PearsonResponse:
    """Blend two ingredients to one target concentration. Read-only: saves nothing."""
    return pearson_service.analyse(session, request)
