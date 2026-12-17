from decimal import Decimal
from typing import Annotated, Generic, TypeVar

from pydantic import BaseModel, Field, PlainSerializer

# Quantities and nutrient values are serialised as JSON numbers (money uses strings; see API.md).
Quantity = Annotated[Decimal, PlainSerializer(float, return_type=float, when_used="json")]
# Money is serialised as a plain decimal string, e.g. "1250.5000", never as a float.
Money = Annotated[
    Decimal, PlainSerializer(lambda d: format(d, "f"), return_type=str, when_used="json")
]

# Bounds match the database column type, so an oversized id is a 422 and never a database error.
DbId = Annotated[int, Field(ge=1, le=2_147_483_647)]
# Reference codes are plain identifiers. This also keeps NUL and other control characters
# away from the database.
Code = Annotated[str, Field(min_length=1, max_length=40, pattern=r"^[A-Za-z0-9_]+$")]
# A nutrient concentration, limit or target: never negative, and the same precision as the
# Numeric(14, 4) columns that store it.
Concentration = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=4)]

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
