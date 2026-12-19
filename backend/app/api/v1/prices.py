from fastapi import APIRouter, Response

from app.api.access import AS_NUTRITIONIST
from app.api.deps import DbSession
from app.schemas.common import DbId
from app.schemas.supplier import PriceOut, PriceUpdate
from app.services import price_service as svc

router = APIRouter(prefix="/prices", tags=["prices"])


@router.patch("/{price_id}", response_model=PriceOut, dependencies=[AS_NUTRITIONIST])
def patch_price(price_id: DbId, data: PriceUpdate, session: DbSession) -> PriceOut:
    row = svc.update_price(session, price_id, data)
    session.commit()
    return PriceOut.model_validate(row)


@router.delete("/{price_id}", status_code=204, dependencies=[AS_NUTRITIONIST])
def delete_price(price_id: DbId, session: DbSession) -> Response:
    svc.delete_price(session, price_id)
    session.commit()
    return Response(status_code=204)
