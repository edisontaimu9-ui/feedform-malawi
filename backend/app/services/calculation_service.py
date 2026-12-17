"""Nutritional analysis of a batch of stored ingredients (Phase 3B).

Loads each ingredient's *selected* nutrient values and a resolved supplier price, hands plain
numbers to the pure engine in `app.domain.nutrition`, and shapes the result for the API.
This module never writes to the database, never assumes a missing value is zero and never
invents a price.
"""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.errors import DomainRuleViolation
from app.db.models import (
    Currency,
    Ingredient,
    IngredientNutrientValue,
    Nutrient,
    Species,
    Supplier,
)
from app.domain.nutrition import (
    CalculationError,
    FormulationAnalysis,
    IngredientInput,
    NutrientResult,
    VerificationStatus,
    analyse_formulation,
    round_half_up,
)
from app.domain.nutrition.models import VERIFICATION_ORDER
from app.schemas.calculation import (
    AnalyseRequest,
    AnalyseResponse,
    ContributionOut,
    CostOut,
    DataQuality,
    IngredientLine,
    MissingData,
    MissingNutrient,
    NutrientAnalysis,
    PriceUsed,
    SupplierRef,
)
from app.services import settings_service
from app.services.ingredient_service import CORE_NUTRIENT_CODES
from app.services.price_resolution_service import ResolvedPrice, resolve_prices

NOTICE = (
    "These are calculated nutrient levels, not an assessment of nutritional adequacy. "
    "Values come from the data selected for each ingredient; check the data quality and any "
    "missing data. A mathematically feasible formulation is not automatically safe or suitable "
    "for feeding, and professional review is required before commercial use."
)


def _issue(field: str, message: str) -> DomainRuleViolation:
    return DomainRuleViolation(message, details=[{"field": field, "issue": message}])


def _load_ingredients(session: Session, request: AnalyseRequest) -> list[Ingredient]:
    """Ingredients in request order. Every problem is reported together."""
    issues: list[dict[str, str]] = []
    seen: set[int] = set()
    for i, line in enumerate(request.ingredients):
        if line.ingredient_id in seen:
            issues.append(
                {
                    "field": f"ingredients[{i}].ingredient_id",
                    "issue": f"Ingredient {line.ingredient_id} is listed more than once",
                }
            )
        seen.add(line.ingredient_id)
    found = {
        ing.id: ing for ing in session.scalars(select(Ingredient).where(Ingredient.id.in_(seen)))
    }
    result: list[Ingredient] = []
    for i, line in enumerate(request.ingredients):
        ingredient = found.get(line.ingredient_id)
        if ingredient is None:
            issues.append(
                {"field": f"ingredients[{i}].ingredient_id", "issue": "Ingredient not found"}
            )
        elif not ingredient.is_active:
            issues.append(
                {
                    "field": f"ingredients[{i}].ingredient_id",
                    "issue": f"'{ingredient.name}' is inactive and cannot be used",
                }
            )
        else:
            result.append(ingredient)
    suppliers = {line.supplier_id for line in request.ingredients if line.supplier_id is not None}
    known = {s.id: s for s in session.scalars(select(Supplier).where(Supplier.id.in_(suppliers)))}
    for i, line in enumerate(request.ingredients):
        if line.supplier_id is None:
            continue
        supplier = known.get(line.supplier_id)
        if supplier is None:
            issues.append({"field": f"ingredients[{i}].supplier_id", "issue": "Supplier not found"})
        elif not supplier.is_active:
            issues.append(
                {
                    "field": f"ingredients[{i}].supplier_id",
                    "issue": f"Supplier '{supplier.name}' is inactive",
                }
            )
    if issues:
        raise DomainRuleViolation("Invalid formulation", details=issues)
    return result


def _load_nutrients(session: Session, codes: list[str] | None) -> list[Nutrient]:
    wanted = list(dict.fromkeys(codes if codes is not None else CORE_NUTRIENT_CODES))
    rows = list(session.scalars(select(Nutrient).where(Nutrient.code.in_(wanted))))
    unknown = [c for c in wanted if c not in {n.code for n in rows}]
    if unknown:
        raise DomainRuleViolation(
            "Unknown nutrient code",
            details=[
                {"field": "nutrient_codes", "issue": f"Unknown nutrient '{code}'"}
                for code in unknown
            ],
        )
    return sorted(rows, key=lambda n: (n.display_order, n.id))


def _load_selected_values(
    session: Session,
    ingredient_ids: list[int],
    nutrients: list[Nutrient],
    species_id: int,
) -> dict[tuple[int, int], IngredientNutrientValue]:
    """The one selected value per (ingredient, nutrient) in the right species scope."""
    scope = {n.id: n.species_specific for n in nutrients}
    rows = session.scalars(
        select(IngredientNutrientValue).where(
            IngredientNutrientValue.ingredient_id.in_(ingredient_ids),
            IngredientNutrientValue.nutrient_id.in_(list(scope)),
            IngredientNutrientValue.is_selected.is_(True),
            or_(
                IngredientNutrientValue.species_id.is_(None),
                IngredientNutrientValue.species_id == species_id,
            ),
        )
    )
    values: dict[tuple[int, int], IngredientNutrientValue] = {}
    for row in rows:
        # A species-specific nutrient needs a species value; others are species-neutral.
        if scope[row.nutrient_id] == (row.species_id is not None):
            values[(row.ingredient_id, row.nutrient_id)] = row
    return values


def _price_used(price: ResolvedPrice, currency: str, include_transport: bool) -> PriceUsed:
    supplier = (
        SupplierRef(id=price.supplier_id, name=price.supplier_name or "")
        if price.supplier_id is not None
        else None
    )
    return PriceUsed(
        status=price.status,
        selection=price.selection,
        price_id=price.price_id,
        supplier=supplier,
        price_per_kg=price.price_per_kg,
        transport_cost_per_kg=price.transport_cost_per_kg,
        transport_included=include_transport and price.status == "priced",
        effective_price_per_kg=price.effective_price_per_kg,
        availability_status=price.availability_status,
        note=price.note,
    )


def _nutrient_out(result: NutrientResult, nutrient: Nutrient) -> NutrientAnalysis:
    return NutrientAnalysis(
        code=nutrient.code,
        name=nutrient.name,
        unit=nutrient.unit,
        basis=nutrient.basis,
        status=result.status,
        value=result.value,
        display_value=result.display_value,
        covered_pct=result.covered_pct,
        missing_ingredients=list(result.missing_ingredients),
        weakest_verification=result.weakest_verification,
        contributions=[
            ContributionOut(
                ingredient_id=int(c.ingredient_key),
                ingredient_name=c.ingredient_name,
                quantity_kg=c.quantity_kg,
                contribution=c.contribution,
                share_pct=c.share_pct,
                verification=c.verification,
            )
            for c in result.contributions
        ],
    )


def _data_quality(analysis: FormulationAnalysis) -> DataQuality:
    results = list(analysis.nutrients.values())
    complete = [r for r in results if r.status == "complete"]
    statuses: list[VerificationStatus] = [
        r.weakest_verification for r in results if r.weakest_verification is not None
    ]
    weakest = max(statuses, key=VERIFICATION_ORDER.index) if statuses else None
    return DataQuality(
        nutrients_requested=len(results),
        nutrients_complete=len(complete),
        nutrients_incomplete=len(results) - len(complete),
        weakest_verification=weakest,
        fully_verified=bool(results) and len(complete) == len(results) and weakest == "verified",
    )


def analyse(session: Session, request: AnalyseRequest) -> AnalyseResponse:
    """Analyse a batch of stored ingredients. Pure read: nothing is saved."""
    return run_analysis(session, request)[1]


@dataclass
class Context:
    """The stored data a calculation on these ingredients works from."""

    currency: Currency
    include_transport: bool
    price_date: date
    ingredients: list[Ingredient]
    nutrients: list[Nutrient]
    values: dict[tuple[int, int], IngredientNutrientValue]
    prices: dict[int, ResolvedPrice]
    warnings: list[str]


def load_context(session: Session, request: AnalyseRequest) -> Context:
    app_settings = settings_service.get_settings_values(session)
    currency_code = (request.currency_code or app_settings.default_currency).upper()
    currency = session.get(Currency, currency_code)
    if currency is None:
        raise _issue("currency_code", f"{currency_code} is not a configured currency")
    include_transport = (
        app_settings.include_transport_in_price
        if request.include_transport is None
        else request.include_transport
    )
    price_date = request.price_date or date.today()
    species = session.scalar(select(Species).where(Species.code == request.species_code))
    if species is None:
        raise _issue("species_code", f"Unknown species '{request.species_code}'")

    ingredients = _load_ingredients(session, request)
    nutrients = _load_nutrients(session, request.nutrient_codes)
    values = _load_selected_values(session, [i.id for i in ingredients], nutrients, species.id)

    warnings: list[str] = []
    prices = resolve_prices(
        session,
        {i.id: i.name for i in ingredients},
        {line.ingredient_id: line.supplier_id for line in request.ingredients},
        currency=currency_code,
        include_transport=include_transport,
        price_date=price_date,
        warnings=warnings,
    )

    return Context(
        currency, include_transport, price_date, ingredients, nutrients, values, prices, warnings
    )


def run_analysis(
    session: Session, request: AnalyseRequest
) -> tuple[FormulationAnalysis, AnalyseResponse]:
    """`analyse`, also returning the engine's exact result for further checks."""
    ctx = load_context(session, request)
    currency, currency_code = ctx.currency, ctx.currency.code
    include_transport, price_date = ctx.include_transport, ctx.price_date
    ingredients, nutrients, values = ctx.ingredients, ctx.nutrients, ctx.values
    prices, warnings = ctx.prices, ctx.warnings

    quantities = {line.ingredient_id: line.quantity_kg for line in request.ingredients}
    inputs: list[IngredientInput] = []
    for ing in ingredients:
        selected = {n.code: values[(ing.id, n.id)] for n in nutrients if (ing.id, n.id) in values}
        inputs.append(
            IngredientInput(
                key=str(ing.id),
                name=ing.name,
                quantity_kg=Decimal(quantities[ing.id]),
                nutrients={code: Decimal(v.value) for code, v in selected.items()},
                price_per_kg=prices[ing.id].effective_price_per_kg,
                verification={
                    code: v.verification_status  # type: ignore[misc]
                    for code, v in selected.items()
                },
            )
        )

    try:
        analysis = analyse_formulation(
            inputs,
            {n.code: n.unit for n in nutrients},
            currency=currency_code,
            currency_minor_units=currency.minor_units,
        )
    except CalculationError as exc:
        raise DomainRuleViolation(str(exc), details=exc.issues) from exc

    by_code = {n.code: n for n in nutrients}
    nutrient_out = [_nutrient_out(analysis.nutrients[n.code], n) for n in nutrients]
    cost = analysis.cost
    lines = [
        IngredientLine(
            ingredient_id=int(share.key),
            name=share.name,
            quantity_kg=share.quantity_kg,
            inclusion_pct=share.inclusion_pct,
            price=_price_used(prices[int(share.key)], currency_code, include_transport),
            cost=(
                round_half_up(cost.by_ingredient[share.key], currency.minor_units)
                if share.key in cost.by_ingredient
                else None
            ),
        )
        for share in analysis.ingredients
    ]
    missing_nutrients = [
        MissingNutrient(
            nutrient_code=code,
            nutrient_name=by_code[code].name,
            ingredients=list(result.missing_ingredients),
        )
        for code, result in analysis.nutrients.items()
        if result.missing_ingredients
    ]
    response = AnalyseResponse(
        price_date=price_date,
        currency=currency_code,
        total_kg=analysis.total_kg,
        ingredients=lines,
        nutrients=nutrient_out,
        cost=CostOut(
            status=cost.status,
            currency=cost.currency,
            total=cost.total,
            per_kg=cost.per_kg,
            per_50kg=cost.per_50kg,
            per_100kg=cost.per_100kg,
            missing_price_ingredients=list(cost.missing_price_ingredients),
        ),
        missing_data=MissingData(
            nutrients=missing_nutrients, prices=list(cost.missing_price_ingredients)
        ),
        data_quality=_data_quality(analysis),
        warnings=warnings,
        notice=NOTICE,
    )
    return analysis, response
