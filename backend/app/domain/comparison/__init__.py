"""Formulation comparison (Phase 8C). No database or web dependencies."""

from app.domain.comparison.engine import (
    Candidate,
    Compared,
    Comparison,
    Issue,
    compare_formulations,
)

__all__ = ["Candidate", "Compared", "Comparison", "Issue", "compare_formulations"]
