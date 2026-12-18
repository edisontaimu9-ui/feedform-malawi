"""Runs the least-cost optimiser on stored data and keeps a record of every run (Phase 7E)."""

from decimal import Decimal
from typing import Any

import scipy
from pydantic import TypeAdapter
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, DomainRuleViolation, NotFoundError
from app.db.models import OptimisationRun
from app.domain.formulation import Target
from app.domain.nutrition import CalculationError
from app.domain.optimisation.engine import (
    OptimisationResult,
    OptimiserIngredient,
    optimise_least_cost,
)
from app.schemas.calculation import AnalyseIngredient, EvaluateRequest
from app.schemas.common import PageParams
from app.schemas.formulation import FormulationDetail, FormulationSave
from app.schemas.optimisation import OptimiseRequest, RunDetail, RunSave, RunSummary
from app.services import calculation_service, evaluation_service, formulation_service

NOTICE = (
    "This is the cheapest mix that meets only the limits listed. It is not an assessment that "
    "the feed is complete or safe. Professional review is required before commercial use."
)
_RESULT = TypeAdapter(OptimisationResult)


def _dec(value: object) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def prepare(
    session: Session, request: OptimiseRequest
) -> tuple[dict[str, Any], list[OptimiserIngredient], dict[str, Target], dict[str, Decimal]]:
    """The run's input snapshot and the optimiser's inputs, from current stored data.

    The last item is the transport cost per kg of each ingredient's chosen price, by optimiser
    key (zero where none is recorded); the sensitivity analysis uses it (Phase 8E).
    """
    base = EvaluateRequest(
        ingredients=[
            AnalyseIngredient(
                ingredient_id=i.ingredient_id, supplier_id=i.supplier_id, quantity_kg=Decimal(0)
            )
            for i in request.ingredients
        ],
        batch_kg=request.batch_kg,
        specification_id=request.specification_id,
        targets=request.targets,
        currency_code=request.currency_code,
        include_transport=request.include_transport,
        price_date=request.price_date,
        species_code=request.species_code,
    )
    base, specification, warnings = evaluation_service.with_specification(session, base)
    if not any(t.minimum is not None or t.maximum is not None for t in base.targets.values()):
        message = "Give a specification or at least one nutrient limit"
        raise DomainRuleViolation(message, details=[{"field": "targets", "issue": message}])
    evaluation_service.with_target_nutrients(session, base)  # rejects unknown or >100%
    ctx = calculation_service.load_context(
        session, base.model_copy(update={"nutrient_codes": list(base.targets)})
    )

    chosen = {i.ingredient_id: i for i in request.ingredients}
    inputs: list[OptimiserIngredient] = []
    uncapped: list[str] = []
    for ing in ctx.ingredients:
        line = chosen[ing.id]
        low = _dec(line.min_inclusion_pct)
        low = ing.default_min_inclusion_pct if low is None else low
        high = _dec(line.max_inclusion_pct)
        high = ing.default_max_inclusion_pct if high is None else high
        available = _dec(line.available_kg)
        if ing.availability_status == "unavailable":
            available = Decimal(0)
            ctx.warnings.append(f"{ing.name} is marked unavailable and was not used.")
        elif high is None:
            uncapped.append(ing.name)
        inputs.append(
            OptimiserIngredient(
                key=str(ing.id),
                name=ing.name,
                price_per_kg=ctx.prices[ing.id].effective_price_per_kg,
                nutrients={
                    n.code: Decimal(ctx.values[(ing.id, n.id)].value)
                    for n in ctx.nutrients
                    if (ing.id, n.id) in ctx.values
                },
                min_inclusion_pct=low,
                max_inclusion_pct=high,
                available_kg=available,
            )
        )
    if uncapped:
        warnings.append(
            "No maximum inclusion is recorded, so none was applied: " + ", ".join(uncapped) + "."
        )

    def text(value: Decimal | None) -> str | None:
        # One spelling per number, so snapshots can be compared.
        return None if value is None else format(value.normalize(), "f")

    snapshot: dict[str, Any] = {
        "request": request.model_dump(mode="json")
        | {"price_date": ctx.price_date.isoformat(), "currency_code": ctx.currency.code}
        | {"include_transport": ctx.include_transport},
        "specification": specification.model_dump(mode="json") if specification else None,
        "nutrients": [{"code": n.code, "name": n.name, "unit": n.unit} for n in ctx.nutrients],
        "ingredients": [
            {
                "id": int(i.key),
                "name": i.name,
                "price_per_kg": text(i.price_per_kg),
                "supplier_id": ctx.prices[int(i.key)].supplier_id,
                "nutrients": {code: text(v) for code, v in sorted(i.nutrients.items())},
                "min_inclusion_pct": text(i.min_inclusion_pct),
                "max_inclusion_pct": text(i.max_inclusion_pct),
                "available_kg": text(i.available_kg),
            }
            for i in inputs
        ],
        "targets": {
            code: {"minimum": text(t.minimum), "maximum": text(t.maximum)}
            for code, t in sorted(base.targets.items())
        },
        "warnings": [*ctx.warnings, *warnings],
    }
    targets = {code: Target(t.minimum, t.maximum) for code, t in base.targets.items()}
    transport = {
        str(i.id): ctx.prices[i.id].transport_cost_per_kg or Decimal(0) for i in ctx.ingredients
    }
    return snapshot, inputs, targets, transport


def _summary(run: OptimisationRun) -> RunSummary:
    return RunSummary(
        id=run.id,
        status=run.status,  # type: ignore[arg-type]
        batch_size_kg=float(run.batch_size_kg),
        currency=run.currency_code,
        formulation_id=run.formulation_id,
        created_at=run.created_at,
    )


def _detail(run: OptimisationRun) -> RunDetail:
    snapshot = run.input_snapshot
    return RunDetail(
        **_summary(run).model_dump(),
        solver=run.solver,
        price_date=snapshot["request"]["price_date"],
        specification=snapshot["specification"],
        nutrients=snapshot["nutrients"],
        result=_RESULT.validate_python(run.result_snapshot),
        warnings=snapshot["warnings"],
        notice=NOTICE,
    )


def run(session: Session, request: OptimiseRequest) -> RunDetail:
    snapshot, inputs, targets, _ = prepare(session, request)
    try:
        result = optimise_least_cost(request.batch_kg, inputs, targets)
    except CalculationError as exc:
        raise DomainRuleViolation(str(exc), details=exc.issues) from exc
    record = OptimisationRun(
        status=result.status,
        batch_size_kg=request.batch_kg,
        currency_code=snapshot["request"]["currency_code"],
        solver=f"scipy {scipy.__version__} linprog (highs)",
        input_snapshot=snapshot,
        result_snapshot=_RESULT.dump_python(result, mode="json"),
    )
    session.add(record)
    session.flush()
    session.refresh(record)
    return _detail(record)


def _get(session: Session, run_id: int, *, lock: bool = False) -> OptimisationRun:
    record = session.get(OptimisationRun, run_id, with_for_update=lock or None)
    if record is None:
        raise NotFoundError("Optimisation run not found")
    return record


def stored_request(session: Session, run_id: int) -> tuple[OptimiseRequest, dict[str, Any]]:
    """The request a run was made with (price date, currency and transport as resolved then)
    and its input snapshot."""
    record = _get(session, run_id)
    snapshot = record.input_snapshot
    return OptimiseRequest.model_validate(snapshot["request"]), snapshot


def read(session: Session, run_id: int) -> RunDetail:
    return _detail(_get(session, run_id))


def list_runs(session: Session, params: PageParams) -> tuple[list[RunSummary], int]:
    total = session.scalar(select(func.count()).select_from(OptimisationRun)) or 0
    rows = session.scalars(
        select(OptimisationRun)
        .order_by(OptimisationRun.id.desc())
        .offset(params.offset)
        .limit(params.page_size)
    )
    return [_summary(r) for r in rows], total


def save(session: Session, run_id: int, data: RunSave) -> FormulationDetail:
    """Save an optimal run as a formulation, only if its data is still what it was."""
    record = _get(session, run_id, lock=True)
    if record.status != "optimal":
        message = "Only an optimal run can be saved"
        raise DomainRuleViolation(message, details=[{"field": "status", "issue": message}])
    if record.formulation_id is not None:
        raise ConflictError("This run has already been saved")
    old = record.input_snapshot
    request = OptimiseRequest.model_validate(old["request"])
    new = prepare(session, request)[0]
    if any(new[key] != old[key] for key in ("ingredients", "targets")):
        raise ConflictError(
            "Prices, nutrient values or limits have changed since this run. Run it again."
        )
    result = _RESULT.validate_python(record.result_snapshot)
    suppliers = {i["id"]: i["supplier_id"] for i in old["ingredients"]}
    saved = formulation_service.create_formulation(
        session,
        FormulationSave(
            name=data.name,
            description=data.description,
            ingredients=[
                AnalyseIngredient(
                    ingredient_id=int(i.key),
                    quantity_kg=i.quantity_kg,
                    supplier_id=suppliers[int(i.key)],
                )
                for i in result.ingredients
                if i.quantity_kg > 0
            ],
            batch_kg=request.batch_kg,
            specification_id=request.specification_id,
            targets=request.targets,
            currency_code=request.currency_code,
            include_transport=request.include_transport,
            price_date=request.price_date,
            species_code=request.species_code,
        ),
        method="optimised",
    )
    record.formulation_id = saved.id
    session.flush()
    return saved
