from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import DomainRuleViolation, NotFoundError
from app.db.models import Currency, Ingredient, Supplier, SupplierIngredientPrice
from app.schemas.supplier import PriceCreate, PriceUpdate
from app.services import settings_service
from app.services.ingredient_service import get_ingredient
from app.services.supplier_service import get_supplier


def _issue(field: str, message: str) -> DomainRuleViolation:
    return DomainRuleViolation(message, details=[{"field": field, "issue": message}])


def _currency(session: Session, code: str | None) -> str:
    code = (code or settings_service.get_settings_values(session).default_currency).upper()
    if session.get(Currency, code) is None:
        raise _issue("currency_code", f"{code} is not a configured currency")
    return code


def resolve_currency(session: Session, code: str | None) -> str:
    """The requested currency, or the default one; unknown codes are a 422."""
    return _currency(session, code)


def list_prices(
    session: Session,
    *,
    ingredient_id: int | None = None,
    supplier_id: int | None = None,
    history: bool = False,
) -> list[SupplierIngredientPrice]:
    stmt = select(SupplierIngredientPrice)
    if ingredient_id is not None:
        stmt = stmt.where(SupplierIngredientPrice.ingredient_id == ingredient_id)
    if supplier_id is not None:
        stmt = stmt.where(SupplierIngredientPrice.supplier_id == supplier_id)
    if not history:
        stmt = stmt.where(SupplierIngredientPrice.effective_to.is_(None))
    stmt = stmt.order_by(
        SupplierIngredientPrice.effective_from.desc(), SupplierIngredientPrice.id.desc()
    )
    return list(session.scalars(stmt))


def get_price(session: Session, price_id: int) -> SupplierIngredientPrice:
    price = session.get(SupplierIngredientPrice, price_id)
    if price is None:
        raise NotFoundError("Price record not found")
    return price


def create_price(
    session: Session, ingredient_id: int, data: PriceCreate, today: date | None = None
) -> SupplierIngredientPrice:
    """Record a price. If the supplier already has an open price for this ingredient it is closed
    the day before the new one starts, so history is preserved."""
    ingredient: Ingredient = get_ingredient(session, ingredient_id)
    if not ingredient.is_active:
        raise _issue("ingredient_id", "Cannot add prices to an inactive ingredient")
    supplier: Supplier = get_supplier(session, data.supplier_id)
    if not supplier.is_active:
        raise _issue("supplier_id", "Supplier is inactive")
    currency = _currency(session, data.currency_code)
    start = data.effective_from or today or date.today()

    open_row = session.scalar(
        select(SupplierIngredientPrice).where(
            SupplierIngredientPrice.supplier_id == supplier.id,
            SupplierIngredientPrice.ingredient_id == ingredient.id,
            SupplierIngredientPrice.effective_to.is_(None),
        )
    )
    if open_row is not None:
        if start <= open_row.effective_from:
            raise _issue(
                "effective_from",
                f"Must be after the current price's start date ({open_row.effective_from}). "
                "To fix a mistake, edit that price instead.",
            )
        open_row.effective_to = start - timedelta(days=1)
        session.flush()

    row = SupplierIngredientPrice(
        supplier_id=supplier.id,
        ingredient_id=ingredient.id,
        price_per_kg=data.price_per_kg,
        currency_code=currency,
        transport_cost_per_kg=data.transport_cost_per_kg,
        min_order_kg=data.min_order_kg,
        available_quantity_kg=data.available_quantity_kg,
        availability_status=data.availability_status,
        effective_from=start,
        notes=data.notes,
    )
    session.add(row)
    session.flush()
    session.refresh(row)
    return row


def update_price(session: Session, price_id: int, data: PriceUpdate) -> SupplierIngredientPrice:
    row = get_price(session, price_id)
    changes = data.model_dump(exclude_unset=True)
    for required in ("price_per_kg", "transport_cost_per_kg", "availability_status"):
        if required in changes and changes[required] is None:
            raise _issue(required, f"{required} cannot be cleared")
    if "currency_code" in changes:
        changes["currency_code"] = _currency(session, changes["currency_code"])
    for key, value in changes.items():
        setattr(row, key, value)
    session.flush()
    session.refresh(row)
    return row


def delete_price(session: Session, price_id: int) -> None:
    """Delete a price. Deleting the open price reopens the one it had closed, so that removing a
    mistaken entry does not leave the supplier without a current price."""
    row = get_price(session, price_id)
    previous = None
    if row.effective_to is None:
        previous = session.scalar(
            select(SupplierIngredientPrice).where(
                SupplierIngredientPrice.supplier_id == row.supplier_id,
                SupplierIngredientPrice.ingredient_id == row.ingredient_id,
                SupplierIngredientPrice.effective_to == row.effective_from - timedelta(days=1),
            )
        )
    session.delete(row)
    session.flush()  # the deleted row must be gone before another can be open
    if previous is not None:
        previous.effective_to = None
        session.flush()
