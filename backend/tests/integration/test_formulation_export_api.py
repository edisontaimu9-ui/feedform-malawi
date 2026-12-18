"""Formulation CSV and Excel export endpoint (Phase 9D). All names, values and prices are invented."""

import csv
import io
from decimal import Decimal
from typing import Any

import openpyxl
import pytest
from fastapi.testclient import TestClient

from tests.factories import API, add_value, make_ingredient, make_source, make_supplier

FORMULATIONS = f"{API}/formulations"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@pytest.fixture
def saved(client: TestClient) -> dict[str, Any]:
    """Maize (CP 9, 500/kg) 70 kg and soya (CP 46, 1200/kg) 30 kg: CP 20.1 %, 710/kg."""
    source = make_source(client, title="Test reference (invented)")["id"]
    supplier = make_supplier(client)["id"]
    lines = []
    for name, cp, per_kg, quantity in [("Test maize", 9, 500, 70), ("Test soya", 46, 1200, 30)]:
        ingredient = make_ingredient(client, name)["id"]
        assert add_value(client, ingredient, "cp", cp, source).status_code == 201
        price = {
            "supplier_id": supplier,
            "price_per_kg": per_kg,
            "currency_code": "MWK",
            "effective_from": "2026-01-01",
        }
        assert client.post(f"{API}/ingredients/{ingredient}/prices", json=price).status_code == 201
        lines.append({"ingredient_id": ingredient, "quantity_kg": quantity})
    body = {
        "name": "Test mix",
        "ingredients": lines,
        "batch_kg": 100,
        "targets": {"cp": {"minimum": 20}},
    }
    r = client.post(FORMULATIONS, json=body)
    assert r.status_code == 201, r.text
    return dict(r.json())


def csv_rows(text: str) -> list[list[str]]:
    return list(csv.reader(io.StringIO(text)))


def test_csv_export_carries_the_saved_figures(client: TestClient, saved: dict[str, Any]) -> None:
    r = client.get(f"{FORMULATIONS}/{saved['id']}/export", params={"format": "csv"})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "text/csv; charset=utf-8"
    rows = csv_rows(r.text)
    assert ["Formulation", "Test mix"] in rows
    assert ["Cost per kg", "710.00"] in rows
    assert ["Cost per 50 kg bag", "35500.00"] in rows
    assert ["Cost per 100 kg", "71000.00"] in rows
    assert any(row[:4] == ["Test maize", "70", "70", "500.00"] for row in rows)
    cp = next(row for row in rows if row[:1] == ["cp"])
    assert cp[1:4] == ["Crude protein", "%", "20.1"]
    assert cp[4] == "20"
    assert cp[6] == "Meets requirement"


def test_xlsx_export_carries_the_saved_figures(client: TestClient, saved: dict[str, Any]) -> None:
    r = client.get(f"{FORMULATIONS}/{saved['id']}/export", params={"format": "xlsx"})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == XLSX
    assert r.content[:2] == b"PK"
    wb = openpyxl.load_workbook(io.BytesIO(r.content))
    assert "Ingredients" in wb.sheetnames
    cost = {row[0].value: row[1].value for row in wb["Cost"].iter_rows(min_row=2)}
    assert Decimal(str(cost["Cost per kg"])) == Decimal("710")
    assert Decimal(str(cost["Cost per 50 kg bag"])) == Decimal("35500")
    ingredients = {row[0].value: row for row in wb["Ingredients"].iter_rows(min_row=2)}
    assert ingredients["Test soya"][1].value == 30
    assert ingredients["Test soya"][3].value == 1200
    assert wb.properties.title == "Test mix"


def test_both_formats_agree_with_the_json_report(client: TestClient, saved: dict[str, Any]) -> None:
    report = client.get(f"{FORMULATIONS}/{saved['id']}/report").json()
    text = client.get(f"{FORMULATIONS}/{saved['id']}/export", params={"format": "csv"}).text
    wb = openpyxl.load_workbook(
        io.BytesIO(client.get(f"{FORMULATIONS}/{saved['id']}/export?format=xlsx").content)
    )
    cost = {row[0].value: row[1].value for row in wb["Cost"].iter_rows(min_row=2)}
    assert Decimal(str(cost["Cost per kg"])) == Decimal(report["cost"]["per_kg"])
    assert ["Cost per kg", "710.00"] in csv_rows(text)
    for line in report["ingredients"]:
        sheet = next(
            r for r in wb["Ingredients"].iter_rows(min_row=2) if r[0].value == line["name"]
        )
        assert Decimal(str(sheet[1].value)) == Decimal(str(line["quantity_kg"]))


@pytest.mark.parametrize("fmt", ["csv", "xlsx"])
def test_is_sent_as_a_download_that_is_not_cached(
    client: TestClient, saved: dict[str, Any], fmt: str
) -> None:
    r = client.get(f"{FORMULATIONS}/{saved['id']}/export", params={"format": fmt})
    assert r.headers["content-disposition"] == (
        f'attachment; filename="feedform-formulation-{saved["id"]}.{fmt}"'
    )
    assert r.headers["cache-control"] == "no-store"


@pytest.mark.parametrize("fmt", ["csv", "xlsx"])
def test_exporting_changes_nothing(client: TestClient, saved: dict[str, Any], fmt: str) -> None:
    before = client.get(f"{FORMULATIONS}/{saved['id']}").json()
    assert (
        client.get(f"{FORMULATIONS}/{saved['id']}/export", params={"format": fmt}).status_code
        == 200
    )
    assert client.get(f"{FORMULATIONS}/{saved['id']}").json() == before
    assert client.get(FORMULATIONS).json()["total"] == 1


def test_the_export_is_the_saved_snapshot_after_a_price_change(
    client: TestClient, saved: dict[str, Any]
) -> None:
    soya = next(i for i in client.get(f"{FORMULATIONS}/{saved['id']}").json()["ingredients"])
    price = {
        "supplier_id": client.get(f"{API}/suppliers").json()["items"][0]["id"],
        "price_per_kg": 9999,
        "currency_code": "MWK",
        "effective_from": "2026-06-01",
    }
    assert (
        client.post(f"{API}/ingredients/{soya['ingredient_id']}/prices", json=price).status_code
        == 201
    )
    text = client.get(f"{FORMULATIONS}/{saved['id']}/export", params={"format": "csv"}).text
    assert ["Cost per kg", "710.00"] in csv_rows(text)


def test_a_formula_like_name_is_not_exported_as_a_formula(client: TestClient) -> None:
    ingredient = make_ingredient(client, "=1+1")["id"]
    body = {
        "name": "@risky",
        "ingredients": [{"ingredient_id": ingredient, "quantity_kg": 100}],
        "batch_kg": 100,
    }
    r = client.post(FORMULATIONS, json=body)
    assert r.status_code == 201, r.text
    fid = r.json()["id"]
    rows = csv_rows(client.get(f"{FORMULATIONS}/{fid}/export", params={"format": "csv"}).text)
    assert ["Formulation", "'@risky"] in rows
    assert any(row[:1] == ["'=1+1"] for row in rows)
    wb = openpyxl.load_workbook(
        io.BytesIO(client.get(f"{FORMULATIONS}/{fid}/export", params={"format": "xlsx"}).content)
    )
    kinds = {c.data_type for ws in wb for row in ws.iter_rows() for c in row if c.value is not None}
    assert "f" not in kinds


def test_an_unpriced_ingredient_gives_an_incomplete_cost_with_empty_figures(
    client: TestClient,
) -> None:
    ingredient = make_ingredient(client, "Test unpriced")["id"]
    body = {
        "name": "No prices",
        "ingredients": [{"ingredient_id": ingredient, "quantity_kg": 100}],
        "batch_kg": 100,
    }
    r = client.post(FORMULATIONS, json=body)
    assert r.status_code == 201, r.text
    rows = csv_rows(
        client.get(f"{FORMULATIONS}/{r.json()['id']}/export", params={"format": "csv"}).text
    )
    assert ["Cost status", "Incomplete"] in rows
    assert ["Cost per kg", ""] in rows
    assert ["Ingredients with no price", "Test unpriced"] in rows


def test_the_format_is_required(client: TestClient, saved: dict[str, Any]) -> None:
    r = client.get(f"{FORMULATIONS}/{saved['id']}/export")
    assert r.status_code == 422


@pytest.mark.parametrize("bad", ["pdf", "CSV", "", "xls", "csv,xlsx"])
def test_unknown_formats_are_422(client: TestClient, saved: dict[str, Any], bad: str) -> None:
    r = client.get(f"{FORMULATIONS}/{saved['id']}/export", params={"format": bad})
    assert r.status_code == 422


@pytest.mark.parametrize("fmt", ["csv", "xlsx"])
def test_unknown_id_is_404(client: TestClient, fmt: str) -> None:
    r = client.get(f"{FORMULATIONS}/999999/export", params={"format": fmt})
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("application/json")


@pytest.mark.parametrize("bad", ["0", "-1", "2147483648", "abc"])
def test_bad_ids_are_422(client: TestClient, bad: str) -> None:
    assert client.get(f"{FORMULATIONS}/{bad}/export", params={"format": "csv"}).status_code == 422


def test_other_methods_are_refused(client: TestClient, saved: dict[str, Any]) -> None:
    url = f"{FORMULATIONS}/{saved['id']}/export?format=csv"
    for method in (client.post, client.put, client.delete):
        assert method(url).status_code == 405
