from fastapi import APIRouter

from app.api.deps import DbSession
from app.schemas.comparison import ComparisonRequest, FormulationComparison
from app.services import comparison_service

router = APIRouter(prefix="/comparisons", tags=["comparisons"])


@router.post("", response_model=FormulationComparison)
def compare_formulations(data: ComparisonRequest, session: DbSession) -> FormulationComparison:
    """Read-only, so it returns 200 and records nothing."""
    return comparison_service.compare(session, data.formulation_ids)
