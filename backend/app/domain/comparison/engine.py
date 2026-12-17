"""Cost comparison of saved formulations.

Rules (docs/FORMULATION_METHODOLOGY.md section 4c):

1. Only a formulation that *meets* its nutritional constraints and has a complete cost is
   compared on cost. Any other formulation is listed with the reason and never ranked, so a feed
   that fails its requirements can never look like the cheapest one.
2. Cost is compared per kg, so different batch sizes can be compared. Costs in different
   currencies are never converted: if the comparable formulations use more than one currency, none
   is ranked.
3. Equal cost per kg shares a rank. The difference from the cheapest is given per kg and as a
   percentage (1 decimal, half up). Costs per 50 kg and 100 kg are cost per kg x 50 or 100, rounded
   to 0.01 at the end.
4. Differences that make a cost comparison less meaningful are reported as notes, never hidden:
   different specifications, feeding stages, price dates, transport basis or batch sizes.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

_CENT = Decimal("0.01")
_TENTH = Decimal("0.1")
_BLOCKING_STATUS = {
    "fails": ("not_meeting_constraints", "Does not meet its nutritional constraints"),
    "incomplete_data": ("incomplete_data", "Nutrient data is incomplete, so adequacy is unknown"),
    "not_assessed": ("not_assessed", "Was not checked against any nutritional constraints"),
}


@dataclass(frozen=True)
class Candidate:
    id: int
    name: str
    adequacy_status: str
    currency_code: str
    cost_per_kg: Decimal | None
    batch_kg: Decimal
    price_date: date
    transport_included: bool
    specification_id: int | None
    specification_name: str | None
    feeding_stage: str | None


@dataclass(frozen=True)
class Issue:
    code: str
    message: str


@dataclass(frozen=True)
class Compared:
    candidate: Candidate
    rank: int | None
    cost_per_50kg: Decimal | None
    cost_per_100kg: Decimal | None
    difference_per_kg: Decimal | None
    difference_pct: Decimal | None
    issues: list[Issue] = field(default_factory=list)


@dataclass(frozen=True)
class Comparison:
    rows: list[Compared]
    cheapest_id: int | None
    notes: list[str]


def _round(value: Decimal, step: Decimal) -> Decimal:
    return value.quantize(step, rounding=ROUND_HALF_UP)


def _issues(c: Candidate) -> list[Issue]:
    found: list[Issue] = []
    if c.adequacy_status in _BLOCKING_STATUS:
        code, message = _BLOCKING_STATUS[c.adequacy_status]
        found.append(Issue(code, message))
    if c.cost_per_kg is None:
        found.append(Issue("no_cost", "Cost is unknown because an ingredient had no price"))
    return found


def _varies(values: Sequence[object]) -> bool:
    return len(set(values)) > 1


def compare_formulations(candidates: Sequence[Candidate]) -> Comparison:
    issues = {c.id: _issues(c) for c in candidates}
    comparable = [c for c in candidates if not issues[c.id] and c.cost_per_kg is not None]
    mixed_currency = _varies([c.currency_code for c in comparable])
    if mixed_currency:
        for c in comparable:
            issues[c.id].append(
                Issue("mixed_currencies", "Costs are in different currencies and are not converted")
            )
        ranked: list[Candidate] = []
    else:
        ranked = comparable

    best = min((c.cost_per_kg for c in ranked if c.cost_per_kg is not None), default=None)
    rows: list[Compared] = []
    for c in candidates:
        cost = c.cost_per_kg
        is_ranked = c in ranked and cost is not None and best is not None
        rank = diff = pct = None
        if is_ranked and cost is not None and best is not None:
            rank = 1 + sum(1 for o in ranked if o.cost_per_kg is not None and o.cost_per_kg < cost)
            diff = cost - best
            pct = _round(diff / best * 100, _TENTH)
        rows.append(
            Compared(
                candidate=c,
                rank=rank,
                cost_per_50kg=_round(cost * 50, _CENT) if cost is not None else None,
                cost_per_100kg=_round(cost * 100, _CENT) if cost is not None else None,
                difference_per_kg=diff,
                difference_pct=pct,
                issues=issues[c.id],
            )
        )
    rows.sort(
        key=lambda r: (
            r.rank is None,
            r.rank if r.rank is not None else 0,
            r.candidate.cost_per_kg if r.candidate.cost_per_kg is not None else Decimal(0),
            r.candidate.id,
        )
    )

    notes: list[str] = []
    n_ranked = sum(1 for r in rows if r.rank is not None)
    if mixed_currency:
        notes.append("The formulations use different currencies, so none could be ranked.")
    elif n_ranked < 2:
        notes.append("Fewer than two formulations can be compared on cost.")
    if _varies([c.specification_id for c in candidates]):
        notes.append(
            "The formulations use different nutritional specifications. A cheaper formulation "
            "may simply be held to a lower requirement."
        )
    if _varies([c.feeding_stage for c in candidates]):
        notes.append("The formulations are for different feeding stages.")
    if _varies([c.transport_included for c in candidates]):
        notes.append("Some costs include transport and some do not.")
    if _varies([c.price_date for c in candidates]):
        notes.append("The costs use prices from different dates.")
    if _varies([c.batch_kg for c in candidates]):
        notes.append("The batch sizes differ; costs are compared per kg.")
    cheapest = next((r.candidate.id for r in rows if r.rank == 1), None)
    return Comparison(rows=rows, cheapest_id=cheapest, notes=notes)
