from datetime import date
from decimal import Decimal as D
from typing import Any

import pytest

from app.domain.comparison import compare_formulations
from app.domain.comparison.engine import Candidate


def cand(i: int, cost: str | None, **kw: Any) -> Candidate:
    base: dict[str, Any] = {
        "id": i,
        "name": f"F{i}",
        "adequacy_status": "meets",
        "currency_code": "MWK",
        "cost_per_kg": None if cost is None else D(cost),
        "batch_kg": D("100"),
        "price_date": date(2026, 1, 1),
        "transport_included": False,
        "specification_id": 1,
        "specification_name": "Spec",
        "feeding_stage": "Starter",
    }
    base.update(kw)
    return Candidate(**base)


def ids(rows: Any) -> list[int]:
    return [r.candidate.id for r in rows]


def test_ranks_by_cost_per_kg_with_differences_and_bag_costs() -> None:
    result = compare_formulations([cand(1, "800"), cand(2, "710.005"), cand(3, "750")])
    assert ids(result.rows) == [2, 3, 1]
    assert [r.rank for r in result.rows] == [1, 2, 3]
    assert result.cheapest_id == 2
    cheapest, middle, dearest = result.rows
    assert cheapest.difference_per_kg == 0 and cheapest.difference_pct == 0
    assert middle.difference_per_kg == D("39.995") and middle.difference_pct == D("5.6")
    assert dearest.difference_pct == D("12.7")
    assert cheapest.cost_per_50kg == D("35500.25") and cheapest.cost_per_100kg == D("71000.50")
    assert result.notes == []


def test_equal_costs_share_a_rank_and_input_order_does_not_matter() -> None:
    a = compare_formulations([cand(2, "700"), cand(1, "700"), cand(3, "710")])
    b = compare_formulations([cand(3, "710"), cand(1, "700"), cand(2, "700")])
    assert ids(a.rows) == ids(b.rows) == [1, 2, 3]
    assert [r.rank for r in a.rows] == [1, 1, 3]
    assert a.cheapest_id == 1


@pytest.mark.parametrize(
    ("status", "code"),
    [
        ("fails", "not_meeting_constraints"),
        ("incomplete_data", "incomplete_data"),
        ("not_assessed", "not_assessed"),
    ],
)
def test_a_formulation_that_does_not_meet_its_constraints_is_never_ranked(
    status: str, code: str
) -> None:
    result = compare_formulations([cand(1, "100", adequacy_status=status), cand(2, "900")])
    assert ids(result.rows) == [2, 1]
    assert result.rows[0].rank == 1 and result.cheapest_id == 2
    out = result.rows[1]
    assert out.rank is None and out.difference_per_kg is None and out.difference_pct is None
    assert [i.code for i in out.issues] == [code]
    assert out.cost_per_100kg == D("10000.00")  # the cost is still shown
    assert "Fewer than two" in result.notes[0]


def test_unknown_cost_is_not_ranked_and_not_zero() -> None:
    result = compare_formulations([cand(1, None), cand(2, "500")])
    row = next(r for r in result.rows if r.candidate.id == 1)
    assert row.rank is None and row.cost_per_50kg is None and row.cost_per_100kg is None
    assert [i.code for i in row.issues] == ["no_cost"]


def test_different_currencies_are_never_ranked() -> None:
    result = compare_formulations([cand(1, "700"), cand(2, "1", currency_code="USD")])
    assert all(r.rank is None for r in result.rows) and result.cheapest_id is None
    assert all([i.code for i in r.issues] == ["mixed_currencies"] for r in result.rows)
    assert any("different currencies" in n for n in result.notes)


def test_a_failing_formulation_in_another_currency_does_not_block_ranking() -> None:
    result = compare_formulations(
        [cand(1, "700"), cand(2, "710"), cand(3, "1", currency_code="USD", adequacy_status="fails")]
    )
    assert [r.rank for r in result.rows] == [1, 2, None]


def test_differences_that_weaken_the_comparison_are_reported() -> None:
    result = compare_formulations(
        [
            cand(1, "700"),
            cand(
                2,
                "710",
                specification_id=2,
                feeding_stage="Grower",
                transport_included=True,
                price_date=date(2026, 2, 1),
                batch_kg=D("200"),
            ),
        ]
    )
    text = " ".join(result.notes)
    for part in ("specifications", "feeding stages", "transport", "different dates", "per kg"):
        assert part in text
