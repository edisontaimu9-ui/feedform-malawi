"""Optimisation runs (Phase 7E): an immutable record of what was asked and what came back."""

from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Numeric, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models.ingredient import _in_list

RUN_STATUSES = (
    "optimal",
    "infeasible",
    "unbounded",
    "missing_data",
    "solver_error",
    "rounding_failed",
)


class OptimisationRun(Base):
    __tablename__ = "optimisation_runs"
    __table_args__ = (
        CheckConstraint(_in_list("status", RUN_STATUSES), name="status_valid"),
        Index("ix_optimisation_runs_formulation_id", "formulation_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[str] = mapped_column(String(20))
    batch_size_kg: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    currency_code: Mapped[str] = mapped_column(ForeignKey("currencies.code", ondelete="RESTRICT"))
    formulation_id: Mapped[int | None] = mapped_column(
        ForeignKey("formulations.id", ondelete="SET NULL"), nullable=True
    )
    solver: Mapped[str] = mapped_column(String(60))
    input_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)
    result_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
