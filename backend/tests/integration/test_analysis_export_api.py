"""Optimiser run, comparison and sensitivity exports (Phase 9E). All values are invented.

Hand calculation: maize (CP 9, 500/kg) and soya (CP 46, 1200/kg) with a crude protein minimum
of 20 give a soya share of 11/37, so the cost is 500 + 700 x 11/37 = 708.108 per kg. The
exported figures are compared with the figures the API itself returned for the same result.
"""

import csv
import io
from decimal import Decimal
from typing import Any

import openpyxl
import pytest
from fastapi.testclient import TestClient

from tests.factories import API, add_value, make_ingredient, make_source, make_supplier

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
RUNS = f"{API}/optimisations"
COMPARISONS = f"{API}/comparisons"
SENSITIVITY = f"{API}/sensitivity-analyses"
FORMULATIONS = f"{API}/formulations"


def _ingredient(client: TestClient, name: str, cp: float, price: float | None) -> int:
    source = make_source(client)["id"]
    supplier = make_supplier(client, f"{name} supplier")["id"]
    ingredient = make_ingredient(client, name)["id"]
    assert add_value(client, ingredient, "cp", cp, source).status_code == 201
    if price is not None:
        r = client.post(
            f"{API}/ingredients/{ingredient}/prices",
            json={
                "supplier_id": supplier,
                "price_per_kg": price,
                "currency_code": "MWK",
                "effective_from": "2026-01-01",
            },
        )
        assert r.status_code == 201, r.text
    return int(ingredient)


@pytest.fixture
def ids(client: TestClient) -> dict[str, int]:
    return {
        "maize": _ingredient(client, "Test maize", 9, 500),
        "soya": _ingredient(client, "Test soya", 46, 1200),
    }


def request_body(ids: dict[str, int], minimum: float = 20) -> dict[str, Any]:
    return {
        "ingredients": [{"ingredient_id": ids["maize"]}, {"ingredient_id": ids["soya"]}],
        "batch_kg": 1000,
        "targets": {"cp": {"minimum": minimum}},
        "include_transport": False,
        "price_date": "2026-06-01",
    }


@pytest.fixture
def run(client: TestClient, ids: dict[str, int]) -> dict[str, Any]:
    r = client.post(RUNS, json=request_body(ids))
    assert r.status_code == 201, r.text
    return dict(r.json())


def sections(text: str) -> dict[str, list[list[str]]]:
    out: dict[str, list[list[str]]] = {}
    block: list[list[str]] = []
    for row in [*csv.reader(io.StringIO(text)), []]:
        if row:
            block.append(row)
        elif block:
            out[block[0][0]] = block[1:]
            block = []
    return out


def book(content: bytes) -> openpyxl.Workbook:
    return openpyxl.load_workbook(io.BytesIO(content))


def d(text: str) -> Decimal:
    return Decimal(text)


# ---- optimiser run ----


def test_run_csv_carries_the_recorded_figures(client: TestClient, run: dict[str, Any]) -> None:
    r = client.get(f"{RUNS}/{run['id']}/export", params={"format": "csv"})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "text/csv; charset=utf-8"
    assert (
        r.headers["content-disposition"] == f'attachment; filename="feedform-run-{run["id"]}.csv"'
    )
    assert r.headers["cache-control"] == "no-store"
    parts = sections(r.text)
    assert list(parts) == ["Summary", "Ingredients", "Cost", "Nutrients", "Notes"]
    summary = dict(parts["Summary"][1:])
    assert summary["Result"] == "Optimal: every limit is met"
    assert summary["Batch size (kg)"] == "1000"
    assert summary["Saved as formulation"] == "Not saved"
    cost = dict(parts["Cost"][1:])
    result = run["result"]
    assert d(cost["Total cost of the batch"]) == d(result["total_cost"])
    assert d(cost["Cost per kg"]) == d(result["cost_per_kg"])
    assert abs(d(cost["Cost per kg"]) - Decimal(500 + 700 * 11 / 37)) < Decimal("0.01")
    assert d(cost["Cost per 50 kg bag"]) == d(result["cost_per_50kg"])
    rows = {row[0]: row for row in parts["Ingredients"][1:]}
    assert set(rows) == {"Test maize", "Test soya"}
    assert sum(d(row[1]) for row in rows.values()) == 1000
    cp = next(row for row in parts["Nutrients"][1:] if row[0] == "cp")
    assert cp[1:3] == ["Crude protein", "%"]
    assert d(cp[3]) >= 20
    assert cp[4] == "20"
    assert cp[5] == ""  # no maximum: an empty cell, never zero
    assert cp[8] == "Yes"  # the minimum is what holds the cost up
    assert cp[9] == ""  # no maximum, so no binding flag
    assert parts["Notes"][-1][0] == "Safety notice"


def test_run_xlsx_carries_the_recorded_figures(client: TestClient, run: dict[str, Any]) -> None:
    r = client.get(f"{RUNS}/{run['id']}/export", params={"format": "xlsx"})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == XLSX
    assert r.headers["content-disposition"].endswith(f'feedform-run-{run["id"]}.xlsx"')
    wb = book(r.content)
    assert wb.sheetnames[:3] == ["Summary", "Ingredients", "Cost"]
    cost = {row[0].value: row[1].value for row in wb["Cost"].iter_rows(min_row=2)}
    assert cost["Total cost of the batch"] == d(run["result"]["total_cost"])
    assert isinstance(cost["Total cost of the batch"], Decimal | int | float)
    # The same run gives the same file.
    again = client.get(f"{RUNS}/{run['id']}/export", params={"format": "xlsx"})
    assert again.content == r.content


def test_run_export_of_an_infeasible_run_has_a_diagnosis_and_no_mix(
    client: TestClient, ids: dict[str, int]
) -> None:
    created = client.post(RUNS, json=request_body(ids, minimum=60))
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "infeasible"
    r = client.get(f"{RUNS}/{created.json()['id']}/export", params={"format": "csv"})
    parts = sections(r.text)
    assert "Ingredients" not in parts
    assert "Cost" not in parts
    assert dict(parts["Summary"][1:])["Result"] == "No formulation possible (infeasible)"
    assert any(row[0] == "Finding" for row in parts["Diagnosis"][1:])
    reach = next(row for row in parts["Nutrient reach"][1:] if row[0] == "cp")
    assert reach[7] == "Yes"  # the minimum of 60 is out of reach
    assert "Conflicting limits" in parts
    wb = book(
        client.get(f"{RUNS}/{created.json()['id']}/export", params={"format": "xlsx"}).content
    )
    assert "Diagnosis" in wb.sheetnames
    assert "Cost" not in wb.sheetnames


def test_run_export_lists_an_ingredient_held_at_its_limit(
    client: TestClient, ids: dict[str, int]
) -> None:
    # Soya alone would be 29.7 % of the batch; a minimum of 40 % holds it at that minimum.
    body = request_body(ids)
    body["ingredients"][1]["min_inclusion_pct"] = 40
    created = client.post(RUNS, json=body)
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "optimal"
    r = client.get(f"{RUNS}/{created.json()['id']}/export", params={"format": "csv"})
    parts = sections(r.text)
    assert parts["Ingredient limits"][1:] == [["Test soya", "At minimum inclusion", "400"]]
    wb = book(
        client.get(f"{RUNS}/{created.json()['id']}/export", params={"format": "xlsx"}).content
    )
    assert "Ingredient limits" in wb.sheetnames


def test_run_export_names_a_batch_problem(client: TestClient, ids: dict[str, int]) -> None:
    body = request_body(ids)
    body["ingredients"][0]["min_inclusion_pct"] = 60
    body["ingredients"][1]["min_inclusion_pct"] = 60
    created = client.post(RUNS, json=body)
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "infeasible"
    r = client.get(f"{RUNS}/{created.json()['id']}/export", params={"format": "csv"})
    findings = sections(r.text)["Diagnosis"][1:]
    assert ["Batch problem", "The minimum inclusions add up to more than the batch"] in findings
    assert ["Total of the minimum inclusions (kg)", "1200"] in findings


def test_run_export_with_missing_data_lists_what_is_missing(
    client: TestClient, ids: dict[str, int]
) -> None:
    no_price = _ingredient(client, "Test unpriced", 30, None)
    body = request_body(ids)
    body["ingredients"].append({"ingredient_id": no_price})
    created = client.post(RUNS, json=body)
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "missing_data"
    r = client.get(f"{RUNS}/{created.json()['id']}/export", params={"format": "csv"})
    parts = sections(r.text)
    assert parts["Missing data"][1:] == [["Test unpriced", "Price"]]
    assert "Cost" not in parts


def test_run_export_shows_the_saved_formulation(client: TestClient, run: dict[str, Any]) -> None:
    saved = client.post(f"{RUNS}/{run['id']}/save", json={"name": "Saved from run"})
    assert saved.status_code == 201, saved.text
    r = client.get(f"{RUNS}/{run['id']}/export", params={"format": "csv"})
    summary = dict(sections(r.text)["Summary"][1:])
    assert summary["Saved as formulation"] == f"Formulation {saved.json()['id']}"


@pytest.mark.parametrize("url_format", [None, "pdf", "CSV", ""])
def test_run_export_needs_a_known_format(
    client: TestClient, run: dict[str, Any], url_format: str | None
) -> None:
    params = {} if url_format is None else {"format": url_format}
    assert client.get(f"{RUNS}/{run['id']}/export", params=params).status_code == 422


def test_run_export_unknown_and_oversized_ids(client: TestClient) -> None:
    assert client.get(f"{RUNS}/999999/export", params={"format": "csv"}).status_code == 404
    for bad in ("0", "2147483648", "abc"):
        assert client.get(f"{RUNS}/{bad}/export", params={"format": "csv"}).status_code == 422


# ---- comparison ----


def _save(client: TestClient, ids: dict[str, int], name: str, maize: int, soya: int) -> int:
    body = {
        "name": name,
        "ingredients": [
            {"ingredient_id": ids["maize"], "quantity_kg": maize},
            {"ingredient_id": ids["soya"], "quantity_kg": soya},
        ],
        "batch_kg": 100,
        "targets": {"cp": {"minimum": 20}},
    }
    r = client.post(FORMULATIONS, json=body)
    assert r.status_code == 201, r.text
    return int(r.json()["id"])


@pytest.fixture
def two(client: TestClient, ids: dict[str, int]) -> list[int]:
    # 70/30 gives CP 20.1 % (meets, 710/kg); 80/20 gives CP 16.4 % (below the minimum, 640/kg).
    return [_save(client, ids, "Rich mix", 70, 30), _save(client, ids, "Lean mix", 80, 20)]


def test_comparison_csv_matches_the_comparison(client: TestClient, two: list[int]) -> None:
    body = {"formulation_ids": two}
    api = client.post(COMPARISONS, json=body).json()
    r = client.post(f"{COMPARISONS}/export", params={"format": "csv"}, json=body)
    assert r.status_code == 200, r.text
    assert r.headers["content-disposition"] == 'attachment; filename="feedform-comparison.csv"'
    parts = sections(r.text)
    assert list(parts) == ["Summary", "Formulations", "Ingredients", "Nutrients", "Notes"]
    assert dict(parts["Summary"][1:])["Cheapest formulation"] == f"#{two[0]} Rich mix"
    header = parts["Formulations"][0]
    rows = {row[0]: dict(zip(header, row, strict=True)) for row in parts["Formulations"][1:]}
    rich = rows[f"#{two[0]} Rich mix"]
    lean = rows[f"#{two[1]} Lean mix"]
    assert d(rich["Cost per kg"]) == d("710")
    assert rich["Rank"] == "1"
    assert lean["Rank"] == ""  # not ranked: it does not meet its limits
    assert lean["Not ranked because"] != ""
    assert d(lean["Cost per kg"]) == d("640")
    assert [f["rank"] for f in api["formulations"]] == [1, None]
    ing_header = parts["Ingredients"][0]
    assert ing_header[:4] == [
        "Ingredient",
        f"#{two[0]} Rich mix: quantity (kg)",
        f"#{two[0]} Rich mix: inclusion (%)",
        f"#{two[0]} Rich mix: price per kg",
    ]
    maize = next(row for row in parts["Ingredients"][1:] if row[0] == "Test maize")
    assert maize[1:4] == ["70", "70", "500.00"]
    assert maize[4:7] == ["80", "80", "500.00"]
    cp_header = parts["Nutrients"][0]
    cp = dict(zip(cp_header, next(r for r in parts["Nutrients"][1:] if r[0] == "cp"), strict=True))
    assert cp[f"#{two[0]} Rich mix: value"] == "20.1"
    assert cp[f"#{two[0]} Rich mix: status"] == "Meets requirement"
    assert cp[f"#{two[1]} Lean mix: status"] == "Below minimum"
    assert parts["Notes"][-1][0] == "Safety notice"


def test_comparison_xlsx_and_repeatable_bytes(client: TestClient, two: list[int]) -> None:
    body = {"formulation_ids": two}
    first = client.post(f"{COMPARISONS}/export", params={"format": "xlsx"}, json=body)
    assert first.status_code == 200, first.text
    assert first.headers["content-type"] == XLSX
    wb = book(first.content)
    assert wb.sheetnames == ["Summary", "Formulations", "Ingredients", "Nutrients", "Notes"]
    second = client.post(f"{COMPARISONS}/export", params={"format": "xlsx"}, json=body)
    assert second.content == first.content


def test_comparison_export_refuses_what_the_comparison_refuses(
    client: TestClient, two: list[int]
) -> None:
    export = f"{COMPARISONS}/export"
    assert (
        client.post(
            export, params={"format": "csv"}, json={"formulation_ids": [two[0]]}
        ).status_code
        == 422
    )
    assert (
        client.post(
            export, params={"format": "csv"}, json={"formulation_ids": [two[0], two[0]]}
        ).status_code
        == 422
    )
    assert (
        client.post(
            export, params={"format": "csv"}, json={"formulation_ids": [two[0], 999999]}
        ).status_code
        == 404
    )
    assert client.post(export, params={}, json={"formulation_ids": two}).status_code == 422
    assert (
        client.post(export, params={"format": "pdf"}, json={"formulation_ids": two}).status_code
        == 422
    )


def test_comparison_text_is_never_a_formula(client: TestClient, ids: dict[str, int]) -> None:
    a = _save(client, ids, '=HYPERLINK("x")', 70, 30)
    b = _save(client, ids, "Plain", 80, 20)
    body = {"formulation_ids": [a, b]}
    text = client.post(f"{COMPARISONS}/export", params={"format": "csv"}, json=body).text
    assert f"'#{a}" not in text  # the label starts with # so it is safe as it stands
    wb = book(client.post(f"{COMPARISONS}/export", params={"format": "xlsx"}, json=body).content)
    cell = wb["Formulations"]["A2"]
    assert cell.data_type == "s"


# ---- sensitivity ----


def test_sensitivity_csv_matches_the_analysis(
    client: TestClient, ids: dict[str, int], run: dict[str, Any]
) -> None:
    body = {
        "run_id": run["id"],
        "scenarios": [
            {
                "name": "Soya +20%",
                "price_changes": [{"ingredient_id": ids["soya"], "change_pct": 20}],
            },
            {"name": "Soya gone", "unavailable_ingredient_ids": [ids["soya"]]},
        ],
    }
    api = client.post(SENSITIVITY, json=body).json()
    r = client.post(f"{SENSITIVITY}/export", params={"format": "csv"}, json=body)
    assert r.status_code == 200, r.text
    assert r.headers["content-disposition"] == 'attachment; filename="feedform-sensitivity.csv"'
    parts = sections(r.text)
    assert list(parts) == [
        "Summary",
        "Scenarios",
        "Mixes",
        "Ingredient changes",
        "Nutrients",
        "Notes",
    ]
    assert dict(parts["Summary"][1:])["Base problem"] == f"Optimiser run {run['id']}"
    header = parts["Scenarios"][0]
    rows = {row[0]: dict(zip(header, row, strict=True)) for row in parts["Scenarios"][1:]}
    assert list(rows) == ["Base", "Soya +20%", "Soya gone"]
    base = rows["Base"]
    plus = rows["Soya +20%"]
    api_plus = api["scenarios"][0]["comparison"]
    assert d(base["Cost per kg (MWK)"]) == d(api["base"]["result"]["cost_per_kg"])
    assert d(plus["Change in cost per kg (MWK)"]) == d(api_plus["cost_per_kg_change"])
    assert plus["Change in cost per kg (MWK)"] != "" and d(plus["Change in cost per kg (MWK)"]) > 0
    assert plus["Changes"] != ""
    assert base["Changes"] == "" and base["Change in cost per kg (MWK)"] == ""
    gone = rows["Soya gone"]
    assert gone["Not compared because"] == api["scenarios"][1]["not_compared_reason"]
    assert gone["Cost per kg (MWK)"] == ""  # no mix: an empty cell, never zero
    mix_names = {(row[0], row[1]) for row in parts["Mixes"][1:]}
    assert ("Base", "Test soya") in mix_names
    assert ("Soya gone", "Test soya") not in mix_names
    shifts = parts["Ingredient changes"][1:]
    assert {row[0] for row in shifts} == {"Soya +20%"}
    assert parts["Notes"][-1][0] == "Safety notice"


def test_sensitivity_xlsx_with_a_typed_in_base_is_repeatable(
    client: TestClient, ids: dict[str, int]
) -> None:
    body = {
        "base": request_body(ids),
        "scenarios": [{"name": "Transport", "include_transport": True}],
    }
    first = client.post(f"{SENSITIVITY}/export", params={"format": "xlsx"}, json=body)
    assert first.status_code == 200, first.text
    assert first.headers["content-type"] == XLSX
    wb = book(first.content)
    assert wb.sheetnames[:2] == ["Summary", "Scenarios"]
    summary = {row[0].value: row[1].value for row in wb["Summary"].iter_rows(min_row=2)}
    assert summary["Base problem"] == "Typed in"
    assert (
        client.post(f"{SENSITIVITY}/export", params={"format": "xlsx"}, json=body).content
        == first.content
    )


def test_sensitivity_scenario_names_are_never_formulas(
    client: TestClient, ids: dict[str, int], run: dict[str, Any]
) -> None:
    body = {
        "run_id": run["id"],
        "scenarios": [{"name": "=1+1", "unavailable_ingredient_ids": [ids["soya"]]}],
    }
    text = client.post(f"{SENSITIVITY}/export", params={"format": "csv"}, json=body).text
    assert "'=1+1" in text
    wb = book(client.post(f"{SENSITIVITY}/export", params={"format": "xlsx"}, json=body).content)
    assert wb["Scenarios"]["A3"].value == "=1+1"
    assert wb["Scenarios"]["A3"].data_type == "s"


def test_sensitivity_export_refuses_what_the_analysis_refuses(
    client: TestClient, run: dict[str, Any]
) -> None:
    export = f"{SENSITIVITY}/export"
    no_scenarios = {"run_id": run["id"], "scenarios": []}
    assert client.post(export, params={"format": "csv"}, json=no_scenarios).status_code == 422
    unchanged = {"run_id": run["id"], "scenarios": [{"name": "Nothing"}]}
    assert client.post(export, params={"format": "csv"}, json=unchanged).status_code == 422
    missing_run = {"run_id": 999999, "scenarios": [{"name": "A", "include_transport": True}]}
    assert client.post(export, params={"format": "csv"}, json=missing_run).status_code == 404
    ok = {"run_id": run["id"], "scenarios": [{"name": "A", "include_transport": True}]}
    assert client.post(export, params={}, json=ok).status_code == 422
    assert client.post(export, params={"format": "pdf"}, json=ok).status_code == 422


def test_comparison_and_sensitivity_exports_record_nothing(
    client: TestClient, ids: dict[str, int], run: dict[str, Any], two: list[int]
) -> None:
    def counts() -> tuple[int, int]:
        runs = client.get(RUNS).json()["total"]
        saved = client.get(FORMULATIONS).json()["total"]
        return int(runs), int(saved)

    before = counts()
    sens = {"run_id": run["id"], "scenarios": [{"name": "A", "include_transport": True}]}
    assert (
        client.post(f"{SENSITIVITY}/export", params={"format": "csv"}, json=sens).status_code == 200
    )
    comp = {"formulation_ids": two}
    assert (
        client.post(f"{COMPARISONS}/export", params={"format": "xlsx"}, json=comp).status_code
        == 200
    )
    assert client.get(f"{RUNS}/{run['id']}/export", params={"format": "csv"}).status_code == 200
    assert counts() == before
