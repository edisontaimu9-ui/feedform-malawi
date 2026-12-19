from decimal import Decimal
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.sql.expression import Subquery

from app.core.errors import ConflictError, DomainRuleViolation, NotFoundError
from app.db.models import (
    Ingredient,
    IngredientCategory,
    IngredientNutrientValue,
    Nutrient,
)
from app.schemas.common import PageParams
from app.schemas.ingredient import (
    IngredientCreate,
    IngredientDetail,
    IngredientSummary,
    IngredientUpdate,
    NutrientEntry,
)
from app.schemas.reference import IngredientCategoryOut, NutrientOut
from app.services import nutrient_value_service
from app.services.search import contains_pattern
from app.services.usage import ingredient_usage

# The nutrients AGENT.md lists for every ingredient. Completeness is judged against these.
CORE_NUTRIENT_CODES: tuple[str, ...] = (
    "me_poultry",
    "cp",
    "ca",
    "p_total",
    "p_avail",
    "lys_total",
    "met_total",
    "metcys_total",
    "thr_total",
    "trp_total",
    "fibre_crude",
    "fat",
    "moisture",
)

SORTS = {
    "name": Ingredient.name,
    "category": IngredientCategory.name,
    "created": Ingredient.created_at,
    "updated": Ingredient.updated_at,
}


def _issue(field: str, message: str) -> DomainRuleViolation:
    return DomainRuleViolation(message, details=[{"field": field, "issue": message}])


def normalise_name(name: str) -> str:
    return " ".join(name.split())


def get_category(session: Session, category_id: int) -> IngredientCategory:
    category = session.get(IngredientCategory, category_id)
    if category is None:
        raise _issue("category_id", "Unknown ingredient category")
    return category


def _check_limits(min_pct: Decimal | None, max_pct: Decimal | None) -> None:
    if min_pct is not None and max_pct is not None and min_pct > max_pct:
        raise _issue("default_min_inclusion_pct", "Minimum inclusion cannot exceed the maximum")


def _ensure_name_free(session: Session, name: str, exclude_id: int | None = None) -> None:
    stmt = select(Ingredient.id).where(
        func.lower(Ingredient.name) == name.lower(), Ingredient.is_active.is_(True)
    )
    if exclude_id is not None:
        stmt = stmt.where(Ingredient.id != exclude_id)
    if session.scalar(stmt) is not None:
        raise ConflictError(
            "An active ingredient with this name already exists",
            details=[{"field": "name", "issue": f"'{name}' is already in use"}],
        )


def get_ingredient(session: Session, ingredient_id: int) -> Ingredient:
    ingredient = session.get(Ingredient, ingredient_id)
    if ingredient is None:
        raise NotFoundError("Ingredient not found")
    return ingredient


def find_active_by_name(session: Session, name: str) -> Ingredient | None:
    return session.scalar(
        select(Ingredient).where(
            func.lower(Ingredient.name) == normalise_name(name).lower(),
            Ingredient.is_active.is_(True),
        )
    )


def _flush(session: Session) -> None:
    try:
        session.flush()
    except IntegrityError as exc:  # e.g. a concurrent duplicate name; caller's transaction ends
        raise ConflictError("Ingredient conflicts with an existing record") from exc


def create_ingredient(session: Session, data: IngredientCreate) -> Ingredient:
    name = normalise_name(data.name)
    get_category(session, data.category_id)
    _check_limits(data.default_min_inclusion_pct, data.default_max_inclusion_pct)
    _ensure_name_free(session, name)
    ingredient = Ingredient(**{**data.model_dump(), "name": name})
    session.add(ingredient)
    _flush(session)
    session.refresh(ingredient)
    return ingredient


def update_ingredient(session: Session, ingredient_id: int, data: IngredientUpdate) -> Ingredient:
    ingredient = get_ingredient(session, ingredient_id)
    changes = data.model_dump(exclude_unset=True)
    if changes.get("name") is not None:
        changes["name"] = normalise_name(changes["name"])
        if ingredient.is_active:
            _ensure_name_free(session, changes["name"], exclude_id=ingredient.id)
    if changes.get("category_id") is not None:
        get_category(session, changes["category_id"])
    for required in ("name", "category_id", "availability_status"):
        if required in changes and changes[required] is None:
            raise _issue(required, f"{required} cannot be cleared")
    _check_limits(
        changes.get("default_min_inclusion_pct", ingredient.default_min_inclusion_pct),
        changes.get("default_max_inclusion_pct", ingredient.default_max_inclusion_pct),
    )
    for key, value in changes.items():
        setattr(ingredient, key, value)
    _flush(session)
    session.refresh(ingredient)
    return ingredient


def deactivate_ingredient(session: Session, ingredient_id: int) -> Ingredient:
    ingredient = get_ingredient(session, ingredient_id)
    ingredient.is_active = False
    session.flush()
    return ingredient


def reactivate_ingredient(session: Session, ingredient_id: int) -> Ingredient:
    ingredient = get_ingredient(session, ingredient_id)
    if not ingredient.is_active:
        _ensure_name_free(session, ingredient.name, exclude_id=ingredient.id)
        ingredient.is_active = True
        session.flush()
    return ingredient


def delete_ingredient(session: Session, ingredient_id: int, confirm: bool) -> None:
    """Permanent delete. Deactivation is the normal route; this is guarded twice."""
    ingredient = get_ingredient(session, ingredient_id)
    if not confirm:
        raise _issue(
            "confirm",
            "Permanent deletion also removes the ingredient's nutrient values and prices. "
            "Pass confirm=true, or deactivate the ingredient instead.",
        )
    usage = ingredient_usage(session, ingredient_id)
    if usage:
        raise ConflictError(
            "Ingredient is in use and cannot be deleted; deactivate it instead",
            details=[{"field": "usage", "issue": f"{k}: {v}"} for k, v in usage.items()],
        )
    session.delete(ingredient)
    session.flush()


def _core_selected_counts() -> Subquery:
    core_ids = select(Nutrient.id).where(Nutrient.code.in_(CORE_NUTRIENT_CODES))
    return (
        select(
            IngredientNutrientValue.ingredient_id.label("ingredient_id"),
            func.count(func.distinct(IngredientNutrientValue.nutrient_id)).label("n"),
        )
        .where(
            IngredientNutrientValue.is_selected.is_(True),
            IngredientNutrientValue.nutrient_id.in_(core_ids),
        )
        .group_by(IngredientNutrientValue.ingredient_id)
        .subquery()
    )


def list_ingredients(
    session: Session,
    params: PageParams,
    *,
    q: str | None = None,
    category_id: int | None = None,
    availability_status: str | None = None,
    status: str = "active",
    incomplete: bool | None = None,
    sort: str = "name",
) -> tuple[list[IngredientSummary], int]:
    counts = _core_selected_counts()
    n_core = func.coalesce(counts.c.n, 0)
    stmt = (
        select(Ingredient, n_core.label("n_core"))
        .join(IngredientCategory, IngredientCategory.id == Ingredient.category_id)
        .outerjoin(counts, counts.c.ingredient_id == Ingredient.id)
    )
    if q:
        stmt = stmt.where(Ingredient.name.ilike(contains_pattern(q), escape="\\"))
    if category_id is not None:
        stmt = stmt.where(Ingredient.category_id == category_id)
    if availability_status:
        stmt = stmt.where(Ingredient.availability_status == availability_status)
    if status == "active":
        stmt = stmt.where(Ingredient.is_active.is_(True))
    elif status == "inactive":
        stmt = stmt.where(Ingredient.is_active.is_(False))
    if incomplete is True:
        stmt = stmt.where(n_core < len(CORE_NUTRIENT_CODES))
    elif incomplete is False:
        stmt = stmt.where(n_core == len(CORE_NUTRIENT_CODES))

    key, desc = (sort[1:], True) if sort.startswith("-") else (sort, False)
    if key not in SORTS:
        raise _issue(
            "sort", f"Sort must be one of: {', '.join(sorted(SORTS))} (prefix - to reverse)"
        )
    column = SORTS[key]
    order = [column.desc() if desc else column.asc(), Ingredient.id]

    total = session.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    rows = session.execute(
        stmt.order_by(*order).offset(params.offset).limit(params.page_size)
    ).all()

    ids = [row[0].id for row in rows]
    shown: dict[tuple[int, str], Decimal] = {}
    if ids:
        for v in session.scalars(
            select(IngredientNutrientValue)
            .join(Nutrient, Nutrient.id == IngredientNutrientValue.nutrient_id)
            .where(
                IngredientNutrientValue.ingredient_id.in_(ids),
                IngredientNutrientValue.is_selected.is_(True),
                Nutrient.code.in_(("cp", "me_poultry")),
            )
        ):
            shown[(v.ingredient_id, v.nutrient.code)] = v.value

    items = [
        IngredientSummary(
            id=ing.id,
            name=ing.name,
            category=IngredientCategoryOut.model_validate(ing.category),
            availability_status=ing.availability_status,
            is_active=ing.is_active,
            default_min_inclusion_pct=ing.default_min_inclusion_pct,
            default_max_inclusion_pct=ing.default_max_inclusion_pct,
            cp=shown.get((ing.id, "cp")),
            me_poultry=shown.get((ing.id, "me_poultry")),
            missing_core_count=len(CORE_NUTRIENT_CODES) - int(n),
            updated_at=ing.updated_at,
        )
        for ing, n in rows
    ]
    return items, total


def build_detail(session: Session, ingredient: Ingredient) -> IngredientDetail:
    from app.schemas.ingredient import NutrientValueOut

    values = nutrient_value_service.list_values(session, ingredient.id)
    by_nutrient: dict[int, list[IngredientNutrientValue]] = {}
    for v in values:
        by_nutrient.setdefault(v.nutrient_id, []).append(v)

    nutrients = list(
        session.scalars(select(Nutrient).order_by(Nutrient.display_order, Nutrient.id))
    )
    entries: list[NutrientEntry] = []
    missing_core: list[str] = []
    for nutrient in nutrients:
        rows = by_nutrient.get(nutrient.id, [])
        is_core = nutrient.code in CORE_NUTRIENT_CODES
        if not rows and not is_core:
            continue
        selected = next((r for r in rows if r.is_selected), None)
        status: Literal["ok", "missing", "no_selected_value"]
        if selected is not None:
            status = "ok"
        elif rows:
            status = "no_selected_value"
        else:
            status = "missing"
        if is_core and selected is None:
            missing_core.append(nutrient.code)
        entries.append(
            NutrientEntry(
                nutrient=NutrientOut.model_validate(nutrient),
                status=status,
                selected=NutrientValueOut.model_validate(selected) if selected else None,
                alternatives=[
                    NutrientValueOut.model_validate(r) for r in rows if r is not selected
                ],
            )
        )
    return IngredientDetail(
        id=ingredient.id,
        name=ingredient.name,
        category=IngredientCategoryOut.model_validate(ingredient.category),
        description=ingredient.description,
        availability_status=ingredient.availability_status,  # type: ignore[arg-type]
        is_active=ingredient.is_active,
        default_min_inclusion_pct=ingredient.default_min_inclusion_pct,
        default_max_inclusion_pct=ingredient.default_max_inclusion_pct,
        max_inclusion_rationale=ingredient.max_inclusion_rationale,
        quality_notes=ingredient.quality_notes,
        created_at=ingredient.created_at,
        updated_at=ingredient.updated_at,
        nutrients=entries,
        missing_core_nutrients=missing_core,
        core_complete=not missing_core,
    )
