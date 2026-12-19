from fastapi import APIRouter, Response

from app.api.access import AS_VIEWER
from app.api.deps import DbSession
from app.api.downloads import EXPORT_RESPONSES, ExportFormat, export_response
from app.schemas.sensitivity import SensitivityRequest, SensitivityResponse
from app.services import analysis_export, sensitivity_service

router = APIRouter(prefix="/sensitivity-analyses", tags=["sensitivity"])


@router.post("", response_model=SensitivityResponse, dependencies=[AS_VIEWER])
def analyse(data: SensitivityRequest, session: DbSession) -> SensitivityResponse:
    """Read-only, so it returns 200 and records nothing."""
    return sensitivity_service.analyse(session, data)


@router.post(
    "/export", response_class=Response, responses=EXPORT_RESPONSES, dependencies=[AS_VIEWER]
)
def export_analysis(
    data: SensitivityRequest, session: DbSession, export_format: ExportFormat
) -> Response:
    """The analysis, solved again on the data stored now, as a CSV file or an Excel workbook.
    Read-only: it records nothing."""
    analysis = sensitivity_service.analyse(session, data)
    return export_response(
        export_format,
        lambda: analysis_export.render_sensitivity_csv(analysis),
        lambda: analysis_export.render_sensitivity_xlsx(analysis),
        "feedform-sensitivity",
    )
