from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Body, Depends, Query, Request, Response

from app.api.access import AS_NUTRITIONIST, AS_VIEWER
from app.api.deps import DbSession
from app.core.errors import PayloadTooLargeError
from app.schemas.common import DbId, Page, PageParams
from app.schemas.importing import ImportResult
from app.schemas.ingredient import (
    Availability,
    IngredientCreate,
    IngredientDetail,
    IngredientSummary,
    IngredientUpdate,
    NutrientValueCreate,
    NutrientValueOut,
    NutrientValueUpdate,
)
from app.schemas.supplier import PriceComparison, PriceCreate, PriceOut
from app.services import csv_service, price_comparison_service, price_service
from app.services import ingredient_service as svc
from app.services import nutrient_value_service as values

router = APIRouter(prefix="/ingredients", tags=["ingredients"])
Paging = Annotated[PageParams, Depends()]


def _detail(session: DbSession, ingredient_id: DbId) -> IngredientDetail:
    return svc.build_detail(session, svc.get_ingredient(session, ingredient_id))


@router.get("", response_model=Page[IngredientSummary], dependencies=[AS_VIEWER])
def list_ingredients(
    session: DbSession,
    params: Paging,
    q: str | None = None,
    category_id: DbId | None = None,
    availability_status: Availability | None = None,
    status: Literal["active", "inactive", "all"] = "active",
    incomplete: bool | None = None,
    sort: str = "name",
) -> Page[IngredientSummary]:
    items, total = svc.list_ingredients(
        session,
        params,
        q=q,
        category_id=category_id,
        availability_status=availability_status,
        status=status,
        incomplete=incomplete,
        sort=sort,
    )
    return Page(items=items, page=params.page, page_size=params.page_size, total=total)


@router.post("", response_model=IngredientDetail, status_code=201, dependencies=[AS_NUTRITIONIST])
def create_ingredient(
    data: IngredientCreate, session: DbSession, response: Response
) -> IngredientDetail:
    ingredient = svc.create_ingredient(session, data)
    session.commit()
    response.headers["Location"] = f"/ingredients/{ingredient.id}"
    return svc.build_detail(session, ingredient)


# --- import / export (declared before /{ingredient_id} so they are not captured by it) ---


@router.get("/export", dependencies=[AS_VIEWER])
def export_ingredients(session: DbSession, include_inactive: bool = False) -> Response:
    content = csv_service.export_csv(session, include_inactive)
    return Response(
        content=content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="feedform-ingredients.csv"'},
    )


@router.get("/import-template", dependencies=[AS_VIEWER])
def import_template(session: DbSession) -> Response:
    return Response(
        content=csv_service.template_csv(session),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="feedform-import-template.csv"'},
    )


@router.post("/import", response_model=ImportResult, dependencies=[AS_NUTRITIONIST])
def import_ingredients(
    request: Request,
    session: DbSession,
    body: Annotated[bytes, Body(media_type="text/csv")] = b"",
    validate_only: bool = False,
) -> ImportResult:
    declared = int(request.headers.get("content-length") or 0)
    if declared > csv_service.MAX_BYTES or len(body) > csv_service.MAX_BYTES:
        raise PayloadTooLargeError("CSV file is too large (limit 1 MB)")
    result = csv_service.import_csv(session, body, validate_only)
    if result.committed:
        session.commit()
    return result


# --- single ingredient ---


@router.get("/{ingredient_id}", response_model=IngredientDetail, dependencies=[AS_VIEWER])
def read_ingredient(ingredient_id: DbId, session: DbSession) -> IngredientDetail:
    return _detail(session, ingredient_id)


@router.patch("/{ingredient_id}", response_model=IngredientDetail, dependencies=[AS_NUTRITIONIST])
def patch_ingredient(
    ingredient_id: DbId, data: IngredientUpdate, session: DbSession
) -> IngredientDetail:
    ingredient = svc.update_ingredient(session, ingredient_id, data)
    session.commit()
    return svc.build_detail(session, ingredient)


@router.post(
    "/{ingredient_id}/deactivate", response_model=IngredientDetail, dependencies=[AS_NUTRITIONIST]
)
def deactivate_ingredient(ingredient_id: DbId, session: DbSession) -> IngredientDetail:
    ingredient = svc.deactivate_ingredient(session, ingredient_id)
    session.commit()
    return svc.build_detail(session, ingredient)


@router.post(
    "/{ingredient_id}/reactivate", response_model=IngredientDetail, dependencies=[AS_NUTRITIONIST]
)
def reactivate_ingredient(ingredient_id: DbId, session: DbSession) -> IngredientDetail:
    ingredient = svc.reactivate_ingredient(session, ingredient_id)
    session.commit()
    return svc.build_detail(session, ingredient)


@router.delete("/{ingredient_id}", status_code=204, dependencies=[AS_NUTRITIONIST])
def delete_ingredient(ingredient_id: DbId, session: DbSession, confirm: bool = False) -> Response:
    svc.delete_ingredient(session, ingredient_id, confirm)
    session.commit()
    return Response(status_code=204)


# --- nutrient values ---


@router.get(
    "/{ingredient_id}/nutrient-values",
    response_model=list[NutrientValueOut],
    dependencies=[AS_VIEWER],
)
def list_nutrient_values(ingredient_id: DbId, session: DbSession) -> list[NutrientValueOut]:
    svc.get_ingredient(session, ingredient_id)
    return [NutrientValueOut.model_validate(v) for v in values.list_values(session, ingredient_id)]


@router.post(
    "/{ingredient_id}/nutrient-values",
    response_model=NutrientValueOut,
    status_code=201,
    dependencies=[AS_NUTRITIONIST],
)
def add_nutrient_value(
    ingredient_id: DbId, data: NutrientValueCreate, session: DbSession
) -> NutrientValueOut:
    ingredient = svc.get_ingredient(session, ingredient_id)
    row = values.add_value(session, ingredient, data)
    session.commit()
    return NutrientValueOut.model_validate(row)


@router.patch(
    "/{ingredient_id}/nutrient-values/{value_id}",
    response_model=NutrientValueOut,
    dependencies=[AS_NUTRITIONIST],
)
def patch_nutrient_value(
    ingredient_id: DbId, value_id: DbId, data: NutrientValueUpdate, session: DbSession
) -> NutrientValueOut:
    row = values.update_value(session, ingredient_id, value_id, data)
    session.commit()
    return NutrientValueOut.model_validate(row)


@router.post(
    "/{ingredient_id}/nutrient-values/{value_id}/select",
    response_model=NutrientValueOut,
    dependencies=[AS_NUTRITIONIST],
)
def select_nutrient_value(
    ingredient_id: DbId, value_id: DbId, session: DbSession
) -> NutrientValueOut:
    row = values.select_value(session, ingredient_id, value_id)
    session.commit()
    return NutrientValueOut.model_validate(row)


@router.delete(
    "/{ingredient_id}/nutrient-values/{value_id}", status_code=204, dependencies=[AS_NUTRITIONIST]
)
def delete_nutrient_value(ingredient_id: DbId, value_id: DbId, session: DbSession) -> Response:
    values.delete_value(session, ingredient_id, value_id)
    session.commit()
    return Response(status_code=204)


# --- prices ---


@router.get("/{ingredient_id}/prices", response_model=list[PriceOut], dependencies=[AS_VIEWER])
def list_ingredient_prices(
    ingredient_id: DbId, session: DbSession, history: bool = False
) -> list[PriceOut]:
    svc.get_ingredient(session, ingredient_id)
    rows = price_service.list_prices(session, ingredient_id=ingredient_id, history=history)
    return [PriceOut.model_validate(r) for r in rows]


@router.post(
    "/{ingredient_id}/prices",
    response_model=PriceOut,
    status_code=201,
    dependencies=[AS_NUTRITIONIST],
)
def create_ingredient_price(ingredient_id: DbId, data: PriceCreate, session: DbSession) -> PriceOut:
    row = price_service.create_price(session, ingredient_id, data)
    session.commit()
    return PriceOut.model_validate(row)


@router.get(
    "/{ingredient_id}/price-comparison", response_model=PriceComparison, dependencies=[AS_VIEWER]
)
def compare_ingredient_prices(
    ingredient_id: DbId,
    session: DbSession,
    currency_code: Annotated[str | None, Query(min_length=3, max_length=3)] = None,
    include_transport: bool | None = None,
    price_date: date | None = None,
    quantity_kg: Annotated[Decimal | None, Query(gt=0, max_digits=14, decimal_places=3)] = None,
) -> PriceComparison:
    return price_comparison_service.compare_ingredient_prices(
        session,
        ingredient_id,
        currency=currency_code,
        include_transport=include_transport,
        price_date=price_date,
        quantity_kg=quantity_kg,
    )
