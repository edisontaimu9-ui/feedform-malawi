from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response

from app.api.access import AS_NUTRITIONIST, AS_VIEWER
from app.api.deps import DbSession
from app.api.downloads import EXPORT_RESPONSES, ExportFormat, export_response
from app.schemas.common import Page, PageParams
from app.schemas.formulation import FormulationDetail
from app.schemas.optimisation import OptimiseRequest, RunDetail, RunSave, RunSummary
from app.services import analysis_export
from app.services import optimisation_service as svc

router = APIRouter(prefix="/optimisations", tags=["optimisations"])
Paging = Annotated[PageParams, Depends()]
Id = Annotated[int, Path(ge=1, le=2_147_483_647)]


@router.get("", response_model=Page[RunSummary], dependencies=[AS_VIEWER])
def list_runs(session: DbSession, params: Paging) -> Page[RunSummary]:
    items, total = svc.list_runs(session, params)
    return Page(items=items, page=params.page, page_size=params.page_size, total=total)


@router.post("", response_model=RunDetail, status_code=201, dependencies=[AS_NUTRITIONIST])
def create_run(data: OptimiseRequest, session: DbSession, response: Response) -> RunDetail:
    """Every completed run is recorded, including infeasible ones."""
    record = svc.run(session, data)
    session.commit()
    response.headers["Location"] = f"/optimisations/{record.id}"
    return record


@router.get("/{run_id}", response_model=RunDetail, dependencies=[AS_VIEWER])
def read_run(run_id: Id, session: DbSession) -> RunDetail:
    return svc.read(session, run_id)


@router.get(
    "/{run_id}/export",
    response_class=Response,
    responses=EXPORT_RESPONSES,
    dependencies=[AS_VIEWER],
)
def export_run(run_id: Id, session: DbSession, export_format: ExportFormat) -> Response:
    """The recorded run as a CSV file or an Excel workbook. Read-only and stateless."""
    run = svc.read(session, run_id)
    return export_response(
        export_format,
        lambda: analysis_export.render_run_csv(run),
        lambda: analysis_export.render_run_xlsx(run),
        f"feedform-run-{run_id}",
    )


@router.post(
    "/{run_id}/save",
    response_model=FormulationDetail,
    status_code=201,
    dependencies=[AS_NUTRITIONIST],
)
def save_run(run_id: Id, data: RunSave, session: DbSession) -> FormulationDetail:
    saved = svc.save(session, run_id, data)
    session.commit()
    return saved
