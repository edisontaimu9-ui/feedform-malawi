from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import Money, Quantity
from app.schemas.ingredient import Availability

PositiveMoney = Annotated[Money, Field(gt=0, max_digits=14, decimal_places=4)]
NonNegMoney = Annotated[Money, Field(ge=0, max_digits=14, decimal_places=4)]
Kg = Annotated[Quantity, Field(ge=0, max_digits=14, decimal_places=3)]


class SupplierCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: Annotated[str, Field(min_length=1, max_length=150)]
    contact_person: Annotated[str, Field(max_length=150)] | None = None
    phone: Annotated[str, Field(max_length=50)] | None = None
    email: Annotated[str, Field(max_length=200)] | None = None
    address: str | None = None
    district: Annotated[str, Field(max_length=100)] | None = None
    notes: str | None = None


class SupplierUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: Annotated[str, Field(min_length=1, max_length=150)] | None = None
    contact_person: Annotated[str, Field(max_length=150)] | None = None
    phone: Annotated[str, Field(max_length=50)] | None = None
    email: Annotated[str, Field(max_length=200)] | None = None
    address: str | None = None
    district: Annotated[str, Field(max_length=100)] | None = None
    notes: str | None = None


class SupplierOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    contact_person: str | None
    phone: str | None
    email: str | None
    address: str | None
    district: str | None
    notes: str | None
    is_active: bool


class PriceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    supplier_id: int
    price_per_kg: PositiveMoney
    currency_code: Annotated[str, Field(min_length=3, max_length=3)] | None = None
    transport_cost_per_kg: NonNegMoney = Decimal("0")
    min_order_kg: Kg | None = None
    available_quantity_kg: Kg | None = None
    availability_status: Availability = "available"
    effective_from: date | None = None
    notes: str | None = None


class PriceUpdate(BaseModel):
    """Corrections to an existing price row. A real price change is a new row (POST)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    price_per_kg: PositiveMoney | None = None
    currency_code: Annotated[str, Field(min_length=3, max_length=3)] | None = None
    transport_cost_per_kg: NonNegMoney | None = None
    min_order_kg: Kg | None = None
    available_quantity_kg: Kg | None = None
    availability_status: Availability | None = None
    notes: str | None = None


class PriceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    ingredient_id: int
    supplier: SupplierOut
    price_per_kg: Money
    currency_code: str
    transport_cost_per_kg: Money
    min_order_kg: Quantity | None
    available_quantity_kg: Quantity | None
    availability_status: Availability
    effective_from: date
    effective_to: date | None
    notes: str | None


class ComparisonIssue(BaseModel):
    code: str
    message: str
    blocking: bool


class ComparisonRow(BaseModel):
    price_id: int
    supplier: SupplierOut
    price_per_kg: Money
    transport_cost_per_kg: Money
    comparison_price_per_kg: Money
    delivered_price_per_kg: Money
    transport_share_pct: Quantity
    availability_status: Availability
    min_order_kg: Quantity | None
    available_quantity_kg: Quantity | None
    effective_from: date
    rank: int | None
    difference_per_kg: Money | None
    difference_pct: Quantity | None
    total_cost: Money | None
    issues: list[ComparisonIssue]


class PriceComparison(BaseModel):
    ingredient_id: int
    ingredient_name: str
    price_date: date
    currency_code: str
    include_transport: bool
    quantity_kg: Quantity | None
    rows: list[ComparisonRow]
    cheapest_supplier_id: int | None
    cheapest_without_transport_supplier_id: int | None
    cheapest_with_transport_supplier_id: int | None
    transport_changes_cheapest: bool
    other_currency_prices: int
    notes: list[str]
