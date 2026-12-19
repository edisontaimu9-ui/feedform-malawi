from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.api.access import AS_NUTRITIONIST, AS_VIEWER
from app.api.deps import DbSession
from app.db.models import DataSource
from app.schemas.common import DbId, Page, PageParams
from app.schemas.data_source import DataSourceCreate, DataSourceOut, DataSourceUpdate, SourceType
from app.services import data_source_service as svc

router = APIRouter(prefix="/data-sources", tags=["data-sources"])
Paging = Annotated[PageParams, Depends()]


@router.get("", response_model=Page[DataSourceOut], dependencies=[AS_VIEWER])
def list_sources(
    session: DbSession,
    params: Paging,
    q: str | None = None,
    source_type: SourceType | None = None,
) -> Page[DataSourceOut]:
    items, total = svc.list_data_sources(session, params, q, source_type)
    return Page(
        items=[DataSourceOut.model_validate(i) for i in items],
        page=params.page,
        page_size=params.page_size,
        total=total,
    )


@router.post("", response_model=DataSourceOut, status_code=201, dependencies=[AS_NUTRITIONIST])
def create_source(data: DataSourceCreate, session: DbSession, response: Response) -> DataSource:
    source = svc.create_data_source(session, data)
    session.commit()
    response.headers["Location"] = f"/data-sources/{source.id}"
    return source


@router.get("/{source_id}", response_model=DataSourceOut, dependencies=[AS_VIEWER])
def read_source(source_id: DbId, session: DbSession) -> DataSource:
    return svc.get_data_source(session, source_id)


@router.patch("/{source_id}", response_model=DataSourceOut, dependencies=[AS_NUTRITIONIST])
def patch_source(source_id: DbId, data: DataSourceUpdate, session: DbSession) -> DataSource:
    source = svc.update_data_source(session, source_id, data)
    session.commit()
    return source


@router.delete("/{source_id}", status_code=204, dependencies=[AS_NUTRITIONIST])
def delete_source(source_id: DbId, session: DbSession) -> Response:
    svc.delete_data_source(session, source_id)
    session.commit()
    return Response(status_code=204)
