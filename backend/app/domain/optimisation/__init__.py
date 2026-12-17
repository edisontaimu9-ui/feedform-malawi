"""Least-cost optimisation by linear programming (Phase 7). No database or web dependencies."""

from app.domain.optimisation.diagnosis import (
    InfeasibilityDiagnosis,
    LimitRef,
    LimitRelaxation,
    NutrientReach,
)
from app.domain.optimisation.engine import (
    GRAM,
    VERIFY_TOLERANCE,
    IngredientLimit,
    MissingData,
    NutrientMargin,
    OptimisationResult,
    OptimisedIngredient,
    OptimiserIngredient,
    optimise_least_cost,
)

__all__ = [
    "GRAM",
    "VERIFY_TOLERANCE",
    "InfeasibilityDiagnosis",
    "IngredientLimit",
    "LimitRef",
    "LimitRelaxation",
    "MissingData",
    "NutrientMargin",
    "NutrientReach",
    "OptimisationResult",
    "OptimisedIngredient",
    "OptimiserIngredient",
    "optimise_least_cost",
]
