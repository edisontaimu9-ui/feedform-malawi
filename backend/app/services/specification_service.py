"""Nutritional specifications (Phase 6).

A specification is a named set of limits for one feeding stage, always tied to a data source.
Nothing is seeded or defaulted: a nutrient with no requirement row has no requirement.
"""

from collections.abc import Iterable
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, DomainRuleViolation, NotFoundError
from app.db.models import (
    DataSource,
    FeedingStage,
    Formulation,
    Nutrient,
    NutritionalSpecification,
    SpecificationRequirement,
)
from app.schemas.common import PageParams
from app.schemas.specification import (
    RequirementIn,
    RequirementOut,
    SourceRef,
    SpecificationCopy,
    SpecificationCreate,
    SpecificationDetail,
    SpecificationRef,
    SpecificationSummary,
    SpecificationUpdate,
    StageRef,
)
from app.services.nutrient_value_service import UNIT_CEILING
from app.services.search import contains_pattern

Spec = NutritionalSpecification


def _issue(field: str, issue: str) -> DomainRuleViolation:
    return DomainRuleViolation(issue, details=[{"field": field, "issue": issue}])


def _name_taken() -> ConflictError:
    return ConflictError(
        "A specification with this name and version already exists",
        details=[{"field": "name", "issue": "Choose a different name or version"}],
    )


def get_specification(session: Session, spec_id: int) -> Spec:
    spec = session.get(Spec, spec_id)
    if spec is None:
        raise NotFoundError("Specification not found")
    return spec


def _stage(session: Session, code: str) -> FeedingStage:
    stage = session.scalar(select(FeedingStage).where(FeedingStage.code == code))
    if stage is None:
        raise _issue("feeding_stage_code", f"Unknown feeding stage '{code}'")
    return stage


def _source(session: Session, source_id: int) -> DataSource:
    source = session.get(DataSource, source_id)
    if source is None:
        raise _issue("data_source_id", "Data source not found")
    return source


def _nutrient(session: Session, code: str) -> Nutrient:
    nutrient = session.scalar(select(Nutrient).where(Nutrient.code == code))
    if nutrient is None:
        raise _issue(f"requirements.{code}", "Unknown nutrient")
    return nutrient


def _digestible_bases(nutrients: Iterable[Nutrient]) -> set[str]:
    return {n.basis for n in nutrients if n.basis.startswith("digestible")}


def digestible_basis(spec: Spec) -> str | None:
    bases = _digestible_bases(r.nutrient for r in spec.requirements)
    return next(iter(bases)) if len(bases) == 1 else None


def _check_limits(nutrient: Nutrient, data: RequirementIn, field: str) -> None:
    ceiling = UNIT_CEILING[nutrient.unit]
    for label, value in (
        ("minimum", data.minimum),
        ("target", data.target),
        ("maximum", data.maximum),
    ):
        if value is not None and value > ceiling:
            raise _issue(
                f"{field}.{label}", f"{nutrient.code} cannot exceed {ceiling} ({nutrient.unit})"
            )


def _check_one_basis(nutrients: list[Nutrient]) -> None:
    """Digestible requirements on different bases are not comparable, so they cannot be mixed.

    Called with the nutrients the specification would have, before anything is changed.
    """
    if len(_digestible_bases(nutrients)) > 1:
        names = sorted(n.code for n in nutrients if n.basis.startswith("digestible"))
        raise DomainRuleViolation(
            "A specification can use only one digestible basis",
            details=[
                {
                    "field": "requirements",
                    "issue": "Digestible requirements on different bases cannot be mixed: "
                    + ", ".join(names),
                }
            ],
        )


def _touch(spec: Spec) -> None:
    """Anything changed after approval makes the specification a user-edited version."""
    if spec.status == "approved":
        spec.is_user_edited = True


def _writable(spec: Spec) -> None:
    if spec.status == "archived":
        raise ConflictError(
            "An archived specification is read-only",
            details=[{"field": "status", "issue": "Copy it or set it back to draft first"}],
        )


def _set_requirement(
    spec: Spec, nutrient: Nutrient, data: RequirementIn
) -> SpecificationRequirement:
    row = next((r for r in spec.requirements if r.nutrient_id == nutrient.id), None)
    if row is None:
        row = SpecificationRequirement(nutrient=nutrient, nutrient_id=nutrient.id)
        spec.requirements.append(row)
    row.min_value = data.minimum
    row.target_value = data.target
    row.max_value = data.maximum
    row.notes = data.notes
    return row


def _flush(session: Session, spec: Spec) -> None:
    try:
        session.flush()
    except IntegrityError as exc:  # a concurrent request took the name and version
        raise _name_taken() from exc


def _taken(session: Session, name: str, version: str, own_id: int | None = None) -> bool:
    clash = select(Spec.id).where(func.lower(Spec.name) == name.lower(), Spec.version == version)
    if own_id is not None:
        clash = clash.where(Spec.id != own_id)
    return session.scalar(clash) is not None


def create_specification(session: Session, data: SpecificationCreate) -> Spec:
    name = " ".join(data.name.split())
    if _taken(session, name, data.version):
        raise _name_taken()
    stage = _stage(session, data.feeding_stage_code)
    source = _source(session, data.data_source_id)
    chosen: list[tuple[Nutrient, RequirementIn]] = []
    for code, requirement in data.requirements.items():
        nutrient = _nutrient(session, code)
        _check_limits(nutrient, requirement, f"requirements.{code}")
        chosen.append((nutrient, requirement))
    _check_one_basis([n for n, _ in chosen])
    spec = Spec(
        name=name,
        version=data.version,
        feeding_stage_id=stage.id,
        breed_or_strain=data.breed_or_strain,
        data_source_id=source.id,
        publication_year=data.publication_year,
        status="draft",
        is_user_edited=False,
        notes=data.notes,
    )
    for nutrient, requirement in chosen:
        _set_requirement(spec, nutrient, requirement)
    session.add(spec)
    _flush(session, spec)
    return spec


def update_specification(session: Session, spec_id: int, data: SpecificationUpdate) -> Spec:
    spec = get_specification(session, spec_id)
    changes: dict[str, Any] = data.model_dump(exclude_unset=True)
    new_status = changes.pop("status", None)
    if changes:
        _writable(spec)
    if "name" in changes:
        changes["name"] = " ".join(changes["name"].split())
    if ("name" in changes or "version" in changes) and _taken(
        session, changes.get("name", spec.name), changes.get("version", spec.version), spec.id
    ):
        raise _name_taken()
    # Everything is checked before anything is changed.
    stage = (
        _stage(session, changes.pop("feeding_stage_code"))
        if "feeding_stage_code" in changes
        else None
    )
    source = (
        _source(session, changes.pop("data_source_id")) if "data_source_id" in changes else None
    )
    if new_status == "approved" and new_status != spec.status and not spec.requirements:
        raise _issue("status", "Add at least one requirement before approving")

    if changes or stage or source:
        _touch(spec)
    if stage:
        spec.feeding_stage = stage
    if source:
        spec.data_source = source
    for key, value in changes.items():
        # An empty optional text is no text.
        setattr(spec, key, (value or None) if key in {"breed_or_strain", "notes"} else value)
    if new_status is not None:
        spec.status = new_status
    spec.updated_at = func.now()
    _flush(session, spec)
    return spec


def put_requirement(
    session: Session, spec_id: int, nutrient_code: str, data: RequirementIn
) -> SpecificationRequirement:
    spec = get_specification(session, spec_id)
    _writable(spec)
    nutrient = _nutrient(session, nutrient_code)
    _check_limits(nutrient, data, "requirement")
    others = [r.nutrient for r in spec.requirements if r.nutrient_id != nutrient.id]
    _check_one_basis([*others, nutrient])
    row = _set_requirement(spec, nutrient, data)
    _touch(spec)
    spec.updated_at = func.now()
    session.flush()
    return row


def delete_requirement(session: Session, spec_id: int, nutrient_code: str) -> None:
    spec = get_specification(session, spec_id)
    _writable(spec)
    row = next((r for r in spec.requirements if r.nutrient.code == nutrient_code), None)
    if row is None:
        raise NotFoundError("This specification has no requirement for that nutrient")
    if spec.status == "approved" and len(spec.requirements) == 1:
        raise _issue("requirements", "An approved specification needs at least one requirement")
    spec.requirements.remove(row)
    _touch(spec)
    spec.updated_at = func.now()
    session.flush()


def copy_specification(session: Session, spec_id: int, data: SpecificationCopy) -> Spec:
    """A draft copy to edit. It keeps the original's source, so it is flagged as user-edited."""
    original = get_specification(session, spec_id)
    name = " ".join(data.name.split())
    if _taken(session, name, data.version):
        raise _name_taken()
    spec = Spec(
        name=name,
        version=data.version,
        feeding_stage_id=original.feeding_stage_id,
        breed_or_strain=original.breed_or_strain,
        data_source_id=original.data_source_id,
        publication_year=original.publication_year,
        status="draft",
        is_user_edited=True,
        notes=original.notes,
    )
    for r in original.requirements:
        spec.requirements.append(
            SpecificationRequirement(
                nutrient=r.nutrient,
                nutrient_id=r.nutrient_id,
                min_value=r.min_value,
                target_value=r.target_value,
                max_value=r.max_value,
                notes=r.notes,
            )
        )
    session.add(spec)
    _flush(session, spec)
    return spec


def uses_of(session: Session, spec_id: int) -> int:
    return (
        session.scalar(
            select(func.count())
            .select_from(Formulation)
            .where(Formulation.specification_id == spec_id)
        )
        or 0
    )


def delete_specification(session: Session, spec_id: int) -> None:
    spec = get_specification(session, spec_id)
    n = uses_of(session, spec_id)
    if n:
        raise ConflictError(
            "A specification used by saved formulations cannot be deleted",
            details=[{"field": "usage", "issue": f"saved formulations: {n}"}],
        )
    session.delete(spec)
    session.flush()


def list_specifications(
    session: Session,
    params: PageParams,
    q: str | None,
    feeding_stage_code: str | None,
    status: str | None,
) -> tuple[list[Spec], int]:
    stmt = select(Spec).join(FeedingStage, Spec.feeding_stage_id == FeedingStage.id)
    if q:
        like = contains_pattern(q)
        stmt = stmt.where(
            Spec.name.ilike(like, escape="\\") | Spec.breed_or_strain.ilike(like, escape="\\")
        )
    if feeding_stage_code:
        stmt = stmt.where(FeedingStage.code == feeding_stage_code)
    if status:
        stmt = stmt.where(Spec.status == status)
    total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = session.scalars(
        stmt.order_by(FeedingStage.sort_order, func.lower(Spec.name), Spec.version, Spec.id)
        .offset(params.offset)
        .limit(params.page_size)
    ).unique()
    return list(rows), total


def _stage_ref(spec: Spec) -> StageRef:
    return StageRef.model_validate(spec.feeding_stage)


def summary(spec: Spec) -> SpecificationSummary:
    return SpecificationSummary(
        id=spec.id,
        name=spec.name,
        version=spec.version,
        feeding_stage=_stage_ref(spec),
        breed_or_strain=spec.breed_or_strain,
        source=SourceRef.model_validate(spec.data_source),
        publication_year=spec.publication_year,
        status=spec.status,  # type: ignore[arg-type]
        is_user_edited=spec.is_user_edited,
        requirement_count=len(spec.requirements),
        digestible_basis=digestible_basis(spec),
        created_at=spec.created_at,
        updated_at=spec.updated_at,
    )


def requirement_out(r: SpecificationRequirement) -> RequirementOut:
    return RequirementOut(
        nutrient_code=r.nutrient.code,
        nutrient_name=r.nutrient.name,
        unit=r.nutrient.unit,
        basis=r.nutrient.basis,
        minimum=r.min_value,
        target=r.target_value,
        maximum=r.max_value,
        notes=r.notes,
    )


def detail(spec: Spec) -> SpecificationDetail:
    ordered = sorted(spec.requirements, key=lambda r: (r.nutrient.display_order, r.nutrient.id))
    return SpecificationDetail(
        **summary(spec).model_dump(),
        notes=spec.notes,
        requirements=[requirement_out(r) for r in ordered],
    )


def reference(spec: Spec) -> SpecificationRef:
    return SpecificationRef(
        id=spec.id,
        name=spec.name,
        version=spec.version,
        status=spec.status,  # type: ignore[arg-type]
        feeding_stage=_stage_ref(spec),
        breed_or_strain=spec.breed_or_strain,
        source_title=spec.data_source.title,
        source_type=spec.data_source.source_type,
        publication_year=spec.publication_year,
        digestible_basis=digestible_basis(spec),
    )


def limits_of(spec: Spec) -> tuple[dict[str, tuple[Decimal | None, Decimal | None]], list[str]]:
    """Checkable (minimum, maximum) pairs by code, and nutrients that have only a target."""
    limits: dict[str, tuple[Decimal | None, Decimal | None]] = {}
    target_only: list[str] = []
    for r in spec.requirements:
        if r.min_value is None and r.max_value is None:
            target_only.append(r.nutrient.name)
        else:
            limits[r.nutrient.code] = (r.min_value, r.max_value)
    return limits, sorted(target_only)
