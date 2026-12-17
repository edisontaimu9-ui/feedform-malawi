"""Supplier price comparison for one ingredient (Phase 8B). Read-only."""

from datetime import date
from decimal import Decimal

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db.models import SupplierIngredientPrice
from app.domain.pricing import ComparedOffer, Offer, cheapest_supplier, compare_offers
from app.schemas.supplier import (
    ComparisonIssue,
    ComparisonRow,
    PriceComparison,
    SupplierOut,
)
from app.services import price_service, settings_service
from app.services.ingredient_service import get_ingredient


def _offer(row: SupplierIngredientPrice) -> Offer:
    return Offer(
        price_id=row.id,
        supplier_id=row.supplier_id,
        supplier_name=row.supplier.name,
        supplier_active=row.supplier.is_active,
        price_per_kg=Decimal(row.price_per_kg),
        transport_cost_per_kg=Decimal(row.transport_cost_per_kg),
        availability_status=row.availability_status,  # type: ignore[arg-type]
        min_order_kg=None if row.min_order_kg is None else Decimal(row.min_order_kg),
        available_quantity_kg=(
            None if row.available_quantity_kg is None else Decimal(row.available_quantity_kg)
        ),
        effective_from=row.effective_from,
    )


def _row(compared: ComparedOffer, row: SupplierIngredientPrice) -> ComparisonRow:
    return ComparisonRow(
        price_id=row.id,
        supplier=SupplierOut.model_validate(row.supplier),
        price_per_kg=compared.offer.price_per_kg,
        transport_cost_per_kg=compared.offer.transport_cost_per_kg,
        comparison_price_per_kg=compared.comparison_price_per_kg,
        delivered_price_per_kg=compared.delivered_price_per_kg,
        transport_share_pct=compared.transport_share_pct,
        availability_status=row.availability_status,  # type: ignore[arg-type]
        min_order_kg=compared.offer.min_order_kg,
        available_quantity_kg=compared.offer.available_quantity_kg,
        effective_from=row.effective_from,
        rank=compared.rank,
        difference_per_kg=compared.difference_per_kg,
        difference_pct=compared.difference_pct,
        total_cost=compared.total_cost,
        issues=[
            ComparisonIssue(code=i.code, message=i.message, blocking=i.blocking)
            for i in compared.issues
        ],
    )


def compare_ingredient_prices(
    session: Session,
    ingredient_id: int,
    *,
    currency: str | None,
    include_transport: bool | None,
    price_date: date | None,
    quantity_kg: Decimal | None,
) -> PriceComparison:
    ingredient = get_ingredient(session, ingredient_id)
    code = price_service.resolve_currency(session, currency)
    with_transport = (
        settings_service.get_settings_values(session).include_transport_in_price
        if include_transport is None
        else include_transport
    )
    on = price_date or date.today()

    rows = list(
        session.scalars(
            select(SupplierIngredientPrice).where(
                SupplierIngredientPrice.ingredient_id == ingredient.id,
                SupplierIngredientPrice.effective_from <= on,
                or_(
                    SupplierIngredientPrice.effective_to.is_(None),
                    SupplierIngredientPrice.effective_to >= on,
                ),
            )
        )
    )
    in_currency = [r for r in rows if r.currency_code == code]
    other = len(rows) - len(in_currency)
    by_price_id = {r.id: r for r in in_currency}
    offers = [_offer(r) for r in in_currency]

    compared = compare_offers(offers, include_transport=with_transport, quantity_kg=quantity_kg)
    cheapest = cheapest_supplier(offers, include_transport=with_transport, quantity_kg=quantity_kg)
    without = cheapest_supplier(offers, include_transport=False, quantity_kg=quantity_kg)
    with_t = cheapest_supplier(offers, include_transport=True, quantity_kg=quantity_kg)

    notes: list[str] = []
    if other:
        notes.append(
            f"{other} price(s) in another currency were left out. Currencies are never converted."
        )
    if not rows:
        notes.append(f"No supplier has a price in effect on {on}.")
    elif in_currency and cheapest is None:
        notes.append("No supplier can currently be ranked; see the reason on each row.")
    if without is not None and with_t is not None and without != with_t:
        notes.append("The cheapest supplier changes once transport is included.")

    return PriceComparison(
        ingredient_id=ingredient.id,
        ingredient_name=ingredient.name,
        price_date=on,
        currency_code=code,
        include_transport=with_transport,
        quantity_kg=quantity_kg,
        rows=[_row(c, by_price_id[c.offer.price_id]) for c in compared],
        cheapest_supplier_id=cheapest,
        cheapest_without_transport_supplier_id=without,
        cheapest_with_transport_supplier_id=with_t,
        transport_changes_cheapest=without is not None and with_t is not None and without != with_t,
        other_currency_prices=other,
        notes=notes,
    )
