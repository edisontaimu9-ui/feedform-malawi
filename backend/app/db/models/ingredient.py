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

AVAILABILITY = ("available", "limited", "unavailable")
VERIFICATION_STATUSES = ("verified", "unverified", "estimated")


def _in_list(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Ingredient(TimestampMixin, Base):
    __tablename__ = "ingredients"
    __table_args__ = (
        CheckConstraint(_in_list("availability_status", AVAILABILITY), name="availability_valid"),
        CheckConstraint(
            "default_min_inclusion_pct IS NULL OR default_min_inclusion_pct BETWEEN 0 AND 100",
            name="min_inclusion_range",
        ),
        CheckConstraint(
            "default_max_inclusion_pct IS NULL OR default_max_inclusion_pct BETWEEN 0 AND 100",
            name="max_inclusion_range",
        ),
        CheckConstraint(
            "default_min_inclusion_pct IS NULL OR default_max_inclusion_pct IS NULL "
            "OR default_min_inclusion_pct <= default_max_inclusion_pct",
            name="inclusion_ordered",
        ),
        Index(
            "uq_ingredients_active_name",
            func.lower(text("name")),
            unique=True,
            postgresql_where=text("is_active"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    category_id: Mapped[int] = mapped_column(
        ForeignKey("ingredient_categories.id", ondelete="RESTRICT")
    )
    name: Mapped[str] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    availability_status: Mapped[str] = mapped_column(String(20), default="available")
    # NULL means "no limit has been recorded", never "unlimited by assumption".
    default_min_inclusion_pct: Mapped[Decimal | None] = mapped_column(Numeric(6, 3), nullable=True)
    default_max_inclusion_pct: Mapped[Decimal | None] = mapped_column(Numeric(6, 3), nullable=True)
    max_inclusion_rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    quality_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))

    category = relationship("IngredientCategory", lazy="joined")
    nutrient_values = relationship(
        "IngredientNutrientValue", back_populates="ingredient", cascade="all, delete-orphan"
    )
    prices = relationship(
        "SupplierIngredientPrice", back_populates="ingredient", cascade="all, delete-orphan"
    )


class IngredientNutrientValue(TimestampMixin, Base):
    """One sourced value of one nutrient for one ingredient (as-fed basis)."""

    __tablename__ = "ingredient_nutrient_values"
    __table_args__ = (
        CheckConstraint("value >= 0", name="value_non_negative"),
        CheckConstraint(
            _in_list("verification_status", VERIFICATION_STATUSES), name="status_valid"
        ),
        # Exactly one value per (ingredient, nutrient, species-scope) is used in calculations.
        Index(
            "uq_ingredient_nutrient_values_selected_any_species",
            "ingredient_id",
            "nutrient_id",
            unique=True,
            postgresql_where=text("is_selected AND species_id IS NULL"),
        ),
        Index(
            "uq_ingredient_nutrient_values_selected_species",
            "ingredient_id",
            "nutrient_id",
            "species_id",
            unique=True,
            postgresql_where=text("is_selected AND species_id IS NOT NULL"),
        ),
        # One value per source for a given nutrient and species scope.
        Index(
            "uq_ingredient_nutrient_values_source_any_species",
            "ingredient_id",
            "nutrient_id",
            "data_source_id",
            unique=True,
            postgresql_where=text("species_id IS NULL"),
        ),
        Index(
            "uq_ingredient_nutrient_values_source_species",
            "ingredient_id",
            "nutrient_id",
            "species_id",
            "data_source_id",
            unique=True,
            postgresql_where=text("species_id IS NOT NULL"),
        ),
        Index("ix_ingredient_nutrient_values_ingredient_nutrient", "ingredient_id", "nutrient_id"),
        Index("ix_ingredient_nutrient_values_data_source_id", "data_source_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    ingredient_id: Mapped[int] = mapped_column(ForeignKey("ingredients.id", ondelete="CASCADE"))
    nutrient_id: Mapped[int] = mapped_column(ForeignKey("nutrients.id", ondelete="RESTRICT"))
    species_id: Mapped[int | None] = mapped_column(
        ForeignKey("species.id", ondelete="RESTRICT"), nullable=True
    )
    value: Mapped[Decimal] = mapped_column(Numeric(12, 4))
    data_source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id", ondelete="RESTRICT"))
    verification_status: Mapped[str] = mapped_column(String(20))
    analysis_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_selected: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    ingredient = relationship("Ingredient", back_populates="nutrient_values")
    nutrient = relationship("Nutrient", lazy="joined")
    data_source = relationship("DataSource", lazy="joined")
