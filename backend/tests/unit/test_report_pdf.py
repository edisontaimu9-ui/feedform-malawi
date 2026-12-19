"""PDF layout of a formulation report. Every name and figure is invented."""

from decimal import Decimal as D
from io import BytesIO
from typing import Any

import pytest
from pypdf import PdfReader

from app.services.report_pdf import _clip, _line, _num, _short_list, render_pdf
from tests.report_docs import DOC, ingredient, make_doc, nutrient, sourced


def pages(pdf: bytes) -> list[str]:
    """The text of each page, with runs of whitespace collapsed."""
    return [" ".join((p.extract_text() or "").split()) for p in PdfReader(BytesIO(pdf)).pages]


def text(pdf: bytes) -> str:
    return " ".join(pages(pdf))


# ---- the file ----


def test_is_a_readable_pdf_with_metadata() -> None:
    pdf = render_pdf(make_doc())
    assert pdf.startswith(b"%PDF-")
    reader = PdfReader(BytesIO(pdf))
    assert len(reader.pages) == 2
    meta = reader.metadata
    assert meta is not None
    assert meta.title == "Formulation report - Test broiler starter A"
    assert meta.author == "FeedForm Malawi"
    # A4 portrait.
    box = reader.pages[0].mediabox
    assert (round(float(box.width)), round(float(box.height))) == (595, 842)


def test_the_same_report_gives_the_same_bytes() -> None:
    assert render_pdf(make_doc()) == render_pdf(make_doc())


def test_a_different_report_gives_different_bytes() -> None:
    assert render_pdf(make_doc()) != render_pdf(make_doc(name="Test broiler starter B"))


# ---- what it says ----


def test_header_facts_and_footer() -> None:
    first, second = pages(render_pdf(make_doc()))
    assert "FeedForm Malawi - Formulation report" in first
    assert "Built 2026-12-18" in first
    for expected in (
        "Test broiler starter A",
        "2026-12-17 09:30 UTC",
        "Least-cost optimiser",
        "Starter",
        "100 kg",
        "MWK",
        "2026-12-01",
        "Included",
        "Test starter spec (version 2)",
        "Invented mix for layout tests.",
    ):
        assert expected in first
    assert "Page 1 of 2" in first and "Page 2 of 2" in second
    assert "Professional review is required before commercial feeding." in first
    assert "Professional review is required before commercial feeding." in second


def test_adequacy_and_notes() -> None:
    page = pages(render_pdf(make_doc()))[0]
    assert "Does not meet its constraints" in page
    assert "Limits not met" in page
    assert "Crude protein: 19.2 % is below the minimum of 20 %" in page
    assert "Calcium: 1.5 % is above the maximum of 1.1 %" in page
    assert "Notes and limitations" in page
    assert "The specification used is a draft, not an approved one." in page
    assert "Some nutrient figures rest on estimated values." in page


def test_missing_data_section_lists_nutrients_with_a_limit() -> None:
    adequacy = {
        "status": "incomplete_data",
        "label": "Adequacy unknown: nutrient data incomplete",
        "statement": "Adequacy cannot be confirmed because nutrient data is missing.",
        "not_met": [],
        "data_missing": ["Calcium", "Lysine (total)"],
    }
    page = pages(render_pdf(make_doc(adequacy=adequacy)))[0]
    assert "Missing data for nutrients that have a limit" in page
    assert "Calcium" in page and "Lysine (total)" in page
    assert "Limits not met" not in page


def test_ingredient_table_uses_stored_figures() -> None:
    page = pages(render_pdf(make_doc()))[0]
    for expected in (
        "Test maize",
        "62.5",
        "Test soya",
        "1,200.00",
        "500.00",
        "150.50",
        "Test supplier",
    ):
        assert expected in page
    assert "Price per kg (MWK)" in page
    assert "Prices include transport. Price date 2026-12-01." in page


def test_prices_without_transport_say_so() -> None:
    page = pages(render_pdf(make_doc(transport_included=False)))[0]
    assert "Prices do not include transport." in page
    assert "Not included" in page


def test_nutrient_table_values_limits_and_status() -> None:
    page = pages(render_pdf(make_doc()))[0]
    for expected in (
        "3,010.5 kcal/kg",
        "3,000 kcal/kg",
        "19.2 %",
        "Below minimum",
        "Above maximum",
        "1.1 %",
        "No data",
        "Meets requirement",
        "No requirement set",
        "No value for: Test maize, Test soya",
        "Estimated",
        "Unverified",
    ):
        assert expected in page
    assert "'Meets requirement' refers only to the limit shown." in page


def test_cost_lines() -> None:
    page = pages(render_pdf(make_doc()))[0]
    assert "Total cost, 100 kg batch MWK 71,012.50" in page
    assert "Cost per kg MWK 710.125" in page
    assert "Cost per 50 kg bag MWK 35,506.25" in page
    assert "Cost per 100 kg MWK 71,012.50" in page


def test_an_incomplete_cost_shows_unknown_never_a_number() -> None:
    cost = {
        "status": "incomplete",
        "currency": "MWK",
        "total": None,
        "per_kg": None,
        "per_50kg": None,
        "per_100kg": None,
        "missing_price_ingredients": ["Test limestone"],
    }
    ingredients = [*DOC["ingredients"][:2], ingredient(3, "Test limestone", "7.500", "7.5", None)]
    out = text(render_pdf(make_doc(cost=cost, ingredients=ingredients)))
    assert "Cost per kg MWK Unknown" in out
    assert "Cost per 50 kg bag MWK Unknown" in out
    assert "The cost is incomplete: no price was recorded for Test limestone." in out
    assert "No price" in out


def test_specification_and_sources() -> None:
    second = pages(render_pdf(make_doc()))[1]
    for expected in (
        "Nutritional specification",
        "Draft",
        "Test breed",
        "Test handbook (invented)",
        "Published reference",
        "Test press",
        "2020",
        "2nd",
        "Edited after approval No",
        "Changed after this formulation was saved No",
        "Data sources and verification status",
        "S1",
        "Test feed tables (invented)",
        "edition 3rd",
        "https://example.org/tables",
        "S2",
        "Laboratory analysis",
        "laboratory: Test lab",
        "sample: S-1",
        "2026-01-05",
        "No sourced values recorded",
    ):
        assert expected in second
    assert "Yes" in second  # soya's value changed after saving
    assert "Safety notice" in second
    assert "not automatically safe or suitable for commercial feeding" in second


def test_value_rows_point_to_their_source_reference() -> None:
    second = pages(render_pdf(make_doc()))[1]
    assert "Test maize Crude protein 9 % S1 Unverified" in second
    assert "Test maize Fat 4 % S2 Verified 2026-01-05" in second
    assert "Test soya Crude protein 46 % S1 Estimated" in second


def test_a_value_whose_source_is_not_listed_shows_a_question_mark() -> None:
    ingredient_sources = [
        {
            "ingredient_id": 1,
            "name": "Test maize",
            "values": [sourced("cp", "9", 99, "unverified")],
        }
    ]
    second = pages(render_pdf(make_doc(ingredient_sources=ingredient_sources)))[1]
    assert "Test maize Crude protein 9 % ? Unverified" in second


# ---- optional parts ----


def test_optional_sections_are_left_out_when_empty() -> None:
    doc = make_doc(
        description=None,
        specification=None,
        feeding_stage=None,
        notes=[],
        data_sources=[],
        ingredient_sources=[],
    )
    out = text(render_pdf(doc))
    assert "Nutritional specification" not in out
    assert "Notes and limitations" not in out
    assert "None linked" in out
    assert "Not set" in out
    assert "No sourced nutrient values are recorded for these ingredients." in out
    assert "Nutrient values used, by ingredient" not in out


def test_a_specification_without_optional_details_skips_those_rows() -> None:
    spec = {**DOC["specification"], "breed_or_strain": None, "publisher": None, "edition": None,
            "publication_year": None, "saved_as": None}  # fmt: skip
    out = text(render_pdf(make_doc(specification=spec)))
    assert "Test starter spec (version 2)" in out
    assert "Breed or strain" not in out
    assert "Publisher" not in out
    assert "Publication year" not in out
    assert "Edition" not in out


def test_flags_changed_specification_and_edits() -> None:
    spec = {**DOC["specification"], "is_user_edited": True, "changed_since_saved": True}
    out = text(render_pdf(make_doc(specification=spec)))
    assert "Edited after approval Yes" in out
    assert "Changed after this formulation was saved Yes" in out


def test_unknown_method_is_shown_as_given() -> None:
    doc = make_doc()
    doc.method = "future_method"  # type: ignore[assignment]
    assert "future_method" in text(render_pdf(doc))


# ---- awkward text ----


def test_markup_in_names_is_printed_not_interpreted() -> None:
    name = "A & B <b>bold</b> </para> <font color='red'>x"
    doc = make_doc(
        name=name,
        description="Line one\nLine two <i>x</i>",
        ingredients=[ingredient(1, "Soy <b>& co</b>", "100.000", "100", "10.0000")],
        notes=["Note with <br/> and & signs"],
    )
    out = text(render_pdf(doc))
    assert "A & B <b>bold</b> </para> <font color='red'>x" in out
    assert "Line one Line two <i>x</i>" in out
    assert "Soy <b>& co</b>" in out
    assert "Note with <br/> and & signs" in out


def test_characters_the_font_cannot_draw_become_question_marks() -> None:
    out = text(render_pdf(make_doc(name="Ŵ test \u0007 mix")))
    assert "? test ? mix" in out


def test_line_helper() -> None:
    assert _line("a\tb\rc") == "a b c"
    assert _line("<&>") == "&lt;&amp;&gt;"
    assert _line("x\u200by") == "x?y"
    assert _line("é ñ ü — €") == "é ñ ü — €"


def test_a_very_long_name_wraps_and_is_shortened_in_the_footer() -> None:
    name = "Long name " * 30
    pdf = render_pdf(make_doc(name=name.strip()))
    first = pages(pdf)[0]
    assert "..." in first  # footer
    assert first.count("Long name") > 20  # the title itself is complete


# ---- number formatting ----


@pytest.mark.parametrize(
    ("value", "places", "expected"),
    [
        ("500.0000", 2, "500.00"),
        ("710.125", 2, "710.125"),
        ("1E+3", 0, "1,000"),
        ("0.000", 0, "0"),
        ("0", 2, "0.00"),
        ("-1234.5000", 0, "-1,234.5"),
        ("1234567.891", 0, "1,234,567.891"),
        ("20.1", 0, "20.1"),
    ],
)
def test_numbers_are_shown_as_stored_without_rounding(
    value: str, places: int, expected: str
) -> None:
    assert _num(D(value), places) == expected


def test_a_missing_number_shows_the_given_placeholder() -> None:
    assert _num(None) == "-"
    assert _num(None, missing="No data") == "No data"


# ---- long reports ----


def test_a_long_report_continues_over_pages_with_headers_repeated() -> None:
    n = 90
    ingredients = [
        ingredient(i, f"Test ingredient {i:03d}", "1.000", "1.1", "100.0000")
        for i in range(1, n + 1)
    ]
    nutrients = [
        nutrient("cp", value=str(i), status="meets", status_label="Meets requirement")
        for i in range(60)
    ]
    pdf = render_pdf(make_doc(ingredients=ingredients, nutrients=nutrients))
    out = pages(pdf)
    assert len(out) >= 4
    total = len(out)
    for number, page in enumerate(out, start=1):
        assert f"Page {number} of {total}" in page
    joined = " ".join(out)
    assert "Test ingredient 001" in joined and f"Test ingredient {n:03d}" in joined
    # The table header is repeated on each page that continues the table.
    assert sum(page.count("Quantity (kg)") for page in out) >= 2


def test_unsupported_structures_do_not_break_rendering() -> None:
    doc: dict[str, Any] = {**DOC, "ingredients": [], "nutrients": [], "ingredient_sources": []}
    out = text(render_pdf(make_doc(**doc)))
    assert "Ingredients" in out and "Total" in out


# ---- a long list of names must never break the layout (9G) ----

LONG = [
    f"Ingredient {i:02d} " + "name " * 28 for i in range(60)
]  # 60 names of about 150 characters


def _missing_everything(names: list[str]) -> dict[str, Any]:
    return nutrient(
        "ca",
        status="missing_data",
        status_label="Data missing",
        missing_ingredients=names,
        minimum="1",
    )


def test_a_long_list_of_missing_ingredients_is_shortened_not_a_crash() -> None:
    doc = make_doc(nutrients=[_missing_everything(LONG)])
    page = text(render_pdf(doc))  # used to raise LayoutError: the cell was taller than a page
    assert "No value for: Ingredient 00" in page
    assert "Ingredient 59" not in page
    assert "more" in page and "listed in full in the CSV and Excel export" in page


def test_the_shortened_list_counts_what_it_left_out() -> None:
    page = text(render_pdf(make_doc(nutrients=[_missing_everything(LONG)])))
    shown = sum(f"Ingredient {i:02d}" in page for i in range(60))
    assert 1 <= shown < 60
    assert f"and {60 - shown} more" in page


def test_a_short_list_of_missing_ingredients_is_printed_in_full() -> None:
    names = ["Test maize", "Test soya", "Test salt"]
    page = text(render_pdf(make_doc(nutrients=[_missing_everything(names)])))
    assert "No value for: Test maize, Test soya, Test salt" in page
    assert " more" not in page


def test_the_list_rule_cuts_names_and_counts_the_rest() -> None:
    assert _short_list([]) == ""
    assert _short_list(["Test maize", "Test soya"]) == "Test maize, Test soya"
    assert _short_list(["y" * 150]) == "y" * 59 + "\u2026"  # one name is cut to 60 characters
    assert _short_list(["y" * 60]) == "y" * 60  # exactly 60 is kept whole
    out = _short_list(LONG)
    assert len(out) < 700  # however many names, the cell stays small
    shown = out.count("Ingredient ")
    assert out.endswith(f"and {60 - shown} more (listed in full in the CSV and Excel export)")
    # The first name is always shown, even when it alone is longer than the budget.
    assert _short_list(["z" * 500, "second"]).startswith("z" * 59)


def test_a_long_list_of_unpriced_ingredients_in_the_cost_note_still_renders() -> None:
    cost = {
        "status": "incomplete",
        "total": None,
        "per_kg": None,
        "per_50kg": None,
        "per_100kg": None,
        "currency": "MWK",
        "missing_price_ingredients": LONG,
    }
    doc = make_doc(cost=cost)
    assert "The cost is incomplete" in text(render_pdf(doc))


def _maximum_source(i: int) -> dict[str, Any]:
    """A data source with every text field at the longest length the API accepts."""
    return {
        "id": i,
        "source_type": "laboratory",
        "source_type_label": "Laboratory analysis",
        "title": "T" * 300,
        "publisher": "P" * 200,
        "publication_year": 2025,
        "edition": "E" * 100,
        "url": "https://example.org/" + "u" * 1980,
        "lab_name": "L" * 200,
        "sample_reference": "S" * 200,
    }


def test_a_source_with_every_field_at_its_longest_still_renders() -> None:
    doc = make_doc(data_sources=[_maximum_source(11)])  # used to raise LayoutError (a 756 pt row)
    page = text(render_pdf(doc))
    assert "Data sources and verification status" in page
    assert "laboratory: LLLL" in page


def test_the_details_cell_clips_each_part_and_keeps_short_ones() -> None:
    assert _clip("short", 10) == "short"
    assert _clip("x" * 10, 10) == "x" * 10
    assert _clip("x" * 11, 10) == "x" * 9 + "\u2026"
    assert len(_clip("x" * 5000, 200)) == 200
