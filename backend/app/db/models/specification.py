"""Nutritional specifications (Phase 6): what a feed is meant to contain, and where that comes from.

No requirement value is ever seeded or defaulted. A nutrient with no requirement row has no
requirement.
"""

from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.db.models.provenance import DataSource
from app.db.models.reference import FeedingStage, Nutrient

SPEC_STATUSES = ("draft", "approved", "archived")


def _in_list(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class NutritionalSpecification(TimestampMixin, Base):
    __tablename__ = "nutritional_specifications"
    __table_args__ = (
        CheckConstraint(_in_list("status", SPEC_STATUSES), name="status_valid"),
        CheckConstraint(
            "publication_year IS NULL OR publication_year BETWEEN 1900 AND 2100",
            name="year_plausible",
        ),
        Index("uq_specifications_name_version", func.lower(text("name")), "version", unique=True),
        Index("ix_specifications_feeding_stage_id", "feeding_stage_id"),
        Index("ix_specifications_data_source_id", "data_source_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    version: Mapped[str] = mapped_column(String(40))
    feeding_stage_id: Mapped[int] = mapped_column(
        ForeignKey("feeding_stages.id", ondelete="RESTRICT")
    )
    breed_or_strain: Mapped[str | None] = mapped_column(String(150), nullable=True)
    data_source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id", ondelete="RESTRICT"))
    publication_year: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    # True once anything was changed after the specification was approved.
    is_user_edited: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    feeding_stage: Mapped[FeedingStage] = relationship(lazy="joined")
    data_source: Mapped[DataSource] = relationship(lazy="joined")
    requirements: Mapped[list["SpecificationRequirement"]] = relationship(
        cascade="all, delete-orphan", back_populates="specification"
    )


class SpecificationRequirement(Base):
    __tablename__ = "specification_requirements"
    __table_args__ = (
        UniqueConstraint(
            "specification_id", "nutrient_id", name="uq_specification_requirements_pair"
        ),
        CheckConstraint(
            "min_value IS NOT NULL OR target_value IS NOT NULL OR max_value IS NOT NULL",
            name="has_a_value",
        ),
        CheckConstraint(
            "(min_value IS NULL OR min_value >= 0) AND (target_value IS NULL OR target_value >= 0)"
            " AND (max_value IS NULL OR max_value >= 0)",
            name="non_negative",
        ),
        CheckConstraint(
            "(min_value IS NULL OR target_value IS NULL OR min_value <= target_value)"
            " AND (target_value IS NULL OR max_value IS NULL OR target_value <= max_value)"
            " AND (min_value IS NULL OR max_value IS NULL OR min_value <= max_value)",
            name="ordered",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    specification_id: Mapped[int] = mapped_column(
        ForeignKey("nutritional_specifications.id", ondelete="CASCADE")
    )
    nutrient_id: Mapped[int] = mapped_column(ForeignKey("nutrients.id", ondelete="RESTRICT"))
    min_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    target_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    max_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 4), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    specification: Mapped[NutritionalSpecification] = relationship(back_populates="requirements")
    nutrient: Mapped[Nutrient] = relationship(lazy="joined")
