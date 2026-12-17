"""Compare saved formulations (Phase 8C). Read-only: it uses the figures saved with each one."""

from decimal import Decimal

from sqlalchemy.orm import Session

from app.domain.comparison import Candidate, compare_formulations
from app.schemas.comparison import (
    ComparedFormulation,
    CompareIssue,
    FormulationComparison,
    IngredientComparison,
    IngredientEntry,
    NutrientComparison,
    NutrientEntry,
)
from app.schemas.formulation import FormulationDetail
from app.services import formulation_service

NOTICE = (
    "This compares saved figures only. Cost is compared only between formulations that meet the "
    "constraints they were checked against, and 'meets' covers only those constraints. It does "
    "not mean a feed is nutritionally complete or safe to feed. Professional review is required "
    "before commercial use."
)


def compare(session: Session, formulation_ids: list[int]) -> FormulationComparison:
    details: dict[int, FormulationDetail] = {
        i: formulation_service.read_formulation(session, i) for i in formulation_ids
    }
    candidates = [
        Candidate(
            id=d.id,
            name=d.name,
            adequacy_status=d.adequacy_status,
            currency_code=d.currency,
            cost_per_kg=None if d.cost_per_kg is None else Decimal(d.cost_per_kg),
            batch_kg=Decimal(d.batch_size_kg),
            price_date=d.price_date,
            transport_included=d.transport_included,
            specification_id=d.specification_id,
            specification_name=d.specification_name,
            feeding_stage=d.feeding_stage,
        )
        for d in details.values()
    ]
    result = compare_formulations(candidates)
    order = [r.candidate.id for r in result.rows]

    formulations = [
        ComparedFormulation(
            id=r.candidate.id,
            name=r.candidate.name,
            method=details[r.candidate.id].method,
            adequacy_status=details[r.candidate.id].adequacy_status,
            specification_name=r.candidate.specification_name,
            feeding_stage=r.candidate.feeding_stage,
            batch_size_kg=r.candidate.batch_kg,
            currency=r.candidate.currency_code,
            price_date=r.candidate.price_date,
            transport_included=r.candidate.transport_included,
            total_cost=details[r.candidate.id].total_cost,
            cost_per_kg=r.candidate.cost_per_kg,
            cost_per_50kg=r.cost_per_50kg,
            cost_per_100kg=r.cost_per_100kg,
            rank=r.rank,
            difference_per_kg=r.difference_per_kg,
            difference_pct=r.difference_pct,
            issues=[CompareIssue(code=i.code, message=i.message) for i in r.issues],
        )
        for r in result.rows
    ]

    ingredient_names: dict[int, str] = {}
    nutrient_info: dict[str, tuple[str, str]] = {}
    for i in order:
        for line in details[i].ingredients:
            ingredient_names.setdefault(line.ingredient_id, line.name)
        for n in details[i].nutrients:
            nutrient_info.setdefault(n.nutrient_code, (n.nutrient_name, n.unit))

    ingredients = []
    for ing_id, name in ingredient_names.items():
        entries: list[IngredientEntry | None] = []
        for i in order:
            found = next((x for x in details[i].ingredients if x.ingredient_id == ing_id), None)
            entries.append(
                None
                if found is None
                else IngredientEntry(
                    quantity_kg=found.quantity_kg,
                    inclusion_pct=found.inclusion_pct,
                    price_per_kg=found.price_per_kg,
                    supplier_name=found.supplier_name,
                )
            )
        ingredients.append(IngredientComparison(ingredient_id=ing_id, name=name, entries=entries))

    nutrients = []
    for code, (name, unit) in nutrient_info.items():
        n_entries: list[NutrientEntry | None] = []
        for i in order:
            hit = next((x for x in details[i].nutrients if x.nutrient_code == code), None)
            n_entries.append(
                None
                if hit is None
                else NutrientEntry(
                    value=hit.value, status=hit.status, minimum=hit.minimum, maximum=hit.maximum
                )
            )
        nutrients.append(
            NutrientComparison(nutrient_code=code, nutrient_name=name, unit=unit, entries=n_entries)
        )

    return FormulationComparison(
        formulations=formulations,
        cheapest_formulation_id=result.cheapest_id,
        ingredients=ingredients,
        nutrients=nutrients,
        notes=result.notes,
        notice=NOTICE,
    )
