"""Formulation report PDF endpoint (Phase 9C). All names, values and prices are invented."""

from io import BytesIO
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from tests.factories import API, add_value, make_ingredient, make_source, make_supplier

FORMULATIONS = f"{API}/formulations"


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


def text_of(pdf: bytes) -> str:
    return " ".join(
        " ".join((p.extract_text() or "").split()) for p in PdfReader(BytesIO(pdf)).pages
    )


def test_returns_a_pdf_with_the_saved_figures(client: TestClient, saved: dict[str, Any]) -> None:
    r = client.get(f"{FORMULATIONS}/{saved['id']}/report.pdf")
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/pdf"
    assert r.content.startswith(b"%PDF-")
    out = text_of(r.content)
    assert "Test mix" in out
    assert "Cost per kg MWK 710.00" in out
    assert "Cost per 50 kg bag MWK 35,500.00" in out


def test_is_sent_as_a_download_that_is_not_cached(
    client: TestClient, saved: dict[str, Any]
) -> None:
    r = client.get(f"{FORMULATIONS}/{saved['id']}/report.pdf")
    assert r.headers["content-disposition"] == (
        f'attachment; filename="feedform-report-{saved["id"]}.pdf"'
    )
    assert r.headers["cache-control"] == "no-store"


def test_building_the_pdf_changes_nothing(client: TestClient, saved: dict[str, Any]) -> None:
    before = client.get(f"{FORMULATIONS}/{saved['id']}").json()
    assert client.get(f"{FORMULATIONS}/{saved['id']}/report.pdf").status_code == 200
    assert client.get(f"{FORMULATIONS}/{saved['id']}").json() == before
    assert client.get(FORMULATIONS).json()["total"] == 1


def test_unknown_id_is_404(client: TestClient) -> None:
    r = client.get(f"{FORMULATIONS}/999999/report.pdf")
    assert r.status_code == 404
    assert r.headers["content-type"].startswith("application/json")


@pytest.mark.parametrize("bad", ["0", "-1", "2147483648", "abc"])
def test_bad_ids_are_422(client: TestClient, bad: str) -> None:
    assert client.get(f"{FORMULATIONS}/{bad}/report.pdf").status_code == 422


def test_other_methods_are_refused(client: TestClient, saved: dict[str, Any]) -> None:
    url = f"{FORMULATIONS}/{saved['id']}/report.pdf"
    for method in (client.post, client.put, client.delete):
        assert method(url).status_code == 405
