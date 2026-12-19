from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response

from app.api.access import AS_NUTRITIONIST, AS_VIEWER
from app.api.deps import DbSession
from app.db.models import Supplier
from app.schemas.common import DbId, Page, PageParams
from app.schemas.supplier import PriceOut, SupplierCreate, SupplierOut, SupplierUpdate
from app.services import price_service
from app.services import supplier_service as svc

router = APIRouter(prefix="/suppliers", tags=["suppliers"])
Paging = Annotated[PageParams, Depends()]


@router.get("", response_model=Page[SupplierOut], dependencies=[AS_VIEWER])
def list_suppliers(
    session: DbSession,
    params: Paging,
    q: str | None = None,
    status: Literal["active", "inactive", "all"] = "active",
) -> Page[SupplierOut]:
    items, total = svc.list_suppliers(session, params, q, status)
    return Page(
        items=[SupplierOut.model_validate(i) for i in items],
        page=params.page,
        page_size=params.page_size,
        total=total,
    )


@router.post("", response_model=SupplierOut, status_code=201, dependencies=[AS_NUTRITIONIST])
def create_supplier(data: SupplierCreate, session: DbSession, response: Response) -> Supplier:
    supplier = svc.create_supplier(session, data)
    session.commit()
    response.headers["Location"] = f"/suppliers/{supplier.id}"
    return supplier


@router.get("/{supplier_id}", response_model=SupplierOut, dependencies=[AS_VIEWER])
def read_supplier(supplier_id: DbId, session: DbSession) -> Supplier:
    return svc.get_supplier(session, supplier_id)


@router.patch("/{supplier_id}", response_model=SupplierOut, dependencies=[AS_NUTRITIONIST])
def patch_supplier(supplier_id: DbId, data: SupplierUpdate, session: DbSession) -> Supplier:
    supplier = svc.update_supplier(session, supplier_id, data)
    session.commit()
    return supplier


@router.post(
    "/{supplier_id}/deactivate", response_model=SupplierOut, dependencies=[AS_NUTRITIONIST]
)
def deactivate_supplier(supplier_id: DbId, session: DbSession) -> Supplier:
    supplier = svc.set_active(session, supplier_id, False)
    session.commit()
    return supplier


@router.post(
    "/{supplier_id}/reactivate", response_model=SupplierOut, dependencies=[AS_NUTRITIONIST]
)
def reactivate_supplier(supplier_id: DbId, session: DbSession) -> Supplier:
    supplier = svc.set_active(session, supplier_id, True)
    session.commit()
    return supplier


@router.delete("/{supplier_id}", status_code=204, dependencies=[AS_NUTRITIONIST])
def delete_supplier(supplier_id: DbId, session: DbSession) -> Response:
    svc.delete_supplier(session, supplier_id)
    session.commit()
    return Response(status_code=204)


@router.get("/{supplier_id}/prices", response_model=list[PriceOut], dependencies=[AS_VIEWER])
def supplier_prices(supplier_id: DbId, session: DbSession, history: bool = False) -> list[PriceOut]:
    svc.get_supplier(session, supplier_id)
    rows = price_service.list_prices(session, supplier_id=supplier_id, history=history)
    return [PriceOut.model_validate(r) for r in rows]
