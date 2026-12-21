"""Saved formulations (Phase 5D). Calculated figures are snapshots taken at save time."""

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
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.db.models.ingredient import VERIFICATION_STATUSES, _in_list
from app.db.models.reference import FeedingStage

METHODS = ("manual", "pearson", "optimised")
ADEQUACY = ("meets", "fails", "incomplete_data", "not_assessed")
REQUIREMENT = ("meets", "below_min", "above_max", "no_requirement", "missing_data")


class Formulation(TimestampMixin, Base):
    __tablename__ = "formulations"
    __table_args__ = (
        CheckConstraint("batch_size_kg > 0", name="batch_positive"),
        CheckConstraint(_in_list("method", METHODS), name="method_valid"),
        CheckConstraint(_in_list("adequacy_status", ADEQUACY), name="adequacy_valid"),
        Index("uq_formulations_name", func.lower(text("name")), unique=True),
        Index("ix_formulations_specification_id", "specification_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    batch_size_kg: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    method: Mapped[str] = mapped_column(String(20))
    adequacy_status: Mapped[str] = mapped_column(String(20))
    currency_code: Mapped[str] = mapped_column(ForeignKey("currencies.code", ondelete="RESTRICT"))
    price_date: Mapped[date] = mapped_column(Date)
    transport_included: Mapped[bool] = mapped_column(Boolean)
    # Phase 6: the specification the targets came from, if one was chosen. The name is a
    # snapshot, so the record still reads correctly if the specification is later renamed.
    feeding_stage_id: Mapped[int | None] = mapped_column(
        ForeignKey("feeding_stages.id", ondelete="RESTRICT"), nullable=True
    )
    specification_id: Mapped[int | None] = mapped_column(
        ForeignKey("nutritional_specifications.id", ondelete="RESTRICT"), nullable=True
    )
    specification_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # NULL when any ingredient had no price.
    total_cost: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
    cost_per_kg: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)

    feeding_stage: Mapped[FeedingStage | None] = relationship(lazy="joined")
    ingredients: Mapped[list["FormulationIngredient"]] = relationship(
        cascade="all, delete-orphan", order_by="FormulationIngredient.position"
    )
    results: Mapped[list["FormulationNutrientResult"]] = relationship(
        cascade="all, delete-orphan", order_by="FormulationNutrientResult.position"
    )


class FormulationIngredient(Base):
    __tablename__ = "formulation_ingredients"
    __table_args__ = (
        CheckConstraint("quantity_kg >= 0", name="quantity_non_negative"),
        UniqueConstraint("formulation_id", "ingredient_id", name="uq_formulation_ingredients_pair"),
        Index("ix_formulation_ingredients_ingredient_id", "ingredient_id"),
        Index("ix_formulation_ingredients_supplier_id", "supplier_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    formulation_id: Mapped[int] = mapped_column(ForeignKey("formulations.id", ondelete="CASCADE"))
    ingredient_id: Mapped[int] = mapped_column(ForeignKey("ingredients.id", ondelete="RESTRICT"))
    position: Mapped[int] = mapped_column()
    ingredient_name: Mapped[str] = mapped_column(String(150))
    quantity_kg: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    inclusion_pct: Mapped[Decimal] = mapped_column(Numeric)
    price_per_kg: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
    supplier_id: Mapped[int | None] = mapped_column(
        ForeignKey("suppliers.id", ondelete="SET NULL"), nullable=True
    )
    supplier_name: Mapped[str | None] = mapped_column(String(150), nullable=True)


class FormulationNutrientResult(Base):
    __tablename__ = "formulation_nutrient_results"
    __table_args__ = (
        CheckConstraint(_in_list("requirement_status", REQUIREMENT), name="status_valid"),
        CheckConstraint(
            "lowest_verification_status IS NULL OR "
            + _in_list("lowest_verification_status", VERIFICATION_STATUSES),
            name="verification_valid",
        ),
        UniqueConstraint("formulation_id", "nutrient_id", name="uq_formulation_results_pair"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    formulation_id: Mapped[int] = mapped_column(ForeignKey("formulations.id", ondelete="CASCADE"))
    nutrient_id: Mapped[int] = mapped_column(ForeignKey("nutrients.id", ondelete="RESTRICT"))
    position: Mapped[int] = mapped_column()
    calculated_value: Mapped[Decimal | None] = mapped_column(Numeric, nullable=True)
    requirement_status: Mapped[str] = mapped_column(String(20))
    minimum: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    maximum: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    missing_ingredients: Mapped[list[str]] = mapped_column(JSONB)
    lowest_verification_status: Mapped[str | None] = mapped_column(String(20), nullable=True)

    nutrient = relationship("Nutrient", lazy="joined")
