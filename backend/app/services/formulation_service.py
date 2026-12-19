"""Saving and retrieving manual formulations (Phase 5D).

The client sends inputs; the server evaluates them and stores what it calculated, so a saved
record keeps the values and prices of the day it was saved.
"""

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, DomainRuleViolation, NotFoundError
from app.db.models import (
    Formulation,
    FormulationIngredient,
    FormulationNutrientResult,
    Nutrient,
)
from app.schemas.common import PageParams
from app.schemas.formulation import (
    FormulationDetail,
    FormulationSave,
    FormulationSummary,
    SavedIngredient,
    SavedNutrient,
)
from app.services import evaluation_service
from app.services.usage import register_ingredient_usage

_LABEL_LENGTH = 200  # the width of formulations.specification_name


def _specification_label(name: str, version: str) -> str:
    """The label saved with a formulation, like "Broiler starter (version 2)". A 150-character
    name and a 40-character version make 201 characters, one more than the column holds, so a
    long name is cut (with an ellipsis) and the version is always kept whole."""
    suffix = f" (version {version})"
    room = _LABEL_LENGTH - len(suffix)
    return f"{name}{suffix}" if len(name) <= room else f"{name[: room - 1]}\u2026{suffix}"


def _uses_of(session: Session, ingredient_id: int) -> int:
    return (
        session.scalar(
            select(func.count())
            .select_from(FormulationIngredient)
            .where(FormulationIngredient.ingredient_id == ingredient_id)
        )
        or 0
    )


register_ingredient_usage("saved formulations", _uses_of)


def _get(session: Session, formulation_id: int) -> Formulation:
    formulation = session.get(Formulation, formulation_id)
    if formulation is None:
        raise NotFoundError("Formulation not found")
    return formulation


def _name_taken() -> ConflictError:
    return ConflictError(
        "A formulation with this name already exists",
        details=[{"field": "name", "issue": "Choose a different name"}],
    )


def _apply(
    session: Session, formulation: Formulation, data: FormulationSave, method: str = "manual"
) -> None:
    name = " ".join(data.name.split())
    clash = select(Formulation.id).where(func.lower(Formulation.name) == func.lower(name))
    if formulation.id is not None:
        clash = clash.where(Formulation.id != formulation.id)
    if session.scalar(clash) is not None:
        raise _name_taken()

    result = evaluation_service.evaluate(session, data)
    status = result.evaluation.status
    if status == "batch_mismatch":
        issue = "Ingredient quantities must add up to the batch size before saving"
        raise DomainRuleViolation(issue, details=[{"field": "batch_kg", "issue": issue}])

    formulation.name = name
    formulation.description = data.description
    formulation.batch_size_kg = data.batch_kg
    formulation.method = method
    formulation.adequacy_status = status
    formulation.currency_code = result.currency
    formulation.price_date = result.price_date
    spec = result.specification
    formulation.specification_id = spec.id if spec else None
    formulation.feeding_stage_id = spec.feeding_stage.id if spec else None
    formulation.specification_name = _specification_label(spec.name, spec.version) if spec else None
    formulation.transport_included = any(i.price.transport_included for i in result.ingredients)
    formulation.total_cost = result.cost.total
    formulation.cost_per_kg = result.cost.per_kg
    formulation.updated_at = datetime.now(UTC)

    # Old rows go first, so the unique pairs are free for the new ones.
    formulation.ingredients.clear()
    formulation.results.clear()
    session.add(formulation)
    try:
        session.flush()
    except IntegrityError as exc:  # a concurrent save took the name
        raise _name_taken() from exc

    for position, line in enumerate(result.ingredients):
        price = line.price
        formulation.ingredients.append(
            FormulationIngredient(
                ingredient_id=line.ingredient_id,
                position=position,
                ingredient_name=line.name,
                quantity_kg=line.quantity_kg,
                inclusion_pct=line.inclusion_pct,
                price_per_kg=price.effective_price_per_kg,
                supplier_id=price.supplier.id if price.supplier else None,
                supplier_name=price.supplier.name if price.supplier else None,
            )
        )
    checks = {c.nutrient_code: c for c in result.evaluation.checks}
    ids = {
        n.code: n.id
        for n in session.scalars(
            select(Nutrient).where(Nutrient.code.in_([n.code for n in result.nutrients]))
        )
    }
    for position, nutrient in enumerate(result.nutrients):
        check = checks.get(nutrient.code)
        untargeted = "missing_data" if nutrient.value is None else "no_requirement"
        formulation.results.append(
            FormulationNutrientResult(
                nutrient_id=ids[nutrient.code],
                position=position,
                calculated_value=nutrient.value,
                requirement_status=check.status if check else untargeted,
                minimum=check.minimum if check else None,
                maximum=check.maximum if check else None,
                missing_ingredients=nutrient.missing_ingredients,
                lowest_verification_status=nutrient.weakest_verification,
            )
        )
    session.flush()


def _summary(f: Formulation) -> FormulationSummary:
    return FormulationSummary(
        id=f.id,
        name=f.name,
        specification_id=f.specification_id,
        specification_name=f.specification_name,
        feeding_stage=f.feeding_stage.name if f.feeding_stage else None,
        batch_size_kg=f.batch_size_kg,
        adequacy_status=f.adequacy_status,  # type: ignore[arg-type]
        currency=f.currency_code,
        total_cost=f.total_cost,
        cost_per_kg=f.cost_per_kg,
        created_at=f.created_at,
        updated_at=f.updated_at,
    )


def _detail(f: Formulation) -> FormulationDetail:
    return FormulationDetail(
        **_summary(f).model_dump(),
        description=f.description,
        method=f.method,  # type: ignore[arg-type]
        price_date=f.price_date,
        transport_included=f.transport_included,
        ingredients=[
            SavedIngredient(
                ingredient_id=i.ingredient_id,
                name=i.ingredient_name,
                quantity_kg=i.quantity_kg,
                inclusion_pct=i.inclusion_pct,
                price_per_kg=i.price_per_kg,
                supplier_id=i.supplier_id,
                supplier_name=i.supplier_name,
            )
            for i in f.ingredients
        ],
        nutrients=[
            SavedNutrient(
                nutrient_code=r.nutrient.code,
                nutrient_name=r.nutrient.name,
                unit=r.nutrient.unit,
                value=r.calculated_value,
                status=r.requirement_status,  # type: ignore[arg-type]
                minimum=r.minimum,
                maximum=r.maximum,
                missing_ingredients=r.missing_ingredients,
                lowest_verification=r.lowest_verification_status,  # type: ignore[arg-type]
            )
            for r in f.results
        ],
    )


def list_formulations(session: Session, params: PageParams) -> tuple[list[FormulationSummary], int]:
    total = session.scalar(select(func.count()).select_from(Formulation)) or 0
    rows = session.scalars(
        select(Formulation)
        .order_by(Formulation.updated_at.desc(), Formulation.id.desc())
        .offset(params.offset)
        .limit(params.page_size)
    )
    return [_summary(f) for f in rows], total


def read_formulation(session: Session, formulation_id: int) -> FormulationDetail:
    return _detail(_get(session, formulation_id))


def create_formulation(
    session: Session, data: FormulationSave, method: str = "manual"
) -> FormulationDetail:
    formulation = Formulation()
    _apply(session, formulation, data, method)
    session.refresh(formulation)
    return _detail(formulation)


def replace_formulation(
    session: Session, formulation_id: int, data: FormulationSave
) -> FormulationDetail:
    formulation = _get(session, formulation_id)
    _apply(session, formulation, data)
    session.refresh(formulation)
    return _detail(formulation)


def delete_formulation(session: Session, formulation_id: int) -> None:
    session.delete(_get(session, formulation_id))
    session.flush()
