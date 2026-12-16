"""Decides which supplier price a calculation uses for each ingredient.

The rule is deliberately simple and is reported back with every result, so nobody has to guess
which price was applied (docs/FORMULATION_METHODOLOGY.md section 1):

1. Only prices *in effect on the price date* count: effective_from <= date and
   (effective_to is empty or effective_to >= date).
2. Only prices in the requested currency count. Currencies are never converted.
3. If the caller names a supplier for an ingredient, that supplier's price is used, even when it
   is marked unavailable (a warning is added). A named supplier with no usable price gives
   "no price"; it never falls back to another supplier silently.
4. Otherwise the cheapest *effective* price among active suppliers is used, ignoring prices marked
   unavailable. Ties go to the older price record, so the result is deterministic.
5. The effective price is price_per_kg, plus transport_cost_per_kg when transport is included.
6. If nothing qualifies the ingredient is "no price". It is never priced at zero.
"""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db.models import SupplierIngredientPrice

Selection = Literal["supplier_chosen", "lowest_effective_price"]


@dataclass(frozen=True)
class ResolvedPrice:
    status: Literal["priced", "no_price"]
    selection: Selection | None = None
    price_id: int | None = None
    supplier_id: int | None = None
    supplier_name: str | None = None
    price_per_kg: Decimal | None = None
    transport_cost_per_kg: Decimal | None = None
    effective_price_per_kg: Decimal | None = None
    availability_status: str | None = None
    note: str | None = None


def _effective(row: SupplierIngredientPrice, include_transport: bool) -> Decimal:
    price = Decimal(row.price_per_kg)
    return price + Decimal(row.transport_cost_per_kg) if include_transport else price


def _priced(
    row: SupplierIngredientPrice, selection: Selection, include_transport: bool, note: str | None
) -> ResolvedPrice:
    return ResolvedPrice(
        status="priced",
        selection=selection,
        price_id=row.id,
        supplier_id=row.supplier_id,
        supplier_name=row.supplier.name,
        price_per_kg=Decimal(row.price_per_kg),
        transport_cost_per_kg=Decimal(row.transport_cost_per_kg),
        effective_price_per_kg=_effective(row, include_transport),
        availability_status=row.availability_status,
        note=note,
    )


def _resolve_one(
    rows: Sequence[SupplierIngredientPrice],
    supplier_id: int | None,
    currency: str,
    include_transport: bool,
    ingredient_name: str,
    price_date: date,
    warnings: list[str],
) -> ResolvedPrice:
    if supplier_id is not None:
        own = [r for r in rows if r.supplier_id == supplier_id]
        in_currency = [r for r in own if r.currency_code == currency]
        if not in_currency:
            if own:
                reason = f"The chosen supplier's price is not in {currency}"
            else:
                reason = f"The chosen supplier has no price in effect on {price_date}"
            return ResolvedPrice(status="no_price", note=reason)
        row = in_currency[0]  # one open/closed row per supplier covers any given date
        if row.availability_status == "unavailable":
            warnings.append(
                f"{ingredient_name}: {row.supplier.name} is marked unavailable for this ingredient"
            )
        return _priced(row, "supplier_chosen", include_transport, None)

    if not rows:
        return ResolvedPrice(status="no_price", note=f"No price in effect on {price_date}")
    usable = [
        r
        for r in rows
        if r.currency_code == currency
        and r.supplier.is_active
        and r.availability_status != "unavailable"
    ]
    if not usable:
        if all(r.currency_code != currency for r in rows):
            reason = f"Prices exist, but none in {currency}"
        else:
            reason = "Prices exist, but none from an active, available supplier"
        return ResolvedPrice(status="no_price", note=reason)
    best = min(usable, key=lambda r: (_effective(r, include_transport), r.id))
    note = (
        f"Cheapest of {len(usable)} suppliers" if len(usable) > 1 else "Only supplier with a price"
    )
    return _priced(best, "lowest_effective_price", include_transport, note)


def resolve_prices(
    session: Session,
    ingredients: Mapping[int, str],
    supplier_choice: Mapping[int, int | None],
    *,
    currency: str,
    include_transport: bool,
    price_date: date,
    warnings: list[str],
) -> dict[int, ResolvedPrice]:
    """Resolve one price per ingredient. `ingredients` maps ingredient id to its name."""
    rows = session.scalars(
        select(SupplierIngredientPrice).where(
            SupplierIngredientPrice.ingredient_id.in_(list(ingredients)),
            SupplierIngredientPrice.effective_from <= price_date,
            or_(
                SupplierIngredientPrice.effective_to.is_(None),
                SupplierIngredientPrice.effective_to >= price_date,
            ),
        )
    )
    by_ingredient: dict[int, list[SupplierIngredientPrice]] = defaultdict(list)
    for row in rows:
        by_ingredient[row.ingredient_id].append(row)
    return {
        ing_id: _resolve_one(
            by_ingredient.get(ing_id, []),
            supplier_choice.get(ing_id),
            currency,
            include_transport,
            name,
            price_date,
            warnings,
        )
        for ing_id, name in ingredients.items()
    }
