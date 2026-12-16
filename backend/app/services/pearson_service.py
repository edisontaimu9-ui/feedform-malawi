"""Pearson Square for stored or typed-in concentrations (Phase 4B). Read-only."""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import DomainRuleViolation
from app.db.models import Ingredient, Nutrient, Species
from app.domain.nutrition import CalculationError, VerificationStatus
from app.domain.pearson import PearsonShare, pearson_square
from app.schemas.calculation import (
    PearsonInput,
    PearsonRequest,
    PearsonResponse,
    PearsonShareOut,
)
from app.services.calculation_service import _load_selected_values

NOTICE = (
    "A Pearson Square balances one nutrient only. It says nothing about energy, amino acids, "
    "minerals or inclusion limits. Professional review is required before commercial use."
)

Side = tuple[str, Decimal, VerificationStatus | None]


def analyse(session: Session, request: PearsonRequest) -> PearsonResponse:
    nutrient = session.scalar(select(Nutrient).where(Nutrient.code == request.nutrient_code))
    species = session.scalar(select(Species).where(Species.code == request.species_code))
    issues: list[dict[str, str]] = []
    if nutrient is None:
        issues.append({"field": "nutrient_code", "issue": "Unknown nutrient"})
    if species is None:
        issues.append({"field": "species_code", "issue": "Unknown species"})
    if nutrient is None or species is None:
        raise DomainRuleViolation("Invalid Pearson Square request", details=issues)
    if request.a.ingredient_id is not None and request.a.ingredient_id == request.b.ingredient_id:
        issues.append({"field": "b.ingredient_id", "issue": "Choose two different ingredients"})

    def load(field: str, side: PearsonInput) -> Side | None:
        if side.value is not None:
            if nutrient.unit == "pct" and side.value > 100:
                issues.append(
                    {"field": f"{field}.value", "issue": "A percentage cannot exceed 100"}
                )
            return side.name or f"Ingredient {field.upper()}", side.value, None
        ingredient = session.get(Ingredient, side.ingredient_id)
        problem = None
        if ingredient is None:
            problem = "Ingredient not found"
        elif not ingredient.is_active:
            problem = f"'{ingredient.name}' is inactive and cannot be used"
        else:
            values = _load_selected_values(session, [ingredient.id], [nutrient], species.id)
            row = values.get((ingredient.id, nutrient.id))
            if row is None:
                problem = f"'{ingredient.name}' has no selected value for {nutrient.name}"
            else:
                status: VerificationStatus = row.verification_status  # type: ignore[assignment]
                return ingredient.name, Decimal(row.value), status
        issues.append({"field": f"{field}.ingredient_id", "issue": problem})
        return None

    a = load("a", request.a)
    b = load("b", request.b)
    if a is None or b is None or issues:
        raise DomainRuleViolation("Invalid Pearson Square request", details=issues)

    try:
        result = pearson_square(a[1], b[1], request.target, request.batch_kg)
    except CalculationError as exc:
        raise DomainRuleViolation(str(exc), details=exc.issues) from exc

    def out(side: PearsonInput, loaded: Side, share: PearsonShare) -> PearsonShareOut:
        return PearsonShareOut(
            ingredient_id=side.ingredient_id,
            name=loaded[0],
            source="entered" if side.ingredient_id is None else "stored",
            verification=loaded[2],
            concentration=share.concentration,
            parts=share.parts,
            inclusion_pct=share.pct,
            quantity_kg=share.quantity_kg,
        )

    return PearsonResponse(
        nutrient_code=nutrient.code,
        nutrient_name=nutrient.name,
        unit=nutrient.unit,
        basis=nutrient.basis,
        target=result.target,
        batch_kg=result.batch_kg,
        total_parts=result.total_parts,
        a=out(request.a, a, result.a),
        b=out(request.b, b, result.b),
        notice=NOTICE,
    )
