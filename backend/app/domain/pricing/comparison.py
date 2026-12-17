"""Compare the prices different suppliers quote for one ingredient.

Rules (docs/FORMULATION_METHODOLOGY.md, price comparison):

1. Every offer is in the same currency and in effect on the same date; the caller guarantees it.
   Currencies are never converted.
2. The comparison price is the price per kg, plus transport per kg when transport is included.
3. An offer is *ranked* only when nothing rules it out. An offer is ruled out when its supplier is
   inactive, it is marked unavailable, or (only when a purchase quantity is given) the quantity is
   below the minimum order or above the quantity the supplier has available. Ruled-out offers are
   still listed, with the reason, and are never ranked.
4. A recorded "limited" availability, or a missing available quantity when a purchase quantity is
   given, does not rule an offer out. It is reported as a note.
5. Equal comparison prices share a rank. Rank 1 is the cheapest ranked offer.
6. The total for a purchase quantity is exact (comparison price x kg) and rounded to 0.01 only at
   the end.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

_CENT = Decimal("0.01")
_TENTH = Decimal("0.1")

BLOCKING = (
    "supplier_inactive",
    "marked_unavailable",
    "below_minimum_order",
    "quantity_exceeds_available",
)


@dataclass(frozen=True)
class Offer:
    price_id: int
    supplier_id: int
    supplier_name: str
    supplier_active: bool
    price_per_kg: Decimal
    transport_cost_per_kg: Decimal
    availability_status: Literal["available", "limited", "unavailable"]
    min_order_kg: Decimal | None
    available_quantity_kg: Decimal | None
    effective_from: date


@dataclass(frozen=True)
class Issue:
    code: str
    message: str
    blocking: bool


@dataclass(frozen=True)
class ComparedOffer:
    offer: Offer
    comparison_price_per_kg: Decimal
    delivered_price_per_kg: Decimal
    transport_share_pct: Decimal
    rank: int | None
    difference_per_kg: Decimal | None
    difference_pct: Decimal | None
    total_cost: Decimal | None
    issues: list[Issue] = field(default_factory=list)


def _issues(offer: Offer, quantity_kg: Decimal | None) -> list[Issue]:
    found: list[Issue] = []
    if not offer.supplier_active:
        found.append(Issue("supplier_inactive", "Supplier is inactive", True))
    if offer.availability_status == "unavailable":
        found.append(Issue("marked_unavailable", "Marked unavailable", True))
    elif offer.availability_status == "limited":
        found.append(Issue("limited_availability", "Marked as limited availability", False))
    if quantity_kg is not None:
        if offer.min_order_kg is not None and quantity_kg < offer.min_order_kg:
            found.append(
                Issue(
                    "below_minimum_order",
                    f"Quantity is below the minimum order of {offer.min_order_kg:f} kg",
                    True,
                )
            )
        if offer.available_quantity_kg is None:
            found.append(
                Issue("available_quantity_not_recorded", "Available quantity not recorded", False)
            )
        elif quantity_kg > offer.available_quantity_kg:
            found.append(
                Issue(
                    "quantity_exceeds_available",
                    f"Only {offer.available_quantity_kg:f} kg available",
                    True,
                )
            )
    return found


def _round(value: Decimal, step: Decimal) -> Decimal:
    return value.quantize(step, rounding=ROUND_HALF_UP)


def compare_offers(
    offers: Sequence[Offer],
    *,
    include_transport: bool,
    quantity_kg: Decimal | None = None,
) -> list[ComparedOffer]:
    """Rank the offers. Ranked offers come first (cheapest first), then ruled-out ones; ties and
    ruled-out offers are ordered by price then record id, so the result never depends on input
    order."""
    if quantity_kg is not None and quantity_kg <= 0:
        raise ValueError("quantity_kg must be greater than zero")

    def comparison_price(o: Offer) -> Decimal:
        return o.price_per_kg + (o.transport_cost_per_kg if include_transport else Decimal(0))

    issue_map = {o.price_id: _issues(o, quantity_kg) for o in offers}
    eligible = [o for o in offers if not any(i.blocking for i in issue_map[o.price_id])]
    best = min((comparison_price(o) for o in eligible), default=None)

    rows: list[ComparedOffer] = []
    for o in offers:
        price = comparison_price(o)
        delivered = o.price_per_kg + o.transport_cost_per_kg
        is_ranked = o in eligible
        rank = 1 + sum(1 for e in eligible if comparison_price(e) < price) if is_ranked else None
        diff = diff_pct = None
        if is_ranked and best is not None:
            diff = price - best
            diff_pct = _round(diff / best * 100, _TENTH)
        rows.append(
            ComparedOffer(
                offer=o,
                comparison_price_per_kg=price,
                delivered_price_per_kg=delivered,
                transport_share_pct=_round(o.transport_cost_per_kg / delivered * 100, _TENTH),
                rank=rank,
                difference_per_kg=diff,
                difference_pct=diff_pct,
                total_cost=_round(price * quantity_kg, _CENT) if quantity_kg is not None else None,
                issues=issue_map[o.price_id],
            )
        )
    rows.sort(
        key=lambda r: (
            r.rank is None,
            r.rank if r.rank is not None else 0,
            r.comparison_price_per_kg,
            r.offer.price_id,
        )
    )
    return rows


def cheapest_supplier(
    offers: Sequence[Offer], *, include_transport: bool, quantity_kg: Decimal | None = None
) -> int | None:
    """Supplier id of the lowest-priced ranked offer (the older record wins a tie), or None."""
    ranked = [
        r
        for r in compare_offers(
            offers, include_transport=include_transport, quantity_kg=quantity_kg
        )
        if r.rank == 1
    ]
    return ranked[0].offer.supplier_id if ranked else None
