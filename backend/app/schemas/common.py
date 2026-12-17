from decimal import Decimal
from typing import Annotated, Generic, TypeVar

from pydantic import BaseModel, Field, PlainSerializer

# Quantities and nutrient values are serialised as JSON numbers (money uses strings; see API.md).
Quantity = Annotated[Decimal, PlainSerializer(float, return_type=float, when_used="json")]
# Money is serialised as a plain decimal string, e.g. "1250.5000", never as a float.
Money = Annotated[
    Decimal, PlainSerializer(lambda d: format(d, "f"), return_type=str, when_used="json")
]

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    page: int
    page_size: int
    total: int


class PageParams(BaseModel):
    # The upper bound keeps the offset far inside PostgreSQL's bigint range, so an absurd page
    # number is a 422 and never a database error.
    page: int = Field(default=1, ge=1, le=1_000_000)
    page_size: int = Field(default=50, ge=1, le=200)

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size
