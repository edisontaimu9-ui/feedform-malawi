"""Analyses a manual formulation and checks it against caller-supplied targets (Phase 5B).

Read-only. No nutrient requirement is built in: stored specifications arrive in Phase 6.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import DomainRuleViolation
from app.db.models import Nutrient, NutritionalSpecification
from app.domain.formulation import Target, evaluate_formulation
from app.domain.nutrition import CalculationError
from app.schemas.calculation import (
    AnalyseResponse,
    BatchCheckOut,
    EvaluateRequest,
    EvaluateResponse,
    EvaluationOut,
    NutrientCheckOut,
    TargetIn,
)
from app.schemas.specification import SpecificationRef
from app.services import calculation_service, specification_service
from app.services.ingredient_service import CORE_NUTRIENT_CODES

NOTICE = (
    "The result covers only the targets you supplied. 'meets' does not mean the feed is "
    "nutritionally complete or safe to feed, and nutrients without a target were not checked. "
    "Professional review is required before commercial use."
)


def _with_target_nutrients(session: Session, request: EvaluateRequest) -> list[str]:
    """The requested (or core) nutrients, plus any that only appear in the targets."""
    known = {
        n.code: n
        for n in session.scalars(select(Nutrient).where(Nutrient.code.in_(list(request.targets))))
    }
    issues: list[dict[str, str]] = []
    for code, target in request.targets.items():
        nutrient = known.get(code)
        if nutrient is None:
            issues.append({"field": f"targets.{code}", "issue": "Unknown nutrient"})
            continue
        if nutrient.unit == "pct" and any(
            limit is not None and limit > 100 for limit in (target.minimum, target.maximum)
        ):
            issues.append({"field": f"targets.{code}", "issue": "A percentage cannot exceed 100"})
    if issues:
        raise DomainRuleViolation("Invalid formulation targets", details=issues)
    base = (
        request.nutrient_codes if request.nutrient_codes is not None else list(CORE_NUTRIENT_CODES)
    )
    return list(dict.fromkeys([*base, *request.targets]))


def _with_specification(
    session: Session, request: EvaluateRequest
) -> tuple[EvaluateRequest, SpecificationRef | None, list[str]]:
    """Fold the chosen specification's limits into the request's targets."""
    if request.specification_id is None:
        return request, None, []
    spec = session.get(NutritionalSpecification, request.specification_id)
    if spec is None:
        raise DomainRuleViolation(
            "Specification not found",
            details=[{"field": "specification_id", "issue": "Specification not found"}],
        )
    if spec.status == "archived":
        raise DomainRuleViolation(
            "Specification is archived",
            details=[
                {"field": "specification_id", "issue": "An archived specification cannot be used"}
            ],
        )
    limits, target_only = specification_service.limits_of(spec)
    targets = {code: TargetIn(minimum=low, maximum=high) for code, (low, high) in limits.items()}
    targets.update(request.targets)
    warnings = []
    if spec.status == "draft":
        warnings.append("The specification is a draft and has not been approved.")
    if spec.data_source.source_type == "user_estimate":
        warnings.append("The specification comes from a user estimate, not a published reference.")
    if target_only:
        warnings.append(
            "Only a target value is stored, so no limit was checked for: "
            + ", ".join(target_only)
            + "."
        )
    merged = request.model_copy(update={"targets": targets})
    return merged, specification_service.reference(spec), warnings


def evaluate(session: Session, request: EvaluateRequest) -> EvaluateResponse:
    request, specification, spec_warnings = _with_specification(session, request)
    codes = _with_target_nutrients(session, request)
    analysis, response = calculation_service.run_analysis(
        session, request.model_copy(update={"nutrient_codes": codes})
    )
    targets = {code: Target(t.minimum, t.maximum) for code, t in request.targets.items()}
    try:
        result = evaluate_formulation(analysis, request.batch_kg, targets)
    except CalculationError as exc:
        raise DomainRuleViolation(str(exc), details=exc.issues) from exc

    # response.nutrients is already in the application's nutrient order.
    checks = [
        NutrientCheckOut(
            nutrient_code=n.code,
            nutrient_name=n.name,
            unit=n.unit,
            status=check.status,
            value=check.value,
            minimum=check.minimum,
            maximum=check.maximum,
            gap=check.gap,
        )
        for n in response.nutrients
        if (check := result.nutrients.get(n.code)) is not None
    ]
    base = {name: getattr(response, name) for name in AnalyseResponse.model_fields}
    return EvaluateResponse(
        **{**base, "notice": NOTICE, "warnings": [*response.warnings, *spec_warnings]},
        specification=specification,
        evaluation=EvaluationOut(
            status=result.status,
            batch=BatchCheckOut(
                batch_kg=result.batch.batch_kg,
                total_kg=result.batch.total_kg,
                difference_kg=result.batch.difference_kg,
                balanced=result.batch.balanced,
            ),
            checks=checks,
        ),
    )
