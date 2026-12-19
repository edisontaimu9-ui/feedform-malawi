from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query, Response

from app.api.access import AS_NUTRITIONIST, AS_VIEWER
from app.api.deps import DbSession
from app.schemas.common import Page, PageParams
from app.schemas.formulation import FormulationDetail, FormulationSave, FormulationSummary
from app.schemas.report import ReportDocument
from app.services import formulation_service as svc
from app.services import report_export, report_pdf, report_service

router = APIRouter(prefix="/formulations", tags=["formulations"])
Paging = Annotated[PageParams, Depends()]
Id = Annotated[int, Path(ge=1, le=2_147_483_647)]


@router.get("", response_model=Page[FormulationSummary], dependencies=[AS_VIEWER])
def list_formulations(session: DbSession, params: Paging) -> Page[FormulationSummary]:
    items, total = svc.list_formulations(session, params)
    return Page(items=items, page=params.page, page_size=params.page_size, total=total)


@router.post("", response_model=FormulationDetail, status_code=201, dependencies=[AS_NUTRITIONIST])
def create_formulation(
    data: FormulationSave, session: DbSession, response: Response
) -> FormulationDetail:
    saved = svc.create_formulation(session, data)
    session.commit()
    response.headers["Location"] = f"/formulations/{saved.id}"
    return saved


@router.get("/{formulation_id}", response_model=FormulationDetail, dependencies=[AS_VIEWER])
def read_formulation(formulation_id: Id, session: DbSession) -> FormulationDetail:
    return svc.read_formulation(session, formulation_id)


@router.get("/{formulation_id}/report", response_model=ReportDocument, dependencies=[AS_VIEWER])
def read_report(formulation_id: Id, session: DbSession) -> ReportDocument:
    return report_service.build_report(session, formulation_id)


@router.get(
    "/{formulation_id}/report.pdf",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}, "description": "The report as an A4 PDF"}},
    dependencies=[AS_VIEWER],
)
def read_report_pdf(formulation_id: Id, session: DbSession) -> Response:
    document = report_service.build_report(session, formulation_id)
    return Response(
        content=report_pdf.render_pdf(document),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="feedform-report-{formulation_id}.pdf"',
            "Cache-Control": "no-store",
        },
    )


_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get(
    "/{formulation_id}/export",
    response_class=Response,
    responses={
        200: {
            "content": {"text/csv": {}, _XLSX: {}},
            "description": "The formulation report as a CSV file or an Excel workbook",
        }
    },
    dependencies=[AS_VIEWER],
)
def export_formulation(
    formulation_id: Id,
    session: DbSession,
    export_format: Annotated[Literal["csv", "xlsx"], Query(alias="format")],
) -> Response:
    document = report_service.build_report(session, formulation_id)
    content: str | bytes
    if export_format == "csv":
        content, media_type = report_export.render_csv(document), "text/csv; charset=utf-8"
    else:
        content, media_type = report_export.render_xlsx(document), _XLSX
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": (
                f'attachment; filename="feedform-formulation-{formulation_id}.{export_format}"'
            ),
            "Cache-Control": "no-store",
        },
    )


@router.put("/{formulation_id}", response_model=FormulationDetail, dependencies=[AS_NUTRITIONIST])
def replace_formulation(
    formulation_id: Id, data: FormulationSave, session: DbSession
) -> FormulationDetail:
    saved = svc.replace_formulation(session, formulation_id, data)
    session.commit()
    return saved


@router.delete("/{formulation_id}", status_code=204, dependencies=[AS_NUTRITIONIST])
def delete_formulation(formulation_id: Id, session: DbSession) -> Response:
    svc.delete_formulation(session, formulation_id)
    session.commit()
    return Response(status_code=204)
