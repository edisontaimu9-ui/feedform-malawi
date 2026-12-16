"""Sourced nutrient values for ingredients, with provenance rules.

Rules (never relaxed silently):
- A user estimate can only be 'estimated'; supplier-provided values can only be 'unverified';
  only laboratory and published-reference values may be 'verified'.
- Laboratory values need an analysis date.
- A missing value stays missing; it is never stored or treated as zero.
- Exactly one value per (ingredient, nutrient, species scope) is 'selected' for calculations.
"""

from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, DomainRuleViolation, NotFoundError
from app.db.models import DataSource, Ingredient, IngredientNutrientValue, Nutrient, Species
from app.schemas.ingredient import NutrientValueCreate, NutrientValueUpdate

# Hard physical ceilings only (not nutritional judgements).
UNIT_CEILING = {
    "pct": Decimal("100"),
    "kcal_per_kg": Decimal("10000"),
    "mj_per_kg": Decimal("45"),
    "mg_per_kg": Decimal("1000000"),
    "iu_per_kg": Decimal("1000000000"),
}

ALLOWED_STATUS = {
    "laboratory": {"verified", "unverified"},
    "published_reference": {"verified", "unverified"},
    "supplier_provided": {"unverified"},
    "user_estimate": {"estimated"},
}
DEFAULT_STATUS = {
    "laboratory": "unverified",
    "published_reference": "unverified",
    "supplier_provided": "unverified",
    "user_estimate": "estimated",
}


def _issue(field: str, message: str) -> DomainRuleViolation:
    return DomainRuleViolation(message, details=[{"field": field, "issue": message}])


def get_nutrient_by_code(session: Session, code: str) -> Nutrient:
    nutrient = session.scalar(select(Nutrient).where(Nutrient.code == code))
    if nutrient is None:
        raise _issue("nutrient_code", f"Unknown nutrient '{code}'")
    return nutrient


def _resolve_species_id(
    session: Session, nutrient: Nutrient, species_code: str | None
) -> int | None:
    if not nutrient.species_specific:
        if species_code:
            raise _issue("species_code", f"{nutrient.code} is not species-specific")
        return None
    code = species_code or "poultry"
    species = session.scalar(select(Species).where(Species.code == code))
    if species is None:
        raise _issue("species_code", f"Unknown species '{code}'")
    return species.id


def validate_value_rules(
    nutrient: Nutrient,
    value: Decimal,
    source: DataSource,
    status: str,
    analysis_date: object,
) -> None:
    ceiling = UNIT_CEILING[nutrient.unit]
    if value < 0 or value > ceiling:
        raise _issue("value", f"{nutrient.code} must be between 0 and {ceiling} ({nutrient.unit})")
    if status not in ALLOWED_STATUS[source.source_type]:
        allowed = ", ".join(sorted(ALLOWED_STATUS[source.source_type]))
        raise _issue(
            "verification_status",
            f"A {source.source_type.replace('_', ' ')} value can only be: {allowed}",
        )
    if source.source_type == "laboratory" and analysis_date is None:
        raise _issue("analysis_date", "Required for laboratory values")


def _scope_filter(ingredient_id: int, nutrient_id: int, species_id: int | None):  # type: ignore[no-untyped-def]
    cond = [
        IngredientNutrientValue.ingredient_id == ingredient_id,
        IngredientNutrientValue.nutrient_id == nutrient_id,
    ]
    cond.append(
        IngredientNutrientValue.species_id.is_(None)
        if species_id is None
        else IngredientNutrientValue.species_id == species_id
    )
    return cond


def _selected_in_scope(
    session: Session, v: IngredientNutrientValue
) -> IngredientNutrientValue | None:
    return session.scalar(
        select(IngredientNutrientValue).where(
            *_scope_filter(v.ingredient_id, v.nutrient_id, v.species_id),
            IngredientNutrientValue.is_selected.is_(True),
        )
    )


def _duplicate_exists(
    session: Session,
    ingredient_id: int,
    nutrient_id: int,
    species_id: int | None,
    source_id: int,
    exclude_id: int | None = None,
) -> bool:
    stmt = select(IngredientNutrientValue.id).where(
        *_scope_filter(ingredient_id, nutrient_id, species_id),
        IngredientNutrientValue.data_source_id == source_id,
    )
    if exclude_id is not None:
        stmt = stmt.where(IngredientNutrientValue.id != exclude_id)
    return session.scalar(stmt) is not None


def _get_source(session: Session, source_id: int) -> DataSource:
    source = session.get(DataSource, source_id)
    if source is None:
        raise _issue("data_source_id", "Data source not found")
    return source


def get_value(session: Session, ingredient_id: int, value_id: int) -> IngredientNutrientValue:
    row = session.get(IngredientNutrientValue, value_id)
    if row is None or row.ingredient_id != ingredient_id:
        raise NotFoundError("Nutrient value not found")
    return row


def list_values(session: Session, ingredient_id: int) -> list[IngredientNutrientValue]:
    return list(
        session.scalars(
            select(IngredientNutrientValue)
            .join(Nutrient, Nutrient.id == IngredientNutrientValue.nutrient_id)
            .where(IngredientNutrientValue.ingredient_id == ingredient_id)
            .order_by(Nutrient.display_order, IngredientNutrientValue.id)
        )
    )


def _make_exclusive(session: Session, row: IngredientNutrientValue) -> None:
    """Deselect any other selected value in the same scope, then select this one."""
    session.execute(
        update(IngredientNutrientValue)
        .where(
            *_scope_filter(row.ingredient_id, row.nutrient_id, row.species_id),
            IngredientNutrientValue.id != row.id,
            IngredientNutrientValue.is_selected.is_(True),
        )
        .values(is_selected=False)
    )
    session.flush()
    row.is_selected = True
    session.flush()


def add_value(
    session: Session, ingredient: Ingredient, data: NutrientValueCreate
) -> IngredientNutrientValue:
    nutrient = get_nutrient_by_code(session, data.nutrient_code)
    species_id = _resolve_species_id(session, nutrient, data.species_code)
    source = _get_source(session, data.data_source_id)
    status = data.verification_status or DEFAULT_STATUS[source.source_type]
    validate_value_rules(nutrient, data.value, source, status, data.analysis_date)
    if _duplicate_exists(session, ingredient.id, nutrient.id, species_id, source.id):
        raise ConflictError(
            "This source already has a value for this nutrient",
            details=[
                {
                    "field": "data_source_id",
                    "issue": "This source already has a value for this nutrient; "
                    "edit the existing value instead",
                }
            ],
        )
    row = IngredientNutrientValue(
        ingredient_id=ingredient.id,
        nutrient_id=nutrient.id,
        species_id=species_id,
        value=data.value,
        data_source_id=source.id,
        verification_status=status,
        analysis_date=data.analysis_date,
        notes=data.notes,
        is_selected=False,
    )
    session.add(row)
    session.flush()
    existing_selected = _selected_in_scope(session, row)
    if data.select is True or (data.select is None and existing_selected is None):
        _make_exclusive(session, row)
    session.refresh(row)
    return row


def update_value(
    session: Session, ingredient_id: int, value_id: int, data: NutrientValueUpdate
) -> IngredientNutrientValue:
    row = get_value(session, ingredient_id, value_id)
    changes = data.model_dump(exclude_unset=True)
    source = _get_source(session, changes.get("data_source_id", row.data_source_id))
    value = changes.get("value", row.value)
    analysis_date = changes.get("analysis_date", row.analysis_date)
    status = changes.get("verification_status")
    if status is None:
        # Keep the stored status only if it is still legal for the (possibly new) source.
        status = (
            row.verification_status
            if row.verification_status in ALLOWED_STATUS[source.source_type]
            else DEFAULT_STATUS[source.source_type]
        )
    validate_value_rules(row.nutrient, Decimal(value), source, status, analysis_date)
    if source.id != row.data_source_id and _duplicate_exists(
        session, ingredient_id, row.nutrient_id, row.species_id, source.id, exclude_id=row.id
    ):
        raise ConflictError(
            "That source already has a value for this nutrient",
            details=[
                {
                    "field": "data_source_id",
                    "issue": "That source already has a value for this nutrient",
                }
            ],
        )
    row.value = Decimal(value)
    row.data_source_id = source.id
    row.verification_status = status
    row.analysis_date = analysis_date
    if "notes" in changes:
        row.notes = changes["notes"]
    session.flush()
    session.refresh(row)
    return row


def select_value(session: Session, ingredient_id: int, value_id: int) -> IngredientNutrientValue:
    row = get_value(session, ingredient_id, value_id)
    _make_exclusive(session, row)
    session.refresh(row)
    return row


def delete_value(session: Session, ingredient_id: int, value_id: int) -> None:
    """Deleting the selected value leaves the nutrient with no selected value (flagged as missing).

    No alternative is promoted automatically: choosing which source to trust is the user's call.
    """
    row = get_value(session, ingredient_id, value_id)
    session.delete(row)
    session.flush()
