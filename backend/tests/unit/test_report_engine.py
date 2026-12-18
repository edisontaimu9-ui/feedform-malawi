"""Report wording and arithmetic. All figures are invented and calculated by hand."""

from datetime import date
from decimal import Decimal as D

import pytest

from app.domain.comparison import Candidate, compare_formulations
from app.domain.report import (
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


def line(code: str = "cp", status: str = "meets", **kw: object) -> NutrientLine:
    base: dict[str, object] = {
        "code": code,
        "name": "Crude protein",
        "unit": "pct",
        "value": D("20.1"),
        "minimum": D("20"),
        "maximum": None,
        "status": status,
    }
    base.update(kw)
    return NutrientLine(**base)  # type: ignore[arg-type]


def facts(**kw: object) -> NoteFacts:
    base: dict[str, object] = {
        "has_specification": True,
        "specification_status": "approved",
        "specification_user_edited": False,
        "specification_changed_since_saved": False,
        "values_changed_since_saved": False,
        "weakest_verification": "verified",
        "missing_price_ingredients": [],
        "ingredients_without_values": [],
    }
    base.update(kw)
    return NoteFacts(**base)  # type: ignore[arg-type]


# ---- cost per bag and per batch ----


@pytest.mark.parametrize(
    ("per_kg", "bag", "batch"),
    [
        ("710", "35500.00", "71000.00"),
        ("710.005", "35500.25", "71000.50"),
        # 1.0001 x 50 = 50.005: half up gives 50.01 (banker's rounding would give 50.00).
        ("1.0001", "50.01", "100.01"),
        ("0", "0.00", "0.00"),
    ],
)
def test_bag_costs(per_kg: str, bag: str, batch: str) -> None:
    assert bag_costs(D(per_kg)) == (D(bag), D(batch))


def test_unknown_cost_gives_no_bag_costs() -> None:
    assert bag_costs(None) == (None, None)


@pytest.mark.parametrize("per_kg", ["710", "710.005", "1.0001", "33.333333", "0.004"])
def test_bag_costs_agree_with_the_comparison(per_kg: str) -> None:
    candidate = Candidate(
        id=1,
        name="F",
        adequacy_status="meets",
        currency_code="MWK",
        cost_per_kg=D(per_kg),
        batch_kg=D("100"),
        price_date=date(2026, 1, 1),
        transport_included=False,
        specification_id=None,
        specification_name=None,
        feeding_stage=None,
    )
    row = compare_formulations([candidate]).rows[0]
    assert bag_costs(D(per_kg)) == (row.cost_per_50kg, row.cost_per_100kg)


# ---- verification and labels ----


def test_weakest_verification_is_the_least_reliable() -> None:
    assert weakest_verification(["verified", None, "unverified"]) == "unverified"
    assert weakest_verification(["verified", "estimated", "unverified"]) == "estimated"
    assert weakest_verification(["verified"]) == "verified"
    assert weakest_verification([None, None]) is None
    assert weakest_verification([]) is None


def test_labels() -> None:
    assert status_label("below_min") == "Below minimum"
    assert status_label("missing_data") == "Missing nutritional data"
    assert status_label("something_new") == "something_new"
    assert verification_label("estimated") == "Estimated"
    assert verification_label(None) is None
    assert unit_label("pct") == "%"
    assert unit_label("kcal_per_kg") == "kcal/kg"
    assert unit_label("iu_per_kg") == "IU/kg"
    assert unit_label("future_unit") == "future_unit"
    assert source_type_label("laboratory") == "Laboratory analysis"
    assert source_type_label("user_estimate") == "User estimate"


# ---- adequacy wording ----


def test_meets_is_worded_as_meeting_limits_and_not_as_complete() -> None:
    a = adequacy_statement(
        "meets", [line(), line("ca", name="Calcium"), line("fat", "no_requirement")]
    )
    assert a.label == "Meets its constraints"
    assert a.statement.startswith("Meets the 2 nutritional limit(s) it was checked against.")
    assert "does not mean the feed is nutritionally complete or safe to feed" in a.statement
    assert (a.not_met, a.data_missing) == ([], [])


def test_fails_names_each_unmet_limit_with_its_figures() -> None:
    nutrients = [
        line(value=D("19.20"), minimum=D("20.0000"), status="below_min"),
        line(
            "ca", name="Calcium", value=D("1.5"), minimum=None, maximum=D("1.1"), status="above_max"
        ),
        line("fat", name="Fat", status="meets"),
    ]
    a = adequacy_statement("fails", nutrients)
    assert a.label == "Does not meet its constraints"
    assert a.not_met == [
        "Crude protein: 19.2 % is below the minimum of 20 %",
        "Calcium: 1.5 % is above the maximum of 1.1 %",
    ]
    assert a.data_missing == []


def test_incomplete_data_lists_only_nutrients_that_have_a_limit() -> None:
    nutrients = [
        line("ca", name="Calcium", value=None, status="missing_data"),
        line("fat", name="Fat", value=None, minimum=None, status="missing_data"),
        line("lys", name="Lysine", value=None, minimum=None, maximum=D("2"), status="missing_data"),
    ]
    a = adequacy_statement("incomplete_data", nutrients)
    assert a.label == "Adequacy unknown: nutrient data incomplete"
    # Fat has no limit, so its missing value does not affect adequacy.
    assert a.data_missing == ["Calcium", "Lysine"]
    assert a.not_met == []


def test_not_assessed_says_nothing_about_adequacy() -> None:
    a = adequacy_statement("not_assessed", [line(status="no_requirement")])
    assert a.label == "Not assessed"
    assert "nothing can be said" in a.statement
    assert (a.not_met, a.data_missing) == ([], [])


def test_lists_belong_only_to_their_status() -> None:
    # A nutrient below its minimum is not listed when the saved status says something else.
    below = line(status="below_min", value=D("1"))
    assert adequacy_statement("meets", [below]).not_met == []
    assert adequacy_statement("incomplete_data", [below]).not_met == []


def test_unknown_status_is_shown_as_given_not_hidden() -> None:
    a = adequacy_statement("brand_new", [])
    assert (a.label, a.statement) == ("brand_new", "Adequacy status: brand_new.")


def test_a_breach_without_its_limit_is_still_named() -> None:
    # Not possible in saved data (a breach needs a limit), but the wording must not invent one.
    a = adequacy_statement("fails", [line(status="below_min", minimum=None)])
    assert a.not_met == ["Crude protein: below_min"]


def test_a_breach_with_unknown_value_still_reads() -> None:
    a = adequacy_statement("fails", [line(value=None, status="below_min")])
    assert a.not_met == ["Crude protein: unknown is below the minimum of 20 %"]


# ---- notes ----


def test_no_notes_when_nothing_weakens_the_report() -> None:
    assert report_notes(facts()) == []


def test_specification_notes() -> None:
    assert report_notes(facts(has_specification=False, specification_status=None)) == [
        "This formulation is not linked to a nutritional specification."
    ]
    assert report_notes(facts(specification_status="draft")) == [
        "The specification used is a draft, not an approved one."
    ]
    assert report_notes(facts(specification_status="archived")) == [
        "The specification used is archived."
    ]
    assert report_notes(facts(specification_user_edited=True)) == [
        "The specification used was edited after it was approved."
    ]
    assert (
        "changed after this formulation was saved"
        in report_notes(facts(specification_changed_since_saved=True))[0]
    )


def test_an_unlinked_formulation_gets_no_specification_edit_note() -> None:
    notes = report_notes(
        facts(has_specification=False, specification_status=None, specification_user_edited=True)
    )
    assert notes == ["This formulation is not linked to a nutritional specification."]


def test_data_notes() -> None:
    assert report_notes(facts(weakest_verification="estimated")) == [
        "Some nutrient figures rest on estimated values."
    ]
    assert report_notes(facts(weakest_verification="unverified")) == [
        "Some nutrient figures rest on unverified values."
    ]
    assert report_notes(facts(weakest_verification=None)) == []
    assert report_notes(facts(values_changed_since_saved=True))[0].startswith(
        "Some nutrient values or their sources were changed after this formulation was saved."
    )
    assert report_notes(facts(ingredients_without_values=["Test maize", "Test soya"])) == [
        "No sourced nutrient values are recorded for: Test maize, Test soya."
    ]
    assert report_notes(facts(missing_price_ingredients=["Test soya"])) == [
        "The cost is incomplete: no price was recorded for Test soya."
    ]


def test_notes_are_listed_in_a_fixed_order() -> None:
    notes = report_notes(
        facts(
            specification_status="draft",
            specification_changed_since_saved=True,
            values_changed_since_saved=True,
            weakest_verification="estimated",
            missing_price_ingredients=["X"],
        )
    )
    assert [n.split(" ")[1] for n in notes] == [
        "specification",
        "specification",
        "nutrient",
        "nutrient",
        "cost",
    ]
