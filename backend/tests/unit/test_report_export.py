"""Formulation report CSV and Excel export (Phase 9D). All names and figures are invented."""

import csv
import io
import time
import zipfile
from copy import deepcopy
from datetime import datetime
from decimal import Decimal
from typing import Any

import openpyxl
import pytest

from app.schemas.report import ReportDocument
from app.services import report_export
from app.services.report_export import Num, build_tables, render_csv, render_xlsx
from tests.report_docs import DOC, ingredient, make_doc, nutrient


def sections(text: str) -> dict[str, list[list[str]]]:
    """A CSV split back into {title: [header, row, ...]} (blank row = end of a section)."""
    out: dict[str, list[list[str]]] = {}
    block: list[list[str]] = []
    for row in [*csv.reader(io.StringIO(text)), []]:
        if row:
            block.append(row)
        elif block:
            out[block[0][0]] = block[1:]
            block = []
    return out


def book(doc: ReportDocument) -> openpyxl.Workbook:
    return openpyxl.load_workbook(io.BytesIO(render_xlsx(doc)))


def with_doc(**changes: Any) -> ReportDocument:
    return make_doc(**deepcopy(changes))


# ---- CSV ----


def test_csv_has_the_sections_in_report_order() -> None:
    assert list(sections(render_csv(make_doc()))) == [
        "Summary",
        "Ingredients",
        "Nutrients",
        "Cost",
        "Specification",
        "Data sources",
        "Ingredient values",
        "Notes",
    ]


def test_csv_ingredients_are_as_stored() -> None:
    rows = sections(render_csv(make_doc()))["Ingredients"]
    assert rows[0] == [
        "Ingredient",
        "Quantity (kg)",
        "Inclusion (%)",
        "Price per kg (MWK)",
        "Supplier",
    ]
    # No thousands separator, no trailing zeros on quantities, money has two decimals at least.
    assert rows[1:] == [
        ["Test maize", "62.5", "62.5", "500.00", "Test supplier"],
        ["Test soya", "30", "30", "1200.00", "Test supplier"],
        ["Test limestone", "7.5", "7.5", "150.50", "Test supplier"],
    ]


def test_csv_cost_keeps_the_stored_figures() -> None:
    cost = dict(sections(render_csv(make_doc()))["Cost"][1:])
    assert cost["Total cost of the batch"] == "71012.50"
    assert cost["Cost per kg"] == "710.125"
    assert cost["Cost per 50 kg bag"] == "35506.25"
    assert cost["Cost per 100 kg"] == "71012.50"
    assert cost["Cost status"] == "Complete"


def test_csv_nutrients_show_limits_and_status() -> None:
    rows = {r[0]: r for r in sections(render_csv(make_doc()))["Nutrients"][1:]}
    assert rows["cp"] == [
        "cp",
        "Crude protein",
        "%",
        "19.2",
        "20",
        "",
        "Below minimum",
        "Estimated",
        "",
    ]
    assert rows["ca"][3:6] == ["1.5", "0.9", "1.1"]
    assert rows["me_poultry"][2:4] == ["kcal/kg", "3010.5"]


def test_a_missing_value_is_empty_and_never_zero() -> None:
    rows = {r[0]: r for r in sections(render_csv(make_doc()))["Nutrients"][1:]}
    missing = rows["p_avail"]
    assert missing[3] == ""  # no value
    assert missing[6] == "Missing nutritional data"
    assert missing[8] == "Test maize; Test soya"
    assert "0" not in missing[3:6]


def test_an_incomplete_cost_has_no_figures_and_names_the_unpriced_ingredient() -> None:
    doc = with_doc(
        ingredients=[ingredient(1, "Test maize", "100", "100", None)],
        cost={
            "status": "incomplete",
            "currency": "MWK",
            "total": None,
            "per_kg": None,
            "per_50kg": None,
            "per_100kg": None,
            "missing_price_ingredients": ["Test maize"],
        },
    )
    text = render_csv(doc)
    cost = dict(sections(text)["Cost"][1:])
    assert cost["Cost status"] == "Incomplete"
    assert cost["Total cost of the batch"] == ""
    assert cost["Cost per kg"] == ""
    assert cost["Ingredients with no price"] == "Test maize"
    assert sections(text)["Ingredients"][1] == ["Test maize", "100", "100", "", ""]


def test_notes_section_lists_unmet_limits_notes_and_the_safety_notice() -> None:
    rows = sections(render_csv(make_doc()))["Notes"][1:]
    assert [r[0] for r in rows] == [
        "Limit not met",
        "Limit not met",
        "Note",
        "Note",
        "Safety notice",
    ]
    assert rows[0][1] == "Crude protein: 19.2 % is below the minimum of 20 %"
    assert "not automatically safe" in rows[-1][1]


def test_data_missing_lines_are_exported() -> None:
    doc = with_doc(
        adequacy={
            "status": "incomplete_data",
            "label": "Incomplete data",
            "statement": "Cannot be assessed fully.",
            "not_met": [],
            "data_missing": ["Available phosphorus: no data for Test maize"],
        }
    )
    rows = sections(render_csv(doc))["Notes"][1:]
    assert ["Data missing", "Available phosphorus: no data for Test maize"] in rows


def test_an_ingredient_without_sourced_values_is_listed_as_such() -> None:
    rows = sections(render_csv(make_doc()))["Ingredient values"][1:]
    assert ["Test limestone", "", "No sourced values recorded", "", "", "", "", "", ""] in rows
    assert ["Test soya", "cp", "Crude protein", "%", "46", "11", "Estimated", "", "Yes"] in rows
    assert ["Test maize", "fat", "Fat", "%", "4", "12", "Verified", "2026-01-05", "No"] in rows


def test_empty_sections_are_left_out() -> None:
    doc = with_doc(specification=None, data_sources=[], ingredient_sources=[])
    assert list(sections(render_csv(doc))) == [
        "Summary",
        "Ingredients",
        "Nutrients",
        "Cost",
        "Notes",
    ]
    assert dict(sections(render_csv(doc))["Summary"][1:])["Specification"] == "None linked"
    assert [t.title for t in build_tables(doc)][-1] == "Notes"


@pytest.mark.parametrize("lead", ["=", "+", "-", "@", "\t", "\r"])
def test_csv_text_that_could_run_as_a_formula_gets_an_apostrophe(lead: str) -> None:
    risky = f"{lead}SUM(A1:A9)"
    doc = with_doc(
        name=risky,
        notes=[risky],
        ingredients=[ingredient(1, risky, "100", "100", "500")],
    )
    text = render_csv(doc)
    parsed = sections(text)
    assert dict(parsed["Summary"][1:])["Formulation"] == "'" + risky
    assert parsed["Ingredients"][1][0] == "'" + risky
    assert ["Note", "'" + risky] in parsed["Notes"]


def test_csv_numbers_are_never_given_an_apostrophe() -> None:
    doc = with_doc(batch_size_kg="-5")
    assert dict(sections(render_csv(doc))["Summary"][1:])["Batch size (kg)"] == "-5"


def test_csv_quotes_commas_quotes_and_line_breaks() -> None:
    doc = with_doc(name='Mix, "A"\nline two', description=None)
    summary = dict(sections(render_csv(doc))["Summary"][1:])
    assert summary["Formulation"] == 'Mix, "A"\nline two'
    assert summary["Description"] == ""


def test_csv_summary_facts() -> None:
    summary = dict(sections(render_csv(make_doc()))["Summary"][1:])
    assert summary["Formulation"] == "Test broiler starter A"
    assert summary["Formulation ID"] == "7"
    assert summary["Report date"] == "2026-12-18"
    assert summary["Formulation saved"] == "2026-12-17 09:30 UTC"
    assert summary["Method"] == "Least-cost optimiser"
    assert summary["Feeding stage"] == "Starter"
    assert summary["Batch size (kg)"] == "100"
    assert summary["Currency"] == "MWK"
    assert summary["Price date"] == "2026-12-01"
    assert summary["Transport in prices"] == "Included"
    assert summary["Specification"] == "Test starter spec (version 2)"
    assert summary["Nutritional adequacy"] == "Does not meet its constraints"


def test_csv_summary_without_stage_or_transport() -> None:
    summary = dict(
        sections(render_csv(with_doc(feeding_stage=None, transport_included=False)))["Summary"][1:]
    )
    assert summary["Feeding stage"] == "Not set"
    assert summary["Transport in prices"] == "Not included"


def test_csv_specification_section() -> None:
    spec = dict(sections(render_csv(make_doc()))["Specification"][1:])
    assert spec["Status"] == "Draft"
    assert spec["Source"] == "Test handbook (invented)"
    assert spec["Publication year"] == "2020"
    assert spec["Edited after approval"] == "No"
    assert spec["Changed after this formulation was saved"] == "No"


def test_csv_without_a_saved_name_falls_back_to_the_specification_name() -> None:
    doc = deepcopy(DOC)
    doc["specification"]["saved_as"] = None
    spec = ReportDocument.model_validate(doc)
    assert dict(sections(render_csv(spec))["Summary"][1:])["Specification"] == (
        "Test starter spec (version 2)"
    )


def test_csv_data_sources() -> None:
    rows = sections(render_csv(make_doc()))["Data sources"]
    assert rows[1] == [
        "11",
        "Published reference",
        "Test feed tables (invented)",
        "Test press",
        "2019",
        "3rd",
        "https://example.org/tables",
        "",
        "",
    ]
    assert rows[2][7:] == ["Test lab", "S-1"]


def test_csv_uses_unix_line_endings_and_ends_with_a_newline() -> None:
    text = render_csv(make_doc())
    assert "\r" not in text
    assert text.endswith("\n")


def test_the_same_report_gives_the_same_csv() -> None:
    assert render_csv(make_doc()) == render_csv(make_doc())


# ---- Excel ----


def test_workbook_has_one_sheet_for_each_section() -> None:
    wb = book(make_doc())
    assert wb.sheetnames == [
        "Summary",
        "Ingredients",
        "Nutrients",
        "Cost",
        "Specification",
        "Data sources",
        "Ingredient values",
        "Notes",
    ]
    assert all(len(name) <= 31 for name in wb.sheetnames)


def test_workbook_numbers_are_numbers_with_the_stored_value() -> None:
    ws = book(make_doc())["Ingredients"]
    assert [c.value for c in ws[1]] == [
        "Ingredient",
        "Quantity (kg)",
        "Inclusion (%)",
        "Price per kg (MWK)",
        "Supplier",
    ]
    maize = [c.value for c in ws[2]]
    assert maize == ["Test maize", 62.5, 62.5, 500, "Test supplier"]
    assert ws["D2"].data_type == "n"
    assert ws["D4"].value == 150.5


def test_workbook_money_is_shown_with_two_decimals_and_keeps_every_decimal() -> None:
    ws = book(make_doc())["Cost"]
    values = {row[0].value: row[1] for row in ws.iter_rows(min_row=2)}
    per_kg = values["Cost per kg"]
    assert per_kg.value == 710.125  # nothing rounded away
    assert per_kg.number_format == "#,##0.00"
    assert values["Total cost of the batch"].value == 71012.5
    assert values["Cost status"].value == "Complete"


def test_workbook_missing_values_are_empty_cells_not_zero() -> None:
    ws = book(make_doc())["Nutrients"]
    row = next(r for r in ws.iter_rows(min_row=2) if r[0].value == "p_avail")
    assert row[3].value is None
    assert row[6].value == "Missing nutritional data"
    assert row[8].value == "Test maize; Test soya"


def test_workbook_incomplete_cost_has_empty_figures() -> None:
    doc = with_doc(
        cost={
            "status": "incomplete",
            "currency": "MWK",
            "total": None,
            "per_kg": None,
            "per_50kg": None,
            "per_100kg": None,
            "missing_price_ingredients": ["Test maize"],
        }
    )
    ws = book(doc)["Cost"]
    values = {row[0].value: row[1].value for row in ws.iter_rows(min_row=2)}
    assert values["Cost per kg"] is None
    assert values["Total cost of the batch"] is None
    assert values["Ingredients with no price"] == "Test maize"


@pytest.mark.parametrize("risky", ["=1+1", "+1", "-1", "@SUM(A1)", '=HYPERLINK("http://x")'])
def test_workbook_text_is_never_a_formula(risky: str) -> None:
    doc = with_doc(
        name=risky,
        description=risky,
        notes=[risky],
        ingredients=[ingredient(1, risky, "100", "100", "500")],
    )
    wb = book(doc)
    kinds = {c.data_type for ws in wb for row in ws.iter_rows() for c in row if c.value is not None}
    assert "f" not in kinds
    assert wb["Ingredients"]["A2"].value == risky  # exact text, no apostrophe added
    assert wb["Ingredients"]["A2"].data_type == "s"
    summary = {r[0].value: r[1].value for r in wb["Summary"].iter_rows(min_row=2)}
    assert summary["Formulation"] == risky


def test_workbook_raw_xml_has_no_formula_elements() -> None:
    doc = with_doc(name="=1+1", ingredients=[ingredient(1, "=2+2", "100", "100", "500")])
    with zipfile.ZipFile(io.BytesIO(render_xlsx(doc))) as z:
        for name in z.namelist():
            if name.startswith("xl/worksheets/"):
                assert b"<f>" not in z.read(name)


def test_workbook_text_with_characters_xml_cannot_hold_prints_a_question_mark() -> None:
    doc = with_doc(name="Mix\x00A\x07B", notes=["bell\x07note"])
    wb = book(doc)
    summary = {r[0].value: r[1].value for r in wb["Summary"].iter_rows(min_row=2)}
    assert summary["Formulation"] == "Mix?A?B"
    notes = [r[1].value for r in wb["Notes"].iter_rows(min_row=2)]
    assert "bell?note" in notes
    assert wb.properties.title == "Mix?A?B"


def test_workbook_keeps_line_breaks_and_unicode() -> None:
    doc = with_doc(name="Mkaka\nné ü", description=None)
    wb = book(doc)
    summary = {r[0].value: r[1].value for r in wb["Summary"].iter_rows(min_row=2)}
    assert summary["Formulation"] == "Mkaka\nné ü"


def test_workbook_text_longer_than_one_cell_can_hold_is_cut() -> None:
    doc = with_doc(notes=["x" * 40_000])
    wb = book(doc)
    longest = max(len(str(r[1].value)) for r in wb["Notes"].iter_rows(min_row=2))
    assert longest == 32_767


def test_workbook_headers_are_frozen_and_bold() -> None:
    ws = book(make_doc())["Nutrients"]
    assert ws.freeze_panes == "A2"
    assert ws["A1"].font.bold is True


def test_workbook_column_widths_are_bounded() -> None:
    doc = with_doc(notes=["y" * 500])
    ws = book(doc)["Notes"]
    assert 10 <= ws.column_dimensions["A"].width <= 60
    assert ws.column_dimensions["B"].width == 60


def test_workbook_properties_come_from_the_report() -> None:
    props = book(make_doc()).properties
    assert props.creator == "FeedForm Malawi"
    assert props.title == "Test broiler starter A"
    assert props.created.isoformat() == "2026-12-17T09:30:00"
    assert props.modified.isoformat() == "2026-12-17T09:30:00"


def test_the_same_report_gives_the_same_workbook_bytes() -> None:
    first = render_xlsx(make_doc())
    time.sleep(1.1)  # zip entries and file properties carry a clock time to the second
    assert first == render_xlsx(make_doc())
    with zipfile.ZipFile(io.BytesIO(first)) as z:
        assert {i.date_time for i in z.infolist()} == {(1980, 1, 1, 0, 0, 0)}


def test_workbook_ingredient_without_values_and_changed_flag() -> None:
    ws = book(make_doc())["Ingredient values"]
    rows = [[c.value for c in r] for r in ws.iter_rows(min_row=2)]
    assert ["Test limestone", None, "No sourced values recorded"] + [None] * 6 in rows
    assert ["Test soya", "cp", "Crude protein", "%", 46, 11, "Estimated", None, "Yes"] in rows


def test_workbook_leaves_out_empty_sections() -> None:
    wb = book(with_doc(specification=None, data_sources=[], ingredient_sources=[]))
    assert wb.sheetnames == ["Summary", "Ingredients", "Nutrients", "Cost", "Notes"]


# ---- the two formats agree ----


def _expected(cell: Any) -> Any:
    if isinstance(cell, Num):
        return cell.value
    return cell


def test_csv_and_workbook_carry_the_same_figures_for_every_table() -> None:
    doc = make_doc()
    wb = book(doc)
    parsed = sections(render_csv(doc))
    for table in build_tables(doc):
        ws = wb[table.title]
        sheet_rows = [[c.value for c in r] for r in ws.iter_rows()]
        assert sheet_rows[0] == table.columns
        assert len(sheet_rows) == len(table.rows) + 1
        assert parsed[table.title][0] == table.columns
        assert len(parsed[table.title]) == len(table.rows) + 1
        for want, got_sheet, got_csv in zip(
            table.rows, sheet_rows[1:], parsed[table.title][1:], strict=True
        ):
            for cell, in_sheet, in_csv in zip(want, got_sheet, got_csv, strict=True):
                if isinstance(cell, Num):
                    assert Decimal(str(in_sheet)) == cell.value
                    assert Decimal(in_csv) == cell.value
                else:
                    assert in_sheet == _expected(cell)
                    assert in_csv == (cell or "")


def test_number_formatting_by_hand() -> None:
    plain = report_export._plain
    assert plain(Decimal("1250.5000"), 2) == "1250.50"
    assert plain(Decimal("1250"), 2) == "1250.00"
    assert plain(Decimal("0.0000"), 2) == "0.00"
    assert plain(Decimal("710.1250"), 2) == "710.125"
    assert plain(Decimal("1E+3")) == "1000"
    assert plain(Decimal("20.0")) == "20"
    assert plain(Decimal("0.00012")) == "0.00012"


def test_a_negative_zero_is_written_as_zero() -> None:
    plain = report_export._plain
    for zero in ("-0", "-0.0", "-0E-7", "0", "0E-7"):
        assert plain(Decimal(zero)) == "0"
        assert plain(Decimal(zero), 2) == "0.00"
    assert plain(Decimal("-0.0000001")) == "-0.0000001"  # a tiny real value keeps its sign


def test_a_negative_zero_is_a_plain_zero_in_the_workbook_too() -> None:
    tables = [report_export.Table("T", ["Change"], [[report_export.Num(Decimal("-0.00"), 2)]])]
    sheet = openpyxl.load_workbook(
        io.BytesIO(report_export.write_xlsx(tables, "t", datetime(2026, 1, 1)))
    )["T"]
    assert sheet["A2"].value == 0
    assert not str(sheet["A2"].value).startswith("-")
    assert report_export.write_csv(tables).splitlines()[2] == "0.00"


def test_a_large_report_exports_in_both_formats() -> None:
    data = deepcopy(DOC)
    data["ingredients"] = [
        ingredient(i, f"Test ingredient {i}", "1.000", "1", "100.0000") for i in range(1, 91)
    ]
    data["nutrients"] = [nutrient("cp", value="19.2") for _ in range(60)]
    doc = ReportDocument.model_validate(data)
    assert len(sections(render_csv(doc))["Ingredients"]) == 91
    assert book(doc)["Ingredients"].max_row == 91
    assert book(doc)["Nutrients"].max_row == 61
