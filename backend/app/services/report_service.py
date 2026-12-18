"""Formulation report content (Phase 9A). Read-only: it restates the saved record.

Every figure in the report (quantities, prices, nutrient values, costs, adequacy) is the one
stored when the formulation was saved. Only the specification details and the data sources are
read as they are recorded now, and the report says so when they changed after saving.
"""

from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import DataSource, Nutrient, NutritionalSpecification, Species
from app.domain.report import (
    NOTICE,
    NoteFacts,
    NutrientLine,
    adequacy_statement,
    bag_costs,
    report_notes,
    source_type_label,
    status_label,
    unit_label,
    verification_label,
    weakest_verification,
)
from app.schemas.formulation import FormulationDetail
from app.schemas.report import (
    ReportAdequacy,
    ReportCost,
    ReportDocument,
    ReportIngredient,
    ReportIngredientSources,
    ReportNutrient,
    ReportSource,
    ReportSourcedValue,
    ReportSpecification,
)
from app.services import formulation_service, specification_service
from app.services.calculation_service import load_selected_values

# A saved formulation does not record its species; the evaluation default is used, as it was
# when the formulation was saved through the API.
SPECIES_CODE = "poultry"


def _specification(
    session: Session, detail: FormulationDetail
) -> tuple[ReportSpecification | None, NutritionalSpecification | None]:
    if detail.specification_id is None:
        return None, None
    spec = specification_service.get_specification(session, detail.specification_id)
    source: DataSource = spec.data_source
    return (
        ReportSpecification(
            id=spec.id,
            name=spec.name,
            version=spec.version,
            saved_as=detail.specification_name,
            status=spec.status,
            feeding_stage=spec.feeding_stage.name,
            breed_or_strain=spec.breed_or_strain,
            source_title=source.title,
            source_type=source.source_type,
            source_type_label=source_type_label(source.source_type),
            publisher=source.publisher,
            publication_year=spec.publication_year,
            edition=source.edition,
            digestible_basis=specification_service.digestible_basis(spec),
            is_user_edited=spec.is_user_edited,
            changed_since_saved=spec.updated_at > detail.updated_at,
        ),
        spec,
    )


def _sources(
    session: Session, detail: FormulationDetail
) -> tuple[list[ReportSource], list[ReportIngredientSources]]:
    """The selected value of each nutrient for each ingredient, with its source, as recorded now."""
    codes = [n.nutrient_code for n in detail.nutrients]
    nutrients = list(session.scalars(select(Nutrient).where(Nutrient.code.in_(codes))))
    species = session.scalar(select(Species).where(Species.code == SPECIES_CODE))
    ingredient_ids = [i.ingredient_id for i in detail.ingredients]
    values = (
        load_selected_values(session, ingredient_ids, nutrients, species.id)
        if species is not None and nutrients
        else {}
    )
    order = {n.id: (n.display_order, n.id) for n in nutrients}
    sources: dict[int, ReportSource] = {}
    per_ingredient: list[ReportIngredientSources] = []
    for line in detail.ingredients:
        rows = sorted(
            (v for (i, _), v in values.items() if i == line.ingredient_id),
            key=lambda v: order[v.nutrient_id],
        )
        entries: list[ReportSourcedValue] = []
        for v in rows:
            s = v.data_source
            sources.setdefault(
                s.id,
                ReportSource(
                    id=s.id,
                    source_type=s.source_type,
                    source_type_label=source_type_label(s.source_type),
                    title=s.title,
                    publisher=s.publisher,
                    publication_year=s.publication_year,
                    edition=s.edition,
                    url=s.url,
                    lab_name=s.lab_name,
                    sample_reference=s.sample_reference,
                ),
            )
            entries.append(
                ReportSourcedValue(
                    nutrient_code=v.nutrient.code,
                    nutrient_name=v.nutrient.name,
                    unit=v.nutrient.unit,
                    unit_label=unit_label(v.nutrient.unit),
                    value=v.value,
                    source_id=s.id,
                    verification_status=v.verification_status,  # type: ignore[arg-type]
                    verification_label=verification_label(v.verification_status) or "",
                    analysis_date=v.analysis_date,
                    changed_since_saved=v.updated_at > detail.updated_at,
                )
            )
        per_ingredient.append(
            ReportIngredientSources(
                ingredient_id=line.ingredient_id, name=line.name, values=entries
            )
        )
    return sorted(sources.values(), key=lambda s: s.id), per_ingredient


def build_report(
    session: Session, formulation_id: int, today: date | None = None
) -> ReportDocument:
    detail = formulation_service.read_formulation(session, formulation_id)
    specification, spec = _specification(session, detail)
    data_sources, ingredient_sources = _sources(session, detail)

    lines = [
        NutrientLine(
            code=n.nutrient_code,
            name=n.nutrient_name,
            unit=n.unit,
            value=n.value,
            minimum=n.minimum,
            maximum=n.maximum,
            status=n.status,
        )
        for n in detail.nutrients
    ]
    adequacy = adequacy_statement(detail.adequacy_status, lines)

    missing_price = [i.name for i in detail.ingredients if i.price_per_kg is None]
    per_50, per_100 = bag_costs(detail.cost_per_kg)
    cost = ReportCost(
        status="complete" if detail.cost_per_kg is not None and not missing_price else "incomplete",
        currency=detail.currency,
        total=detail.total_cost,
        per_kg=detail.cost_per_kg,
        per_50kg=per_50,
        per_100kg=per_100,
        missing_price_ingredients=missing_price,
    )

    notes = report_notes(
        NoteFacts(
            has_specification=specification is not None,
            specification_status=specification.status if specification else None,
            specification_user_edited=bool(spec and spec.is_user_edited),
            specification_changed_since_saved=bool(
                specification and specification.changed_since_saved
            ),
            values_changed_since_saved=any(
                v.changed_since_saved for i in ingredient_sources for v in i.values
            ),
            weakest_verification=weakest_verification(
                [n.lowest_verification for n in detail.nutrients]
            ),
            missing_price_ingredients=missing_price,
            ingredients_without_values=[i.name for i in ingredient_sources if not i.values],
        )
    )

    return ReportDocument(
        formulation_id=detail.id,
        name=detail.name,
        description=detail.description,
        method=detail.method,
        generated_on=today or datetime.now(UTC).date(),
        saved_at=detail.updated_at,
        feeding_stage=detail.feeding_stage,
        batch_size_kg=detail.batch_size_kg,
        currency=detail.currency,
        price_date=detail.price_date,
        transport_included=detail.transport_included,
        specification=specification,
        ingredients=[
            ReportIngredient(
                ingredient_id=i.ingredient_id,
                name=i.name,
                quantity_kg=i.quantity_kg,
                inclusion_pct=i.inclusion_pct,
                price_per_kg=i.price_per_kg,
                supplier_name=i.supplier_name,
            )
            for i in detail.ingredients
        ],
        nutrients=[
            ReportNutrient(
                nutrient_code=n.nutrient_code,
                nutrient_name=n.nutrient_name,
                unit=n.unit,
                unit_label=unit_label(n.unit),
                value=n.value,
                minimum=n.minimum,
                maximum=n.maximum,
                status=n.status,
                status_label=status_label(n.status),
                missing_ingredients=n.missing_ingredients,
                lowest_verification=n.lowest_verification,
                lowest_verification_label=verification_label(n.lowest_verification),
            )
            for n in detail.nutrients
        ],
        adequacy=ReportAdequacy(
            status=adequacy.status,  # type: ignore[arg-type]
            label=adequacy.label,
            statement=adequacy.statement,
            not_met=adequacy.not_met,
            data_missing=adequacy.data_missing,
        ),
        cost=cost,
        data_sources=data_sources,
        ingredient_sources=ingredient_sources,
        notes=notes,
        notice=NOTICE,
    )
