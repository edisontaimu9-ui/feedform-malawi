from collections.abc import Sequence
from datetime import date
from decimal import Decimal as D
from typing import Any

import pytest

from app.domain.pricing import ComparedOffer, Offer, cheapest_supplier, compare_offers


def offer(pid: int, price: str, transport: str = "0", **kw: Any) -> Offer:
    base: dict[str, Any] = {
        "price_id": pid,
        "supplier_id": pid * 10,
        "supplier_name": f"S{pid}",
        "supplier_active": True,
        "price_per_kg": D(price),
        "transport_cost_per_kg": D(transport),
        "availability_status": "available",
        "min_order_kg": None,
        "available_quantity_kg": None,
        "effective_from": date(2026, 1, 1),
    }
    base.update(kw)
    return Offer(**base)


def ids(rows: Sequence[ComparedOffer]) -> list[int]:
    return [r.offer.price_id for r in rows]


def test_ranks_cheapest_first_with_differences() -> None:
    rows = compare_offers(
        [offer(1, "600"), offer(2, "500"), offer(3, "550")], include_transport=False
    )
    assert ids(rows) == [2, 3, 1]
    assert [r.rank for r in rows] == [1, 2, 3]
    assert rows[0].difference_per_kg == 0 and rows[0].difference_pct == 0
    assert rows[1].difference_per_kg == D("50") and rows[1].difference_pct == D("10.0")
    assert rows[2].difference_pct == D("20.0")


def test_transport_can_change_the_cheapest() -> None:
    offers = [offer(1, "500", "80"), offer(2, "540", "10")]
    assert cheapest_supplier(offers, include_transport=False) == 10
    assert cheapest_supplier(offers, include_transport=True) == 20
    rows = compare_offers(offers, include_transport=True)
    assert rows[0].comparison_price_per_kg == D("550")
    assert rows[0].delivered_price_per_kg == D("550")
    assert rows[1].comparison_price_per_kg == D("580")
    assert rows[1].transport_share_pct == D("13.8")


def test_equal_prices_share_a_rank_and_order_is_stable() -> None:
    a = compare_offers([offer(2, "500"), offer(1, "500"), offer(3, "510")], include_transport=False)
    b = compare_offers([offer(3, "510"), offer(1, "500"), offer(2, "500")], include_transport=False)
    assert ids(a) == ids(b) == [1, 2, 3]
    assert [r.rank for r in a] == [1, 1, 3]
    assert cheapest_supplier([offer(2, "500"), offer(1, "500")], include_transport=False) == 10


@pytest.mark.parametrize(
    ("kw", "code"),
    [
        ({"supplier_active": False}, "supplier_inactive"),
        ({"availability_status": "unavailable"}, "marked_unavailable"),
    ],
)
def test_ruled_out_offers_are_listed_last_and_never_ranked(kw: dict[str, Any], code: str) -> None:
    rows = compare_offers([offer(1, "100", **kw), offer(2, "900")], include_transport=False)
    assert ids(rows) == [2, 1]
    assert rows[0].rank == 1 and rows[1].rank is None
    assert rows[1].difference_per_kg is None and rows[1].difference_pct is None
    assert [i.code for i in rows[1].issues] == [code] and rows[1].issues[0].blocking


def test_limited_is_a_note_not_a_block() -> None:
    rows = compare_offers([offer(1, "100", availability_status="limited")], include_transport=False)
    assert rows[0].rank == 1
    assert [(i.code, i.blocking) for i in rows[0].issues] == [("limited_availability", False)]


def test_quantity_checks_minimum_order_and_available_quantity() -> None:
    offers = [
        offer(1, "100", min_order_kg=D("500")),
        offer(2, "110", available_quantity_kg=D("200")),
        offer(3, "120", min_order_kg=D("100"), available_quantity_kg=D("1000")),
        offer(4, "130"),
    ]
    rows = compare_offers(offers, include_transport=False, quantity_kg=D("300"))
    by_id = {r.offer.price_id: r for r in rows}
    assert by_id[1].rank is None and by_id[1].issues[0].code == "below_minimum_order"
    assert by_id[2].rank is None and by_id[2].issues[0].code == "quantity_exceeds_available"
    assert by_id[3].rank == 1 and by_id[3].issues == []
    assert by_id[4].rank == 2
    assert [i.code for i in by_id[4].issues] == ["available_quantity_not_recorded"]
    assert not by_id[4].issues[0].blocking
    # Without a quantity nothing about quantity is checked.
    plain = compare_offers(offers, include_transport=False)
    assert all(r.rank is not None and r.issues == [] and r.total_cost is None for r in plain)


def test_total_cost_is_exact_then_rounded_once() -> None:
    rows = compare_offers(
        [offer(1, "333.3333", "0.3333")], include_transport=True, quantity_kg=D("7.5")
    )
    # 333.6666 x 7.5 = 2502.4995 -> 2502.50
    assert rows[0].total_cost == D("2502.50")
    no_transport = compare_offers(
        [offer(1, "333.3333", "0.3333")], include_transport=False, quantity_kg=D("7.5")
    )
    assert no_transport[0].total_cost == D("2500.00")  # 2499.99975


def test_nothing_rankable_and_empty_input() -> None:
    rows = compare_offers([offer(1, "100", supplier_active=False)], include_transport=False)
    assert rows[0].rank is None
    assert (
        cheapest_supplier([offer(1, "100", supplier_active=False)], include_transport=False) is None
    )
    assert compare_offers([], include_transport=True) == []


@pytest.mark.parametrize("q", [D("0"), D("-1")])
def test_quantity_must_be_positive(q: D) -> None:
    with pytest.raises(ValueError):
        compare_offers([offer(1, "100")], include_transport=False, quantity_kg=q)
