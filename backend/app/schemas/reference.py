from pydantic import BaseModel, ConfigDict


class NutrientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    unit: str
    basis: str
    nutrient_group: str
    display_order: int
    species_specific: bool
    description: str | None = None


class IngredientCategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    sort_order: int


class CurrencyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    code: str
    name: str
    symbol: str
    minor_units: int
