"""Reference and structural tables (no nutritional values live here)."""

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin

NUTRIENT_UNITS = ("pct", "kcal_per_kg", "mj_per_kg", "mg_per_kg", "iu_per_kg")
NUTRIENT_BASES = (
    "not_applicable",
    "total",
    "digestible_true_ileal",
    "digestible_standardised_ileal",
    "digestible_apparent_ileal",
    "available",
)
NUTRIENT_GROUPS = ("energy", "proximate", "mineral", "amino_acid", "vitamin", "other")


def _in_list(column: str, values: tuple[str, ...]) -> str:
    quoted = ", ".join(f"'{v}'" for v in values)
    return f"{column} IN ({quoted})"


class Species(TimestampMixin, Base):
    __tablename__ = "species"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(100))


class ProductionCategory(TimestampMixin, Base):
    __tablename__ = "production_categories"
    __table_args__ = (
        UniqueConstraint("species_id", "code", name="uq_production_categories_species_id_code"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    species_id: Mapped[int] = mapped_column(ForeignKey("species.id", ondelete="RESTRICT"))
    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(100))


class FeedingStage(TimestampMixin, Base):
    __tablename__ = "feeding_stages"
    __table_args__ = (
        UniqueConstraint(
            "production_category_id", "code", name="uq_feeding_stages_production_category_id_code"
        ),
        CheckConstraint(
            "typical_start_day IS NULL OR typical_start_day >= 0", name="start_day_non_negative"
        ),
        CheckConstraint(
            "typical_start_day IS NULL OR typical_end_day IS NULL "
            "OR typical_start_day <= typical_end_day",
            name="day_range_ordered",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    production_category_id: Mapped[int] = mapped_column(
        ForeignKey("production_categories.id", ondelete="RESTRICT")
    )
    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(100))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    # Only to be filled from a cited source; never defaulted.
    typical_start_day: Mapped[int | None] = mapped_column(Integer, nullable=True)
    typical_end_day: Mapped[int | None] = mapped_column(Integer, nullable=True)


class Currency(TimestampMixin, Base):
    __tablename__ = "currencies"

    code: Mapped[str] = mapped_column(String(3), primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    symbol: Mapped[str] = mapped_column(String(10))
    minor_units: Mapped[int] = mapped_column(SmallInteger)


class IngredientCategory(TimestampMixin, Base):
    __tablename__ = "ingredient_categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class Nutrient(TimestampMixin, Base):
    """A nutrient *definition*. Total and digestible forms are separate rows by design."""

    __tablename__ = "nutrients"
    __table_args__ = (
        CheckConstraint(_in_list("unit", NUTRIENT_UNITS), name="unit_valid"),
        CheckConstraint(_in_list("basis", NUTRIENT_BASES), name="basis_valid"),
        CheckConstraint(_in_list("nutrient_group", NUTRIENT_GROUPS), name="group_valid"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    unit: Mapped[str] = mapped_column(String(20))
    basis: Mapped[str] = mapped_column(String(40))
    nutrient_group: Mapped[str] = mapped_column(String(20))
    display_order: Mapped[int] = mapped_column(Integer, default=0)
    species_specific: Mapped[bool] = mapped_column(Boolean, default=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)


class AppSetting(TimestampMixin, Base):
    """Single-user application settings (key/value, typed by the service layer).

    Authentication is deferred to Phase 10; a nullable user_id column will be added then.
    """

    __tablename__ = "app_settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(80), unique=True)
    value: Mapped[str] = mapped_column(Text)
