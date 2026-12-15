from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import Quantity


class SettingsResponse(BaseModel):
    default_currency: str
    default_batch_size_kg: Quantity
    decimal_places: int
    include_transport_in_price: bool


class SettingsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    default_currency: Annotated[str, Field(min_length=3, max_length=3)] | None = None
    default_batch_size_kg: Annotated[Quantity, Field(gt=0, le=1_000_000)] | None = None
    decimal_places: Annotated[int, Field(ge=0, le=6)] | None = None
    include_transport_in_price: bool | None = None
