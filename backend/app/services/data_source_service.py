from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, DomainRuleViolation, NotFoundError
from app.db.models import DataSource, IngredientNutrientValue, NutritionalSpecification
from app.schemas.common import PageParams
from app.schemas.data_source import DataSourceCreate, DataSourceUpdate
from app.services.search import contains_pattern


def check_source_rules(
    source_type: str, lab_name: str | None, publication_year: int | None
) -> None:
    issues: list[dict[str, str]] = []
    if source_type == "laboratory" and not lab_name:
        issues.append({"field": "lab_name", "issue": "Required for a laboratory source"})
    if source_type == "published_reference" and publication_year is None:
        issues.append({"field": "publication_year", "issue": "Required for a published reference"})
    if issues:
        raise DomainRuleViolation("Data source is incomplete", details=issues)


def get_data_source(session: Session, source_id: int) -> DataSource:
    source = session.get(DataSource, source_id)
    if source is None:
        raise NotFoundError("Data source not found")
    return source


def list_data_sources(
    session: Session, params: PageParams, q: str | None, source_type: str | None
) -> tuple[list[DataSource], int]:
    stmt = select(DataSource)
    if q:
        like = contains_pattern(q)
        stmt = stmt.where(
            DataSource.title.ilike(like, escape="\\")
            | DataSource.publisher.ilike(like, escape="\\")
        )
    if source_type:
        stmt = stmt.where(DataSource.source_type == source_type)
    total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = session.scalars(
        stmt.order_by(DataSource.title, DataSource.id).offset(params.offset).limit(params.page_size)
    ).all()
    return list(rows), total


def create_data_source(session: Session, data: DataSourceCreate) -> DataSource:
    check_source_rules(data.source_type, data.lab_name, data.publication_year)
    source = DataSource(**data.model_dump())
    session.add(source)
    session.flush()
    return source


def usage_count(session: Session, source_id: int) -> int:
    return (
        session.scalar(
            select(func.count())
            .select_from(IngredientNutrientValue)
            .where(IngredientNutrientValue.data_source_id == source_id)
        )
        or 0
    )


def specification_count(session: Session, source_id: int) -> int:
    return (
        session.scalar(
            select(func.count())
            .select_from(NutritionalSpecification)
            .where(NutritionalSpecification.data_source_id == source_id)
        )
        or 0
    )


def update_data_source(session: Session, source_id: int, data: DataSourceUpdate) -> DataSource:
    source = get_data_source(session, source_id)
    changes = data.model_dump(exclude_unset=True)
    new_type = changes.get("source_type", source.source_type)
    if new_type != source.source_type and (
        usage_count(session, source_id) > 0 or specification_count(session, source_id) > 0
    ):
        raise ConflictError(
            "The type of a source that is in use cannot be changed",
            details=[{"field": "source_type", "issue": "Values already reference this source"}],
        )
    check_source_rules(
        new_type,
        changes.get("lab_name", source.lab_name),
        changes.get("publication_year", source.publication_year),
    )
    for key, value in changes.items():
        setattr(source, key, value)
    session.flush()
    return source


def delete_data_source(session: Session, source_id: int) -> None:
    source = get_data_source(session, source_id)
    n = usage_count(session, source_id)
    specs = specification_count(session, source_id)
    if n or specs:
        raise ConflictError(
            "Data source is used by nutrient values or specifications and cannot be deleted",
            details=[
                {"field": "usage", "issue": f"{label}: {count}"}
                for label, count in (("nutrient values", n), ("specifications", specs))
                if count
            ],
        )
    session.delete(source)
    session.flush()
