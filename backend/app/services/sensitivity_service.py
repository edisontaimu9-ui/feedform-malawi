"""Sensitivity analysis (Phase 8E): the optimiser solved again with some inputs changed.

Read-only. Nothing is recorded: the base and every scenario are solved on current stored data
and returned together with how each scenario differs from the base.
"""

import re
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import DomainRuleViolation
from app.domain.nutrition import CalculationError
from app.domain.optimisation import OptimisationResult, optimise_least_cost
from app.domain.sensitivity import (
    compare_mixes,
    mark_unavailable,
    scale_price,
    shift_price,
)
from app.schemas.optimisation import OptimiseRequest, RunNutrient
from app.schemas.sensitivity import (
    ScenarioOutcome,
    SensitivityRequest,
    SensitivityResponse,
    SensitivityScenario,
)
from app.services import optimisation_service

NOTICE = (
    "Each scenario is the cheapest mix that meets only the limits listed, solved again with the "
    "changes shown. A cheaper scenario is not a better feed: it is not an assessment that the feed "
    "is complete or safe. Professional review is required before commercial use."
)
NOTES = [
    "Every scenario is solved again from scratch by the same optimiser. Nothing is estimated "
    "from the base result.",
    "Only scenarios that give a valid formulation are compared with the base. Otherwise the "
    "reason is shown instead.",
    "A price change keeps the supplier chosen for the base prices; it does not switch suppliers. "
    "Changing whether transport is included chooses suppliers again.",
    "A transport change is applied first, then price changes on the resulting price.",
    "Scenarios are not recorded. To keep a mix, run it in the optimiser and save it.",
]
_INGREDIENT_FIELD = re.compile(r"^ingredients\[(\d+)\]")


def _dec(value: object) -> Decimal:
    return Decimal(str(value))


def _number(value: Decimal) -> str:
    return format(value.normalize(), "f")


def _signed(pct: Decimal) -> str:
    return f"{'+' if pct > 0 else ''}{_number(pct)}%"


def _scenario_field(field: str, base_count: int, where: str) -> str:
    """Express a field of the combined optimiser request in the scenario's own terms."""
    match = _INGREDIENT_FIELD.match(field)
    if match and int(match.group(1)) >= base_count:
        index = int(match.group(1)) - base_count
        return f"{where}.added_ingredients[{index}]" + field[match.end() :]
    return f"{where}.{field}"


def _violation(name: str, message: str, details: list[dict[str, Any]]) -> DomainRuleViolation:
    return DomainRuleViolation(f"Scenario '{name}': {message}", details=details)


def _run_scenario(
    session: Session,
    base_request: OptimiseRequest,
    base_warnings: list[str],
    base_result: OptimisationResult,
    index: int,
    scenario: SensitivityScenario,
) -> tuple[ScenarioOutcome, dict[str, Any]]:
    where = f"scenarios[{index}]"
    base_ids = {line.ingredient_id for line in base_request.ingredients}
    clash = [a.ingredient_id for a in scenario.added_ingredients if a.ingredient_id in base_ids]
    if clash:
        issue = "is already one of the base ingredients"
        raise _violation(
            scenario.name,
            "an added ingredient is already in the base",
            [{"field": f"{where}.added_ingredients", "issue": f"Ingredient {clash[0]} {issue}"}],
        )
    request = base_request.model_copy(
        update={
            "ingredients": [*base_request.ingredients, *scenario.added_ingredients],
            "include_transport": (
                base_request.include_transport
                if scenario.include_transport is None
                else scenario.include_transport
            ),
            "targets": base_request.targets | scenario.target_changes,
        }
    )
    try:
        snapshot, inputs, targets, transport = optimisation_service.prepare(session, request)
    except DomainRuleViolation as exc:
        details = [
            {**d, "field": _scenario_field(str(d.get("field", "")), len(base_ids), where)}
            for d in exc.details
        ]
        raise _violation(scenario.name, exc.message, details) from exc

    by_key = {item.key: item for item in inputs}
    changes: list[str] = []

    def named(ingredient_id: int, field: str) -> str:
        key = str(ingredient_id)
        if key not in by_key:
            raise _violation(
                scenario.name,
                "an ingredient is not one of the ingredients in this scenario",
                [{"field": f"{where}.{field}", "issue": "Not one of the scenario's ingredients"}],
            )
        return key

    for added in scenario.added_ingredients:
        changes.append(f"{by_key[str(added.ingredient_id)].name} added as a candidate ingredient.")
    if scenario.include_transport is not None:
        changes.append(
            "Prices include transport."
            if scenario.include_transport
            else "Prices leave out transport."
        )
    try:
        if scenario.transport_change_pct is not None:
            if not snapshot["request"]["include_transport"]:
                raise _violation(
                    scenario.name,
                    "there is no transport cost to change",
                    [
                        {
                            "field": f"{where}.transport_change_pct",
                            "issue": "Prices leave out transport; set include_transport",
                        }
                    ],
                )
            pct = _dec(scenario.transport_change_pct)
            for key, item in list(by_key.items()):
                by_key[key] = shift_price(item, transport[key] * pct / 100)
            changes.append(f"Transport cost changed by {_signed(pct)}.")
        for n, change in enumerate(scenario.price_changes):
            key = named(change.ingredient_id, f"price_changes[{n}].ingredient_id")
            pct = _dec(change.change_pct)
            if by_key[key].price_per_kg is None:
                # A missing price stays missing, so there is nothing to change.
                changes.append(
                    f"{by_key[key].name} has no price, so the price change of "
                    f"{_signed(pct)} was not applied."
                )
                continue
            by_key[key] = scale_price(by_key[key], pct)
            changes.append(f"Price of {by_key[key].name} changed by {_signed(pct)}.")
        for n, ingredient_id in enumerate(scenario.unavailable_ingredient_ids):
            key = named(ingredient_id, f"unavailable_ingredient_ids[{n}]")
            by_key[key] = mark_unavailable(by_key[key])
            changes.append(f"{by_key[key].name} treated as unavailable.")
    except CalculationError as exc:
        details = [{"field": where, "issue": f"{i['field']}: {i['issue']}"} for i in exc.issues]
        raise _violation(scenario.name, str(exc), details) from exc

    names = {n["code"]: n["name"] for n in snapshot["nutrients"]}
    for code, target in sorted(scenario.target_changes.items()):
        low = "none" if target.minimum is None else _number(target.minimum)
        high = "none" if target.maximum is None else _number(target.maximum)
        label = names.get(code, code)
        changes.append(f"Limits for {label} replaced: minimum {low}, maximum {high}.")

    ordered = [by_key[item.key] for item in inputs]
    try:
        result = optimise_least_cost(request.batch_kg, ordered, targets)
    except CalculationError as exc:
        raise _violation(scenario.name, str(exc), exc.issues) from exc

    comparison = compare_mixes(base_result, result)
    reason = None
    if comparison is None:
        if base_result.status != "optimal":
            reason = (
                f"The base run gave '{base_result.status}', so there is no formulation to "
                "compare with."
            )
        else:
            reason = (
                f"No valid formulation was found for this scenario ('{result.status}'), so "
                "there is nothing to compare."
            )
    outcome = ScenarioOutcome(
        name=scenario.name,
        changes=changes,
        warnings=[w for w in snapshot["warnings"] if w not in base_warnings],
        result=result,
        comparison=comparison,
        not_compared_reason=reason,
    )
    return outcome, snapshot


def analyse(session: Session, data: SensitivityRequest) -> SensitivityResponse:
    stored: dict[str, Any] | None = None
    if data.run_id is not None:
        base_request, stored = optimisation_service.stored_request(session, data.run_id)
    else:
        assert data.base is not None  # the request schema guarantees one of the two
        base_request = data.base
    base_snapshot, base_inputs, base_targets, _ = optimisation_service.prepare(
        session, base_request
    )
    try:
        base_result = optimise_least_cost(base_request.batch_kg, base_inputs, base_targets)
    except CalculationError as exc:
        raise DomainRuleViolation(str(exc), details=exc.issues) from exc

    warnings: list[str] = list(base_snapshot["warnings"])
    if stored is not None and any(
        base_snapshot[key] != stored[key] for key in ("ingredients", "targets")
    ):
        warnings.append(
            f"Prices, nutrient values or limits have changed since run {data.run_id}. The base "
            "was calculated again from the data stored now, so it can differ from that run."
        )

    outcomes: list[ScenarioOutcome] = []
    nutrients = {n["code"]: n for n in base_snapshot["nutrients"]}
    for index, scenario in enumerate(data.scenarios):
        outcome, snapshot = _run_scenario(
            session, base_request, base_snapshot["warnings"], base_result, index, scenario
        )
        outcomes.append(outcome)
        for n in snapshot["nutrients"]:
            nutrients.setdefault(n["code"], n)

    request_part = base_snapshot["request"]
    return SensitivityResponse(
        run_id=data.run_id,
        price_date=request_part["price_date"],
        currency=request_part["currency_code"],
        include_transport=request_part["include_transport"],
        specification=base_snapshot["specification"],
        nutrients=[RunNutrient(**n) for n in nutrients.values()],
        base=ScenarioOutcome(
            name="Base",
            changes=[],
            warnings=[],
            result=base_result,
            comparison=None,
            not_compared_reason=None,
        ),
        scenarios=outcomes,
        warnings=warnings,
        notes=NOTES,
        notice=NOTICE,
    )
