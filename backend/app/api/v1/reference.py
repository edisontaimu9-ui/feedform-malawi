from fastapi import APIRouter
from sqlalchemy import select

from app.api.deps import DbSession
from app.db.models import Currency, IngredientCategory, Nutrient
from app.schemas.reference import CurrencyOut, IngredientCategoryOut, NutrientOut

router = APIRouter(tags=["reference"])


@router.get("/nutrients", response_model=list[NutrientOut])
def list_nutrients(session: DbSession) -> list[Nutrient]:
    return list(session.scalars(select(Nutrient).order_by(Nutrient.display_order, Nutrient.id)))


@router.get("/ingredient-categories", response_model=list[IngredientCategoryOut])
def list_categories(session: DbSession) -> list[IngredientCategory]:
    return list(
        session.scalars(
            select(IngredientCategory).order_by(
                IngredientCategory.sort_order, IngredientCategory.id
            )
        )
    )


@router.get("/currencies", response_model=list[CurrencyOut])
def list_currencies(session: DbSession) -> list[Currency]:
    return list(session.scalars(select(Currency).order_by(Currency.code)))
