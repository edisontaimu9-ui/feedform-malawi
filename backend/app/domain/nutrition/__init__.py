"""Deterministic nutritional calculations (Phase 3). No database or web dependencies."""

from app.domain.nutrition.engine import (
    analyse_formulation,
    calculate_cost,
    calculate_nutrient,
    to_decimal,
)
from app.domain.nutrition.models import (
    CalculationError,
    Contribution,
    CostResult,
    FormulationAnalysis,
    IngredientInput,
    IngredientShare,
    NutrientResult,
    VerificationStatus,
)
from app.domain.nutrition.units import (
    KCAL_TO_MJ,
    kcal_per_kg_to_mj_per_kg,
    mj_per_kg_to_kcal_per_kg,
    round_for_display,
    round_half_up,
)

__all__ = [
    "KCAL_TO_MJ",
    "CalculationError",
    "Contribution",
    "CostResult",
    "FormulationAnalysis",
    "IngredientInput",
    "IngredientShare",
    "NutrientResult",
    "VerificationStatus",
    "analyse_formulation",
    "calculate_cost",
    "calculate_nutrient",
    "kcal_per_kg_to_mj_per_kg",
    "mj_per_kg_to_kcal_per_kg",
    "round_for_display",
    "round_half_up",
    "to_decimal",
]
