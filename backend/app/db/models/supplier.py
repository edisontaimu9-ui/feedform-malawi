from datetime import date
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.db.models.ingredient import AVAILABILITY, _in_list


class Supplier(TimestampMixin, Base):
    __tablename__ = "suppliers"
    __table_args__ = (
        Index(
            "uq_suppliers_active_name",
            func.lower(text("name")),
            unique=True,
            postgresql_where=text("is_active"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    contact_person: Mapped[str | None] = mapped_column(String(150), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    email: Mapped[str | None] = mapped_column(String(200), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    district: Mapped[str | None] = mapped_column(String(100), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))


class SupplierIngredientPrice(TimestampMixin, Base):
    """Price history: a price change closes the open row and inserts a new one."""

    __tablename__ = "supplier_ingredient_prices"
    __table_args__ = (
        CheckConstraint("price_per_kg > 0", name="price_positive"),
        CheckConstraint("transport_cost_per_kg >= 0", name="transport_non_negative"),
        CheckConstraint("min_order_kg IS NULL OR min_order_kg >= 0", name="min_order_non_negative"),
        CheckConstraint(
            "available_quantity_kg IS NULL OR available_quantity_kg >= 0",
            name="available_non_negative",
        ),
        CheckConstraint(
            "effective_to IS NULL OR effective_to >= effective_from", name="dates_ordered"
        ),
        CheckConstraint(_in_list("availability_status", AVAILABILITY), name="availability_valid"),
        Index(
            "uq_supplier_ingredient_prices_open",
            "supplier_id",
            "ingredient_id",
            unique=True,
            postgresql_where=text("effective_to IS NULL"),
        ),
        Index(
            "ix_supplier_ingredient_prices_ingredient_effective_to", "ingredient_id", "effective_to"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id", ondelete="RESTRICT"))
    ingredient_id: Mapped[int] = mapped_column(ForeignKey("ingredients.id", ondelete="CASCADE"))
    price_per_kg: Mapped[Decimal] = mapped_column(Numeric(14, 4))
    currency_code: Mapped[str] = mapped_column(ForeignKey("currencies.code", ondelete="RESTRICT"))
    transport_cost_per_kg: Mapped[Decimal] = mapped_column(
        Numeric(14, 4), default=Decimal("0"), server_default=text("0")
    )
    min_order_kg: Mapped[Decimal | None] = mapped_column(Numeric(14, 3), nullable=True)
    available_quantity_kg: Mapped[Decimal | None] = mapped_column(Numeric(14, 3), nullable=True)
    availability_status: Mapped[str] = mapped_column(String(20), default="available")
    effective_from: Mapped[date] = mapped_column(Date)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    supplier = relationship("Supplier", lazy="joined")
    ingredient = relationship("Ingredient", back_populates="prices")
