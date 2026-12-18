"""What a formulation report says, and the arithmetic behind its cost lines.

Rules (docs/FORMULATION_METHODOLOGY.md section 4e):

1. A report restates what was saved with the formulation. It never recalculates a nutrient
   value, a price or a cost per kg, so a report can never disagree with the saved record.
2. Cost per 50 kg and per 100 kg are cost per kg x 50 or 100, rounded half up to 0.01 at the end,
   exactly as in the formulation comparison (section 4c).
3. "Meets" is worded as meeting the limits the formulation was checked against, never as
   "nutritionally complete" or "safe". Missing data and unmet limits are named, not summarised.
4. Notes state facts that weaken the report (a draft or changed specification, values changed
   after saving, estimated values, an incomplete cost). They are never hidden or softened.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

_CENT = Decimal("0.01")

NOTICE = (
    "This report restates a saved formulation. A mathematically feasible formulation is not "
    "automatically safe or suitable for commercial feeding, and 'meets' covers only the limits "
    "listed here. Check the data sources and verification status, and obtain professional review "
    "before commercial production or feeding."
)

_STATUS_LABELS = {
    "meets": "Meets requirement",
    "below_min": "Below minimum",
    "above_max": "Above maximum",
    "no_requirement": "No requirement set",
    "missing_data": "Missing nutritional data",
}
_VERIFICATION_LABELS = {
    "verified": "Verified",
    "unverified": "Unverified",
    "estimated": "Estimated",
}
_SOURCE_TYPE_LABELS = {
    "laboratory": "Laboratory analysis",
    "published_reference": "Published reference",
    "supplier_provided": "Supplier-provided",
    "user_estimate": "User estimate",
}
# Same labels as the screens (frontend/src/utils/format.ts).
_UNIT_LABELS = {
    "pct": "%",
    "kcal_per_kg": "kcal/kg",
    "mj_per_kg": "MJ/kg",
    "mg_per_kg": "mg/kg",
    "iu_per_kg": "IU/kg",
}
_ADEQUACY_LABELS = {
    "meets": "Meets its constraints",
    "fails": "Does not meet its constraints",
    "incomplete_data": "Adequacy unknown: nutrient data incomplete",
    "not_assessed": "Not assessed",
}
# Least reliable first.
_VERIFICATION_RANK = {"estimated": 0, "unverified": 1, "verified": 2}


@dataclass(frozen=True)
class NutrientLine:
    code: str
    name: str
    unit: str
    value: Decimal | None
    minimum: Decimal | None
    maximum: Decimal | None
    status: str


@dataclass(frozen=True)
class Adequacy:
    status: str
    label: str
    statement: str
    not_met: list[str] = field(default_factory=list)
    data_missing: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class NoteFacts:
    has_specification: bool
    specification_status: str | None
    specification_user_edited: bool
    specification_changed_since_saved: bool
    values_changed_since_saved: bool
    weakest_verification: str | None
    missing_price_ingredients: Sequence[str]
    ingredients_without_values: Sequence[str]


def unit_label(unit: str) -> str:
    return _UNIT_LABELS.get(unit, unit)


def status_label(status: str) -> str:
    return _STATUS_LABELS.get(status, status)


def verification_label(status: str | None) -> str | None:
    return None if status is None else _VERIFICATION_LABELS.get(status, status)


def source_type_label(source_type: str) -> str:
    return _SOURCE_TYPE_LABELS.get(source_type, source_type)


def weakest_verification(statuses: Sequence[str | None]) -> str | None:
    """The least reliable status among those given (estimated < unverified < verified)."""
    known = [s for s in statuses if s is not None]
    if not known:
        return None
    return min(known, key=lambda s: _VERIFICATION_RANK.get(s, -1))


def _round(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_HALF_UP)


def bag_costs(cost_per_kg: Decimal | None) -> tuple[Decimal | None, Decimal | None]:
    """Cost of a 50 kg bag and of a 100 kg batch, or (None, None) when the cost is unknown."""
    if cost_per_kg is None:
        return None, None
    return _round(cost_per_kg * 50), _round(cost_per_kg * 100)


def _plain(value: Decimal) -> str:
    return format(value.normalize(), "f")


def _breach(n: NutrientLine) -> str:
    symbol = unit_label(n.unit)
    unit = f" {symbol}" if symbol else ""
    value = "unknown" if n.value is None else f"{_plain(n.value)}{unit}"
    if n.status == "below_min" and n.minimum is not None:
        return f"{n.name}: {value} is below the minimum of {_plain(n.minimum)}{unit}"
    if n.status == "above_max" and n.maximum is not None:
        return f"{n.name}: {value} is above the maximum of {_plain(n.maximum)}{unit}"
    return f"{n.name}: {n.status}"


def adequacy_statement(status: str, nutrients: Sequence[NutrientLine]) -> Adequacy:
    """The adequacy status in plain words, with the nutrients behind it."""
    not_met = [_breach(n) for n in nutrients if n.status in ("below_min", "above_max")]
    # A nutrient with no limit does not affect adequacy, so its missing data is not listed here.
    data_missing = [
        n.name
        for n in nutrients
        if n.status == "missing_data" and (n.minimum is not None or n.maximum is not None)
    ]
    if status == "meets":
        checked = sum(1 for n in nutrients if n.status == "meets")
        statement = (
            f"Meets the {checked} nutritional limit(s) it was checked against. This covers only "
            "those limits: it does not mean the feed is nutritionally complete or safe to feed."
        )
    elif status == "fails":
        statement = "Does not meet its nutritional constraints."
    elif status == "incomplete_data":
        statement = (
            "Adequacy cannot be confirmed because nutrient data is missing for a nutrient "
            "that has a limit."
        )
    elif status == "not_assessed":
        statement = (
            "Not checked against any nutritional constraints, so nothing can be said about "
            "its adequacy."
        )
    else:
        statement = f"Adequacy status: {status}."
    return Adequacy(
        status=status,
        label=_ADEQUACY_LABELS.get(status, status),
        statement=statement,
        not_met=not_met if status == "fails" else [],
        data_missing=data_missing if status == "incomplete_data" else [],
    )


def _names(items: Sequence[str]) -> str:
    return ", ".join(items)


def report_notes(facts: NoteFacts) -> list[str]:
    """Facts that weaken what the report shows, each stated once."""
    notes: list[str] = []
    if not facts.has_specification:
        notes.append("This formulation is not linked to a nutritional specification.")
    elif facts.specification_status == "draft":
        notes.append("The specification used is a draft, not an approved one.")
    elif facts.specification_status == "archived":
        notes.append("The specification used is archived.")
    if facts.has_specification and facts.specification_user_edited:
        notes.append("The specification used was edited after it was approved.")
    if facts.specification_changed_since_saved:
        notes.append(
            "The specification was changed after this formulation was saved. The requirements "
            "shown are the limits it was checked against when it was saved."
        )
    if facts.values_changed_since_saved:
        notes.append(
            "Some nutrient values or their sources were changed after this formulation was "
            "saved. The nutrient figures are those calculated when it was saved; the sources "
            "listed are as recorded now."
        )
    if facts.weakest_verification == "estimated":
        notes.append("Some nutrient figures rest on estimated values.")
    elif facts.weakest_verification == "unverified":
        notes.append("Some nutrient figures rest on unverified values.")
    if facts.ingredients_without_values:
        notes.append(
            "No sourced nutrient values are recorded for: "
            f"{_names(facts.ingredients_without_values)}."
        )
    if facts.missing_price_ingredients:
        missing = _names(facts.missing_price_ingredients)
        notes.append(f"The cost is incomplete: no price was recorded for {missing}.")
    return notes
