from fastapi import APIRouter, Response

from app.api.access import AS_VIEWER
from app.api.deps import DbSession
from app.api.downloads import EXPORT_RESPONSES, ExportFormat, export_response
from app.schemas.comparison import ComparisonRequest, FormulationComparison
from app.services import analysis_export, comparison_service

router = APIRouter(prefix="/comparisons", tags=["comparisons"])


@router.post("", response_model=FormulationComparison, dependencies=[AS_VIEWER])
def compare_formulations(data: ComparisonRequest, session: DbSession) -> FormulationComparison:
    """Read-only, so it returns 200 and records nothing."""
    return comparison_service.compare(session, data.formulation_ids)


@router.post(
    "/export", response_class=Response, responses=EXPORT_RESPONSES, dependencies=[AS_VIEWER]
)
def export_comparison(
    data: ComparisonRequest, session: DbSession, export_format: ExportFormat
) -> Response:
    """The comparison as a CSV file or an Excel workbook. Read-only: it records nothing."""
    comparison = comparison_service.compare(session, data.formulation_ids)
    return export_response(
        export_format,
        lambda: analysis_export.render_comparison_csv(comparison),
        lambda: analysis_export.render_comparison_xlsx(comparison),
        "feedform-comparison",
    )
