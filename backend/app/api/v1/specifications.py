from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response

from app.api.access import AS_NUTRITIONIST, AS_VIEWER
from app.api.deps import DbSession
from app.schemas.common import Code, Page, PageParams
from app.schemas.specification import (
    RequirementIn,
    RequirementOut,
    SpecificationCopy,
    SpecificationCreate,
    SpecificationDetail,
    SpecificationSummary,
    SpecificationUpdate,
    SpecStatus,
)
from app.services import specification_service as svc

router = APIRouter(prefix="/specifications", tags=["specifications"])
Paging = Annotated[PageParams, Depends()]
Id = Annotated[int, Path(ge=1, le=2_147_483_647)]
NutrientCode = Annotated[str, Path(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9_]+$")]


@router.get("", response_model=Page[SpecificationSummary], dependencies=[AS_VIEWER])
def list_specifications(
    session: DbSession,
    params: Paging,
    q: Annotated[str | None, Query(max_length=150, pattern=r"^[^\x00]*$")] = None,
    feeding_stage: Code | None = None,
    status: SpecStatus | None = None,
) -> Page[SpecificationSummary]:
    items, total = svc.list_specifications(session, params, q, feeding_stage, status)
    return Page(
        items=[svc.summary(i) for i in items],
        page=params.page,
        page_size=params.page_size,
        total=total,
    )


@router.post(
    "", response_model=SpecificationDetail, status_code=201, dependencies=[AS_NUTRITIONIST]
)
def create_specification(
    data: SpecificationCreate, session: DbSession, response: Response
) -> SpecificationDetail:
    spec = svc.create_specification(session, data)
    result = svc.detail(spec)
    session.commit()
    response.headers["Location"] = f"/specifications/{result.id}"
    return result


@router.get("/{spec_id}", response_model=SpecificationDetail, dependencies=[AS_VIEWER])
def read_specification(spec_id: Id, session: DbSession) -> SpecificationDetail:
    return svc.detail(svc.get_specification(session, spec_id))


@router.patch("/{spec_id}", response_model=SpecificationDetail, dependencies=[AS_NUTRITIONIST])
def update_specification(
    spec_id: Id, data: SpecificationUpdate, session: DbSession
) -> SpecificationDetail:
    result = svc.detail(svc.update_specification(session, spec_id, data))
    session.commit()
    return result


@router.delete("/{spec_id}", status_code=204, dependencies=[AS_NUTRITIONIST])
def delete_specification(spec_id: Id, session: DbSession) -> Response:
    svc.delete_specification(session, spec_id)
    session.commit()
    return Response(status_code=204)


@router.post(
    "/{spec_id}/copy",
    response_model=SpecificationDetail,
    status_code=201,
    dependencies=[AS_NUTRITIONIST],
)
def copy_specification(
    spec_id: Id, data: SpecificationCopy, session: DbSession, response: Response
) -> SpecificationDetail:
    result = svc.detail(svc.copy_specification(session, spec_id, data))
    session.commit()
    response.headers["Location"] = f"/specifications/{result.id}"
    return result


@router.put(
    "/{spec_id}/requirements/{nutrient_code}",
    response_model=RequirementOut,
    dependencies=[AS_NUTRITIONIST],
)
def put_requirement(
    spec_id: Id, nutrient_code: NutrientCode, data: RequirementIn, session: DbSession
) -> RequirementOut:
    result = svc.requirement_out(svc.put_requirement(session, spec_id, nutrient_code, data))
    session.commit()
    return result


@router.delete(
    "/{spec_id}/requirements/{nutrient_code}", status_code=204, dependencies=[AS_NUTRITIONIST]
)
def delete_requirement(spec_id: Id, nutrient_code: NutrientCode, session: DbSession) -> Response:
    svc.delete_requirement(session, spec_id, nutrient_code)
    session.commit()
    return Response(status_code=204)
